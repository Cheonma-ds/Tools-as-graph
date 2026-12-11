#!/usr/bin/env python3
"""Pre-build empirical audit for Items 2, 3, 7, and 8.

Runs a single-pass deterministic audit over graphsyn.jsonl and looptool_23k_messages.jsonl
(using strict 80/20 split: row_idx % 5 != 0 train, row_idx % 5 == 0 eval) to measure:
  - Item 2: Zero-trace schema signals (category, prefixes, description API headers,
            outputSchema, shared non-generic Params, Param-to-Tool-text hints).
  - Item 3: Exact user-turn episode counts reconciling multi-tool vs parallel-batch.
  - Item 7: Prevalence of `required: true` parameters in schemas, FEEDS_PARAM, and eval D_t.
  - Item 8: Actual train FEEDS / FOLLOWED_BY graph coverage ceiling across eval episodes,
            including within-episode vs cross-turn FOLLOWED_BY and backward vs forward direction.
"""

from __future__ import annotations

import json
import math
import random
import re
import time
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from audit_feeds_precision import extract_keyed_scalars, looks_like_error_payload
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
    tool_prefix,
)

OUT_DIR = Path("/home/pranay/learning/relatedb/TAG/audits")
TARGET_FILES = ["graphsyn.jsonl", "looptool_23k_messages.jsonl"]

RE_BELONGS_API = re.compile(r"belongs to the ([A-Za-z0-9_.\- ]+? API)\b", re.IGNORECASE)
RE_WORD_SPLIT = re.compile(r"[a-z0-9]+")


def tokenize_words(text: str) -> set[str]:
    s = re.sub(r"([a-z])([A-Z])", r"\1 \2", text or "").replace("_", " ").lower()
    return {w for w in RE_WORD_SPLIT.findall(s) if len(w) >= 2}


def extract_episodes(
    messages: list[dict[str, Any]],
    local_keys: dict[str, tuple[str, str]],
) -> list[dict[str, Any]]:
    """Split a conversation into user-turn episodes.

    An episode starts at a genuine user message (not a <tool_response>) and collects
    all assistant tool-call rounds (plus their <tool_response>s) until the next
    genuine user message.
    """
    episodes: list[dict[str, Any]] = []
    cur: dict[str, Any] | None = None
    pending_calls: list[tuple[str, str]] = []

    for msg in messages[1:]:
        role = msg.get("role")
        content = msg.get("content", "")
        if not isinstance(content, str):
            continue

        if role == "user":
            resps = parse_tool_responses(content)
            if resps:
                if cur is not None:
                    for r_idx, (r_name, payload, is_json) in enumerate(resps):
                        pkey = local_keys.get(r_name) if r_name else (
                            pending_calls[r_idx] if r_idx < len(pending_calls) else None
                        )
                        if pkey and is_json:
                            cur["responses"].append((pkey, payload, looks_like_error_payload(payload)))
                pending_calls = []
            else:
                if cur is not None:
                    episodes.append(cur)
                cur = {
                    "prompt": content,
                    "rounds": [],       # list[list[tuple[tkey, args_dict]]]
                    "responses": [],    # list[tuple[tkey, payload, is_err]]
                }
                pending_calls = []
        elif role == "assistant":
            calls = parse_tool_calls(content)
            if calls and cur is not None:
                round_items: list[tuple[tuple[str, str], Any]] = []
                round_keys: list[tuple[str, str]] = []
                for cname, cargs in calls:
                    tk = local_keys.get(cname) or (cname, "undeclared")
                    round_items.append((tk, cargs))
                    round_keys.append(tk)
                cur["rounds"].append(round_items)
                pending_calls = round_keys
            else:
                pending_calls = []

    if cur is not None:
        episodes.append(cur)
    return episodes


def audit_file(fname: str) -> dict[str, Any]:
    t0 = time.time()
    path = DATA_DIR / fname

    # Catalog & schema properties (all splits — schema catalog is global, no trace data)
    catalog: dict[tuple[str, str], dict[str, Any]] = {}
    rows_cache: list[tuple[int, str, dict[str, Any], dict[str, tuple[str, str]]]] = []

    # Value DF in train only
    train_samples = 0
    val_df: Counter[str] = Counter()

    with path.open("r", encoding="utf-8") as f:
        for row_idx, line in enumerate(f):
            if not line.strip():
                continue
            row = json.loads(line)
            bucket = split_bucket(row_idx)
            msgs = row.get("messages", [])
            local_keys: dict[str, tuple[str, str]] = {}

            if msgs and msgs[0].get("role") == "system":
                for t in parse_tools_from_system(msgs[0].get("content", "")):
                    tname = str(t.get("name", ""))
                    if not tname:
                        continue
                    params = t.get("parameters")
                    shash = canonical_schema_hash(params)
                    tkey = (tname, shash)
                    local_keys[tname] = tkey
                    if tkey not in catalog:
                        props = params.get("properties", {}) if isinstance(params, dict) and isinstance(params.get("properties"), dict) else {}
                        req_raw = params.get("required") if isinstance(params, dict) else None
                        req_set = set(str(x) for x in req_raw) if isinstance(req_raw, list) else set()
                        desc = str(t.get("description") or "")
                        cat = str(t.get("category")) if t.get("category") else ""
                        m_api = RE_BELONGS_API.search(desc)
                        api_hdr = m_api.group(1).strip().lower() if m_api else ""
                        pref = tool_prefix(tname)
                        # Also detect snake_case / camelCase leading namespace
                        first_snake = tname.split("_", 1)[0].lower() if "_" in tname else ""
                        param_leaves = {leaf_key(str(pn)) for pn in props.keys() if leaf_key(str(pn))}
                        req_leaves = {leaf_key(str(pn)) for pn in req_set if pn in props and leaf_key(str(pn))}
                        catalog[tkey] = {
                            "name": tname,
                            "desc": desc,
                            "category": cat,
                            "prefix": pref,
                            "api_hdr": api_hdr,
                            "first_snake": first_snake,
                            "has_output_schema": ("outputSchema" in t or "output_schema" in t or "returns" in t),
                            "has_required_key": isinstance(req_raw, list),
                            "has_nonempty_required": len(req_set) > 0,
                            "param_names": set(str(k) for k in props.keys()),
                            "req_param_names": req_set & set(str(k) for k in props.keys()),
                            "param_leaves": param_leaves,
                            "nongen_param_leaves": param_leaves - GENERIC_KEYS,
                            "req_leaves": req_leaves,
                            "nongen_req_leaves": req_leaves - GENERIC_KEYS,
                            "text_words": tokenize_words(f"{tname} {desc} {cat}"),
                        }

            rows_cache.append((row_idx, bucket, row, local_keys))

            if bucket == "train":
                train_samples += 1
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
                for v in doc_vals:
                    val_df[v] += 1

    # --- Item 2 & 7: Catalog-level stats ---
    n_tools = len(catalog)
    cat_groups: dict[str, int] = Counter()
    pref_groups: dict[str, int] = Counter()
    api_hdr_groups: dict[str, int] = Counter()
    snake_groups: dict[str, int] = Counter()
    nongen_param_df: Counter[str] = Counter()

    tools_with_cat = 0
    tools_with_pref = 0
    tools_with_api_hdr = 0
    tools_with_output_schema = 0
    tools_with_props = 0
    tools_with_req_key = 0
    tools_with_nonempty_req = 0
    total_params = 0
    total_req_params = 0

    for meta in catalog.values():
        if meta["category"]:
            tools_with_cat += 1
            cat_groups[meta["category"]] += 1
        if meta["prefix"]:
            tools_with_pref += 1
            pref_groups[meta["prefix"]] += 1
        if meta["api_hdr"]:
            tools_with_api_hdr += 1
            api_hdr_groups[meta["api_hdr"]] += 1
        if meta["first_snake"]:
            snake_groups[meta["first_snake"]] += 1
        if meta["has_output_schema"]:
            tools_with_output_schema += 1
        np_ = len(meta["param_names"])
        nr_ = len(meta["req_param_names"])
        if np_ > 0:
            tools_with_props += 1
        if meta["has_required_key"]:
            tools_with_req_key += 1
        if meta["has_nonempty_required"]:
            tools_with_nonempty_req += 1
        total_params += np_
        total_req_params += nr_
        for lk in meta["nongen_param_leaves"]:
            nongen_param_df[lk] += 1

    tools_with_cat_peer = sum(1 for m in catalog.values() if m["category"] and cat_groups[m["category"]] >= 2)
    tools_with_pref_peer = sum(1 for m in catalog.values() if m["prefix"] and pref_groups[m["prefix"]] >= 2)
    tools_with_api_hdr_peer = sum(1 for m in catalog.values() if m["api_hdr"] and api_hdr_groups[m["api_hdr"]] >= 2)

    # Sample 15 random graphsyn/looptool tool names & descriptions to inspect naming conventions
    rng = random.Random(42)
    sample_tools = rng.sample(list(catalog.values()), min(12, n_tools))
    sample_preview = [
        {
            "name": m["name"],
            "category": m["category"],
            "prefix": m["prefix"],
            "api_hdr": m["api_hdr"],
            "n_params": len(m["param_names"]),
            "n_req": len(m["req_param_names"]),
            "desc": m["desc"][:120],
        }
        for m in sample_tools
    ]

    # --- Build train graph (V1 FEEDS, FEEDS_PARAM, FOLLOWED_BY) & evaluate eval episodes ---
    train_tool_calls: Counter[tuple[str, str]] = Counter()
    train_feeds_pairs: dict[tuple[tuple[str, str], tuple[str, str]], float] = {}
    keyed_edge_obs: dict[tuple[tuple[str, str], str, tuple[str, str], str], list[tuple[float, float]]] = defaultdict(list)

    # Track FOLLOWED_BY both strictly within-episode AND across whole conversation
    train_follow_ep_counts: Counter[tuple[tuple[str, str], tuple[str, str]]] = Counter()
    train_follow_conv_counts: Counter[tuple[tuple[str, str], tuple[str, str]]] = Counter()
    train_out_total_ep: Counter[tuple[str, str]] = Counter()
    train_out_total_conv: Counter[tuple[str, str]] = Counter()

    train_rows = [r for r in rows_cache if r[1] == "train"]
    eval_rows = [r for r in rows_cache if r[1] != "train"]

    def process_conv_feeds(row: dict[str, Any], local_keys: dict[str, tuple[str, str]], is_train: bool):
        """Run V1 FEEDS extraction over conversation, returning per-episode flows if eval."""
        msgs = row.get("messages", [])
        prompt_lowers: list[str] = []
        norm_prompts: list[str] = []
        prompt_tokens: set[str] = set()
        prior_args: set[str] = set()
        prior_resps: list[tuple[tuple[str, str], dict[str, str], bool]] = []
        pending: list[tuple[str, str]] = []

        # Episode tracking
        cur_ep_idx = -1
        ep_flows: dict[int, list[tuple[tuple[str, str], str, tuple[str, str], str]]] = defaultdict(list)
        prev_conv_round: list[tuple[str, str]] = []
        prev_ep_round: list[tuple[str, str]] = []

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
                    cur_ep_idx += 1
                    prev_ep_round = []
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
                    if is_train:
                        train_tool_calls[tkey] += 1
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
                        in_exp_bp = val.lower() in EXPANDED_BOILERPLATE
                        exog_v1 = in_exp_bp or is_exogenous_v1(
                            val, prompt_lowers, norm_prompts, prompt_tokens, prior_args
                        )
                        if exog_v1:
                            continue
                        if is_train:
                            df = val_df.get(val, 1)
                            idf = math.log((train_samples + 1) / (df + 1))
                            ks = key_similarity(from_key, to_param)
                            keyed_edge_obs[(pkey, from_key, tkey, to_param)].append((idf, ks))
                        elif cur_ep_idx >= 0:
                            ep_flows[cur_ep_idx].append((pkey, from_key, tkey, to_param))

                if is_train:
                    for pk in prev_conv_round:
                        for ck in turn_keys:
                            if pk != ck:
                                train_follow_conv_counts[(pk, ck)] += 1
                                train_out_total_conv[pk] += 1
                    for pk in prev_ep_round:
                        for ck in turn_keys:
                            if pk != ck:
                                train_follow_ep_counts[(pk, ck)] += 1
                                train_out_total_ep[pk] += 1
                prev_conv_round = turn_keys
                prev_ep_round = turn_keys
                prior_args.update(turn_arg_vals)
                pending = turn_keys

        return ep_flows

    for _, _, row, local_keys in train_rows:
        process_conv_feeds(row, local_keys, is_train=True)

    # Aggregate train FEEDS + FEEDS_PARAM + FOLLOWED_BY
    train_feeds_param_to: dict[tuple[tuple[str, str], str], set[tuple[str, str]]] = defaultdict(set)
    train_feeds_param_req_count = 0
    train_feeds_param_opt_count = 0
    for (pkey, fk, tkey, tp), obs in keyed_edge_obs.items():
        cnt = len(obs)
        mean_idf = sum(x[0] for x in obs) / cnt
        ks = obs[0][1]
        conf = round((1.0 - math.exp(-cnt / 2.0)) * (0.65 * min(1.0, mean_idf / 6.0) + 0.35 * ks), 4)
        pair = (pkey, tkey)
        if conf > train_feeds_pairs.get(pair, 0.0):
            train_feeds_pairs[pair] = conf
        train_feeds_param_to[(tkey, tp)].add(pkey)
        cmeta = catalog.get(tkey)
        if cmeta and tp in cmeta["req_param_names"]:
            train_feeds_param_req_count += 1
        else:
            train_feeds_param_opt_count += 1

    train_feeds_adj: dict[tuple[str, str], set[tuple[str, str]]] = defaultdict(set)
    train_feeds_rev: dict[tuple[str, str], set[tuple[str, str]]] = defaultdict(set)
    for (a, b), conf in train_feeds_pairs.items():
        train_feeds_adj[a].add(b)
        train_feeds_rev[b].add(a)

    train_feeds_035_pairs = {p for p, c in train_feeds_pairs.items() if c >= 0.35}

    follow_ep_prob: dict[tuple[tuple[str, str], tuple[str, str]], float] = {
        e: cnt / max(1, train_out_total_ep[e[0]]) for e, cnt in train_follow_ep_counts.items()
    }
    follow_conv_prob: dict[tuple[tuple[str, str], tuple[str, str]], float] = {
        e: cnt / max(1, train_out_total_conv[e[0]]) for e, cnt in train_follow_conv_counts.items()
    }
    follow_ep_01 = {e for e, p in follow_ep_prob.items() if p >= 0.10}
    follow_conv_01 = {e for e, p in follow_conv_prob.items() if p >= 0.10}

    # --- Eval episode breakdown (Items 2, 3, 7, 8) ---
    ep_counts = Counter()
    seen_breakdown = Counter()

    # Item 7: D_t stats on multi-tool eval episodes
    dt_req_episodes = 0
    dt_all_episodes = 0
    dt_req_pairs_total = 0
    dt_all_pairs_total = 0

    # Item 8: Graph coverage across multi-tool & multi-hop eval episodes
    cov_multi = Counter()
    cov_multi_seen1 = Counter()
    cov_hop = Counter()
    cov_hop_seen1 = Counter()

    # Item 2: Schema-only signal coverage across multi-tool eval episodes
    schema_cov_multi = Counter()

    for _, _, row, local_keys in eval_rows:
        msgs = row.get("messages", [])
        episodes = extract_episodes(msgs, local_keys)
        ep_flows = process_conv_feeds(row, local_keys, is_train=False)

        for ep_idx, ep in enumerate(episodes):
            rounds = ep["rounds"]
            if not rounds:
                continue
            all_calls = [tk for r in rounds for tk, _ in r]
            distinct_tools = list(dict.fromkeys(all_calls))
            n_calls = len(all_calls)
            n_distinct = len(distinct_tools)
            n_rounds = len(rounds)

            ep_counts["ge_1_call"] += 1
            if n_calls >= 2:
                ep_counts["ge_2_calls"] += 1
            if n_distinct >= 2:
                ep_counts["ge_2_distinct_tools"] += 1
            if n_rounds >= 2 and n_distinct >= 2:
                ep_counts["multi_hop_L2_distinct_ge2"] += 1
            if n_rounds >= 2:
                ep_counts["multi_hop_L2_any_calls"] += 1

            has_par_round_any = any(len(r) >= 2 for r in rounds)
            has_par_round_distinct = any(len({tk for tk, _ in r}) >= 2 for r in rounds)
            if has_par_round_any:
                ep_counts["parallel_round_any_calls_ge2"] += 1
                if n_distinct >= 2:
                    ep_counts["parallel_round_AND_distinct_ge2"] += 1
                else:
                    ep_counts["parallel_round_same_tool_only"] += 1
            if has_par_round_distinct:
                ep_counts["parallel_round_distinct_tools_ge2"] += 1

            # Check P_gold and S_gold for Item 3
            flows = ep_flows.get(ep_idx, [])
            flow_tool_pairs = {(p, c) for p, _, c, _ in flows}
            p_gold_pairs: set[tuple[tuple[str, str], tuple[str, str]]] = set()
            for r in rounds:
                r_uniq = list(dict.fromkeys(tk for tk, _ in r))
                for i in range(len(r_uniq)):
                    for j in range(i + 1, len(r_uniq)):
                        a, b = r_uniq[i], r_uniq[j]
                        if (a, b) not in flow_tool_pairs and (b, a) not in flow_tool_pairs:
                            p_gold_pairs.add((a, b) if a < b else (b, a))
            if p_gold_pairs:
                ep_counts["episodes_with_P_gold_ge1"] += 1

            s_gold_pairs: set[tuple[tuple[str, str], tuple[str, str]]] = set()
            for i in range(len(rounds)):
                for j in range(i + 1, len(rounds)):
                    for a, _ in rounds[i]:
                        for b, _ in rounds[j]:
                            if a != b and ((a, b) in flow_tool_pairs or (a, b) in train_feeds_pairs):
                                s_gold_pairs.add((a, b))
            if s_gold_pairs:
                ep_counts["episodes_with_S_gold_ge1"] += 1

            # Only multi-tool episodes (|G_t| >= 2) are in primary eval
            if n_distinct < 2:
                continue

            seen1 = all(train_tool_calls[tk] >= 1 for tk in distinct_tools)
            seen3 = all(train_tool_calls[tk] >= 3 for tk in distinct_tools)
            seen_breakdown["total_multi"] += 1
            if seen1:
                seen_breakdown["seen_ge1"] += 1
            else:
                seen_breakdown["cold_start"] += 1
            if seen3:
                seen_breakdown["seen_ge3"] += 1

            # Item 7: D_t check (required vs all params)
            g_set = set(distinct_tools)
            req_deps: set[tuple[tuple[str, str], str]] = set()
            all_deps: set[tuple[tuple[str, str], str]] = set()
            # In-episode value flow
            for pkey, _, ckey, tp in flows:
                if pkey in g_set and ckey in g_set and pkey != ckey:
                    all_deps.add((ckey, tp))
                    cmeta = catalog.get(ckey)
                    if cmeta and tp in cmeta["req_param_names"]:
                        req_deps.add((ckey, tp))
            # Train-verified FEEDS_PARAM from earlier tool in episode
            seen_earlier: set[tuple[str, str]] = set()
            for r in rounds:
                for ckey, _ in r:
                    cmeta = catalog.get(ckey)
                    if cmeta:
                        for pname in cmeta["param_names"]:
                            prods = train_feeds_param_to.get((ckey, pname), set())
                            if any(p in seen_earlier and p != ckey for p in prods):
                                all_deps.add((ckey, pname))
                                if pname in cmeta["req_param_names"]:
                                    req_deps.add((ckey, pname))
                for ckey, _ in r:
                    seen_earlier.add(ckey)

            if req_deps:
                dt_req_episodes += 1
                dt_req_pairs_total += len(req_deps)
            if all_deps:
                dt_all_episodes += 1
                dt_all_pairs_total += len(all_deps)

            # Item 8: Check train graph connectivity among pairs (a != b) in G_t
            pairs_gt = [(a, b) for a in distinct_tools for b in distinct_tools if a != b]
            has_feeds_any = any(p in train_feeds_pairs for p in pairs_gt)
            has_feeds_035 = any(p in train_feeds_035_pairs for p in pairs_gt)
            has_follow_ep_any = any(p in train_follow_ep_counts for p in pairs_gt)
            has_follow_ep_01 = any(p in follow_ep_01 for p in pairs_gt)
            has_follow_conv_any = any(p in train_follow_conv_counts for p in pairs_gt)
            has_follow_conv_01 = any(p in follow_conv_01 for p in pairs_gt)
            has_union_ep_any = has_feeds_any or has_follow_ep_any
            has_union_ep_thresh = has_feeds_035 or has_follow_ep_01
            has_union_conv_thresh = has_feeds_035 or has_follow_conv_01

            # Check 2-hop via intermediate tool m in train (not necessarily in G_t)
            has_2hop_feeds = has_feeds_any
            if not has_2hop_feeds:
                for a, b in pairs_gt:
                    if train_feeds_adj.get(a, set()) & train_feeds_rev.get(b, set()):
                        has_2hop_feeds = True
                        break

            # Direction check for multi-hop: compare prompt lexical overlap of earliest vs latest tool
            p_words = tokenize_words(ep["prompt"])
            # Check Item 2 schema-only connectivity among pairs (a != b) in G_t
            has_cat_pair = False
            has_pref_pair = False
            has_apihdr_pair = False
            has_nongen_param_pair = False
            has_param_hint_pair = False
            for i in range(len(distinct_tools)):
                for j in range(i + 1, len(distinct_tools)):
                    ma = catalog.get(distinct_tools[i])
                    mb = catalog.get(distinct_tools[j])
                    if not ma or not mb:
                        continue
                    if ma["category"] and ma["category"] == mb["category"]:
                        has_cat_pair = True
                    if ma["prefix"] and ma["prefix"] == mb["prefix"]:
                        has_pref_pair = True
                    if ma["api_hdr"] and ma["api_hdr"] == mb["api_hdr"]:
                        has_apihdr_pair = True
                    if ma["nongen_param_leaves"] & mb["nongen_param_leaves"]:
                        has_nongen_param_pair = True
                    if (ma["nongen_param_leaves"] & mb["text_words"]) or (mb["nongen_param_leaves"] & ma["text_words"]):
                        has_param_hint_pair = True

            if has_cat_pair:
                schema_cov_multi["same_category"] += 1
            if has_pref_pair:
                schema_cov_multi["same_prefix"] += 1
            if has_apihdr_pair:
                schema_cov_multi["same_api_hdr"] += 1
            if has_nongen_param_pair:
                schema_cov_multi["shared_nongen_param_leaf"] += 1
            if has_param_hint_pair:
                schema_cov_multi["nongen_param_in_peer_text"] += 1
            if has_cat_pair or has_pref_pair or has_apihdr_pair or has_nongen_param_pair or has_param_hint_pair:
                schema_cov_multi["any_schema_signal"] += 1

            for target, is_target in [
                (cov_multi, True),
                (cov_multi_seen1, seen1),
                (cov_hop, n_rounds >= 2),
                (cov_hop_seen1, (n_rounds >= 2) and seen1),
            ]:
                if not is_target:
                    continue
                target["total"] += 1
                if has_feeds_any:
                    target["feeds_any"] += 1
                if has_feeds_035:
                    target["feeds_ge_035"] += 1
                if has_2hop_feeds:
                    target["feeds_1_or_2hop"] += 1
                if has_follow_ep_any:
                    target["follow_ep_any"] += 1
                if has_follow_ep_01:
                    target["follow_ep_ge_010"] += 1
                if has_follow_conv_any:
                    target["follow_conv_any"] += 1
                if has_follow_conv_01:
                    target["follow_conv_ge_010"] += 1
                if has_union_ep_any:
                    target["union_ep_any"] += 1
                if has_union_ep_thresh:
                    target["union_ep_thresh"] += 1
                if has_union_conv_thresh:
                    target["union_conv_thresh"] += 1

            # Also check direction of overlap in multi-hop (L >= 2)
            if n_rounds >= 2:
                first_tools = {tk for tk, _ in rounds[0]}
                later_tools = {tk for r in rounds[1:] for tk, _ in r} - first_tools
                if first_tools and later_tools:
                    ov_first = max(len(p_words & catalog[t]["text_words"]) for t in first_tools if t in catalog) if any(t in catalog for t in first_tools) else 0
                    ov_later = max(len(p_words & catalog[t]["text_words"]) for t in later_tools if t in catalog) if any(t in catalog for t in later_tools) else 0
                    if ov_later > ov_first:
                        cov_hop["seed_bias_later_gt_first"] += 1
                    elif ov_first > ov_later:
                        cov_hop["seed_bias_first_gt_later"] += 1
                    else:
                        cov_hop["seed_bias_tie"] += 1

    return {
        "file": fname,
        "elapsed_sec": round(time.time() - t0, 2),
        "item2_schema_signals": {
            "catalog_size": n_tools,
            "tools_with_output_schema": tools_with_output_schema,
            "tools_with_category": tools_with_cat,
            "tools_with_category_peer": tools_with_cat_peer,
            "distinct_categories": len(cat_groups),
            "tools_with_prefix": tools_with_pref,
            "tools_with_prefix_peer": tools_with_pref_peer,
            "distinct_prefixes": len(pref_groups),
            "tools_with_api_hdr": tools_with_api_hdr,
            "tools_with_api_hdr_peer": tools_with_api_hdr_peer,
            "distinct_api_hdrs": len(api_hdr_groups),
            "top_10_nongen_param_leaves": nongen_param_df.most_common(10),
            "eval_multi_tool_schema_pair_coverage": dict(schema_cov_multi),
            "sample_tools": sample_preview,
        },
        "item3_episode_counts": dict(ep_counts),
        "item7_required_params": {
            "catalog_tools": n_tools,
            "tools_with_properties": tools_with_props,
            "tools_with_required_key": tools_with_req_key,
            "tools_with_nonempty_required": tools_with_nonempty_req,
            "total_params": total_params,
            "total_required_params": total_req_params,
            "pct_required_params": round(100.0 * total_req_params / max(1, total_params), 2),
            "train_feeds_param_on_required": train_feeds_param_req_count,
            "train_feeds_param_on_optional": train_feeds_param_opt_count,
            "eval_multi_episodes_total": seen_breakdown["total_multi"],
            "eval_episodes_with_Dt_required": dt_req_episodes,
            "eval_episodes_with_Dt_all_params": dt_all_episodes,
            "eval_Dt_required_pairs": dt_req_pairs_total,
            "eval_Dt_all_param_pairs": dt_all_pairs_total,
        },
        "item8_graph_coverage": {
            "seen_breakdown": dict(seen_breakdown),
            "train_unique_feeds_pairs": len(train_feeds_pairs),
            "train_unique_feeds_ge_035": len(train_feeds_035_pairs),
            "train_unique_follow_ep_pairs": len(train_follow_ep_counts),
            "train_unique_follow_ep_ge_010": len(follow_ep_01),
            "train_unique_follow_conv_pairs": len(train_follow_conv_counts),
            "train_unique_follow_conv_ge_010": len(follow_conv_01),
            "eval_multi_tool": dict(cov_multi),
            "eval_multi_tool_seen1": dict(cov_multi_seen1),
            "eval_multi_hop_L2": dict(cov_hop),
            "eval_multi_hop_L2_seen1": dict(cov_hop_seen1),
        },
    }


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    res = {fn: audit_file(fn) for fn in TARGET_FILES}
    out_path = OUT_DIR / "pre_build_data_audit.json"
    out_path.write_text(json.dumps(res, indent=2), encoding="utf-8")
    print(json.dumps(res, indent=2))
    print(f"\nSaved to {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
