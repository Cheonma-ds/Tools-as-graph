#!/usr/bin/env python3
"""Profile Q1, Q2, Q3 bottlenecks at 14,730-tool scale using Relate EXPLAIN & timings."""
from __future__ import annotations
import json, math, random, shutil, socket, statistics, subprocess, time
from pathlib import Path
import httpx

WORK = Path("/tmp/tag_relate_prof")
DIM = 384
N_TOOLS = 14730

def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])

def unit_vec(rng: random.Random) -> list[float]:
    v = [rng.gauss(0.0, 1.0) for _ in range(DIM)]
    n = math.sqrt(sum(x * x for x in v)) or 1.0
    return [round(x / n, 5) for x in v]

def wait_http(url: str) -> None:
    for _ in range(200):
        try:
            if httpx.get(url, timeout=0.5).status_code < 500:
                return
        except httpx.HTTPError:
            pass
        time.sleep(0.05)
    raise TimeoutError(url)

def q(c: httpx.Client, url: str, stmt: str, params: dict | None = None) -> tuple[dict, float]:
    t0 = time.perf_counter()
    r = c.post(url, json={"statement": stmt, "parameters": params or {}})
    dt = (time.perf_counter() - t0) * 1000.0
    b = r.json()
    if r.status_code >= 400 or b.get("errors"):
        raise RuntimeError(f"Err {r.status_code}: {b}")
    return b, dt

def main() -> None:
    if WORK.exists():
        shutil.rmtree(WORK)
    WORK.mkdir(parents=True)
    port = free_port()
    proc = subprocess.Popen(
        ["relate", "serve", "--database", str(WORK / "db"), "--http", str(port), "--auth", "u:p", "--durability-mode", "everysecond"],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
    )
    url = f"http://127.0.0.1:{port}/db/neo4j/query/v2"
    c = httpx.Client(auth=("u", "p"), timeout=60.0)
    try:
        wait_http(f"http://127.0.0.1:{port}/")
        rng = random.Random(42)
        vocab = ["weather", "stock", "ticker", "price", "user", "email", "hotel", "flight", "booking", "invoice", "search", "repo"]
        q(c, url, "CREATE CONSTRAINT tool_id_uniq IF NOT EXISTS FOR (t:Tool) REQUIRE t.id IS UNIQUE")
        q(c, url, "CREATE CONSTRAINT param_id_uniq IF NOT EXISTS FOR (p:Param) REQUIRE p.id IS UNIQUE")
        q(c, url, "CREATE CONSTRAINT outkey_id_uniq IF NOT EXISTS FOR (k:OutputKey) REQUIRE k.id IS UNIQUE")
        for s in range(0, N_TOOLS, 500):
            rows = []
            prows = []
            orows = []
            for i in range(s, min(N_TOOLS, s + 500)):
                w1, w2 = vocab[i % len(vocab)], vocab[(i * 7) % len(vocab)]
                tid = f"tool_{i}"
                rows.append({"id": tid, "name": f"{w1}_{w2}_{i}", "description": f"Lookup {w1} and {w2} step {i}", "category": "cat", "embedding": unit_vec(rng), "error_rate": 0.05})
                prows.append({"tid": tid, "id": f"{tid}:p", "name": f"{w1}_id", "required": True})
                orows.append({"tid": tid, "id": f"{tid}:o", "key_path": f"out.{w1}_id"})
            q(c, url, f"UNWIND $r AS r CREATE (:Tool {{id:r.id, name:r.name, description:r.description, category:r.category, embedding:vector(r.embedding, {DIM}, FLOAT32), error_rate:r.error_rate}})", {"r": rows})
            q(c, url, "UNWIND $r AS r MATCH (t:Tool {id:r.tid}) CREATE (t)-[:ACCEPTS]->(:Param {id:r.id, name:r.name, required:r.required})", {"r": prows})
            q(c, url, "UNWIND $r AS r MATCH (t:Tool {id:r.tid}) CREATE (t)-[:EMITS]->(:OutputKey {id:r.id, key_path:r.key_path})", {"r": orows})
        frows = [{"s": f"tool_{i}", "d": f"tool_{(i+3)%N_TOOLS}", "ok": f"tool_{i}:o", "p": f"tool_{(i+3)%N_TOOLS}:p"} for i in range(0, N_TOOLS, 7)]
        q(c, url, "UNWIND $r AS r MATCH (a:Tool {id:r.s}), (b:Tool {id:r.d}), (o:OutputKey {id:r.ok}), (p:Param {id:r.p}) CREATE (a)-[:FEEDS {confidence:0.8}]->(b) CREATE (o)-[:FEEDS_PARAM {confidence:0.8}]->(p)", {"r": frows})
        wrows = [{"s": f"tool_{i}", "d": f"tool_{(i+5)%N_TOOLS}"} for i in range(0, N_TOOLS, 2)]
        q(c, url, "UNWIND $r AS r MATCH (a:Tool {id:r.s}), (b:Tool {id:r.d}) CREATE (a)-[:FOLLOWED_BY {cond_prob:0.5}]->(b)", {"r": wrows})
        q(c, url, f"CREATE VECTOR INDEX tool_vec IF NOT EXISTS FOR (t:Tool) ON (t.embedding) OPTIONS {{indexConfig: {{`vector.dimensions`: {DIM}, `vector.similarity_function`: 'cosine'}}}}")
        q(c, url, "CREATE FULLTEXT INDEX tool_ft IF NOT EXISTS FOR (t:Tool) ON EACH [t.name, t.description, t.category]")

        tests = {
            "ft_only_limit20": "CALL db.index.fulltext.queryNodes('tool_ft', $qtext, {limit: 20}) YIELD node, score RETURN node.id, score",
            "ft_only_nolimit": "CALL db.index.fulltext.queryNodes('tool_ft', $qtext) YIELD node, score RETURN node.id, score LIMIT 20",
            "vec_only_k20": "CALL db.index.vector.queryNodes('tool_vec', 20, $qvec) YIELD node, score RETURN node.id, score",
            "q2_IN_varlen": """
                MATCH (dst:Tool) WHERE dst.id IN $seed_ids
                OPTIONAL MATCH path = (prod:Tool)-[r:FEEDS|FOLLOWED_BY*1..2]->(dst)
                WHERE prod.id <> dst.id
                RETURN prod.id, count(path) LIMIT 10
            """,
            "q2_UNWIND_varlen": """
                UNWIND $seed_ids AS sid
                MATCH (dst:Tool {id: sid})
                OPTIONAL MATCH path = (prod:Tool)-[r:FEEDS|FOLLOWED_BY*1..2]->(dst)
                WHERE prod.id <> dst.id
                RETURN prod.id, count(path) LIMIT 10
            """,
            "q2_UNWIND_1hop_2hop": """
                UNWIND $seed_ids AS sid
                MATCH (dst:Tool {id: sid})
                OPTIONAL MATCH (p1:Tool)-[r1:FEEDS|FOLLOWED_BY]->(dst)
                WHERE p1.id <> dst.id
                OPTIONAL MATCH (p2:Tool)-[r2:FEEDS|FOLLOWED_BY]->(p1)
                WHERE p2.id <> dst.id AND p2.id <> p1.id
                RETURN p1.id, p2.id LIMIT 10
            """,
            "q3_IN": """
                MATCH (cand:Tool)-[:ACCEPTS]->(req:Param {required: true})
                WHERE cand.id IN $seed_ids
                  AND NOT EXISTS { MATCH (sup:Tool)-[:EMITS]->(:OutputKey)-[:FEEDS_PARAM]->(req) WHERE sup.id IN $seed_ids AND sup.id <> cand.id }
                RETURN cand.id, req.name
            """,
            "q3_UNWIND": """
                UNWIND $seed_ids AS cid
                MATCH (cand:Tool {id: cid})-[:ACCEPTS]->(req:Param {required: true})
                WHERE NOT EXISTS { MATCH (sup:Tool)-[:EMITS]->(:OutputKey)-[:FEEDS_PARAM]->(req) WHERE sup.id IN $seed_ids AND sup.id <> cand.id }
                RETURN cand.id, req.name
            """,
        }
        qv = unit_vec(rng)
        params = {"qvec": qv, "qtext": "weather price", "seed_ids": ["tool_14", "tool_21", "tool_35"]}
        for name, stmt in tests.items():
            # warmup
            for _ in range(3):
                q(c, url, stmt, params)
            dts = []
            for _ in range(20):
                b, dt = q(c, url, stmt, params)
                dts.append(dt)
            exp, _ = q(c, url, "EXPLAIN " + stmt, params)
            print(f"{name}: p50={sorted(dts)[10]:.2f}ms mean={statistics.mean(dts):.2f}ms")
            # print plan summary if present
            if "plan" in exp:
                print("  PLAN:", json.dumps(exp["plan"])[:300])
    finally:
        c.close()
        proc.terminate()
        proc.wait(timeout=10)
        shutil.rmtree(WORK, ignore_errors=True)

if __name__ == "__main__":
    main()
