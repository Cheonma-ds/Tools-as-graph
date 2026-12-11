#!/usr/bin/env python3
"""Benchmark Relate v1.5.0 latency & memory at full catalog scale (14.7k and 21.5k tools).

Compares list-float embeddings vs native `vector(..., DIM, FLOAT32)` embeddings,
measures bulk UNWIND ingestion time, `.rl` bundle size, server RSS, and warm
HTTP Query API v2 P50/P95/P99 latency across Q1..Q5 at realistic catalog & edge sizes.
"""

from __future__ import annotations

import json
import math
import os
import random
import shutil
import socket
import statistics
import subprocess
import time
from pathlib import Path
from typing import Any

import httpx

WORK_DIR = Path("/tmp/tag_relate_scale_bench")
OUT_JSON = Path("/home/pranay/learning/relatedb/TAG/audits/relate_scale_benchmark.json")
DIM = 384


def free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def unit_vec(rng: random.Random, dim: int = DIM) -> list[float]:
    v = [rng.gauss(0.0, 1.0) for _ in range(dim)]
    norm = math.sqrt(sum(x * x for x in v)) or 1.0
    return [round(x / norm, 5) for x in v]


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


def http_query(client: httpx.Client, url: str, statement: str, parameters: dict | None = None) -> tuple[dict, float]:
    t0 = time.perf_counter()
    resp = client.post(url, json={"statement": statement, "parameters": parameters or {}})
    dt_ms = (time.perf_counter() - t0) * 1000.0
    if resp.status_code >= 400:
        raise RuntimeError(f"HTTP {resp.status_code}: {resp.text}")
    body = resp.json()
    if body.get("errors"):
        raise RuntimeError(f"Cypher error: {body['errors']}")
    return body, dt_ms


def pct(vals: list[float], p: float) -> float:
    s = sorted(vals)
    idx = min(len(s) - 1, int(round(p * (len(s) - 1))))
    return round(s[idx], 2)


def get_rss_mb(pid: int) -> float:
    try:
        for line in Path(f"/proc/{pid}/status").read_text().splitlines():
            if line.startswith("VmRSS:"):
                kb = int(line.split()[1])
                return round(kb / 1024.0, 1)
    except OSError:
        pass
    return -1.0


def run_scale_case(label: str, n_tools: int, n_feeds: int, n_follow: int, use_vector_type: bool, n_runs: int = 100) -> dict[str, Any]:
    case_dir = WORK_DIR / label
    if case_dir.exists():
        shutil.rmtree(case_dir)
    case_dir.mkdir(parents=True, exist_ok=True)
    db_dir = case_dir / "db"
    rl_file = case_dir / "db.rl"

    port = free_port()
    auth_user, auth_pass = "relate", "bench123"
    proc = subprocess.Popen(
        [
            "relate", "serve",
            "--database", str(db_dir),
            "--http", str(port),
            "--auth", f"{auth_user}:{auth_pass}",
            "--durability-mode", "everysecond",
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    base_url = f"http://127.0.0.1:{port}"
    q_url = f"{base_url}/db/neo4j/query/v2"
    client = httpx.Client(auth=(auth_user, auth_pass), timeout=60.0)

    try:
        wait_for_http(f"{base_url}/")
        rng = random.Random(42)

        n_domains = 250
        domains = [{"id": f"dom_{i}", "kind": "category"} for i in range(n_domains)]
        http_query(client, q_url, "UNWIND $rows AS r CREATE (:Domain {id: r.id, kind: r.kind})", {"rows": domains})

        t_ing0 = time.perf_counter()
        batch_size = 500
        create_stmt = (
            f"""
            UNWIND $rows AS r
            MATCH (d:Domain {{id: r.domain_id}})
            CREATE (t:Tool {{
              id: r.id, name: r.name, schema_hash: r.schema_hash, category: r.category,
              description: r.description,
              embedding: vector(r.embedding, {DIM}, FLOAT32),
              call_count: r.call_count, error_rate: r.error_rate, avg_latency_ms: r.avg_latency_ms
            }})-[:IN_DOMAIN]->(d)
            """
            if use_vector_type
            else """
            UNWIND $rows AS r
            MATCH (d:Domain {id: r.domain_id})
            CREATE (t:Tool {
              id: r.id, name: r.name, schema_hash: r.schema_hash, category: r.category,
              description: r.description,
              embedding: r.embedding,
              call_count: r.call_count, error_rate: r.error_rate, avg_latency_ms: r.avg_latency_ms
            })-[:IN_DOMAIN]->(d)
            """
        )

        vocab = [
            "weather", "stock", "ticker", "price", "user", "email", "profile", "hotel", "flight",
            "booking", "invoice", "payment", "search", "repo", "commit", "issue", "calendar", "event",
            "translate", "currency", "movie", "track", "playlist", "order", "shipment", "address",
        ]
        for start in range(0, n_tools, batch_size):
            end = min(n_tools, start + batch_size)
            t_rows = []
            p_rows = []
            o_rows = []
            for i in range(start, end):
                tid = f"tool_{i}"
                w1, w2, w3 = vocab[i % len(vocab)], vocab[(i * 7) % len(vocab)], vocab[(i * 13) % len(vocab)]
                err = None if i % 4 == 0 else (round((i % 7) * 0.08, 3) if i % 5 == 0 else 0.02)
                t_rows.append({
                    "id": tid,
                    "name": f"{w1}_{w2}_action_{i}",
                    "schema_hash": f"h{i:06d}",
                    "category": f"dom_{i % n_domains}",
                    "description": f"Perform {w1} and {w2} lookup for {w3} workflow step {i}",
                    "embedding": unit_vec(rng),
                    "call_count": 0 if err is None else 10 + (i % 40),
                    "error_rate": err,
                    "avg_latency_ms": 50.0 + (i % 150),
                    "domain_id": f"dom_{i % n_domains}",
                })
                p_rows.append({
                    "tool_id": tid,
                    "id": f"{tid}:item_id",
                    "name": f"{w1}_id",
                    "leaf_key": f"{w1}_id",
                    "json_type": "string",
                    "required": (i % 2 == 0),
                    "description": f"Identifier for {w1} resource",
                })
                o_rows.append({
                    "tool_id": tid,
                    "id": f"{tid}:out_id",
                    "key_path": f"result.{w1}_id",
                    "leaf_key": f"{w1}_id",
                    "inferred_type": "string",
                    "coverage": 0.9,
                })
            http_query(client, q_url, create_stmt, {"rows": t_rows})
            http_query(
                client,
                q_url,
                """
                UNWIND $rows AS r
                MATCH (t:Tool {id: r.tool_id})
                CREATE (t)-[:ACCEPTS]->(:Param {
                  id: r.id, name: r.name, leaf_key: r.leaf_key, json_type: r.json_type,
                  required: r.required, description: r.description
                })
                """,
                {"rows": p_rows},
            )
            http_query(
                client,
                q_url,
                """
                UNWIND $rows AS r
                MATCH (t:Tool {id: r.tool_id})
                CREATE (t)-[:EMITS]->(:OutputKey {
                  id: r.id, key_path: r.key_path, leaf_key: r.leaf_key,
                  inferred_type: r.inferred_type, coverage: r.coverage
                })
                """,
                {"rows": o_rows},
            )

        # Create constraints BEFORE edges so edge MATCHes use index
        for ddl in [
            "CREATE CONSTRAINT tool_id_uniq IF NOT EXISTS FOR (t:Tool) REQUIRE t.id IS UNIQUE",
            "CREATE CONSTRAINT param_id_uniq IF NOT EXISTS FOR (p:Param) REQUIRE p.id IS UNIQUE",
            "CREATE CONSTRAINT outkey_id_uniq IF NOT EXISTS FOR (k:OutputKey) REQUIRE k.id IS UNIQUE",
            "CREATE CONSTRAINT domain_id_uniq IF NOT EXISTS FOR (d:Domain) REQUIRE d.id IS UNIQUE",
            "CREATE INDEX tool_name_idx IF NOT EXISTS FOR (t:Tool) ON (t.name)",
            "CREATE INDEX param_leaf_idx IF NOT EXISTS FOR (p:Param) ON (p.leaf_key)",
            "CREATE INDEX outkey_leaf_idx IF NOT EXISTS FOR (k:OutputKey) ON (k.leaf_key)",
        ]:
            http_query(client, q_url, ddl)

        # Edges
        feeds_rows = []
        for idx in range(n_feeds):
            a = rng.randrange(0, n_tools - 1)
            b = (a + 1 + rng.randrange(1, 50)) % n_tools
            feeds_rows.append({
                "src": f"tool_{a}", "dst": f"tool_{b}",
                "from_ok": f"tool_{a}:out_id", "to_p": f"tool_{b}:item_id",
                "from_key": "result.item_id", "to_param": "item_id",
                "match_kind": "value_flow", "count": 4, "mean_idf": 5.5,
                "key_sim": 1.0, "confidence": 0.78,
            })
        for s in range(0, len(feeds_rows), 500):
            http_query(
                client,
                q_url,
                """
                UNWIND $rows AS r
                MATCH (a:Tool {id: r.src}), (b:Tool {id: r.dst}),
                      (ok:OutputKey {id: r.from_ok}), (p:Param {id: r.to_p})
                CREATE (ok)-[:FEEDS_PARAM {
                  match_kind: r.match_kind, count: r.count, mean_idf: r.mean_idf,
                  key_sim: r.key_sim, confidence: r.confidence
                }]->(p)
                CREATE (a)-[:FEEDS {
                  from_key: r.from_key, to_param: r.to_param, match_kind: r.match_kind,
                  count: r.count, confidence: r.confidence
                }]->(b)
                """,
                {"rows": feeds_rows[s : s + 500]},
            )

        follow_rows = []
        for idx in range(n_follow):
            a = rng.randrange(0, n_tools - 1)
            b = (a + 1 + rng.randrange(1, 50)) % n_tools
            follow_rows.append({
                "src": f"tool_{a}", "dst": f"tool_{b}",
                "count": 3, "cond_prob": 0.45, "error_recovery": 0, "avg_gap_ms": 100.0,
            })
        for s in range(0, len(follow_rows), 1000):
            http_query(
                client,
                q_url,
                """
                UNWIND $rows AS r
                MATCH (a:Tool {id: r.src}), (b:Tool {id: r.dst})
                CREATE (a)-[:FOLLOWED_BY {
                  count: r.count, cond_prob: r.cond_prob,
                  error_recovery: r.error_recovery, avg_gap_ms: r.avg_gap_ms
                }]->(b)
                """,
                {"rows": follow_rows[s : s + 1000]},
            )

        t_idx0 = time.perf_counter()
        http_query(
            client, q_url,
            f"CREATE VECTOR INDEX tool_vec IF NOT EXISTS FOR (t:Tool) ON (t.embedding) OPTIONS {{indexConfig: {{`vector.dimensions`: {DIM}, `vector.similarity_function`: 'cosine'}}}}",
        )
        http_query(client, q_url, "CREATE FULLTEXT INDEX tool_ft IF NOT EXISTS FOR (t:Tool) ON EACH [t.name, t.description, t.category]")
        http_query(client, q_url, "CREATE FULLTEXT INDEX param_ft IF NOT EXISTS FOR (p:Param) ON EACH [p.name, p.description]")
        idx_build_ms = round((time.perf_counter() - t_idx0) * 1000.0, 2)
        total_ingest_ms = round((time.perf_counter() - t_ing0) * 1000.0, 2)
        ingest_rss_mb = get_rss_mb(proc.pid)
    finally:
        client.close()
        proc.terminate()
        proc.wait(timeout=20)

    # Clone to .rl and serve .rl for clean warm read benchmark
    t_clone0 = time.perf_counter()
    subprocess.run(["relate", "clone", str(db_dir), str(rl_file)], check=True, capture_output=True)
    clone_ms = round((time.perf_counter() - t_clone0) * 1000.0, 2)
    rl_size_mb = round(rl_file.stat().st_size / (1024.0 * 1024.0), 2)

    port2 = free_port()
    proc2 = subprocess.Popen(
        ["relate", "serve", "--database", str(rl_file), "--http", str(port2), "--auth", f"{auth_user}:{auth_pass}"],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    base_url2 = f"http://127.0.0.1:{port2}"
    q_url2 = f"{base_url2}/db/neo4j/query/v2"
    client2 = httpx.Client(auth=(auth_user, auth_pass), timeout=30.0)

    queries = {
        "Q1_vec_only_k20": """
            CALL db.index.vector.queryNodes('tool_vec', 20, $qvec) YIELD node, score
            RETURN node.id AS tool_id, score LIMIT 10
        """,
        "Q1_flat_hybrid_k20": """
            CALL {
              CALL db.index.vector.queryNodes('tool_vec', 20, $qvec) YIELD node, score
              RETURN node AS t, score * 0.7 AS part_score
              UNION ALL
              CALL db.index.fulltext.queryNodes('tool_ft', $qtext, {limit: 20}) YIELD node, score
              RETURN node AS t, (score / (1.0 + score)) * 0.3 AS part_score
            }
            WITH t, sum(part_score) AS seed_score
            ORDER BY seed_score DESC LIMIT 10
            RETURN t.id AS tool_id, t.name AS name, seed_score
        """,
        "Q1_trace_hybrid_k20": """
            CALL {
              CALL db.index.vector.queryNodes('tool_vec', 20, $qvec) YIELD node, score
              RETURN node AS t, score * 0.7 AS part_score
              UNION ALL
              CALL db.index.fulltext.queryNodes('tool_ft', $qtext, {limit: 20}) YIELD node, score
              RETURN node AS t, (score / (1.0 + score)) * 0.3 AS part_score
            }
            WITH t, sum(part_score) AS raw_seed_score
            WHERE coalesce(t.error_rate, 0.0) <= 0.5
            WITH t, raw_seed_score * (1.0 - 0.5 * coalesce(t.error_rate, 0.0)) AS seed_score
            ORDER BY seed_score DESC LIMIT 10
            RETURN t.id AS tool_id, t.name AS name, t.error_rate AS error_rate, seed_score
        """,
        "Q2_bridge_expand": """
            MATCH (dst:Tool) WHERE dst.id IN $seed_ids
            OPTIONAL MATCH path = (prod:Tool)-[r:FEEDS|FOLLOWED_BY*1..2]->(dst)
            WHERE prod.id <> dst.id AND coalesce(prod.error_rate, 0.0) <= 0.5
              AND ALL(rel IN relationships(path) WHERE
                (type(rel) = 'FEEDS' AND rel.confidence >= 0.35)
                OR (type(rel) = 'FOLLOWED_BY' AND rel.cond_prob >= 0.1)
              )
            WITH prod, path,
                 reduce(s = 1.0, rel IN relationships(path) |
                   s * CASE WHEN type(rel) = 'FEEDS' THEN rel.confidence ELSE rel.cond_prob * 0.75 END
                 ) AS path_weight
            WHERE prod IS NOT NULL
            WITH prod, max(path_weight) AS bridge_score
            ORDER BY bridge_score DESC LIMIT 10
            RETURN prod.id AS tool_id, bridge_score
        """,
        "Q3_param_gap": """
            MATCH (cand:Tool)-[:ACCEPTS]->(req:Param {required: true})
            WHERE cand.id IN $sel_ids
              AND NOT EXISTS {
                MATCH (sup:Tool)-[:EMITS]->(:OutputKey)-[:FEEDS_PARAM]->(req)
                WHERE sup.id IN $sel_ids AND sup.id <> cand.id
              }
            OPTIONAL MATCH (prod:Tool)-[:EMITS]->(ok:OutputKey)-[fp:FEEDS_PARAM]->(req)
            WHERE prod.id <> cand.id AND coalesce(prod.error_rate, 0.0) <= 0.5 AND fp.confidence >= 0.35
            WITH cand, req, prod, ok, fp ORDER BY fp.confidence DESC
            RETURN cand.id AS target_tool, req.name AS missing_param,
                   [x IN collect({producer_id: prod.id, conf: fp.confidence}) WHERE x.producer_id IS NOT NULL][0..5] AS producers
        """,
        "Q4_batch_plan": """
            WITH $sel_ids AS sel
            MATCH (t:Tool) WHERE t.id IN sel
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
              AND vector.similarity.cosine(t.embedding, alt.embedding) >= 0.45
            WITH t, in_deg,
                 [x IN collect(DISTINCT {to: nxt.id, rel: type(e)}) WHERE x.to IS NOT NULL] AS out_edges,
                 [a IN collect(DISTINCT {id: alt.id, err: alt.error_rate}) WHERE a.id IS NOT NULL][0..3] AS alts
            RETURN t.id AS tool_id, in_deg, out_edges, alts ORDER BY in_deg ASC
        """,
    }

    vocab = ["weather", "stock", "ticker", "price", "user", "email", "hotel", "flight", "booking", "invoice", "search", "repo"]
    latencies: dict[str, list[float]] = {k: [] for k in queries}
    engine_exec_ms: dict[str, list[float]] = {k: [] for k in queries}
    try:
        wait_for_http(f"{base_url2}/")
        rng_q = random.Random(123)
        # Warmup
        for _ in range(5):
            qv = unit_vec(rng_q)
            for qk, qstr in queries.items():
                http_query(client2, q_url2, qstr, {
                    "qvec": qv, "qtext": "weather price",
                    "seed_ids": ["tool_4", "tool_10", "tool_15"],
                    "sel_ids": ["tool_4", "tool_10", "tool_15", "tool_20"],
                })

        for i in range(n_runs):
            qv = unit_vec(rng_q)
            qtxt = f"{vocab[i % len(vocab)]} {vocab[(i * 3 + 1) % len(vocab)]}"
            idx = (i * 19) % (n_tools - 30) + 5
            params = {
                "qvec": qv,
                "qtext": qtxt,
                "seed_ids": [f"tool_{idx}", f"tool_{idx+5}", f"tool_{idx+12}"],
                "sel_ids": [f"tool_{idx}", f"tool_{idx+2}", f"tool_{idx+5}", f"tool_{idx+12}"],
            }
            for qk, qstr in queries.items():
                body, dt = http_query(client2, q_url2, qstr, params)
                latencies[qk].append(dt)
                timings = body.get("timings", {})
                if "elapsed_ms" in timings:
                    engine_exec_ms[qk].append(float(timings["elapsed_ms"]))

        serve_rss_mb = get_rss_mb(proc2.pid)
    finally:
        client2.close()
        proc2.terminate()
        proc2.wait(timeout=20)
        shutil.rmtree(case_dir, ignore_errors=True)

    return {
        "label": label,
        "n_tools": n_tools,
        "n_feeds": n_feeds,
        "n_follow": n_follow,
        "use_vector_type": use_vector_type,
        "ingest_total_ms": total_ingest_ms,
        "index_build_ms": idx_build_ms,
        "clone_ms": clone_ms,
        "rl_size_mb": rl_size_mb,
        "ingest_rss_mb": ingest_rss_mb,
        "serve_rl_rss_mb": serve_rss_mb,
        "http_latency_ms": {
            k: {
                "p50": pct(v, 0.50),
                "p95": pct(v, 0.95),
                "mean": round(statistics.mean(v), 2),
                "max": round(max(v), 2),
                "engine_p50": pct(engine_exec_ms[k], 0.50) if engine_exec_ms[k] else None,
                "engine_p95": pct(engine_exec_ms[k], 0.95) if engine_exec_ms[k] else None,
            }
            for k, v in latencies.items()
        },
    }


def main() -> int:
    if WORK_DIR.exists():
        shutil.rmtree(WORK_DIR)
    WORK_DIR.mkdir(parents=True, exist_ok=True)
    results = [
        run_scale_case("graphsyn_14730_list", 14730, 2000, 8000, use_vector_type=False, n_runs=60),
        run_scale_case("graphsyn_14730_vec32", 14730, 2000, 8000, use_vector_type=True, n_runs=60),
        run_scale_case("looptool_21468_vec32", 21468, 1000, 8000, use_vector_type=True, n_runs=60),
    ]
    shutil.rmtree(WORK_DIR, ignore_errors=True)
    OUT_JSON.write_text(json.dumps(results, indent=2), encoding="utf-8")
    print(json.dumps(results, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
