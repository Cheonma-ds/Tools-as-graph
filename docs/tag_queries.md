# TAG Relate Data Model & Cypher Query Pack

**Version:** `1.06`  
**AGY CLI Session ID:** `6ee48675-c2d8-4284-ae21-6239cbb385f4`

## Changelog
- `1.06` — Synced module references with Phase 5 extraction (`scripts/tag_planner.py`, shared by `scripts/eval_tag.py`, `scripts/tag_mcp_server.py`, and `scripts/tag_demo_app.py`) and documented portable fulltext-only fallback variants (`Q1*_FT`, `Q2_EXPAND_FT`).
- `1.05` — Updated Section 3 note #3 with Task 8 `N=500` query-conditioned `Q2`/`Q5` P95 latencies and documented `$limit` (`80`) candidate-pool parameterization in `Q1a`/`Q1b`.
- `1.04` — Synced `Q1b`, `Q2`, `Q4`, and `Q5` Cypher templates with Task 8 fixes in `scripts/eval_tag.py`: aligned `Q1b` (`tool_trace_ft` + `freq_alpha` without destructive seed `error_rate` multiplication), upgraded `Q2` and `Q5` to weighted `$seeds` (`UNWIND $seeds AS s`) with `sum(s.weight * per_seed_w)` consensus and `query_sim` conditioning (`k_bridges = 45`, `k_cold = 40`), and tightened `Q4` `healthier_alts` (`t.call_count >= 5`, `warn_err = 0.30`, `alt_sim_min = 0.92`, returning `alt.name`).
- `1.03` — Updated relative links to flattened `Tasks/task-6.md`.
- `1.02` — Aligned schema DDL, ontology contract, and `Q1`–`Q5` notes to **`Relate v1.6.0`** per [task-6.md](../Tasks/task-6.md) and user lock-in: added explicit `` `vector.quantization.type`: 'NONE' `` on `tool_vec` (avoiding `v1.6.0`'s `BINARY` default), updated Ontology Spec to `1.2.0` (requiring `"type": "<REL_TYPE>"` on relationships and `ontology.supported_version` capability key), added confidence/probability predicate pushdown inside `Q2` `SHORTEST 1`, and noted `v1.6.0` read-only `CALL` classification (`r`) and cached fulltext posting lists.
- `1.01` — Resolved pre-build audit issues ([pre_build_audit.md](../audits/pre_build_audit.md)): pinned `BAAI/bge-small-en-v1.5` (`384`-dim) and native `vector(..., 384, FLOAT32)` storage (`3.4x` faster scan); unified flat search text on `t.search_text` + `t.trace_text` (`2.1x` faster fulltext + param parity); split `Q1` into zero-trace `Q1a` (`FDR-Flat` / `Schema-Only TAG`), null-safe reliability-aware `Q1b` (`Trace-Enriched TAG`), and `Q1c` (`FDR-Trace`) with `{limit: $k_ft}` and query sanitization; rewrote `Q2`–`Q4` using `UNWIND` index seeks and explicit bidirectional 1–2 hop + within-episode `CO_OCCURS` expansion (`1.68–1.87 ms` P50 at 21.5k tools); redesigned `Q5` around `(:ParamKey)` + `(:Tool)-[:MENTIONS_PARAM_KEY]->(:ParamKey)` + `(:Domain)` via `CALL (seed) { UNION ALL }` (`4.64 ms` P50 at 21.5k tools) without zero-trace `OutputKey` dependency; calibrated `Q4` `$alt_sim_min` (`0.85`) for BGE-v1.5; expanded `Q6` with uncalled/dead-end and hot-chain queries.
- `1.0` — Finalized the dual-level Relate v1.5.0 schema (`OutputKey -[:FEEDS_PARAM]-> Param` + materialized `Tool -[:FEEDS]-> Tool` + `Domain` nodes), DDL/indexes/ontology setup, and concrete Cypher queries for Hybrid Seed Search, Scenarios A/B/C, Schema-Only Cold Start, and Graph Health Analytics.

---

## 1. Schema Design (`OutputKey`/`Param` + `ParamKey` + Tool Projections)

TAG uses a **dual-level + schema-hub graph** verified on `Relate v1.6.0` (schema/syntax validated in [task-6.md](../Tasks/task-6.md); `14,730` `graphsyn` and `21,468` `looptool_23k` scale profiled across `v1.5.0`/`v1.6.0`):

1. **Tool flat & trace text + `FLOAT32` vector storage:**
   - Each `(:Tool)` stores `embedding: vector($vec, 384, FLOAT32)` from `BAAI/bge-small-en-v1.5` over `search_text` (`name + description + category + param names/descriptions`). Explicitly constructing `vector(..., 384, FLOAT32)` prevents `v1.6.0`'s untyped `FLOAT16` default and preserves `3.4x` faster scan + `~200 MB` lower server RSS vs. `LIST<FLOAT>` (`v1.6.0` `.rl` bundles shrink further to `33.62 MB` at `14.7k` and `48.9 MB` at `21.5k`).
   - `t.trace_text` stores train-mined co-occurrence phrases strictly for `FDR-Trace` (`Q1c`).
2. **Parameter-level layer (`OutputKey -[:FEEDS_PARAM]-> Param`) + Schema Hubs (`Domain`, `ParamKey`):**
   - `(:Tool)-[:EMITS]->(:OutputKey)` and `(:Tool)-[:ACCEPTS]->(:Param)` are connected by `(:OutputKey)-[:FEEDS_PARAM {match_kind, count, mean_idf, key_sim, confidence}]->(:Param)` for `NOT EXISTS` missing-producer detection (`Q3`).
   - `(:Domain {id, kind})` groups shared `category`, `_for_<api>`, `.`, or `/` prefixes (`kind` in `'category'`, `'api_prefix'`, `'namespace'`).
   - `(:ParamKey {id, leaf_key, df, is_generic})` hubs connect `(:Param)-[:HAS_KEY]->(:ParamKey)` and `(:Tool)-[:MENTIONS_PARAM_KEY]->(:ParamKey)` (where non-generic `ParamKey` with `df <= 50` appears in `Tool.name`/`description`). This enables `Schema-Only TAG` (`Q5`) to work on namespace-free, `outputSchema`-free catalogs (`graphsyn.jsonl`) in linear edge count without trace-mined `OutputKey`s.
3. **Tool-level projections (`FEEDS`, `FOLLOWED_BY`, `CO_OCCURS`):**
   - `(:Tool)-[:FEEDS {from_key, to_param, match_kind, count, confidence}]->(:Tool)` materializes the strongest `FEEDS_PARAM` edge per `(producer, consumer)` pair.
   - `(:Tool)-[:FOLLOWED_BY {count, cond_prob, error_recovery, avg_gap_ms}]->(:Tool)` captures directed transitions mined **strictly within user-turn episodes** (never across user-turn topic boundaries, avoiding a `24x` cross-topic edge blowup in `looptool_23k`).
   - `(:Tool)-[:CO_OCCURS {count, cond_prob}]->(:Tool)` captures undirected same-episode / same-round co-invocation (distinct from directed `FEEDS` / `FOLLOWED_BY` so `Q4` DAG ordering never confuses parallel co-occurrence with sequential dependency).

---

## 2. Store DDL: Constraints, Indexes, and Relate Ontology

Run once at ingestion (`ingest_mcp_graph.py`) after loading nodes and edges (create `UNIQUE` constraints *before* edge `UNWIND` batches so edge `MATCH`es use index seeks):

```cypher
-- Uniqueness constraints (back fast UNWIND index seeks by id)
CREATE CONSTRAINT tool_id_uniq IF NOT EXISTS FOR (t:Tool) REQUIRE t.id IS UNIQUE;
CREATE CONSTRAINT param_id_uniq IF NOT EXISTS FOR (p:Param) REQUIRE p.id IS UNIQUE;
CREATE CONSTRAINT outkey_id_uniq IF NOT EXISTS FOR (k:OutputKey) REQUIRE k.id IS UNIQUE;
CREATE CONSTRAINT domain_id_uniq IF NOT EXISTS FOR (d:Domain) REQUIRE d.id IS UNIQUE;
CREATE CONSTRAINT paramkey_id_uniq IF NOT EXISTS FOR (pk:ParamKey) REQUIRE pk.id IS UNIQUE;

-- Secondary property indexes for filtering and cold-start matching
CREATE INDEX tool_name_idx IF NOT EXISTS FOR (t:Tool) ON (t.name);
CREATE INDEX param_leaf_idx IF NOT EXISTS FOR (p:Param) ON (p.leaf_key);
CREATE INDEX outkey_leaf_idx IF NOT EXISTS FOR (k:OutputKey) ON (k.leaf_key);

-- Exact top-k scan vector index (384-dim BAAI/bge-small-en-v1.5 stored as FLOAT32 vector; explicit 'NONE' avoids v1.6.0 BINARY default)
CREATE VECTOR INDEX tool_vec IF NOT EXISTS
FOR (t:Tool) ON (t.embedding)
OPTIONS {indexConfig: {`vector.dimensions`: 384, `vector.similarity_function`: 'cosine', `vector.quantization.type`: 'NONE'}};

-- Single-property fulltext indexes (covers name + description + category + param names/descriptions)
CREATE FULLTEXT INDEX tool_ft IF NOT EXISTS
FOR (t:Tool) ON EACH [t.search_text];

CREATE FULLTEXT INDEX tool_trace_ft IF NOT EXISTS
FOR (t:Tool) ON EACH [t.search_text, t.trace_text];

CREATE FULLTEXT INDEX param_ft IF NOT EXISTS
FOR (p:Param) ON EACH [p.name, p.description];
```

### Relate Ontology Registration (`RELATE_PREVIEW=ontology`, Spec `1.2.0`)

Registering the graph ontology in `system_ontologies` lets MCP agents run `CALL db.ontology.get()` before writing ad-hoc Cypher:

```cypher
-- Run with RELATE_PREVIEW=ontology (or `relate serve --preview ontology`)
CALL db.ontology.set($ontology_spec);
```

Where `$ontology_spec` uses schema `https://neo4j.com/docs/ontology-graph-spec/1.2.0/schema.json` (in `v1.6.0`, every entry under `"relationships"` **must** include `"type": "<REL_TYPE>"`; `1.1.0` docs re-stamp to `1.2.0` on `get`), documenting `Tool`, `Param`, `ParamKey`, `OutputKey`, `Domain`, and relationships `ACCEPTS`, `HAS_KEY`, `MENTIONS_PARAM_KEY`, `EMITS`, `IN_DOMAIN`, `FEEDS_PARAM`, `FEEDS`, `FOLLOWED_BY`, `CO_OCCURS` (verified `ontology.supported_version = "1.2.0"` on `Relate v1.6.0`).

---

## 3. Core TAG Query Pack (Verified against `Relate v1.6.0`)

> **Relate `v1.6.0` scoring, read-only & fulltext sanitization notes:**
> 1. `vector.similarity.cosine` and `db.index.vector.queryNodes` return rebounded cosine similarity in `[0, 1]` (`1.0` = identical, `0.5` = orthogonal). Because `BAAI/bge-small-en-v1.5` concentrates raw cosine similarities in `[0.6, 1.0]`, Relate's rebounded similarity sits mostly in `[0.80, 1.0]`. Exact `'NONE'` scan at `21,468` tools (`384`-dim `FLOAT32`) measures `12.99 ms` P50 / `13.78 ms` P95 (`Q1a-vec`), and `~13.48–14.85 ms` for `Q1-hybrid` (`v1.6.0` cached posting lists).
> 2. `db.index.fulltext.queryNodes` throws a Lucene `42N06` syntax error on unescaped grouping/operator punctuation (`(`, `)`, `[`, `]`, `:`, `*`, etc.) or empty strings `""`, and returns unbounded rows unless `{limit: $k_ft}` is passed. Every caller **must** sanitize `$safe_query_text = " ".join(re.findall(r"[A-Za-z0-9_]+", raw_query))` and route empty `$safe_query_text` to the vector-only branch (`Q1a-vec` / `Q1b-vec`).
> 3. **Read-only & `UNWIND` performance rule:** In `Relate v1.6.0`, read-only `CALL { ... }` and `CALL (seed) { ... }` subqueries classify as `r` (usable directly on `--read-only` / MCP `read_cypher`). `WHERE n.id IN $ids` and `*1..2` variable-length expansion trigger full scans (`119–168 ms`); all `Q2`–`Q5` queries below use `UNWIND $seeds AS s` / `UNWIND $selected_ids AS tid` index seeks and explicit 1–2 hop `CALL (seed) { UNION ALL }` blocks (Task 8 `N=500` warm P95 at `21,468` tools: `4.98 ms` `Q2`, `3.66 ms` `Q3`, `5.97 ms` `Q4`, `20.23 ms` `Q5` on exact `'NONE'` `.rl` stores). *(In shared `scripts/tag_planner.py`, `Q1a`/`Q1b` pass `$limit = 80` to fetch an `80`-tool candidate pool before `m_seeds = 8` slicing and score-aware fusion; when no query embedding is available on a judge machine, `Q1A_FT`/`Q1B_FT`/`Q1C_FT` and `Q2_EXPAND_FT` execute sanitized fulltext + graph traversal fallback.)*

### Q1 — Seed Search (Strict Separation of Zero-Trace vs. Trace-Aware Modes)

#### Q1a-vec — Zero-Trace Vector Seed Search (`FDR-Flat` & `Schema-Only TAG` Hot Path, `<12 ms` P95 at `21.5k`)

```cypher
CALL db.index.vector.queryNodes('tool_vec', $k_vec, $query_vec) YIELD node AS t, score
RETURN t.id AS tool_id, t.name AS name, score AS seed_score
ORDER BY seed_score DESC
LIMIT $m_seeds;
```

#### Q1a-hybrid — Zero-Trace Hybrid Seed Search (`FDR-Flat` & `Schema-Only TAG` Lexical+Vector, zero `error_rate` leakage)

```cypher
CALL {
  CALL db.index.vector.queryNodes('tool_vec', $k_vec, $query_vec) YIELD node, score
  RETURN node AS t, score * $w_vec AS part_score
  UNION ALL
  CALL db.index.fulltext.queryNodes('tool_ft', $safe_query_text, {limit: $k_ft}) YIELD node, score
  RETURN node AS t, (score / (1.0 + score)) * $w_ft AS part_score
}
WITH t, sum(part_score) AS seed_score
ORDER BY seed_score DESC
LIMIT $m_seeds
RETURN t.id AS tool_id, t.name AS name, seed_score;
```

#### Q1b — Trace-Aligned Seed Search (`Trace-Enriched TAG` only, matches `Q1c` top-80 seeds)

*(Swap `Q1b-vec` by omitting the `tool_trace_ft` branch in `<20 ms` hot-path mode; reliability is handled post-discovery via gentle tie-breaking and `Q4`.)*

```cypher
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
LIMIT $m_seeds
RETURN t.id AS tool_id, t.name AS name, t.error_rate AS error_rate, t.call_count AS call_count, seed_score;
```

#### Q1c — `FDR-Trace` (Steelman Trace-Enriched Flat Baseline, zero graph traversal)

Uses `tool_trace_ft` (`search_text + trace_text`) and boosts by train `log(1 + call_count)`:

```cypher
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
LIMIT $k_out
RETURN t.id AS tool_id, t.name AS name, fdr_trace_score;
```

### Q2 — Scenario A: Weighted Consensus & Query-Conditioned Bridge Expansion (`UNWIND` + Explicit Hops)

Starting from rank-weighted top-$m$ seeds `$seeds` (`{id, weight}`), expands **upstream** 1–2 hops (`FEEDS|FOLLOWED_BY`), **downstream** 1 hop (`FEEDS|FOLLOWED_BY`, covering the ~30% of multi-hop episodes where the prompt matches the first tool best), and 1-hop parallel **co-occurrence** (`CO_OCCURS`) via `UNWIND $seeds AS s` + `CALL (seed) { UNION ALL }`, deduplicating per `(seed, cand)` before summing weighted multi-seed support and conditioning on `vector.similarity.cosine(cand.embedding, $query_vec)` (`~3.5–4.7 ms` P50/P95 at `k_bridges = 45`):

```cypher
UNWIND $seeds AS s
MATCH (seed:Tool {id: s.id})
CALL (seed) {
  -- 1-hop upstream producer
  MATCH (prod:Tool)-[r:FEEDS|FOLLOWED_BY]->(seed)
  WHERE prod.id <> seed.id
    AND coalesce(prod.error_rate, 0.0) <= $max_error_rate
    AND ((type(r) = 'FEEDS' AND r.confidence >= $min_feeds_conf)
      OR (type(r) = 'FOLLOWED_BY' AND r.cond_prob >= $min_follow_prob))
  RETURN prod AS cand,
         CASE WHEN type(r) = 'FEEDS' THEN r.confidence ELSE r.cond_prob * 0.75 END AS w
  UNION ALL
  -- 2-hop upstream producer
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
  -- 1-hop downstream consumer / next step
  MATCH (seed)-[r:FEEDS|FOLLOWED_BY]->(nxt:Tool)
  WHERE nxt.id <> seed.id
    AND coalesce(nxt.error_rate, 0.0) <= $max_error_rate
    AND ((type(r) = 'FEEDS' AND r.confidence >= $min_feeds_conf)
      OR (type(r) = 'FOLLOWED_BY' AND r.cond_prob >= $min_follow_prob))
  RETURN nxt AS cand,
         0.85 * (CASE WHEN type(r) = 'FEEDS' THEN r.confidence ELSE r.cond_prob * 0.75 END) AS w
  UNION ALL
  -- 1-hop parallel co-occurrence peer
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
       cand.call_count AS call_count, bridge_score, raw_bridge_score, seed_support, query_sim;
```

For pairwise chain completion between two selected anchor tools `$src_id` and `$dst_id` (`v1.6.0` search-time relationship predicate pushdown):

```cypher
MATCH p = SHORTEST 1 (src:Tool {id: $src_id})-[r:FEEDS|FOLLOWED_BY WHERE
  (type(r) = 'FEEDS' AND r.confidence >= $min_feeds_conf)
  OR (type(r) = 'FOLLOWED_BY' AND r.cond_prob >= $min_follow_prob)
]->+(dst:Tool {id: $dst_id})
RETURN [n IN nodes(p) | n.id] AS chain_ids,
       [r IN relationships(p) | {type: type(r), conf: coalesce(r.confidence, r.cond_prob)}] AS steps;
```

### Q3 — Scenario B: Unsatisfied Required-Parameter Gap Detection & Producer Resolution

Uses `UNWIND $selected_ids` + `NOT EXISTS { ... }` over `(:Tool)-[:ACCEPTS]->(:Param {required: true})` and `(:OutputKey)-[:FEEDS_PARAM]->(:Param)` (`1.79 ms` P50 / `2.08 ms` P95 at `21,468` tools):

```cypher
UNWIND $selected_ids AS cid
MATCH (cand:Tool {id: cid})-[:ACCEPTS]->(req:Param {required: true})
WHERE NOT EXISTS {
  MATCH (sup:Tool)-[:EMITS]->(:OutputKey)-[:FEEDS_PARAM]->(req)
  WHERE sup.id IN $selected_ids AND sup.id <> cand.id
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
       }) WHERE x.producer_id IS NOT NULL][0..5] AS candidate_producers;
```

### Q4 — Scenario C: Induced Subgraph, Parallel-Batch Partitioning & Failure Alternatives

Computes each selected tool's in-degree inside the induced directed `[:FEEDS]` subgraph via `COUNT { ... }` (`in_deg = 0` forms **Batch 0**, executable in parallel; `CO_OCCURS` edges are intentionally excluded from `in_deg` / `out_edges` so co-occurring tools remain parallel) and surfaces healthier domain alternatives as structured metadata whenever `t.call_count >= 5` and `t.error_rate >= $warn_err` (`$warn_err = 0.30`, `$alt_sim_min = 0.92` calibrated for `bge-small-en-v1.5`, with rank-replacement gated strictly on functional near-duplicates):

```cypher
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
ORDER BY in_deg ASC, coalesce(t.error_rate, 0.0) ASC;
```

*(Multi-stage topological batches `batch_1`, `batch_2`, ... and `FEEDS_PARAM` code-mode data bindings are derived deterministically from `out_edges` + `Q3` in `<0.1 ms`.)*

### Q5 — Schema-Only / Cold-Start TAG (Zero-Trace Regime)

Works on **both** `category`-annotated catalogs (`looptool_23k`) and `category`-free / `outputSchema`-free catalogs (`graphsyn`) without requiring any trace-mined `OutputKey`s (omitting the `OutputKey -> FEEDS_PARAM` branch when catalogs declare `0%` `outputSchema`):

```cypher
UNWIND $seeds AS s
MATCH (seed:Tool {id: s.id})
CALL (seed) {
  -- 1. Domain/prefix peers (high coverage on looptool_23k)
  MATCH (seed)-[:IN_DOMAIN]->(d:Domain)<-[:IN_DOMAIN]-(peer:Tool)
  WHERE peer.id <> seed.id
  RETURN peer, 1.0 AS struct_w, 'domain:' + d.id AS reason
  UNION ALL
  -- 2. Peer name/description mentions seed's non-generic required ParamKey
  MATCH (seed)-[:ACCEPTS]->(:Param {required: true})-[:HAS_KEY]->(pk:ParamKey)<-[:MENTIONS_PARAM_KEY]-(peer:Tool)
  WHERE peer.id <> seed.id AND NOT pk.is_generic AND pk.df <= $max_param_df
  RETURN peer, 0.8 / log(1.0 + pk.df) AS struct_w, 'mentions:' + pk.id AS reason
  UNION ALL
  -- 3. Shared rare non-generic ParamKey hub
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
       raw_struct_score, max_sw, seed_support, query_sim, reasons;
```

*(Note: When servers declare explicit `outputSchema`, a 4th `UNION ALL` branch matching `(peer)-[:EMITS]->(:OutputKey)-[fp:FEEDS_PARAM {match_kind: 'schema_match'}]->(:Param)<-[:ACCEPTS]-(seed)` can be included; both `graphsyn` and `looptool_23k` have `0%` declared `outputSchema`, so `Q5_SCHEMA_ONLY` in `scripts/tag_planner.py` (used by `scripts/eval_tag.py`) omits it to prevent trace-inferred `OutputKey` leakage.)*

### Q6 — Graph Health & Author Analytics

Diagnostics for tool authors (covering uncalled tools, dead-end chains, high-error bottlenecks, and hot recurring subgraphs):

```cypher
-- 1. High-error bottlenecks blocking downstream consumers
MATCH (t:Tool)-[f:FEEDS]->(dst:Tool)
WHERE t.call_count >= 5 AND t.error_rate >= 0.30
RETURN t.id AS tool_id, t.error_rate AS error_rate, t.call_count AS calls, count(DISTINCT dst) AS blocked_consumers
ORDER BY blocked_consumers DESC, error_rate DESC
LIMIT 25;

-- 2. Uncalled tools & isolated dead-ends
MATCH (t:Tool)
WHERE coalesce(t.call_count, 0) = 0
RETURN t.id AS uncalled_tool_id,
       t.name AS name,
       NOT EXISTS { (t)-[:FEEDS|FOLLOWED_BY|CO_OCCURS]-() } AS isolated_dead_end
LIMIT 25;

-- 3. Recurring hot tool chains (candidates for caching / code-mode fusion)
MATCH (a:Tool)-[r:FEEDS|FOLLOWED_BY]->(b:Tool)
WHERE r.count >= 3
RETURN a.id AS src, b.id AS dst, type(r) AS rel_type, r.count AS support, coalesce(r.confidence, r.cond_prob) AS strength
ORDER BY r.count DESC
LIMIT 25;

-- 4. Engine statistics snapshot
CALL db.stats.retrieve('GRAPH COUNTS');
```
