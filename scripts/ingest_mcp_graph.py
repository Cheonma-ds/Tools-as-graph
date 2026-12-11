#!/usr/bin/env python3
"""Phase 2 Ingestion Pipeline: Load TAG dual-level + hub graph into Relate v1.6.0.

Reads raw Qwen3 tool-call JSONLs (train split row_idx % 5 != 0 only for trace mining)
and precomputed 384-dim FLOAT32 BGE-v1.5 embeddings from `cache/`, builds a directory
store via parameterized UNWIND batches over HTTP Query API v2, creates UNIQUE
constraints, vector ('NONE') + fulltext indexes, registers Ontology 1.2.0, verifies
exact node/edge counts and Q1-Q6 Cypher compatibility, and packages a `.rl` bundle.
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import time
from pathlib import Path
from typing import Any

import numpy as np

from tag_common import (
    CACHE_DIR,
    DATASET_FILES,
    EMBED_DIM,
    STORES_DIR,
    RelateClient,
    build_ontology_doc,
    free_port,
    get_rss_mb,
    parse_corpus_split,
    wait_for_http,
)

AUDITS_DIR = Path(__file__).resolve().parent.parent / "audits"

CONSTRAINTS_AND_INDEXES = [
    "CREATE CONSTRAINT tool_id_uniq IF NOT EXISTS FOR (t:Tool) REQUIRE t.id IS UNIQUE",
    "CREATE CONSTRAINT param_id_uniq IF NOT EXISTS FOR (p:Param) REQUIRE p.id IS UNIQUE",
    "CREATE CONSTRAINT outkey_id_uniq IF NOT EXISTS FOR (k:OutputKey) REQUIRE k.id IS UNIQUE",
    "CREATE CONSTRAINT domain_id_uniq IF NOT EXISTS FOR (d:Domain) REQUIRE d.id IS UNIQUE",
    "CREATE CONSTRAINT paramkey_id_uniq IF NOT EXISTS FOR (pk:ParamKey) REQUIRE pk.id IS UNIQUE",
    "CREATE INDEX tool_name_idx IF NOT EXISTS FOR (t:Tool) ON (t.name)",
    "CREATE INDEX param_leaf_idx IF NOT EXISTS FOR (p:Param) ON (p.leaf_key)",
    "CREATE INDEX outkey_leaf_idx IF NOT EXISTS FOR (k:OutputKey) ON (k.leaf_key)",
]

SEARCH_INDEXES = [
    (
        f"CREATE VECTOR INDEX tool_vec IF NOT EXISTS FOR (t:Tool) ON (t.embedding) "
        f"OPTIONS {{indexConfig: {{`vector.dimensions`: {EMBED_DIM}, "
        f"`vector.similarity_function`: 'cosine', `vector.quantization.type`: 'NONE'}}}}"
    ),
    "CREATE FULLTEXT INDEX tool_ft IF NOT EXISTS FOR (t:Tool) ON EACH [t.search_text]",
    "CREATE FULLTEXT INDEX tool_trace_ft IF NOT EXISTS FOR (t:Tool) ON EACH [t.search_text, t.trace_text]",
    "CREATE FULLTEXT INDEX param_ft IF NOT EXISTS FOR (p:Param) ON EACH [p.name, p.description]",
]


def _batched_unwind(
    client: RelateClient,
    statement: str,
    rows: list[dict[str, Any]],
    batch_size: int,
    label: str,
) -> float:
    if not rows:
        return 0.0
    t0 = time.perf_counter()
    for start in range(0, len(rows), batch_size):
        client.query(statement, {"rows": rows[start : start + batch_size]})
    dt = round(time.perf_counter() - t0, 2)
    print(f"    loaded {len(rows):,} {label} in {dt:.2f}s")
    return dt


def _load_tool_embeddings(dataset: str, expected_ids: list[str]) -> dict[str, list[float]]:
    npz_path = CACHE_DIR / f"{dataset}_tool_embeddings.npz"
    if not npz_path.exists():
        raise FileNotFoundError(
            f"Missing precomputed tool embeddings: {npz_path}. Run precompute_embeddings.py first."
        )
    data = np.load(npz_path, allow_pickle=False)
    cached_ids = [str(x) for x in data["tool_ids"].tolist()]
    vecs = data["tool_embeddings"]
    if vecs.ndim != 2 or vecs.shape[1] != EMBED_DIM:
        raise RuntimeError(f"Invalid embedding matrix shape in {npz_path}: {vecs.shape}")
    if len(cached_ids) != len(expected_ids) or cached_ids != expected_ids:
        raise RuntimeError(
            f"Tool ID mismatch between corpus ({len(expected_ids)}) and {npz_path} ({len(cached_ids)})"
        )
    if not np.all(np.isfinite(vecs)):
        raise RuntimeError(f"Non-finite values found in {npz_path}")
    return {tid: vecs[i].tolist() for i, tid in enumerate(cached_ids)}


def _start_relate_serve(
    db_path: Path,
    auth_user: str,
    auth_pass: str,
    read_only: bool = False,
) -> tuple[subprocess.Popen[str], str, RelateClient]:
    port = free_port()
    cmd = [
        "relate",
        "serve",
        "--database",
        str(db_path),
        "--http",
        str(port),
        "--auth",
        f"{auth_user}:{auth_pass}",
        "--preview",
        "ontology",
    ]
    if read_only:
        cmd.append("--read-only")
    else:
        cmd.extend(["--durability-mode", "everysecond"])

    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    base_url = f"http://127.0.0.1:{port}"
    try:
        wait_for_http(f"{base_url}/", timeout_s=30.0)
    except Exception:
        proc.terminate()
        stdout, stderr = proc.communicate(timeout=10)
        raise RuntimeError(f"relate serve failed to start on {db_path}:\n{stdout}\n{stderr}")
    client = RelateClient(base_url, auth=(auth_user, auth_pass), timeout=120.0)
    return proc, base_url, client


def _verify_rl_store(rl_file: Path, sample_vec: list[float], sample_tid: str, expected_stats: dict[str, Any]) -> dict[str, Any]:
    proc, _, client = _start_relate_serve(rl_file, "relate", "verify", read_only=True)
    try:
        label_rows, _ = client.query_dicts(
            "MATCH (n) RETURN labels(n)[0] AS label, count(n) AS cnt"
        )
        rel_rows, _ = client.query_dicts(
            "MATCH ()-[r]->() RETURN type(r) AS rel, count(r) AS cnt"
        )
        node_counts = {r["label"]: r["cnt"] for r in label_rows}
        rel_counts = {r["rel"]: r["cnt"] for r in rel_rows}

        expected_nodes = {
            "Tool": expected_stats["n_tools"],
            "Param": expected_stats["n_params"],
            "ParamKey": expected_stats["n_param_keys"],
            "Domain": expected_stats["n_domains"],
            "OutputKey": expected_stats["n_output_keys"],
        }
        for label, exp_cnt in expected_nodes.items():
            if node_counts.get(label, 0) != exp_cnt:
                raise RuntimeError(
                    f"{label} count mismatch in {rl_file}: got {node_counts.get(label, 0)}, expected {exp_cnt}"
                )
        expected_rels = {
            "ACCEPTS": expected_stats["n_accepts"],
            "HAS_KEY": expected_stats["n_has_key"],
            "MENTIONS_PARAM_KEY": expected_stats["n_mentions_pk"],
            "EMITS": expected_stats["n_emits"],
            "IN_DOMAIN": expected_stats["n_in_domain"],
            "FEEDS_PARAM": expected_stats["n_feeds_param"],
            "FEEDS": expected_stats["n_feeds"],
            "FOLLOWED_BY": expected_stats["n_followed_by"],
            "CO_OCCURS": expected_stats["n_co_occurs"],
        }
        for rel, exp_cnt in expected_rels.items():
            if rel_counts.get(rel, 0) != exp_cnt:
                raise RuntimeError(
                    f"{rel} count mismatch in {rl_file}: got {rel_counts.get(rel, 0)}, expected {exp_cnt}"
                )

        ont_rows, _ = client.query_dicts("CALL db.ontology.get('json') YIELD ontology RETURN ontology")
        ont_str = json.dumps(ont_rows)
        if "tag-tool-graph" not in ont_str or "1.2.0" not in ont_str:
            raise RuntimeError(f"Ontology 1.2.0 verification failed: {ont_str[:300]}")

        graph_counts, _ = client.query_dicts("CALL db.stats.retrieve('GRAPH COUNTS')")

        # Smoke-verify core Q1..Q6 Cypher compatibility against the live .rl bundle
        q1_vec, _ = client.query_dicts(
            "CALL db.index.vector.queryNodes('tool_vec', 5, $qvec) YIELD node AS t, score "
            "RETURN t.id AS tool_id, score ORDER BY score DESC LIMIT 5",
            {"qvec": sample_vec},
        )
        q1_hyb, _ = client.query_dicts(
            """
            CALL {
              CALL db.index.vector.queryNodes('tool_vec', 10, $qvec) YIELD node, score
              RETURN node AS t, score * 0.7 AS part_score
              UNION ALL
              CALL db.index.fulltext.queryNodes('tool_ft', $qtext, {limit: 10}) YIELD node, score
              RETURN node AS t, (score / (1.0 + score)) * 0.3 AS part_score
            }
            WITH t, sum(part_score) AS seed_score
            ORDER BY seed_score DESC LIMIT 5
            RETURN t.id AS tool_id, seed_score
            """,
            {"qvec": sample_vec, "qtext": "search query"},
        )
        q2_res, _ = client.query_dicts(
            """
            UNWIND $seed_ids AS sid
            MATCH (seed:Tool {id: sid})
            CALL (seed) {
              MATCH (prod:Tool)-[r:FEEDS|FOLLOWED_BY]->(seed)
              WHERE prod.id <> seed.id
                AND coalesce(prod.error_rate, 0.0) <= 0.5
                AND ((type(r) = 'FEEDS' AND r.confidence >= 0.35)
                  OR (type(r) = 'FOLLOWED_BY' AND r.cond_prob >= 0.1))
              RETURN prod AS cand, 1.0 AS w
              UNION ALL
              MATCH (seed)-[c:CO_OCCURS]-(peer:Tool)
              WHERE peer.id <> seed.id AND c.cond_prob >= 0.1
              RETURN peer AS cand, 0.7 * c.cond_prob AS w
            }
            WITH cand, max(w) AS bridge_score
            ORDER BY bridge_score DESC LIMIT 5
            RETURN cand.id AS tool_id, bridge_score
            """,
            {"seed_ids": [sample_tid]},
        )
        q5_res, _ = client.query_dicts(
            """
            UNWIND $seed_ids AS sid
            MATCH (seed:Tool {id: sid})
            CALL (seed) {
              MATCH (seed)-[:IN_DOMAIN]->(d:Domain)<-[:IN_DOMAIN]-(peer:Tool)
              WHERE peer.id <> seed.id
              RETURN peer, 1.0 AS struct_w, 'domain:' + d.id AS reason
              UNION ALL
              MATCH (seed)-[:ACCEPTS]->(:Param {required: true})-[:HAS_KEY]->(pk:ParamKey)<-[:MENTIONS_PARAM_KEY]-(peer:Tool)
              WHERE peer.id <> seed.id AND NOT pk.is_generic AND pk.df <= 50
              RETURN peer, 0.8 / log(1.0 + pk.df) AS struct_w, 'mentions:' + pk.id AS reason
            }
            WITH peer, max(struct_w) AS best_w, collect(DISTINCT reason)[0..3] AS reasons
            WITH peer, best_w * vector.similarity.cosine(peer.embedding, $qvec) AS cold_start_score, reasons
            ORDER BY cold_start_score DESC LIMIT 5
            RETURN peer.id AS peer_id, cold_start_score
            """,
            {"seed_ids": [sample_tid], "qvec": sample_vec},
        )
        q3_res, _ = client.query_dicts(
            """
            UNWIND $sel_ids AS cid
            MATCH (cand:Tool {id: cid})-[:ACCEPTS]->(req:Param {required: true})
            WHERE NOT EXISTS {
              MATCH (sup:Tool)-[:EMITS]->(:OutputKey)-[:FEEDS_PARAM]->(req)
              WHERE sup.id IN $sel_ids AND sup.id <> cand.id
            }
            OPTIONAL MATCH (prod:Tool)-[:EMITS]->(ok:OutputKey)-[fp:FEEDS_PARAM]->(req)
            WHERE prod.id <> cand.id AND coalesce(prod.error_rate, 0.0) <= 0.5 AND fp.confidence >= 0.35
            WITH cand, req, prod, ok, fp ORDER BY fp.confidence DESC
            RETURN cand.id AS target_tool, req.name AS missing_param,
                   [x IN collect({producer_id: prod.id, conf: fp.confidence}) WHERE x.producer_id IS NOT NULL][0..5] AS producers
            """,
            {"sel_ids": [sample_tid]},
        )
        q4_res, _ = client.query_dicts(
            """
            WITH $sel_ids AS sel
            UNWIND sel AS tid
            MATCH (t:Tool {id: tid})
            WITH sel, t,
                 COUNT {
                   MATCH (up:Tool)-[f:FEEDS]->(t)
                   WHERE up.id IN sel AND up.id <> t.id AND f.confidence >= 0.35
                 } AS in_deg
            OPTIONAL MATCH (t)-[e:FEEDS|FOLLOWED_BY]->(nxt:Tool)
            WHERE nxt.id IN sel AND nxt.id <> t.id
            OPTIONAL MATCH (t)-[:IN_DOMAIN]->(:Domain)<-[:IN_DOMAIN]-(alt:Tool)
            WHERE alt.id <> t.id
              AND coalesce(t.error_rate, 0.0) >= 0.25
              AND coalesce(alt.error_rate, 1.0) + 0.15 < t.error_rate
              AND alt.call_count >= 5
              AND vector.similarity.cosine(t.embedding, alt.embedding) >= 0.85
            WITH t, in_deg,
                 [x IN collect(DISTINCT {to: nxt.id, rel: type(e)}) WHERE x.to IS NOT NULL] AS out_edges,
                 [a IN collect(DISTINCT {id: alt.id, err: alt.error_rate}) WHERE a.id IS NOT NULL][0..3] AS alts
            RETURN t.id AS tool_id, in_deg, out_edges, alts ORDER BY in_deg ASC
            """,
            {"sel_ids": [sample_tid]},
        )
        q6_res, _ = client.query_dicts(
            """
            MATCH (t:Tool)-[f:FEEDS]->(dst:Tool)
            WHERE t.call_count >= 5 AND t.error_rate >= 0.30
            RETURN t.id AS tool_id, t.error_rate AS error_rate, t.call_count AS calls, count(DISTINCT dst) AS blocked_consumers
            ORDER BY blocked_consumers DESC, error_rate DESC LIMIT 10
            """
        )
        q2_short, _ = client.query_dicts(
            """
            MATCH (a:Tool)-[f:FEEDS]->(b:Tool)
            WHERE f.confidence >= 0.35
            WITH a.id AS src_id, b.id AS dst_id LIMIT 1
            MATCH p = SHORTEST 1 (src:Tool {id: src_id})-[r:FEEDS|FOLLOWED_BY WHERE
              (type(r) = 'FEEDS' AND r.confidence >= 0.35)
              OR (type(r) = 'FOLLOWED_BY' AND r.cond_prob >= 0.10)
            ]->+(dst:Tool {id: dst_id})
            RETURN [n IN nodes(p) | n.id] AS chain_ids
            """
        )
        rss_mb = get_rss_mb(proc.pid)
        return {
            "node_counts": node_counts,
            "rel_counts": rel_counts,
            "graph_counts_rows": len(graph_counts),
            "serve_rl_rss_mb": rss_mb,
            "smoke_hits": {
                "q1_vec": len(q1_vec),
                "q1_hybrid": len(q1_hyb),
                "q2": len(q2_res),
                "q2_shortest": len(q2_short),
                "q3": len(q3_res),
                "q4": len(q4_res),
                "q5": len(q5_res),
                "q6": len(q6_res),
            },
        }
    finally:
        client.close()
        proc.terminate()
        proc.wait(timeout=30)


def ingest_dataset(
    dataset: str,
    output_dir: Path,
    tool_batch_size: int = 250,
    edge_batch_size: int = 1000,
    overwrite: bool = False,
) -> dict[str, Any]:
    t0 = time.time()
    output_dir.mkdir(parents=True, exist_ok=True)
    db_dir = output_dir / f"{dataset}_db"
    rl_file = output_dir / f"{dataset}.rl"

    if not overwrite and db_dir.exists() and rl_file.exists():
        raise FileExistsError(
            f"Store already exists at {db_dir} / {rl_file}; pass --overwrite to rebuild."
        )
    if db_dir.exists():
        shutil.rmtree(db_dir)
    if rl_file.exists():
        rl_file.unlink()

    print(f"\n=== Ingesting {dataset} ===")
    corpus = parse_corpus_split(DATASET_FILES[dataset])
    sorted_tool_ids = sorted(corpus.tools.keys())
    emb_map = _load_tool_embeddings(dataset, sorted_tool_ids)
    print(f"  Parsed {dataset}: {json.dumps(corpus.stats)}")

    proc, _, client = _start_relate_serve(db_dir, "relate", "ingest", read_only=False)
    try:
        # Create constraints before node/edge batches so MATCH seeks use indexes
        for ddl in CONSTRAINTS_AND_INDEXES:
            client.query(ddl)

        domain_rows = list(corpus.domains.values())
        _batched_unwind(
            client,
            "UNWIND $rows AS r CREATE (:Domain {id: r.id, kind: r.kind})",
            domain_rows,
            edge_batch_size,
            "Domain nodes",
        )

        pk_rows = list(corpus.param_keys.values())
        _batched_unwind(
            client,
            "UNWIND $rows AS r CREATE (:ParamKey {id: r.id, leaf_key: r.leaf_key, df: r.df, is_generic: r.is_generic})",
            pk_rows,
            edge_batch_size,
            "ParamKey nodes",
        )

        tool_rows = [
            {
                "id": tid,
                "name": corpus.tools[tid]["name"],
                "schema_hash": corpus.tools[tid]["schema_hash"],
                "category": corpus.tools[tid]["category"],
                "description": corpus.tools[tid]["description"],
                "search_text": corpus.tools[tid]["search_text"],
                "trace_text": corpus.tools[tid]["trace_text"],
                "embedding": emb_map[tid],
                "call_count": corpus.tools[tid]["call_count"],
                "error_rate": corpus.tools[tid]["error_rate"],
                "avg_latency_ms": corpus.tools[tid]["avg_latency_ms"],
            }
            for tid in sorted_tool_ids
        ]
        _batched_unwind(
            client,
            f"""
            UNWIND $rows AS r
            CREATE (:Tool {{
              id: r.id,
              name: r.name,
              schema_hash: r.schema_hash,
              category: r.category,
              description: r.description,
              search_text: r.search_text,
              trace_text: r.trace_text,
              embedding: vector(r.embedding, {EMBED_DIM}, FLOAT32),
              call_count: r.call_count,
              error_rate: r.error_rate,
              avg_latency_ms: r.avg_latency_ms
            }})
            """,
            tool_rows,
            tool_batch_size,
            "Tool nodes (FLOAT32)",
        )

        param_rows = [
            {
                "id": p["id"],
                "name": p["name"],
                "leaf_key": p["leaf_key"],
                "json_type": p["json_type"],
                "required": p["required"],
                "description": p["description"],
            }
            for p in corpus.params.values()
        ]
        _batched_unwind(
            client,
            """
            UNWIND $rows AS r
            CREATE (:Param {
              id: r.id,
              name: r.name,
              leaf_key: r.leaf_key,
              json_type: r.json_type,
              required: r.required,
              description: r.description
            })
            """,
            param_rows,
            edge_batch_size,
            "Param nodes",
        )

        outkey_rows = list(corpus.output_keys.values())
        _batched_unwind(
            client,
            """
            UNWIND $rows AS r
            CREATE (:OutputKey {
              id: r.id,
              key_path: r.key_path,
              leaf_key: r.leaf_key,
              inferred_type: r.inferred_type,
              coverage: r.coverage
            })
            """,
            outkey_rows,
            edge_batch_size,
            "OutputKey nodes",
        )

        # Relationships
        _batched_unwind(
            client,
            "UNWIND $rows AS r MATCH (t:Tool {id: r.src}), (p:Param {id: r.dst}) CREATE (t)-[:ACCEPTS]->(p)",
            [{"src": s, "dst": d} for s, d in corpus.accepts_edges],
            edge_batch_size,
            "ACCEPTS edges",
        )
        _batched_unwind(
            client,
            "UNWIND $rows AS r MATCH (p:Param {id: r.src}), (pk:ParamKey {id: r.dst}) CREATE (p)-[:HAS_KEY]->(pk)",
            [{"src": s, "dst": d} for s, d in corpus.has_key_edges],
            edge_batch_size,
            "HAS_KEY edges",
        )
        _batched_unwind(
            client,
            "UNWIND $rows AS r MATCH (t:Tool {id: r.src}), (pk:ParamKey {id: r.dst}) CREATE (t)-[:MENTIONS_PARAM_KEY]->(pk)",
            [{"src": s, "dst": d} for s, d in corpus.mentions_pk_edges],
            edge_batch_size,
            "MENTIONS_PARAM_KEY edges",
        )
        _batched_unwind(
            client,
            "UNWIND $rows AS r MATCH (t:Tool {id: r.src}), (k:OutputKey {id: r.dst}) CREATE (t)-[:EMITS]->(k)",
            [{"src": s, "dst": d} for s, d in corpus.emits_edges],
            edge_batch_size,
            "EMITS edges",
        )
        _batched_unwind(
            client,
            "UNWIND $rows AS r MATCH (t:Tool {id: r.src}), (d:Domain {id: r.dst}) CREATE (t)-[:IN_DOMAIN]->(d)",
            [{"src": s, "dst": d} for s, d in corpus.in_domain_edges],
            edge_batch_size,
            "IN_DOMAIN edges",
        )
        _batched_unwind(
            client,
            """
            UNWIND $rows AS r
            MATCH (k:OutputKey {id: r.src_ok}), (p:Param {id: r.dst_param})
            CREATE (k)-[:FEEDS_PARAM {
              match_kind: r.match_kind,
              count: r.count,
              mean_idf: r.mean_idf,
              key_sim: r.key_sim,
              confidence: r.confidence
            }]->(p)
            """,
            corpus.feeds_param_edges,
            edge_batch_size,
            "FEEDS_PARAM edges",
        )
        _batched_unwind(
            client,
            """
            UNWIND $rows AS r
            MATCH (a:Tool {id: r.src}), (b:Tool {id: r.dst})
            CREATE (a)-[:FEEDS {
              from_key: r.from_key,
              to_param: r.to_param,
              match_kind: r.match_kind,
              count: r.count,
              confidence: r.confidence
            }]->(b)
            """,
            corpus.feeds_edges,
            edge_batch_size,
            "FEEDS edges",
        )
        _batched_unwind(
            client,
            """
            UNWIND $rows AS r
            MATCH (a:Tool {id: r.src}), (b:Tool {id: r.dst})
            CREATE (a)-[:FOLLOWED_BY {
              count: r.count,
              cond_prob: r.cond_prob,
              error_recovery: r.error_recovery,
              avg_gap_ms: r.avg_gap_ms
            }]->(b)
            """,
            corpus.followed_by_edges,
            edge_batch_size,
            "FOLLOWED_BY edges",
        )
        _batched_unwind(
            client,
            """
            UNWIND $rows AS r
            MATCH (a:Tool {id: r.src}), (b:Tool {id: r.dst})
            CREATE (a)-[:CO_OCCURS {
              count: r.count,
              cond_prob: r.cond_prob
            }]->(b)
            """,
            corpus.co_occurs_edges,
            edge_batch_size,
            "CO_OCCURS edges",
        )

        # Indexes and Ontology 1.2.0
        t_idx0 = time.perf_counter()
        for ddl in SEARCH_INDEXES:
            client.query(ddl)
        client.query("CALL db.ontology.set($doc)", {"doc": build_ontology_doc()})
        idx_sec = round(time.perf_counter() - t_idx0, 2)
        ingest_rss_mb = get_rss_mb(proc.pid)
        print(f"  Created vector ('NONE') + fulltext indexes & Ontology 1.2.0 in {idx_sec:.2f}s (RSS={ingest_rss_mb} MB)")
    finally:
        client.close()
        proc.terminate()
        proc.wait(timeout=60)

    # Package portable .rl bundle
    t_clone0 = time.perf_counter()
    res = subprocess.run(
        ["relate", "clone", str(db_dir), str(rl_file)],
        capture_output=True,
        text=True,
    )
    if res.returncode != 0:
        raise RuntimeError(f"relate clone failed ({res.returncode}):\n{res.stdout}\n{res.stderr}")
    clone_sec = round(time.perf_counter() - t_clone0, 2)
    rl_size_mb = round(rl_file.stat().st_size / (1024.0 * 1024.0), 2)
    print(f"  Cloned {rl_file.name} ({rl_size_mb} MB) in {clone_sec:.2f}s")

    sample_tid = sorted_tool_ids[0]
    verification = _verify_rl_store(rl_file, emb_map[sample_tid], sample_tid, corpus.stats)
    total_sec = round(time.time() - t0, 2)
    print(f"  Verified {rl_file.name} (serve RSS={verification['serve_rl_rss_mb']} MB, total={total_sec:.2f}s)")

    return {
        "dataset": dataset,
        "db_dir": str(db_dir.relative_to(output_dir.parent)),
        "rl_file": str(rl_file.relative_to(output_dir.parent)),
        "rl_size_mb": rl_size_mb,
        "ingest_rss_mb": ingest_rss_mb,
        "serve_rl_rss_mb": verification["serve_rl_rss_mb"],
        "index_build_sec": idx_sec,
        "clone_sec": clone_sec,
        "total_sec": total_sec,
        "corpus_stats": corpus.stats,
        "verified_node_counts": verification["node_counts"],
        "verified_rel_counts": verification["rel_counts"],
        "smoke_hits": verification["smoke_hits"],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--datasets",
        nargs="+",
        default=["graphsyn", "looptool_23k"],
        choices=sorted(DATASET_FILES.keys()),
        help="Datasets to ingest into Relate stores.",
    )
    parser.add_argument("--output-dir", type=Path, default=STORES_DIR)
    parser.add_argument("--tool-batch-size", type=int, default=250)
    parser.add_argument("--edge-batch-size", type=int, default=1000)
    parser.add_argument("--overwrite", action="store_true")
    args = parser.parse_args()

    summaries: dict[str, Any] = {}
    for ds in args.datasets:
        summaries[ds] = ingest_dataset(
            ds,
            args.output_dir,
            tool_batch_size=args.tool_batch_size,
            edge_batch_size=args.edge_batch_size,
            overwrite=args.overwrite,
        )

    AUDITS_DIR.mkdir(parents=True, exist_ok=True)
    out_path = AUDITS_DIR / "phase2_ingestion_summary.json"
    out_path.write_text(json.dumps(summaries, indent=2), encoding="utf-8")
    print(f"\nSaved ingestion summary to {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
