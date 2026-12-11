#!/usr/bin/env python3
"""Phase 3/4 Evaluation Harness for Tools as Graphs (TAG) on Relate v1.6.0.

Evaluates Regime 1 single-shot retrieval (FDR-Flat, FDR-Trace, Schema-Only TAG,
Trace-Enriched TAG) and Regime 2 multi-turn retrieval (FDR-Iterative) over pooled
catalogs (`graphsyn`: 14,730 tools; `looptool_23k`: 21,468 tools) using precomputed
BAAI/bge-small-en-v1.5 .npz caches and persistent HTTP Query API v2 connections.
"""

from __future__ import annotations

import argparse
import json
import os
import statistics
import subprocess
import time
from collections import defaultdict
from pathlib import Path
from typing import Any

# Use local cached tiktoken BPE files when offline.
os.environ.setdefault("TIKTOKEN_CACHE_DIR", str(Path.home() / ".cache" / "tiktoken"))

import numpy as np
import tiktoken

from audit_eval_hygiene import jaccard, tokenize
from tag_common import (
    CACHE_DIR,
    DATASET_FILES,
    EMBED_DIM,
    REPO_ROOT,
    STORES_DIR,
    CorpusData,
    RelateClient,
    free_port,
    parse_corpus_split,
    sanitize_ft_query,
    wait_for_http,
)

AUDITS_DIR = REPO_ROOT / "audits"

# ---------------------------------------------------------------------------
# Fixed Shared Hyperparameters (locked across both datasets; no per-dataset tuning)
# ---------------------------------------------------------------------------
PARAMS: dict[str, Any] = {
    "k_vec": 80,
    "k_ft": 80,
    "pool_limit": 80,
    "hot_k_vec": 30,
    "hot_m_seeds": 8,
    "w_vec": 0.7,
    "w_ft": 0.3,
    "freq_alpha": 0.02,
    "max_error_rate": 0.50,
    "err_tiebreak": 0.05,
    "m_seeds": 8,
    "seed_decay": 0.25,
    "k_bridges": 45,
    "k_cold": 40,
    "min_feeds_conf": 0.36,  # Isolates trace-verified value_flow (>0.35) from schema_match (<=0.35)
    "min_follow_prob": 0.10,
    "min_co_prob": 0.10,
    "warn_err": 0.30,
    "alt_sim_min": 0.92,
    "alt_dup_sim_min": 0.96,
    "alt_dup_desc_jacc": 0.75,
    "alt_dup_name_jacc": 0.50,
    "max_param_df": 50,
    "anchor_k": 2,
    "w_q2": 0.85,
    "g_sat_q2": 0.06,
    "w_q2_qsim": 0.25,
    "w_q5": 0.85,
    "g_sat_q5": 0.35,
    "w_q5_qsim": 0.25,
    "min_q5_qsim": 0.80,
    "q3_inject_after": 8,
    "max_q3_inject": 2,
}

# ---------------------------------------------------------------------------
# Parameterized Relate v1.6.0 Cypher Queries (docs/tag_queries.md v1.04)
# ---------------------------------------------------------------------------
Q1A_VEC = """
CALL db.index.vector.queryNodes('tool_vec', $k_vec, $query_vec) YIELD node AS t, score
RETURN t.id AS tool_id, t.name AS name, score AS seed_score
ORDER BY seed_score DESC
LIMIT $limit
"""

Q1A_HYBRID = """
CALL {
  CALL db.index.vector.queryNodes('tool_vec', $k_vec, $query_vec) YIELD node, score
  RETURN node AS t, score * $w_vec AS part_score
  UNION ALL
  CALL db.index.fulltext.queryNodes('tool_ft', $safe_query_text, {limit: $k_ft}) YIELD node, score
  RETURN node AS t, (score / (1.0 + score)) * $w_ft AS part_score
}
WITH t, sum(part_score) AS seed_score
ORDER BY seed_score DESC
LIMIT $limit
RETURN t.id AS tool_id, t.name AS name, seed_score
"""

Q1B_VEC = """
CALL db.index.vector.queryNodes('tool_vec', $k_vec, $query_vec) YIELD node AS t, score
WITH t, score * (1.0 + $freq_alpha * log(1.0 + coalesce(t.call_count, 0))) AS seed_score
ORDER BY seed_score DESC
LIMIT $limit
RETURN t.id AS tool_id, t.name AS name, t.error_rate AS error_rate, t.call_count AS call_count, seed_score
"""

Q1B_HYBRID = """
CALL {
  CALL db.index.vector.queryNodes('tool_vec', $k_vec, $query_vec) YIELD node, score
  RETURN node AS t, score * $w_vec AS part_score
  UNION ALL
  CALL db.index.fulltext.queryNodes('tool_trace_ft', $safe_query_text, {limit: $k_ft}) YIELD node, score
  RETURN node AS t, (score / (1.0 + score)) * $w_ft AS part_score
}
WITH t, sum(part_score) AS raw_score
WITH t, raw_score * (1.0 + $freq_alpha * log(1.0 + coalesce(t.call_count, 0))) AS seed_score
ORDER BY seed_score DESC
LIMIT $limit
RETURN t.id AS tool_id, t.name AS name, t.error_rate AS error_rate, t.call_count AS call_count, seed_score
"""

Q1C_VEC = """
CALL db.index.vector.queryNodes('tool_vec', $k_vec, $query_vec) YIELD node AS t, score
WITH t, score * (1.0 + $freq_alpha * log(1.0 + coalesce(t.call_count, 0))) AS fdr_trace_score
ORDER BY fdr_trace_score DESC
LIMIT $limit
RETURN t.id AS tool_id, t.name AS name, fdr_trace_score
"""

Q1C_HYBRID = """
CALL {
  CALL db.index.vector.queryNodes('tool_vec', $k_vec, $query_vec) YIELD node, score
  RETURN node AS t, score * $w_vec AS part_score
  UNION ALL
  CALL db.index.fulltext.queryNodes('tool_trace_ft', $safe_query_text, {limit: $k_ft}) YIELD node, score
  RETURN node AS t, (score / (1.0 + score)) * $w_ft AS part_score
}
WITH t, sum(part_score) AS raw_score
WITH t, raw_score * (1.0 + $freq_alpha * log(1.0 + coalesce(t.call_count, 0))) AS fdr_trace_score
ORDER BY fdr_trace_score DESC
LIMIT $limit
RETURN t.id AS tool_id, t.name AS name, fdr_trace_score
"""

Q2_EXPAND = """
UNWIND $seeds AS s
MATCH (seed:Tool {id: s.id})
CALL (seed) {
  MATCH (prod:Tool)-[r:FEEDS|FOLLOWED_BY]->(seed)
  WHERE prod.id <> seed.id
    AND coalesce(prod.error_rate, 0.0) <= $max_error_rate
    AND ((type(r) = 'FEEDS' AND r.confidence >= $min_feeds_conf)
      OR (type(r) = 'FOLLOWED_BY' AND r.cond_prob >= $min_follow_prob))
  RETURN prod AS cand,
         CASE WHEN type(r) = 'FEEDS' THEN r.confidence ELSE r.cond_prob * 0.75 END AS w
  UNION ALL
  MATCH (p2:Tool)-[r2:FEEDS|FOLLOWED_BY]->(mid:Tool)-[r1:FEEDS|FOLLOWED_BY]->(seed)
  WHERE p2.id <> seed.id AND p2.id <> mid.id
    AND coalesce(p2.error_rate, 0.0) <= $max_error_rate
    AND ((type(r1) = 'FEEDS' AND r1.confidence >= $min_feeds_conf)
      OR (type(r1) = 'FOLLOWED_BY' AND r1.cond_prob >= $min_follow_prob))
    AND ((type(r2) = 'FEEDS' AND r2.confidence >= $min_feeds_conf)
      OR (type(r2) = 'FOLLOWED_BY' AND r2.cond_prob >= $min_follow_prob))
  RETURN p2 AS cand,
         (CASE WHEN type(r1) = 'FEEDS' THEN r1.confidence ELSE r1.cond_prob * 0.75 END)
         * (CASE WHEN type(r2) = 'FEEDS' THEN r2.confidence ELSE r2.cond_prob * 0.75 END) AS w
  UNION ALL
  MATCH (seed)-[r:FEEDS|FOLLOWED_BY]->(nxt:Tool)
  WHERE nxt.id <> seed.id
    AND coalesce(nxt.error_rate, 0.0) <= $max_error_rate
    AND ((type(r) = 'FEEDS' AND r.confidence >= $min_feeds_conf)
      OR (type(r) = 'FOLLOWED_BY' AND r.cond_prob >= $min_follow_prob))
  RETURN nxt AS cand,
         0.85 * (CASE WHEN type(r) = 'FEEDS' THEN r.confidence ELSE r.cond_prob * 0.75 END) AS w
  UNION ALL
  MATCH (seed)-[c:CO_OCCURS]-(peer:Tool)
  WHERE peer.id <> seed.id
    AND coalesce(peer.error_rate, 0.0) <= $max_error_rate
    AND c.cond_prob >= $min_co_prob
  RETURN peer AS cand, 0.70 * c.cond_prob AS w
}
WITH s, cand, max(w) AS per_seed_w
WITH cand,
     sum(s.weight * per_seed_w) AS raw_bridge_score,
     count(DISTINCT s.id) AS seed_support,
     vector.similarity.cosine(cand.embedding, $query_vec) AS query_sim
WITH cand,
     raw_bridge_score,
     seed_support,
     query_sim,
     raw_bridge_score * (CASE WHEN query_sim > 0.5 THEN (query_sim - 0.5) ELSE 0.05 END) AS bridge_score
ORDER BY bridge_score DESC
LIMIT $k_bridges
RETURN cand.id AS tool_id, cand.name AS name, cand.error_rate AS error_rate,
       cand.call_count AS call_count, bridge_score, raw_bridge_score, seed_support, query_sim
"""

Q2_SHORTEST = """
MATCH p = SHORTEST 1 (src:Tool {id: $src_id})-[r:FEEDS|FOLLOWED_BY WHERE
  (type(r) = 'FEEDS' AND r.confidence >= $min_feeds_conf)
  OR (type(r) = 'FOLLOWED_BY' AND r.cond_prob >= $min_follow_prob)
]->+(dst:Tool {id: $dst_id})
RETURN [n IN nodes(p) | n.id] AS chain_ids
"""

Q3_PRODUCER_GAPS = """
UNWIND $selected_ids AS cid
MATCH (cand:Tool {id: cid})-[:ACCEPTS]->(req:Param {required: true})
WHERE NOT EXISTS {
  MATCH (sup:Tool)-[:EMITS]->(:OutputKey)-[fp_ex:FEEDS_PARAM]->(req)
  WHERE sup.id IN $selected_ids AND sup.id <> cand.id AND fp_ex.confidence >= $min_feeds_conf
}
OPTIONAL MATCH (prod:Tool)-[:EMITS]->(ok:OutputKey)-[fp:FEEDS_PARAM]->(req)
WHERE prod.id <> cand.id
  AND coalesce(prod.error_rate, 0.0) <= $max_error_rate
  AND fp.confidence >= $min_feeds_conf
WITH cand, req, prod, ok, fp
ORDER BY fp.confidence DESC
RETURN cand.id AS target_tool,
       req.name AS missing_param,
       req.json_type AS param_type,
       [x IN collect({
         producer_id: prod.id,
         from_key: ok.key_path,
         match_kind: fp.match_kind,
         confidence: fp.confidence,
         error_rate: prod.error_rate
       }) WHERE x.producer_id IS NOT NULL][0..5] AS candidate_producers
"""

Q4_BATCH_AND_ALTS = """
WITH $selected_ids AS sel
UNWIND sel AS tid
MATCH (t:Tool {id: tid})
WITH sel, t,
     COUNT {
       MATCH (up:Tool)-[f:FEEDS]->(t)
       WHERE up.id IN sel AND up.id <> t.id AND f.confidence >= $min_feeds_conf
     } AS in_deg
OPTIONAL MATCH (t)-[e:FEEDS|FOLLOWED_BY]->(nxt:Tool)
WHERE nxt.id IN sel AND nxt.id <> t.id
OPTIONAL MATCH (t)-[:IN_DOMAIN]->(:Domain)<-[:IN_DOMAIN]-(alt:Tool)
WHERE alt.id <> t.id
  AND coalesce(t.call_count, 0) >= 5
  AND coalesce(t.error_rate, 0.0) >= $warn_err
  AND coalesce(alt.error_rate, 1.0) + 0.15 < t.error_rate
  AND alt.call_count >= 5
  AND vector.similarity.cosine(t.embedding, alt.embedding) >= $alt_sim_min
WITH t, in_deg,
     [x IN collect(DISTINCT {to: nxt.id, rel: type(e), conf: coalesce(e.confidence, e.cond_prob)}) WHERE x.to IS NOT NULL] AS out_edges,
     [a IN collect(DISTINCT {id: alt.id, name: alt.name, err: alt.error_rate, calls: alt.call_count, sim: vector.similarity.cosine(t.embedding, alt.embedding)}) WHERE a.id IS NOT NULL][0..5] AS healthier_alts
RETURN t.id AS tool_id,
       t.name AS name,
       t.error_rate AS error_rate,
       t.call_count AS call_count,
       in_deg,
       CASE WHEN in_deg = 0 THEN 'batch_0_parallel' ELSE 'dependent' END AS exec_stage,
       out_edges,
       healthier_alts
ORDER BY in_deg ASC, coalesce(t.error_rate, 0.0) ASC
"""

# Strict zero-trace Q5: omits trace-mined OutputKey FEEDS_PARAM branch when catalogs have 0% outputSchema.
Q5_SCHEMA_ONLY = """
UNWIND $seeds AS s
MATCH (seed:Tool {id: s.id})
CALL (seed) {
  MATCH (seed)-[:IN_DOMAIN]->(d:Domain)<-[:IN_DOMAIN]-(peer:Tool)
  WHERE peer.id <> seed.id
  RETURN peer, 1.0 AS struct_w, 'domain:' + d.id AS reason
  UNION ALL
  MATCH (seed)-[:ACCEPTS]->(:Param {required: true})-[:HAS_KEY]->(pk:ParamKey)<-[:MENTIONS_PARAM_KEY]-(peer:Tool)
  WHERE peer.id <> seed.id AND NOT pk.is_generic AND pk.df <= $max_param_df
  RETURN peer, 0.8 / log(1.0 + pk.df) AS struct_w, 'mentions:' + pk.id AS reason
  UNION ALL
  MATCH (seed)-[:ACCEPTS]->(:Param)-[:HAS_KEY]->(pk:ParamKey)<-[:HAS_KEY]-(:Param)<-[:ACCEPTS]-(peer:Tool)
  WHERE peer.id <> seed.id AND NOT pk.is_generic AND pk.df <= $max_param_df
  RETURN peer, 0.6 / log(1.0 + pk.df) AS struct_w, 'shared_param:' + pk.id AS reason
}
WITH s, peer, max(struct_w) AS per_seed_w, head(collect(DISTINCT reason)) AS top_reason
WITH peer,
     max(s.weight * per_seed_w) AS max_sw,
     sum(s.weight * per_seed_w) AS raw_struct_score,
     count(DISTINCT s.id) AS seed_support,
     collect(DISTINCT top_reason)[0..3] AS reasons,
     vector.similarity.cosine(peer.embedding, $query_vec) AS query_sim
WITH peer, max_sw, raw_struct_score, seed_support, reasons, query_sim,
     (0.5 * max_sw + 0.5 * (raw_struct_score / (1.0 + raw_struct_score)))
     * (CASE WHEN query_sim > 0.5 THEN (query_sim - 0.5) ELSE 0.05 END) AS cold_start_score
ORDER BY cold_start_score DESC
LIMIT $k_cold
RETURN peer.id AS peer_id, peer.name AS name, cold_start_score,
       raw_struct_score, max_sw, seed_support, query_sim, reasons
"""


# ---------------------------------------------------------------------------
# Runtime & Embedding Helpers
# ---------------------------------------------------------------------------
def _start_relate_serve(rl_path: Path) -> tuple[subprocess.Popen[str], RelateClient]:
    port = free_port()
    cmd = [
        "relate",
        "serve",
        "--database",
        str(rl_path),
        "--http",
        str(port),
        "--auth",
        "relate:eval",
        "--read-only",
        "--preview",
        "ontology",
    ]
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    base_url = f"http://127.0.0.1:{port}"
    try:
        wait_for_http(f"{base_url}/", timeout_s=30.0)
    except Exception:
        proc.terminate()
        stdout, stderr = proc.communicate(timeout=10)
        raise RuntimeError(f"relate serve failed on {rl_path}:\n{stdout}\n{stderr}")
    return proc, RelateClient(base_url, auth=("relate", "eval"), timeout=60.0)


def _load_eval_embeddings(
    dataset: str, cache_dir: Path, eval_episodes: list[dict[str, Any]]
) -> tuple[dict[str, list[float]], dict[str, list[float]]]:
    npz_path = cache_dir / f"{dataset}_eval_embeddings.npz"
    if not npz_path.exists():
        raise FileNotFoundError(f"Missing {npz_path}; run precompute_embeddings.py first.")
    data = np.load(npz_path, allow_pickle=False)
    ep_ids = [str(x) for x in data["episode_ids"].tolist()]
    q_vecs = data["query_embeddings"]
    if q_vecs.ndim != 2 or q_vecs.shape[1] != EMBED_DIM or not np.all(np.isfinite(q_vecs)):
        raise RuntimeError(f"Invalid query_embeddings in {npz_path}: {q_vecs.shape}")
    ep_vec_map = {eid: q_vecs[i].tolist() for i, eid in enumerate(ep_ids)}

    iter_keys = [str(x) for x in data["iter_keys"].tolist()]
    iter_vecs = data["iter_embeddings"]
    if len(iter_keys) > 0 and (iter_vecs.ndim != 2 or iter_vecs.shape[1] != EMBED_DIM or not np.all(np.isfinite(iter_vecs))):
        raise RuntimeError(f"Invalid iter_embeddings in {npz_path}: {iter_vecs.shape}")
    iter_vec_map = {k: iter_vecs[i].tolist() for i, k in enumerate(iter_keys)}

    for ep in eval_episodes:
        eid = ep["episode_id"]
        if eid not in ep_vec_map:
            raise KeyError(f"Missing eval embedding for episode {eid}")
        if len(ep["rounds"]) >= 2:
            for r_idx in range(1, len(ep["iter_queries"])):
                ik = f"{eid}::r{r_idx}"
                if ik not in iter_vec_map:
                    raise KeyError(f"Missing Regime-2 iter embedding for {ik}")
    return ep_vec_map, iter_vec_map


def _compute_tool_tokens(corpus: CorpusData) -> tuple[dict[str, int], int]:
    enc = tiktoken.get_encoding("cl100k_base")
    tok_map: dict[str, int] = {}
    for tid, tmeta in corpus.tools.items():
        s = json.dumps(tmeta["raw_tool"], ensure_ascii=False, separators=(",", ":"))
        tok_map[tid] = len(enc.encode(s))
    return tok_map, sum(tok_map.values())


def _pack_budget(ranked_ids: list[str], tok_map: dict[str, int], budget: int) -> tuple[list[str], int]:
    chosen: list[str] = []
    used = 0
    for tid in ranked_ids:
        t_tok = tok_map.get(tid, 0)
        if used + t_tok > budget:
            continue
        chosen.append(tid)
        used += t_tok
    return chosen, used


def _pct(vals: list[float], p: float) -> float:
    if not vals:
        return 0.0
    s = sorted(vals)
    idx = min(len(s) - 1, int(round(p * (len(s) - 1))))
    return round(s[idx], 2)


# ---------------------------------------------------------------------------
# Ground Truth & Cohort Preparation (eval_protocol.md v1.01)
# ---------------------------------------------------------------------------
def _build_contrasting_clusters(corpus: CorpusData) -> tuple[dict[str, list[str]], set[str]]:
    """Identify competing low-error (<=0.10) vs high-error (>=0.30) tool clusters (>=5 train calls)."""
    name_to_ids: dict[str, list[str]] = defaultdict(list)
    block_groups: dict[tuple[str, ...], list[str]] = defaultdict(list)
    desc_toks: dict[str, set[str]] = {}
    for tid, tmeta in corpus.tools.items():
        dtoks = set(tokenize(f"{tmeta['name']} {tmeta['description']}"))
        desc_toks[tid] = dtoks
        if tmeta["call_count"] >= 5 and tmeta["error_rate"] is not None:
            name_to_ids[tmeta["name"]].append(tid)
            btoks = tuple(sorted(dtoks)[:3])
            if len(btoks) >= 2:
                block_groups[btoks].append(tid)

    high_to_lows: dict[str, list[str]] = defaultdict(list)
    seen_pairs: set[tuple[str, str]] = set()
    for grp in list(name_to_ids.values()) + list(block_groups.values()):
        if len(grp) < 2 or len(grp) > 25:
            continue
        for i in range(len(grp)):
            for j in range(i + 1, len(grp)):
                a, b = grp[i], grp[j]
                pk = (a, b) if a < b else (b, a)
                if pk in seen_pairs:
                    continue
                if corpus.tools[a]["name"] != corpus.tools[b]["name"]:
                    if jaccard(desc_toks[a], desc_toks[b]) < 0.5:
                        continue
                seen_pairs.add(pk)
                ea = corpus.tools[a]["error_rate"]
                eb = corpus.tools[b]["error_rate"]
                if min(ea, eb) <= 0.10 and max(ea, eb) >= 0.30:
                    low_t, high_t = (a, b) if ea < eb else (b, a)
                    high_to_lows[high_t].append(low_t)

    contr_tools = set(high_to_lows.keys()) | {lt for lows in high_to_lows.values() for lt in lows}
    return dict(high_to_lows), contr_tools


def _prepare_eval_truth(corpus: CorpusData) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Build deterministic episode truth records and verify audited cohort counts."""
    # Train-verified FEEDS_PARAM only (value_flow) for D_t ground truth, matching pre_build_data_audit.
    train_feeds_param_to: dict[tuple[str, str], set[str]] = defaultdict(set)
    for fp in corpus.feeds_param_edges:
        if fp["match_kind"] != "value_flow":
            continue
        prod_tid = fp["src_ok"].split("::out::", 1)[0]
        cons_tid, pname = fp["dst_param"].split("::param::", 1)
        train_feeds_param_to[(cons_tid, pname)].add(prod_tid)

    train_vf_pairs = {(f["src"], f["dst"]) for f in corpus.feeds_edges if f["match_kind"] == "value_flow"}
    high_to_lows, _ = _build_contrasting_clusters(corpus)
    low_to_highs: dict[str, list[str]] = defaultdict(list)
    for ht, lows in high_to_lows.items():
        for lt in lows:
            low_to_highs[lt].append(ht)

    tool_toks_cache = {
        tid: set(tokenize(f"{tmeta['name']} {tmeta['description']}"))
        for tid, tmeta in corpus.tools.items()
    }

    records: list[dict[str, Any]] = []
    cohorts = {
        "eval_multi": 0,
        "multi_hop_l2": 0,
        "bridge_eps": 0,
        "seen_ge1": 0,
        "seen_ge3": 0,
        "cold_start": 0,
        "p_gold_eps": 0,
        "s_gold_eps": 0,
        "dt_req_eps": 0,
        "dt_req_pairs": 0,
        "dt_all_eps": 0,
        "dt_all_pairs": 0,
        "contrasting_high_err_eps": 0,
        "contrasting_any_eps": 0,
    }

    for ep in corpus.eval_episodes:
        if ep["row_idx"] % 5 != 0:
            raise AssertionError(f"Split leakage detected: row_idx={ep['row_idx']}")
        rounds = [r for r in ep["rounds"] if r]
        gold = ep["gold_tools"]
        g_set = set(gold)
        is_l2 = len(rounds) >= 2
        seen1 = all(corpus.tools[g]["call_count"] >= 1 for g in gold)
        seen3 = all(corpus.tools[g]["call_count"] >= 3 for g in gold)

        cohorts["eval_multi"] += 1
        if is_l2:
            cohorts["multi_hop_l2"] += 1
        if seen1:
            cohorts["seen_ge1"] += 1
        else:
            cohorts["cold_start"] += 1
        if seen3:
            cohorts["seen_ge3"] += 1

        # Bridge tools B_t (for L >= 2)
        bridge_tools: set[str] = set()
        if is_l2:
            round0_set = set(rounds[0])
            later_only = {t for r in rounds[1:] for t in r} - round0_set
            bridge_tools.update(later_only)
            q_toks = set(tokenize(ep["raw_prompt"]))
            flows_out = {p for p, _, c, _ in ep["in_ep_flows"] if p in g_set and c in g_set and p != c}
            for r_idx, r in enumerate(rounds):
                for t in r:
                    if t in bridge_tools:
                        continue
                    has_next = any(g != t for r2 in rounds[r_idx + 1 :] for g in r2)
                    if len(q_toks & tool_toks_cache[t]) <= 1 and (has_next or t in flows_out):
                        bridge_tools.add(t)
            if bridge_tools:
                cohorts["bridge_eps"] += 1

        # Producer coverage dependencies D_t (req and all params)
        flow_pairs = {(p, c) for p, _, c, _ in ep["in_ep_flows"]}
        flow_param_prods: dict[tuple[str, str], set[str]] = defaultdict(set)
        req_deps: set[tuple[str, str]] = set()
        all_deps: set[tuple[str, str]] = set()
        for pkey, _, ckey, tp in ep["in_ep_flows"]:
            if pkey in g_set and ckey in g_set and pkey != ckey:
                all_deps.add((ckey, tp))
                flow_param_prods[(ckey, tp)].add(pkey)
                cmeta = corpus.tools.get(ckey)
                if cmeta and tp in cmeta["req_param_names"]:
                    req_deps.add((ckey, tp))
        seen_earlier: set[str] = set()
        for r in rounds:
            for ckey in r:
                cmeta = corpus.tools.get(ckey)
                if cmeta:
                    for pname in cmeta["param_specs"]:
                        prods = train_feeds_param_to.get((ckey, pname), set())
                        if any(p in seen_earlier and p != ckey for p in prods):
                            all_deps.add((ckey, pname))
                            if pname in cmeta["req_param_names"]:
                                req_deps.add((ckey, pname))
            seen_earlier.update(r)

        valid_prods_req: dict[tuple[str, str], set[str]] = {}
        valid_prods_all: dict[tuple[str, str], set[str]] = {}
        for dep in all_deps:
            prods = (flow_param_prods.get(dep, set()) | train_feeds_param_to.get(dep, set())) - {dep[0]}
            valid_prods_all[dep] = prods
            if dep in req_deps:
                valid_prods_req[dep] = prods

        if req_deps:
            cohorts["dt_req_eps"] += 1
            cohorts["dt_req_pairs"] += len(req_deps)
        if all_deps:
            cohorts["dt_all_eps"] += 1
            cohorts["dt_all_pairs"] += len(all_deps)

        # Parallel-batch P_gold and sequential S_gold
        p_gold: set[tuple[str, str]] = set()
        for r in rounds:
            ru = list(dict.fromkeys(r))
            for i in range(len(ru)):
                for j in range(i + 1, len(ru)):
                    a, b = ru[i], ru[j]
                    if (a, b) not in flow_pairs and (b, a) not in flow_pairs:
                        p_gold.add((a, b) if a < b else (b, a))
        s_gold: set[tuple[str, str]] = set()
        for i in range(len(rounds)):
            for j in range(i + 1, len(rounds)):
                for a in rounds[i]:
                    for b in rounds[j]:
                        if a != b and ((a, b) in flow_pairs or (a, b) in train_vf_pairs):
                            s_gold.add((a, b))
        if p_gold:
            cohorts["p_gold_eps"] += 1
        if s_gold:
            cohorts["s_gold_eps"] += 1

        # Contrasting error-rate pairs touching this episode
        contr_pairs: list[tuple[str, str]] = []
        seen_cp: set[tuple[str, str]] = set()
        for g in gold:
            for lt in high_to_lows.get(g, []):
                if (lt, g) not in seen_cp:
                    seen_cp.add((lt, g))
                    contr_pairs.append((lt, g))
            for ht in low_to_highs.get(g, []):
                if (g, ht) not in seen_cp:
                    seen_cp.add((g, ht))
                    contr_pairs.append((g, ht))
        if any(g in high_to_lows for g in gold):
            cohorts["contrasting_high_err_eps"] += 1
        if contr_pairs:
            cohorts["contrasting_any_eps"] += 1

        records.append({
            "ep": ep,
            "rounds": rounds,
            "gold": gold,
            "gold_set": g_set,
            "gold_intents": {corpus.tools[g]["intent_key"] for g in gold},
            "is_l2": is_l2,
            "seen_ge1": seen1,
            "seen_ge3": seen3,
            "is_cold": not seen1,
            "bridge_tools": bridge_tools,
            "bridge_intents": {corpus.tools[b]["intent_key"] for b in bridge_tools},
            "valid_prods_req": valid_prods_req,
            "valid_prods_all": valid_prods_all,
            "p_gold": p_gold,
            "s_gold": s_gold,
            "contr_pairs": contr_pairs,
        })

    return records, cohorts


# ---------------------------------------------------------------------------
# Retrieval Pipelines (Regime 1 & Regime 2)
# ---------------------------------------------------------------------------
def _run_q1(
    client: RelateClient,
    vec_cypher: str,
    hyb_cypher: str,
    seed_mode: str,
    q_vec: list[float],
    raw_query_text: str,
    extra_params: dict[str, Any],
    stats: dict[str, int],
) -> tuple[list[dict[str, Any]], float]:
    params: dict[str, Any] = {
        "k_vec": PARAMS["k_vec"],
        "query_vec": q_vec,
        "limit": PARAMS["pool_limit"],
        **extra_params,
    }
    if seed_mode == "hybrid":
        safe_txt = sanitize_ft_query(raw_query_text)
        if safe_txt:
            params.update({
                "k_ft": PARAMS["k_ft"],
                "w_vec": PARAMS["w_vec"],
                "w_ft": PARAMS["w_ft"],
                "safe_query_text": safe_txt,
            })
            return client.query_dicts(hyb_cypher, params)
        stats["ft_empty_fallbacks"] += 1
    return client.query_dicts(vec_cypher, params)


def _make_weighted_seeds(q1_rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Build rank-decayed weighted seed dicts for Q2 and Q5 expansion."""
    decay = PARAMS["seed_decay"]
    return [
        {"id": r["tool_id"], "weight": round(1.0 / (1.0 + decay * i), 4)}
        for i, r in enumerate(q1_rows[: PARAMS["m_seeds"]])
    ]


def _fuse_candidates(
    q1_rows: list[dict[str, Any]],
    sec_rows: list[dict[str, Any]],
    *,
    sec_id_key: str,
    sec_score_key: str,
    w_graph: float,
    w_qsim: float,
    g_sat: float,
    anchor_k: int,
    min_sec_qsim: float = 0.0,
    err_tiebreak: float = 0.0,
    limit: int = 80,
) -> list[str]:
    """Fuse Q1 query relevance with absolute-calibrated graph/schema support."""
    q1_ids = [r["tool_id"] for r in q1_rows]
    anchors = q1_ids[:anchor_k]
    anchor_set = set(anchors)

    q1_rel: dict[str, float] = {}
    trusted_err: dict[str, float] = {}
    if q1_rows:
        s_vals = [float(r["seed_score"]) for r in q1_rows]
        s_max, s_min = max(s_vals), min(s_vals)
        span = max(1e-6, s_max - s_min)
        for i, r in enumerate(q1_rows):
            tid = r["tool_id"]
            s_norm = (float(r["seed_score"]) - s_min) / span
            r_norm = 1.0 / (1.0 + 0.25 * i)
            q1_rel[tid] = 0.45 * s_norm + 0.55 * r_norm
            calls = r.get("call_count")
            if r.get("error_rate") is not None and (calls is None or calls >= 5):
                trusted_err[tid] = float(r["error_rate"])

    sec_norm: dict[str, float] = {}
    sec_qsim: dict[str, float] = {}
    kept_sec_ids: list[str] = []
    if sec_rows:
        g_max = max(1e-6, max(float(r[sec_score_key]) for r in sec_rows))
        for j, r in enumerate(sec_rows):
            tid = r[sec_id_key]
            qs = float(r.get("query_sim") or 0.75)
            if qs < min_sec_qsim and tid not in q1_rel:
                continue
            kept_sec_ids.append(tid)
            g = float(r[sec_score_key])
            g_abs = g / (g + g_sat)
            g_rel = 0.5 * (g / g_max) + 0.5 * (1.0 / (1.0 + 0.25 * j))
            sec_norm[tid] = min(1.0, g_abs * (0.4 + 0.6 * g_rel) / 0.85)
            sec_qsim[tid] = qs
            calls = r.get("call_count")
            if tid not in trusted_err and r.get("error_rate") is not None and (calls is None or calls >= 5):
                trusted_err[tid] = float(r["error_rate"])

    all_cands = list(dict.fromkeys(q1_ids + kept_sec_ids))
    scored: list[tuple[float, int, str]] = []
    for order_idx, tid in enumerate(all_cands):
        if tid in anchor_set:
            continue
        q_part = q1_rel.get(tid, 0.0)
        g_part = w_graph * sec_norm.get(tid, 0.0)
        qs = sec_qsim.get(tid, 0.0)
        sim_part = w_qsim * max(0.0, min(1.0, (qs - 0.70) / 0.25)) if tid not in q1_rel and qs > 0.0 else 0.0
        err_pen = err_tiebreak * trusted_err.get(tid, 0.0)
        scored.append((q_part + g_part + sim_part - err_pen, -order_idx, tid))
    scored.sort(reverse=True)
    return (anchors + [tid for _, _, tid in scored])[:limit]


def _is_functional_duplicate(
    t_id: str,
    alt_row: dict[str, Any],
    tool_tok_meta: dict[str, tuple[str, set[str], set[str]]],
) -> bool:
    """Return True only when alt is a genuine functional near-duplicate of t_id."""
    alt_id = str(alt_row.get("id") or "")
    t_info = tool_tok_meta.get(t_id)
    a_info = tool_tok_meta.get(alt_id)
    if not t_info or not a_info:
        return False
    t_name, t_ntoks, t_dtoks = t_info
    a_name, a_ntoks, a_dtoks = a_info
    if a_name == t_name:
        return True
    sim = float(alt_row.get("sim") or 0.0)
    if sim < PARAMS["alt_dup_sim_min"]:
        return False
    return (
        jaccard(t_dtoks, a_dtoks) >= PARAMS["alt_dup_desc_jacc"]
        and jaccard(t_ntoks, a_ntoks) >= PARAMS["alt_dup_name_jacc"]
    )


def _derive_dag_stages(tool_ids: list[str], q4_rows: list[dict[str, Any]], min_feeds_conf: float) -> dict[str, int]:
    """Compute deterministic topological batch stage (0, 1, ...) from Q4 directed FEEDS edges."""
    sel_set = set(tool_ids)
    adj: dict[str, list[tuple[str, float]]] = defaultdict(list)
    in_deg: dict[str, int] = {tid: 0 for tid in tool_ids}
    edge_list: list[tuple[str, str, float]] = []

    for row in q4_rows:
        u = row["tool_id"]
        if u not in sel_set:
            continue
        for e in row.get("out_edges") or []:
            v = e.get("to")
            if e.get("rel") == "FEEDS" and v in sel_set and v != u:
                conf = float(e.get("conf") or 0.0)
                if conf >= min_feeds_conf:
                    edge_list.append((u, v, conf))

    # Deduplicate and sort edges by confidence descending so cycle breaking removes weakest edge
    best_edges: dict[tuple[str, str], float] = {}
    for u, v, conf in edge_list:
        if conf > best_edges.get((u, v), -1.0):
            best_edges[(u, v)] = conf
    for (u, v), conf in best_edges.items():
        adj[u].append((v, conf))
        in_deg[v] += 1

    stages: dict[str, int] = {tid: 0 for tid in tool_ids}
    remaining = set(tool_ids)
    while remaining:
        ready = [tid for tid in tool_ids if tid in remaining and in_deg[tid] == 0]
        if not ready:
            # Break cycle at node with smallest max incoming edge confidence
            ready = [min(remaining, key=lambda t: in_deg[t])]
        for u in ready:
            remaining.remove(u)
            for v, _ in adj.get(u, []):
                if v in remaining:
                    stages[v] = max(stages[v], stages[u] + 1)
                    in_deg[v] = max(0, in_deg[v] - 1)
    return stages


def _run_tag_pipeline(
    client: RelateClient,
    seed_mode: str,
    q_vec: list[float],
    query_text: str,
    use_shortest: bool,
    gold_set: set[str],
    tool_tok_meta: dict[str, tuple[str, set[str], set[str]]],
    diag: dict[str, int],
) -> tuple[list[str], dict[str, int]]:
    """Run Trace-Enriched TAG: Q1b -> Q2 (+ optional SHORTEST 1) -> Q3 -> Q4."""
    q1b_rows, _ = _run_q1(
        client,
        Q1B_VEC,
        Q1B_HYBRID,
        seed_mode,
        q_vec,
        query_text,
        {"freq_alpha": PARAMS["freq_alpha"]},
        diag,
    )
    q1b_ids = [r["tool_id"] for r in q1b_rows]
    seeds = _make_weighted_seeds(q1b_rows)
    seed_ids = [s["id"] for s in seeds]

    if gold_set <= set(q1b_ids[:10]):
        diag["q1b_top10_full_eps"] += 1
    if not (gold_set & set(seed_ids)):
        diag["q1b_s8_zero_gold_eps"] += 1

    q2_rows, _ = client.query_dicts(
        Q2_EXPAND,
        {
            "seeds": seeds,
            "max_error_rate": PARAMS["max_error_rate"],
            "min_feeds_conf": PARAMS["min_feeds_conf"],
            "min_follow_prob": PARAMS["min_follow_prob"],
            "min_co_prob": PARAMS["min_co_prob"],
            "query_vec": q_vec,
            "k_bridges": PARAMS["k_bridges"],
        },
    )
    if q2_rows:
        diag["q2_nonempty"] += 1
    q2_ids = [r["tool_id"] for r in q2_rows]

    if use_shortest and len(seed_ids) >= 2:
        sh_rows, _ = client.query_dicts(
            Q2_SHORTEST,
            {
                "src_id": seed_ids[0],
                "dst_id": seed_ids[1],
                "min_feeds_conf": PARAMS["min_feeds_conf"],
                "min_follow_prob": PARAMS["min_follow_prob"],
            },
        )
        if sh_rows:
            seen_q2 = set(seed_ids) | set(q2_ids)
            for cid in sh_rows[0].get("chain_ids") or []:
                if cid not in seen_q2:
                    q2_ids.append(cid)
                    q2_rows.append({
                        "tool_id": cid,
                        "bridge_score": 0.25,
                        "query_sim": 0.80,
                        "error_rate": None,
                        "call_count": None,
                    })
                    seen_q2.add(cid)

    if gold_set <= (set(seed_ids) | set(q2_ids)):
        diag["s8_u_q2_full_eps"] += 1

    fused = _fuse_candidates(
        q1b_rows,
        q2_rows,
        sec_id_key="tool_id",
        sec_score_key="bridge_score",
        w_graph=PARAMS["w_q2"],
        w_qsim=PARAMS["w_q2_qsim"],
        g_sat=PARAMS["g_sat_q2"],
        anchor_k=PARAMS["anchor_k"],
        err_tiebreak=PARAMS["err_tiebreak"],
        limit=PARAMS["pool_limit"],
    )
    if gold_set <= set(fused[:10]):
        diag["post_fusion_full10_eps"] += 1

    # Q3: check top-10 fused tools for unsatisfied required parameters and pull missing producers
    mid_sel = fused[:10]
    q3_rows, _ = client.query_dicts(
        Q3_PRODUCER_GAPS,
        {
            "selected_ids": mid_sel,
            "max_error_rate": PARAMS["max_error_rate"],
            "min_feeds_conf": PARAMS["min_feeds_conf"],
        },
    )
    if q3_rows:
        diag["q3_gaps"] += 1
    prod_scores: dict[str, float] = {}
    for r in q3_rows:
        for cp in r.get("candidate_producers") or []:
            pid = cp.get("producer_id")
            if pid:
                conf = float(cp.get("confidence") or 0.0)
                if conf > prod_scores.get(pid, -1.0):
                    prod_scores[pid] = conf
    if prod_scores:
        diag["q3_with_producers"] += 1

    # Inject top Q3 producers not already in mid_sel into tail slots without evicting Q2 bridges
    missing_prods = [
        pid for pid, _ in sorted(prod_scores.items(), key=lambda x: x[1], reverse=True)
        if pid not in set(mid_sel)
    ][: PARAMS["max_q3_inject"]]
    if missing_prods:
        cut = PARAMS["q3_inject_after"]
        head = mid_sel[:cut]
        mid_tail = [tid for tid in mid_sel[cut:] if tid not in set(missing_prods)]
        rest = [tid for tid in fused[10:] if tid not in set(missing_prods)]
        post_q3 = (head + missing_prods + mid_tail + rest)[: PARAMS["pool_limit"]]
    else:
        post_q3 = fused
    if gold_set <= set(post_q3[:10]):
        diag["post_q3_full10_eps"] += 1

    # Q4: batch staging & duplicate-only healthier-alternative replacement on top-20
    q4_sel = post_q3[:20]
    q4_rows, _ = client.query_dicts(
        Q4_BATCH_AND_ALTS,
        {
            "selected_ids": q4_sel,
            "min_feeds_conf": PARAMS["min_feeds_conf"],
            "warn_err": PARAMS["warn_err"],
            "alt_sim_min": PARAMS["alt_sim_min"],
        },
    )

    swap_for_tool: dict[str, str] = {}
    has_meta_alts = False
    for r in q4_rows:
        raw_alts = r.get("healthier_alts") or []
        if not raw_alts:
            continue
        has_meta_alts = True
        sorted_alts = sorted(
            raw_alts,
            key=lambda a: (-float(a.get("sim") or 0.0), float(a.get("err") or 1.0)),
        )
        for alt_row in sorted_alts:
            if _is_functional_duplicate(r["tool_id"], alt_row, tool_tok_meta):
                swap_for_tool[r["tool_id"]] = alt_row["id"]
                break

    if has_meta_alts:
        diag["q4_alts_triggered"] += 1
    if swap_for_tool:
        diag["q4_alts_swapped"] += 1
        final_cands: list[str] = []
        seen_f: set[str] = set()
        for tid in post_q3:
            rep = swap_for_tool.get(tid)
            if rep and rep not in seen_f:
                final_cands.append(rep)
                seen_f.add(rep)
            elif tid not in seen_f:
                final_cands.append(tid)
                seen_f.add(tid)
        final_cands = final_cands[: PARAMS["pool_limit"]]
        q4_rows, _ = client.query_dicts(
            Q4_BATCH_AND_ALTS,
            {
                "selected_ids": final_cands[:20],
                "min_feeds_conf": PARAMS["min_feeds_conf"],
                "warn_err": PARAMS["warn_err"],
                "alt_sim_min": PARAMS["alt_sim_min"],
            },
        )
    else:
        final_cands = post_q3

    if gold_set <= set(final_cands[:10]):
        diag["final_full10_eps"] += 1
    if gold_set <= set(final_cands[:20]):
        diag["final_full20_eps"] += 1

    stages_20 = _derive_dag_stages(final_cands[:20], q4_rows, PARAMS["min_feeds_conf"])
    return final_cands, stages_20


# ---------------------------------------------------------------------------
# Metric Aggregation
# ---------------------------------------------------------------------------
class MetricAccumulator:
    """Collects exact & intent-equivalent scores per slice, k, and budget B."""

    def __init__(self, k_values: list[int], budgets: list[int]) -> None:
        self.k_values = k_values
        self.budgets = budgets
        self.slices = ["all_multi", "multi_hop_l2", "seen_ge1", "seen_ge3", "cold_start"]
        self.k_data: dict[tuple[str, int], dict[str, Any]] = {
            (sl, k): self._empty_bucket() for sl in self.slices for k in k_values
        }
        self.b_data: dict[tuple[str, int], dict[str, Any]] = {
            (sl, b): self._empty_bucket() for sl in self.slices for b in budgets
        }
        self.max_tokens_seen: dict[int, int] = {b: 0 for b in budgets}
        self.parallel_stats: dict[str, int] = defaultdict(int)

    @staticmethod
    def _empty_bucket() -> dict[str, Any]:
        return {
            "n_eps": 0,
            "full_exact": 0,
            "full_intent": 0,
            "tool_hits_exact": 0,
            "tool_hits_intent": 0,
            "tool_total": 0,
            "bridge_eps": 0,
            "bridge_recall_exact_sum": 0.0,
            "bridge_recall_intent_sum": 0.0,
            "dt_req_cons_hits_exact": 0,
            "dt_req_both_hits_exact": 0,
            "dt_req_cons_hits_intent": 0,
            "dt_req_both_hits_intent": 0,
            "dt_req_total_pairs": 0,
            "dt_all_cons_hits_exact": 0,
            "dt_all_both_hits_exact": 0,
            "dt_all_cons_hits_intent": 0,
            "dt_all_both_hits_intent": 0,
            "dt_all_total_pairs": 0,
            "tokens_sum": 0,
            "cand_len_sum": 0,
            "err_vals": [],
            "err_zero_sum": 0.0,
            "err_zero_cnt": 0,
            "high_err_ge30_cnt": 0,
            "contr_eps": 0,
            "contr_wins": 0,
            "contr_active_eps": 0,
            "contr_active_wins": 0,
        }

    def _update_bucket(
        self,
        bkt: dict[str, Any],
        c_list: list[str],
        tok_used: int,
        truth: dict[str, Any],
        corpus: CorpusData,
    ) -> None:
        bkt["n_eps"] += 1
        c_set = set(c_list)
        c_intents = {corpus.tools[c]["intent_key"] for c in c_list}
        g_set = truth["gold_set"]
        g_intents = truth["gold_intents"]

        if g_set <= c_set:
            bkt["full_exact"] += 1
        if g_intents <= c_intents:
            bkt["full_intent"] += 1

        bkt["tool_hits_exact"] += len(g_set & c_set)
        bkt["tool_hits_intent"] += len(g_intents & c_intents)
        bkt["tool_total"] += len(g_set)

        if truth["is_l2"] and truth["bridge_tools"]:
            bkt["bridge_eps"] += 1
            bkt["bridge_recall_exact_sum"] += len(truth["bridge_tools"] & c_set) / len(truth["bridge_tools"])
            bkt["bridge_recall_intent_sum"] += len(truth["bridge_intents"] & c_intents) / len(truth["bridge_intents"])

        # Producer coverage (D_t required & all)
        for prefix, dep_map in [("dt_req", truth["valid_prods_req"]), ("dt_all", truth["valid_prods_all"])]:
            if not dep_map:
                continue
            bkt[f"{prefix}_total_pairs"] += len(dep_map)
            for (cons_id, _), prod_ids in dep_map.items():
                cons_hit_ex = cons_id in c_set
                if cons_hit_ex:
                    bkt[f"{prefix}_cons_hits_exact"] += 1
                    if prod_ids & c_set:
                        bkt[f"{prefix}_both_hits_exact"] += 1
                cons_ik = corpus.tools[cons_id]["intent_key"]
                if cons_ik in c_intents:
                    bkt[f"{prefix}_cons_hits_intent"] += 1
                    prod_iks = {corpus.tools[p]["intent_key"] for p in prod_ids}
                    if prod_iks & c_intents:
                        bkt[f"{prefix}_both_hits_intent"] += 1

        bkt["tokens_sum"] += tok_used
        bkt["cand_len_sum"] += len(c_list)

        for tid in c_list:
            err = corpus.tools[tid]["error_rate"]
            bkt["err_zero_cnt"] += 1
            if err is not None:
                bkt["err_vals"].append(err)
                bkt["err_zero_sum"] += err
                if err >= 0.30:
                    bkt["high_err_ge30_cnt"] += 1

        # Healthy-Alternative Win Rate on contrasting clusters
        if truth["contr_pairs"]:
            rank_pos = {tid: idx for idx, tid in enumerate(c_list)}
            wins = 0
            active_pairs = 0
            active_wins = 0
            for low_t, high_t in truth["contr_pairs"]:
                rl = rank_pos.get(low_t, 10**9)
                rh = rank_pos.get(high_t, 10**9)
                if rl < rh:
                    wins += 1
                if low_t in rank_pos or high_t in rank_pos:
                    active_pairs += 1
                    if rl < rh:
                        active_wins += 1
            bkt["contr_eps"] += 1
            bkt["contr_wins"] += wins / len(truth["contr_pairs"])
            if active_pairs > 0:
                bkt["contr_active_eps"] += 1
                bkt["contr_active_wins"] += active_wins / active_pairs

    def record(
        self,
        ranked_ids: list[str],
        truth: dict[str, Any],
        corpus: CorpusData,
        tok_map: dict[str, int],
        stages_20: dict[str, int] | None = None,
        parallel_mode: str = "tag",
    ) -> None:
        ep_slices = ["all_multi"]
        if truth["is_l2"]:
            ep_slices.append("multi_hop_l2")
        if truth["seen_ge1"]:
            ep_slices.append("seen_ge1")
        if truth["seen_ge3"]:
            ep_slices.append("seen_ge3")
        if truth["is_cold"]:
            ep_slices.append("cold_start")

        for k in self.k_values:
            c_k = ranked_ids[:k]
            tok_k = sum(tok_map.get(tid, 0) for tid in c_k)
            for sl in ep_slices:
                self._update_bucket(self.k_data[(sl, k)], c_k, tok_k, truth, corpus)

        for b in self.budgets:
            c_b, tok_b = _pack_budget(ranked_ids, tok_map, b)
            if tok_b > self.max_tokens_seen[b]:
                self.max_tokens_seen[b] = tok_b
            for sl in ep_slices:
                self._update_bucket(self.b_data[(sl, b)], c_b, tok_b, truth, corpus)

        # Parallel-Batch Accuracy at k=20 on retrieved gold pairs
        if truth["p_gold"] or truth["s_gold"]:
            c20 = ranked_ids[:20]
            c20_set = set(c20)
            hit_gold = [g for g in truth["gold"] if g in c20_set]
            if len(hit_gold) >= 2:
                p_gold_hit = {p for p in truth["p_gold"] if p[0] in c20_set and p[1] in c20_set}
                s_gold_hit = {s for s in truth["s_gold"] if s[0] in c20_set and s[1] in c20_set}
                pred_par: set[tuple[str, str]] = set()
                pred_seq: set[tuple[str, str]] = set()

                if parallel_mode == "all_parallel":
                    for i in range(len(hit_gold)):
                        for j in range(i + 1, len(hit_gold)):
                            a, b = hit_gold[i], hit_gold[j]
                            pred_par.add((a, b) if a < b else (b, a))
                elif parallel_mode == "all_sequential":
                    rank_pos = {tid: idx for idx, tid in enumerate(c20)}
                    hit_sorted = sorted(hit_gold, key=lambda t: rank_pos[t])
                    for i in range(len(hit_sorted)):
                        for j in range(i + 1, len(hit_sorted)):
                            pred_seq.add((hit_sorted[i], hit_sorted[j]))
                else:
                    st = stages_20 or {}
                    for i in range(len(hit_gold)):
                        for j in range(i + 1, len(hit_gold)):
                            a, b = hit_gold[i], hit_gold[j]
                            sa, sb = st.get(a, 0), st.get(b, 0)
                            if sa == sb:
                                pred_par.add((a, b) if a < b else (b, a))
                            elif sa < sb:
                                pred_seq.add((a, b))
                            else:
                                pred_seq.add((b, a))

                if p_gold_hit:
                    self.parallel_stats["p_tp"] += len(pred_par & p_gold_hit)
                    self.parallel_stats["p_fp"] += len(pred_par - p_gold_hit)
                    self.parallel_stats["p_fn"] += len(p_gold_hit - pred_par)
                if s_gold_hit or pred_seq:
                    # Sequential precision measured against gold cross-round causal pairs
                    self.parallel_stats["s_tp"] += len(pred_seq & s_gold_hit)
                    self.parallel_stats["s_pred"] += len(pred_seq)
                    self.parallel_stats["s_gold"] += len(s_gold_hit)

    @staticmethod
    def _summarize_bucket(bkt: dict[str, Any], catalog_tokens: int) -> dict[str, Any]:
        n = max(1, bkt["n_eps"])
        be = max(1, bkt["bridge_eps"])
        ce = max(1, bkt["contr_eps"])
        cae = max(1, bkt["contr_active_eps"])
        mean_tok = bkt["tokens_sum"] / n
        return {
            "n_eps": bkt["n_eps"],
            "full_chain_recall_exact": round(bkt["full_exact"] / n, 4),
            "full_chain_recall_intent": round(bkt["full_intent"] / n, 4),
            "tool_recall_exact": round(bkt["tool_hits_exact"] / max(1, bkt["tool_total"]), 4),
            "tool_recall_intent": round(bkt["tool_hits_intent"] / max(1, bkt["tool_total"]), 4),
            "bridge_recall_exact": round(bkt["bridge_recall_exact_sum"] / be, 4) if bkt["bridge_eps"] else None,
            "bridge_recall_intent": round(bkt["bridge_recall_intent_sum"] / be, 4) if bkt["bridge_eps"] else None,
            "bridge_eps": bkt["bridge_eps"],
            "producer_cov_req_exact": round(bkt["dt_req_both_hits_exact"] / max(1, bkt["dt_req_cons_hits_exact"]), 4) if bkt["dt_req_cons_hits_exact"] else None,
            "producer_cov_req_intent": round(bkt["dt_req_both_hits_intent"] / max(1, bkt["dt_req_cons_hits_intent"]), 4) if bkt["dt_req_cons_hits_intent"] else None,
            "producer_cov_req_uncond": round(bkt["dt_req_both_hits_exact"] / max(1, bkt["dt_req_total_pairs"]), 4) if bkt["dt_req_total_pairs"] else None,
            "producer_cov_all_exact": round(bkt["dt_all_both_hits_exact"] / max(1, bkt["dt_all_cons_hits_exact"]), 4) if bkt["dt_all_cons_hits_exact"] else None,
            "producer_cov_all_intent": round(bkt["dt_all_both_hits_intent"] / max(1, bkt["dt_all_cons_hits_intent"]), 4) if bkt["dt_all_cons_hits_intent"] else None,
            "mean_schema_tokens": round(mean_tok, 1),
            "pct_catalog_tokens": round(100.0 * mean_tok / max(1, catalog_tokens), 3),
            "mean_cand_count": round(bkt["cand_len_sum"] / n, 2),
            "mean_error_rate_obs": round(statistics.mean(bkt["err_vals"]), 4) if bkt["err_vals"] else None,
            "mean_error_rate_zero_imp": round(bkt["err_zero_sum"] / max(1, bkt["err_zero_cnt"]), 4),
            "frac_high_err_ge30": round(bkt["high_err_ge30_cnt"] / max(1, bkt["err_zero_cnt"]), 4),
            "healthy_alt_win_rate": round(bkt["contr_wins"] / ce, 4) if bkt["contr_eps"] else None,
            "healthy_alt_win_rate_active": round(bkt["contr_active_wins"] / cae, 4) if bkt["contr_active_eps"] else None,
            "contrasting_eps": bkt["contr_eps"],
            "contrasting_active_eps": bkt["contr_active_eps"],
        }

    def summarize(self, catalog_tokens: int) -> dict[str, Any]:
        p_tp = self.parallel_stats["p_tp"]
        p_fp = self.parallel_stats["p_fp"]
        p_fn = self.parallel_stats["p_fn"]
        p_prec = p_tp / max(1, p_tp + p_fp)
        p_rec = p_tp / max(1, p_tp + p_fn)
        p_f1 = 2 * p_prec * p_rec / max(1e-9, p_prec + p_rec) if (p_prec + p_rec) > 0 else 0.0
        s_tp = self.parallel_stats["s_tp"]
        s_pred = self.parallel_stats["s_pred"]
        s_gold = self.parallel_stats["s_gold"]

        return {
            "by_k": {
                sl: {str(k): self._summarize_bucket(self.k_data[(sl, k)], catalog_tokens) for k in self.k_values}
                for sl in self.slices
            },
            "by_budget": {
                sl: {str(b): self._summarize_bucket(self.b_data[(sl, b)], catalog_tokens) for b in self.budgets}
                for sl in self.slices
            },
            "max_tokens_seen": self.max_tokens_seen,
            "parallel_batch_k20": {
                "parallel_precision": round(p_prec, 4),
                "parallel_recall": round(p_rec, 4),
                "parallel_f1": round(p_f1, 4),
                "p_tp": p_tp,
                "p_fp": p_fp,
                "p_fn": p_fn,
                "seq_order_precision": round(s_tp / s_pred, 4) if s_pred else None,
                "seq_order_recall": round(s_tp / s_gold, 4) if s_gold else None,
                "s_tp": s_tp,
                "s_pred": s_pred,
                "s_gold": s_gold,
            },
        }


# ---------------------------------------------------------------------------
# Dedicated Verification Checks & Warm Latency Benchmark
# ---------------------------------------------------------------------------
def _verify_ft_punctuation_safety(client: RelateClient, sample_vec: list[float]) -> dict[str, Any]:
    """Verify sanitize_ft_query + empty fallback prevents Lucene 42N06 errors."""
    adversarial_inputs = [
        "",
        "   ",
        "() [] {} : * ? ~ ^ ! + - && || / \\ \"",
        "Find (user:id) [v2] /orders?status=active*!",
        "get_weather_for_city: New-York (US)",
    ]
    checked = 0
    empty_fallbacks = 0
    for raw_q in adversarial_inputs:
        for cy_v, cy_h, extra in [
            (Q1A_VEC, Q1A_HYBRID, {}),
            (Q1B_VEC, Q1B_HYBRID, {"freq_alpha": PARAMS["freq_alpha"]}),
            (Q1C_VEC, Q1C_HYBRID, {"freq_alpha": PARAMS["freq_alpha"]}),
        ]:
            d = {"ft_empty_fallbacks": 0}
            _run_q1(client, cy_v, cy_h, "hybrid", sample_vec, raw_q, extra, d)
            checked += 1
            empty_fallbacks += d["ft_empty_fallbacks"]
    return {"adversarial_calls": checked, "empty_fallbacks": empty_fallbacks, "errors": 0}


def _verify_shortest_query(client: RelateClient) -> dict[str, Any]:
    """Smoke-verify v1.6.0 SHORTEST 1 predicate pushdown over FEEDS|FOLLOWED_BY."""
    sample_pairs, _ = client.query_dicts(
        """
        MATCH (a:Tool)-[f:FEEDS]->(b:Tool)
        WHERE f.confidence >= $min_feeds_conf
        RETURN a.id AS src_id, b.id AS dst_id
        LIMIT 3
        """,
        {"min_feeds_conf": PARAMS["min_feeds_conf"]},
    )
    hits = 0
    for row in sample_pairs:
        res, _ = client.query_dicts(
            Q2_SHORTEST,
            {
                "src_id": row["src_id"],
                "dst_id": row["dst_id"],
                "min_feeds_conf": PARAMS["min_feeds_conf"],
                "min_follow_prob": PARAMS["min_follow_prob"],
            },
        )
        if res and len(res[0].get("chain_ids") or []) >= 2:
            hits += 1
    return {"pairs_tested": len(sample_pairs), "hits": hits}


def _benchmark_warm_latency(
    client: RelateClient,
    truths: list[dict[str, Any]],
    ep_vecs: dict[str, list[float]],
    n_runs: int,
) -> dict[str, Any]:
    """Measure >= 500 warm queries on persistent HTTP session (hot-path k_vec=30 & full k_vec=80)."""
    if not truths:
        return {}
    n_warmup = 20
    total_iters = n_warmup + n_runs
    timings: dict[str, list[float]] = defaultdict(list)

    for idx in range(total_iters):
        ep = truths[idx % len(truths)]["ep"]
        qv = ep_vecs[ep["episode_id"]]
        sq = sanitize_ft_query(ep["query_text"]) or "tool search"

        # 1. Hot-path TAG (k_vec=30, m_seeds=8) matching docs/tag_queries.md
        q1b_hot, dt_q1bv = client.query_dicts(
            Q1B_VEC,
            {
                "k_vec": PARAMS["hot_k_vec"],
                "query_vec": qv,
                "freq_alpha": PARAMS["freq_alpha"],
                "limit": PARAMS["hot_m_seeds"],
            },
        )
        seeds = _make_weighted_seeds(q1b_hot)
        seed_ids = [s["id"] for s in seeds]
        q2_r, dt_q2 = client.query_dicts(
            Q2_EXPAND,
            {
                "seeds": seeds,
                "max_error_rate": PARAMS["max_error_rate"],
                "min_feeds_conf": PARAMS["min_feeds_conf"],
                "min_follow_prob": PARAMS["min_follow_prob"],
                "min_co_prob": PARAMS["min_co_prob"],
                "query_vec": qv,
                "k_bridges": PARAMS["k_bridges"],
            },
        )
        sel_ids = list(dict.fromkeys(seed_ids + [r["tool_id"] for r in q2_r]))[:10]
        _, dt_q3 = client.query_dicts(
            Q3_PRODUCER_GAPS,
            {
                "selected_ids": sel_ids,
                "max_error_rate": PARAMS["max_error_rate"],
                "min_feeds_conf": PARAMS["min_feeds_conf"],
            },
        )
        _, dt_q4 = client.query_dicts(
            Q4_BATCH_AND_ALTS,
            {
                "selected_ids": sel_ids,
                "min_feeds_conf": PARAMS["min_feeds_conf"],
                "warn_err": PARAMS["warn_err"],
                "alt_sim_min": PARAMS["alt_sim_min"],
            },
        )

        # 2. Q1a-vec, Q1a-hybrid, Q1b-hybrid, Q1c-hybrid, Q5
        _, dt_q1av = client.query_dicts(
            Q1A_VEC, {"k_vec": PARAMS["hot_k_vec"], "query_vec": qv, "limit": PARAMS["hot_m_seeds"]}
        )
        _, dt_q1ah = client.query_dicts(
            Q1A_HYBRID,
            {
                "k_vec": PARAMS["hot_k_vec"],
                "k_ft": PARAMS["hot_k_vec"],
                "w_vec": PARAMS["w_vec"],
                "w_ft": PARAMS["w_ft"],
                "query_vec": qv,
                "safe_query_text": sq,
                "limit": PARAMS["hot_m_seeds"],
            },
        )
        _, dt_q1bh = client.query_dicts(
            Q1B_HYBRID,
            {
                "k_vec": PARAMS["hot_k_vec"],
                "k_ft": PARAMS["hot_k_vec"],
                "w_vec": PARAMS["w_vec"],
                "w_ft": PARAMS["w_ft"],
                "query_vec": qv,
                "safe_query_text": sq,
                "freq_alpha": PARAMS["freq_alpha"],
                "limit": PARAMS["hot_m_seeds"],
            },
        )
        _, dt_q1ch = client.query_dicts(
            Q1C_HYBRID,
            {
                "k_vec": PARAMS["hot_k_vec"],
                "k_ft": PARAMS["hot_k_vec"],
                "w_vec": PARAMS["w_vec"],
                "w_ft": PARAMS["w_ft"],
                "query_vec": qv,
                "safe_query_text": sq,
                "freq_alpha": PARAMS["freq_alpha"],
                "limit": PARAMS["hot_m_seeds"],
            },
        )
        _, dt_q5 = client.query_dicts(
            Q5_SCHEMA_ONLY,
            {
                "seeds": seeds,
                "max_param_df": PARAMS["max_param_df"],
                "query_vec": qv,
                "k_cold": PARAMS["k_cold"],
            },
        )

        if idx >= n_warmup:
            timings["Q1a_vec"].append(dt_q1av)
            timings["Q1a_hybrid"].append(dt_q1ah)
            timings["Q1b_vec"].append(dt_q1bv)
            timings["Q1b_hybrid"].append(dt_q1bh)
            timings["Q1c_hybrid"].append(dt_q1ch)
            timings["Q2"].append(dt_q2)
            timings["Q3"].append(dt_q3)
            timings["Q4"].append(dt_q4)
            timings["Q5"].append(dt_q5)
            timings["TAG_hot_path_total_vec"].append(dt_q1bv + dt_q2 + dt_q3 + dt_q4)
            timings["TAG_hybrid_total"].append(dt_q1bh + dt_q2 + dt_q3 + dt_q4)
            timings["Schema_TAG_vec_total"].append(dt_q1av + dt_q5)

    return {
        key: {
            "n": len(vals),
            "p50_ms": _pct(vals, 0.50),
            "p95_ms": _pct(vals, 0.95),
            "mean_ms": round(statistics.mean(vals), 2),
        }
        for key, vals in timings.items()
    }


def _verify_oracle_q4(
    client: RelateClient, truths: list[dict[str, Any]], limit: int = 200
) -> dict[str, Any]:
    """Measure pure Q4 stage-partitioning F1 on gold tool sets G_t (isolated from retrieval)."""
    p_tp = p_fp = p_fn = 0
    s_tp = s_pred = s_gold = 0
    checked = 0
    for tr in truths:
        if not tr["p_gold"] and not tr["s_gold"]:
            continue
        checked += 1
        gold = tr["gold"]
        q4_rows, _ = client.query_dicts(
            Q4_BATCH_AND_ALTS,
            {
                "selected_ids": gold,
                "min_feeds_conf": PARAMS["min_feeds_conf"],
                "warn_err": PARAMS["warn_err"],
                "alt_sim_min": PARAMS["alt_sim_min"],
            },
        )
        st = _derive_dag_stages(gold, q4_rows, PARAMS["min_feeds_conf"])
        pred_par: set[tuple[str, str]] = set()
        pred_seq: set[tuple[str, str]] = set()
        for i in range(len(gold)):
            for j in range(i + 1, len(gold)):
                a, b = gold[i], gold[j]
                if st[a] == st[b]:
                    pred_par.add((a, b) if a < b else (b, a))
                elif st[a] < st[b]:
                    pred_seq.add((a, b))
                else:
                    pred_seq.add((b, a))
        if tr["p_gold"]:
            p_tp += len(pred_par & tr["p_gold"])
            p_fp += len(pred_par - tr["p_gold"])
            p_fn += len(tr["p_gold"] - pred_par)
        if tr["s_gold"] or pred_seq:
            s_tp += len(pred_seq & tr["s_gold"])
            s_pred += len(pred_seq)
            s_gold += len(tr["s_gold"])
        if limit > 0 and checked >= limit:
            break

    p_prec = p_tp / max(1, p_tp + p_fp)
    p_rec = p_tp / max(1, p_tp + p_fn)
    p_f1 = 2 * p_prec * p_rec / max(1e-9, p_prec + p_rec) if (p_prec + p_rec) > 0 else 0.0
    return {
        "episodes_checked": checked,
        "parallel_precision": round(p_prec, 4),
        "parallel_recall": round(p_rec, 4),
        "parallel_f1": round(p_f1, 4),
        "seq_order_precision": round(s_tp / s_pred, 4) if s_pred else None,
    }


# ---------------------------------------------------------------------------
# Dataset Evaluation Driver
# ---------------------------------------------------------------------------
def evaluate_dataset(
    dataset: str,
    stores_dir: Path,
    cache_dir: Path,
    k_values: list[int],
    budgets: list[int],
    seed_modes: list[str],
    limit: int,
    latency_runs: int,
    use_shortest: bool,
    skip_regime2: bool,
) -> dict[str, Any]:
    t0 = time.time()
    rl_path = stores_dir / f"{dataset}.rl"
    if not rl_path.exists():
        raise FileNotFoundError(f"Missing Relate store {rl_path}; run ingest_mcp_graph.py first.")

    print(f"\n=== Evaluating {dataset} ({rl_path.name}) ===")
    corpus = parse_corpus_split(DATASET_FILES[dataset])
    all_truths, full_cohorts = _prepare_eval_truth(corpus)
    ep_vecs, iter_vecs = _load_eval_embeddings(dataset, cache_dir, corpus.eval_episodes)
    tok_map, catalog_tokens = _compute_tool_tokens(corpus)
    tool_tok_meta = {
        tid: (tmeta["name"], set(tokenize(tmeta["name"])), set(tokenize(tmeta["description"])))
        for tid, tmeta in corpus.tools.items()
    }

    if limit > 0 and limit < len(all_truths):
        truths = [all_truths[int(i * len(all_truths) / limit)] for i in range(limit)]
    else:
        truths = all_truths
    print(
        f"  Loaded {len(truths):,}/{len(all_truths):,} eval episodes | "
        f"catalog={len(corpus.tools):,} tools ({catalog_tokens:,} tokens)"
    )

    proc, client = _start_relate_serve(rl_path)
    try:
        # 1. Adversarial punctuation safety & SHORTEST 1 predicate pushdown checks
        ft_safety = _verify_ft_punctuation_safety(client, ep_vecs[truths[0]["ep"]["episode_id"]])
        shortest_check = _verify_shortest_query(client)

        # 2. Vector index config inspection on live store
        idx_rows, _ = client.query_dicts("SHOW INDEXES YIELD name, type, options WHERE name = 'tool_vec'")

        regime1_results: dict[str, dict[str, Any]] = {}
        regime2_results: dict[str, dict[str, Any]] = {}
        diagnostics: dict[str, Any] = {}

        for seed_mode in seed_modes:
            print(f"  Running Regime 1 & 2 [seed_mode={seed_mode}] on {len(truths):,} episodes...")
            acc_fdr_flat = MetricAccumulator(k_values, budgets)
            acc_fdr_flat_seq = MetricAccumulator(k_values, budgets)
            acc_fdr_trace = MetricAccumulator(k_values, budgets)
            acc_schema_tag = MetricAccumulator(k_values, budgets)
            acc_trace_tag = MetricAccumulator(k_values, budgets)

            diag = {
                "seed_parity_ok": 0,
                "seed_parity_total": 0,
                "q1a_full10_eps": 0,
                "q5_nonempty": 0,
                "s8_u_q5_full_eps": 0,
                "schema_tag_full10_eps": 0,
                "q1b_top10_full_eps": 0,
                "q1b_s8_zero_gold_eps": 0,
                "q2_nonempty": 0,
                "q2_new_gold_eps": 0,
                "q2_l2_nonempty": 0,
                "q2_l2_eps": 0,
                "s8_u_q2_full_eps": 0,
                "post_fusion_full10_eps": 0,
                "post_q3_full10_eps": 0,
                "final_full10_eps": 0,
                "final_full20_eps": 0,
                "q3_gaps": 0,
                "q3_with_producers": 0,
                "q4_alts_triggered": 0,
                "q4_alts_swapped": 0,
                "ft_empty_fallbacks": 0,
            }

            # Regime 2 accumulators (per k, separated by All Multi-Tool and Multi-Hop L>=2)
            r2_stats: dict[str, dict[int, dict[str, float]]] = {
                sl: {
                    k: {
                        "n_eps": 0,
                        "rounds_sum": 0,
                        "full_exact": 0,
                        "full_intent": 0,
                        "union_tokens_sum": 0,
                        "cumul_tokens_sum": 0,
                    }
                    for k in k_values
                }
                for sl in ["all_multi", "multi_hop_l2"]
            }

            for tr in truths:
                ep = tr["ep"]
                eid = ep["episode_id"]
                qv = ep_vecs[eid]
                qtxt = ep["query_text"]

                # A. FDR-Flat (Q1a) — shared seeds for Schema-Only TAG parity
                q1a_rows, _ = _run_q1(client, Q1A_VEC, Q1A_HYBRID, seed_mode, qv, qtxt, {}, diag)
                q1a_ids = [r["tool_id"] for r in q1a_rows]
                acc_fdr_flat.record(q1a_ids, tr, corpus, tok_map, parallel_mode="all_parallel")
                acc_fdr_flat_seq.record(q1a_ids, tr, corpus, tok_map, parallel_mode="all_sequential")

                # B. FDR-Trace (Q1c)
                q1c_rows, _ = _run_q1(
                    client, Q1C_VEC, Q1C_HYBRID, seed_mode, qv, qtxt,
                    {"freq_alpha": PARAMS["freq_alpha"]}, diag,
                )
                q1c_ids = [r["tool_id"] for r in q1c_rows]
                acc_fdr_trace.record(q1c_ids, tr, corpus, tok_map, parallel_mode="all_parallel")

                # C. Schema-Only TAG (Q1a + Q5; zero trace leakage)
                schema_seeds = _make_weighted_seeds(q1a_rows)
                schema_seed_ids = [s["id"] for s in schema_seeds]
                diag["seed_parity_total"] += 1
                if schema_seed_ids == q1a_ids[: PARAMS["m_seeds"]]:
                    diag["seed_parity_ok"] += 1
                if tr["gold_set"] <= set(q1a_ids[:10]):
                    diag["q1a_full10_eps"] += 1
                q5_rows, _ = client.query_dicts(
                    Q5_SCHEMA_ONLY,
                    {
                        "seeds": schema_seeds,
                        "max_param_df": PARAMS["max_param_df"],
                        "query_vec": qv,
                        "k_cold": PARAMS["k_cold"],
                    },
                )
                if q5_rows:
                    diag["q5_nonempty"] += 1
                if tr["gold_set"] <= (set(schema_seed_ids) | {r["peer_id"] for r in q5_rows}):
                    diag["s8_u_q5_full_eps"] += 1
                schema_tag_ids = _fuse_candidates(
                    q1a_rows,
                    q5_rows,
                    sec_id_key="peer_id",
                    sec_score_key="cold_start_score",
                    w_graph=PARAMS["w_q5"],
                    w_qsim=PARAMS["w_q5_qsim"],
                    g_sat=PARAMS["g_sat_q5"],
                    anchor_k=PARAMS["anchor_k"],
                    min_sec_qsim=PARAMS["min_q5_qsim"],
                    limit=PARAMS["pool_limit"],
                )
                if tr["gold_set"] <= set(schema_tag_ids[:10]):
                    diag["schema_tag_full10_eps"] += 1
                acc_schema_tag.record(schema_tag_ids, tr, corpus, tok_map, parallel_mode="all_parallel")

                # D. Trace-Enriched TAG (Q1b + Q2 + Q3 + Q4)
                prev_q2 = diag["q2_nonempty"]
                tag_ids, stages_20 = _run_tag_pipeline(
                    client, seed_mode, qv, qtxt, use_shortest, tr["gold_set"], tool_tok_meta, diag
                )
                if tr["is_l2"]:
                    diag["q2_l2_eps"] += 1
                    if diag["q2_nonempty"] > prev_q2:
                        diag["q2_l2_nonempty"] += 1
                if (set(tag_ids[:20]) - set(q1a_ids[: PARAMS["m_seeds"]])) & tr["gold_set"]:
                    diag["q2_new_gold_eps"] += 1
                acc_trace_tag.record(tag_ids, tr, corpus, tok_map, stages_20=stages_20, parallel_mode="tag")

                # E. Regime 2: FDR-Iterative (re-runs Q1a across rounds r_0..r_{L-1})
                if not skip_regime2:
                    round_lists: list[list[str]] = [q1a_ids]
                    for r_idx in range(1, len(ep["iter_queries"])):
                        r_vec = iter_vecs[f"{eid}::r{r_idx}"]
                        r_txt = ep["iter_queries"][r_idx]
                        r_rows, _ = _run_q1(client, Q1A_VEC, Q1A_HYBRID, seed_mode, r_vec, r_txt, {}, diag)
                        round_lists.append([r["tool_id"] for r in r_rows])

                    n_rounds = len(round_lists)
                    r2_slices = ["all_multi", "multi_hop_l2"] if tr["is_l2"] else ["all_multi"]
                    for k in k_values:
                        union_ids: list[str] = []
                        seen_u: set[str] = set()
                        cum_tok = 0
                        for r_list in round_lists:
                            rk = r_list[:k]
                            cum_tok += sum(tok_map.get(tid, 0) for tid in rk)
                            for tid in rk:
                                if tid not in seen_u:
                                    seen_u.add(tid)
                                    union_ids.append(tid)
                        union_tok = sum(tok_map.get(tid, 0) for tid in union_ids)
                        union_intents = {corpus.tools[tid]["intent_key"] for tid in union_ids}
                        hit_ex = int(tr["gold_set"] <= seen_u)
                        hit_in = int(tr["gold_intents"] <= union_intents)
                        for sl in r2_slices:
                            b = r2_stats[sl][k]
                            b["n_eps"] += 1
                            b["rounds_sum"] += n_rounds
                            b["full_exact"] += hit_ex
                            b["full_intent"] += hit_in
                            b["union_tokens_sum"] += union_tok
                            b["cumul_tokens_sum"] += cum_tok

            regime1_results[seed_mode] = {
                "FDR-Flat": acc_fdr_flat.summarize(catalog_tokens),
                "FDR-Flat (all-sequential)": {
                    "parallel_batch_k20": acc_fdr_flat_seq.summarize(catalog_tokens)["parallel_batch_k20"]
                },
                "FDR-Trace": acc_fdr_trace.summarize(catalog_tokens),
                "Schema-Only TAG": acc_schema_tag.summarize(catalog_tokens),
                "Trace-Enriched TAG": acc_trace_tag.summarize(catalog_tokens),
            }
            if not skip_regime2:
                regime2_results[seed_mode] = {
                    sl: {
                        str(k): {
                            "n_eps": int(b["n_eps"]),
                            "mean_round_trips": round(b["rounds_sum"] / max(1, b["n_eps"]), 3),
                            "end_full_chain_recall_exact": round(b["full_exact"] / max(1, b["n_eps"]), 4),
                            "end_full_chain_recall_intent": round(b["full_intent"] / max(1, b["n_eps"]), 4),
                            "mean_union_tokens": round(b["union_tokens_sum"] / max(1, b["n_eps"]), 1),
                            "mean_cumulative_round_tokens": round(b["cumul_tokens_sum"] / max(1, b["n_eps"]), 1),
                        }
                        for k, b in k_map.items()
                    }
                    for sl, k_map in r2_stats.items()
                }
            diagnostics[seed_mode] = diag

        oracle_q4 = _verify_oracle_q4(client, truths, limit=200 if limit > 0 else 0)
        latency = _benchmark_warm_latency(client, truths, ep_vecs, latency_runs)
    finally:
        client.close()
        proc.terminate()
        proc.wait(timeout=30)

    return {
        "dataset": dataset,
        "elapsed_sec": round(time.time() - t0, 2),
        "n_evaluated": len(truths),
        "catalog_tools": len(corpus.tools),
        "catalog_total_tokens": catalog_tokens,
        "tool_vec_index": idx_rows,
        "full_eval_cohorts": full_cohorts,
        "ft_punctuation_safety": ft_safety,
        "shortest1_check": shortest_check,
        "oracle_q4_staging": oracle_q4,
        "diagnostics": diagnostics,
        "regime1": regime1_results,
        "regime2_fdr_iterative": regime2_results,
        "warm_latency_ms": latency,
    }


def _render_markdown(report: dict[str, Any], session_id: str) -> str:
    lines: list[str] = [
        "# TAG Evaluation Report",
        "",
        "**Version:** `1.0`  ",
        f"**AGY CLI Session ID:** `{session_id}`",
        "",
        "## Changelog",
        "- `1.0` — Generated evaluation report via `scripts/eval_tag.py` across Regime 1, Regime 2, and warm Relate latency benchmarks.",
        "",
        "---",
        "",
        f"**Hyperparameters:** `m_seeds={PARAMS['m_seeds']}`, `seed_decay={PARAMS['seed_decay']}`, "
        f"`k_bridges={PARAMS['k_bridges']}`, `k_cold={PARAMS['k_cold']}`, "
        f"`min_feeds_conf={PARAMS['min_feeds_conf']}`, `min_follow_prob={PARAMS['min_follow_prob']}`, "
        f"`min_co_prob={PARAMS['min_co_prob']}`, `freq_alpha={PARAMS['freq_alpha']}`, "
        f"`err_tiebreak={PARAMS['err_tiebreak']}`, `w_q2={PARAMS['w_q2']}`, `g_sat_q2={PARAMS['g_sat_q2']}`, "
        f"`w_q5={PARAMS['w_q5']}`, `g_sat_q5={PARAMS['g_sat_q5']}`, `warn_err={PARAMS['warn_err']}`, "
        f"`alt_sim_min={PARAMS['alt_sim_min']}`",
        "",
    ]
    for ds, res in report["datasets"].items():
        lines.extend([
            f"## Dataset: `{ds}` (`{res['n_evaluated']:,}` eval episodes, `{res['catalog_tools']:,}` tools)",
            "",
            f"- **Full cohorts:** `{json.dumps(res['full_eval_cohorts'])}`",
            f"- **FT punctuation safety:** `{json.dumps(res['ft_punctuation_safety'])}`",
            f"- **Oracle `Q4` staging:** `{json.dumps(res['oracle_q4_staging'])}`",
            "",
        ])
        for sm, methods in res["regime1"].items():
            lines.extend([
                f"### Regime 1 (`seed_mode={sm}`, `@10` / `@20` & `@B=3000`/`6000`)",
                "",
                "| Method | All Full@10 | Intent@10 | All Full@20 | L>=2 Bridge@10 | L>=2 Full@10 | ProdCov Req@10 | Mean Err@10 | Alt Win@10 | Full@B=3000 | Full@B=6000 | Par F1@20 | Seq Prec@20 | Seq Rec@20 |",
                "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
            ])
            for mname in ["FDR-Flat", "FDR-Trace", "Schema-Only TAG", "Trace-Enriched TAG"]:
                md = methods[mname]
                a10 = md["by_k"]["all_multi"]["10"]
                a20 = md["by_k"]["all_multi"]["20"]
                h10 = md["by_k"]["multi_hop_l2"]["10"]
                b3 = md["by_budget"]["all_multi"]["3000"]
                b6 = md["by_budget"]["all_multi"]["6000"]
                pb = md["parallel_batch_k20"]

                def _fmt(v: Any) -> str:
                    return f"{v:.4f}" if isinstance(v, float) else "—"

                lines.append(
                    f"| {mname} | {_fmt(a10['full_chain_recall_exact'])} | {_fmt(a10['full_chain_recall_intent'])} "
                    f"| {_fmt(a20['full_chain_recall_exact'])} | {_fmt(h10['bridge_recall_exact'])} "
                    f"| {_fmt(h10['full_chain_recall_exact'])} | {_fmt(a10['producer_cov_req_exact'])} "
                    f"| {_fmt(a10['mean_error_rate_obs'])} | {_fmt(a10['healthy_alt_win_rate'])} "
                    f"| {_fmt(b3['full_chain_recall_exact'])} | {_fmt(b6['full_chain_recall_exact'])} "
                    f"| {_fmt(pb['parallel_f1'])} | {_fmt(pb['seq_order_precision'])} | {_fmt(pb['seq_order_recall'])} |"
                )
            d = res["diagnostics"].get(sm, {})
            max_toks = {
                mname: methods[mname]["max_tokens_seen"]
                for mname in ["FDR-Flat", "FDR-Trace", "Schema-Only TAG", "Trace-Enriched TAG"]
            }
            lines.extend([
                "",
                f"- **Diagnostics (`{sm}`):** `{json.dumps(d)}`",
                f"- **Max packed tokens (`{sm}`):** `{json.dumps(max_toks)}`",
                "",
            ])

        if res["regime2_fdr_iterative"]:
            lines.extend([
                "### Regime 2 (`FDR-Iterative`, `@10`)",
                "",
                "| Seed Mode | Slice | Mean Rounds | End Full@10 | Mean Union Tokens | Mean Cumul Tokens |",
                "|---|---|---:|---:|---:|---:|",
            ])
            for sm, sl_map in res["regime2_fdr_iterative"].items():
                for sl, k_map in sl_map.items():
                    r10 = k_map["10"]
                    lines.append(
                        f"| {sm} | {sl} | {r10['mean_round_trips']:.2f} | "
                        f"{r10['end_full_chain_recall_exact']:.4f} | "
                        f"{r10['mean_union_tokens']:.1f} | {r10['mean_cumulative_round_tokens']:.1f} |"
                    )
            lines.append("")

        lines.extend([
            "### Warm Latency (`N >= 500` persistent HTTP queries)",
            "",
            "| Query | N | P50 (ms) | P95 (ms) | Mean (ms) |",
            "|---|---:|---:|---:|---:|",
        ])
        for qk, qv in res["warm_latency_ms"].items():
            lines.append(f"| `{qk}` | {qv['n']} | {qv['p50_ms']:.2f} | {qv['p95_ms']:.2f} | {qv['mean_ms']:.2f} |")
        lines.append("")

    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--datasets",
        nargs="+",
        default=["graphsyn", "looptool_23k"],
        choices=["graphsyn", "looptool_23k"],
    )
    parser.add_argument("--stores-dir", type=Path, default=STORES_DIR)
    parser.add_argument("--cache-dir", type=Path, default=CACHE_DIR)
    parser.add_argument("--k-values", nargs="+", type=int, default=[5, 10, 20])
    parser.add_argument("--budgets", nargs="+", type=int, default=[1500, 3000, 6000])
    parser.add_argument("--seed-modes", nargs="+", default=["vec", "hybrid"], choices=["vec", "hybrid"])
    parser.add_argument("--limit", type=int, default=0, help="0 for full eval split; >0 for smoke subset")
    parser.add_argument("--latency-runs", type=int, default=500)
    parser.add_argument("--use-shortest", action="store_true")
    parser.add_argument("--skip-regime2", action="store_true")
    parser.add_argument("--session-id", default="ea6217b7-9f91-47c0-aa6e-f41f02e92b4f")
    parser.add_argument("--output-json", type=Path, default=AUDITS_DIR / "eval_results.json")
    parser.add_argument("--output-md", type=Path, default=AUDITS_DIR / "eval_results.md")
    args = parser.parse_args()

    out: dict[str, Any] = {
        "hyperparameters": PARAMS,
        "k_values": args.k_values,
        "budgets": args.budgets,
        "seed_modes": args.seed_modes,
        "limit": args.limit,
        "datasets": {},
    }
    for ds in args.datasets:
        out["datasets"][ds] = evaluate_dataset(
            dataset=ds,
            stores_dir=args.stores_dir,
            cache_dir=args.cache_dir,
            k_values=args.k_values,
            budgets=args.budgets,
            seed_modes=args.seed_modes,
            limit=args.limit,
            latency_runs=args.latency_runs,
            use_shortest=args.use_shortest,
            skip_regime2=args.skip_regime2,
        )

    args.output_json.parent.mkdir(parents=True, exist_ok=True)
    args.output_json.write_text(json.dumps(out, indent=2), encoding="utf-8")
    args.output_md.parent.mkdir(parents=True, exist_ok=True)
    args.output_md.write_text(_render_markdown(out, args.session_id), encoding="utf-8")
    print(f"\nSaved JSON to {args.output_json}")
    print(f"Saved Markdown to {args.output_md}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
