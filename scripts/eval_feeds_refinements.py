#!/usr/bin/env python3
"""Task 2 Pass 2: Evaluate refined FEEDS filters, IDF/key-similarity scoring, and schema_match.

Compares on 80/20 split of graphsyn.jsonl and looptool_23k_messages.jsonl:
1. V0 (Task 1 baseline): raw prompt substring + 20-word boilerplate
2. V1 (Refined prompt subtraction): word-boundary + separator-normalized prompt match +
   expanded synthetic boilerplate + error-response filtering
3. Key-level stats & confidence calibration: (producer, from_key) -> (consumer, to_param)
   scored by support count, value IDF, and leaf-key similarity
4. schema_match hybrid: how much held-out FEEDS recall is recovered by OutputKey->Param
   matching scoped to FOLLOWED_BY / same-prefix / same-category pairs (without O(N^2) blowup)
"""

from __future__ import annotations

import json
import math
import re
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from audit_feeds_precision import (
    extract_keyed_scalars,
    looks_like_error_payload,
)
from audit_to_tool_call import (
    BOILERPLATE_VALUES,
    DATA_DIR,
    canonical_schema_hash,
    extract_prompt_tokens,
    parse_tool_calls,
    parse_tool_responses,
    parse_tools_from_system,
    split_bucket,
)

OUT_DIR = Path("/home/pranay/learning/relatedb/TAG/audits")
TARGET_FILES = ["graphsyn.jsonl", "looptool_23k_messages.jsonl"]

EXPANDED_BOILERPLATE = BOILERPLATE_VALUES | {
    "default", "english", "en-us", "en-gb", "usd", "eur", "page", "limit",
    "city", "high", "medium", "low", "unknown", "n/a", "none", "auto",
    "1000", "1200", "1500", "15000", "12345", "123456", "67890",
    "1234567", "123456789", "987654321", "1234567890",
    "john doe", "jane smith", "example.com", "your_api_key",
}

GENERIC_KEYS = {
    "id", "is_id", "name", "title", "type", "status", "date", "time",
    "query", "text", "url", "value", "data", "result", "results", "key",
    "code", "message", "count", "limit", "page", "sort", "order", "format",
    "locale", "language", "lang", "country", "state", "city", "label",
}

SYNONYM_GROUPS = [
    {"symbol", "ticker", "ticker_slug", "companysymbols"},
    {"lat", "latitude", "lat1", "lat2", "queryplacevaluecoordinateslatitude"},
    {"lon", "lng", "longitude", "long", "lon1", "lon2", "queryplacevaluecoordinateslongitude"},
    {"tconst", "movie_id", "imdb_id"},
    {"hotel_id", "hotelid"},
    {"match_id", "matchid"},
    {"user_id", "userid"},
    {"location_id", "locationid", "dest_id", "dest_ids"},
    {"sku_id", "skuid"},
    {"player_id", "playerid"},
    {"media_id", "mediaid"},
]


def leaf_key(key_path: str) -> str:
    """Return normalized leaf identifier from a dotted/array key path."""
    s = key_path.replace("[]", "")
    leaf = s.split(".")[-1].lower()
    return re.sub(r"[^a-z0-9_]", "", leaf)


def key_similarity(from_key: str, to_param: str) -> float:
    """Compute [0, 1] similarity between OutputKey leaf and Param leaf."""
    a = leaf_key(from_key)
    b = leaf_key(to_param)
    if not a or not b:
        return 0.0
    if a == b:
        return 1.0
    a_flat = a.replace("_", "")
    b_flat = b.replace("_", "")
    if a_flat == b_flat:
        return 0.95
    for grp in SYNONYM_GROUPS:
        if a in grp and b in grp or a_flat in grp and b_flat in grp:
            return 0.85
    if (len(a_flat) >= 4 and a_flat in b_flat) or (len(b_flat) >= 4 and b_flat in a_flat):
        return 0.65
    ta = set(a.split("_")) - {""}
    tb = set(b.split("_")) - {""}
    if ta and tb:
        jacc = len(ta & tb) / len(ta | tb)
        if jacc > 0:
            return round(0.5 * jacc, 3)
    return 0.0


def normalize_sep(s: str) -> str:
    return re.sub(r"[-_./:]+", " ", s.lower()).strip()


def compile_prompt_cache(prompt_lowers: list[str]) -> tuple[list[str], list[str]]:
    norm_prompts = [normalize_sep(p) for p in prompt_lowers]
    return prompt_lowers, norm_prompts


def is_exogenous_v0(
    val: str, prompt_lowers: list[str], prompt_tokens: set[str], prior_args: set[str]
) -> bool:
    if val in prior_args or val in prompt_tokens:
        return True
    v_low = val.lower()
    return any(v_low in p for p in prompt_lowers)


def is_exogenous_v1(
    val: str,
    prompt_lowers: list[str],
    norm_prompts: list[str],
    prompt_tokens: set[str],
    prior_args: set[str],
) -> bool:
    if val in prior_args or val in prompt_tokens:
        return True
    v_low = val.lower()
    if any(v_low == tok.lower() for tok in prompt_tokens):
        return True
    # Word-boundary match in raw lower prompt (avoids "month" inside "monthly")
    pat = re.compile(r"(?<!\w)" + re.escape(v_low) + r"(?!\w)")
    if any(pat.search(p) for p in prompt_lowers):
        return True
    # Separator-normalized phrase match (catches "new_york" vs "New York")
    v_norm = normalize_sep(val)
    if len(v_norm) >= 4 and " " in v_norm:
        npat = re.compile(r"(?<!\w)" + re.escape(v_norm) + r"(?!\w)")
        if any(npat.search(np) for np in norm_prompts):
            return True
    return False


def tool_prefix(name: str) -> str:
    """Rough server/namespace prefix heuristic (e.g. `_for_booking_com` or `game.`)."""
    if "_for_" in name:
        return name.split("_for_", 1)[1]
    if "." in name:
        return name.split(".", 1)[0]
    if "/" in name:
        return name.split("/", 1)[0]
    return ""


def evaluate_file(fname: str) -> dict[str, Any]:
    path = DATA_DIR / fname
    rows_cache: list[tuple[int, str, dict[str, Any]]] = []

    # First pass: load & compute train-split value DF and tool metadata
    train_samples = 0
    val_df: Counter[str] = Counter()
    tool_categories: dict[tuple[str, str], str] = {}
    tool_param_names: dict[tuple[str, str], set[str]] = defaultdict(set)
    tool_output_keys: dict[tuple[str, str], set[str]] = defaultdict(set)

    with path.open("r", encoding="utf-8") as f:
        for row_idx, line in enumerate(f):
            if not line.strip():
                continue
            row = json.loads(line)
            bucket = split_bucket(row_idx)
            rows_cache.append((row_idx, bucket, row))
            messages = row.get("messages", [])

            local_keys: dict[str, tuple[str, str]] = {}
            if messages and messages[0].get("role") == "system":
                for t in parse_tools_from_system(messages[0].get("content", "")):
                    tname = str(t.get("name", ""))
                    if not tname:
                        continue
                    params = t.get("parameters")
                    tkey = (tname, canonical_schema_hash(params))
                    local_keys[tname] = tkey
                    if t.get("category") and tkey not in tool_categories:
                        tool_categories[tkey] = str(t["category"])
                    if isinstance(params, dict) and isinstance(params.get("properties"), dict):
                        tool_param_names[tkey].update(params["properties"].keys())

            if bucket != "train":
                continue
            train_samples += 1
            doc_vals: set[str] = set()
            pending: list[tuple[str, str]] = []
            for msg in messages[1:]:
                role = msg.get("role")
                content = msg.get("content", "")
                if not isinstance(content, str):
                    continue
                if role == "user":
                    resps = parse_tool_responses(content)
                    if resps:
                        for r_idx, (r_name, payload, is_json) in enumerate(resps):
                            pkey = local_keys.get(r_name) if r_name else (
                                pending[r_idx] if r_idx < len(pending) else None
                            )
                            if pkey and is_json:
                                for kp, val, _ in extract_keyed_scalars(payload):
                                    doc_vals.add(val)
                                    tool_output_keys[pkey].add(kp)
                        pending = []
                elif role == "assistant":
                    calls = parse_tool_calls(content)
                    if not calls:
                        continue
                    pending = []
                    for cname, cargs in calls:
                        tk = local_keys.get(cname) or (cname, "undeclared")
                        pending.append(tk)
                        for _, val, _ in extract_keyed_scalars(cargs):
                            doc_vals.add(val)
            for v in doc_vals:
                val_df[v] += 1

    # Second pass: extract V0, V1, V1+err_drop, and key-level FEEDS + FOLLOWED_BY
    train_v0_pairs: set[tuple[tuple[str, str], tuple[str, str]]] = set()
    train_v1_pairs: set[tuple[tuple[str, str], tuple[str, str]]] = set()
    train_v2_pairs: set[tuple[tuple[str, str], tuple[str, str]]] = set()  # V1 + no err + idf>=3.0

    train_seq_pairs: set[tuple[tuple[str, str], tuple[str, str]]] = set()

    # Keyed edge aggregation for V1 (excluding error responses)
    # (pkey, from_key, ckey, to_param) -> list of (val_idf, key_sim)
    keyed_edge_obs: dict[tuple[tuple[str, str], str, tuple[str, str], str], list[tuple[float, float]]] = defaultdict(list)

    v0_train_matches = 0
    v1_train_matches = 0
    v1_noerr_matches = 0
    v2_high_idf_matches = 0
    v1_only_kept = 0  # kept by V1 word-boundary that V0 wrongly dropped
    v1_extra_dropped = 0  # dropped by V1 expanded boilerplate / norm that V0 kept

    eval_v0_total = 0
    eval_v0_seen = 0
    eval_v1_total = 0
    eval_v1_seen = 0
    eval_v1_list: list[tuple[tuple[str, str], str, tuple[str, str], str]] = []

    # Second pass: process TRAIN rows first, then EVAL rows strictly afterwards
    # (avoids interleaved row-order bias when checking eval recall against train sets).
    train_rows = [x for x in rows_cache if x[1] == "train"]
    eval_rows = [x for x in rows_cache if x[1] != "train"]

    for row_idx, bucket, row in train_rows + eval_rows:
        messages = row.get("messages", [])
        local_keys: dict[str, tuple[str, str]] = {}
        if messages and messages[0].get("role") == "system":
            for t in parse_tools_from_system(messages[0].get("content", "")):
                tname = str(t.get("name", ""))
                if tname:
                    local_keys[tname] = (tname, canonical_schema_hash(t.get("parameters")))

        prompt_lowers: list[str] = []
        norm_prompts: list[str] = []
        prompt_tokens: set[str] = set()
        prior_args: set[str] = set()
        prior_resps: list[tuple[tuple[str, str], dict[str, str], bool]] = []
        pending: list[tuple[str, str]] = []
        prev_turn_keys: list[tuple[str, str]] = []

        for msg in messages[1:]:
            role = msg.get("role")
            content = msg.get("content", "")
            if not isinstance(content, str):
                continue
            if role == "user":
                resps = parse_tool_responses(content)
                if resps:
                    for r_idx, (r_name, payload, is_json) in enumerate(resps):
                        pkey = local_keys.get(r_name) if r_name else (
                            pending[r_idx] if r_idx < len(pending) else None
                        )
                        if pkey and is_json:
                            is_err = looks_like_error_payload(payload)
                            vmap: dict[str, str] = {}
                            for kp, val, _ in extract_keyed_scalars(payload):
                                vmap.setdefault(val, kp)
                            if vmap:
                                prior_resps.append((pkey, vmap, is_err))
                    pending = []
                else:
                    pl, pt = extract_prompt_tokens(content)
                    prompt_lowers.append(pl)
                    norm_prompts.append(normalize_sep(pl))
                    prompt_tokens.update(pt)
            elif role == "assistant":
                calls = parse_tool_calls(content)
                if not calls:
                    continue
                turn_keys: list[tuple[str, str]] = []
                turn_arg_vals: set[str] = set()
                for cname, cargs in calls:
                    tkey = local_keys.get(cname) or (cname, "undeclared")
                    turn_keys.append(tkey)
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

                        exog_v0 = is_exogenous_v0(val, prompt_lowers, prompt_tokens, prior_args)
                        in_exp_bp = val.lower() in EXPANDED_BOILERPLATE
                        exog_v1 = in_exp_bp or is_exogenous_v1(
                            val, prompt_lowers, norm_prompts, prompt_tokens, prior_args
                        )
                        df = val_df.get(val, 1)
                        idf = math.log((train_samples + 1) / (df + 1))

                        if bucket == "train":
                            if not exog_v0:
                                v0_train_matches += 1
                                train_v0_pairs.add((pkey, tkey))
                            if not exog_v1:
                                v1_train_matches += 1
                                if exog_v0:
                                    v1_only_kept += 1
                                if not is_err:
                                    v1_noerr_matches += 1
                                    train_v1_pairs.add((pkey, tkey))
                                    ks = key_similarity(from_key, to_param)
                                    keyed_edge_obs[(pkey, from_key, tkey, to_param)].append((idf, ks))
                                    if idf >= 5.0:
                                        v2_high_idf_matches += 1
                                        train_v2_pairs.add((pkey, tkey))
                            elif not exog_v0:
                                v1_extra_dropped += 1
                        else:
                            if not exog_v0:
                                eval_v0_total += 1
                                if (pkey, tkey) in train_v0_pairs:
                                    eval_v0_seen += 1
                            if not exog_v1 and not is_err:
                                eval_v1_total += 1
                                eval_v1_list.append((pkey, from_key, tkey, to_param))
                                if (pkey, tkey) in train_v1_pairs:
                                    eval_v1_seen += 1

                if bucket == "train":
                    for pk in prev_turn_keys:
                        for ck in turn_keys:
                            if pk != ck:
                                train_seq_pairs.add((pk, ck))
                prev_turn_keys = turn_keys
                prior_args.update(turn_arg_vals)
                pending = turn_keys

    # Compute confidence score per tool-pair and keyed edge
    # Tool-pair confidence = max over keyed edges of:
    #   (1 - exp(-count / 2.0)) * (0.6 * min(1.0, mean_idf / 6.0) + 0.4 * key_sim)
    pair_confidence: dict[tuple[tuple[str, str], tuple[str, str]], float] = {}
    all_keyed_scores: list[float] = []
    same_or_sim_key_edges = 0
    for (pkey, fk, tkey, tp), obs in keyed_edge_obs.items():
        cnt = len(obs)
        mean_idf = sum(x[0] for x in obs) / cnt
        ks = obs[0][1]
        if ks >= 0.65:
            same_or_sim_key_edges += 1
        supp = 1.0 - math.exp(-cnt / 2.0)
        idf_norm = min(1.0, mean_idf / 6.0)
        conf = round(supp * (0.65 * idf_norm + 0.35 * ks), 4)
        all_keyed_scores.append(conf)
        pair = (pkey, tkey)
        if conf > pair_confidence.get(pair, 0.0):
            pair_confidence[pair] = conf

    sorted_scores = sorted(pair_confidence.values())
    n_sc = len(sorted_scores)
    conf_stats = {
        "p25": sorted_scores[int(0.25 * n_sc)] if n_sc else 0.0,
        "p50": sorted_scores[int(0.50 * n_sc)] if n_sc else 0.0,
        "p75": sorted_scores[int(0.75 * n_sc)] if n_sc else 0.0,
        "p90": sorted_scores[int(0.90 * n_sc)] if n_sc else 0.0,
    }
    eval_v2_seen = sum(1 for p, _, c, _ in eval_v1_list if (p, c) in train_v2_pairs)

    # Evaluate schema_match hybrid for MISSING eval FEEDS edges (unseen in train_v1_pairs)
    # Candidate rule: (pkey, tkey) has an OutputKey->Param match with key_sim >= 0.85
    # AND either non-generic key OR scoped by (FOLLOWED_BY OR same tool prefix OR same category)
    missing_eval_edges = [e for e in eval_v1_list if (e[0], e[2]) not in train_v1_pairs]

    def schema_match_predict(pkey: tuple[str, str], tkey: tuple[str, str], allow_generic: bool, scope: str) -> bool:
        if scope == "seq" and (pkey, tkey) not in train_seq_pairs:
            return False
        if scope == "prefix":
            p1, p2 = tool_prefix(pkey[0]), tool_prefix(tkey[0])
            if not (p1 and p1 == p2):
                return False
        if scope == "seq_or_prefix":
            p1, p2 = tool_prefix(pkey[0]), tool_prefix(tkey[0])
            if (pkey, tkey) not in train_seq_pairs and not (p1 and p1 == p2):
                return False
        okeys = tool_output_keys.get(pkey, set())
        pnames = tool_param_names.get(tkey, set())
        if not okeys or not pnames:
            return False
        for ok in okeys:
            lk = leaf_key(ok)
            if not allow_generic and lk in GENERIC_KEYS:
                continue
            for pn in pnames:
                if key_similarity(ok, pn) >= 0.85:
                    return True
        return False

    # Measure recovery on missing eval edges AND candidate fanout on 500 random seen tools
    seq_recovery = sum(1 for p, _, c, _ in missing_eval_edges if (p, c) in train_seq_pairs)
    sm_seq_rec = sum(1 for p, _, c, _ in missing_eval_edges if schema_match_predict(p, c, True, "seq"))
    sm_pref_rec = sum(1 for p, _, c, _ in missing_eval_edges if schema_match_predict(p, c, True, "prefix"))
    sm_either_rec = sum(1 for p, _, c, _ in missing_eval_edges if schema_match_predict(p, c, True, "seq_or_prefix"))
    sm_nongen_either = sum(1 for p, _, c, _ in missing_eval_edges if schema_match_predict(p, c, False, "seq_or_prefix"))

    # Also measure avg predicted schema_match degree per tool under "prefix" and "seq"
    # to check false-positive edge explosion!
    active_tools = list(tool_output_keys.keys())
    sample_tools = active_tools[:300]
    prefix_groups: dict[str, list[tuple[str, str]]] = defaultdict(list)
    for tk in tool_param_names:
        pref = tool_prefix(tk[0])
        if pref:
            prefix_groups[pref].append(tk)

    sm_pref_deg = 0
    for pk in sample_tools:
        pref = tool_prefix(pk[0])
        if not pref:
            continue
        for ck in prefix_groups.get(pref, []):
            if pk != ck and schema_match_predict(pk, ck, False, "prefix"):
                sm_pref_deg += 1

    sm_seq_deg = 0
    seq_out_count = 0
    for pk, ck in train_seq_pairs:
        seq_out_count += 1
        if schema_match_predict(pk, ck, True, "seq"):
            sm_seq_deg += 1

    return {
        "file": fname,
        "train_samples": train_samples,
        "v0_train_matches": v0_train_matches,
        "v1_train_matches": v1_train_matches,
        "v1_noerr_matches": v1_noerr_matches,
        "v2_high_idf_matches": v2_high_idf_matches,
        "v1_only_kept_from_v0_drops": v1_only_kept,
        "v1_extra_dropped_from_v0_kept": v1_extra_dropped,
        "unique_train_pairs_v0": len(train_v0_pairs),
        "unique_train_pairs_v1": len(train_v1_pairs),
        "unique_train_pairs_v2_idf5": len(train_v2_pairs),
        "unique_keyed_edges_v1": len(keyed_edge_obs),
        "keyed_edges_with_key_sim_ge_065": same_or_sim_key_edges,
        "pair_confidence_quantiles": conf_stats,
        "eval_v0_recall": round(eval_v0_seen / eval_v0_total, 4) if eval_v0_total else 0.0,
        "eval_v1_recall": round(eval_v1_seen / eval_v1_total, 4) if eval_v1_total else 0.0,
        "eval_v2_idf5_recall": round(eval_v2_seen / eval_v1_total, 4) if eval_v1_total else 0.0,
        "eval_v1_total": eval_v1_total,
        "eval_v1_seen": eval_v1_seen,
        "missing_eval_edges": len(missing_eval_edges),
        "missing_recovered_by_seq_only": seq_recovery,
        "missing_recovered_by_schema_match_seq": sm_seq_rec,
        "missing_recovered_by_schema_match_prefix": sm_pref_rec,
        "missing_recovered_by_schema_match_seq_or_prefix": sm_either_rec,
        "missing_recovered_by_schema_match_nongen_seq_or_prefix": sm_nongen_either,
        "avg_schema_match_prefix_nongen_deg_per_sampled_tool": round(sm_pref_deg / max(1, len(sample_tools)), 2),
        "seq_pairs_with_schema_match": f"{sm_seq_deg}/{seq_out_count}",
    }


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    res = [evaluate_file(fn) for fn in TARGET_FILES]
    out_path = OUT_DIR / "feeds_refinement_eval.json"
    out_path.write_text(json.dumps(res, indent=2), encoding="utf-8")
    for r in res:
        print(json.dumps(r, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
