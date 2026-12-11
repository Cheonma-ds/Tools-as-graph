#!/usr/bin/env python3
"""Smoke Test & Benchmark for Relate v1.6.0.

Verifies end-to-end on the installed Relate v1.6.0 binary:
1. Directory store ingestion via parameterized UNWIND batches (FLOAT32 vectors) + indexes ('NONE') + Ontology 1.2.0 set/get.
2. `relate clone` from directory store to single-file `.rl` bundle.
3. `relate serve` HTTP Query API v2 (`POST /db/neo4j/query/v2`) with persistent `httpx` client.
4. Warm P50 / P95 latency over 500 tools (384-dim embeddings) for Q1..Q5 TAG queries.
5. `relate serve --mcp stdio` and `--mcp <PORT>` handshake + `tools/list`.
6. `--read-only=live` acceptance on directory store vs rejection on `.rl`.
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

import httpx

WORK_DIR = Path("/tmp/tag_relate_smoke")
DB_DIR = WORK_DIR / "mcp_tools_db"
RL_FILE = WORK_DIR / "mcp_tools.rl"
OUT_JSON = Path("/home/pranay/learning/relatedb/TAG/audits/relate_surface_verification.json")

DIM = 384
N_TOOLS = 500
N_DOMAINS = 25


def free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def unit_vec(rng: random.Random, dim: int = DIM) -> list[float]:
    v = [rng.gauss(0.0, 1.0) for _ in range(dim)]
    norm = math.sqrt(sum(x * x for x in v)) or 1.0
    return [round(x / norm, 5) for x in v]


def run_cli(args: list[str], env_extra: dict[str, str] | None = None, check: bool = True) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    if env_extra:
        env.update(env_extra)
    res = subprocess.run(["relate", *args], capture_output=True, text=True, env=env)
    if check and res.returncode != 0:
        raise RuntimeError(f"relate {' '.join(args)} failed ({res.returncode}):\nSTDOUT: {res.stdout}\nSTDERR: {res.stderr}")
    return res


def wait_for_http(url: str, timeout_s: float = 10.0) -> None:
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


def main() -> None:
    if WORK_DIR.exists():
        shutil.rmtree(WORK_DIR)
    WORK_DIR.mkdir(parents=True, exist_ok=True)

    ver = run_cli(["--version"]).stdout.strip()
    print("Relate version:", ver)

    # 1. Start temporary `relate serve` on directory store for fast UNWIND batch load
    http_port = free_port()
    auth_user, auth_pass = "relate", "smoke123"
    proc = subprocess.Popen(
        [
            "relate", "serve",
            "--database", str(DB_DIR),
            "--http", str(http_port),
            "--auth", f"{auth_user}:{auth_pass}",
            "--preview", "ontology",
            "--durability-mode", "everysecond",
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    base_url = f"http://127.0.0.1:{http_port}"
    query_url = f"{base_url}/db/neo4j/query/v2"
    client = httpx.Client(auth=(auth_user, auth_pass), timeout=30.0)

    try:
        wait_for_http(f"{base_url}/")

        rng = random.Random(42)
        domains = [{"id": f"dom_{i}", "kind": "category"} for i in range(N_DOMAINS)]
        tools = []
        params = []
        outkeys = []
        feeds_edges = []
        follow_edges = []

        for i in range(N_TOOLS):
            dom = f"dom_{i % N_DOMAINS}"
            tid = f"tool_{i}"
            err = round((i % 7) * 0.08, 3) if i % 5 == 0 else 0.02
            tools.append({
                "id": tid,
                "name": f"api_action_{i}",
                "schema_hash": f"h{i:05d}",
                "category": dom,
                "description": f"Execute workflow step {i} for domain {dom} with search token_{i % 17}",
                "embedding": unit_vec(rng),
                "call_count": 10 + (i % 40),
                "error_rate": err,
                "avg_latency_ms": 50.0 + (i % 150),
                "domain_id": dom,
            })
            params.append({
                "tool_id": tid,
                "id": f"{tid}:item_id",
                "name": "item_id",
                "leaf_key": "item_id",
                "json_type": "string",
                "required": True,
                "description": f"Identifier required by {tid}",
            })
            outkeys.append({
                "tool_id": tid,
                "id": f"{tid}:result_id",
                "key_path": "result.item_id",
                "leaf_key": "item_id",
                "inferred_type": "string",
                "coverage": 0.9,
            })
            if i % 3 != 0 and i > 0:
                prev = f"tool_{i - 1}"
                feeds_edges.append({
                    "src": prev,
                    "dst": tid,
                    "from_ok": f"{prev}:result_id",
                    "to_p": f"{tid}:item_id",
                    "from_key": "result.item_id",
                    "to_param": "item_id",
                    "match_kind": "value_flow" if i % 6 != 0 else "schema_match",
                    "count": 5,
                    "mean_idf": 5.5,
                    "key_sim": 1.0,
                    "confidence": 0.85 if i % 6 != 0 else 0.30,
                })
                follow_edges.append({
                    "src": prev,
                    "dst": tid,
                    "count": 7,
                    "cond_prob": 0.65,
                    "error_recovery": 1 if i % 10 == 0 else 0,
                    "avg_gap_ms": 120.0,
                })

        t_ingest0 = time.perf_counter()
        http_query(client, query_url, "UNWIND $rows AS r CREATE (:Domain {id: r.id, kind: r.kind})", {"rows": domains})
        http_query(
            client,
            query_url,
            """
            UNWIND $rows AS r
            MATCH (d:Domain {id: r.domain_id})
            CREATE (t:Tool {
              id: r.id, name: r.name, schema_hash: r.schema_hash, category: r.category,
              description: r.description, embedding: vector(r.embedding, 384, FLOAT32), call_count: r.call_count,
              error_rate: r.error_rate, avg_latency_ms: r.avg_latency_ms
            })-[:IN_DOMAIN]->(d)
            """,
            {"rows": tools},
        )
        http_query(
            client,
            query_url,
            """
            UNWIND $rows AS r
            MATCH (t:Tool {id: r.tool_id})
            CREATE (t)-[:ACCEPTS]->(:Param {
              id: r.id, name: r.name, leaf_key: r.leaf_key, json_type: r.json_type,
              required: r.required, description: r.description
            })
            """,
            {"rows": params},
        )
        http_query(
            client,
            query_url,
            """
            UNWIND $rows AS r
            MATCH (t:Tool {id: r.tool_id})
            CREATE (t)-[:EMITS]->(:OutputKey {
              id: r.id, key_path: r.key_path, leaf_key: r.leaf_key,
              inferred_type: r.inferred_type, coverage: r.coverage
            })
            """,
            {"rows": outkeys},
        )
        http_query(
            client,
            query_url,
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
            {"rows": feeds_edges},
        )
        http_query(
            client,
            query_url,
            """
            UNWIND $rows AS r
            MATCH (a:Tool {id: r.src}), (b:Tool {id: r.dst})
            CREATE (a)-[:FOLLOWED_BY {
              count: r.count, cond_prob: r.cond_prob,
              error_recovery: r.error_recovery, avg_gap_ms: r.avg_gap_ms
            }]->(b)
            """,
            {"rows": follow_edges},
        )
        # Indexes + constraints + Ontology 1.1.0
        for ddl in [
            "CREATE CONSTRAINT tool_id_uniq IF NOT EXISTS FOR (t:Tool) REQUIRE t.id IS UNIQUE",
            "CREATE CONSTRAINT param_id_uniq IF NOT EXISTS FOR (p:Param) REQUIRE p.id IS UNIQUE",
            "CREATE CONSTRAINT outkey_id_uniq IF NOT EXISTS FOR (k:OutputKey) REQUIRE k.id IS UNIQUE",
            "CREATE CONSTRAINT domain_id_uniq IF NOT EXISTS FOR (d:Domain) REQUIRE d.id IS UNIQUE",
            "CREATE INDEX tool_name_idx IF NOT EXISTS FOR (t:Tool) ON (t.name)",
            "CREATE INDEX param_leaf_idx IF NOT EXISTS FOR (p:Param) ON (p.leaf_key)",
            "CREATE INDEX outkey_leaf_idx IF NOT EXISTS FOR (k:OutputKey) ON (k.leaf_key)",
            f"CREATE VECTOR INDEX tool_vec IF NOT EXISTS FOR (t:Tool) ON (t.embedding) OPTIONS {{indexConfig: {{`vector.dimensions`: {DIM}, `vector.similarity_function`: 'cosine', `vector.quantization.type`: 'NONE'}}}}",
            "CREATE FULLTEXT INDEX tool_ft IF NOT EXISTS FOR (t:Tool) ON EACH [t.name, t.description, t.category]",
            "CREATE FULLTEXT INDEX param_ft IF NOT EXISTS FOR (p:Param) ON EACH [p.name, p.description]",
        ]:
            http_query(client, query_url, ddl)

        ontology_doc = json.dumps({
            "id": "tag-tool-graph",
            "schema": "https://neo4j.com/docs/ontology-graph-spec/1.2.0/schema.json",
            "version": "1.0.0",
            "nodes": {
                "Tool": {"properties": {"id": {"type": "STRING", "must_exist": True}, "error_rate": {"type": "FLOAT"}}},
                "Param": {"properties": {"id": {"type": "STRING", "must_exist": True}, "required": {"type": "BOOLEAN"}}},
                "OutputKey": {"properties": {"id": {"type": "STRING", "must_exist": True}, "key_path": {"type": "STRING"}}},
                "Domain": {"properties": {"id": {"type": "STRING", "must_exist": True}}},
            },
            "relationships": {
                "ACCEPTS": {"type": "ACCEPTS", "from": {"node": "Tool"}, "to": {"node": "Param"}},
                "EMITS": {"type": "EMITS", "from": {"node": "Tool"}, "to": {"node": "OutputKey"}},
                "IN_DOMAIN": {"type": "IN_DOMAIN", "from": {"node": "Tool"}, "to": {"node": "Domain"}},
                "FEEDS_PARAM": {"type": "FEEDS_PARAM", "from": {"node": "OutputKey"}, "to": {"node": "Param"}},
                "FEEDS": {"type": "FEEDS", "from": {"node": "Tool"}, "to": {"node": "Tool"}},
                "FOLLOWED_BY": {"type": "FOLLOWED_BY", "from": {"node": "Tool"}, "to": {"node": "Tool"}},
            },
        })
        http_query(client, query_url, "CALL db.ontology.set($doc)", {"doc": ontology_doc})
        ont_res, _ = http_query(client, query_url, "CALL db.ontology.get('json') YIELD ontology RETURN ontology")
        ingest_ms = round((time.perf_counter() - t_ingest0) * 1000.0, 2)
        print(f"500-tool ingestion + indexes + ontology completed in {ingest_ms} ms")
    finally:
        client.close()
        proc.terminate()
        proc.wait(timeout=10)

    # 2. Test `relate clone` directory -> `.rl`
    t_clone0 = time.perf_counter()
    run_cli(["clone", str(DB_DIR), str(RL_FILE)])
    clone_ms = round((time.perf_counter() - t_clone0) * 1000.0, 2)
    rl_size_kb = round(RL_FILE.stat().st_size / 1024.0, 1)
    info_out = run_cli(["info", "--database", str(RL_FILE), "--json"]).stdout.strip()
    print(f"relate clone -> .rl took {clone_ms} ms ({rl_size_kb} KB)")

    # 3. Serve `.rl` bundle with HTTP + MCP HTTP and benchmark warm latency
    http_port2 = free_port()
    mcp_port = free_port()
    serve_rl = subprocess.Popen(
        [
            "relate", "serve",
            "--database", str(RL_FILE),
            "--http", str(http_port2),
            "--mcp", str(mcp_port),
            "--auth", f"{auth_user}:{auth_pass}",
            "--preview", "ontology",
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    base_url2 = f"http://127.0.0.1:{http_port2}"
    query_url2 = f"{base_url2}/db/neo4j/query/v2"
    client2 = httpx.Client(auth=(auth_user, auth_pass), timeout=30.0)

    latencies: dict[str, list[float]] = {k: [] for k in ["Q1_hybrid_seed", "Q2_bridge_expand", "Q3_param_gap", "Q4_batch_plan", "Q5_cold_start"]}
    mcp_http_ok = False

    try:
        wait_for_http(f"{base_url2}/")
        rng_q = random.Random(99)

        # Warmup
        qvec0 = unit_vec(rng_q)
        q1_cypher = """
        CALL {
          CALL db.index.vector.queryNodes('tool_vec', 10, $qvec) YIELD node, score
          RETURN node AS t, score * 0.7 AS part_score
          UNION ALL
          CALL db.index.fulltext.queryNodes('tool_ft', $qtext, {limit: 10}) YIELD node, score
          RETURN node AS t, (score / (1.0 + score)) * 0.3 AS part_score
        }
        WITH t, sum(part_score) AS raw_seed_score
        WHERE coalesce(t.error_rate, 0.0) <= 0.5
        WITH t, raw_seed_score * (1.0 - 0.5 * coalesce(t.error_rate, 0.0)) AS seed_score
        ORDER BY seed_score DESC LIMIT 5
        RETURN t.id AS tool_id, seed_score
        """
        q2_cypher = """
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
        """
        q3_cypher = """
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
        """
        q4_cypher = """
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
        """
        q5_cypher = """
        MATCH (seed:Tool) WHERE seed.id IN $seed_ids
        OPTIONAL MATCH (seed)-[:IN_DOMAIN]->(d:Domain)<-[:IN_DOMAIN]-(peer:Tool)
        WHERE peer.id <> seed.id
        OPTIONAL MATCH (peer)-[:EMITS]->(:OutputKey)-[fp:FEEDS_PARAM {match_kind: 'schema_match'}]->(:Param)<-[:ACCEPTS]-(seed)
        RETURN seed.id AS seed_id, peer.id AS peer_id, max(coalesce(fp.confidence, 0.1)) AS score
        ORDER BY score DESC LIMIT 10
        """

        # Warmup 5 iterations
        for _ in range(5):
            http_query(client2, query_url2, q1_cypher, {"qvec": qvec0, "qtext": "token_3"})
            http_query(client2, query_url2, q2_cypher, {"seed_ids": ["tool_5", "tool_8"]})
            http_query(client2, query_url2, q3_cypher, {"sel_ids": ["tool_5", "tool_11"]})
            http_query(client2, query_url2, q4_cypher, {"sel_ids": ["tool_4", "tool_5", "tool_8"]})
            http_query(client2, query_url2, q5_cypher, {"seed_ids": ["tool_6"]})

        N_RUNS = 100
        for i in range(N_RUNS):
            qv = unit_vec(rng_q)
            idx = (i * 7) % (N_TOOLS - 10) + 5
            _, dt1 = http_query(client2, query_url2, q1_cypher, {"qvec": qv, "qtext": f"token_{i % 17}"})
            _, dt2 = http_query(client2, query_url2, q2_cypher, {"seed_ids": [f"tool_{idx}", f"tool_{idx+3}"]})
            _, dt3 = http_query(client2, query_url2, q3_cypher, {"sel_ids": [f"tool_{idx}", f"tool_{idx+2}"]})
            _, dt4 = http_query(client2, query_url2, q4_cypher, {"sel_ids": [f"tool_{idx-1}", f"tool_{idx}", f"tool_{idx+1}"]})
            _, dt5 = http_query(client2, query_url2, q5_cypher, {"seed_ids": [f"tool_{idx}"]})
            latencies["Q1_hybrid_seed"].append(dt1)
            latencies["Q2_bridge_expand"].append(dt2)
            latencies["Q3_param_gap"].append(dt3)
            latencies["Q4_batch_plan"].append(dt4)
            latencies["Q5_cold_start"].append(dt5)

        # Verify Streamable HTTP MCP endpoint
        mcp_url = f"http://127.0.0.1:{mcp_port}/mcp"
        mcp_resp = httpx.post(
            mcp_url,
            auth=(auth_user, auth_pass),
            headers={"Accept": "application/json, text/event-stream", "Content-Type": "application/json"},
            json={"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2024-11-05", "capabilities": {}, "clientInfo": {"name": "smoke", "version": "1.0"}}},
            timeout=5.0,
        )
        mcp_http_ok = mcp_resp.status_code == 200
        mcp_http_status = mcp_resp.status_code
        mcp_http_preview = mcp_resp.text[:240]
    finally:
        client2.close()
        serve_rl.terminate()
        serve_rl.wait(timeout=10)

    # 4. Verify `relate serve --mcp stdio` on `.rl`
    stdio_proc = subprocess.Popen(
        ["relate", "serve", "--database", str(RL_FILE), "--mcp", "stdio", "--preview", "ontology"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    stdio_msgs = (
        json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2024-11-05", "capabilities": {}, "clientInfo": {"name": "smoke", "version": "1.0"}}}) + "\n"
        + json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}) + "\n"
        + json.dumps({"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}}) + "\n"
    )
    stdio_out, stdio_err = stdio_proc.communicate(stdio_msgs, timeout=10)
    stdio_lines = [json.loads(line) for line in stdio_out.splitlines() if line.strip().startswith("{")]
    stdio_tool_names = []
    for obj in stdio_lines:
        if obj.get("id") == 2 and isinstance(obj.get("result"), dict):
            stdio_tool_names = [t.get("name") for t in obj["result"].get("tools", [])]

    # 5. Verify `--read-only=live` works on directory store and fails on `.rl`
    ro_port = free_port()
    ro_dir_proc = subprocess.Popen(
        ["relate", "serve", "--database", str(DB_DIR), "--read-only=live", "--http", str(ro_port), "--auth", "none"],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    ro_dir_ok = False
    try:
        wait_for_http(f"http://127.0.0.1:{ro_port}/")
        ro_r = httpx.post(
            f"http://127.0.0.1:{ro_port}/db/neo4j/query/v2",
            json={"statement": "MATCH (t:Tool) RETURN count(t) AS n"},
            timeout=5.0,
        )
        ro_body = ro_r.json()
        ro_vals = ro_body.get("data", {}).get("values", [[]])
        ro_dir_ok = ro_r.status_code == 200 and ro_vals and ro_vals[0][0] == N_TOOLS
    finally:
        ro_dir_proc.terminate()
        ro_dir_proc.wait(timeout=10)

    ro_rl_res = subprocess.run(
        ["relate", "serve", "--database", str(RL_FILE), "--read-only=live", "--http", str(free_port()), "--auth", "none"],
        capture_output=True,
        text=True,
        timeout=5,
    )

    latency_summary = {
        k: {
            "p50_ms": pct(v, 0.50),
            "p95_ms": pct(v, 0.95),
            "mean_ms": round(statistics.mean(v), 2),
            "max_ms": round(max(v), 2),
        }
        for k, v in latencies.items()
    }

    summary = {
        "relate_version": ver,
        "tools_loaded": N_TOOLS,
        "embedding_dim": DIM,
        "ingest_ms": ingest_ms,
        "clone_ms": clone_ms,
        "rl_bundle_kb": rl_size_kb,
        "ontology_roundtrip_ok": "tag-tool-graph" in json.dumps(ont_res),
        "warm_http_latency_100_runs_ms": latency_summary,
        "mcp_http": {"status": mcp_http_status, "ok": mcp_http_ok, "preview": mcp_http_preview},
        "mcp_stdio": {"returncode": stdio_proc.returncode, "tools": stdio_tool_names},
        "read_only_live_dir_ok": ro_dir_ok,
        "read_only_live_rl_rejected": ro_rl_res.returncode != 0,
        "read_only_live_rl_stderr": ro_rl_res.stderr.strip()[:200],
    }
    OUT_JSON.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))

    shutil.rmtree(WORK_DIR, ignore_errors=True)


if __name__ == "__main__":
    main()
