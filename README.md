# Tools as Graphs (TAG) on Relate

**Tools as Graphs (TAG)** helps AI agents pick and connect the right tools when working with tens of thousands of available functions. Instead of searching a flat list of tool descriptions one by one, TAG stores tools, their input/output data connections, and past agent usage history inside **[Relate](https://relate.devpost.com/) (`v1.6.0`)**—Neo4j's lightweight embedded graph database—so tool discovery, parameter wiring, parallel scheduling, and catalog health checks become fast graph queries.

**Version:** `1.02`  
**AGY CLI Session ID:** `55e95481-897d-48b9-9906-5cbee1401a48`

## Changelog
- `1.02` — Rewrote `README.md` in plain, judge-friendly language: replaced dense abbreviations (`FDR`, `L>=2`, `ProdCov`, `Q1`–`Q6`) with readable labels, added a real step-by-step Flat Search vs. Tools as Graphs walkthrough from the shipped database, explained how the benchmark works and where every figure comes from, added explicit dataset roles and BibTeX/upstream citations, and included a concise glossary mapping plain terms to internal code/audit names.
- `1.01` — Restructured `README.md` to match the hackathon README template (`Use case`, `How it uses Relate` with explicit `single file` vs. `directory` mode rationale, `Setup and run`, and `Where the data lives`) while retaining verified schema counts, `N=300` benchmark deltas, Web UI / MCP commands, and direct `.rl` inspection snippets.
- `1.0` — Created root `README.md` covering problem framing, dual-level Relate `v1.6.0` graph schema, verified `N=300` benchmark results, 1-command Nordic Plum Web UI launch, `mcp 2.x` server (`stdio`/`http`), direct `.rl` Relate inspection commands, and dataset/store reproduction steps.

---

## Use case

### The problem: flat tool search breaks on multi-step tasks

When an AI agent only has 10 tools, you can paste all 10 descriptions into its prompt. When an organization connects dozens of Model Context Protocol (MCP) servers with **14,000 to 21,000+ tools**, pasting everything overflows the context window.

Today's standard fix is **Flat Description Search** (also known as Tool Search or RAG for tools): embed the user's request, search tool descriptions for similar words, and hand the top 10 matches to the agent. That works for simple one-tool requests, but fails on multi-step work in three ways:

1. **Missing prerequisite ("bridge") tools:** Users describe what they *want at the end*, not the setup tools needed first. A prompt asking for hotel reviews rarely mentions `"slug to ID converter"`, so flat text search misses the prerequisite tool.
2. **Broken input/output wiring:** Real-world tool definitions almost never declare what fields they return (`0` out of `66,208` tool schemas we audited included an `outputSchema`), and roughly `69%` of tool inputs are just typed as a generic `string`. Flat search cannot tell whether Tool A's output actually feeds Tool B's required input.
3. **No execution order, parallelism, or reliability signal:** Flat search returns an unordered list. It does not tell the agent which tools must wait on an earlier result, which independent tools can run at the same time, or which tools have been failing in real runs.

### Plain-language comparison: Flat Search vs. Tools as Graphs

Here is a real held-out task from our shipped 14,730-tool database (`stores/graphsyn.rl`):

> **User request:** *"I found a hotel on Hotels.com with the slug `'paris-romantic-getaway'`. Can you help me check its details and reviews before I book?"*

| Step | Standard Flat Search | Tools as Graphs (TAG on Relate) |
|---|---|---|
| **1. Initial search** | Matches words like `"hotel"`, `"details"`, and `"reviews"` against 14,730 isolated descriptions. | Runs the same initial vector + keyword search inside Relate to find starting anchor tools. |
| **2. Finding missing steps** | Misses **2 of the 4** needed tools. Does not realize an ID lookup is required before fetching hotel details. | Walks **dataflow edges (`FEEDS`)** backward from `hotel_id` to pull in `Hotel Slug to ID Converter`, and walks **co-usage edges** to pull in the companion review tools. |
| **3. Ordering & parallelism** | Returns an unordered list of 10 tools. The agent has to guess what runs first and what can run together. | Uses the graph's directed dataflow arrows to split the plan into **Stage 1** (`Hotel Slug to ID Converter`) followed by **Stage 2 in parallel** (`Get Hotel Information`, `Get Hotel Reviews Metadata`, `Get Featured Reviews`). |
| **4. Avoiding broken tools** | Has no visibility into past tool failures. | Flags unreliable tools (for example, `Get Hotels` with a `100%` historical error rate in past traces) and surfaces healthier near-duplicates when available. |

### One graph, three users

All three consumers query the **exact same** local Relate database file:

1. **AI Agent (Tool Selection):** Given a prompt, returns the right tools—including upstream prerequisites that flat search missed—in tens of milliseconds.
2. **Code-Mode Executor (Orchestration):** Converts the retrieved dependency subgraph into a ready-to-run Python `asyncio.gather` pipeline skeleton, wiring upstream output fields directly into downstream required parameters.
3. **Tool Author (Catalog Auditing):** Runs graph health queries to find high-error bottleneck tools blocking downstream workflows, unused dead-end tools, and frequently repeated tool chains worth caching or merging.

---

## Dataset role, testing method & verified results

### Why we used a public tool-call dataset (and its exact role)

To prove that a graph beats flat search honestly—rather than on a handful of hand-crafted toy tools—we needed a real benchmark with **thousands of tools**, **multi-step agent conversations**, and **actual JSON tool responses** (so we could automatically mine which tool's output feeds another tool's input).

We audited all 10 public corpora (`244,949` conversations, `66,208` tool schemas) in **[To-Tool-Call Datasets](https://huggingface.co/datasets/zhangdw/to-tool-call-datasets)** and selected the two large catalogs that combine thousands of tools with executed JSON tool responses:

- **Catalog 1 — `GraphSyn` (`14,730` unique tools):** Derived from `graphsyn.jsonl` (`78,444` conversations). Broad multi-domain catalog with rich multi-step chains (`41%` multi-tool tasks) and zero tool-name collisions.
- **Catalog 2 — `LoopTool-23k` (`21,468` unique tools):** Derived from `looptool_23k_messages.jsonl` (`23,040` conversations). RapidAPI / ToolBench-style catalog with explicit tool categories, heavy parallel calling (`78%` multi-tool tasks), and real variation in tool error rates.

*(The other 8 files in the bundle were excluded as primary benchmarks because they either had too few tools for flat search to struggle—such as 16 to 130 tools—or lacked executed tool responses needed to verify dataflow.)*

### How the benchmark works (where the figures come from)

To prevent the graph from "cheating" by memorizing test answers, every result below follows strict evaluation hygiene:

1. **Strict 80% / 20% conversation split:** Conversations are split deterministically (`row_idx % 5 == 0` held out for testing). Every graph edge (`FEEDS`, `FOLLOWED_BY`, `CO_OCCURS`) and every reliability statistic (`call_count`, `error_rate`) is mined **only from the 80% training conversations**.
2. **Automatic dataflow mining (verified at 96% precision):** Because `0%` of tool schemas declare an `outputSchema`, TAG inspects training `<tool_response>` JSON payloads and finds output values reused as input arguments in a later tool call. Crucially, it **subtracts any value that already appeared in the user's prompt** (removing `62%–76%` of false "prompt echo" matches). A manual audit of 70 sampled edges confirmed **96% precision** (`48/50` clean edges genuine; see [audits/feeds_precision_audit.md](./audits/feeds_precision_audit.md)).
3. **Hard retrieval test against the entire catalog:** For each unseen multi-tool user request in the 20% test split, every method searches the **entire pooled catalog** (`14,730` tools or `21,468` tools) and returns its **top 10** candidate tools.
4. **Fair baselines (no strawman):** We compare **Tools as Graphs** against two flat baselines:
   - **Plain Flat Search:** Standard vector + keyword search over tool descriptions only (zero past usage history, zero graph edges).
   - **History-Boosted Flat Search (Strong Baseline):** Gives flat search access to the *same* training usage history—boosting popular tools and appending co-used tool names to each tool's searchable text—so the only advantage left for TAG is the **graph structure itself**.
5. **Sample size & latency measurement:** Accuracy figures come from **300 evenly sampled unseen multi-tool tasks** per catalog (drawn from `4,971` `GraphSyn` and `4,247` `LoopTool-23k` held-out multi-tool tasks, logged in [audits/task8_smoke_eval.md](./audits/task8_smoke_eval.md)). Query speeds are measured over **500 consecutive live HTTP queries** against the shipped `.rl` stores on `Relate v1.6.0`. *(Note: the full 4,971 / 4,247 sweep was intentionally deferred to ship the working prototype; `scripts/eval_tag.py` reproduces either the 300-task run or the full split.)*

### Verified results (Hybrid Search: Vector + Keyword, Top 10 Tools)

Higher is better for every row except **Average tool error rate** and **Query latency** (where lower is better).

| What We Measured (300 Unseen Tasks per Catalog) | Catalog | Plain Flat Search | History-Boosted Flat Search | **Tools as Graphs (TAG)** | Gain vs. Strong Flat Baseline |
|---|---|---:|---:|---:|---:|
| **Found every needed tool** *(all multi-tool tasks)* | `GraphSyn` (14.7k tools) | 21.7% | 30.3% | **41.3%** | **+11.0 percentage points** |
| **Found every needed tool** *(all multi-tool tasks)* | `LoopTool-23k` (21.5k tools) | 25.7% | 40.0% | **51.0%** | **+11.0 percentage points** |
| **Found every needed tool** *(multi-step chains only)* | `GraphSyn` (14.7k tools) | 13.8% | 22.5% | **37.0%** | **+14.5 percentage points** |
| **Found every needed tool** *(multi-step chains only)* | `LoopTool-23k` (21.5k tools) | 9.1% | 31.8% | **54.6%** | **+22.7 percentage points** |
| **Found required upstream data producer** *(when a retrieved tool needs another tool's output)* | `GraphSyn` (14.7k tools) | 58.8% | 65.0% | **92.3%** *(24/26)* | **+27.3 percentage points** |
| **Found required upstream data producer** *(when a retrieved tool needs another tool's output)* | `LoopTool-23k` (21.5k tools) | 50.0% | 42.9% | **88.9%** *(8/9)* | **+46.0 percentage points** |
| **Average historical error rate of selected tools** *(lower is better)* | `GraphSyn` (14.7k tools) | 8.6% | 8.8% | **6.7%** | **24% fewer errors** |
| **Average historical error rate of selected tools** *(lower is better)* | `LoopTool-23k` (21.5k tools) | 13.1% | 12.8% | **10.2%** | **20% fewer errors** |

**Additional verified findings (from [audits/task8_smoke_eval.md](./audits/task8_smoke_eval.md)):**
- **Vector-only search (no keyword index):** Tools as Graphs still beats History-Boosted Flat Search by **+18.0 percentage points** on `GraphSyn` (`36.3%` vs. `18.3%`) and **+7.7 percentage points** on `LoopTool-23k` (`34.0%` vs. `26.3%`) across all multi-tool tasks, and by **+21.7** / **+15.9 percentage points** on multi-step chains.
- **One graph query vs. repeated flat re-searching:** Even when Plain Flat Search is allowed to re-search after every tool call using intermediate results (averaging `1.84` search rounds and `1,972` prompt tokens on `GraphSyn`, or `1.16` rounds and `1,441` tokens on `LoopTool-23k`), a **single** TAG query still finds more complete tool chains (`41.3%` vs. `27.3%` on `GraphSyn`; `51.0%` vs. `29.0%` on `LoopTool-23k`) while sending fewer schema tokens (`1,053` and `1,277` tokens).
- **Zero-trace fallback (Schema-Only mode):** Even with *zero* historical traces—using only shared parameter names and tool categories in Relate—graph expansion still edges out Plain Flat Search (`+0.7` percentage points on `GraphSyn`, `+5.0` percentage points on `LoopTool-23k`).
- **Live query speed (500 warm queries on `Relate v1.6.0`, excluding query embedding inference):** Running the full vector search + graph expansion + gap-fill + staging pipeline takes **`17.4 ms` median / `18.6 ms` (95th percentile)** on `stores/graphsyn.rl` and **`21.5 ms` median / `27.4 ms` (95th percentile)** on `stores/looptool_23k.rl`. Adding keyword full-text search (hybrid mode) runs **`27.4 ms` median / `37.6 ms` (95th percentile)** on `GraphSyn` and **`33.0 ms` median / `45.3 ms` (95th percentile)** on `LoopTool-23k`.

### Dataset citations & attribution

We use the harmonized Qwen3-format release on Hugging Face and credit the upstream datasets we benchmark on:

- **Harmonized Corpus:** Dawei Zhang (2026), *To-Tool-Call Datasets: Unified Qwen3-Style Tool-Call Training Corpora* (Apache-2.0 dataset card; upstream sources retain their original licenses). Available at [huggingface.co/datasets/zhangdw/to-tool-call-datasets](https://huggingface.co/datasets/zhangdw/to-tool-call-datasets).
- **LoopTool-23k (`looptool_23k_messages.jsonl`):** [LoopTool-23k](https://huggingface.co/datasets/zhangkangning/LoopTool-23k) (ToolBench / RapidAPI-style multi-turn tool trajectories with category metadata).
- **GraphSyn (`graphsyn.jsonl`):** GraphSyn synthetic multi-step tool-graph rollouts included in `zhangdw/to-tool-call-datasets`.

```bibtex
@misc{to_tool_call_datasets2026,
  title        = {To-Tool-Call Datasets: Unified Qwen3-Style Tool-Call Training Corpora},
  author       = {Dawei Zhang},
  year         = {2026},
  howpublished = {Hugging Face Dataset},
  url          = {https://huggingface.co/datasets/zhangdw/to-tool-call-datasets}
}
```

---

## How it uses Relate

- **Storage mode:** **`single file`** (`.rl` portable bundles for shipping and serving; built offline in **`directory`** mode during ingestion)
- **Why this mode:**
  - **Single-file `.rl` bundles for zero-setup portability:** Each catalog ships as one self-contained `.rl` file (`stores/graphsyn.rl` at `45.1 MiB` and `stores/looptool_23k.rl` at `63.9 MiB`—both under GitHub's `100 MB` file limit). Nodes, 384-dimensional embeddings, vector and full-text search indexes, mined dataflow edges, and the graph ontology all travel in one file alongside the app and MCP server.
  - **Read-only serving over HTTP Query API v2:** At runtime, tool selection, Code-Mode compilation, and catalog auditing are strictly read-only. Our planner (`scripts/tag_planner.py`) launches one `relate serve --database <bundle>.rl --read-only --preview ontology` process per active store and sends parameterized Cypher over a persistent local HTTP connection (`POST /db/neo4j/query/v2`).
  - **Directory mode during offline builds, then `relate clone` to `.rl`:** In `Relate v1.6.0`, a `.rl` file allows one Relate process at a time and locks out readers during writes, whereas a directory store allows concurrent readers (`--read-only=live`) alongside a writer. So `scripts/ingest_mcp_graph.py` builds the graph inside an intermediate directory store (`stores/*_db/`, gitignored) and then runs `relate clone` to snapshot the portable `.rl` bundle.
  - **Why not `in memory`:** An in-memory store throws away the graph and precomputed embeddings on exit, forcing anyone cloning the repo to download `2.2 GB` of raw JSONL files and re-embed `36,000+` tools with PyTorch just to try the demo.

### What the graph connects (schema at a glance)

Both `.rl` stores register a self-describing **Ontology Spec `1.2.0`** (`CALL db.ontology.get('json')`), an exact cosine **vector index** over 384-dimensional `BAAI/bge-small-en-v1.5` tool embeddings (`FLOAT32`), and three **full-text search indexes** (with punctuation sanitization).

```text
(:Tool) -[:ACCEPTS]-> (:Param) -[:HAS_KEY]-> (:ParamKey) <-[:MENTIONS_PARAM_KEY]- (:Tool)
(:Tool) -[:EMITS]->   (:OutputKey) -[:FEEDS_PARAM]-> (:Param)
(:Tool) -[:FEEDS]->   (:Tool)        # Tool A's output value feeds Tool B's input
(:Tool) -[:FOLLOWED_BY]-> (:Tool)    # Tool B is called right after Tool A in the same turn
(:Tool) -[:CO_OCCURS]->   (:Tool)    # Tools used together in the same task (parallel peers)
(:Tool) -[:IN_DOMAIN]->   (:Domain)  # Shared API category or service namespace
```

**Why each relationship matters:**
- **`FEEDS` and `FEEDS_PARAM` (Dataflow):** Connects an upstream tool's output field to a downstream tool's input parameter. This lets Relate pull in missing prerequisite tools, detect unsatisfied required inputs via `NOT EXISTS`, and generate exact variable bindings (`upstream_out["hotel_id"] -> hotel_id`) for Code-Mode scripts.
- **`FOLLOWED_BY` and `CO_OCCURS` (Observed Usage):** Captures which tools follow one another vs. which tools run together in parallel. Keeping `CO_OCCURS` separate from `FEEDS` ensures parallel tools stay in the same execution wave instead of being forced to run one by one.
- **`ParamKey` and `Domain` (Zero-Trace Hubs):** Connects tools that share specific parameter concepts or API categories without creating dense all-to-all cliques, enabling cold-start discovery even when a tool has never been called before.

| Shipped Relate Bundle | File Size | Total Nodes / Edges | Tools | Input Params | Output Keys | Dataflow Edges (`FEEDS`: trace / total) | Sequence Edges (`FOLLOWED_BY`) | Parallel Co-Usage (`CO_OCCURS`) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| [`stores/graphsyn.rl`](./stores/graphsyn.rl) | `45.1 MiB` | `156,255` / `243,807` | `14,730` | `29,512` | `103,603` | `1,475` / `2,932` | `6,434` | `13,373` |
| [`stores/looptool_23k.rl`](./stores/looptool_23k.rl) | `63.9 MiB` | `203,019` / `366,094` | `21,468` | `42,083` | `126,467` | `800` / `22,908` | `1,319` | `10,602` |

---

## Setup and run

### Prerequisites
- **`Relate v1.6.0`** CLI installed on your `$PATH`:
  ```bash
  relate --version    # Expect: Relate v1.6.0
  ```
- **Python `3.12+`** and **`uv`** (or standard `pip`).

### Install (lightweight — no PyTorch required)

```bash
uv venv .venv
uv pip install --python .venv/bin/python mcp starlette uvicorn httpx numpy tiktoken
```

*(With standard `pip`: `python3 -m venv .venv && .venv/bin/pip install mcp starlette uvicorn httpx numpy tiktoken`.)*

### 1. Launch the interactive Web UI (fastest way to explore)

```bash
.venv/bin/python scripts/tag_demo_app.py --port 8080
```

Open **`http://127.0.0.1:8080`**, pick one of the 8 curated real-world scenarios (or type your own prompt), and click **Run TAG Plan**:
- Automatically starts read-only `relate serve` processes for both `.rl` bundles and shuts them down cleanly on `Ctrl+C`.
- Compares **Plain Flat Search**, **History-Boosted Flat Search**, and **Tools as Graphs** side-by-side, along with the dependency graph, generated Code-Mode Python skeleton, catalog health audit, and live Cypher trace.
- **Zero-PyTorch portability:** Curated scenarios ship with precomputed 384-dim query vectors so full vector + keyword + graph search runs out of the box. For custom typed prompts, the app uses a local `sentence-transformers` Python environment if available (`../.venv` or `TAG_EMBED_PYTHON`), and automatically falls back to live Relate full-text + graph traversal when PyTorch is absent.

### 2. Run the TAG MCP server (`stdio` or Streamable HTTP)

```bash
# stdio transport (for desktop/CLI MCP clients)
.venv/bin/python scripts/tag_mcp_server.py --transport stdio --dataset graphsyn

# Streamable HTTP transport
.venv/bin/python scripts/tag_mcp_server.py --transport http --port 8001 --dataset graphsyn
```

Exposes three MCP tools backed by the live `.rl` stores: `plan_tools` (Agent), `compile_codemode_skeleton` (Executor), and `audit_tool_graph` (Tool Author).

### 3. Inspect the Relate `.rl` stores directly (zero Python needed)

> **Note:** A `.rl` bundle accepts one Relate process at a time, so stop the Web UI or MCP server before querying the same file directly. Always put `--database` and `--read-only` *after* the Relate verb (`query` or `serve`).

```bash
# 1. See which upstream tool feeds 'Get Football Tournaments by Category'
relate query --database stores/graphsyn.rl --read-only \
  "MATCH (a:Tool)-[f:FEEDS]->(b:Tool {name: 'Get Football Tournaments by Category'}) RETURN a.name AS upstream, f.from_key, f.to_param, f.match_kind, round(f.confidence, 3) AS conf LIMIT 5"

# 2. Inspect the registered Ontology Spec 1.2.0 schema
relate query --database stores/graphsyn.rl --read-only --preview ontology \
  "CALL db.ontology.get('json') YIELD ontology RETURN ontology"

# 3. Find high-error bottleneck tools blocking downstream consumers
relate query --database stores/looptool_23k.rl --read-only \
  "MATCH (t:Tool)-[:FEEDS]->(dst:Tool) WHERE t.call_count >= 5 AND t.error_rate >= 0.30 RETURN t.name, round(t.error_rate, 2) AS err_rate, t.call_count, count(DISTINCT dst) AS blocked_tools ORDER BY blocked_tools DESC LIMIT 10"

# 4. Serve Relate's built-in MCP server directly over a .rl bundle
relate serve --database stores/graphsyn.rl --mcp 8000 --read-only --preview ontology
```

### 4. Rebuilding stores & re-running the evaluation (optional)

The shipped `.rl` bundles are ready to use as-is. If you download `graphsyn.jsonl` and `looptool_23k_messages.jsonl` from [zhangdw/to-tool-call-datasets](https://huggingface.co/datasets/zhangdw/to-tool-call-datasets) into `trace_datasets/to-tool-call-datasets/` and have a PyTorch + `sentence-transformers` environment (`../.venv`):

```bash
../.venv/bin/python scripts/precompute_embeddings.py --datasets graphsyn looptool_23k
.venv/bin/python scripts/ingest_mcp_graph.py --datasets graphsyn looptool_23k --overwrite
.venv/bin/python scripts/eval_tag.py --datasets graphsyn looptool_23k --limit 300 --latency-runs 500 --use-shortest
```

---

## Where the data lives

- **Shipped single-file Relate databases (tracked in Git, ready to query):**
  - [`stores/graphsyn.rl`](./stores/graphsyn.rl) — `45.1 MiB`, `14,730` tools, `156,255` nodes, `243,807` relationships, Ontology `1.2.0`.
  - [`stores/looptool_23k.rl`](./stores/looptool_23k.rl) — `63.9 MiB`, `21,468` tools, `203,019` nodes, `366,094` relationships, Ontology `1.2.0`.
- **Curated demo scenarios (tracked):**
  - [`demo/curated_scenarios.json`](./demo/curated_scenarios.json) — `71.5 KiB`, 8 real held-out tasks with precomputed 384-dim query vectors for instant zero-PyTorch demos.
- **Gitignored raw & intermediate files (reproducible offline):**
  - `trace_datasets/to-tool-call-datasets/*.jsonl` — Raw Hugging Face JSONL files (`2.2 GB`).
  - `cache/*_embeddings.npz` — Precomputed `BAAI/bge-small-en-v1.5` vector caches.
  - `stores/*_db/` — Intermediate Relate directory stores created prior to `relate clone`.

---

## Quick glossary (mapping plain English to code & audit files)

If you browse the deeper technical specs or benchmark reports in `docs/`, `audits/`, or `scripts/`, here is what the internal shorthand means:

| Plain-English Term in This README | Internal Name in Code & Audits | What It Means |
|---|---|---|
| **Tools as Graphs** | `TAG` / `Trace-Enriched TAG` | Full graph-guided planner combining hybrid search + dataflow/usage traversal + gap fill + stage ordering. |
| **Plain Flat Search** | `FDR-Flat` (`Q1a`) | Flat Description Retrieval using only tool descriptions (no history, no graph). |
| **History-Boosted Flat Search** | `FDR-Trace` (`Q1c`) | Stronger flat baseline augmented with past call counts and co-used tool names (still no graph). |
| **Zero-Trace Graph Mode** | `Schema-Only TAG` (`Q1a + Q5`) | Graph retrieval using only declared input parameter keys and tool categories (zero traces). |
| **Multi-Step Chains** | `Multi-Hop (L >= 2)` | Tasks requiring at least 2 sequential tool rounds (e.g., lookup ID first, then fetch details). |
| **Found Every Needed Tool** | `All Full@10` / `L>=2 Full@10` | Percentage of test tasks where *every* required tool appeared inside the top 10 retrieved tools. |
| **Found Required Data Producer** | `ProdCov Req@10` | When a retrieved tool has a required input produced by an upstream tool, how often that producer was also found. |
| **Cypher Query Pack** | `Q1`–`Q6` | `Q1` initial search · `Q2` bridge/co-usage expansion · `Q3` missing-input producer fill · `Q4` parallel/sequential staging & healthier swaps · `Q5` zero-trace schema peers · `Q6` catalog health audit. |
| **Code-Mode** | `compile_codemode_skeleton` | Generating an orchestration script (e.g., Python `asyncio.gather`) from the tool dependency graph (DAG) instead of round-trip LLM tool calls. |

**Further reading:** [repomap.md](./repomap.md) · [idea_proposal.md](./idea_proposal.md) · [plan.md](./plan.md) · [docs/tag_queries.md](./docs/tag_queries.md) · [docs/eval_protocol.md](./docs/eval_protocol.md) · [audits/task8_smoke_eval.md](./audits/task8_smoke_eval.md) · [DESIGN.md](./DESIGN.md)
