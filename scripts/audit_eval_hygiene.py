#!/usr/bin/env python3
"""Task 3 Empirical Audit: Pooled-Catalog Duplicates, BM25 Misses & error_rate Signal.

Runs on graphsyn.jsonl and looptool_23k_messages.jsonl (using Task 1/2 split row_idx % 5):
1. Catalog equivalence & near-duplicate audit across pooled (name, canonical_schema_hash) tools.
2. Pure-Python BM25 top-10 pooled-catalog retrieval spot-check on 20 multi-tool eval tasks
   per dataset to classify misses (bridge tools vs near-duplicate collisions vs true semantic).
3. Per-tool <tool_response> error_rate variance test (observed vs binomial expectation under
   uniform p), competing-tool error spread, and post-error retry/recovery behavior.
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

from audit_feeds_precision import looks_like_error_payload
from audit_to_tool_call import (
    DATA_DIR,
    canonical_schema_hash,
    parse_tool_calls,
    parse_tool_responses,
    parse_tools_from_system,
    split_bucket,
)

OUT_DIR = Path("/home/pranay/learning/relatedb/TAG/audits")
TARGET_FILES = ["graphsyn.jsonl", "looptool_23k_messages.jsonl"]

STOPWORDS = {
    "the", "a", "an", "and", "or", "for", "to", "of", "in", "on", "with", "by",
    "from", "as", "is", "are", "this", "that", "it", "be", "can", "will", "if",
    "get", "set", "api", "data", "return", "returns", "given", "specified",
    "specific", "based", "using", "used", "use", "information", "details",
}


def tokenize(text: str) -> list[str]:
    toks = re.findall(r"[a-z0-9]+", re.sub(r"([a-z])([A-Z])", r"\1 \2", text).lower())
    return [t for t in toks if len(t) >= 2 and t not in STOPWORDS]


def norm_desc(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "").strip().lower())


def param_names(tool_obj: dict[str, Any]) -> tuple[str, ...]:
    params = tool_obj.get("parameters")
    if isinstance(params, dict) and isinstance(params.get("properties"), dict):
        return tuple(sorted(str(k) for k in params["properties"].keys()))
    return ()


def tool_flat_text(tool_obj: dict[str, Any]) -> str:
    parts = [str(tool_obj.get("name", "")), str(tool_obj.get("description", ""))]
    cat = tool_obj.get("category")
    if cat:
        parts.append(str(cat))
    params = tool_obj.get("parameters")
    if isinstance(params, dict) and isinstance(params.get("properties"), dict):
        for pname, pspec in params["properties"].items():
            parts.append(str(pname))
            if isinstance(pspec, dict) and pspec.get("description"):
                parts.append(str(pspec["description"]))
    return " ".join(parts)


class SimpleBM25:
    def __init__(self, docs: list[list[str]], k1: float = 1.5, b: float = 0.75) -> None:
        self.k1 = k1
        self.b = b
        self.n_docs = len(docs)
        self.doc_lens = [len(d) for d in docs]
        self.avgdl = sum(self.doc_lens) / max(1, self.n_docs)
        self.df: Counter[str] = Counter()
        self.tf_docs: list[Counter[str]] = []
        self.postings: dict[str, list[tuple[int, int]]] = defaultdict(list)
        for doc_id, toks in enumerate(docs):
            c = Counter(toks)
            self.tf_docs.append(c)
            for term, freq in c.items():
                self.df[term] += 1
                self.postings[term].append((doc_id, freq))
        self.idf = {
            term: math.log((self.n_docs - df + 0.5) / (df + 0.5) + 1.0)
            for term, df in self.df.items()
        }

    def top_k(self, query_toks: list[str], k: int = 10) -> list[tuple[int, float]]:
        scores: dict[int, float] = defaultdict(float)
        for term in set(query_toks):
            if term not in self.postings:
                continue
            idf = self.idf[term]
            for doc_id, freq in self.postings[term]:
                dl = self.doc_lens[doc_id]
                denom = freq + self.k1 * (1.0 - self.b + self.b * dl / max(1e-9, self.avgdl))
                scores[doc_id] += idf * (freq * (self.k1 + 1.0)) / denom
        ranked = sorted(scores.items(), key=lambda x: x[1], reverse=True)
        return ranked[:k]


def jaccard(a: set[str], b: set[str]) -> float:
    if not a and not b:
        return 0.0
    return len(a & b) / len(a | b)


def audit_file(fname: str, seed: int = 42) -> dict[str, Any]:
    path = DATA_DIR / fname
    t0 = time.time()

    catalog: dict[tuple[str, str], dict[str, Any]] = {}
    name_to_ids: dict[str, list[tuple[str, str]]] = defaultdict(list)
    desc_to_ids: dict[str, list[tuple[str, str]]] = defaultdict(list)
    desc_params_to_ids: dict[tuple[str, tuple[str, ...]], list[tuple[str, str]]] = defaultdict(list)
    name_params_to_ids: dict[tuple[str, tuple[str, ...]], list[tuple[str, str]]] = defaultdict(list)

    pool_sizes: list[int] = []

    # Error stats on train split (row_idx % 5 != 0)
    tool_calls_train: Counter[tuple[str, str]] = Counter()
    tool_errors_train: Counter[tuple[str, str]] = Counter()
    post_error_action: Counter[str] = Counter()  # retry_same | switch_other | stop_or_text

    # Eval multi-tool candidates for BM25 spot-check
    eval_multi_samples: list[dict[str, Any]] = []

    with path.open("r", encoding="utf-8") as f:
        for row_idx, line in enumerate(f):
            row = json.loads(line)
            msgs = row.get("messages", [])
            if not msgs:
                continue
            sys_text = msgs[0].get("content", "") if msgs[0].get("role") == "system" else ""
            tools = parse_tools_from_system(sys_text)
            pool_sizes.append(len(tools))

            local_name_map: dict[str, tuple[str, str]] = {}
            for t in tools:
                name = t["name"]
                shash = canonical_schema_hash(t.get("parameters"))
                tid = (name, shash)
                local_name_map[name] = tid
                if tid not in catalog:
                    catalog[tid] = {
                        "tid": f"{name}#{shash}",
                        "name": name,
                        "schema_hash": shash,
                        "category": t.get("category"),
                        "description": t.get("description") or "",
                        "norm_desc": norm_desc(t.get("description") or ""),
                        "param_names": param_names(t),
                        "flat_tokens": tokenize(tool_flat_text(t)),
                        "desc_tokens": set(tokenize(f"{name} {t.get('description') or ''}")),
                    }
                    name_to_ids[name].append(tid)
                    if catalog[tid]["norm_desc"]:
                        desc_to_ids[catalog[tid]["norm_desc"]].append(tid)
                    desc_params_to_ids[(catalog[tid]["norm_desc"], catalog[tid]["param_names"])].append(tid)
                    name_params_to_ids[(name, catalog[tid]["param_names"])].append(tid)

            bucket = split_bucket(row_idx)
            # Walk conversation turns
            user_texts: list[str] = []
            called_seq: list[tuple[str, str]] = []
            pending_calls: list[tuple[str, str]] = []
            last_error_tid: tuple[str, str] | None = None

            for m in msgs[1:]:
                role = m.get("role")
                content = m.get("content", "")
                if role == "user":
                    resps = parse_tool_responses(content)
                    if resps:
                        if bucket == "train":
                            for idx, (opt_name, payload, is_json) in enumerate(resps):
                                tid = None
                                if opt_name and opt_name in local_name_map:
                                    tid = local_name_map[opt_name]
                                elif idx < len(pending_calls):
                                    tid = pending_calls[idx]
                                if tid is not None:
                                    tool_calls_train[tid] += 1
                                    is_err = looks_like_error_payload(payload) if is_json else True
                                    if is_err:
                                        tool_errors_train[tid] += 1
                                        last_error_tid = tid
                        pending_calls = []
                    else:
                        user_texts.append(content)
                elif role == "assistant":
                    calls = parse_tool_calls(content)
                    if calls:
                        turn_tids: list[tuple[str, str]] = []
                        for cname, _ in calls:
                            tid = local_name_map.get(cname, (cname, "unknown"))
                            turn_tids.append(tid)
                            called_seq.append(tid)
                        if bucket == "train" and last_error_tid is not None:
                            if any(t == last_error_tid for t in turn_tids):
                                post_error_action["retry_same"] += 1
                            else:
                                post_error_action["switch_other"] += 1
                            last_error_tid = None
                        pending_calls = turn_tids
                    else:
                        if bucket == "train" and last_error_tid is not None:
                            post_error_action["stop_or_text"] += 1
                            last_error_tid = None

            if bucket == "train" and last_error_tid is not None:
                post_error_action["stop_or_text"] += 1

            if bucket == "eval":
                uniq_called = list(dict.fromkeys(called_seq))
                if len(uniq_called) >= 2 and user_texts:
                    eval_multi_samples.append({
                        "row_idx": row_idx,
                        "prompt": user_texts[0],
                        "all_prompts": " ".join(user_texts),
                        "called_seq": [f"{t[0]}#{t[1]}" for t in called_seq],
                        "uniq_called": uniq_called,
                        "local_pool_size": len(tools),
                    })

    # 1. Duplicate stats
    same_name_multi = sum(1 for v in name_to_ids.values() if len(v) > 1)
    same_name_extra_schemas = sum(len(v) - 1 for v in name_to_ids.values() if len(v) > 1)
    same_desc_multi = sum(1 for v in desc_to_ids.values() if len(v) > 1)
    same_desc_extra = sum(len(v) - 1 for v in desc_to_ids.values() if len(v) > 1)
    same_desc_params_extra = sum(len(v) - 1 for v in desc_params_to_ids.values() if len(v) > 1)
    same_name_params_extra = sum(len(v) - 1 for v in name_params_to_ids.values() if len(v) > 1)

    pool_sorted = sorted(pool_sizes)
    pool_stats = {
        "min": pool_sorted[0],
        "p50": pool_sorted[len(pool_sorted) // 2],
        "p95": pool_sorted[int(0.95 * len(pool_sorted))],
        "max": pool_sorted[-1],
    }

    # Sample same-name differences (e.g. looptool_23k)
    same_name_examples = []
    for name, tids in list(name_to_ids.items()):
        if len(tids) > 1 and len(same_name_examples) < 5:
            same_name_examples.append({
                "name": name,
                "variants": [
                    {
                        "schema_hash": tid[1],
                        "params": list(catalog[tid]["param_names"]),
                        "desc_head": catalog[tid]["description"][:140],
                    }
                    for tid in tids[:3]
                ],
            })

    # 2. BM25 Spot Check on 20 eval multi-tool queries
    all_tids = list(catalog.keys())
    tid_to_docid = {tid: i for i, tid in enumerate(all_tids)}
    bm25 = SimpleBM25([catalog[tid]["flat_tokens"] for tid in all_tids])

    rng = random.Random(seed)
    sampled_eval = rng.sample(eval_multi_samples, min(20, len(eval_multi_samples)))

    spot_checks = []
    total_gold_tools = 0
    bm25_hits_at_10 = 0
    bm25_hits_at_20 = 0
    miss_categories = Counter()
    full_chain_hits_10 = 0

    for samp in sampled_eval:
        q_toks = tokenize(samp["prompt"])
        top20 = bm25.top_k(q_toks, k=20)
        top10_ids = [all_tids[doc_id] for doc_id, _ in top20[:10]]
        top20_ids = [all_tids[doc_id] for doc_id, _ in top20]
        top10_set = set(top10_ids)
        top20_set = set(top20_ids)

        gold = [t for t in samp["uniq_called"] if t in catalog]
        total_gold_tools += len(gold)
        hits10 = sum(1 for g in gold if g in top10_set)
        hits20 = sum(1 for g in gold if g in top20_set)
        bm25_hits_at_10 += hits10
        bm25_hits_at_20 += hits20
        if gold and hits10 == len(gold):
            full_chain_hits_10 += 1

        missed_details = []
        for idx, g in enumerate(gold):
            if g in top10_set:
                continue
            g_info = catalog[g]
            # Check if a near-duplicate landed in top10
            best_sim = 0.0
            best_cand = None
            same_name_in_top10 = False
            for c in top10_ids:
                c_info = catalog[c]
                if c_info["name"] == g_info["name"]:
                    same_name_in_top10 = True
                sim = jaccard(g_info["desc_tokens"], c_info["desc_tokens"])
                if sim > best_sim:
                    best_sim = sim
                    best_cand = c_info["tid"]
            # Check lexical overlap between prompt and missed tool name/desc
            prompt_overlap = len(set(q_toks) & g_info["desc_tokens"])
            if same_name_in_top10 or best_sim >= 0.65:
                mcat = "near_duplicate_collision"
            elif prompt_overlap <= 1:
                mcat = "low_lexical_or_bridge"
            else:
                mcat = "semantic_or_ranking_miss"
            miss_categories[mcat] += 1
            missed_details.append({
                "gold": g_info["tid"],
                "gold_desc_head": g_info["description"][:110],
                "miss_category": mcat,
                "prompt_overlap_tokens": prompt_overlap,
                "best_top10_jaccard": round(best_sim, 3),
                "best_top10_cand": best_cand,
                "same_name_in_top10": same_name_in_top10,
            })

        spot_checks.append({
            "row_idx": samp["row_idx"],
            "prompt_head": samp["prompt"][:160],
            "gold_count": len(gold),
            "hits_at_10": hits10,
            "hits_at_20": hits20,
            "top5_retrieved": [catalog[t]["tid"] for t in top10_ids[:5]],
            "missed_in_top10": missed_details,
        })

    # 3. Error rate distribution & variance test (tools with >= 5 train calls)
    eval_err_tools = [
        (tid, tool_calls_train[tid], tool_errors_train[tid], tool_errors_train[tid] / tool_calls_train[tid])
        for tid in tool_calls_train
        if tool_calls_train[tid] >= 5
    ]
    rates = [r for _, _, _, r in eval_err_tools]
    n_ge5 = len(eval_err_tools)
    total_c_ge5 = sum(c for _, c, _, _ in eval_err_tools)
    total_e_ge5 = sum(e for _, _, e, _ in eval_err_tools)
    p_pool = total_e_ge5 / max(1, total_c_ge5)
    mean_rate = sum(rates) / max(1, n_ge5)
    obs_var = sum((r - mean_rate) ** 2 for r in rates) / max(1, n_ge5)
    # Under H0: each tool i has true error_rate = p_pool, E[(r_i - p)^2] = p*(1-p)/n_i
    exp_binom_var = sum(p_pool * (1.0 - p_pool) / c for _, c, _, _ in eval_err_tools) / max(1, n_ge5)

    buckets = Counter()
    for r in rates:
        if r == 0.0:
            buckets["0%"] += 1
        elif r <= 0.20:
            buckets["(0%, 20%]"] += 1
        elif r <= 0.50:
            buckets["(20%, 50%]"] += 1
        else:
            buckets[">50%"] += 1

    # Check competing alternatives (same name OR same (category/prefix) + desc Jaccard >= 0.5)
    # Group by (first 3 content tokens of desc) as fast candidate blocking
    block_groups: dict[tuple[str, ...], list[tuple[str, str]]] = defaultdict(list)
    for tid, c, e, r in eval_err_tools:
        toks = tuple(sorted(catalog[tid]["desc_tokens"])[:3])
        if len(toks) >= 2:
            block_groups[toks].append(tid)

    competing_pairs = 0
    contrasting_pairs_20pp = 0
    contrasting_examples = []
    seen_pairs: set[tuple[tuple[str, str], tuple[str, str]]] = set()

    for tids in list(name_to_ids.values()) + list(block_groups.values()):
        cands = [t for t in tids if tool_calls_train[t] >= 5]
        if len(cands) < 2 or len(cands) > 25:
            continue
        for i in range(len(cands)):
            for j in range(i + 1, len(cands)):
                a, b = cands[i], cands[j]
                pair = (a, b) if a < b else (b, a)
                if pair in seen_pairs:
                    continue
                if catalog[a]["name"] != catalog[b]["name"]:
                    if jaccard(catalog[a]["desc_tokens"], catalog[b]["desc_tokens"]) < 0.5:
                        continue
                seen_pairs.add(pair)
                competing_pairs += 1
                ra = tool_errors_train[a] / tool_calls_train[a]
                rb = tool_errors_train[b] / tool_calls_train[b]
                if abs(ra - rb) >= 0.20:
                    contrasting_pairs_20pp += 1
                    if len(contrasting_examples) < 5:
                        contrasting_examples.append({
                            "tool_a": catalog[a]["tid"],
                            "calls_a": tool_calls_train[a],
                            "err_a": round(ra, 3),
                            "tool_b": catalog[b]["tid"],
                            "calls_b": tool_calls_train[b],
                            "err_b": round(rb, 3),
                        })

    return {
        "file": fname,
        "elapsed_sec": round(time.time() - t0, 2),
        "catalog_size": len(catalog),
        "unique_names": len(name_to_ids),
        "pool_size_per_sample": pool_stats,
        "duplicates": {
            "names_with_multiple_schemas": same_name_multi,
            "extra_schemas_sharing_name": same_name_extra_schemas,
            "extra_tools_sharing_exact_name_and_param_names": same_name_params_extra,
            "descs_with_multiple_tools": same_desc_multi,
            "extra_tools_sharing_exact_norm_desc": same_desc_extra,
            "extra_tools_sharing_exact_desc_and_param_names": same_desc_params_extra,
            "same_name_examples": same_name_examples,
        },
        "bm25_spot_check": {
            "eval_multi_tool_pool_size": len(eval_multi_samples),
            "sampled_queries": len(sampled_eval),
            "total_gold_tools": total_gold_tools,
            "tool_recall_at_10": round(bm25_hits_at_10 / max(1, total_gold_tools), 4),
            "tool_recall_at_20": round(bm25_hits_at_20 / max(1, total_gold_tools), 4),
            "full_chain_recall_at_10": round(full_chain_hits_10 / max(1, len(sampled_eval)), 4),
            "miss_categories": dict(miss_categories),
            "samples": spot_checks,
        },
        "error_rate_audit": {
            "tools_ge_5_train_calls": n_ge5,
            "pooled_error_rate": round(p_pool, 4),
            "mean_tool_error_rate": round(mean_rate, 4),
            "observed_std": round(math.sqrt(obs_var), 4),
            "expected_binomial_std_under_uniform_p": round(math.sqrt(exp_binom_var), 4),
            "variance_ratio_obs_over_expected": round(obs_var / max(1e-9, exp_binom_var), 2),
            "rate_buckets": dict(buckets),
            "post_error_action_in_train": dict(post_error_action),
            "competing_similar_pairs_ge5_calls": competing_pairs,
            "contrasting_pairs_diff_ge_20pp": contrasting_pairs_20pp,
            "contrasting_examples": contrasting_examples,
        },
    }


def main() -> None:
    results = {}
    for fname in TARGET_FILES:
        res = audit_file(fname)
        results[fname] = res
        print(f"=== {fname} ({res['elapsed_sec']}s) ===")
        print("  Catalog:", res["catalog_size"], "Unique names:", res["unique_names"])
        print("  Duplicates:", json.dumps(res["duplicates"], indent=2)[:600])
        b = res["bm25_spot_check"]
        print(f"  BM25@10 tool recall: {b['tool_recall_at_10']} | @20: {b['tool_recall_at_20']} | FullChain@10: {b['full_chain_recall_at_10']}")
        print("  Miss categories:", b["miss_categories"])
        e = res["error_rate_audit"]
        print(f"  Error rate (tools>=5): pooled={e['pooled_error_rate']} obs_std={e['observed_std']} exp_std={e['expected_binomial_std_under_uniform_p']} var_ratio={e['variance_ratio_obs_over_expected']}")
        print("  Buckets:", e["rate_buckets"], "Post-error:", e["post_error_action_in_train"])
        print("  Competing pairs:", e["competing_similar_pairs_ge5_calls"], "Contrasting >=20pp:", e["contrasting_pairs_diff_ge_20pp"])

    out_json = OUT_DIR / "eval_hygiene_audit.json"
    out_json.write_text(json.dumps(results, indent=2), encoding="utf-8")
    print(f"\nSaved JSON to {out_json}")


if __name__ == "__main__":
    main()
