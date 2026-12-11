#!/usr/bin/env python3
"""Shared corpus parsing, V1 trace mining, and Relate v1.6.0 HTTP helpers for TAG."""

from __future__ import annotations

import json
import math
import re
import socket
import time
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import httpx

from audit_eval_hygiene import norm_desc, param_names, tool_flat_text
from audit_feeds_precision import extract_keyed_scalars, looks_like_error_payload
from audit_pre_build_data import tokenize_words
from audit_to_tool_call import (
    DATA_DIR,
    canonical_schema_hash,
    extract_prompt_tokens,
    parse_tool_calls,
    parse_tool_responses,
    parse_tools_from_system,
    split_bucket,
)
from eval_feeds_refinements import (
    EXPANDED_BOILERPLATE,
    GENERIC_KEYS,
    is_exogenous_v1,
    key_similarity,
    leaf_key,
    normalize_sep,
)

REPO_ROOT = Path(__file__).resolve().parent.parent
CACHE_DIR = REPO_ROOT / "cache"
STORES_DIR = REPO_ROOT / "stores"
EMBED_DIM = 384
BGE_MODEL_NAME = "BAAI/bge-small-en-v1.5"
BGE_QUERY_PREFIX = "Represent this sentence for searching relevant passages: "
MAX_PARAM_KEY_DF = 50
MAX_SCHEMA_MATCH_CONF = 0.35

DATASET_FILES: dict[str, list[Path]] = {
    "graphsyn": [DATA_DIR / "graphsyn.jsonl"],
    "looptool_23k": [DATA_DIR / "looptool_23k_messages.jsonl"],
    "combined": [DATA_DIR / "graphsyn.jsonl", DATA_DIR / "looptool_23k_messages.jsonl"],
}

STOPWORDS_TRACE = {
    "the", "a", "an", "and", "or", "for", "to", "of", "in", "on", "with", "by",
    "from", "as", "is", "are", "this", "that", "it", "be", "can", "will", "if",
    "you", "your", "me", "my", "we", "please", "want", "need", "help", "find",
    "get", "show", "tell", "give", "what", "how", "using", "about",
}


def make_tool_id(name: str, schema_hash: str) -> str:
    return f"{name}#{schema_hash}"


def sanitize_ft_query(raw_query: str) -> str:
    """Keep only safe Lucene word tokens; empty result routes to vector-only query."""
    return " ".join(re.findall(r"[A-Za-z0-9_]+", raw_query or ""))


def free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def wait_for_http(url: str, timeout_s: float = 20.0) -> None:
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        try:
            r = httpx.get(url, timeout=0.5)
            if r.status_code < 500:
                return
        except httpx.HTTPError:
            pass
        time.sleep(0.05)
    raise TimeoutError(f"Timed out waiting for {url}")


def get_rss_mb(pid: int) -> float:
    try:
        for line in Path(f"/proc/{pid}/status").read_text().splitlines():
            if line.startswith("VmRSS:"):
                return round(int(line.split()[1]) / 1024.0, 1)
    except OSError:
        pass
    return -1.0


class RelateClient:
    """Minimal persistent HTTP Query API v2 client for Relate v1.6.0."""

    def __init__(
        self,
        base_url: str,
        auth: tuple[str, str] | None = None,
        timeout: float = 60.0,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.query_url = f"{self.base_url}/db/neo4j/query/v2"
        self.client = httpx.Client(auth=auth, timeout=timeout)

    def close(self) -> None:
        self.client.close()

    def query(
        self, statement: str, parameters: dict[str, Any] | None = None
    ) -> tuple[list[str], list[list[Any]], float]:
        t0 = time.perf_counter()
        resp = self.client.post(
            self.query_url,
            json={"statement": statement, "parameters": parameters or {}},
        )
        dt_ms = (time.perf_counter() - t0) * 1000.0
        if resp.status_code >= 400:
            raise RuntimeError(f"Relate HTTP {resp.status_code}: {resp.text}")
        body = resp.json()
        if body.get("errors"):
            raise RuntimeError(f"Relate Cypher error: {body['errors']}")
        data = body.get("data", {})
        return data.get("fields", []), data.get("values", []), dt_ms

    def query_dicts(
        self, statement: str, parameters: dict[str, Any] | None = None
    ) -> tuple[list[dict[str, Any]], float]:
        fields, rows, dt_ms = self.query(statement, parameters)
        return [dict(zip(fields, row)) for row in rows], dt_ms


def build_ontology_doc() -> str:
    """Return Ontology Spec 1.2.0 JSON for TAG's dual-level + hub graph."""
    return json.dumps({
        "id": "tag-tool-graph",
        "schema": "https://neo4j.com/docs/ontology-graph-spec/1.2.0/schema.json",
        "version": "1.0.0",
        "nodes": {
            "Tool": {
                "labels": {"identifier": "Tool"},
                "properties": {
                    "id": {"type": "STRING", "must_exist": True},
                    "name": {"type": "STRING"},
                    "schema_hash": {"type": "STRING"},
                    "category": {"type": "STRING"},
                    "description": {"type": "STRING"},
                    "call_count": {"type": "INTEGER"},
                    "error_rate": {"type": "FLOAT"},
                },
            },
            "Param": {
                "labels": {"identifier": "Param"},
                "properties": {
                    "id": {"type": "STRING", "must_exist": True},
                    "name": {"type": "STRING"},
                    "leaf_key": {"type": "STRING"},
                    "json_type": {"type": "STRING"},
                    "required": {"type": "BOOLEAN"},
                },
            },
            "ParamKey": {
                "labels": {"identifier": "ParamKey"},
                "properties": {
                    "id": {"type": "STRING", "must_exist": True},
                    "leaf_key": {"type": "STRING"},
                    "df": {"type": "INTEGER"},
                    "is_generic": {"type": "BOOLEAN"},
                },
            },
            "OutputKey": {
                "labels": {"identifier": "OutputKey"},
                "properties": {
                    "id": {"type": "STRING", "must_exist": True},
                    "key_path": {"type": "STRING"},
                    "leaf_key": {"type": "STRING"},
                    "inferred_type": {"type": "STRING"},
                    "coverage": {"type": "FLOAT"},
                },
            },
            "Domain": {
                "labels": {"identifier": "Domain"},
                "properties": {
                    "id": {"type": "STRING", "must_exist": True},
                    "kind": {"type": "STRING"},
                },
            },
        },
        "relationships": {
            "ACCEPTS": {"type": "ACCEPTS", "from": {"node": "Tool"}, "to": {"node": "Param"}},
            "HAS_KEY": {"type": "HAS_KEY", "from": {"node": "Param"}, "to": {"node": "ParamKey"}},
            "MENTIONS_PARAM_KEY": {"type": "MENTIONS_PARAM_KEY", "from": {"node": "Tool"}, "to": {"node": "ParamKey"}},
            "EMITS": {"type": "EMITS", "from": {"node": "Tool"}, "to": {"node": "OutputKey"}},
            "IN_DOMAIN": {"type": "IN_DOMAIN", "from": {"node": "Tool"}, "to": {"node": "Domain"}},
            "FEEDS_PARAM": {"type": "FEEDS_PARAM", "from": {"node": "OutputKey"}, "to": {"node": "Param"}},
            "FEEDS": {"type": "FEEDS", "from": {"node": "Tool"}, "to": {"node": "Tool"}},
            "FOLLOWED_BY": {"type": "FOLLOWED_BY", "from": {"node": "Tool"}, "to": {"node": "Tool"}},
            "CO_OCCURS": {"type": "CO_OCCURS", "from": {"node": "Tool"}, "to": {"node": "Tool"}},
        },
    })


def extract_tool_domains(name: str, category: str) -> list[tuple[str, str]]:
    """Return deterministic (domain_id, kind) entries for a catalog tool."""
    domains: list[tuple[str, str]] = []
    if category:
        domains.append((f"category:{category}", "category"))
    if "_for_" in name:
        domains.append((f"api:{name.split('_for_', 1)[1]}", "api_prefix"))
    elif "." in name:
        domains.append((f"ns:{name.split('.', 1)[0]}", "namespace"))
    elif "/" in name:
        domains.append((f"ns:{name.split('/', 1)[0]}", "namespace"))
    return domains


def _infer_json_type(val: Any) -> str:
    if val is None:
        return "null"
    if isinstance(val, bool):
        return "boolean"
    if isinstance(val, int):
        return "integer"
    if isinstance(val, float):
        return "number"
    if isinstance(val, str):
        return "string"
    if isinstance(val, list):
        return "array"
    if isinstance(val, dict):
        return "object"
    return "any"


def extract_output_key_types(
    obj: Any, prefix: str = "", depth: int = 0, out: dict[str, set[str]] | None = None
) -> dict[str, set[str]]:
    """Collect JSON response key paths and inferred types up to depth 5."""
    if out is None:
        out = defaultdict(set)
    if depth > 5:
        return out
    if isinstance(obj, dict):
        for k, v in obj.items():
            kp = f"{prefix}.{k}" if prefix else str(k)
            out[kp].add(_infer_json_type(v))
            if isinstance(v, (dict, list)):
                extract_output_key_types(v, kp, depth + 1, out)
    elif isinstance(obj, list):
        kp = f"{prefix}[]" if prefix else "[]"
        if not prefix:
            out[kp].add("array")
        for item in obj[:10]:
            if isinstance(item, (dict, list)):
                extract_output_key_types(item, kp, depth + 1, out)
            elif not prefix:
                out[kp].add(_infer_json_type(item))
    elif depth == 0 and isinstance(obj, (str, int, float)) and not isinstance(obj, bool):
        out["<root>"].add(_infer_json_type(obj))
    return out


def _pick_inferred_type(types: set[str]) -> str:
    non_null = {t for t in types if t != "null"}
    if not non_null:
        return "any"
    if len(non_null) == 1:
        return next(iter(non_null))
    if non_null <= {"integer", "number"}:
        return "number"
    return "mixed"


def _normalize_search_text(tool_obj: dict[str, Any]) -> str:
    return " ".join(tool_flat_text(tool_obj).split())


def _build_pk_matcher(
    eligible_pks: list[str],
) -> tuple[dict[str, list[str]], dict[str, str], int]:
    """Build fast lookup tables for single-word and multi-word ParamKeys."""
    single_word_to_pks: dict[str, list[str]] = defaultdict(list)
    phrase_to_pk: dict[str, str] = {}
    max_phrase_len = 1
    for pk in eligible_pks:
        if "_" in pk:
            phrase = " ".join(pk.split("_")).strip()
            if phrase:
                words = phrase.split()
                if len(words) == 1 and len(words[0]) >= 3:
                    single_word_to_pks[words[0]].append(pk)
                elif len(words) >= 2:
                    phrase_to_pk[phrase] = pk
                    if len(words) > max_phrase_len:
                        max_phrase_len = len(words)
        elif len(pk) >= 3:
            single_word_to_pks[pk].append(pk)
    return dict(single_word_to_pks), phrase_to_pk, max_phrase_len


def _find_mentioned_pks(
    text_words: set[str],
    norm_text: str,
    single_word_to_pks: dict[str, list[str]],
    phrase_to_pk: dict[str, str],
    max_phrase_len: int,
) -> set[str]:
    hits: set[str] = set()
    for w in text_words:
        pks = single_word_to_pks.get(w)
        if pks:
            hits.update(pks)
    if phrase_to_pk and norm_text:
        toks = norm_text.split()
        n_toks = len(toks)
        for span in range(2, min(max_phrase_len, n_toks) + 1):
            for i in range(n_toks - span + 1):
                cand = " ".join(toks[i : i + span])
                pk = phrase_to_pk.get(cand)
                if pk is not None:
                    hits.add(pk)
    return hits


@dataclass
class CorpusData:
    tools: dict[str, dict[str, Any]]
    params: dict[str, dict[str, Any]]
    param_keys: dict[str, dict[str, Any]]
    domains: dict[str, dict[str, Any]]
    output_keys: dict[str, dict[str, Any]]
    accepts_edges: list[tuple[str, str]]
    has_key_edges: list[tuple[str, str]]
    mentions_pk_edges: list[tuple[str, str]]
    emits_edges: list[tuple[str, str]]
    in_domain_edges: list[tuple[str, str]]
    feeds_param_edges: list[dict[str, Any]]
    feeds_edges: list[dict[str, Any]]
    followed_by_edges: list[dict[str, Any]]
    co_occurs_edges: list[dict[str, Any]]
    eval_episodes: list[dict[str, Any]]
    stats: dict[str, Any]


def _extract_conv_episodes_with_meta(
    messages: list[dict[str, Any]],
    local_keys: dict[str, str],
) -> list[dict[str, Any]]:
    """Split conversation into user-turn episodes tracking prior active tools H_t."""
    episodes: list[dict[str, Any]] = []
    cur: dict[str, Any] | None = None
    pending_calls: list[str] = []
    prior_active_tools: list[str] = []
    prior_active_set: set[str] = set()
    turn_idx = 0

    for msg in messages[1:]:
        role = msg.get("role")
        content = msg.get("content", "")
        if not isinstance(content, str):
            continue

        if role == "user":
            resps = parse_tool_responses(content)
            if resps:
                if cur is not None:
                    round_resps: list[tuple[str, Any, bool]] = []
                    for r_idx, (r_name, payload, is_json) in enumerate(resps):
                        pkey = local_keys.get(r_name) if r_name else (
                            pending_calls[r_idx] if r_idx < len(pending_calls) else None
                        )
                        if pkey and is_json:
                            is_err = looks_like_error_payload(payload)
                            round_resps.append((pkey, payload, is_err))
                            cur["responses"].append((pkey, payload, is_err))
                    cur["round_responses"].append(round_resps)
                pending_calls = []
            else:
                if cur is not None:
                    episodes.append(cur)
                    for round_items in cur["rounds"]:
                        for tid, _ in round_items:
                            tname = tid.rsplit("#", 1)[0]
                            if tname not in prior_active_set:
                                prior_active_set.add(tname)
                                prior_active_tools.append(tname)
                cur = {
                    "t_idx": turn_idx,
                    "prompt": content,
                    "prior_tools": list(prior_active_tools),
                    "rounds": [],
                    "responses": [],
                    "round_responses": [],
                }
                turn_idx += 1
                pending_calls = []
        elif role == "assistant":
            calls = parse_tool_calls(content)
            if calls and cur is not None:
                round_items: list[tuple[str, Any]] = []
                round_ids: list[str] = []
                for cname, cargs in calls:
                    tid = local_keys.get(cname) or make_tool_id(cname, "undeclared")
                    round_items.append((tid, cargs))
                    round_ids.append(tid)
                cur["rounds"].append(round_items)
                pending_calls = round_ids
            else:
                pending_calls = []

    if cur is not None:
        episodes.append(cur)
    return episodes


def _register_catalog_tool(
    tool_obj: dict[str, Any],
    catalog: dict[str, dict[str, Any]],
    params_map: dict[str, dict[str, Any]],
    domains_map: dict[str, dict[str, Any]],
    accepts_edges: list[tuple[str, str]],
    in_domain_edges: list[tuple[str, str]],
) -> str | None:
    tname = str(tool_obj.get("name", ""))
    if not tname:
        return None
    raw_params = tool_obj.get("parameters")
    shash = canonical_schema_hash(raw_params)
    tid = make_tool_id(tname, shash)
    if tid in catalog:
        return tid

    desc = str(tool_obj.get("description") or "")
    cat = str(tool_obj["category"]) if tool_obj.get("category") else ""
    props = (
        raw_params.get("properties", {})
        if isinstance(raw_params, dict) and isinstance(raw_params.get("properties"), dict)
        else {}
    )
    req_raw = raw_params.get("required") if isinstance(raw_params, dict) else None
    req_set = {str(x) for x in req_raw} if isinstance(req_raw, list) else set()

    search_text = _normalize_search_text(tool_obj)
    pnames_sorted = param_names(tool_obj)
    ikey = f"{tname}||{','.join(pnames_sorted)}||{norm_desc(desc)}"

    param_specs: dict[str, dict[str, Any]] = {}
    for pname, pdef in props.items():
        pname_s = str(pname)
        lk = leaf_key(pname_s)
        pid = f"{tid}::param::{pname_s}"
        jtype = str(pdef.get("type") or "any") if isinstance(pdef, dict) else "any"
        pdesc = str(pdef.get("description") or "") if isinstance(pdef, dict) else ""
        prec = {
            "id": pid,
            "tool_id": tid,
            "name": pname_s,
            "leaf_key": lk,
            "json_type": jtype,
            "required": pname_s in req_set,
            "description": pdesc,
        }
        params_map[pid] = prec
        param_specs[pname_s] = prec
        accepts_edges.append((tid, pid))

    doms = extract_tool_domains(tname, cat)
    for did, kind in doms:
        if did not in domains_map:
            domains_map[did] = {"id": did, "kind": kind}
        in_domain_edges.append((tid, did))

    catalog[tid] = {
        "id": tid,
        "name": tname,
        "schema_hash": shash,
        "category": cat,
        "description": desc,
        "search_text": search_text,
        "trace_text": "",
        "call_count": 0,
        "error_rate": None,
        "avg_latency_ms": None,
        "intent_key": ikey,
        "raw_tool": tool_obj,
        "param_specs": param_specs,
        "req_param_names": req_set & set(param_specs.keys()),
        "domains": doms,
        "text_words": tokenize_words(f"{tname} {desc} {cat}"),
        "norm_text": normalize_sep(f"{tname} {desc} {cat}"),
    }
    return tid


def parse_corpus_split(jsonl_paths: list[Path]) -> CorpusData:
    """Parse catalog schemas globally and mine trace edges strictly from train split."""
    catalog: dict[str, dict[str, Any]] = {}
    params_map: dict[str, dict[str, Any]] = {}
    domains_map: dict[str, dict[str, Any]] = {}
    accepts_edges: list[tuple[str, str]] = []
    in_domain_edges: list[tuple[str, str]] = []

    train_rows: list[tuple[str, int, dict[str, Any], dict[str, str]]] = []
    eval_rows: list[tuple[str, int, dict[str, Any], dict[str, str]]] = []
    val_df: Counter[str] = Counter()
    train_samples = 0

    for path in jsonl_paths:
        if not path.exists():
            raise FileNotFoundError(f"Dataset file not found: {path}")
        with path.open("r", encoding="utf-8") as f:
            for row_idx, line in enumerate(f):
                if not line.strip():
                    continue
                row = json.loads(line)
                msgs = row.get("messages", [])
                local_keys: dict[str, str] = {}
                if msgs and msgs[0].get("role") == "system":
                    for tool_obj in parse_tools_from_system(msgs[0].get("content", "")):
                        tid = _register_catalog_tool(
                            tool_obj, catalog, params_map, domains_map, accepts_edges, in_domain_edges
                        )
                        if tid:
                            local_keys[str(tool_obj["name"])] = tid

                if split_bucket(row_idx) == "train":
                    train_samples += 1
                    train_rows.append((path.name, row_idx, row, local_keys))
                    doc_vals: set[str] = set()
                    for m in msgs[1:]:
                        role = m.get("role")
                        c = m.get("content", "")
                        if not isinstance(c, str):
                            continue
                        if role == "user":
                            for _, payload, is_json in parse_tool_responses(c):
                                if is_json:
                                    for _, val, _ in extract_keyed_scalars(payload):
                                        doc_vals.add(val)
                        elif role == "assistant":
                            for _, cargs in parse_tool_calls(c):
                                for _, val, _ in extract_keyed_scalars(cargs):
                                    doc_vals.add(val)
                    for val in doc_vals:
                        val_df[val] += 1
                else:
                    eval_rows.append((path.name, row_idx, row, local_keys))

    # Build ParamKey hubs (global schema metadata only — zero trace info)
    pk_df: Counter[str] = Counter()
    for tmeta in catalog.values():
        seen_lk = {p["leaf_key"] for p in tmeta["param_specs"].values() if p["leaf_key"]}
        for lk in seen_lk:
            pk_df[lk] += 1

    param_keys: dict[str, dict[str, Any]] = {}
    has_key_edges: list[tuple[str, str]] = []
    for lk, df in pk_df.items():
        param_keys[lk] = {
            "id": lk,
            "leaf_key": lk,
            "df": df,
            "is_generic": lk in GENERIC_KEYS,
        }
    for pid, prec in params_map.items():
        lk = prec["leaf_key"]
        if lk in param_keys:
            has_key_edges.append((pid, lk))

    eligible_pks = [
        lk for lk, pk in param_keys.items() if not pk["is_generic"] and pk["df"] <= MAX_PARAM_KEY_DF
    ]
    single_word_to_pks, phrase_to_pk, max_phrase_len = _build_pk_matcher(eligible_pks)
    mentions_pk_edges: list[tuple[str, str]] = []
    for tid, tmeta in catalog.items():
        own_lks = {p["leaf_key"] for p in tmeta["param_specs"].values()}
        hits = _find_mentioned_pks(
            tmeta["text_words"], tmeta["norm_text"], single_word_to_pks, phrase_to_pk, max_phrase_len
        )
        for lk in sorted(hits - own_lks):
            mentions_pk_edges.append((tid, lk))

    # Mine train split traces strictly
    train_call_counts: Counter[str] = Counter()
    train_resp_counts: Counter[str] = Counter()
    train_err_counts: Counter[str] = Counter()
    train_ok_resp_counts: Counter[str] = Counter()
    out_key_types: dict[tuple[str, str], set[str]] = defaultdict(set)
    out_key_counts: Counter[tuple[str, str]] = Counter()

    keyed_edge_obs: dict[tuple[str, str, str, str], list[tuple[float, float]]] = defaultdict(list)
    follow_counts: Counter[tuple[str, str]] = Counter()
    follow_err_recovery: Counter[tuple[str, str]] = Counter()
    follow_out_total: Counter[str] = Counter()
    co_occurs_counts: Counter[tuple[str, str]] = Counter()
    tool_ep_freq: Counter[str] = Counter()
    tool_partner_counts: dict[str, Counter[str]] = defaultdict(Counter)
    tool_prompt_words: dict[str, Counter[str]] = defaultdict(Counter)

    for _, _, row, local_keys in train_rows:
        msgs = row.get("messages", [])
        prompt_lowers: list[str] = []
        norm_prompts: list[str] = []
        prompt_tokens: set[str] = set()
        prior_args: set[str] = set()
        prior_resps: list[tuple[str, dict[str, str], bool]] = []
        pending: list[str] = []

        prev_ep_round: list[str] = []
        prev_ep_round_errs: set[str] = set()
        cur_ep_tools: set[str] = set()
        cur_ep_prompt_words: list[str] = []

        def _flush_episode() -> None:
            if not cur_ep_tools:
                return
            tools_sorted = sorted(cur_ep_tools)
            for tid in tools_sorted:
                tool_ep_freq[tid] += 1
                for w in cur_ep_prompt_words[:20]:
                    tool_prompt_words[tid][w] += 1
            for i in range(len(tools_sorted)):
                for j in range(i + 1, len(tools_sorted)):
                    a, b = tools_sorted[i], tools_sorted[j]
                    co_occurs_counts[(a, b)] += 1
                    tool_partner_counts[a][b] += 1
                    tool_partner_counts[b][a] += 1

        for msg in msgs[1:]:
            role = msg.get("role")
            content = msg.get("content", "")
            if not isinstance(content, str):
                continue

            if role == "user":
                resps = parse_tool_responses(content)
                if resps:
                    round_errs: set[str] = set()
                    for r_idx, (r_name, payload, is_json) in enumerate(resps):
                        pkey = local_keys.get(r_name) if r_name else (
                            pending[r_idx] if r_idx < len(pending) else None
                        )
                        if not pkey or pkey not in catalog:
                            continue
                        train_resp_counts[pkey] += 1
                        is_err = looks_like_error_payload(payload) if is_json else True
                        if is_err:
                            train_err_counts[pkey] += 1
                            round_errs.add(pkey)
                        elif is_json:
                            train_ok_resp_counts[pkey] += 1
                            ktypes = extract_output_key_types(payload)
                            for kp, tset in ktypes.items():
                                out_key_types[(pkey, kp)].update(tset)
                                out_key_counts[(pkey, kp)] += 1
                            vmap: dict[str, str] = {}
                            for kp, val, _ in extract_keyed_scalars(payload):
                                vmap.setdefault(val, kp)
                            if vmap:
                                prior_resps.append((pkey, vmap, False))
                    prev_ep_round_errs = round_errs
                    pending = []
                else:
                    _flush_episode()
                    prev_ep_round = []
                    prev_ep_round_errs = set()
                    cur_ep_tools = set()
                    pl, pt = extract_prompt_tokens(content)
                    prompt_lowers.append(pl)
                    norm_prompts.append(normalize_sep(pl))
                    prompt_tokens.update(pt)
                    cur_ep_prompt_words = [
                        w for w in tokenize_words(content) if w not in STOPWORDS_TRACE
                    ]
            elif role == "assistant":
                calls = parse_tool_calls(content)
                if not calls:
                    continue
                turn_ids: list[str] = []
                turn_arg_vals: set[str] = set()
                for cname, cargs in calls:
                    tkey = local_keys.get(cname)
                    if not tkey or tkey not in catalog:
                        continue
                    turn_ids.append(tkey)
                    train_call_counts[tkey] += 1
                    cur_ep_tools.add(tkey)

                    for to_param, val, _ in extract_keyed_scalars(cargs):
                        turn_arg_vals.add(val)
                        if not prior_resps:
                            continue
                        hit = None
                        for pkey, vmap, is_err in prior_resps:
                            if val in vmap and pkey != tkey:
                                hit = (pkey, vmap[val], is_err)
                                break
                        if hit is None:
                            continue
                        pkey, from_key, is_err = hit
                        if is_err:
                            continue
                        if val.lower() in EXPANDED_BOILERPLATE or is_exogenous_v1(
                            val, prompt_lowers, norm_prompts, prompt_tokens, prior_args
                        ):
                            continue
                        df = val_df.get(val, 1)
                        idf = math.log((train_samples + 1) / (df + 1))
                        ks = key_similarity(from_key, to_param)
                        keyed_edge_obs[(pkey, from_key, tkey, to_param)].append((idf, ks))

                for pk in prev_ep_round:
                    for ck in turn_ids:
                        if pk != ck:
                            follow_counts[(pk, ck)] += 1
                            follow_out_total[pk] += 1
                            tool_partner_counts[pk][ck] += 1
                            tool_partner_counts[ck][pk] += 1
                            if pk in prev_ep_round_errs:
                                follow_err_recovery[(pk, ck)] += 1
                prev_ep_round = turn_ids
                prev_ep_round_errs = set()
                prior_args.update(turn_arg_vals)
                pending = turn_ids

        _flush_episode()

    # Populate tool trace stats and trace_text
    for tid, tmeta in catalog.items():
        calls = max(train_call_counts[tid], train_resp_counts[tid])
        tmeta["call_count"] = calls
        if train_resp_counts[tid] > 0:
            tmeta["error_rate"] = round(train_err_counts[tid] / train_resp_counts[tid], 4)
        partners = [
            catalog[p]["name"] for p, _ in tool_partner_counts.get(tid, Counter()).most_common(6)
        ]
        pwords = [w for w, _ in tool_prompt_words.get(tid, Counter()).most_common(8)]
        parts: list[str] = []
        if partners:
            parts.append("frequently used with " + " ".join(partners))
        if pwords:
            parts.append("common queries " + " ".join(pwords))
        tmeta["trace_text"] = " ".join(parts)

    # Ensure every FEEDS_PARAM endpoint exists in OutputKey
    output_keys: dict[str, dict[str, Any]] = {}
    emits_edges: list[tuple[str, str]] = []
    tool_output_paths: dict[str, set[str]] = defaultdict(set)
    for (tid, kp), tset in out_key_types.items():
        oid = f"{tid}::out::{kp}"
        cov = round(out_key_counts[(tid, kp)] / max(1, train_ok_resp_counts[tid]), 4)
        output_keys[oid] = {
            "id": oid,
            "key_path": kp,
            "leaf_key": leaf_key(kp),
            "inferred_type": _pick_inferred_type(tset),
            "coverage": cov,
        }
        emits_edges.append((tid, oid))
        tool_output_paths[tid].add(kp)

    feeds_param_map: dict[tuple[str, str], dict[str, Any]] = {}
    feeds_pair_map: dict[tuple[str, str], dict[str, Any]] = {}
    for (pkey, fk, tkey, tp), obs in keyed_edge_obs.items():
        cnt = len(obs)
        mean_idf = sum(x[0] for x in obs) / cnt
        ks = obs[0][1]
        conf = round(
            (1.0 - math.exp(-cnt / 2.0)) * (0.65 * min(1.0, mean_idf / 6.0) + 0.35 * ks),
            4,
        )
        oid = f"{pkey}::out::{fk}"
        if oid not in output_keys:
            output_keys[oid] = {
                "id": oid,
                "key_path": fk,
                "leaf_key": leaf_key(fk),
                "inferred_type": "string",
                "coverage": round(1.0 / max(1, train_ok_resp_counts[pkey]), 4),
            }
            emits_edges.append((pkey, oid))
            tool_output_paths[pkey].add(fk)

        # Link OutputKey -> Param when parameter exists on consumer
        c_params = catalog[tkey]["param_specs"]
        target_pname = tp if tp in c_params else (tp.split(".")[0] if tp.split(".")[0] in c_params else None)
        if target_pname is not None:
            pid = c_params[target_pname]["id"]
            fp_key = (oid, pid)
            existing_fp = feeds_param_map.get(fp_key)
            if existing_fp is None or conf > existing_fp["confidence"]:
                feeds_param_map[fp_key] = {
                    "src_ok": oid,
                    "dst_param": pid,
                    "match_kind": "value_flow",
                    "count": cnt,
                    "mean_idf": round(mean_idf, 4),
                    "key_sim": round(ks, 4),
                    "confidence": conf,
                }

        pair = (pkey, tkey)
        existing_pair = feeds_pair_map.get(pair)
        if existing_pair is None or conf > existing_pair["confidence"]:
            feeds_pair_map[pair] = {
                "src": pkey,
                "dst": tkey,
                "from_key": fk,
                "to_param": tp,
                "match_kind": "value_flow",
                "count": cnt,
                "confidence": conf,
            }

    # Add scoped schema_match fallback edges (FOLLOWED_BY or shared api/ns prefix, non-generic keys)
    domain_tools: dict[str, list[str]] = defaultdict(list)
    for tid, did in in_domain_edges:
        if domains_map[did]["kind"] in ("api_prefix", "namespace"):
            domain_tools[did].append(tid)

    scoped_pairs: set[tuple[str, str]] = set(follow_counts.keys())
    for did, tids in domain_tools.items():
        if len(tids) > 40:
            continue
        for a in tids:
            if a not in tool_output_paths:
                continue
            for b in tids:
                if a != b:
                    scoped_pairs.add((a, b))

    for pkey, tkey in scoped_pairs:
        if (pkey, tkey) in feeds_pair_map:
            continue
        ok_paths = tool_output_paths.get(pkey)
        c_params = catalog[tkey]["param_specs"]
        if not ok_paths or not c_params:
            continue
        best_sm: tuple[float, str, str, str] | None = None
        for ok in ok_paths:
            lk = leaf_key(ok)
            if not lk or lk in GENERIC_KEYS:
                continue
            for pname, prec in c_params.items():
                if prec["leaf_key"] in GENERIC_KEYS:
                    continue
                ks = key_similarity(ok, pname)
                if ks >= 0.85:
                    conf = round(min(MAX_SCHEMA_MATCH_CONF, 0.35 * ks), 4)
                    if best_sm is None or conf > best_sm[0]:
                        best_sm = (conf, ok, pname, prec["id"])
        if best_sm is not None:
            conf, ok, pname, pid = best_sm
            oid = f"{pkey}::out::{ok}"
            fp_key = (oid, pid)
            if fp_key not in feeds_param_map:
                feeds_param_map[fp_key] = {
                    "src_ok": oid,
                    "dst_param": pid,
                    "match_kind": "schema_match",
                    "count": 0,
                    "mean_idf": 0.0,
                    "key_sim": round(conf / 0.35, 4),
                    "confidence": conf,
                }
            feeds_pair_map[(pkey, tkey)] = {
                "src": pkey,
                "dst": tkey,
                "from_key": ok,
                "to_param": pname,
                "match_kind": "schema_match",
                "count": 0,
                "confidence": conf,
            }

    followed_by_edges = [
        {
            "src": src,
            "dst": dst,
            "count": cnt,
            "cond_prob": round(cnt / max(1, follow_out_total[src]), 4),
            "error_recovery": follow_err_recovery.get((src, dst), 0),
            "avg_gap_ms": 0.0,
        }
        for (src, dst), cnt in follow_counts.items()
    ]

    co_occurs_edges = [
        {
            "src": a,
            "dst": b,
            "count": cnt,
            "cond_prob": round(cnt / max(1, min(tool_ep_freq[a], tool_ep_freq[b])), 4),
        }
        for (a, b), cnt in co_occurs_counts.items()
    ]

    # Extract eval episodes strictly from eval_rows (zero writes back to graph)
    eval_episodes: list[dict[str, Any]] = []
    for fname, row_idx, row, local_keys in eval_rows:
        msgs = row.get("messages", [])
        eps = _extract_conv_episodes_with_meta(msgs, local_keys)

        # Also extract in-episode V1 flows for Producer Coverage (D_t) and S_gold
        prompt_lowers: list[str] = []
        norm_prompts: list[str] = []
        prompt_tokens: set[str] = set()
        prior_args: set[str] = set()
        prior_resps: list[tuple[str, dict[str, str], bool]] = []
        pending_f: list[str] = []
        ep_idx_f = -1
        ep_flows: dict[int, list[tuple[str, str, str, str]]] = defaultdict(list)

        for msg in msgs[1:]:
            role = msg.get("role")
            content = msg.get("content", "")
            if not isinstance(content, str):
                continue
            if role == "user":
                resps = parse_tool_responses(content)
                if resps:
                    for r_idx, (r_name, payload, is_json) in enumerate(resps):
                        pkey = local_keys.get(r_name) if r_name else (
                            pending_f[r_idx] if r_idx < len(pending_f) else None
                        )
                        if pkey and is_json:
                            is_err = looks_like_error_payload(payload)
                            vmap: dict[str, str] = {}
                            for kp, val, _ in extract_keyed_scalars(payload):
                                vmap.setdefault(val, kp)
                            if vmap:
                                prior_resps.append((pkey, vmap, is_err))
                    pending_f = []
                else:
                    ep_idx_f += 1
                    pl, pt = extract_prompt_tokens(content)
                    prompt_lowers.append(pl)
                    norm_prompts.append(normalize_sep(pl))
                    prompt_tokens.update(pt)
            elif role == "assistant":
                calls = parse_tool_calls(content)
                if not calls:
                    continue
                t_ids: list[str] = []
                t_arg_vals: set[str] = set()
                for cname, cargs in calls:
                    tkey = local_keys.get(cname) or make_tool_id(cname, "undeclared")
                    t_ids.append(tkey)
                    for to_param, val, _ in extract_keyed_scalars(cargs):
                        t_arg_vals.add(val)
                        if not prior_resps:
                            continue
                        for pkey, vmap, is_err in prior_resps:
                            if val in vmap and pkey != tkey:
                                if not is_err and not (
                                    val.lower() in EXPANDED_BOILERPLATE
                                    or is_exogenous_v1(
                                        val, prompt_lowers, norm_prompts, prompt_tokens, prior_args
                                    )
                                ):
                                    if ep_idx_f >= 0:
                                        ep_flows[ep_idx_f].append((pkey, vmap[val], tkey, to_param))
                                break
                prior_args.update(t_arg_vals)
                pending_f = t_ids

        for ep_idx, ep in enumerate(eps):
            rounds = ep["rounds"]
            if not rounds:
                continue
            round_tool_ids = [
                [tid for tid, _ in r if tid in catalog] for r in rounds
            ]
            gold_tools = list(dict.fromkeys(tid for r in round_tool_ids for tid in r))
            if len(gold_tools) < 2:
                continue

            u_t = ep["prompt"].strip()
            prior_tools = ep["prior_tools"]
            query_text = (
                f"{u_t} [Prior active tools: {', '.join(prior_tools)}]"
                if ep["t_idx"] > 0 and prior_tools
                else u_t
            )

            # Regime 2 iterative round queries (for rounds >= 1 when L >= 2)
            iter_queries: list[str] = [query_text]
            accum_tools: list[str] = []
            accum_resp_keys: list[str] = []
            for r_idx in range(len(round_tool_ids) - 1):
                for tid in round_tool_ids[r_idx]:
                    tname = tid.rsplit("#", 1)[0]
                    if tname not in accum_tools:
                        accum_tools.append(tname)
                if r_idx < len(ep["round_responses"]):
                    for _, payload, is_err in ep["round_responses"][r_idx]:
                        if not is_err:
                            for kp in extract_output_key_types(payload).keys():
                                lk = leaf_key(kp)
                                if lk and lk not in accum_resp_keys:
                                    accum_resp_keys.append(lk)
                ctx_bits = []
                if accum_tools:
                    ctx_bits.append("used tools: " + ", ".join(accum_tools[-8:]))
                if accum_resp_keys:
                    ctx_bits.append("output keys: " + ", ".join(accum_resp_keys[:12]))
                iter_queries.append(
                    f"{query_text} [{' ; '.join(ctx_bits)}]" if ctx_bits else query_text
                )

            eval_episodes.append({
                "episode_id": f"{fname}:{row_idx}:{ep_idx}",
                "source_file": fname,
                "row_idx": row_idx,
                "ep_idx": ep_idx,
                "t_idx": ep["t_idx"],
                "raw_prompt": u_t,
                "prior_tools": prior_tools,
                "query_text": query_text,
                "iter_queries": iter_queries,
                "rounds": round_tool_ids,
                "gold_tools": gold_tools,
                "in_ep_flows": ep_flows.get(ep_idx, []),
            })

    stats = {
        "n_tools": len(catalog),
        "n_params": len(params_map),
        "n_param_keys": len(param_keys),
        "n_eligible_param_keys": len(eligible_pks),
        "n_domains": len(domains_map),
        "n_output_keys": len(output_keys),
        "n_accepts": len(accepts_edges),
        "n_has_key": len(has_key_edges),
        "n_mentions_pk": len(mentions_pk_edges),
        "n_emits": len(emits_edges),
        "n_in_domain": len(in_domain_edges),
        "n_feeds_param": len(feeds_param_map),
        "n_feeds": len(feeds_pair_map),
        "n_feeds_value_flow": sum(1 for e in feeds_pair_map.values() if e["match_kind"] == "value_flow"),
        "n_feeds_schema_match": sum(1 for e in feeds_pair_map.values() if e["match_kind"] == "schema_match"),
        "n_followed_by": len(followed_by_edges),
        "n_co_occurs": len(co_occurs_edges),
        "n_eval_multi_episodes": len(eval_episodes),
    }

    return CorpusData(
        tools=catalog,
        params=params_map,
        param_keys=param_keys,
        domains=domains_map,
        output_keys=output_keys,
        accepts_edges=accepts_edges,
        has_key_edges=has_key_edges,
        mentions_pk_edges=mentions_pk_edges,
        emits_edges=emits_edges,
        in_domain_edges=in_domain_edges,
        feeds_param_edges=list(feeds_param_map.values()),
        feeds_edges=list(feeds_pair_map.values()),
        followed_by_edges=followed_by_edges,
        co_occurs_edges=co_occurs_edges,
        eval_episodes=eval_episodes,
        stats=stats,
    )
