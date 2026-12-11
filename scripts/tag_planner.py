#!/usr/bin/env python3
"""Shared Task 8 query pack, planner, Relate store pool, and Code-Mode compiler.

Shared cleanly across:
- `scripts/eval_tag.py` (Regime 1 & Regime 2 parity)
- `scripts/tag_mcp_server.py` (MCP 2.x stdio / streamable-http server)
- `scripts/tag_demo_app.py` (Nordic Plum interactive Web UI)

Also serves as the optional lazy embedding worker (`--embed-worker`) when invoked
with the GPU/PyTorch parent interpreter (`../.venv/bin/python`), keeping `TAG/.venv`
free of heavy ML dependencies.
"""

from __future__ import annotations

import argparse
import atexit
import json
import os
import re
import subprocess
import sys
import threading
import time
from collections import defaultdict
from pathlib import Path
from typing import Any

# Ensure sibling scripts are importable whether invoked from repo root or scripts/.
_SCRIPTS_DIR = Path(__file__).resolve().parent
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

os.environ.setdefault("TIKTOKEN_CACHE_DIR", str(Path.home() / ".cache" / "tiktoken"))


def _run_embed_worker() -> int:
    """Long-lived JSON-lines BAAI/bge-small-en-v1.5 query embedding worker."""
    os.environ.setdefault("HF_HUB_OFFLINE", "1")
    os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")
    os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")

    import torch
    from sentence_transformers import SentenceTransformer

    model_name = "BAAI/bge-small-en-v1.5"
    query_prefix = "Represent this sentence for searching relevant passages: "
    device = "cuda" if torch.cuda.is_available() else "cpu"
    try:
        model = SentenceTransformer(model_name, device=device, local_files_only=True)
    except Exception:
        # Allow download if a fresh host does not have local HF cache yet.
        os.environ.pop("HF_HUB_OFFLINE", None)
        os.environ.pop("TRANSFORMERS_OFFLINE", None)
        model = SentenceTransformer(model_name, device=device)

    sys.stdout.write(json.dumps({"ready": True, "device": device, "model": model_name}) + "\n")
    sys.stdout.flush()

    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
            if req.get("cmd") == "quit":
                break
            raw_text = str(req.get("text") or "")
            t0 = time.perf_counter()
            vec = model.encode(
                [query_prefix + raw_text],
                batch_size=1,
                normalize_embeddings=True,
                convert_to_numpy=True,
                show_progress_bar=False,
            )[0]
            dt_ms = round((time.perf_counter() - t0) * 1000.0, 2)
            resp = {"vec": [float(x) for x in vec.tolist()], "embed_ms": dt_ms}
        except Exception as exc:
            resp = {"error": str(exc)}
        sys.stdout.write(json.dumps(resp) + "\n")
        sys.stdout.flush()
    return 0


if __name__ == "__main__" and "--embed-worker" in sys.argv:
    raise SystemExit(_run_embed_worker())


import tiktoken  # noqa: E402

from audit_eval_hygiene import jaccard, tokenize  # noqa: E402
from tag_common import (  # noqa: E402
    BGE_MODEL_NAME,
    BGE_QUERY_PREFIX,
    EMBED_DIM,
    REPO_ROOT,
    STORES_DIR,
    RelateClient,
    free_port,
    get_rss_mb,
    sanitize_ft_query,
    wait_for_http,
)

DEMO_SCENARIOS_PATH = REPO_ROOT / "demo" / "curated_scenarios.json"
DEFAULT_WORKER_PYTHON = REPO_ROOT.parent / ".venv" / "bin" / "python"
SUPPORTED_DATASETS = ("graphsyn", "looptool_23k")

# ---------------------------------------------------------------------------
# Fixed Shared Task 8 Hyperparameters (locked across both datasets)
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
# Parameterized Relate v1.6.0 Cypher Queries (docs/tag_queries.md v1.05)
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
# Portable Fulltext+Graph Fallback Queries (when no query embedding is available)
# ---------------------------------------------------------------------------
Q1A_FT = """
CALL db.index.fulltext.queryNodes('tool_ft', $safe_query_text, {limit: $k_ft}) YIELD node AS t, score
WITH t, (score / (1.0 + score)) AS seed_score
ORDER BY seed_score DESC
LIMIT $limit
RETURN t.id AS tool_id, t.name AS name, seed_score
"""

Q1B_FT = """
CALL db.index.fulltext.queryNodes('tool_trace_ft', $safe_query_text, {limit: $k_ft}) YIELD node AS t, score
WITH t, (score / (1.0 + score)) * (1.0 + $freq_alpha * log(1.0 + coalesce(t.call_count, 0))) AS seed_score
ORDER BY seed_score DESC
LIMIT $limit
RETURN t.id AS tool_id, t.name AS name, t.error_rate AS error_rate, t.call_count AS call_count, seed_score
"""

Q1C_FT = """
CALL db.index.fulltext.queryNodes('tool_trace_ft', $safe_query_text, {limit: $k_ft}) YIELD node AS t, score
WITH t, (score / (1.0 + score)) * (1.0 + $freq_alpha * log(1.0 + coalesce(t.call_count, 0))) AS fdr_trace_score
ORDER BY fdr_trace_score DESC
LIMIT $limit
RETURN t.id AS tool_id, t.name AS name, fdr_trace_score
"""

Q2_EXPAND_FT = """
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
     count(DISTINCT s.id) AS seed_support
WITH cand,
     raw_bridge_score,
     seed_support,
     0.78 AS query_sim,
     raw_bridge_score * 0.28 AS bridge_score
ORDER BY bridge_score DESC
LIMIT $k_bridges
RETURN cand.id AS tool_id, cand.name AS name, cand.error_rate AS error_rate,
       cand.call_count AS call_count, bridge_score, raw_bridge_score, seed_support, query_sim
"""

# ---------------------------------------------------------------------------
# Phase 5 Metadata, Subgraph, Code-Mode & Q6 Audit Queries
# ---------------------------------------------------------------------------
Q_TOOL_DETAILS = """
UNWIND $tool_ids AS tid
MATCH (t:Tool {id: tid})
OPTIONAL MATCH (t)-[:ACCEPTS]->(p:Param)
RETURN t.id AS tool_id,
       t.name AS name,
       t.category AS category,
       t.description AS description,
       t.call_count AS call_count,
       t.error_rate AS error_rate,
       t.avg_latency_ms AS avg_latency_ms,
       [x IN collect({
         name: p.name,
         leaf_key: p.leaf_key,
         json_type: p.json_type,
         required: p.required,
         description: p.description
       }) WHERE x.name IS NOT NULL] AS params
"""

Q_TOOL_LOOKUP_BY_NAME = """
UNWIND $names AS nm
MATCH (t:Tool {name: nm})
RETURN t.id AS tool_id, t.name AS name
"""

Q_SUBGRAPH_EDGES = """
WITH $tool_ids AS sel
UNWIND sel AS tid
MATCH (a:Tool {id: tid})-[r:FEEDS|FOLLOWED_BY]->(b:Tool)
WHERE b.id IN sel AND a.id <> b.id
RETURN a.id AS src, b.id AS dst, type(r) AS rel_type,
       r.from_key AS from_key, r.to_param AS to_param,
       r.match_kind AS match_kind, r.count AS count,
       coalesce(r.confidence, r.cond_prob, 0.0) AS weight
UNION ALL
WITH $tool_ids AS sel
UNWIND sel AS tid
MATCH (a:Tool {id: tid})-[r:CO_OCCURS]->(b:Tool)
WHERE b.id IN sel AND a.id <> b.id
RETURN a.id AS src, b.id AS dst, 'CO_OCCURS' AS rel_type,
       null AS from_key, null AS to_param,
       null AS match_kind, r.count AS count,
       coalesce(r.cond_prob, 0.0) AS weight
"""

Q_FEEDS_PARAM_BINDINGS = """
WITH $tool_ids AS sel
UNWIND sel AS cid
MATCH (cons:Tool {id: cid})-[:ACCEPTS]->(p:Param)
MATCH (prod:Tool)-[:EMITS]->(ok:OutputKey)-[fp:FEEDS_PARAM]->(p)
WHERE prod.id IN sel AND prod.id <> cons.id AND fp.confidence >= $min_feeds_conf
RETURN prod.id AS producer_id,
       prod.name AS producer_name,
       ok.key_path AS from_key,
       cons.id AS consumer_id,
       cons.name AS consumer_name,
       p.name AS to_param,
       p.json_type AS param_type,
       p.required AS required,
       fp.match_kind AS match_kind,
       fp.confidence AS confidence
ORDER BY fp.confidence DESC
"""

Q6_BOTTLENECKS = """
MATCH (t:Tool)-[f:FEEDS]->(dst:Tool)
WHERE t.call_count >= 5 AND t.error_rate >= 0.30
RETURN t.id AS tool_id,
       t.name AS name,
       t.category AS category,
       t.error_rate AS error_rate,
       t.call_count AS calls,
       count(DISTINCT dst) AS blocked_consumers
ORDER BY blocked_consumers DESC, error_rate DESC
LIMIT $limit
"""

Q6_UNCALLED = """
MATCH (t:Tool)
WHERE coalesce(t.call_count, 0) = 0
RETURN t.id AS uncalled_tool_id,
       t.name AS name,
       t.category AS category,
       NOT EXISTS { (t)-[:FEEDS|FOLLOWED_BY|CO_OCCURS]-() } AS isolated_dead_end
ORDER BY isolated_dead_end DESC, name ASC
LIMIT $limit
"""

Q6_HOT_CHAINS = """
MATCH (a:Tool)-[r:FEEDS|FOLLOWED_BY]->(b:Tool)
WHERE r.count >= 3
RETURN a.id AS src,
       a.name AS src_name,
       b.id AS dst,
       b.name AS dst_name,
       type(r) AS rel_type,
       r.count AS support,
       coalesce(r.confidence, r.cond_prob) AS strength,
       r.from_key AS from_key,
       r.to_param AS to_param
ORDER BY r.count DESC, strength DESC
LIMIT $limit
"""

Q6_TOOL_SUMMARY = """
MATCH (t:Tool)
RETURN count(t) AS total_tools,
       sum(CASE WHEN coalesce(t.call_count, 0) = 0 THEN 1 ELSE 0 END) AS uncalled_tools,
       sum(CASE WHEN coalesce(t.call_count, 0) >= 5 AND coalesce(t.error_rate, 0.0) >= 0.30 THEN 1 ELSE 0 END) AS high_error_tools
"""

Q6_GRAPH_COUNTS = "CALL db.stats.retrieve('GRAPH COUNTS')"
Q_ONTOLOGY_GET = "CALL db.ontology.get('json') YIELD ontology RETURN ontology"

Q_ALL_TOOL_SCHEMAS = """
MATCH (t:Tool)
OPTIONAL MATCH (t)-[:ACCEPTS]->(p:Param)
RETURN t.id AS tool_id,
       t.name AS name,
       t.description AS description,
       t.category AS category,
       collect({
         name: p.name,
         json_type: p.json_type,
         required: p.required,
         description: p.description
       }) AS params
"""


# ---------------------------------------------------------------------------
# Shared Core Planner Functions (imported by eval_tag.py for 100% parity)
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
            ready = [min(remaining, key=lambda t: in_deg[t])]
        for u in ready:
            remaining.remove(u)
            for v, _ in adj.get(u, []):
                if v in remaining:
                    stages[v] = max(stages[v], stages[u] + 1)
                    in_deg[v] = max(0, in_deg[v] - 1)
    return stages


# ---------------------------------------------------------------------------
# Token Counting & Formatting Helpers
# ---------------------------------------------------------------------------
class TokenCounter:
    """Count schema tokens using tiktoken cl100k_base with offline-safe fallback."""

    def __init__(self) -> None:
        self.encoder: Any = None
        self.name = "char_approx"
        try:
            self.encoder = tiktoken.get_encoding("cl100k_base")
            self.name = "tiktoken_cl100k_base"
        except Exception:
            self.encoder = None

    def count_text(self, text: str) -> int:
        if self.encoder is not None:
            return len(self.encoder.encode(text))
        return max(1, (len(text) + 3) // 4)

    def count_tool_schema(self, row: dict[str, Any]) -> int:
        props: dict[str, Any] = {}
        req: list[str] = []
        for p in sorted(row.get("params") or [], key=lambda x: str(x.get("name") or "")):
            pname = str(p.get("name") or "")
            if not pname:
                continue
            props[pname] = {
                "type": str(p.get("json_type") or "any"),
                "description": str(p.get("description") or ""),
            }
            if p.get("required"):
                req.append(pname)
        obj: dict[str, Any] = {
            "name": str(row.get("name") or ""),
            "description": str(row.get("description") or ""),
            "parameters": {
                "type": "object",
                "properties": props,
                "required": req,
            },
        }
        cat = row.get("category")
        if cat:
            obj["category"] = str(cat)
        dumped = json.dumps(obj, ensure_ascii=False, separators=(",", ":"))
        return self.count_text(dumped)


# ---------------------------------------------------------------------------
# Relate Store Pool (one read-only `relate serve` per active `.rl` bundle)
# ---------------------------------------------------------------------------
class StoreHandle:
    """Thread-safe wrapper around one `relate serve --read-only` process."""

    def __init__(self, dataset: str, db_path: Path) -> None:
        self.dataset = dataset
        self.db_path = db_path
        self.lock = threading.RLock()
        self.port = free_port()
        self.proc: subprocess.Popen[str] | None = None
        self.client: RelateClient | None = None
        self._catalog_meta: dict[str, Any] | None = None
        self._ontology_cache: dict[str, Any] | None = None
        self._graph_counts_cache: list[dict[str, Any]] | None = None
        self._start()

    def _start(self) -> None:
        if not self.db_path.exists():
            raise FileNotFoundError(f"Relate database not found: {self.db_path}")
        cmd = [
            "relate",
            "serve",
            "--database",
            str(self.db_path),
            "--http",
            str(self.port),
            "--auth",
            "relate:tag",
            "--read-only",
            "--preview",
            "ontology",
        ]
        self.proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        base_url = f"http://127.0.0.1:{self.port}"
        try:
            wait_for_http(f"{base_url}/", timeout_s=30.0)
        except Exception as exc:
            self.close()
            raise RuntimeError(f"relate serve failed on {self.db_path}: {exc}") from exc
        self.client = RelateClient(base_url, auth=("relate", "tag"), timeout=60.0)

    def query_dicts(
        self, statement: str, parameters: dict[str, Any] | None = None
    ) -> tuple[list[dict[str, Any]], float]:
        with self.lock:
            if self.client is None:
                raise RuntimeError(f"Relate client closed for {self.dataset}")
            return self.client.query_dicts(statement, parameters)

    def rss_mb(self) -> float:
        return get_rss_mb(self.proc.pid) if self.proc else -1.0

    def pid(self) -> int | None:
        return self.proc.pid if self.proc else None

    def get_ontology(self) -> dict[str, Any]:
        if self._ontology_cache is not None:
            return self._ontology_cache
        rows, _ = self.query_dicts(Q_ONTOLOGY_GET)
        raw = rows[0].get("ontology") if rows else "{}"
        parsed = json.loads(raw) if isinstance(raw, str) else (raw or {})
        self._ontology_cache = parsed
        return parsed

    def get_graph_counts(self) -> list[dict[str, Any]]:
        if self._graph_counts_cache is not None:
            return self._graph_counts_cache
        rows, _ = self.query_dicts(Q6_GRAPH_COUNTS)
        self._graph_counts_cache = rows
        return rows

    def get_catalog_meta(self, tok_counter: TokenCounter) -> dict[str, Any]:
        if self._catalog_meta is not None:
            return self._catalog_meta
        rows, dt_ms = self.query_dicts(Q_ALL_TOOL_SCHEMAS)
        total_tokens = sum(tok_counter.count_tool_schema(r) for r in rows)
        self._catalog_meta = {
            "catalog_tools": len(rows),
            "catalog_total_tokens": total_tokens,
            "token_counter": tok_counter.name,
            "scan_ms": round(dt_ms, 2),
        }
        return self._catalog_meta

    def close(self) -> None:
        with self.lock:
            if self.client is not None:
                try:
                    self.client.close()
                except Exception:
                    pass
                self.client = None
            if self.proc is not None:
                if self.proc.poll() is None:
                    self.proc.terminate()
                    try:
                        self.proc.wait(timeout=10)
                    except subprocess.TimeoutExpired:
                        self.proc.kill()
                        self.proc.wait(timeout=5)
                self.proc = None


class RelateStorePool:
    """Manages active `relate serve` handles cleanly across datasets."""

    def __init__(
        self,
        stores_dir: Path = STORES_DIR,
        custom_databases: dict[str, Path] | None = None,
    ) -> None:
        self.stores_dir = stores_dir
        self.db_paths: dict[str, Path] = {
            ds: stores_dir / f"{ds}.rl" for ds in SUPPORTED_DATASETS
        }
        if custom_databases:
            self.db_paths.update(custom_databases)
        self._handles: dict[str, StoreHandle] = {}
        self._lock = threading.Lock()
        self._relate_version: str | None = None
        atexit.register(self.close_all)

    def available_datasets(self) -> list[str]:
        return [ds for ds, p in self.db_paths.items() if p.exists()]

    def relate_version(self) -> str:
        if self._relate_version is None:
            try:
                res = subprocess.run(["relate", "--version"], capture_output=True, text=True, timeout=5)
                self._relate_version = (res.stdout.splitlines()[0].strip() if res.stdout else "Relate v1.6.0")
            except Exception:
                self._relate_version = "Relate v1.6.0"
        return self._relate_version

    def get(self, dataset: str) -> StoreHandle:
        if dataset not in self.db_paths:
            raise ValueError(f"Unknown dataset '{dataset}'; expected one of {sorted(self.db_paths.keys())}")
        with self._lock:
            handle = self._handles.get(dataset)
            if handle is None:
                handle = StoreHandle(dataset, self.db_paths[dataset])
                self._handles[dataset] = handle
            return handle

    def prewarm(self, datasets: list[str] | None = None) -> None:
        targets = datasets if datasets is not None else self.available_datasets()
        for ds in targets:
            if self.db_paths[ds].exists():
                self.get(ds)

    def status(self, tok_counter: TokenCounter) -> dict[str, Any]:
        stores: dict[str, Any] = {}
        for ds, p in self.db_paths.items():
            h = self._handles.get(ds)
            if h is not None:
                ont = h.get_ontology()
                cat_meta = h.get_catalog_meta(tok_counter)
                stores[ds] = {
                    "active": True,
                    "database": str(p.relative_to(REPO_ROOT)) if p.is_relative_to(REPO_ROOT) else str(p),
                    "size_mb": round(p.stat().st_size / (1024.0 * 1024.0), 2),
                    "port": h.port,
                    "pid": h.pid(),
                    "rss_mb": h.rss_mb(),
                    "ontology_id": ont.get("id"),
                    "ontology_schema": ont.get("schema"),
                    "ontology_nodes": sorted(list((ont.get("nodes") or {}).keys())),
                    "ontology_relationships": sorted(list((ont.get("relationships") or {}).keys())),
                    "catalog_tools": cat_meta["catalog_tools"],
                    "catalog_total_tokens": cat_meta["catalog_total_tokens"],
                }
            else:
                stores[ds] = {
                    "active": False,
                    "exists": p.exists(),
                    "database": str(p.relative_to(REPO_ROOT)) if p.is_relative_to(REPO_ROOT) else str(p),
                    "size_mb": round(p.stat().st_size / (1024.0 * 1024.0), 2) if p.exists() else 0.0,
                }
        return {
            "relate_version": self.relate_version(),
            "stores": stores,
        }

    def close_all(self) -> None:
        with self._lock:
            for h in self._handles.values():
                h.close()
            self._handles.clear()


# ---------------------------------------------------------------------------
# Three-Tier Query Embedder (Preset -> Lazy ../.venv Worker -> Fulltext Fallback)
# ---------------------------------------------------------------------------
class QueryEmbedder:
    """Resolves query embeddings via curated presets, ../.venv worker, or fallback."""

    def __init__(
        self,
        scenarios_path: Path = DEMO_SCENARIOS_PATH,
        worker_python: Path | None = None,
    ) -> None:
        self.scenarios_path = scenarios_path
        env_py = os.environ.get("TAG_EMBED_PYTHON")
        if worker_python is not None:
            self.worker_python = worker_python
        elif env_py:
            self.worker_python = Path(env_py)
        else:
            self.worker_python = DEFAULT_WORKER_PYTHON

        self._scenarios: list[dict[str, Any]] = []
        self._by_id: dict[str, dict[str, Any]] = {}
        self._by_text: dict[tuple[str, str], dict[str, Any]] = {}
        self._load_scenarios()

        self._lock = threading.Lock()
        self._worker_proc: subprocess.Popen[str] | None = None
        self._worker_failed_reason: str | None = None
        self._worker_ready_meta: dict[str, Any] | None = None
        self._local_model: Any = None
        atexit.register(self.close)

    def _load_scenarios(self) -> None:
        if not self.scenarios_path.exists():
            return
        payload = json.loads(self.scenarios_path.read_text(encoding="utf-8"))
        items = payload.get("scenarios", payload) if isinstance(payload, dict) else payload
        if not isinstance(items, list):
            return
        self._scenarios = items
        for sc in items:
            sid = str(sc.get("id") or "")
            ds = str(sc.get("dataset") or "")
            qt = str(sc.get("query_text") or "").strip()
            rp = str(sc.get("raw_prompt") or "").strip()
            if sid:
                self._by_id[sid] = sc
            if qt and ds:
                self._by_text[(ds, qt)] = sc
            if rp and ds and (ds, rp) not in self._by_text:
                self._by_text[(ds, rp)] = sc

    def list_scenarios(self, dataset: str | None = None) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        for sc in self._scenarios:
            if dataset and sc.get("dataset") != dataset:
                continue
            out.append({k: v for k, v in sc.items() if k != "query_vec"})
        return out

    def get_scenario(self, scenario_id: str) -> dict[str, Any] | None:
        return self._by_id.get(scenario_id)

    def _can_use_local_st(self) -> bool:
        try:
            import importlib.util
            return importlib.util.find_spec("sentence_transformers") is not None
        except Exception:
            return False

    def _worker_available(self) -> bool:
        if os.environ.get("TAG_FORCE_FALLBACK") == "1":
            return False
        if self._worker_failed_reason is not None:
            return False
        return self.worker_python.exists() or self._can_use_local_st()

    def status(self) -> dict[str, Any]:
        has_worker_py = self.worker_python.exists() and os.environ.get("TAG_FORCE_FALLBACK") != "1"
        has_local = self._can_use_local_st() and os.environ.get("TAG_FORCE_FALLBACK") != "1"
        if self._worker_proc is not None and self._worker_proc.poll() is None:
            active_tier = "vector+hybrid via ../.venv"
        elif has_worker_py and self._worker_failed_reason is None:
            active_tier = "vector+hybrid via ../.venv (lazy)"
        elif has_local and self._worker_failed_reason is None:
            active_tier = "vector+hybrid via local sentence_transformers"
        else:
            active_tier = "fulltext+graph fallback"
        return {
            "active_custom_mode": active_tier,
            "worker_python": str(self.worker_python),
            "worker_python_exists": self.worker_python.exists(),
            "worker_running": self._worker_proc is not None and self._worker_proc.poll() is None,
            "worker_meta": self._worker_ready_meta,
            "fallback_reason": self._worker_failed_reason,
            "preset_count": len(self._scenarios),
        }

    def _embed_via_worker(self, text: str) -> tuple[list[float], float, str]:
        with self._lock:
            if self.worker_python.exists():
                if self._worker_proc is None or self._worker_proc.poll() is not None:
                    cmd = [str(self.worker_python), "-u", str(Path(__file__).resolve()), "--embed-worker"]
                    try:
                        proc = subprocess.Popen(
                            cmd,
                            stdin=subprocess.PIPE,
                            stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE,
                            text=True,
                        )
                    except Exception as exc:
                        self._worker_failed_reason = str(exc)
                        raise
                    assert proc.stdout is not None
                    ready_line = proc.stdout.readline().strip()
                    if not ready_line:
                        err_txt = proc.stderr.read() if proc.stderr else ""
                        proc.terminate()
                        self._worker_failed_reason = err_txt or "embed worker exited before ready"
                        raise RuntimeError(self._worker_failed_reason)
                    ready_obj = json.loads(ready_line)
                    if not ready_obj.get("ready"):
                        proc.terminate()
                        self._worker_failed_reason = str(ready_obj)
                        raise RuntimeError(self._worker_failed_reason)
                    self._worker_proc = proc
                    self._worker_ready_meta = ready_obj

                assert self._worker_proc.stdin is not None and self._worker_proc.stdout is not None
                self._worker_proc.stdin.write(json.dumps({"text": text}) + "\n")
                self._worker_proc.stdin.flush()
                resp_line = self._worker_proc.stdout.readline().strip()
                if not resp_line:
                    raise RuntimeError("Embed worker returned EOF")
                resp = json.loads(resp_line)
                if "error" in resp:
                    raise RuntimeError(resp["error"])
                return resp["vec"], float(resp.get("embed_ms", 0.0)), "vector+hybrid via ../.venv"

            # Optional local sentence_transformers fallback when ../.venv does not exist
            if self._local_model is None:
                from sentence_transformers import SentenceTransformer
                self._local_model = SentenceTransformer(BGE_MODEL_NAME)
            t0 = time.perf_counter()
            vec = self._local_model.encode(
                [BGE_QUERY_PREFIX + text],
                batch_size=1,
                normalize_embeddings=True,
                convert_to_numpy=True,
                show_progress_bar=False,
            )[0]
            dt_ms = round((time.perf_counter() - t0) * 1000.0, 2)
            return [float(x) for x in vec.tolist()], dt_ms, "vector+hybrid via local sentence_transformers"

    def resolve(
        self,
        query_or_id: str,
        dataset: str,
        force_fallback: bool = False,
    ) -> tuple[str, list[float] | None, str, dict[str, Any] | None, float]:
        """Return (query_text, query_vec_or_None, embedding_mode, scenario_meta, embed_ms)."""
        raw = (query_or_id or "").strip()
        sc = self._by_id.get(raw) or self._by_text.get((dataset, raw))
        if sc is not None and not force_fallback:
            q_vec = sc.get("query_vec")
            if isinstance(q_vec, list) and len(q_vec) == EMBED_DIM:
                return str(sc["query_text"]), [float(x) for x in q_vec], "cached preset", sc, 0.0

        query_text = str(sc["query_text"]) if sc is not None else raw
        if not force_fallback and os.environ.get("TAG_FORCE_FALLBACK") != "1" and self._worker_available():
            try:
                vec, embed_ms, mode_label = self._embed_via_worker(query_text)
                return query_text, vec, mode_label, sc, embed_ms
            except Exception as exc:
                self._worker_failed_reason = str(exc)

        return query_text, None, "fulltext+graph fallback", sc, 0.0

    def close(self) -> None:
        with self._lock:
            if self._worker_proc is not None:
                if self._worker_proc.poll() is None:
                    try:
                        if self._worker_proc.stdin:
                            self._worker_proc.stdin.write(json.dumps({"cmd": "quit"}) + "\n")
                            self._worker_proc.stdin.flush()
                        self._worker_proc.wait(timeout=3)
                    except Exception:
                        self._worker_proc.terminate()
                        try:
                            self._worker_proc.wait(timeout=3)
                        except subprocess.TimeoutExpired:
                            self._worker_proc.kill()
                            self._worker_proc.wait(timeout=3)
                self._worker_proc = None


# ---------------------------------------------------------------------------
# Trace Helper & Code-Mode Skeleton Generator
# ---------------------------------------------------------------------------
def _display_params(params: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for k, v in params.items():
        if k == "query_vec" and isinstance(v, list):
            out[k] = f"[{len(v)}-dim FLOAT32 unit vector]"
        else:
            out[k] = v
    return out


def _py_ident(name: str, used: set[str]) -> str:
    slug = re.sub(r"[^a-zA-Z0-9_]+", "_", name.lower()).strip("_") or "tool"
    if slug[0].isdigit():
        slug = f"t_{slug}"
    base = f"res_{slug[:36]}"
    cand = base
    idx = 2
    while cand in used:
        cand = f"{base}_{idx}"
        idx += 1
    used.add(cand)
    return cand


def _format_arg_expr(val_expr: str, raw_key: str) -> str:
    if not raw_key or raw_key == "<root>":
        return val_expr
    parts = [p.rstrip("[]") for p in raw_key.split(".") if p]
    expr = val_expr
    for p in parts:
        expr += f"[{json.dumps(p)}]"
    return expr


def _build_python_skeleton(
    stages: list[dict[str, Any]],
    dataflow_bindings: list[dict[str, Any]],
    unresolved_gaps: list[dict[str, Any]],
    reliability_warnings: list[dict[str, Any]],
) -> str:
    """Render a deterministic async Python code-mode orchestration skeleton."""
    lines: list[str] = [
        "import asyncio",
        "from typing import Any",
        "",
        "async def execute_pipeline(ctx: Any, inputs: dict[str, Any]) -> dict[str, Any]:",
        '    """TAG Code-Mode Skeleton (Q4 topological stages + Q3/FEEDS_PARAM dataflow)."""',
    ]

    # Map (consumer_id, to_param) -> strongest binding
    best_binding: dict[tuple[str, str], dict[str, Any]] = {}
    for b in dataflow_bindings:
        key = (b["consumer_id"], b["to_param"])
        if key not in best_binding or b["confidence"] > best_binding[key]["confidence"]:
            best_binding[key] = b

    warn_by_tid = {w["tool_id"]: w for w in reliability_warnings}
    gap_by_tid: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for g in unresolved_gaps:
        gap_by_tid[g["target_tool"]].append(g)

    used_vars: set[str] = set()
    var_by_tid: dict[str, str] = {}
    for st in stages:
        for t in st["tools"]:
            var_by_tid[t["tool_id"]] = _py_ident(t["name"], used_vars)

    def _call_kwargs(t: dict[str, Any]) -> tuple[list[str], list[str]]:
        tid = t["tool_id"]
        kwargs: list[str] = []
        notes: list[str] = []
        seen_params: set[str] = set()
        for p in t.get("params") or []:
            pname = str(p.get("name") or "")
            if not pname or pname in seen_params:
                continue
            seen_params.add(pname)
            b = best_binding.get((tid, pname))
            if b and b["producer_id"] in var_by_tid:
                src_var = var_by_tid[b["producer_id"]]
                expr = _format_arg_expr(src_var, str(b.get("from_key") or ""))
                kwargs.append(
                    f'{json.dumps(pname)}: {expr},  # <- {b["producer_name"]}.{b["from_key"]} '
                    f'({b["match_kind"]}, conf={b["confidence"]:.2f})'
                )
            elif p.get("required"):
                kwargs.append(f'{json.dumps(pname)}: inputs[{json.dumps(pname)}],  # required input')
        for g in gap_by_tid.get(tid, []):
            prods = g.get("candidate_producers") or []
            if prods:
                top_p = prods[0]
                notes.append(
                    f"# GAP[{g['missing_param']}]: consider external producer {top_p['producer_id']} "
                    f"({top_p.get('from_key')}, conf={float(top_p.get('confidence') or 0.0):.2f})"
                )
        return kwargs, notes

    for st in stages:
        s_idx = st["stage_idx"]
        tools = st["tools"]
        if not tools:
            continue
        lines.append("")
        if len(tools) >= 2:
            lines.append(f"    # Stage {s_idx}: parallel batch ({len(tools)} independent calls)")
        else:
            lines.append(f"    # Stage {s_idx}: sequential dependency step")

        for t in tools:
            w = warn_by_tid.get(t["tool_id"])
            if w:
                alts = w.get("healthier_alts") or []
                alt_txt = (
                    f" -> prefer {alts[0]['name']} (err={alts[0]['err']:.2f}, sim={alts[0]['sim']:.2f})"
                    if alts
                    else ""
                )
                lines.append(
                    f"    # WARNING: {t['name']} has train error_rate={w['error_rate']:.2f} "
                    f"({w['call_count']} calls){alt_txt}"
                )
            _, gap_notes = _call_kwargs(t)
            lines.extend(f"    {n}" for n in gap_notes)

        if len(tools) >= 2:
            lhs = ", ".join(var_by_tid[t["tool_id"]] for t in tools)
            lines.append(f"    {lhs} = await asyncio.gather(")
            for t in tools:
                kwargs, _ = _call_kwargs(t)
                if kwargs:
                    lines.append(f'        ctx.call_tool({json.dumps(t["name"])}, {{')
                    for kw in kwargs:
                        lines.append(f"            {kw}")
                    lines.append("        }),")
                else:
                    lines.append(f'        ctx.call_tool({json.dumps(t["name"])}, {{}}),')
            lines.append("    )")
        else:
            t = tools[0]
            vname = var_by_tid[t["tool_id"]]
            kwargs, _ = _call_kwargs(t)
            if kwargs:
                lines.append(f'    {vname} = await ctx.call_tool({json.dumps(t["name"])}, {{')
                for kw in kwargs:
                    lines.append(f"        {kw}")
                lines.append("    })")
            else:
                lines.append(f'    {vname} = await ctx.call_tool({json.dumps(t["name"])}, {{}})')

    ret_items = ", ".join(
        f'{json.dumps(f"stage_{st['stage_idx']}")}: [{", ".join(var_by_tid[t["tool_id"]] for t in st["tools"])}]'
        for st in stages
        if st["tools"]
    )
    lines.append("")
    lines.append(f"    return {{{ret_items}}}")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Live TAG Planner (Agents + Executors + Tool Authors)
# ---------------------------------------------------------------------------
class TagPlanner:
    """Executes live Relate TAG planning, Code-Mode compilation, and Q6 audits."""

    def __init__(
        self,
        pool: RelateStorePool | None = None,
        embedder: QueryEmbedder | None = None,
    ) -> None:
        self.pool = pool or RelateStorePool()
        self.embedder = embedder or QueryEmbedder()
        self.tok_counter = TokenCounter()

    def close(self) -> None:
        self.embedder.close()
        self.pool.close_all()

    def _fetch_tool_details(
        self, handle: StoreHandle, tool_ids: list[str], trace: list[dict[str, Any]]
    ) -> tuple[dict[str, dict[str, Any]], float]:
        if not tool_ids:
            return {}, 0.0
        uniq = list(dict.fromkeys(tool_ids))
        rows, dt_ms = handle.query_dicts(Q_TOOL_DETAILS, {"tool_ids": uniq})
        trace.append({
            "step": "details",
            "description": "Fetch tool metadata and input parameter schemas from Relate",
            "statement": Q_TOOL_DETAILS.strip(),
            "parameters": {"tool_ids": uniq},
            "latency_ms": round(dt_ms, 2),
            "rows_returned": len(rows),
        })
        out: dict[str, dict[str, Any]] = {}
        for r in rows:
            r["schema_tokens"] = self.tok_counter.count_tool_schema(r)
            out[r["tool_id"]] = r
        return out, dt_ms

    def _fetch_subgraph_edges(
        self, handle: StoreHandle, tool_ids: list[str], trace: list[dict[str, Any]]
    ) -> tuple[list[dict[str, Any]], float]:
        if len(tool_ids) < 2:
            return [], 0.0
        uniq = list(dict.fromkeys(tool_ids))
        rows, dt_ms = handle.query_dicts(Q_SUBGRAPH_EDGES, {"tool_ids": uniq})
        trace.append({
            "step": "subgraph_edges",
            "description": "Retrieve connecting FEEDS, FOLLOWED_BY, and CO_OCCURS edges",
            "statement": Q_SUBGRAPH_EDGES.strip(),
            "parameters": {"tool_ids": uniq},
            "latency_ms": round(dt_ms, 2),
            "rows_returned": len(rows),
        })
        return rows, dt_ms

    def _fetch_feeds_param_bindings(
        self, handle: StoreHandle, tool_ids: list[str], trace: list[dict[str, Any]]
    ) -> tuple[list[dict[str, Any]], float]:
        if len(tool_ids) < 2:
            return [], 0.0
        uniq = list(dict.fromkeys(tool_ids))
        params = {"tool_ids": uniq, "min_feeds_conf": PARAMS["min_feeds_conf"]}
        rows, dt_ms = handle.query_dicts(Q_FEEDS_PARAM_BINDINGS, params)
        trace.append({
            "step": "feeds_param_bindings",
            "description": "Resolve typed OutputKey -[:FEEDS_PARAM]-> Param bindings across selected tools",
            "statement": Q_FEEDS_PARAM_BINDINGS.strip(),
            "parameters": params,
            "latency_ms": round(dt_ms, 2),
            "rows_returned": len(rows),
        })
        return rows, dt_ms

    def plan_tools(
        self,
        query: str,
        dataset: str = "graphsyn",
        k: int = 10,
        mode: str = "hybrid",
        include_baselines: bool = True,
        use_shortest: bool = True,
        force_fallback: bool = False,
    ) -> dict[str, Any]:
        """Run TAG (Q1b + Q2 + Q3 + Q4) alongside FDR-Flat (Q1a) and FDR-Trace (Q1c)."""
        t_wall0 = time.perf_counter()
        k = max(1, min(int(k), 40))
        if mode not in ("vec", "hybrid"):
            raise ValueError(f"Unsupported mode '{mode}'; choose 'vec' or 'hybrid'.")

        handle = self.pool.get(dataset)
        cat_meta = handle.get_catalog_meta(self.tok_counter)
        query_text, q_vec, embedding_mode, scenario_meta, embed_ms = self.embedder.resolve(
            query, dataset, force_fallback=force_fallback
        )

        trace: list[dict[str, Any]] = []
        latencies: dict[str, float] = {"embed_ms": round(embed_ms, 2)}
        ft_stats = {"ft_empty_fallbacks": 0}
        safe_txt = sanitize_ft_query(query_text)

        # Fallback path when no query embedding is available
        if q_vec is None:
            mode_used = "fulltext_fallback"
            if not safe_txt:
                return {
                    "dataset": dataset,
                    "query": query_text,
                    "mode_requested": mode,
                    "mode_used": mode_used,
                    "embedding_mode": embedding_mode,
                    "warning": "No alphanumeric tokens found in query under fulltext+graph fallback mode.",
                    "k": k,
                    "scenario_meta": {
                        kk: vv for kk, vv in (scenario_meta or {}).items() if kk != "query_vec"
                    } if scenario_meta else None,
                    "tag_candidates": [],
                    "baselines": {"fdr_flat": [], "fdr_trace": []} if include_baselines else None,
                    "comparison": {},
                    "graph_edges": [],
                    "q3_gaps": [],
                    "q4_stages": [],
                    "token_savings": {
                        "tag_tokens": 0,
                        "fdr_flat_tokens": 0,
                        "fdr_trace_tokens": 0,
                        "catalog_total_tokens": cat_meta["catalog_total_tokens"],
                        "catalog_tools": cat_meta["catalog_tools"],
                        "reduction_ratio": 0.0,
                        "pct_of_catalog": 0.0,
                        "token_counter": cat_meta["token_counter"],
                    },
                    "latencies_ms": latencies,
                    "cypher_trace": trace,
                }

            q1b_params = {
                "k_ft": PARAMS["k_ft"],
                "safe_query_text": safe_txt,
                "freq_alpha": PARAMS["freq_alpha"],
                "limit": PARAMS["pool_limit"],
            }
            q1b_rows, dt_q1b = handle.query_dicts(Q1B_FT, q1b_params)
            trace.append({
                "step": "Q1b_ft",
                "description": "Trace-aligned fulltext seed retrieval (fallback mode)",
                "statement": Q1B_FT.strip(),
                "parameters": q1b_params,
                "latency_ms": round(dt_q1b, 2),
                "rows_returned": len(q1b_rows),
            })
            latencies["q1b_ms"] = round(dt_q1b, 2)

            q1a_rows: list[dict[str, Any]] = []
            q1c_rows: list[dict[str, Any]] = []
            if include_baselines:
                q1a_params = {"k_ft": PARAMS["k_ft"], "safe_query_text": safe_txt, "limit": k}
                q1a_rows, dt_q1a = handle.query_dicts(Q1A_FT, q1a_params)
                trace.append({
                    "step": "Q1a_ft",
                    "description": "FDR-Flat baseline (fulltext fallback)",
                    "statement": Q1A_FT.strip(),
                    "parameters": q1a_params,
                    "latency_ms": round(dt_q1a, 2),
                    "rows_returned": len(q1a_rows),
                })
                latencies["q1a_ms"] = round(dt_q1a, 2)

                q1c_params = {
                    "k_ft": PARAMS["k_ft"],
                    "safe_query_text": safe_txt,
                    "freq_alpha": PARAMS["freq_alpha"],
                    "limit": k,
                }
                q1c_rows, dt_q1c = handle.query_dicts(Q1C_FT, q1c_params)
                trace.append({
                    "step": "Q1c_ft",
                    "description": "FDR-Trace baseline (fulltext fallback)",
                    "statement": Q1C_FT.strip(),
                    "parameters": q1c_params,
                    "latency_ms": round(dt_q1c, 2),
                    "rows_returned": len(q1c_rows),
                })
                latencies["q1c_ms"] = round(dt_q1c, 2)
        else:
            use_hyb = mode == "hybrid" and bool(safe_txt)
            mode_used = "hybrid" if use_hyb else "vec"
            if mode == "hybrid" and not safe_txt:
                ft_stats["ft_empty_fallbacks"] += 1

            q1b_stmt = Q1B_HYBRID if use_hyb else Q1B_VEC
            q1b_params = {
                "k_vec": PARAMS["k_vec"],
                "query_vec": q_vec,
                "freq_alpha": PARAMS["freq_alpha"],
                "limit": PARAMS["pool_limit"],
            }
            if use_hyb:
                q1b_params.update({
                    "k_ft": PARAMS["k_ft"],
                    "w_vec": PARAMS["w_vec"],
                    "w_ft": PARAMS["w_ft"],
                    "safe_query_text": safe_txt,
                })
            q1b_rows, dt_q1b = handle.query_dicts(q1b_stmt, q1b_params)
            trace.append({
                "step": "Q1b",
                "description": f"Trace-aligned TAG seed search ({mode_used})",
                "statement": q1b_stmt.strip(),
                "parameters": _display_params(q1b_params),
                "latency_ms": round(dt_q1b, 2),
                "rows_returned": len(q1b_rows),
            })
            latencies["q1b_ms"] = round(dt_q1b, 2)

            q1a_rows = []
            q1c_rows = []
            if include_baselines:
                q1a_stmt = Q1A_HYBRID if use_hyb else Q1A_VEC
                q1a_params: dict[str, Any] = {
                    "k_vec": PARAMS["k_vec"],
                    "query_vec": q_vec,
                    "limit": k,
                }
                if use_hyb:
                    q1a_params.update({
                        "k_ft": PARAMS["k_ft"],
                        "w_vec": PARAMS["w_vec"],
                        "w_ft": PARAMS["w_ft"],
                        "safe_query_text": safe_txt,
                    })
                q1a_rows, dt_q1a = handle.query_dicts(q1a_stmt, q1a_params)
                trace.append({
                    "step": "Q1a",
                    "description": f"FDR-Flat zero-trace baseline ({mode_used})",
                    "statement": q1a_stmt.strip(),
                    "parameters": _display_params(q1a_params),
                    "latency_ms": round(dt_q1a, 2),
                    "rows_returned": len(q1a_rows),
                })
                latencies["q1a_ms"] = round(dt_q1a, 2)

                q1c_stmt = Q1C_HYBRID if use_hyb else Q1C_VEC
                q1c_params: dict[str, Any] = {
                    "k_vec": PARAMS["k_vec"],
                    "query_vec": q_vec,
                    "freq_alpha": PARAMS["freq_alpha"],
                    "limit": k,
                }
                if use_hyb:
                    q1c_params.update({
                        "k_ft": PARAMS["k_ft"],
                        "w_vec": PARAMS["w_vec"],
                        "w_ft": PARAMS["w_ft"],
                        "safe_query_text": safe_txt,
                    })
                q1c_rows, dt_q1c = handle.query_dicts(q1c_stmt, q1c_params)
                trace.append({
                    "step": "Q1c",
                    "description": f"FDR-Trace steelman flat baseline ({mode_used})",
                    "statement": q1c_stmt.strip(),
                    "parameters": _display_params(q1c_params),
                    "latency_ms": round(dt_q1c, 2),
                    "rows_returned": len(q1c_rows),
                })
                latencies["q1c_ms"] = round(dt_q1c, 2)

        seeds = _make_weighted_seeds(q1b_rows)
        seed_ids = [s["id"] for s in seeds]
        seed_id_set = set(seed_ids)
        q1_pool_set = {r["tool_id"] for r in q1b_rows}

        # Q2 expansion
        if seeds:
            if q_vec is not None:
                q2_stmt = Q2_EXPAND
                q2_params: dict[str, Any] = {
                    "seeds": seeds,
                    "max_error_rate": PARAMS["max_error_rate"],
                    "min_feeds_conf": PARAMS["min_feeds_conf"],
                    "min_follow_prob": PARAMS["min_follow_prob"],
                    "min_co_prob": PARAMS["min_co_prob"],
                    "query_vec": q_vec,
                    "k_bridges": PARAMS["k_bridges"],
                }
            else:
                q2_stmt = Q2_EXPAND_FT
                q2_params = {
                    "seeds": seeds,
                    "max_error_rate": PARAMS["max_error_rate"],
                    "min_feeds_conf": PARAMS["min_feeds_conf"],
                    "min_follow_prob": PARAMS["min_follow_prob"],
                    "min_co_prob": PARAMS["min_co_prob"],
                    "k_bridges": PARAMS["k_bridges"],
                }
            q2_rows, dt_q2 = handle.query_dicts(q2_stmt, q2_params)
            trace.append({
                "step": "Q2",
                "description": "Weighted multi-seed 1-2 hop FEEDS/FOLLOWED_BY/CO_OCCURS expansion",
                "statement": q2_stmt.strip(),
                "parameters": _display_params(q2_params),
                "latency_ms": round(dt_q2, 2),
                "rows_returned": len(q2_rows),
            })
        else:
            q2_rows, dt_q2 = [], 0.0
        latencies["q2_ms"] = round(dt_q2, 2)

        q2_ids = [r["tool_id"] for r in q2_rows]
        if use_shortest and len(seed_ids) >= 2:
            sh_params = {
                "src_id": seed_ids[0],
                "dst_id": seed_ids[1],
                "min_feeds_conf": PARAMS["min_feeds_conf"],
                "min_follow_prob": PARAMS["min_follow_prob"],
            }
            sh_rows, dt_sh = handle.query_dicts(Q2_SHORTEST, sh_params)
            trace.append({
                "step": "Q2_shortest",
                "description": "SHORTEST 1 search-time predicate bridge between top two seeds",
                "statement": Q2_SHORTEST.strip(),
                "parameters": sh_params,
                "latency_ms": round(dt_sh, 2),
                "rows_returned": len(sh_rows),
            })
            if sh_rows:
                seen_q2 = seed_id_set | set(q2_ids)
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
        q2_id_set = set(q2_ids)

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

        # Q3 required-parameter gap detection & producer injection
        mid_sel = fused[: max(10, k)]
        if mid_sel:
            q3_params = {
                "selected_ids": mid_sel,
                "max_error_rate": PARAMS["max_error_rate"],
                "min_feeds_conf": PARAMS["min_feeds_conf"],
            }
            q3_rows, dt_q3 = handle.query_dicts(Q3_PRODUCER_GAPS, q3_params)
            trace.append({
                "step": "Q3",
                "description": "Detect unsatisfied required input Params and resolve verified FEEDS_PARAM producers",
                "statement": Q3_PRODUCER_GAPS.strip(),
                "parameters": q3_params,
                "latency_ms": round(dt_q3, 2),
                "rows_returned": len(q3_rows),
            })
        else:
            q3_rows, dt_q3 = [], 0.0
        latencies["q3_ms"] = round(dt_q3, 2)

        prod_scores: dict[str, float] = {}
        for r in q3_rows:
            for cp in r.get("candidate_producers") or []:
                pid = cp.get("producer_id")
                if pid:
                    conf = float(cp.get("confidence") or 0.0)
                    if conf > prod_scores.get(pid, -1.0):
                        prod_scores[pid] = conf

        missing_prods = [
            pid for pid, _ in sorted(prod_scores.items(), key=lambda x: x[1], reverse=True)
            if pid not in set(mid_sel[:10])
        ][: PARAMS["max_q3_inject"]]
        q3_injected_set = set(missing_prods)
        if missing_prods:
            cut = min(PARAMS["q3_inject_after"], max(0, k - len(missing_prods)))
            head = fused[:cut]
            mid_tail = [tid for tid in fused[cut:10] if tid not in q3_injected_set]
            rest = [tid for tid in fused[10:] if tid not in q3_injected_set]
            post_q3 = (head + missing_prods + mid_tail + rest)[: PARAMS["pool_limit"]]
        else:
            post_q3 = fused

        # Q4 topological staging & duplicate-only healthier-alternative swap
        q4_sel = post_q3[: max(20, k)]
        if q4_sel:
            q4_params = {
                "selected_ids": q4_sel,
                "min_feeds_conf": PARAMS["min_feeds_conf"],
                "warn_err": PARAMS["warn_err"],
                "alt_sim_min": PARAMS["alt_sim_min"],
            }
            q4_rows, dt_q4 = handle.query_dicts(Q4_BATCH_AND_ALTS, q4_params)
            trace.append({
                "step": "Q4",
                "description": "Induced DAG in-degree staging and healthier duplicate discovery",
                "statement": Q4_BATCH_AND_ALTS.strip(),
                "parameters": q4_params,
                "latency_ms": round(dt_q4, 2),
                "rows_returned": len(q4_rows),
            })
        else:
            q4_rows, dt_q4 = [], 0.0

        # Check functional near-duplicate replacements via live Relate tool metadata
        cand_and_alt_ids: list[str] = []
        for r in q4_rows:
            if r.get("healthier_alts"):
                cand_and_alt_ids.append(r["tool_id"])
                for a in r["healthier_alts"]:
                    if a.get("id"):
                        cand_and_alt_ids.append(a["id"])
        swap_for_tool: dict[str, str] = {}
        if cand_and_alt_ids:
            dup_details, _ = self._fetch_tool_details(handle, cand_and_alt_ids, trace)
            tool_tok_meta = {
                tid: (
                    dm["name"],
                    set(tokenize(dm["name"])),
                    set(tokenize(dm.get("description") or "")),
                )
                for tid, dm in dup_details.items()
            }
            for r in q4_rows:
                raw_alts = r.get("healthier_alts") or []
                if not raw_alts:
                    continue
                sorted_alts = sorted(
                    raw_alts,
                    key=lambda a: (-float(a.get("sim") or 0.0), float(a.get("err") or 1.0)),
                )
                for alt_row in sorted_alts:
                    if _is_functional_duplicate(r["tool_id"], alt_row, tool_tok_meta):
                        swap_for_tool[r["tool_id"]] = alt_row["id"]
                        break

        swapped_in_map: dict[str, str] = {}
        if swap_for_tool:
            final_cands: list[str] = []
            seen_f: set[str] = set()
            for tid in post_q3:
                rep = swap_for_tool.get(tid)
                if rep and rep not in seen_f:
                    final_cands.append(rep)
                    seen_f.add(rep)
                    swapped_in_map[rep] = tid
                elif tid not in seen_f:
                    final_cands.append(tid)
                    seen_f.add(tid)
            final_cands = final_cands[: PARAMS["pool_limit"]]
            q4_params2 = {
                "selected_ids": final_cands[: max(20, k)],
                "min_feeds_conf": PARAMS["min_feeds_conf"],
                "warn_err": PARAMS["warn_err"],
                "alt_sim_min": PARAMS["alt_sim_min"],
            }
            q4_rows, dt_q4_2 = handle.query_dicts(Q4_BATCH_AND_ALTS, q4_params2)
            dt_q4 += dt_q4_2
            trace.append({
                "step": "Q4_post_swap",
                "description": "Re-evaluate induced DAG stages after 1-for-1 duplicate swap",
                "statement": Q4_BATCH_AND_ALTS.strip(),
                "parameters": q4_params2,
                "latency_ms": round(dt_q4_2, 2),
                "rows_returned": len(q4_rows),
            })
        else:
            final_cands = post_q3

        latencies["q4_ms"] = round(dt_q4, 2)
        latencies["tag_relate_hot_ms"] = round(
            latencies["q1b_ms"] + latencies["q2_ms"] + latencies["q3_ms"] + latencies["q4_ms"], 2
        )

        tag_top = final_cands[:k]
        fdr_flat_top = [r["tool_id"] for r in q1a_rows[:k]]
        fdr_trace_top = [r["tool_id"] for r in q1c_rows[:k]]

        all_fetch_ids = list(dict.fromkeys(
            tag_top + fdr_flat_top + fdr_trace_top + list(swapped_in_map.values())
        ))
        details_map, dt_det = self._fetch_tool_details(handle, all_fetch_ids, trace)
        subgraph_edges, dt_edges = self._fetch_subgraph_edges(handle, tag_top, trace)
        latencies["details_ms"] = round(dt_det + dt_edges, 2)

        stages_map = _derive_dag_stages(tag_top, q4_rows, PARAMS["min_feeds_conf"])
        q4_by_id = {r["tool_id"]: r for r in q4_rows}
        q2_by_id = {r["tool_id"]: r for r in q2_rows}
        q1b_by_id = {r["tool_id"]: r for r in q1b_rows}

        flat_set = set(fdr_flat_top)
        trace_set = set(fdr_trace_top)
        tag_set = set(tag_top)
        gold_ids = [
            g["id"] if isinstance(g, dict) else str(g)
            for g in (scenario_meta or {}).get("gold_tools", [])
        ]
        gold_set = set(gold_ids)

        tag_candidates: list[dict[str, Any]] = []
        for idx, tid in enumerate(tag_top):
            meta = details_map.get(tid, {})
            q4_info = q4_by_id.get(tid, {})
            q2_info = q2_by_id.get(tid, {})
            q1b_info = q1b_by_id.get(tid, {})

            sources: list[str] = []
            if tid in seed_id_set:
                sources.append("seed")
            elif tid in q1_pool_set:
                sources.append("q1_pool")
            if tid in q2_id_set:
                sources.append("q2_bridge")
            if tid in q3_injected_set:
                sources.append("q3_producer")
            if tid in swapped_in_map:
                sources.append("q4_dup_swap")

            if tid in swapped_in_map:
                prov = "q4_dup_swap"
            elif tid in q3_injected_set:
                prov = "q3_producer"
            elif tid in q2_id_set and tid not in seed_id_set:
                prov = "q2_bridge"
            elif tid in seed_id_set:
                prov = "seed"
            else:
                prov = "q1_pool"

            st_idx = stages_map.get(tid, 0)
            rep_from = swapped_in_map.get(tid)
            tag_candidates.append({
                "rank": idx + 1,
                "tool_id": tid,
                "name": meta.get("name") or q4_info.get("name") or tid.rsplit("#", 1)[0],
                "category": meta.get("category") or "",
                "description": meta.get("description") or "",
                "provenance": prov,
                "sources": sources,
                "stage_idx": st_idx,
                "exec_stage": f"batch_{st_idx}" if st_idx > 0 else "batch_0_parallel",
                "in_deg": int(q4_info.get("in_deg") or 0),
                "error_rate": meta.get("error_rate"),
                "call_count": meta.get("call_count") or 0,
                "params": meta.get("params") or [],
                "healthier_alts": q4_info.get("healthier_alts") or [],
                "replaced_tool_id": rep_from,
                "replaced_tool_name": details_map.get(rep_from, {}).get("name") if rep_from else None,
                "bridge_score": round(float(q2_info["bridge_score"]), 4) if "bridge_score" in q2_info else None,
                "seed_score": round(float(q1b_info["seed_score"]), 4) if "seed_score" in q1b_info else None,
                "schema_tokens": int(meta.get("schema_tokens") or 0),
                "in_fdr_flat": tid in flat_set,
                "in_fdr_trace": tid in trace_set,
                "is_gold": tid in gold_set,
            })

        def _fmt_baseline(rows: list[dict[str, Any]], score_key: str) -> list[dict[str, Any]]:
            out: list[dict[str, Any]] = []
            for idx, r in enumerate(rows[:k]):
                tid = r["tool_id"]
                meta = details_map.get(tid, {})
                out.append({
                    "rank": idx + 1,
                    "tool_id": tid,
                    "name": meta.get("name") or r.get("name") or tid.rsplit("#", 1)[0],
                    "category": meta.get("category") or "",
                    "description": meta.get("description") or "",
                    "score": round(float(r.get(score_key) or 0.0), 4),
                    "error_rate": meta.get("error_rate"),
                    "call_count": meta.get("call_count") or 0,
                    "schema_tokens": int(meta.get("schema_tokens") or 0),
                    "in_tag": tid in tag_set,
                    "is_gold": tid in gold_set,
                })
            return out

        baselines = None
        if include_baselines:
            baselines = {
                "fdr_flat": _fmt_baseline(q1a_rows, "seed_score"),
                "fdr_trace": _fmt_baseline(q1c_rows, "fdr_trace_score"),
            }

        # Group edges & stages for UI/MCP consumption
        id_to_name = {tid: (details_map.get(tid, {}).get("name") or tid.rsplit("#", 1)[0]) for tid in all_fetch_ids}
        enriched_edges = [
            {
                **e,
                "src_name": id_to_name.get(e["src"], e["src"]),
                "dst_name": id_to_name.get(e["dst"], e["dst"]),
                "weight": round(float(e.get("weight") or 0.0), 4),
            }
            for e in subgraph_edges
        ]

        stage_buckets: dict[int, list[dict[str, Any]]] = defaultdict(list)
        for item in tag_candidates:
            stage_buckets[item["stage_idx"]].append(item)
        q4_stages = [
            {
                "stage_idx": s_idx,
                "label": f"Batch {s_idx} (Parallel)" if s_idx == 0 and len(items) >= 2 else f"Batch {s_idx}",
                "execution": "parallel" if len(items) >= 2 else "sequential",
                "tools": items,
            }
            for s_idx, items in sorted(stage_buckets.items())
        ]

        tag_tokens = sum(c["schema_tokens"] for c in tag_candidates)
        flat_tokens = sum(c["schema_tokens"] for c in (baselines["fdr_flat"] if baselines else []))
        trace_tokens = sum(c["schema_tokens"] for c in (baselines["fdr_trace"] if baselines else []))
        cat_toks = max(1, cat_meta["catalog_total_tokens"])

        recovered_vs_flat = [c for c in tag_candidates if not c["in_fdr_flat"]]
        recovered_vs_trace = [c for c in tag_candidates if not c["in_fdr_trace"]]

        gold_coverage = None
        if gold_set:
            gold_coverage = {
                "gold_total": len(gold_set),
                "fdr_flat_hits": len(gold_set & flat_set),
                "fdr_trace_hits": len(gold_set & trace_set),
                "tag_hits": len(gold_set & tag_set),
                "fdr_flat_full": gold_set <= flat_set,
                "fdr_trace_full": gold_set <= trace_set,
                "tag_full": gold_set <= tag_set,
                "gold_missed_by_fdr_flat": [id_to_name.get(g, g) for g in gold_ids if g not in flat_set],
                "gold_missed_by_fdr_trace": [id_to_name.get(g, g) for g in gold_ids if g not in trace_set],
                "gold_recovered_by_tag": [
                    id_to_name.get(g, g) for g in gold_ids if g in tag_set and (g not in flat_set or g not in trace_set)
                ],
            }

        latencies["total_wall_ms"] = round((time.perf_counter() - t_wall0) * 1000.0, 2)

        return {
            "dataset": dataset,
            "query": query_text,
            "mode_requested": mode,
            "mode_used": mode_used,
            "embedding_mode": embedding_mode,
            "k": k,
            "scenario_meta": {
                kk: vv for kk, vv in (scenario_meta or {}).items() if kk != "query_vec"
            } if scenario_meta else None,
            "tag_candidates": tag_candidates,
            "baselines": baselines,
            "comparison": {
                "recovered_vs_fdr_flat": [
                    {"tool_id": c["tool_id"], "name": c["name"], "provenance": c["provenance"], "rank": c["rank"]}
                    for c in recovered_vs_flat
                ],
                "recovered_vs_fdr_trace": [
                    {"tool_id": c["tool_id"], "name": c["name"], "provenance": c["provenance"], "rank": c["rank"]}
                    for c in recovered_vs_trace
                ],
                "gold_coverage": gold_coverage,
            },
            "graph_edges": enriched_edges,
            "q3_gaps": q3_rows,
            "q4_stages": q4_stages,
            "token_savings": {
                "tag_tokens": tag_tokens,
                "fdr_flat_tokens": flat_tokens,
                "fdr_trace_tokens": trace_tokens,
                "catalog_total_tokens": cat_meta["catalog_total_tokens"],
                "catalog_tools": cat_meta["catalog_tools"],
                "reduction_ratio": round(cat_toks / max(1, tag_tokens), 1),
                "pct_of_catalog": round(100.0 * tag_tokens / cat_toks, 3),
                "token_counter": cat_meta["token_counter"],
            },
            "latencies_ms": latencies,
            "cypher_trace": trace,
        }

    def _resolve_tool_ids(
        self, handle: StoreHandle, items: list[str], trace: list[dict[str, Any]]
    ) -> list[str]:
        by_id_check = [x.strip() for x in items if x.strip() and "#" in x]
        by_name_check = [x.strip() for x in items if x.strip() and "#" not in x]
        resolved: list[str] = []
        if by_id_check:
            det, _ = handle.query_dicts(Q_TOOL_DETAILS, {"tool_ids": by_id_check})
            valid = {r["tool_id"] for r in det}
            resolved.extend(tid for tid in by_id_check if tid in valid)
        if by_name_check:
            rows, dt_ms = handle.query_dicts(Q_TOOL_LOOKUP_BY_NAME, {"names": by_name_check})
            trace.append({
                "step": "lookup_by_name",
                "description": "Resolve tool names to canonical tool IDs in Relate",
                "statement": Q_TOOL_LOOKUP_BY_NAME.strip(),
                "parameters": {"names": by_name_check},
                "latency_ms": round(dt_ms, 2),
                "rows_returned": len(rows),
            })
            name_map: dict[str, str] = {}
            for r in rows:
                name_map.setdefault(r["name"], r["tool_id"])
            for nm in by_name_check:
                if nm in name_map:
                    resolved.append(name_map[nm])
        return list(dict.fromkeys(resolved))

    def compile_codemode_skeleton(
        self,
        query_or_tool_ids: str | list[str],
        dataset: str = "graphsyn",
        k: int = 10,
        mode: str = "hybrid",
        force_fallback: bool = False,
    ) -> dict[str, Any]:
        """Compile Q4 DAG stages + Q3/FEEDS_PARAM bindings into an async Python skeleton."""
        handle = self.pool.get(dataset)
        explicit_ids: list[str] | None = None

        if isinstance(query_or_tool_ids, list):
            explicit_ids = [str(x) for x in query_or_tool_ids if str(x).strip()]
        else:
            raw = str(query_or_tool_ids or "").strip()
            if raw.startswith("[") and raw.endswith("]"):
                try:
                    parsed = json.loads(raw)
                    if isinstance(parsed, list):
                        explicit_ids = [str(x) for x in parsed if str(x).strip()]
                except json.JSONDecodeError:
                    explicit_ids = None
            elif "#" in raw and " " not in raw:
                explicit_ids = [x.strip() for x in raw.split(",") if x.strip()]

        plan_res: dict[str, Any] | None = None
        trace: list[dict[str, Any]] = []
        latencies: dict[str, float] = {}

        if explicit_ids is not None:
            selected_ids = self._resolve_tool_ids(handle, explicit_ids, trace)[: max(1, min(int(k), 25))]
            embedding_mode = "explicit tool_ids"
            query_label = ", ".join(explicit_ids)
        else:
            plan_res = self.plan_tools(
                str(query_or_tool_ids),
                dataset=dataset,
                k=k,
                mode=mode,
                include_baselines=True,
                use_shortest=True,
                force_fallback=force_fallback,
            )
            selected_ids = [c["tool_id"] for c in plan_res["tag_candidates"]]
            embedding_mode = plan_res["embedding_mode"]
            query_label = plan_res["query"]
            trace.extend(plan_res["cypher_trace"])
            latencies.update(plan_res["latencies_ms"])

        if not selected_ids:
            return {
                "dataset": dataset,
                "input": query_label,
                "embedding_mode": embedding_mode,
                "stages": [],
                "dataflow_bindings": [],
                "unresolved_gaps": [],
                "reliability_warnings": [],
                "unordered_fdr_contrast": [],
                "python_skeleton": "# No tools resolved for the given query or tool IDs.",
                "latencies_ms": latencies,
                "cypher_trace": trace,
            }

        # Run live Q4, Q3, FEEDS_PARAM bindings, subgraph edges, and tool details
        q4_params = {
            "selected_ids": selected_ids,
            "min_feeds_conf": PARAMS["min_feeds_conf"],
            "warn_err": PARAMS["warn_err"],
            "alt_sim_min": PARAMS["alt_sim_min"],
        }
        q4_rows, dt_q4 = handle.query_dicts(Q4_BATCH_AND_ALTS, q4_params)
        trace.append({
            "step": "codemode_Q4",
            "description": "Compute topological in_deg stages, out_edges, and healthier_alts",
            "statement": Q4_BATCH_AND_ALTS.strip(),
            "parameters": q4_params,
            "latency_ms": round(dt_q4, 2),
            "rows_returned": len(q4_rows),
        })

        q3_params = {
            "selected_ids": selected_ids,
            "max_error_rate": PARAMS["max_error_rate"],
            "min_feeds_conf": PARAMS["min_feeds_conf"],
        }
        q3_rows, dt_q3 = handle.query_dicts(Q3_PRODUCER_GAPS, q3_params)
        trace.append({
            "step": "codemode_Q3",
            "description": "Audit required input parameters lacking an in-plan producer",
            "statement": Q3_PRODUCER_GAPS.strip(),
            "parameters": q3_params,
            "latency_ms": round(dt_q3, 2),
            "rows_returned": len(q3_rows),
        })

        bindings, dt_bind = self._fetch_feeds_param_bindings(handle, selected_ids, trace)
        edges, dt_edges = self._fetch_subgraph_edges(handle, selected_ids, trace)
        details_map, dt_det = self._fetch_tool_details(handle, selected_ids, trace)
        latencies["codemode_q4_ms"] = round(dt_q4, 2)
        latencies["codemode_q3_ms"] = round(dt_q3, 2)
        latencies["codemode_bindings_ms"] = round(dt_bind + dt_edges + dt_det, 2)

        stages_map = _derive_dag_stages(selected_ids, q4_rows, PARAMS["min_feeds_conf"])
        q4_by_id = {r["tool_id"]: r for r in q4_rows}
        plan_prov = {c["tool_id"]: c for c in (plan_res or {}).get("tag_candidates", [])}

        # Supplement FEEDS_PARAM bindings with any directed FEEDS edge carrying from_key -> to_param
        seen_bind = {(b["producer_id"], b["consumer_id"], b["to_param"]) for b in bindings}
        for e in edges:
            if e["rel_type"] == "FEEDS" and e.get("from_key") and e.get("to_param"):
                key = (e["src"], e["dst"], e["to_param"])
                if key not in seen_bind and float(e.get("weight") or 0.0) >= PARAMS["min_feeds_conf"]:
                    bindings.append({
                        "producer_id": e["src"],
                        "producer_name": details_map.get(e["src"], {}).get("name") or e["src"],
                        "from_key": e["from_key"],
                        "consumer_id": e["dst"],
                        "consumer_name": details_map.get(e["dst"], {}).get("name") or e["dst"],
                        "to_param": e["to_param"],
                        "param_type": "string",
                        "required": True,
                        "match_kind": e.get("match_kind") or "value_flow",
                        "confidence": round(float(e.get("weight") or 0.0), 4),
                    })

        stage_buckets: dict[int, list[dict[str, Any]]] = defaultdict(list)
        reliability_warnings: list[dict[str, Any]] = []
        for tid in selected_ids:
            meta = details_map.get(tid, {})
            q4_info = q4_by_id.get(tid, {})
            st_idx = stages_map.get(tid, 0)
            pinfo = plan_prov.get(tid, {})
            item = {
                "tool_id": tid,
                "name": meta.get("name") or q4_info.get("name") or tid.rsplit("#", 1)[0],
                "category": meta.get("category") or "",
                "provenance": pinfo.get("provenance", "selected"),
                "stage_idx": st_idx,
                "in_deg": int(q4_info.get("in_deg") or 0),
                "error_rate": meta.get("error_rate"),
                "call_count": meta.get("call_count") or 0,
                "params": meta.get("params") or [],
                "healthier_alts": q4_info.get("healthier_alts") or [],
            }
            stage_buckets[st_idx].append(item)

            err_val = meta.get("error_rate")
            calls_val = int(meta.get("call_count") or 0)
            alts = q4_info.get("healthier_alts") or []
            if (err_val is not None and calls_val >= 5 and err_val >= PARAMS["warn_err"]) or alts:
                reliability_warnings.append({
                    "tool_id": tid,
                    "name": item["name"],
                    "error_rate": err_val or 0.0,
                    "call_count": calls_val,
                    "healthier_alts": alts,
                })

        stages = [
            {
                "stage_idx": s_idx,
                "label": f"Batch {s_idx} (Parallel asyncio.gather)" if len(items) >= 2 else f"Batch {s_idx} (Sequential)",
                "execution": "parallel" if len(items) >= 2 else "sequential",
                "tools": items,
            }
            for s_idx, items in sorted(stage_buckets.items())
        ]

        python_skeleton = _build_python_skeleton(stages, bindings, q3_rows, reliability_warnings)
        fdr_unordered = (
            [{"rank": c["rank"], "tool_id": c["tool_id"], "name": c["name"]} for c in plan_res["baselines"]["fdr_flat"]]
            if plan_res and plan_res.get("baselines")
            else [{"rank": i + 1, "tool_id": tid, "name": details_map.get(tid, {}).get("name") or tid} for i, tid in enumerate(selected_ids)]
        )

        return {
            "dataset": dataset,
            "input": query_label,
            "embedding_mode": embedding_mode,
            "stages": stages,
            "dataflow_bindings": bindings,
            "graph_edges": [
                {
                    **e,
                    "src_name": details_map.get(e["src"], {}).get("name") or e["src"],
                    "dst_name": details_map.get(e["dst"], {}).get("name") or e["dst"],
                }
                for e in edges
            ],
            "unresolved_gaps": q3_rows,
            "reliability_warnings": reliability_warnings,
            "unordered_fdr_contrast": {
                "note": "Flat FDR returns an unordered list with zero stage separation, zero from_key->to_param bindings, and no reliability warnings.",
                "tools": fdr_unordered,
            },
            "python_skeleton": python_skeleton,
            "latencies_ms": latencies,
            "cypher_trace": trace,
        }

    def audit_tool_graph(
        self,
        dataset: str = "graphsyn",
        limit: int = 15,
    ) -> dict[str, Any]:
        """Run live Q6 graph health diagnostics, GRAPH COUNTS, and Ontology 1.2.0 check."""
        limit = max(1, min(int(limit), 50))
        handle = self.pool.get(dataset)
        trace: list[dict[str, Any]] = []

        bottlenecks, dt_b = handle.query_dicts(Q6_BOTTLENECKS, {"limit": limit})
        trace.append({
            "step": "Q6_bottlenecks",
            "description": "High-error tools (error_rate >= 0.30, calls >= 5) blocking downstream FEEDS consumers",
            "statement": Q6_BOTTLENECKS.strip(),
            "parameters": {"limit": limit},
            "latency_ms": round(dt_b, 2),
            "rows_returned": len(bottlenecks),
        })

        uncalled, dt_u = handle.query_dicts(Q6_UNCALLED, {"limit": limit})
        trace.append({
            "step": "Q6_uncalled",
            "description": "Tools with zero observed calls and isolated dead-end flag",
            "statement": Q6_UNCALLED.strip(),
            "parameters": {"limit": limit},
            "latency_ms": round(dt_u, 2),
            "rows_returned": len(uncalled),
        })

        hot_chains, dt_h = handle.query_dicts(Q6_HOT_CHAINS, {"limit": limit})
        trace.append({
            "step": "Q6_hot_chains",
            "description": "Recurring high-support FEEDS/FOLLOWED_BY chains (count >= 3)",
            "statement": Q6_HOT_CHAINS.strip(),
            "parameters": {"limit": limit},
            "latency_ms": round(dt_h, 2),
            "rows_returned": len(hot_chains),
        })

        summary_rows, dt_s = handle.query_dicts(Q6_TOOL_SUMMARY)
        trace.append({
            "step": "Q6_summary",
            "description": "Aggregate tool catalog health counts",
            "statement": Q6_TOOL_SUMMARY.strip(),
            "parameters": {},
            "latency_ms": round(dt_s, 2),
            "rows_returned": len(summary_rows),
        })

        graph_counts = handle.get_graph_counts()
        ontology = handle.get_ontology()
        cat_meta = handle.get_catalog_meta(self.tok_counter)

        return {
            "dataset": dataset,
            "limit": limit,
            "summary": summary_rows[0] if summary_rows else {},
            "catalog_meta": cat_meta,
            "high_error_bottlenecks": bottlenecks,
            "uncalled_dead_ends": uncalled,
            "hot_chains": hot_chains,
            "graph_counts": graph_counts,
            "ontology": {
                "id": ontology.get("id"),
                "schema": ontology.get("schema"),
                "version": ontology.get("version"),
                "nodes": {
                    k: sorted(list((v.get("properties") or {}).keys()))
                    for k, v in (ontology.get("nodes") or {}).items()
                },
                "relationships": {
                    k: {
                        "type": v.get("type"),
                        "from": (v.get("from") or {}).get("node"),
                        "to": (v.get("to") or {}).get("node"),
                    }
                    for k, v in (ontology.get("relationships") or {}).items()
                },
            },
            "latencies_ms": {
                "bottlenecks_ms": round(dt_b, 2),
                "uncalled_ms": round(dt_u, 2),
                "hot_chains_ms": round(dt_h, 2),
                "summary_ms": round(dt_s, 2),
            },
            "cypher_trace": trace,
        }
