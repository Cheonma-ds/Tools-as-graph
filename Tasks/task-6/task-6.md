# Task 6: Relate `v1.5.0` → `v1.6.0` Upgrade & Implementation Impact Audit

**Version:** `1.0`  
**AGY CLI Session ID:** `895474ac-5048-4b3c-b74c-aaf55fcf1b80`  
**Status:** `DONE`

## Changelog
- `1.0` — Upgraded `/home/pranay/.local/bin/relate` from `v1.5.0` to `v1.6.0`, audited the `v1.6.0` release notes and full `CHANGELOG.md` against `plan.md`, `docs/`, `audits/`, and `scripts/`, ran live `v1.6.0` verification and `14.7k`/`21.5k` benchmarks, and documented all engineering findings for Phases 2–5.

---

## 1. What the Task Was & Why

All Phase 1 verification and design docs ([plan.md](../../plan.md) `v1.05`, [docs/tag_queries.md](../../docs/tag_queries.md) `v1.01`, [audits/relate_surface_verification.md](../../audits/relate_surface_verification.md), [audits/pre_build_audit.md](../../audits/pre_build_audit.md), and [scripts/smoke_test_relate.py](../../scripts/smoke_test_relate.py)) were originally validated against **`Relate v1.5.0`**. Before starting Phase 2–5 implementation (`ingest_mcp_graph.py`, `eval_tag.py`, `tag_mcp_server.py`), this task:

1. Upgraded the installed Relate binary and agent skill bundles from **`v1.5.0` to `v1.6.0`** (2026-12-07 release).
2. Read the complete `v1.6.0` release notes ([relate-1.6.0-release-notes.md](../../relate-1.6.0-release-notes.md)) and upstream `CHANGELOG.md`.
3. Tested TAG's schema DDL, ontology contract, `Q1`–`Q6` Cypher query pack, MCP `stdio`/`read_cypher` surface, `--classify`, fulltext behavior, and `14,730`/`21,468`-tool scale latency/recall/memory directly against the live `Relate v1.6.0` binary in ephemeral `/tmp` stores (leaving repository source/audit files unmodified) so coding agents know exact `v1.6.0` behavior up front.

---

## 2. Files Read & References Checked

- **[idea_proposal.md](../../idea_proposal.md)** & **[plan.md](../../plan.md)** (`v1.05`): Product scope, `.rl`/directory architecture, `Q1`–`Q6` runtime plan, `<20 ms` P95 target, and Phase 2–5 build plan.
- **[Tasks/task-1](../task-1/task-1.md)** through **[Tasks/task-5](../task-5/task-5.md)**: Prior dataset, `FEEDS` precision, schema/eval protocol, Relate surface, and pre-build audit decisions.
- **[docs/tag_queries.md](../../docs/tag_queries.md)** (`v1.01`) & **[docs/eval_protocol.md](../../docs/eval_protocol.md)** (`v1.01`): Authoritative DDL, ontology registration, `Q1a`/`Q1b`/`Q1c`/`Q2`–`Q6` Cypher queries, and baseline parity rules.
- **[audits/relate_surface_verification.md](../../audits/relate_surface_verification.md)**, **[audits/pre_build_audit.md](../../audits/pre_build_audit.md)**, & **[audits/relate_scale_benchmark.json](../../audits/relate_scale_benchmark.json)**: `v1.5.0` surface behavior and baseline `14.7k`/`21.5k` measurements.
- **[scripts/smoke_test_relate.py](../../scripts/smoke_test_relate.py)**, **[scripts/bench_relate_scale.py](../../scripts/bench_relate_scale.py)**, & **[scripts/profile_relate_queries.py](../../scripts/profile_relate_queries.py)**: Existing Relate integration and scale-benchmark scripts.
- **[relate-1.6.0-release-notes.md](../../relate-1.6.0-release-notes.md)** & upstream `CHANGELOG.md` (`[1.6.0] — 2026-12-07`): Complete engine, Cypher, CLI, server, and storage change list.

---

## 3. Verification Executed

1. **Binary & skill upgrade:** Ran `relate upgrade` (`1.5.0 -> 1.6.0` at `/home/pranay/.local/bin/relate`, verified `relate --version` outputs `Relate v1.6.0`) and refreshed installed `relate` skills across 7 agent directories.
2. **Surface & Cypher compatibility checks (live `Relate v1.6.0` HTTP Query API v2 & `--mcp stdio`):**
   - Tested `CALL db.ontology.set($doc)` with [smoke_test_relate.py](../../scripts/smoke_test_relate.py)'s `v1.5.0` payload vs. explicit `"type"`, plus `db.ontology.get('json')`, `db.ontology.apply()`, and `CALL dbms.listCapabilities()`.
   - Executed `Q1a-vec`, `Q1a-hybrid`, `Q1b`, `Q1c`, `Q2` (`UNWIND` + `SHORTEST 1` + relationship-filtered `SHORTEST 1`), `Q3`, `Q4`, `Q5`, `Q6`, escaped/unescaped/empty fulltext queries, and `PROFILE CALL db.index.vector.queryNodes(...)`.
   - Tested `relate serve --mcp stdio` `read_cypher` with `CALL { ... UNION ALL ... }` (`Q1a_hybrid`) and `UNWIND ... CALL (seed) { ... }` (`Q5`), `relate query --classify --json`, and pre-verb `-d` flag placement.
3. **Full-scale benchmarks (`14,730` and `21,468` tools, `384`-dim `FLOAT32`, `40` warm runs each):**
   - Measured `.rl` size, `relate serve` RSS, P50/P95 latencies (`Q1`–`Q5`), and `Recall@20` vs. exact cosine under default `BINARY` quantization (`ef=24` default and `ef=100`) and `vector.quantization.type: 'NONE'` (`1.000` exact recall), plus realistic `Q5` degree (`df=35 <= 50`).

---

## 4. Findings for Implementation

### 4.1 Ontology Validation, Spec Version (`1.2.0`), and Capability Key Naming
- **Relationship `"type"` field is now strictly required:** `db.ontology.set` uses `ontology-graph-spec` `0.14.3` (`ADR-0744 §4`). Omitting `"type"` inside entries of `"relationships"`—which worked in `v1.5.0` and is currently how [smoke_test_relate.py](../../scripts/smoke_test_relate.py#L285-L292) is written—now fails with `HTTP 400: semantic error: The ontology document failed validation. [decode] invalid JSON document: missing field 'type'`. Every relationship object in `db.ontology.set` payloads must explicitly specify `"type": "<REL_TYPE>"`.
- **`1.1.0` documents re-stamp to `1.2.0`:** `db.ontology.set` still accepts `1.0.0` and `1.1.0` schema URIs, re-stamps the stored document to `https://neo4j.com/docs/ontology-graph-spec/1.2.0/schema.json`, and returns `1.2.0` on `db.ontology.get('json')`. Any code asserting the `1.1.0` schema URI string on `get` will see `1.2.0`.
- **Capability key renamed:** `CALL dbms.listCapabilities()` renamed `ontology.supported.version` (cited in [docs/tag_queries.md](../../docs/tag_queries.md#L72)) to **`ontology.supported_version`** (value `"1.2.0"`). Querying `ontology.supported.version` returns `[]`.
- **`db.ontology.apply()` behavior:** `apply()` now handles property-less endpoint nodes and returns structured `{element, property, kind, message}` objects in `skipped`, but still requires `"labels": {"identifier": "<Label>"}` on node definitions (`ProcedureError: Ontology node '<Label>' has no identifying label` otherwise). Explicit `CREATE CONSTRAINT` DDL remains valid alongside `db.ontology.set`.

### 4.2 Vector Index Default (`BINARY` RaBitQ) vs. Exact Scan (`NONE`) & Packed Matrix Removal
- **DDL default changed to approximate `BINARY` RaBitQ (`ADR-0780`, `ADR-0801`):** `CREATE VECTOR INDEX` without an explicit `vector.quantization.type` (as currently written in [docs/tag_queries.md](../../docs/tag_queries.md#L48-L50)) defaults to `BINARY`, which `v1.6.0` routes through the RaBitQ binary companion (`VectorScanCompanion: 1` confirmed under `PROFILE CALL db.index.vector.queryNodes`). It computes exact scores over a rerank window of `vector.default_search_expansion_factor * limit` candidates (`expansion_factor` floored at `24`, capped at `1000`), so returned node IDs are **approximate**.
- **Packed `f32` matrix deleted (`ADR-0786`):** `v1.6.0` removed the secondary packed `f32` vector matrix. Setting `vector.quantization.type: 'NONE'` (or `SCALAR`, or `RELATE_VECTOR_COMPANION=off`) preserves `1.000` exact recall via the `Value` scan at roughly `1.3x–1.4x` the latency of `v1.5.0`'s deleted matrix.
- **Measured `21,468`-tool (`384`-dim `FLOAT32`, `k_vec=20`) behavior:**
  - **Default `BINARY` (`ef=24`):** `Q1a_vec_k20` ran **`2.84 ms` P50 / `3.08 ms` P95** (`2.61 / 2.78 ms` at `14.7k`). On synthetic `384`-dim vectors, `Recall@20` vs. exact cosine measured `0.84` mean (`0.65` min) on clustered synthetic vectors and `0.84` mean (`0.70` min) on random unit vectors (`0.89` mean / `0.70` min at `14.7k`).
  - **`BINARY` (`ef=100`):** `Q1a_vec_k20` ran **`5.16 ms` P50 / `5.51 ms` P95**, with synthetic `Recall@20` rising to `0.9725` mean (`0.90` min).
  - **Exact `NONE`:** `Recall@20` remained **`1.000`**; `Q1a_vec_k20` ran **`12.99 ms` P50 / `13.78 ms` P95** (compared with `10.17 / 10.76 ms` in `v1.5.0` [relate_scale_benchmark.json](../../audits/relate_scale_benchmark.json) and `10.54 / 11.84 ms` in [pre_build_audit.md](../../audits/pre_build_audit.md#L75)). Combined `Q1a_vec + Q2 + Q3 + Q4` P95 sum under `NONE` is `~20.47 ms` (`13.78 + 2.39 + 2.18 + 2.12`) right around the `<20 ms` P95 target in [plan.md](../../plan.md#L197) §7.
- **Implementation rule:** Explicitly lock `indexConfig` across all baselines (`FDR-Flat`, `FDR-Trace`, `TAG`) and test real `BAAI/bge-small-en-v1.5` embeddings (`graphsyn`/`looptool_23k`) against exact cosine in Phase 2/3 before choosing between `NONE` and `BINARY` (with a calibrated `expansion_factor`).

### 4.3 Vector Storage Format, `FLOAT16` Default, Bundle Size, and Server RSS
- **Packed buffer & Parquet encoding (`ADR-0735`, `ADR-0818`):** Vectors now persist as packed base64 buffers in WAL/JSON snapshots and Arrow `FixedSizeList` columns in Parquet checkpoints.
- **Explicit `FLOAT32` preserved (`ADR-0736`, `ADR-0772`):** Vectors constructed without a coordinate type now default to 2-byte `FLOAT16`; explicit `vector(r.embedding, 384, FLOAT32)` (used in [docs/tag_queries.md](../../docs/tag_queries.md)) stays `FLOAT32` without narrowing. `FLOAT16` (`vector(..., 384, FLOAT16)`) is also available if half-precision storage is ever evaluated later.
- **Measured memory & bundle reduction (`384`-dim `FLOAT32`):**
  - `14,730` tools: `.rl` size dropped from `85.39 MB` (`v1.5.0`) to **`33.62 MB`**; `relate serve` RSS dropped from `388.2 MB` to **`232.6 MB`**.
  - `21,468` tools: `.rl` size dropped from `124.34 MB` (`v1.5.0`) to **`48.9 MB`**; `relate serve` RSS dropped from `562.2 MB` to **`293.8–296.3 MB`**.
- **Forward-only store manifest (`v9/v10`):** Existing `v1.5.0` stores upgrade on open/checkpoint, and `.rl` / directory stores checkpointed on `v1.6.0` cannot be opened by `v1.5.0`.

### 4.4 Fulltext Index Caching, Posting-List Execution & Query Syntax (`tool_ft`, `tool_trace_ft`)
- **Cached inverted corpus + posting lists (`ADR-0781`):** Fulltext `SEARCH` and `db.index.fulltext.queryNodes` now cache the inverted corpus across statements (invalidated selectively by relevant writes) and traverse posting lists instead of rescanning every document.
- **Measured `Q1-hybrid` & `Q1c` (`FDR-Trace`) latency (`tool_vec` + single-prop `tool_ft` / `tool_trace_ft`):**
  - `14,730` tools (`BINARY`): `Q1a_hybrid_k20` **`2.94 ms` P50 / `3.55 ms` P95**; `Q1c_trace_hybrid_k20` **`3.06 ms` P50 / `3.59 ms` P95**.
  - `21,468` tools (`BINARY`): `Q1a_hybrid_k20` **`3.27 ms` P50 / `3.66 ms` P95**; `Q1c_trace_hybrid_k20` **`3.43 ms` P50 / `4.09 ms` P95**.
  - `21,468` tools (`NONE`): `Q1a_hybrid_k20` **`13.48 ms` P50 / `14.47 ms` P95**; `Q1c_trace_hybrid_k20` **`13.97 ms` P50 / `14.85 ms` P95** (vs. `142.58 / 152.22 ms` and `148.59 / 158.46 ms` for 3-prop hybrid in `v1.5.0` [relate_scale_benchmark.json](../../audits/relate_scale_benchmark.json)).
- **Lucene escaping & empty-string rule (`ADR-0805`):** Fulltext queries now support exact phrase terms (`"multi word"`) and backslash escaping (`\/`, `\:`, `\(`, verified live with `r"foo\/bar\:baz"`). However, empty strings (`""`) and unescaped parentheses (`foo:bar (test)`) still throw `42N06` syntax errors, so `$safe_query_text` regex sanitization and empty-string fallback to `Q1*-vec` in [docs/tag_queries.md](../../docs/tag_queries.md#L80) remain mandatory.

### 4.5 `CALL { ... }` Read Classification (`r`) & MCP Server Behavior
- **Subqueries classify as `r` (`ADR-0820`):** Read-only `CALL { ... }` and `CALL (seed) { ... }` subqueries are now classified as read-only (`r`) rather than `rw`.
- **Verified MCP `read_cypher` support:** `relate serve --mcp stdio` (`read_cypher`) now executes `Q1a_hybrid` (`CALL { ... UNION ALL ... }`) and `Q5` (`UNWIND ... CALL (seed) { ... }`) without write-mode rejection, and `relate query --classify` returns `"queryType": "r"`.
- **Plan notifications observed on `Q1`:** Queries using `CALL { ... }` without a scope clause emit `01N00` deprecation notifications (avoidable with `CALL () { ... }`), and `db.index.vector.queryNodes` / `db.index.fulltext.queryNodes` emit `01N01` deprecation notifications recommending `SEARCH` (both procedures continue to execute normally and use the `v1.6.0` vector companion and cached fulltext corpus).
- **`write_cypher` row returns (`ADR-0819`):** MCP `write_cypher` now returns result rows alongside `stats` when a query concludes with `RETURN`.

### 4.6 `Q2`–`Q5` Traversal, `SHORTEST 1` Predicates, and Runtime Mechanics
- **`Q2`–`Q5` compatibility & scale timings:** All `UNWIND`-rewritten queries in [docs/tag_queries.md](../../docs/tag_queries.md) ran cleanly on `v1.6.0`. At `21,468` tools (`BINARY` / `NONE`), `Q2_unwind` ran **`1.86–2.15 ms` P50 (`2.13–2.39 ms` P95)**, `Q3_unwind` ran **`1.67–1.77 ms` P50 (`1.94–2.18 ms` P95)**, `Q4_unwind` ran **`1.78–1.84 ms` P50 (`2.12–2.27 ms` P95)**, and `Q5_unwind` with `df=35` `ParamKey` hubs (`df <= 50`) ran **`7.03 ms` P50 / `8.18 ms` P95** (over-dense `~826`-peer synthetic keys rose to `50.74 ms` P50, confirming the `df <= 50` filter in `Q5` is load-bearing).
- **`SHORTEST 1` predicate pushdown (`ADR-0776`, `ADR-0757`):** `MATCH p = SHORTEST 1 (src:Tool {id: $src_id})-[r:FEEDS|FOLLOWED_BY WHERE ...]->+(dst:Tool {id: $dst_id})` executes cleanly via `[kernel shortest-route]` instead of failing back to the exhaustive walker, and hub-heavy shortest-path cancels return in `~1 ms`. `Q2`'s pairwise `SHORTEST 1` query ([docs/tag_queries.md](../../docs/tag_queries.md#L203)) can therefore filter by `FEEDS.confidence` and `FOLLOWED_BY.cond_prob`.
- **Execution & concurrency details:** `AND`/`OR` short-circuits (`ADR-0761`), maps with `<=16` keys use compact sorted vectors (`UNWIND` batch ingestion), `reduce()` list appends run in linear time, and `fork()` after parallel store loads no longer hangs Python `multiprocessing` `connect` calls.

### 4.7 CLI Flag Ordering, `--classify`, and HTTP Request / Access-Mode Strictness
- **Post-verb flag placement enforced:** Placing `-d`/`--database`, `--read-only`, or `-c` before lifecycle verbs (`serve`, `info`, `import`, `pull`, `push`, `run`) now strictly exits `2` (verified `relate -d ... info` exits `2` with `info takes --database after the verb, not before it`). All scripts and CLI invocations must keep `-d`/`--database` and `--read-only` after the verb.
- **`relate query --classify` (`ADR-0773`):** Plans statements as sent with bound parameters and outputs `queryType` (`r`/`rw`/`w`/`s`), plan tree, and notifications without executing (verified: `PROFILE CREATE (n:Tool {id: 'x'}) RETURN n` reports `"queryType": "rw"` with zero writes).
- **HTTP content types & read-only enforcement:** Standard `application/json` payloads to `POST /db/neo4j/query/v2` behave as before; `application/vnd.neo4j.query` typed payloads now validate `Integer`/`Float`/`Point`/`Vector` wire tags strictly (`HTTP 400` on mismatch). Writes inside explicit transactions on read-only stores fail immediately at the statement (`WriteOnReadOnlyAccessDatabase`) instead of at `COMMIT`.

### 4.8 `v1.6.0` Changes Outside TAG's Active Stack
- Android Java AAR (`ai.relatedb:relate-android`), JS/WASM/Go/Java/Swift/.NET client updates, `relate-db` Python binding methods (absent from this environment per [plan.md](../../plan.md) §0.3), `relate pull`/`push` Neo4j dialect changes, markdown vault frontmatter enforcement, and temporal/regex/string-slicing changes do not intersect TAG's HTTP/MCP CLI stack or graph schema.

---

## 5. Summary Table: Measured `v1.5.0` vs. `v1.6.0` Numbers

| Metric (`384`-dim `FLOAT32`) | `v1.5.0` Recorded | `v1.6.0` Observed |
|---|---|---|
| `Q1a_vec_k20` @ `21,468` tools (P50 / P95) | `10.17 / 10.76 ms` *(exact; `10.54 / 11.84` in pre-build table)* | **`2.84 / 3.08 ms`** (`BINARY` `ef=24`) \| **`5.16 / 5.51 ms`** (`BINARY` `ef=100`) \| **`12.99 / 13.78 ms`** (`NONE` exact) |
| Vector `Recall@20` @ `21,468` (synthetic) | `1.000` (exact) | **`0.84`** (`BINARY` `ef=24`) \| **`0.9725`** (`BINARY` `ef=100`) \| **`1.000`** (`NONE` exact) |
| `Q1a_hybrid_k20` @ `21,468` tools (P50 / P95) | `142.58 / 152.22 ms` *(3-prop)* | **`3.27 / 3.66 ms`** (`BINARY`, 1-prop) \| **`13.48 / 14.47 ms`** (`NONE`, 1-prop) |
| `Q1c_trace_hybrid_k20` @ `21,468` (P50 / P95) | `148.59 / 158.46 ms` *(3-prop)* | **`3.43 / 4.09 ms`** (`BINARY`, 1-prop) \| **`13.97 / 14.85 ms`** (`NONE`, 1-prop) |
| `Q2` / `Q3` / `Q4` (`UNWIND`) @ `21,468` (P95) | `2.05 / 2.08 / 2.61 ms` | **`2.13 / 1.94 / 2.27 ms`** (`BINARY`) \| **`2.39 / 2.18 / 2.12 ms`** (`NONE`) |
| `Q5` (`UNWIND`, realistic `df <= 50`) @ `21,468` | `4.64 / 5.07 ms` | **`7.03 / 8.18 ms`** (`df=35`) |
| `.rl` Size / Serve RSS (`14,730` tools) | `85.39 MB` / `388.2 MB` | **`33.62 MB`** / **`232.6 MB`** |
| `.rl` Size / Serve RSS (`21,468` tools) | `124.34 MB` / `562.2 MB` | **`48.9 MB`** / **`293.8–296.3 MB`** |
| `smoke_test_relate.py` `db.ontology.set` | Accepted (`1.1.0`) | **`HTTP 400`** (missing `"type"` on relationship entries) |
| `db.ontology.get` / `listCapabilities` | `1.1.0` / `ontology.supported.version` | **`1.2.0`** / **`ontology.supported_version`** |
| MCP `read_cypher` on `CALL { ... }` (`Q1`/`Q5`) | Classified `rw` (blocked) | **Classified `r` (executes cleanly)** |
