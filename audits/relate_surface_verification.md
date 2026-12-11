# Task 4 Audit: Relate v1.6.0 Surface, Cypher, MCP & Latency Verification

**Version:** `1.02`  
**AGY CLI Session ID:** `68d94d19-1635-4459-ba9b-13c0f22e2f74`

## Changelog
- `1.02` — Updated relative link to flattened `Tasks/task-6.md`.
- `1.01` — Re-ran [smoke_test_relate.py](../scripts/smoke_test_relate.py) against `Relate v1.6.0` (`FLOAT32` vectors, `'NONE'` vector index, Ontology `1.2.0` with relationship `"type"`): updated [relate_surface_verification.json](./relate_surface_verification.json) (`294.1 ms` ingest, `59.16 ms` clone / `1,184.0 KB`, `1.37–6.68 ms` P50/P95).
- `1.0` — Verified `Relate v1.5.0` CLI flags, Ontology Spec `1.1.0`, directory/bundle cloning, HTTP Query API v2 warm P50/P95 latencies over 500 tools (384-dim embeddings), `--mcp stdio` / streamable HTTP transports, and `--read-only=live` behavior via [smoke_test_relate.py](../scripts/smoke_test_relate.py).

---

## 1. Executive Summary

All four Task 4 surface tensions in [plan.md](../plan.md) are resolved against the installed `Relate v1.6.0` binary (raw measurements saved in [relate_surface_verification.json](./relate_surface_verification.json); `v1.5.0` -> `v1.6.0` full-scale audit in [task-6.md](../Tasks/task-6.md)):

1. **MCP transport (`--mcp PORT|stdio`):** Both `relate serve --mcp stdio` (newline-delimited JSON-RPC, no auth) and `relate serve --mcp <PORT>` (streamable HTTP at `POST /mcp`) work in `v1.6.0`. Note: `relate serve --mcp` exposes Relate's generic Cypher/schema MCP tools (`write_cypher`, `read_cypher`, `get_schema`), so a high-level `select_tools` / `plan_tools` MCP endpoint wraps `relate serve --http` in Phase 5.
2. **Verified Cypher syntax (no unverified Neo4j/non-existent clauses):** `CREATE VECTOR INDEX` (with explicit `` `vector.quantization.type`: 'NONE' ``), `CREATE FULLTEXT INDEX`, `CALL db.index.vector.queryNodes`, `CALL db.index.fulltext.queryNodes`, `CALL { ... UNION ALL ... }`, `SHORTEST 1`, `EXISTS { ... }`, `COUNT { ... }`, `vector.similarity.cosine`, and `CALL db.stats.retrieve('GRAPH COUNTS')` all execute cleanly on `v1.6.0`.
3. **Ontology preview & Arrow status:** `RELATE_PREVIEW=ontology` (or `relate serve --preview ontology`) enables `db.ontology.set` / `db.ontology.get` / `db.ontology.drop` / `db.ontology.apply` (`ontology.supported_version = "1.2.0"` in `v1.6.0`). `db.ontology.set` + `db.ontology.get('json')` require `"type": "<REL_TYPE>"` on every relationship entry in `v1.6.0`. Explicit `CREATE CONSTRAINT` DDL runs alongside `db.ontology.set`.
4. **Zero-compile Python runtime (`relate serve` HTTP Query API v2):** Driving `relate serve --http <PORT>` over a persistent `httpx.Client` (`POST /db/neo4j/query/v2`) requires zero compilation and achieves **1.37 ms–6.68 ms** warm P50/P95 query latencies on 500 tools.

---

## 2. Verified CLI & Runtime Details

| Surface / Feature | Verified Behavior on `Relate v1.6.0` |
|---|---|
| `relate serve --http <PORT>` | Serves `POST /db/neo4j/query/v2` with HTTP Basic Auth (`--auth user:pass` or `--auth none`). |
| `relate serve --mcp stdio` | Foreground JSON-RPC over stdin/stdout (no auth challenge); exposes `write_cypher`, `read_cypher`, `get_schema`. |
| `relate serve --mcp <PORT>` | Streamable HTTP MCP at `http://<host>:<PORT>/mcp` (`200 OK` on `initialize`, `serverInfo.name = "relate-mcp"`, `1.6.0`). |
| `relate serve --load <SOURCE>` | Loads `.rl` or directory into `:memory:` read-only without holding file locks. |
| `relate serve --read-only=live` | Succeeds on native directory store (`500` tools queried); rejects `.rl` bundle with `"live freshness (WAL follow) is only supported for native directory databases"`. |
| `relate clone <DIR> <FILE>.rl` | Cloned 500-tool store + 384-dim `FLOAT32` embeddings + indexes + ontology in **`59.16 ms`** (**`1,184.0 KB`** `.rl` bundle). |
| `relate info --database <PATH>` | Requires `--database` flag (`relate info <PATH>` fails exit code `2`). |

---

## 3. Warm HTTP Latency Benchmark (`500` Tools, `384`-Dim `FLOAT32`, `100` Runs Each)

Measured via persistent `httpx.Client` against `relate serve --database mcp_tools.rl --http <PORT> --preview ontology` after 5 warmup rounds (`v1.6.0`):

| Query | P50 (ms) | P95 (ms) | Mean (ms) | Max (ms) |
|---|---:|---:|---:|---:|
| `Q1_hybrid_seed` (`tool_vec` `'NONE'` + `tool_ft` `{limit: 10}`) | `1.75` | `1.91` | `1.75` | `2.00` |
| `Q2_bridge_expand` (`FEEDS\|FOLLOWED_BY*1..2` expansion) | `6.41` | `6.68` | `6.42` | `7.68` |
| `Q3_param_gap` (`NOT EXISTS { OutputKey -[:FEEDS_PARAM]-> Param }`) | `2.33` | `2.62` | `2.37` | `2.94` |
| `Q4_batch_plan` (`COUNT {}` in-degree + `vector.similarity.cosine` alts) | `1.67` | `1.96` | `1.69` | `3.33` |
| `Q5_cold_start` (`IN_DOMAIN` + `schema_match` `FEEDS_PARAM`) | `1.37` | `1.53` | `1.39` | `1.59` |

- **500-tool bulk ingestion (`UNWIND` + indexes + ontology):** `294.1 ms` total under `--durability-mode everysecond`.
- **Scaling note for Phase 2/3:** Relate's vector index performs an **exact top-$k$ heap scan** (`O(N)` over indexed nodes). At full pooled scale (`14,730` tools in `graphsyn` / `21,468` in `looptool_23k`), `Q1` vector-scan time will scale linearly above the 500-tool `4.89 ms` P95; Phase 3 will measure the actual `14.7k` / `21.5k` P50/P95 directly against the `<20 ms` target in [plan.md](../plan.md) Section 7.
