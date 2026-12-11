# Tools as Graphs (TAG) on Relate

**Version:** `1.0`  
**AGY CLI Session ID:** `6ee48675-c2d8-4284-ae21-6239cbb385f4`

## Changelog
- `1.0` — Created root `README.md` covering problem framing, dual-level Relate `v1.6.0` graph schema, verified `N=300` benchmark results, 1-command Nordic Plum Web UI launch, `mcp 2.x` server (`stdio`/`http`), direct `.rl` Relate inspection commands, and dataset/store reproduction steps.

---

**Tools as Graphs (TAG)** replaces flat tool-description RAG with a typed dataflow and trace-mined tool graph stored inside **`Relate v1.6.0`** (`stores/graphsyn.rl`, `45.07 MB` / `14,730` tools; `stores/looptool_23k.rl`, `63.86 MB` / `21,468` tools).

Instead of guessing from top-$k$ prose descriptions, TAG serves three consumers from **one single-file `.rl` bundle**:
1. **AI Agent (`plan_tools`):** Hybrid vector + fulltext seeds (`Q1b`) expanded along directed `FEEDS` / `FOLLOWED_BY` / `CO_OCCURS` bridges (`Q2` + `SHORTEST 1`), missing required-parameter producer injection (`Q3`), and duplicate-safe reliability swaps (`Q4`).
2. **Code-Mode Executor (`compile_codemode_skeleton`):** Deterministic `Q4` topological batch partitioning (`Batch 0` parallel `asyncio.gather` $\to$ `Batch 1+` sequential), `Q3`/`FEEDS_PARAM` (`from_key -> to_param`) argument wiring, and `Q4` high-error alternative warnings.
3. **Tool Author (`audit_tool_graph`):** Live `Q6` diagnostics surfacing high-error bottlenecks (`error_rate >= 0.30`) blocking downstream consumers, uncalled dead-end tools, and high-support hot chains for fusion or caching.

---

## Why Flat Description Retrieval Fails

At 14.7k–21.5k tools, flat description retrieval hits three structural walls that TAG resolves directly inside Relate:

| Wall | What Fails in Flat Search (FDR) | How TAG Fixes It in Relate `v1.6.0` |
|---|---|---|
| **1. Multi-Hop & Bridge Blindness** | User prompts name the end goal (`"list football tournaments"`, `"check hotel reviews"`), not upstream ID/slug resolvers (`Get Sport Categories`, `hotel_slug_convert`). | `Q2` expands 1–2 hops upstream/downstream across trace-verified `FEEDS`, `FOLLOWED_BY`, and `CO_OCCURS` edges from rank-weighted seeds. |
| **2. Missing `outputSchema` & Dataflow Gaps** | `0 / 66,208` catalog schemas declare `outputSchema` and `~69%` of inputs are generic `string`s—flat search cannot verify whether Tool A produces Tool B's required input. | `V1` exogenous-subtracted trace mining recovers `OutputKey -[:FEEDS_PARAM]-> Param` edges (`96%` clean precision); `Q3` uses `NOT EXISTS` to inject missing producers. |
| **3. Ordering, Parallelism & Reliability** | FDR returns an unordered flat list with zero dependency DAG, parallelism hints, or empirical failure avoidance. | `Q4` computes induced `FEEDS` `in_deg` stages (`Batch 0` parallel vs. `Batch 1+` sequential) and flags/swaps high-error duplicates (`>= 0.30`). |

---

## Graph Schema & Live Stores (`Relate v1.6.0` · Ontology `1.2.0`)

Both portable `.rl` bundles ship directly in `stores/` (zero database setup required):

```text
(:Tool)-[:ACCEPTS]->(:Param)-[:HAS_KEY]->(:ParamKey)<-[:MENTIONS_PARAM_KEY]-(:Tool)
(:Tool)-[:EMITS]->(:OutputKey)-[:FEEDS_PARAM {match_kind, confidence}]->(:Param)
(:Tool)-[:FEEDS {from_key, to_param, match_kind, confidence}]->(:Tool)
(:Tool)-[:FOLLOWED_BY {count, cond_prob}]->(:Tool)
(:Tool)-[:CO_OCCURS {count, cond_prob}]->(:Tool)
(:Tool)-[:IN_DOMAIN]->(:Domain)
```

| Store Bundle | Size | `Tool` | `Param` | `OutputKey` | `FEEDS` (`value_flow` / `schema_match`) | `FOLLOWED_BY` | `CO_OCCURS` | `FEEDS_PARAM` |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `stores/graphsyn.rl` | `45.07 MB` | `14,730` | `29,512` | `103,603` | `2,932` (`1,475` / `1,457`) | `6,434` | `13,373` | `3,091` |
| `stores/looptool_23k.rl` | `63.86 MB` | `21,468` | `42,083` | `126,467` | `22,908` (`800` / `22,108`) | `1,319` | `10,602` | `23,037` |

- Vectors are `384`-dim `BAAI/bge-small-en-v1.5` stored explicitly as `vector(..., 384, FLOAT32)` with exact `'NONE'` cosine index (`tool_vec`), alongside `tool_ft`, `tool_trace_ft`, and `param_ft` fulltext indexes.
- Every store registers Ontology Spec `1.2.0` (`CALL db.ontology.get('json')`).

---

## Verified Benchmark Summary (`N=300` Held-Out Eval Episodes, `N=500` Warm Latency)

Evaluated strictly on held-out user-turn episodes (`row_idx % 5 == 0`) over the full pooled `14.7k` and `21.5k` catalogs ([audits/task8_smoke_eval.md](./audits/task8_smoke_eval.md)):

| Dataset (`Seed Mode`) | Metric | `FDR-Flat` | `FDR-Trace` | `Trace-Enriched TAG` | Δ vs. `FDR-Trace` |
|---|---|---:|---:|---:|---:|
| `graphsyn` (`vec`) | `All Full@10` / `L>=2 Full@10` | `0.1600` / `0.1159` | `0.1833` / `0.1377` | **`0.3633`** / **`0.3551`** | **+18.0 pp / +21.7 pp** |
| `graphsyn` (`hybrid`) | `All Full@10` / `L>=2 Full@10` | `0.2167` / `0.1377` | `0.3033` / `0.2246` | **`0.4133`** / **`0.3696`** | **+11.0 pp / +14.5 pp** |
| `graphsyn` (`hybrid`) | `ProdCov Req@10` / `Mean Err@10` | `0.5882` / `0.0862` | `0.6500` / `0.0884` | **`0.9231`** / **`0.0668`** | **+27.3 pp / -24%** |
| `looptool_23k` (`vec`) | `All Full@10` / `L>=2 Full@10` | `0.2567` / `0.2045` | `0.2633` / `0.2045` | **`0.3400`** / **`0.3636`** | **+7.7 pp / +15.9 pp** |
| `looptool_23k` (`hybrid`) | `All Full@10` / `L>=2 Full@10` | `0.2567` / `0.0909` | `0.4000` / `0.3182` | **`0.5100`** / **`0.5455`** | **+11.0 pp / +22.7 pp** |
| `looptool_23k` (`hybrid`) | `ProdCov Req@10` / `Mean Err@10` | `0.5000` / `0.1312` | `0.4286` / `0.1278` | **`0.8889`** / **`0.1017`** | **+46.0 pp / -20%** |

- **Regime 2 (`FDR-Iterative` vs. Single-Shot TAG, `hybrid`):** Single-shot TAG (`1` round, `1,053` / `1,277` tok) achieves `0.4133` / `0.5100` `All Full@10` vs. multi-turn `FDR-Iterative` `0.2733` (`1.84` rounds, `1,972` cumul tok) and `0.2900` (`1.16` rounds, `1,441` cumul tok).
- **Warm Relate `v1.6.0` Latency (`N=500` persistent HTTP):** `TAG_hot_path_total_vec` P50 / P95 = **`17.43 / 18.64 ms`** (`graphsyn`) and **`21.52 / 27.36 ms`** (`looptool_23k`).

---

## Quickstart (Clone & Run)

### Prerequisites
- **Relate `v1.6.0`** CLI installed on `$PATH` (`relate --version` $\to$ `Relate v1.6.0`)
- **Python 3.12+** with lightweight `.venv` packages (`mcp 2.x`, `starlette`, `uvicorn`, `httpx`, `numpy`, `tiktoken` — zero PyTorch required):
  ```bash
  uv venv .venv
  uv pip install --python .venv/bin/python mcp starlette uvicorn httpx numpy tiktoken
  ```

### 1. Launch the Interactive Judge Web UI (1 Command)

```bash
.venv/bin/python scripts/tag_demo_app.py --port 8080
```

Open **`http://127.0.0.1:8080`** in your browser:
- Automatically launches read-only `relate serve` processes for `stores/graphsyn.rl` and `stores/looptool_23k.rl` (cleanly terminated on `Ctrl+C`).
- Includes **8 curated held-out scenarios** (`demo/curated_scenarios.json`) with precomputed `BAAI/bge-small-en-v1.5` query vectors (`cached preset` mode).
- For **custom free-text prompts**: automatically uses `BAAI/bge-small-en-v1.5` via a lazy `../.venv/bin/python` (or `TAG_EMBED_PYTHON` / local `sentence_transformers`) worker when present (`vector+hybrid via ../.venv`), and gracefully falls back to live Relate fulltext (`tool_ft`/`tool_trace_ft`) + `Q2`–`Q4` graph traversal (`fulltext+graph fallback`) on machines without PyTorch.

### 2. Run the TAG MCP `2.x` Server (`stdio` or Streamable HTTP)

```bash
# stdio transport (for Claude Desktop / MCP clients)
.venv/bin/python scripts/tag_mcp_server.py --transport stdio --dataset graphsyn

# Streamable HTTP transport
.venv/bin/python scripts/tag_mcp_server.py --transport http --port 8001 --dataset graphsyn
```

Exposes three live Relate-backed MCP tools (`MCPServer` from `mcp 2.x`):
- `plan_tools(query, dataset="graphsyn", k=10, mode="hybrid", include_baselines=True)`
- `compile_codemode_skeleton(query_or_tool_ids, dataset="graphsyn", k=10)`
- `audit_tool_graph(dataset="graphsyn", limit=15)`

### 3. Inspect the Live `.rl` Stores Directly with Relate

Remember that a `.rl` bundle admits **one** Relate process at a time (stop the Web UI/MCP server before opening the same `.rl` directly):

```bash
# Serve Relate's native MCP server directly over graphsyn.rl
relate serve --database stores/graphsyn.rl --mcp 8000 --read-only --preview ontology

# Inspect Ontology 1.2.0 directly via CLI
relate query --database stores/graphsyn.rl --read-only --preview ontology \
  "CALL db.ontology.get('json') YIELD ontology RETURN ontology"

# Run Q6 high-error bottleneck diagnostics directly
relate query --database stores/looptool_23k.rl --read-only \
  "MATCH (t:Tool)-[:FEEDS]->(dst:Tool) WHERE t.call_count >= 5 AND t.error_rate >= 0.30 RETURN t.name, t.error_rate, t.call_count, count(DISTINCT dst) AS blocked ORDER BY blocked DESC LIMIT 10"
```

---

## Reproducing Embeddings & Stores from Scratch (Optional)

The shipped `stores/graphsyn.rl` and `stores/looptool_23k.rl` bundles contain the full prebuilt graphs and `FLOAT32` embeddings. To rebuild from raw `zhangdw/to-tool-call-datasets` JSONLs (`trace_datasets/to-tool-call-datasets/*.jsonl`):

```bash
# 1. Precompute 384-dim BAAI/bge-small-en-v1.5 caches (requires torch + sentence-transformers)
../.venv/bin/python scripts/precompute_embeddings.py --datasets graphsyn looptool_23k

# 2. Ingest dual-level + hub graphs into Relate v1.6.0 and clone .rl bundles
.venv/bin/python scripts/ingest_mcp_graph.py --datasets graphsyn looptool_23k --overwrite

# 3. Re-run the Task 8 evaluation & latency benchmark
.venv/bin/python scripts/eval_tag.py --datasets graphsyn looptool_23k --limit 300 --latency-runs 500 --use-shortest
```

---

## Key Repository Documents

- [repomap.md](./repomap.md) — File-by-file structural index of the repository.
- [DESIGN.md](./DESIGN.md) — Nordic Plum dark-mode design system used by `scripts/tag_demo_app.py`.
- [docs/tag_queries.md](./docs/tag_queries.md) — Authoritative Relate `v1.6.0` DDL, Ontology `1.2.0` contract, and `Q1`–`Q6` Cypher query pack.
- [docs/eval_protocol.md](./docs/eval_protocol.md) — Strict `row_idx % 5` split rules, baseline isolation, and metric definitions.
- [audits/task8_smoke_eval.md](./audits/task8_smoke_eval.md) — Full `N=300` evaluation report and `N=500` warm Relate latencies.
