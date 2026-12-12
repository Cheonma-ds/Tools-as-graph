# Sub-Task 10.1: Plain-English System, Data & Graph Explainer

**Version:** `1.0`  
**AGY CLI Session ID:** `d8370603-1628-4e4c-abf7-9555bb9aac05`

## Changelog
- `1.0` — Created Sub-Task 10.1 plain-English system, dataset/trace-mining, Relate graph schema, Q1–Q6 overview, codebase dependency map, and glossary explainer.

---

## TAG in 60 Seconds

Normally, when an AI agent has access to thousands of tools, it picks them using **Flat Description Retrieval (FDR)**—essentially running text or vector search over a big flat list of tool descriptions ([idea_proposal.md](../idea_proposal.md#L5)). That works for a single tool lookup, but breaks down on multi-step work for three structural reasons ([plan.md](../plan.md#L40-L58)):

1. **Missing bridge tools:** A user asks for an end goal (*"Find my open pull requests in starred repos and post to #eng-updates"*), never mentioning intermediate helper tools like `get_current_user` or `list_channels`. Flat search misses those bridge tools.
2. **Hidden dataflow compatibility:** Tool descriptions tell you what parameters a tool accepts (`inputSchema`), almost never what fields it returns (`0%` `outputSchema` in real corpora). Flat search cannot tell whether Tool A actually produces the specific ID or key that Tool B requires.
3. **No execution order, parallelism, or reliability:** Flat search returns an unordered list. It does not know which calls depend on earlier calls, which calls can run in parallel, or which tools fail `30%+` of the time in practice.

**Tools as Graphs (TAG)** solves this by turning a flat tool catalog and historical agent execution traces into a single connected **Relate `v1.6.0`** graph ([plan.md](../plan.md#L109-L142); [docs/tag_queries.md](../docs/tag_queries.md#L17-L32)). Every tool becomes a `(:Tool)` node linked to its declared parameters (`(:Param)`, `(:ParamKey)`, `(:Domain)`) and to trace-mined dataflow (`(:OutputKey)`, `FEEDS_PARAM`, `FEEDS`), sequence (`FOLLOWED_BY`), and co-occurrence (`CO_OCCURS`) edges. Everything—schemas, `384`-dim embeddings, and mined trace statistics—ships inside a single portable `.rl` database file serving three consumers:

- **The Agent** (selecting complete multi-hop tool chains via `Q1`–`Q4` / `Q5`),
- **The Code-Mode Executor** (compiling parallel vs. sequential execution stages with typed output→input bindings), and
- **The Tool Author** (auditing broken bottlenecks, uncalled dead-ends, and hot chains via `Q6`).

---

## 1. Project Timeline in 1 Page (Tasks 1–9)

| Task | Phase | Problem Solved & Key Outcome | Verified Reference |
|---|---|---|---|
| **Task 1** | Phase 1 (Data Audit) | Audited all 10 subsets of `zhangdw/to-tool-call-datasets` (`244,949` samples, `66,208` schemas). Discovered `0%` declared `outputSchema`, `~69%` generic `string` params, and `62.1%–75.7%` prompt-echo false positives in naive value matching. Selected `graphsyn.jsonl` and `looptool_23k_messages.jsonl`. | [plan.md](../plan.md#L13), [plan.md](../plan.md#L150-L152) |
| **Task 2** | Phase 1 (`FEEDS` Audit) | Manually audited 70 stratified `FEEDS` edges. Finalized `V1` exogenous subtraction (`96%` clean precision `48/50`; `95%` dropped-echo precision `19/20`), IDF + key-similarity confidence scoring, and scoped `schema_match` fallback. Measured `80.27%` (`graphsyn`) and `87.18%` (`looptool_23k`) strict train-to-eval `FEEDS` recall. | [plan.md](../plan.md#L12), [plan.md](../plan.md#L150-L152) |
| **Task 3** | Phase 1 (Eval Hygiene) | Audited catalog duplicates, multi-turn topic shifts (`row 615`), and binomial `error_rate` variance (`3.29x`–`4.25x`). Finalized the dual-level Relate schema, user-turn episode evaluation units, Exact + Intent-Equivalent scoring, and `docs/tag_queries.md` / `docs/eval_protocol.md`. | [plan.md](../plan.md#L11), [repomap.md](../repomap.md#L60) |
| **Task 4** | Phase 1 (Relate Surface) | Verified Relate CLI (`v1.5.0`), HTTP Query API v2 (`POST /db/neo4j/query/v2`), `--mcp stdio\|PORT`, `--read-only=live` (directory-only), `relate clone` (`.rl`), and Ontology `1.1.0` on a 500-tool smoke store (`1.34–6.04 ms` warm P50/P95). | [plan.md](../plan.md#L10), [plan.md](../plan.md#L149) |
| **Task 5** | Phase 1 (Pre-Build Audit) | Closed 9 pre-build design/scale issues: fixed `FDR-Flat` trace leakage & fulltext Lucene sanitization (`Q1a`/`Q1b`/`Q1c`), redesigned zero-trace `Q5` around `ParamKey` + `MENTIONS_PARAM_KEY` + `Domain`, added within-episode `CO_OCCURS` + bidirectional `Q2`, proved `UNWIND` index seeks + native `FLOAT32` vectors (`3.4x` faster scan), pinned `BAAI/bge-small-en-v1.5` (`384`-dim), verified `96.4%`/`95.7%` `required` param prevalence, and planned Phase 5. | [plan.md](../plan.md#L9), [plan.md](../plan.md#L153) |
| **Task 6** | Phase 2 (Ingestion) | Upgraded to **Relate `v1.6.0`**, updated Ontology to `1.2.0` (requiring `"type"` on every relationship), locked explicit `vector.quantization.type: 'NONE'` (avoiding `v1.6.0`'s `BINARY` default), implemented `tag_common.py`, `precompute_embeddings.py`, and `ingest_mcp_graph.py`, and built/verified `stores/graphsyn.rl` and `stores/looptool_23k.rl`. | [plan.md](../plan.md#L8), [docs/tag_queries.md](../docs/tag_queries.md#L11) |
| **Task 7** | Phase 3 (Eval Harness) | Built `scripts/eval_tag.py` implementing Regime 1 (`FDR-Flat`, `FDR-Trace`, `Schema-Only TAG`, `Trace-Enriched TAG`), Regime 2 (`FDR-Iterative`), and 500-query warm Relate latencies; ran initial `N=100` smoke verification. | [plan.md](../plan.md#L7-L8), [repomap.md](../repomap.md#L64) |
| **Task 8** | Phase 3 (Logic Fixes) | Fixed four retrieval/ranking flaws surfaced by Task 7 (`Q1b` trace-aligned seeds without destructive seed `error_rate` penalty, weighted consensus + `query_sim`-conditioned `Q2`/`Q5`, score-aware fusion, and duplicate-only `Q4` swaps). Verified `Strong Go` gains on `N=300` strided episodes (`+7.7` to `+18.0 pp` `All Full@10`, `+14.5` to `+22.7 pp` `L>=2 Full@10`, `18.64 / 27.36 ms` warm P95). | [plan.md](../plan.md#L7-L8), [docs/tag_queries.md](../docs/tag_queries.md#L9) |
| **Task 9** | Phase 5 (Prototype) | Extracted shared `scripts/tag_planner.py` (3-tier embedder, Code-Mode DAG compiler, `Q6` health auditor), built `scripts/tag_mcp_server.py` (`mcp 2.x`), `scripts/tag_demo_app.py` (Nordic Plum Web UI + `DESIGN.md`), `demo/curated_scenarios.json` (`8` presets), rewrote `README.md`, and shipped `stores/*.rl`. | [plan.md](../plan.md#L7), [plan.md](../plan.md#L187-L192) |

### Four Upfront Corrections to the Original Proposal

Before writing production code, four assumptions in [idea_proposal.md](../idea_proposal.md) failed empirical checks and were corrected ([plan.md](../plan.md#L21-L33)):

| Original Assumption in `idea_proposal.md` | Reality Found in Audit | Fix Implemented in TAG |
|---|---|---|
| *"The types already exist in every MCP tool's JSON Schema"* (assumed rich `outputSchema` + distinct types) | **`0 / 66,208`** schemas declare `outputSchema`, and **`68.6%–69.4%`** of input params are generic `string`s | Treat `outputSchema` as optional; mine `EMITS` keys and `FEEDS` dataflow from `<tool_response>` JSON using `V1` exogenous subtraction |
| Anchor on `ox-alpha/traces` and `LiveMCPBench` | `ox-alpha/traces` has only **4 tools** (`61%` `bash`); `LiveMCPBench` has only **95 tasks** across 527 tools | Anchor on `zhangdw/to-tool-call-datasets` (`graphsyn.jsonl` and `looptool_23k_messages.jsonl`) for protocol-agnostic JSON schema + trace evaluation |
| Portable `.cl` files and in-process Python bindings (`relate-python`) | Installed engine is **`Relate v1.6.0`** CLI using **`.rl`** bundles; `relate-db`/`maturin` Python bindings are absent | Ship portable `.rl` bundles (and `_db/` directory stores for `--read-only=live`); query persistently over loopback `relate serve --http` (`httpx`) or `--mcp` |
| Evaluate broadly on trace corpora without explicit turn/split boundaries | Mining edges from an eval trace causes leakage, and multi-turn chats switch topics mid-conversation (`row 615`) | Strict `row_idx % 5` conversation split (80% train / 20% eval), user-turn episode slicing, Exact + Intent-Equivalent scoring, and separate Schema-Only vs. Trace-Enriched tracks |

### What Phase 4 Skipped and Why

Phase 4's full-split evaluation sweep (`4,971` multi-tool eval episodes in `graphsyn`; `4,247` in `looptool_23k`) was **intentionally deferred/skipped** after Task 8's `N=300` strided verification satisfied every `Strong Go` criterion in [plan.md](../plan.md#L173-L174) and [plan.md](../plan.md#L199). That decision prioritized building the Phase 5 live MCP server and Web UI before the hackathon deadline. *(Whether `N=300` leaves meaningful statistical uncertainty on smaller sub-cohorts is audited separately in Sub-Task `10.2`.)*

---

## 2. Dataset, Splitting & `V1` Trace-Mining Explainer

### What the Two Primary Datasets Contain

Both datasets come from `zhangdw/to-tool-call-datasets` in Qwen3 chat-trace format ([scripts/tag_common.py](../scripts/tag_common.py#L518-L555)):
- A `system` message listing `<tools>` JSON definitions (`name`, `description`, `parameters`, and optional `category`),
- Alternating `user` human prompts and `<tool_response>` JSON payloads, and
- `assistant` turns containing `<tool_call>` blocks (`name` + JSON `arguments`).

| Property | `graphsyn.jsonl` (`stores/graphsyn.rl`) | `looptool_23k_messages.jsonl` (`stores/looptool_23k.rl`) | Source |
|---|---|---|---|
| **Conversations** | `78,444` (`41.0%` multi-tool) | `23,040` (`77.9%` multi-tool) | [plan.md](../plan.md#L28) |
| **Unique Tool Schemas (`name#hash`)** | `14,730` (zero name collisions) | `21,468` (includes schema variants) | [plan.md](../plan.md#L28), [tag_common.py](../scripts/tag_common.py#L62-L63) |
| **Category / OutputSchema / String Params** | No `category`, `0%` `outputSchema`, `68.6%` `string` | Has `category`, `0%` `outputSchema`, `69.4%` `string` | [plan.md](../plan.md#L28), [plan.md](../plan.md#L151) |
| **JSON-Parseable `<tool_response>`s** | `100.0%` | `100.0%` | [plan.md](../plan.md#L151) |
| **Parallel Turns** | `17,202` | `13,372` | [plan.md](../plan.md#L28) |
| **Tools in `>= 3` Tasks / w/ Output Keys** | `11,494` / `9,475` | `8,190` / `9,258` | [plan.md](../plan.md#L152) |
| **`V1` Train `FEEDS` Obs / Keyed Edges** | `7,811` obs / `1,969` edges (`80.27%` eval recall) | `2,930` obs / `952` edges (`87.18%` eval recall) | [plan.md](../plan.md#L152) |
| **Multi-Tool Eval Episodes (`L >= 2`)** | `4,971` (`2,300` multi-hop `L >= 2`) | `4,247` (`546` multi-hop `L >= 2`) | [plan.md](../plan.md#L174) |
| **Eval Seen-Tool Rate (`>=1` / `>=3` in train)** | `97.5%` / `88.1%` | `92.6%` / `81.4%` | [plan.md](../plan.md#L32) |
| **Shipped `.rl` Bundle Size** | `45.07 MB` | `63.86 MB` | [repomap.md](../repomap.md#L71-L72) |

### Why the Other 8 Subsets (and Initial Candidates) Were Dropped

- **`ox-alpha/traces` & `LiveMCPBench`:** Only 4 tools (`61%` `bash`) in `ox-alpha`; only 95 tasks across 527 tools in `LiveMCPBench`—too tiny to mine edges or evaluate retrieval at scale ([plan.md](../plan.md#L27)).
- **Tiny catalogs (`tau_train`: 16 tools, `apigen_mt_5k`: 26 tools, `hardgen_bfcl_multi_turn`: 130 tools):** Below the scale where flat search breaks ([plan.md](../plan.md#L28)).
- **Missing `<tool_response>` payloads (`xlam`, `when2call`, `toolace`, `glaive`):** Contain tool calls without execution responses, making runtime output key and `FEEDS` mining impossible ([plan.md](../plan.md#L28)).
- **One-off synthetic tool churn (`buttoninstruct`):** Only `2.3%` of eval tools appeared `>= 3` times in training traces ([plan.md](../plan.md#L28)).

### Strict `row_idx % 5` Train/Eval Split & User-Turn Episodes

`parse_corpus_split` ([scripts/tag_common.py](../scripts/tag_common.py#L502-L1071)) enforces a strict wall between the static tool catalog and learned trace behavior:

1. **Global Catalog vs. Train-Only Traces:** Every tool schema declared in any row's `system` prompt is registered into the global catalog (`Tool`, `Param`, `ParamKey`, `Domain`), deduplicated by `make_tool_id(name, canonical_schema_hash)` ([tag_common.py](../scripts/tag_common.py#L435-L499)). That mirrors real registries where cold-start tools exist in the catalog before any trace logs arrive. By contrast, **every trace signal**—`call_count`, `error_rate`, `trace_text`, `OutputKey`, `EMITS`, `FEEDS_PARAM`, `FEEDS`, `FOLLOWED_BY`, and `CO_OCCURS`—is mined **only** from `split_bucket(row_idx) == "train"` (`row_idx % 5 != 0`, 80% of conversations). Held-out rows (`row_idx % 5 == 0`, 20%) generate only `eval_episodes` with zero writes back to the graph ([tag_common.py](../scripts/tag_common.py#L533-L554), [tag_common.py](../scripts/tag_common.py#L905-L908)).
2. **Why User-Turn Episodes Replaced Whole Conversations:** Multi-turn trajectories in `looptool_23k` often switch topics completely when the user sends a new prompt (`row 615`). Mining `FOLLOWED_BY` across that boundary created a `24x` cross-topic edge blowup ([docs/tag_queries.md](../docs/tag_queries.md#L30)). Therefore, `_flush_episode()` resets `FOLLOWED_BY` and `CO_OCCURS` at every new human `user` message ([tag_common.py](../scripts/tag_common.py#L621-L681)). *(Note on `FEEDS` across turns: within a single conversation, `prior_resps`, `prompt_lowers`, and `prior_args` persist across turns so later turns can link back to earlier tool outputs in the same chat while subtracting all prior user prompts and arguments—[tag_common.py](../scripts/tag_common.py#L609-L615), [tag_common.py](../scripts/tag_common.py#L670-L718)).*
3. **Eval Episode Format:** `_extract_conv_episodes_with_meta` keeps every user-turn episode with `>= 2` distinct catalog tools ([tag_common.py](../scripts/tag_common.py#L981-L983)). Follow-up turns (`t_idx > 0`) append `[Prior active tools: ...]` to `query_text`, and `iter_queries` incrementally adds round-by-round used tool names and response leaf keys so Regime 2 (`FDR-Iterative`) can be benchmarked fairly ([tag_common.py](../scripts/tag_common.py#L985-L1017)).

### How `V1` Exogenous-Subtracted `FEEDS` Mining Recovers Dataflow Without `outputSchema`

Without `outputSchema`, how do you know Tool A's output feeds Tool B's input? Naive value matching asks: *"Did a value returned by Tool A later appear in Tool B's arguments?"* The catch is **prompt echoes**: if the user asks *"Check stock price and news for AAPL"*, both `get_price(symbol="AAPL")` and `get_news(ticker="AAPL")` echo `"AAPL"` from the user's prompt. In Task 1, **62.1%–75.7%** of naive value matches were prompt-echo false positives ([plan.md](../plan.md#L26)).

`V1` mining ([tag_common.py](../scripts/tag_common.py#L653-L881)) solves this in five steps:

1. **Extract response schemas (`EMITS`):** Parse every non-error JSON `<tool_response>` up to depth 5 (`extract_output_key_types`, [tag_common.py](../scripts/tag_common.py#L242-L267)) to register `OutputKey` nodes and inferred JSON types.
2. **Collect candidate scalar flows:** Record scalar strings/numbers of length `4..120` (excluding booleans) from non-error prior responses (`prior_resps`, earliest producer wins, `pkey != tkey`) whenever the exact value later appears in Tool B's `<tool_call>.arguments` ([tag_common.py](../scripts/tag_common.py#L663-L709)).
3. **Subtract exogenous inputs (`V1` filter):** Discard the match if the value is generic boilerplate (`EXPANDED_BOILERPLATE`) or appeared anywhere in earlier user prompts or earlier tool arguments (`is_exogenous_v1`), checked using both word-boundary matching (`(?<!\w)v(?!\w)`) and separator normalization (`[-_./:]+ -> " "`, catching e.g. `"2024-05-01"` vs. `"2024 05 01"`) ([plan.md](../plan.md#L160); [tag_common.py](../scripts/tag_common.py#L710-L713)). What survives is genuinely new data minted inside Tool A's output (e.g., `{"issue_key": "ENG-402"}` returned by `get_build_logs` and passed into `update_jira_issue`).
4. **Score confidence with rarity + key similarity:** Compute `val_df` across training rows (`idf = log((train_samples + 1) / (df + 1))`) and parameter name similarity `ks = key_similarity(from_key, to_param)`, then combine them into `confidence = (1 - exp(-cnt / 2)) * (0.65 * min(1, mean_idf / 6.0) + 0.35 * ks)` ([tag_common.py](../scripts/tag_common.py#L714-L717), [tag_common.py](../scripts/tag_common.py#L771-L778)). Rare IDs get high confidence; common placeholders get down-weighted instead of hard-dropped.
5. **Materialize dual-level edges + scoped `schema_match` fallback:** Write both parameter-level `(:OutputKey)-[:FEEDS_PARAM]->(:Param)` and tool-level strongest-pair `(:Tool)-[:FEEDS]->(:Tool)` (`match_kind: 'value_flow'`). For pairs that already co-occur in `FOLLOWED_BY` or share a small (`<= 40` tools) `api_prefix`/`namespace` `Domain` without a `value_flow` edge, emit a conservative `schema_match` edge (`count = 0`, non-generic keys with `key_sim >= 0.85`, capped at `confidence <= 0.35`) ([tag_common.py](../scripts/tag_common.py#L822-L881)).

---

## 3. Visual Graph Schema, Relate DDL & Edge Meanings

TAG stores a **dual-level + schema-hub graph** in Relate `v1.6.0` ([docs/tag_queries.md](../docs/tag_queries.md#L17-L78); [scripts/ingest_mcp_graph.py](../scripts/ingest_mcp_graph.py#L38-L58)):

```mermaid
flowchart LR
    subgraph SchemaLayer["Zero-Trace Schema Layer (Always Available)"]
        D["Domain (id, kind)"]
        T["Tool (id, name, schema_hash, category, search_text, embedding)"]
        P["Param (id, name, leaf_key, json_type, required)"]
        PK["ParamKey (id, leaf_key, df, is_generic)"]
        T -->|"IN_DOMAIN"| D
        T -->|"ACCEPTS"| P
        P -->|"HAS_KEY"| PK
        T -->|"MENTIONS_PARAM_KEY (df <= 50, non-generic)"| PK
    end

    subgraph TraceLayer["Train-Trace Layer (Mined Strictly From row_idx % 5 != 0)"]
        OK["OutputKey (id, key_path, leaf_key, inferred_type, coverage)"]
        T2["Tool (Consumer / Peer)"]
        P2["Param (Consumer Required Input)"]
        T -->|"EMITS"| OK
        OK -->|"FEEDS_PARAM (match_kind, count, mean_idf, key_sim, confidence)"| P2
        T -->|"FEEDS (from_key, to_param, match_kind, count, confidence)"| T2
        T -->|"FOLLOWED_BY (count, cond_prob, error_recovery)"| T2
        T <-->|"CO_OCCURS (count, cond_prob)"| T2
    end
```

### All 5 Node Types

| Node Label | Key Properties | Provenance | Plain-English Role |
|---|---|---|---|
| `Tool` | `id` (`name#schema_hash`), `name`, `schema_hash`, `category`, `description`, `search_text`, `trace_text`, `embedding` (`384`-dim `FLOAT32`), `call_count`, `error_rate`, `avg_latency_ms` | Schema fields global; `trace_text`, `call_count`, `error_rate` from train traces | Represents one deduplicated tool definition, carrying both flat text/vector search fields and train reliability stats ([ingest_mcp_graph.py](../scripts/ingest_mcp_graph.py#L380-L417)). |
| `Param` | `id`, `name`, `leaf_key`, `json_type`, `required`, `description` | Global schema | Represents one declared input parameter on a tool so `Q3` can test whether required inputs are satisfied ([ingest_mcp_graph.py](../scripts/ingest_mcp_graph.py#L419-L446)). |
| `ParamKey` | `id` (`leaf_key`), `leaf_key`, `df`, `is_generic` | Global schema | Shared parameter-concept hub (`user_id`, `repo_name`, etc.) enabling linear-edge zero-trace tool linking without $O(d^2)$ cliques ([tag_common.py](../scripts/tag_common.py#L557-L575)). |
| `OutputKey` | `id`, `key_path`, `leaf_key`, `inferred_type`, `coverage` | Train `<tool_response>` JSON (`0%` `outputSchema` in corpus) | Represents an observed JSON output field produced by a tool so dataflow can attach at the exact field level ([tag_common.py](../scripts/tag_common.py#L753-L790)). |
| `Domain` | `id`, `kind` (`'category'`, `'api_prefix'`, `'namespace'`) | Global schema | Groups tools sharing a `category`, `_for_<api>` suffix, or `.` / `/` namespace hub for cold-start peers and `Q4` alternative lookup ([tag_common.py](../scripts/tag_common.py#L210-L221)). |

### All 9 Relationship Types

| Relationship | Direction & Properties | Plain-English Meaning & Query Enabled |
|---|---|---|
| `ACCEPTS` | `(Tool)-[:ACCEPTS]->(Param)` | Connects a tool to each declared input parameter; `Q3` scans `{required: true}` params to find unsatisfied inputs ([docs/tag_queries.md](../docs/tag_queries.md#L230-L235)). |
| `HAS_KEY` | `(Param)-[:HAS_KEY]->(ParamKey)` | Normalizes a parameter's `leaf_key` onto a shared `ParamKey` hub so `Q5` can find tools sharing rare parameters ([docs/tag_queries.md](../docs/tag_queries.md#L311-L313)). |
| `MENTIONS_PARAM_KEY` | `(Tool)-[:MENTIONS_PARAM_KEY]->(ParamKey)` | Connects a tool whose `name`/`description` mentions a rare (`df <= 50`), non-generic parameter concept not in its own inputs—letting `Q5` link producers and consumers with zero trace history ([tag_common.py](../scripts/tag_common.py#L577-L588)). |
| `EMITS` | `(Tool)-[:EMITS]->(OutputKey)` | Records which JSON keys a tool was observed returning in training traces ([tag_common.py](../scripts/tag_common.py#L756-L790)). |
| `FEEDS_PARAM` | `(OutputKey)-[:FEEDS_PARAM {match_kind, count, mean_idf, key_sim, confidence}]->(Param)` | Links a producer's output field directly to a consumer's input parameter, powering `Q3` `NOT EXISTS` gap detection and Code-Mode argument wiring ([docs/tag_queries.md](../docs/tag_queries.md#L232-L251)). |
| `FEEDS` | `(Tool)-[:FEEDS {from_key, to_param, match_kind, count, confidence}]->(Tool)` | Summarizes the strongest `FEEDS_PARAM` edge between two tools so `Q2`, `SHORTEST 1`, and `Q4` can traverse tool-to-tool dataflow in milliseconds ([docs/tag_queries.md](../docs/tag_queries.md#L28-L29)). |
| `FOLLOWED_BY` | `(Tool)-[:FOLLOWED_BY {count, cond_prob, error_recovery, avg_gap_ms}]->(Tool)` | Captures directed round-to-round tool transitions mined strictly inside user-turn episodes, supporting `Q2` bridge expansion and `Q4` sequential edges ([tag_common.py](../scripts/tag_common.py#L719-L728), [tag_common.py](../scripts/tag_common.py#L883-L893)). |
| `CO_OCCURS` | `(Tool)-[:CO_OCCURS {count, cond_prob}]->(Tool)` | Captures tools invoked in the same training episode (`count / min(ep_freq[a], ep_freq[b])`), intentionally kept separate from `FEEDS`/`FOLLOWED_BY` so `Q2` can expand parallel siblings without `Q4` forcing them to run sequentially ([docs/tag_queries.md](../docs/tag_queries.md#L31); [tag_common.py](../scripts/tag_common.py#L895-L903)). |
| `IN_DOMAIN` | `(Tool)-[:IN_DOMAIN]->(Domain)` | Connects tools to shared category/API/namespace hubs for `Q5` zero-trace peer expansion and `Q4` healthy-alternative search ([docs/tag_queries.md](../docs/tag_queries.md#L269), [docs/tag_queries.md](../docs/tag_queries.md#L301)). |

### Relate `v1.6.0` Indexes, Constraints & Ontology

`scripts/ingest_mcp_graph.py` creates `5` `UNIQUE` constraints (`tool_id_uniq`, `param_id_uniq`, `outkey_id_uniq`, `domain_id_uniq`, `paramkey_id_uniq`) **before** inserting edges via `UNWIND $rows AS r` so every edge `MATCH` performs an index seek instead of a scan, plus `3` secondary property indexes (`tool_name_idx`, `param_leaf_idx`, `outkey_leaf_idx`) ([ingest_mcp_graph.py](../scripts/ingest_mcp_graph.py#L38-L47), [ingest_mcp_graph.py](../scripts/ingest_mcp_graph.py#L358-L565)). It builds four search indexes (`tool_vec` with `384`-dim `FLOAT32` cosine and explicit `` `vector.quantization.type`: 'NONE' ``, `tool_ft` on `[t.search_text]`, `tool_trace_ft` on `[t.search_text, t.trace_text]`, and `param_ft` on `[p.name, p.description]`) ([ingest_mcp_graph.py](../scripts/ingest_mcp_graph.py#L49-L58)), registers the Ontology `1.2.0` contract (`tag-tool-graph`) via `CALL db.ontology.set($doc)` ([tag_common.py](../scripts/tag_common.py#L140-L207)), clones the directory store into a portable `.rl` file via `relate clone`, and verifies exact counts and `Q1`–`Q6` queries against the read-only `.rl` bundle ([ingest_mcp_graph.py](../scripts/ingest_mcp_graph.py#L134-L326), [ingest_mcp_graph.py](../scripts/ingest_mcp_graph.py#L580-L597)).

---

## 4. High-Level Query Pack Overview (`Q1a/b/c`, `Q2`–`Q6`)

All queries are documented in [docs/tag_queries.md](../docs/tag_queries.md#L81-L362) and sanitize user text to alphanumeric/underscore tokens (`sanitize_ft_query`) before hitting Lucene fulltext indexes (falling back to vector-only branches on empty tokens).

| Query | Inputs | What Relate Does | Outputs Returned | Used By (Mode & Consumer) |
|---|---|---|---|---|
| **`Q1a-vec` / `Q1a-hybrid`** | `$query_vec` (+ `$safe_query_text` in hybrid) | Zero-trace vector (`tool_vec`) and/or flat fulltext (`tool_ft`) search over `Tool.search_text` | Top-$N$ `(tool_id, name, seed_score)` with zero trace data | `FDR-Flat` & `Schema-Only TAG` (Agent baseline) |
| **`Q1b`** | `$query_vec`, `$safe_query_text`, `$freq_alpha` | Vector (`tool_vec`) + trace-enriched fulltext (`tool_trace_ft`) boosted by `log(1 + call_count)` | Top-80 candidate seeds `(tool_id, name, error_rate, call_count, seed_score)` | `Trace-Enriched TAG` seed stage (Agent) |
| **`Q1c`** | `$query_vec`, `$safe_query_text`, `$freq_alpha` | Identical scoring to `Q1b`, returning top-$k$ directly with zero graph expansion | Ranked flat top-$k$ `(tool_id, name, fdr_trace_score)` | `FDR-Trace` steelman baseline (Agent baseline) |
| **`Q1*_FT` / `Q2_EXPAND_FT`** | `$safe_query_text` / `$seeds` (no vector) | Portable fulltext-only fallback when no `384`-dim query vector is available on a judge machine | Seed candidates + graph-expanded bridges | Live runtime fallback (Agent) |
| **`Q2` + `Q2 SHORTEST 1`** | Weighted top-8 `$seeds`, `$query_vec` | `UNWIND $seeds` + `CALL (seed) { UNION ALL }` across 1–2 hop upstream `FEEDS\|FOLLOWED_BY`, 1-hop downstream, and 1-hop `CO_OCCURS`, conditioned on `query_sim`; optional `SHORTEST 1` with predicate pushdown | Ranked bridge candidates `(tool_id, bridge_score, seed_support, query_sim)` or shortest path | `Trace-Enriched TAG` expansion (Agent) |
| **`Q3`** | `$selected_ids` | `NOT EXISTS` check on `{required: true}` `Param`s missing an in-set `FEEDS_PARAM` supplier; retrieves top outside producers | `(target_tool, missing_param, candidate_producers)` for tail gap injection & bindings | `Trace-Enriched TAG` (Agent + Code-Mode Executor) |
| **`Q4`** | `$selected_ids` | Computes `in_deg` over induced `FEEDS` (`COUNT {}`), fetches `FEEDS\|FOLLOWED_BY` `out_edges`, and finds healthier domain peers (`sim >= 0.92`, `err + 0.15 < t.error_rate`) | `(tool_id, in_deg, exec_stage, out_edges, healthier_alts)` | `Trace-Enriched TAG` (Agent + Code-Mode Executor) |
| **`Q5`** | Weighted zero-trace `$seeds`, `$query_vec` | `CALL (seed) { UNION ALL }` across `Domain` peers, `MENTIONS_PARAM_KEY`, and shared non-generic `ParamKey`s, conditioned on `query_sim` | Ranked zero-trace structural peers `(peer_id, cold_start_score, reasons)` | `Schema-Only TAG` (Agent cold-start mode) |
| **`Q6` (4 queries)** | None (catalog-wide) | Queries high-error bottlenecks (`FEEDS` out-degree + `error_rate >= 0.30`), uncalled/isolated tools, hot `FEEDS\|FOLLOWED_BY` chains (`count >= 3`), and `GRAPH COUNTS` | Structured catalog health tables | Tool Author (`audit_tool_graph`) |

**How consumers map to queries:**
- **Agent (`plan_tools`):** Compares flat baselines (`Q1a` = `FDR-Flat`, `Q1c` = `FDR-Trace`), zero-trace schema graph (`Q1a + Q5` = `Schema-Only TAG`), and full trace-enriched graph (`Q1b + Q2 + Q3 + Q4` = `Trace-Enriched TAG`).
- **Executor (`compile_codemode_skeleton`):** Consumes `Q4` topological stages (`in_deg = 0` parallel Batch 0 vs. sequential Batch 1+) and `Q3`/`FEEDS_PARAM` field bindings (`from_key -> to_param`) to emit typed parallel/sequential orchestration skeletons.
- **Tool Author (`audit_tool_graph`):** Runs `Q6` directly against the `.rl` store to pinpoint failing bottlenecks, dead-end tools, and hot chains worth fusing.

*(Deep mathematical formulas, fusion weights, and empirical loss analysis of `Q1`–`Q5` are covered in **Sub-Task 10.3**.)*

---

## 5. Codebase Dependency Map & Jargon-Free Glossary

```mermaid
flowchart TD
    Audits["scripts/audit_*.py and eval_feeds_refinements.py (parsing, V1 exogenous filter, key_similarity)"] --> Common["scripts/tag_common.py (corpus split, V1 trace miner, Ontology 1.2.0, RelateClient)"]
    Common --> Precompute["scripts/precompute_embeddings.py (uses parent ../.venv GPU PyTorch for BGE-v1.5)"]
    Precompute --> Cache["cache/*.npz (384-dim FLOAT32 tool & eval query vectors)"]
    Common --> Ingest["scripts/ingest_mcp_graph.py (builds stores/*_db, indexes, Ontology 1.2.0)"]
    Cache --> Ingest
    Ingest --> Clone["relate clone -> stores/*.rl (graphsyn.rl, looptool_23k.rl)"]
    Clone --> Serve["relate serve --http (Relate v1.6.0 persistent HTTP v2)"]
    Serve --> Planner["scripts/tag_planner.py (shared retrieval, Code-Mode compiler, Q6 auditor)"]
    Scenarios["demo/curated_scenarios.json (8 cached query presets)"] --> Planner
    EmbedWorker["Optional ../.venv --embed-worker (custom live BGE embeddings; falls back to FT)"] --> Planner
    Planner --> Eval["scripts/eval_tag.py (Regime 1, Regime 2, warm latency benchmarks)"]
    Planner --> MCP["scripts/tag_mcp_server.py (mcp 2.x stdio / streamable-http)"]
    Planner --> WebUI["scripts/tag_demo_app.py (Starlette + Uvicorn Web UI, styled by DESIGN.md)"]
```

### Why the Codebase Is Split Into Three Runtime Layers

On this `9.7 GiB` RAM / `8 GB` VRAM WSL host, running PyTorch (`BAAI/bge-small-en-v1.5`) in the same process as `Relate v1.6.0` risks memory pressure ([AGENTS.md](../AGENTS.md#L71), [plan.md](../plan.md#L156)). TAG therefore isolates heavy ML into offline `scripts/precompute_embeddings.py` (`cache/*.npz`) and keeps the runtime `TAG/.venv` lightweight (zero `torch`/`sentence-transformers`, [AGENTS.md](../AGENTS.md#L86-L100)). At runtime, `scripts/tag_planner.py` acts as the single shared engine behind evaluation (`eval_tag.py`), MCP (`tag_mcp_server.py`), and the Web UI (`tag_demo_app.py`), connecting persistently to `relate serve --http` over loopback.

### Jargon-Free Glossary

| Term / Acronym | Plain-English Meaning |
|---|---|
| **TAG (`Tools as Graphs`)** | Representing tools, their parameters, and mined usage/dataflow dependencies as a queryable Relate graph instead of a flat list. |
| **`FDR-Flat` (`Q1a`)** | Flat Description Retrieval baseline using only tool names/descriptions/param names (`search_text`) with zero trace history and zero graph edges. |
| **`FDR-Trace` (`Q1c`)** | "Steelman" flat baseline: still zero graph traversal, but enriched with training co-occurrence text (`trace_text`) and call-frequency boosting (`call_count`) so TAG cannot win simply by peeking at popularity. |
| **`FDR-Iterative` (Regime 2)** | Simulates an agent re-running flat search (`Q1a`) after every execution round using newly discovered tool names and response keys (`1` round-trip for TAG vs. `L` round-trips for `FDR-Iterative`). |
| **`Schema-Only TAG` (`Q1a + Q5`)** | Graph retrieval for brand-new/cold-start tools with zero trace history, connecting tools via shared `Domain`s and rare `ParamKey`s. |
| **`Trace-Enriched TAG` (`Q1b + Q2–Q4`)** | Full TAG pipeline combining trace-aligned seed search (`Q1b`), 1–2 hop graph bridge expansion (`Q2`), missing-producer injection (`Q3`), and DAG batching/health checks (`Q4`). |
| **`Q1a` / `Q1b` / `Q1c` / `Q2`–`Q6`** | The standardized Relate Cypher query pack: `Q1*` = seed search, `Q2` = bridge expansion, `Q3` = missing-input gap repair, `Q4` = execution batching & healthier swaps, `Q5` = cold-start schema graph, `Q6` = catalog health audit. |
| **`FEEDS` vs. `FEEDS_PARAM`** | `FEEDS_PARAM` is field-level (`Tool A`'s `OutputKey` feeds `Tool B`'s specific `Param`). `FEEDS` is its strongest tool-to-tool summary edge for fast multi-hop traversal. |
| **`FOLLOWED_BY` vs. `CO_OCCURS`** | `FOLLOWED_BY` is directed round-to-round order (`A` ran before `B`). `CO_OCCURS` is unordered same-episode pairing (`A` and `B` appeared together), keeping parallel peers parallel. |
| **`ParamKey` & `MENTIONS_PARAM_KEY`** | Normalized parameter names (`repo_id`, `issue_key`) extracted from schemas; `MENTIONS_PARAM_KEY` links tools whose descriptions mention another tool's rare parameter name. |
| **`OutputKey` & `EMITS`** | Inferred JSON response field paths mined from training `<tool_response>` payloads because `0%` of schemas declared `outputSchema`. |
| **`V1` Exogenous Subtraction** | Filtering out output-to-input value matches that actually came from the user's prompt, prior tool arguments, or boilerplate (`62%–76%` false-positive reduction). |
| **`value_flow` vs. `schema_match`** | `value_flow` = proven runtime scalar reuse from `A`'s output to `B`'s input; `schema_match` = conservative name-similarity (`>= 0.85`, capped `<= 0.35`) fallback restricted to `FOLLOWED_BY` or small domain pairs. |
| **User-Turn Episode** | One user request and the assistant's resulting tool-call round(s) before the next human turn—used to prevent cross-topic graph leakage (`row 615`). |
| **`L >= 2` (Multi-Hop Cohort)** | Episodes requiring two or more sequential assistant rounds (where downstream calls depend on earlier tool results—TAG's primary multi-hop testbed). |
| **`D_t` / Producer Coverage (`ProdCov`)** | Evaluation subset where an episode contains a real `V1` dataflow dependency, measuring whether the retriever surfaced the required upstream producer tool. |
| **Exact Tool ID vs. Intent-Equivalent** | Exact ID matches `name#schema_hash`; Intent-Equivalent also credits near-duplicate schema variants sharing identical `(name, sorted params, normalized description)`. |
| **`in_deg` & `Batch 0`** | `in_deg` is how many selected tools feed into a tool inside the `FEEDS` subgraph; `in_deg = 0` tools form `Batch 0` and can execute in parallel immediately. |
| **Code-Mode** | Anthropic's *Code Execution with MCP* pattern where an agent writes one Python/JS orchestration script over tools instead of making slow round-trip tool calls. |
| **`.rl` Bundle vs. `_db/` Directory Store** | `.rl` is a portable single-file Relate database snapshot created by `relate clone`; `_db/` is an expanded folder store supporting concurrent `--read-only=live` WAL tailing. |
| **`UNWIND` Seek** | Rewriting `WHERE t.id IN $ids` into `UNWIND $ids AS id MATCH (t:Tool {id: id})` so Relate uses `UNIQUE` constraint index seeks instead of full scans (`~100x` speedup). |
| **Ontology `1.2.0`** | Relate's self-describing schema metadata (`db.ontology.set`/`get`) letting MCP agents inspect node labels, properties, and relationship types before querying. |
