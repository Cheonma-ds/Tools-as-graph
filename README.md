# Tools as Graphs (TAG) on Relate

**Tools as Graphs (TAG)** replaces flat tool-description RAG with a typed dataflow and trace-mined tool graph in **`Relate v1.6.0`**, turning multi-tool selection, parameter wiring, parallel execution batching, and catalog auditing into live Cypher + vector queries.

**Version:** `1.01`  
**AGY CLI Session ID:** `b1ad3d8e-3d90-4b84-91cf-0c73a216396f`

## Changelog
- `1.01` — Restructured `README.md` to match the hackathon README template (`Use case`, `How it uses Relate` with explicit `single file` vs. `directory` mode rationale, `Setup and run`, and `Where the data lives`) while retaining verified schema counts, `N=300` benchmark deltas, Web UI / MCP commands, and direct `.rl` inspection snippets.
- `1.0` — Created root `README.md` covering problem framing, dual-level Relate `v1.6.0` graph schema, verified `N=300` benchmark results, 1-command Nordic Plum Web UI launch, `mcp 2.x` server (`stdio`/`http`), direct `.rl` Relate inspection commands, and dataset/store reproduction steps.

---

## Use case

At `14.7k`–`21.5k` tools, flat description retrieval (FDR / Tool Search / RAG-MCP) breaks down on multi-step tool workflows:

| Structural Wall | Why Flat Search (FDR) Fails | How TAG Solves It in Relate |
|---|---|---|
| **1. Multi-Hop & Bridge Blindness** | User prompts name the end goal (`"list professional football tournaments under Men's Leagues"`), not upstream ID/slug lookups (`Get Sport Categories`). | `Q2` expands 1–2 hops upstream/downstream across trace-verified `FEEDS`, `FOLLOWED_BY`, and `CO_OCCURS` edges from weighted seeds (plus `SHORTEST 1` bridge completion). |
| **2. Missing `outputSchema` & Dataflow Gaps** | `0 / 66,208` audited catalog schemas declare `outputSchema` and `68.6%`–`69.4%` of inputs are generic `string`s—prose search cannot verify whether Tool A produces Tool B's required input. | `V1` exogenous-subtracted trace mining recovers `OutputKey -[:FEEDS_PARAM]-> Param` edges (`96%` clean sample precision); `Q3` uses `NOT EXISTS` to inject missing required-parameter producers. |
| **3. Execution Order, Parallelism & Reliability** | Flat search returns an unordered list with no dependency DAG, concurrency stages, or empirical failure avoidance. | `Q4` computes induced `FEEDS` `in_deg` stages (`Batch 0` parallel `asyncio.gather` vs. `Batch 1+` sequential) and flags/swaps high-error duplicates (`error_rate >= 0.30`). |

**Which relationships matter most:**
- `(:Tool)-[:FEEDS]->(:Tool)` and `(:OutputKey)-[:FEEDS_PARAM]->(:Param)`: parameter-level and tool-level dataflow compatibility (`value_flow` mined from non-error `<tool_response>` outputs reused in `<tool_call>` arguments, plus scoped `schema_match` fallback). Drives bridge discovery (`Q2`), missing required-parameter injection (`Q3`), and typed Code-Mode argument wiring (`Q4`).
- `(:Tool)-[:FOLLOWED_BY]->(:Tool)` and `(:Tool)-[:CO_OCCURS]->(:Tool)`: directed transitions and same-episode co-invocations mined **strictly within user-turn episodes**. Keeping `CO_OCCURS` separate from `FEEDS`/`FOLLOWED_BY` prevents `Q4` DAG ordering from forcing parallel tools to run sequentially.
- `(:Tool)-[:ACCEPTS]->(:Param)-[:HAS_KEY]->(:ParamKey)<-[:MENTIONS_PARAM_KEY]-(:Tool)` and `(:Tool)-[:IN_DOMAIN]->(:Domain)`: zero-trace schema hubs used for cold-start peer discovery (`Q5`, `Schema-Only TAG`) and healthier domain duplicate swaps (`Q4`).
- `(:Tool)-[:EMITS]->(:OutputKey)`: output schema paths inferred from training `<tool_response>` JSON payloads.

**Three consumers served from one live Relate graph:**
1. **AI Agent (`plan_tools`):** Hybrid vector + fulltext seeds (`Q1b`) expanded via `Q2`–`Q4` against `FDR-Flat` (`Q1a`) and `FDR-Trace` (`Q1c`).
2. **Code-Mode Executor (`compile_codemode_skeleton`):** Deterministic `Q4` topological batches (`Batch 0` parallel `asyncio.gather` -> `Batch 1+` sequential), `Q3`/`FEEDS_PARAM` (`from_key -> to_param`) wiring, and `healthier_alts` warnings.
3. **Tool Author (`audit_tool_graph`):** Live `Q6` diagnostics surfacing high-error bottlenecks (`error_rate >= 0.30`) blocking downstream consumers, uncalled dead-end tools, and hot chains (`count >= 3`) for caching or fusion.

**Verified benchmark summary (`N=300` held-out eval episodes, `N=500` warm Relate queries — [audits/task8_smoke_eval.md](./audits/task8_smoke_eval.md)):**

| Dataset (`Seed Mode`) | Metric | `FDR-Flat` | `FDR-Trace` | `Trace-Enriched TAG` | Δ vs. `FDR-Trace` |
|---|---|---:|---:|---:|---:|
| `graphsyn` (`vec`) | `All Full@10` / `L>=2 Full@10` | `0.1600` / `0.1159` | `0.1833` / `0.1377` | **`0.3633`** / **`0.3551`** | **+18.0 pp / +21.7 pp** |
| `graphsyn` (`hybrid`) | `All Full@10` / `L>=2 Full@10` | `0.2167` / `0.1377` | `0.3033` / `0.2246` | **`0.4133`** / **`0.3696`** | **+11.0 pp / +14.5 pp** |
| `graphsyn` (`hybrid`) | `ProdCov Req@10` / `Mean Err@10` | `0.5882` / `0.0862` | `0.6500` / `0.0884` | **`0.9231`** / **`0.0668`** | **+27.3 pp / -24%** |
| `looptool_23k` (`vec`) | `All Full@10` / `L>=2 Full@10` | `0.2567` / `0.2045` | `0.2633` / `0.2045` | **`0.3400`** / **`0.3636`** | **+7.7 pp / +15.9 pp** |
| `looptool_23k` (`hybrid`) | `All Full@10` / `L>=2 Full@10` | `0.2567` / `0.0909` | `0.4000` / `0.3182` | **`0.5100`** / **`0.5455`** | **+11.0 pp / +22.7 pp** |
| `looptool_23k` (`hybrid`) | `ProdCov Req@10` / `Mean Err@10` | `0.5000` / `0.1312` | `0.4286` / `0.1278` | **`0.8889`** / **`0.1017`** | **+46.0 pp / -20%** |

- **Single-shot TAG vs. Regime 2 `FDR-Iterative` (`hybrid`):** Single-shot TAG (`1` round, `1,053` / `1,277` tok) achieves `0.4133` / `0.5100` `All Full@10` vs. multi-turn `FDR-Iterative` `0.2733` (`1.84` rounds, `1,972` cumul tok) and `0.2900` (`1.16` rounds, `1,441` cumul tok).
- **Warm Relate `v1.6.0` latency (`N=500` persistent HTTP):** `TAG_hot_path_total_vec` P50 / P95 = **`17.43 / 18.64 ms`** (`graphsyn.rl`) and **`21.52 / 27.36 ms`** (`looptool_23k.rl`).

---

## How it uses Relate

- **Mode:** **`single file`** (`.rl` bundles for shipping and runtime serving; built offline in **`directory`** mode during ingestion)
- **Why this mode:**
  - **Self-contained zero-setup distribution (`single file` `.rl`):** Packaging each catalog into a single `.rl` archive (`stores/graphsyn.rl` at `45.07 MiB` and `stores/looptool_23k.rl` at `63.86 MiB`, both under GitHub's `100 MB` file cap) bundles nodes, `384`-dim `FLOAT32` vectors, vector/fulltext indexes, trace-mined relationships, and Ontology `1.2.0` into one artifact that travels cleanly alongside the MCP server and Web UI.
  - **Read-only runtime concurrency match:** Once offline ingestion finishes, agent planning, Code-Mode compilation, evaluation, and graph auditing are strictly read-only. `RelateStorePool` (`scripts/tag_planner.py`) spawns one `relate serve --database <bundle>.rl --read-only --preview ontology` process per active bundle and runs parameterized Cypher over persistent loopback HTTP Query API v2 (`POST /db/neo4j/query/v2` via `httpx.Client`).
  - **Why `directory` during build (`ingest_mcp_graph.py`), then `relate clone` to `.rl`:** Per `Relate v1.6.0`, a `.rl` bundle admits **one Relate process at a time** and blocks concurrent readers during writes, whereas a native `directory` store admits a writer alongside `--read-only=live` readers. Accordingly, `scripts/ingest_mcp_graph.py` executes batched `UNWIND` writes, index builds, and `db.ontology.set` inside an intermediate directory store (`stores/*_db/`, gitignored), shuts down the writer, and runs `relate clone stores/<dataset>_db stores/<dataset>.rl` to produce the single-file bundle.
  - **Why not `in memory`:** An `in memory` store discards prebuilt `384`-dim vectors, search indexes, and mined graph edges on exit—forcing every user to re-download `2.2 GB` of raw JSONLs and re-embed `36k+` tools with PyTorch on startup. Persistent `.rl` files open immediately with zero PyTorch runtime requirement.
- **What the graph models:**
  A **dual-level + schema-hub tool ecosystem graph** with registered **Ontology Spec `1.2.0`** (`CALL db.ontology.get('json')`), exact `'NONE'` cosine vector index (`tool_vec` over explicit `vector(..., 384, FLOAT32)` `BAAI/bge-small-en-v1.5` embeddings, overriding `v1.6.0`'s `BINARY` and `FLOAT16` defaults), and three Lucene-sanitized fulltext indexes (`tool_ft`, `tool_trace_ft`, `param_ft`):

  ```text
  (:Tool)-[:ACCEPTS]->(:Param)-[:HAS_KEY]->(:ParamKey)<-[:MENTIONS_PARAM_KEY]-(:Tool)
  (:Tool)-[:EMITS]->(:OutputKey)-[:FEEDS_PARAM {match_kind, count, mean_idf, key_sim, confidence}]->(:Param)
  (:Tool)-[:FEEDS {from_key, to_param, match_kind, count, confidence}]->(:Tool)
  (:Tool)-[:FOLLOWED_BY {count, cond_prob, error_recovery, avg_gap_ms}]->(:Tool)
  (:Tool)-[:CO_OCCURS {count, cond_prob}]->(:Tool)
  (:Tool)-[:IN_DOMAIN]->(:Domain)
  ```

  | Persistent Store | Size | Total Nodes / Rels | `Tool` | `Param` | `ParamKey` | `OutputKey` | `Domain` | `FEEDS` (`value_flow` / `schema_match`) | `FOLLOWED_BY` | `CO_OCCURS` | `FEEDS_PARAM` |
  |---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
  | `stores/graphsyn.rl` | `45.07 MiB` | `156,255` / `243,807` | `14,730` | `29,512` | `7,225` | `103,603` | `1,185` | `2,932` (`1,475` / `1,457`) | `6,434` | `13,373` | `3,091` |
  | `stores/looptool_23k.rl` | `63.86 MiB` | `203,019` / `366,094` | `21,468` | `42,083` | `6,558` | `126,467` | `6,443` | `22,908` (`800` / `22,108`) | `1,319` | `10,602` | `23,037` |

---

## Setup and run

### Prerequisites
- **`Relate v1.6.0`** CLI on `$PATH`:
  ```bash
  relate --version    # Expect: Relate v1.6.0
  ```
- **Python `3.12+`** and **`uv`** (or `pip`).

### Install steps
Create the lightweight `.venv` (zero `torch` or `sentence-transformers` required):

```bash
uv venv .venv
uv pip install --python .venv/bin/python mcp starlette uvicorn httpx numpy tiktoken
```

*(With standard `pip`: `python3 -m venv .venv && .venv/bin/pip install mcp starlette uvicorn httpx numpy tiktoken`.)*

### Commands to reach a first result

#### 1. Interactive Web UI (1 command, fastest first result)

```bash
.venv/bin/python scripts/tag_demo_app.py --port 8080
```

Open **`http://127.0.0.1:8080`**, choose a curated held-out scenario (`demo/curated_scenarios.json`) or type a prompt, and click **Run TAG Plan**:
- Automatically manages read-only `relate serve` processes for `stores/graphsyn.rl` and `stores/looptool_23k.rl` and terminates them cleanly on `Ctrl+C`.
- Compares `FDR-Flat (Q1a)`, `FDR-Trace (Q1c)`, and `TAG (Q1b + Q2–Q4)` side-by-side with an interactive SVG dependency graph, Code-Mode `asyncio.gather` skeleton compiler, `Q6` Graph Health Audit, and Live Relate Cypher proof.
- Curated presets execute full `Q1-vec + Q1-hybrid` via precomputed `384`-dim BGE vectors (`cached preset`). Custom typed prompts automatically use `../.venv/bin/python` (or `TAG_EMBED_PYTHON` / local `sentence_transformers`) when available (`vector+hybrid via ../.venv`), and gracefully fall back to live Relate fulltext (`tool_ft`/`tool_trace_ft`) + `Q2`–`Q4` graph traversal (`fulltext+graph fallback`) on machines without PyTorch.

#### 2. TAG MCP `2.x` Server (`stdio` or Streamable HTTP)

```bash
# stdio transport (for MCP clients)
.venv/bin/python scripts/tag_mcp_server.py --transport stdio --dataset graphsyn

# Streamable HTTP transport
.venv/bin/python scripts/tag_mcp_server.py --transport http --port 8001 --dataset graphsyn
```

Exposes `plan_tools`, `compile_codemode_skeleton`, and `audit_tool_graph` backed by live Relate `.rl` stores.

#### 3. Direct Relate CLI & Native MCP (zero Python dependencies needed)

> **Note:** Because a `.rl` bundle admits **one Relate process at a time**, stop the Web UI or MCP server before opening the same `.rl` file directly. Always place `--database` and `--read-only` *after* the Relate verb (`query`, `serve`).

```bash
# Trace an upstream dataflow dependency (FEEDS) via Cypher
relate query --database stores/graphsyn.rl --read-only \
  "MATCH (a:Tool)-[f:FEEDS]->(b:Tool {name: 'Get Football Tournaments by Category'}) RETURN a.name AS upstream, f.from_key, f.to_param, f.match_kind, round(f.confidence, 3) AS conf LIMIT 5"

# Inspect registered Ontology 1.2.0 directly
relate query --database stores/graphsyn.rl --read-only --preview ontology \
  "CALL db.ontology.get('json') YIELD ontology RETURN ontology"

# Surface high-error bottleneck tools blocking downstream consumers (Q6)
relate query --database stores/looptool_23k.rl --read-only \
  "MATCH (t:Tool)-[:FEEDS]->(dst:Tool) WHERE t.call_count >= 5 AND t.error_rate >= 0.30 RETURN t.name, t.error_rate, t.call_count, count(DISTINCT dst) AS blocked ORDER BY blocked DESC LIMIT 10"

# Serve Relate's native MCP endpoint directly over a .rl bundle
relate serve --database stores/graphsyn.rl --mcp 8000 --read-only --preview ontology
```

#### 4. Rebuilding stores & re-running the `N=300` evaluation (Optional)

The shipped `.rl` files already contain full graphs and `FLOAT32` embeddings. To regenerate from raw `zhangdw/to-tool-call-datasets` JSONLs (`trace_datasets/to-tool-call-datasets/*.jsonl`) using a PyTorch + `sentence-transformers` environment (`../.venv`):

```bash
../.venv/bin/python scripts/precompute_embeddings.py --datasets graphsyn looptool_23k
.venv/bin/python scripts/ingest_mcp_graph.py --datasets graphsyn looptool_23k --overwrite
.venv/bin/python scripts/eval_tag.py --datasets graphsyn looptool_23k --limit 300 --latency-runs 500 --use-shortest
```

---

## Where the data lives

- **Persistent single-file Relate stores (tracked in this repo, ready to query):**
  - [`stores/graphsyn.rl`](./stores/graphsyn.rl) — `45.07 MiB` (`47,263,744` bytes), `14,730` tools, `156,255` nodes, `243,807` relationships, Ontology `1.2.0`.
  - [`stores/looptool_23k.rl`](./stores/looptool_23k.rl) — `63.86 MiB` (`66,957,312` bytes), `21,468` tools, `203,019` nodes, `366,094` relationships, Ontology `1.2.0`.
- **Curated demo fixtures (tracked):**
  - [`demo/curated_scenarios.json`](./demo/curated_scenarios.json) — `71.5 KiB`, `8` held-out scenarios across `graphsyn` and `looptool_23k` with precomputed `384`-dim `BAAI/bge-small-en-v1.5` query vectors.
- **Gitignored intermediate & raw datasets (reproducible offline):**
  - `stores/graphsyn_db/`, `stores/looptool_23k_db/` — intermediate Relate directory stores built by `scripts/ingest_mcp_graph.py` prior to `relate clone`.
  - `cache/*_tool_embeddings.npz`, `cache/*_eval_embeddings.npz` — precomputed `FLOAT32` embedding matrices.
  - `trace_datasets/to-tool-call-datasets/*.jsonl` — local `zhangdw/to-tool-call-datasets` corpora (`2.2 GB`).

**Core documentation:** [repomap.md](./repomap.md) · [DESIGN.md](./DESIGN.md) · [docs/tag_queries.md](./docs/tag_queries.md) · [docs/eval_protocol.md](./docs/eval_protocol.md) · [audits/task8_smoke_eval.md](./audits/task8_smoke_eval.md) · [plan.md](./plan.md) · [relate-1.6.0-release-notes.md](./relate-1.6.0-release-notes.md)
