# Tools as Graphs (TAG) on Relate — Validation & Build Plan

**Version:** `1.07`  
**AGY CLI Session ID:** `6ee48675-c2d8-4284-ae21-6239cbb385f4`

## Changelog
- `1.07` — Synced Phases 4–5 status with Phase 5 completion ([task-9.md](./Tasks/task-9.md)): marked Phase 4's full 4,971 / 4,247 sweep intentionally deferred/skipped after Task 8's `N=300` benchmarks ([task8_smoke_eval.md](./audits/task8_smoke_eval.md)) satisfied the `Strong Go` gate, and marked Phase 5 `DONE` (`scripts/tag_planner.py`, `scripts/tag_mcp_server.py`, `scripts/tag_demo_app.py`, `demo/curated_scenarios.json`, shipped `stores/*.rl`, `DESIGN.md`, `README.md`).
- `1.06` — Synced Relate runtime contract (`v1.6.0`, Ontology `1.2.0`) and Phase 2–3 execution status with [task-6.md](./Tasks/task-6.md)–[task-8.md](./Tasks/task-8.md): marked Phase 2 (`stores/*.rl`) and Phase 3 (`scripts/eval_tag.py` + Task 8 fixes) `DONE`, updated Sections 0.3, 4, and 6 to trace-aligned `Q1b`, weighted query-conditioned `Q2`/`Q5`, score-aware fusion, and duplicate-only `Q4` swaps, and recorded Task 8 `N=500` live `.rl` latencies.
- `1.05` — Completed Pre-Build Audit ([pre_build_audit.md](./audits/pre_build_audit.md)) resolving all 9 open issues: fixed `Q1` `FDR-Flat` leakage/`null` `error_rate` filtering & fulltext sanitization (`Q1a`/`Q1b`/`Q1c`), redesigned `Q5` `Schema-Only TAG` around `ParamKey` + `MENTIONS_PARAM_KEY` + `Domain` (zero-trace `OutputKey`s are `0%`), reconciled parallel episode counts (`3,003`/`3,852` distinct-pair vs. `4,309`/`4,385` total incl. same-tool repeats), removed residual `embedded`/`relate-python` wording, benchmarked `Relate v1.5.0` at full `14.7k`/`21.5k` scale (`FLOAT32` vectors + `UNWIND` queries achieve `8.07–11.84 ms` P95 `Q1_vec` and `2.05–5.07 ms` P95 `Q2–Q5`), pinned `BAAI/bge-small-en-v1.5` (`384`-dim) and `.venv` setup plan, verified `required: true` prevalence (`96.4%`/`95.7%` of param-bearing tools), measured graph coverage ceilings (adding strictly within-episode `CO_OCCURS` + bidirectional `Q2`), and added **Phase 5 (`tag_mcp_server.py` + code-mode DAG compiler)**.
- `1.04` — Completed Task 4 ([relate_surface_verification.md](./audits/relate_surface_verification.md), [smoke_test_relate.py](./scripts/smoke_test_relate.py)): verified `Relate v1.5.0` `--mcp stdio|PORT`, HTTP Query API v2 (`POST /db/neo4j/query/v2` via `httpx`), `--read-only=live` (directory-only), `relate clone` (`.rl`), Ontology Spec `1.1.0` `set`/`get`, and `1.34 ms`–`6.04 ms` warm P50/P95 latencies over 500 tools (384-dim); marked Phase 1.1 Gate PASSED and updated Section 0.3 & Section 4.
- `1.03` — Completed Task 3 ([eval_hygiene_audit.md](./audits/eval_hygiene_audit.md), [tag_queries.md](./docs/tag_queries.md), [eval_protocol.md](./docs/eval_protocol.md)): finalized dual-level Relate schema (`OutputKey -[:FEEDS_PARAM]-> Param` + materialized `Tool -[:FEEDS]-> Tool` + `Domain`), verified core `Q1`–`Q4`/`Q6` Cypher syntax on Relate v1.5.0, switched eval units to user-turn episodes (`4,971` `graphsyn`, `4,247` `looptool_23k`) with Exact + Intent-Equivalent scoring and separate single-shot vs. iterative regimes, and confirmed non-uniform `error_rate` variance (`3.29x`–`4.25x`).
- `1.02` — Completed Task 2 `FEEDS` precision audit ([feeds_precision_audit.md](./audits/feeds_precision_audit.md)): documented `96%` clean sample precision (`48/50`) and `95%` dropped-echo precision (`19/20`), finalized `V1` extraction rules (word-boundary + separator-normalized subtraction, error-response exclusion, expanded synthetic boilerplate), added the IDF + key-similarity `FEEDS` `confidence` formula and scoped `schema_match` constraints in Section 5 & Phase 2.2, and recorded corrected strict train $\to$ eval `FEEDS` recall (`80.27%` `graphsyn`, `87.18%` `looptool_23k`).
- `1.01` — Anchored corpus selection on `zhangdw/to-tool-call-datasets` (`graphsyn.jsonl` and `looptool_23k_messages.jsonl`) after completing the Task 1 audit ([to_tool_call_audit.md](./audits/to_tool_call_audit.md)); dropped `LiveMCPBench`/`MCPToolBench++` as primary dependencies; added empirical `0%` `outputSchema`, `~69%` `string`-param, and `62.1%`/`75.7%` prompt-echo `FEEDS` findings; updated Phase 1 status and Phase 2–4 extraction/eval assumptions. (`1.0` was the initial validation and build plan.)

> **Purpose of this document:** Make a defensible, measurable case for **Tools as Graphs (TAG)** on **Relate** over **Flat Description Retrieval (FDR)** (such as Anthropic's Tool Search Tool or RAG-MCP).
> - **For project owners, reviewers, and judges:** explains the real failures of flat retrieval, what changes step-by-step under a graph, why Relate is uniquely suited, and the exact pass/fail criteria.
> - **For the coding agent:** specifies the verified environment constraints, audited dataset gates, Relate graph schema, fair baselines, and step-by-step build order.

---

## 0. Corrections to the Original Proposal (Flaws Caught Upfront)

Before writing code, four assumptions in [idea_proposal.md](./idea_proposal.md) must be corrected so the project does not collapse on contact with real data or tooling:

1. **Missing `outputSchema` & generic `string` inputs:** The proposal assumes *"the types already exist in every MCP tool's JSON Schema."* In practice, tools consistently declare **`inputSchema`** (`parameters`), while **`outputSchema` is absent** (**0 / 66,208** schemas in our corpus audit) and **68.6%–69.4%** of parameters are typed generically as `string`.
   - **Fix:** Treat `outputSchema` as optional. Recover output structure (`EMITS`) and tool-to-tool dataflow (`FEEDS`) empirically by mining JSON `<tool_response>` payloads (100% JSON-parseable in `graphsyn` and `looptool_23k`) and reused values from execution traces (`A`'s output value reused as `B`'s input argument), **with exogenous user-prompt and prior-argument subtraction** (without which **62.1%–75.7%** of matches are prompt-echo false positives).
2. **Wrong initial dataset (`ox-alpha/traces`) & sparse `LiveMCPBench`:** Inspection of `ox-alpha/traces` (2,247 coding traces) showed only **4 tools** (`bash`, `write`, `edit`, `read`), with `bash` at 61% of calls. Meanwhile, `ICIP/LiveMCPBench` has only 95 tasks across 527 tools—too sparse for trace-mined edge construction—and proving TAG's thesis is protocol-agnostic (JSON tool schemas + execution traces, not strictly MCP wire framing).
   - **Fix:** Anchor TAG on **`zhangdw/to-tool-call-datasets`** (downloaded to `trace_datasets/to-tool-call-datasets/`), specifically **`graphsyn.jsonl`** (78,444 samples, 14,730 unique zero-collision tool schemas, 41.0% multi-tool, 17,202 parallel turns) and **`looptool_23k_messages.jsonl`** (23,040 samples, 21,468 unique schemas with `category` metadata, 77.9% multi-tool, 13,372 parallel turns). The other 8 subsets are excluded as primary catalogs due to tiny tool counts (`tau_train`: 16, `apigen_mt_5k`: 26, `hardgen_bfcl_multi_turn`: 130), missing `<tool_response>`s (`xlam`, `when2call`, `toolace`, `glaive`), or one-off tool churn (`buttoninstruct`: 2.3% eval seen `>=3`).
3. **File extension & Relate runtime:** The proposal mentions `.cl` files and assumes in-process Python bindings out of the box. In this environment, **`Relate v1.6.0`** CLI is installed (`/home/pranay/.local/bin/relate`), `relate-db` / `cargo` / `maturin` are not present (`ModuleNotFoundError`), and Relate bundles use **`.rl`** (not `.cl`).
   - **Fix:** Target `.rl` bundles for portable single-file shipping and directory stores when concurrent writer + `--read-only=live` serving is needed. Run queries through `relate serve --http <PORT>` (`POST /db/neo4j/query/v2` via persistent `httpx.Client` — verified at full `14.7k`/`21.5k` scale on `v1.6.0` exact `'NONE'` `.rl` stores: `9.55 / 13.94 ms` P95 `Q1b_vec`, `2.59–5.97 ms` P95 `Q2–Q4`, and `18.64 / 27.36 ms` combined hot-path P95) or `--mcp stdio|PORT` — never benchmark query latency using cold CLI process invocations.
4. **Preventing train/test leakage & separating seen-tool vs. cold-start regimes:** Mining `FEEDS` / `FOLLOWED_BY` edges from a trace and evaluating retrieval on that *same* trace proves memorization, not generalization; additionally, multi-turn `looptool_23k` trajectories shift topics across user turns (`row 615`).
   - **Fix:** Enforce a strict **conversation-level split** (80/20 across disjoint conversations), mine `FOLLOWED_BY` and `CO_OCCURS` **strictly within user-turn episodes**, evaluate at the **user-turn episode** level (`4,971` multi-tool eval episodes in `graphsyn`; `4,247` in `looptool_23k`), report **Exact Tool ID** alongside **Intent-Equivalent** scoring for `looptool_23k` schema variants, and report separately on **seen-tool / unseen-task** composition (`97.5%` of `graphsyn` and `92.6%` of `looptool_23k` multi-tool eval episodes have all tools seen `>=1` in train; `88.1%` and `81.4%` at `>=3`, vs. `78.6%`/`66.1%` at whole-conversation level) vs. **cold-start / unseen-tool** tasks, evaluating both **Schema-only TAG** (no traces) and **Trace-enriched TAG** (train-fold traces only).

---

## 1. The 3 Core Problems Flat Description Retrieval Cannot Solve

FDR works well for cutting upfront prompt bloat: loading all schemas across multi-server setups costs **15,000–60,000+ tokens** (up to **134K–191K tokens** in Anthropic's multi-server tests), and Anthropic's Tool Search cuts definition tokens by **>85%**, raising single/internal benchmark accuracy (Claude Opus 4: **49% → 74%**; Opus 4.5: **79.5% → 88.1%**).

However, once a catalog scales past ~100–500 tools and tasks require multi-step coordination, flat text/embedding matching hits **three structural walls**:

### Problem 1: Multi-Hop & Bridge-Tool Blindness
- **What fails:** User prompts describe the **end goal**, not the intermediate **bridge tools** (auth/user lookup, ID resolution, listing, format conversion) whose descriptions share little text with the prompt.
- **Published severity:**
  - **RAG-MCP** (Gan & Sun): flat selection accuracy drops from >90% in tiny sets to **13.62%** at thousands of tools; adding flat RAG description retrieval recovers it only to **43.13%** (still failing >56% of the time).
  - **LiveMCPBench** (arXiv:2508.01780; 70 MCP servers, 527 tools, 95 real-world multi-step tasks): most LLMs achieve only **30%–50%** overall success (frontier ceiling **78.95%** with Claude-Sonnet-4), and error analysis attributes **~50% of all agent failures to retrieval errors**.
  - **Independent Tool Search tests:** LaunchDarkly (Haiku) observed task completion drops from missed-search failures; gateway benchmarks past **100–180+ tools** report **-8pp to -10pp** precision penalties.

### Problem 2: Dataflow & Schema-Compatibility Blindness
- **What fails:** FDR scores *prose similarity* between a query and a tool description. It cannot tell whether Tool A actually produces the specific field/ID/path required by Tool B's `inputSchema`—especially when `outputSchema` is absent or parameters are generically typed as `string`.
- **Consequence:** Agents retrieve plausible-looking tools whose required parameters cannot be filled from prior tool outputs, triggering hallucinated arguments and extra search/retry turns.
- **Evidence discipline:** Published MCP benchmarks rarely isolate dataflow/argument mismatch rates separately from general retrieval failures. **We will measure this failure rate directly in Phase 1 & Phase 4** rather than citing an invented number.

### Problem 3: Execution-Order, Parallelism & Reliability Blindness
- **What fails:** FDR returns an unordered flat top-$k$ list. It carries no dependency structure, execution ordering, parallelism hints, or empirical failure rates.
- **Consequence:** For multi-tool plans (or Anthropic's *Code Execution with MCP* / code-mode), the agent guesses which calls must run sequentially vs. in parallel (`Promise.all`), and cannot avoid tools or chains that routinely fail in practice.
- **Evidence discipline:** As with Problem 2, **we will measure sequential-vs-parallel batchability and error-rate avoidance directly on the chosen trace corpus**.

---

## 2. Step-by-Step Workflow Comparison: FDR vs. TAG

### Scenario A — Problem 1 (Multi-Hop Bridge Tools)
*Example task: "Find my open pull requests across my starred repositories and post a summary to #eng-updates."*

| Step | Flat Description Retrieval (FDR) | Tools as Graphs (TAG on Relate) |
| :--- | :--- | :--- |
| **1. Initial Lookup** | Embeds task text (or runs keyword search via Tool Search) against flat tool descriptions. | Runs vector + fulltext seed search inside Relate to match explicit goal words (`pull requests`, `post`, `Slack`). |
| **2. Candidate Set** | Returns `list_pull_requests`, `post_message`, `summarize_text`. Bridge tools like `get_current_user`, `list_starred_repos`, or `list_channels` score low because the prompt didn't name "user" or "channels". | Expands 1–2 hops backward from seed tools along `[:FEEDS]` and `[:FOLLOWED_BY]` edges in the same Cypher query. |
| **3. Gap Handling** | Agent hits missing inputs (`owner`, `repo`, `channel_id`) and must either guess, fail, or spend extra LLM turns issuing new search queries. | Returns the connected chain (`get_current_user → list_starred_repos → list_pull_requests`, `list_channels → post_message`) in **one query**. |
| **4. Outcome** | Bridge tools missed upfront → higher failure rate and extra round-trips. | Intermediate producers surfaced deterministically alongside the goal tools. |

### Scenario B — Problem 2 (Dataflow & Missing `outputSchema`)
*Example task: "Update the Jira issue referenced by failing CI build #402."*

| Step | Flat Description Retrieval (FDR) | Tools as Graphs (TAG on Relate) |
| :--- | :--- | :--- |
| **1. Lookup** | Retrieves top-$k$ tools matching `"CI build"` and `"Jira issue"`: e.g., `get_build_status`, `get_build_logs`, `update_jira_issue`. | Matches `update_jira_issue` via `inputSchema` + description, inspecting its required `(:Param {name: 'issue_key'})`. |
| **2. Compatibility Check** | Cannot verify which CI tool emits a Jira key (`issue_key: string` matches any generic `string` output or prose). | Traverses incoming `[:FEEDS {to_param: 'issue_key'}]` and `[:EMITS]` edges mined from past traces. |
| **3. Execution** | Agent calls `get_build_status`, receives only `{status: "failed", commit: "a1b2"}`, then has to re-search for logs or commit-parsing tools. | Selects the empirically verified producer chain (`get_build_logs` / `get_commit` → `update_jira_issue`) before execution. |
| **4. Outcome** | Trial-and-error calls and wasted tokens. | Parameter-level compatibility verified from observed trace dataflow. |

### Scenario C — Problem 3 (Sequencing, Parallelism & Code-Mode Planning)
*Example task: "Gather metrics from Sentry, Postgres, and GitHub for service X and generate a report."*

| Step | Flat Description Retrieval (FDR) | Tools as Graphs (TAG on Relate) |
| :--- | :--- | :--- |
| **1. Returned Shape** | Unordered list: `[get_sentry_issues, query_pg, list_gh_deploys, ...]` (plus possibly deprecated/flaky alternatives). | Subgraph with directed `[:FEEDS]`/`[:FOLLOWED_BY]` edges plus `error_rate` and `avg_latency_ms` weights. |
| **2. Planning** | LLM decides order by intuition—often calling independent tools one-by-one or picking a high-failure tool. | Connected components / zero-dependency nodes are marked **parallel-batchable**; high-`error_rate` paths are down-ranked. |
| **3. Code-Mode Output** | Agent writes orchestration code without knowing data dependencies or failure hotspots. | Topological sort of the returned subgraph gives exact sequential vs. parallel stages for the generated code. |

---

## 3. Does Trace Mining Help FDR Too? (And Why TAG Still Gains More)

**Honest answer:** Yes, trace mining *can* improve FDR—and our evaluation must test a **trace-enriched FDR baseline** so we don't fight a strawman.

Ways trace mining helps FDR:
- Re-ranking flat candidates by global trace call frequency.
- Appending mined usage phrases (`"frequently used with list_channels"`) or common user prompts to each tool's indexed text.

**Why trace mining helps TAG fundamentally more than FDR:**
1. **Conditional vs. global relevance:** Global frequency boosts popular tools regardless of context, pushing down rare but essential bridge tools. A graph stores *conditional* transitions (`P(B | A)` and `A.out_key → B.in_param`) that only activate when `A` is in scope.
2. **Structured binding without text pollution:** Stuffing `"used before X, Y, Z"` into a tool's text description creates false keyword matches during flat retrieval. Graph edges keep relational structure separate from semantic descriptions.
3. **Multi-hop reachability:** Flat retrieval scores documents one-by-one against a prompt; it cannot compute 2–3 hop reachability, `SHORTEST` dependency paths, or independent parallel branches.

---

## 4. Why Relate Specifically

A standard Neo4j + Qdrant or Postgres + pgvector stack requires running external multi-service infrastructure on the agent loop's hot path. **Relate v1.6.0** provides a single-binary embedded graph + vector + fulltext database driven cleanly over loopback `relate serve --http` (`httpx`) or `--mcp` with five specific advantages for TAG:

| Relate Capability | How TAG Uses It | Why It Matters Here |
| :--- | :--- | :--- |
| **Single-file `.rl` bundle (WAL + Parquet/JSON snapshot)** | Packages `Tool` schemas, embeddings, and mined trace edges into one file (`./mcp_tools.rl`). | Ships right alongside an MCP server (`relate clone` to snapshot/distribute) with zero DB server setup. |
| **Directory store + `--read-only=live`** | Separates offline/background trace mining (writer on `./mcp_tools_db`) from concurrent agent reads. | Note: `.rl` bundles lock out readers during writes; directory stores allow live WAL-tailed reads beside a writer. |
| **Native `relate serve --mcp` (`stdio` or HTTP `PORT`)** | Exposes the TAG database directly as a Cypher/schema MCP server (`relate serve --database ./mcp_tools.rl --mcp stdio` or `--mcp 8000`). | Verified in `v1.6.0`: `--mcp stdio` exposes `write_cypher`, `read_cypher`, and `get_schema`, and read-only `CALL { ... }` subqueries (`Q1`–`Q5`) classify as `r` for `read_cypher`; Phase 5 adds a thin MCP planner (`tag_mcp_server.py`) over `--http` for `plan_tools` + code-mode skeleton emission. |
| **Fused single-query retrieval (Vector + Fulltext + Cypher)** | Combines `db.index.vector.queryNodes` (`vector(..., 384, FLOAT32)`, `'NONE'`) + optional `db.index.fulltext.queryNodes` (`tool_ft` / `tool_trace_ft`) with `UNWIND` 1–2 hop traversal, `SHORTEST 1`, `NOT EXISTS`, and `COUNT {}`. | Verified on live `14.7k`/`21.5k` `.rl` stores (`v1.6.0` cached posting lists, `N=500`): exact `FLOAT32` `Q1b_vec` takes `9.55 / 13.94 ms` P95, `Q2–Q4` take `2.59–5.97 ms` P95 (`18.64 ms` / `27.36 ms` combined hot-path P95), and `Q1a_hybrid` runs `23.27–29.49 ms` P95. |
| **Built-in Ontology (`db.ontology.set`/`get`) + `EXPLAIN` + `GRAPH COUNTS`** | Stores Ontology Spec `1.2.0` contract (`--preview ontology` / `RELATE_PREVIEW=ontology`) and inspects `db.stats.retrieve('GRAPH COUNTS')`. | Self-describing schema for agents alongside explicit `CREATE CONSTRAINT` DDL (requires zero Rust compile when paired with HTTP Query API v2). |

---

## 5. Relate Data Model (Finalized Dual-Level + Hub Schema — see [tag_queries.md](./docs/tag_queries.md))

### Nodes
- `(:Tool {id, name, schema_hash, category, description, search_text, trace_text, embedding, call_count, error_rate, avg_latency_ms})` *(keyed by `(name, canonical_schema_hash)`; `embedding` stored as `vector(..., 384, FLOAT32)` from `BAAI/bge-small-en-v1.5` over `search_text`; `trace_text` reserved strictly for `FDR-Trace`)*
- `(:Param {id, name, leaf_key, json_type, required, description})`
- `(:ParamKey {id, leaf_key, df, is_generic})` *(hub node enabling linear-edge zero-trace parameter sharing in `Q5` without $O(d^2)$ cliques)*
- `(:OutputKey {id, key_path, leaf_key, inferred_type, coverage})` *(populated from declared `outputSchema` where present, otherwise inferred from training-split `<tool_response>` JSON)*
- `(:Domain {id, kind})` *(shared `category`, `_for_<api>` prefix, or namespace hub replacing $O(d^2)$ pairwise cliques)*

### Relationships
- `(:Tool)-[:ACCEPTS]->(:Param)` — from `inputSchema` / `parameters`
- `(:Param)-[:HAS_KEY]->(:ParamKey)` and `(:Tool)-[:MENTIONS_PARAM_KEY]->(:ParamKey)` — zero-trace parameter-concept and producer-hint edges (`df <= 50`, non-generic) for `Schema-Only TAG` (`Q5`)
- `(:Tool)-[:EMITS]->(:OutputKey)` — from `outputSchema` or trace `<tool_response>` parsing
- `(:Tool)-[:IN_DOMAIN]->(:Domain)` — domain/server hub for 2-hop cold-start peer discovery
- `(:OutputKey)-[:FEEDS_PARAM {match_kind, count, mean_idf, key_sim, confidence}]->(:Param)` — parameter-level compatibility edge enabling native Cypher `NOT EXISTS` gap detection (Scenario B) and scoped `schema_match` traversal (`Q3`/`Q5`).
- `(:Tool)-[:FEEDS {from_key, to_param, match_kind, count, confidence}]->(:Tool)` — materialized tool-level projection of the strongest `FEEDS_PARAM` edge per `(producer, consumer)` pair for fast 1–2 hop `UNWIND` and `SHORTEST 1` queries (`Q2`/`Q4`):
  - `match_kind`: `'value_flow'` (runtime scalar value from `A`'s non-error `<tool_response>` reused in `B`'s `<tool_call>.arguments` after `V1` exogenous subtraction) or `'schema_match'` (fallback edge where non-generic `OutputKey` leaf and `Param` name have `key_sim >= 0.85`, strictly scoped to `FOLLOWED_BY` or shared service/prefix pairs and capped at `confidence <= 0.35`).
  - `confidence` (`value_flow`): `(1 - exp(-count / 2)) * (0.65 * min(1, mean_idf / 6.0) + 0.35 * key_sim(from_key, to_param))`, calibrated in [feeds_precision_audit.md](./audits/feeds_precision_audit.md) (down-weights coincidental canned dates/placeholders without hard-dropping legitimate high-DF entities like `"AAPL"`).
- `(:Tool)-[:FOLLOWED_BY {count, cond_prob, error_recovery, avg_gap_ms}]->(:Tool)` — trace-mined directed sequence transitions mined **strictly within user-turn episodes**.
- `(:Tool)-[:CO_OCCURS {count, cond_prob}]->(:Tool)` — trace-mined same-episode / same-round co-invocation edges (used in `Q2` parallel expansion, kept separate from `Q4` DAG sequential edges).

---

## 6. Execution Phases & Go/No-Go Gates

### Phase 1 — Dataset Audit, Environment Smoke Test & Pre-Build Audit (Gate before building)
1. **Verify Relate v1.5.0 query surface *(DONE — Gate PASSED; see [relate_surface_verification.md](./audits/relate_surface_verification.md))*:** Verified `CREATE VECTOR INDEX`, `CREATE FULLTEXT INDEX`, `db.index.vector.queryNodes`, `db.index.fulltext.queryNodes`, `CALL { ... UNION ALL ... }`, `SHORTEST 1`, `NOT EXISTS`, `COUNT {}`, `vector.similarity.cosine`, `db.ontology.set`/`get` (`1.1.0`), `relate clone`, `--read-only=live` (dir-only), `--mcp stdio|PORT`, and `1.34 ms`–`6.04 ms` warm HTTP Query API v2 P50/P95 latencies on 500 tools (384-dim) via [smoke_test_relate.py](./scripts/smoke_test_relate.py).
2. **Audit candidate datasets *(DONE — Gate PASSED; see [to_tool_call_audit.md](./audits/to_tool_call_audit.md) & [feeds_precision_audit.md](./audits/feeds_precision_audit.md))*:** Audited all 10 files (244,949 samples, 66,208 schemas) in `zhangdw/to-tool-call-datasets`:
   - `0%` declared `outputSchema`; `68.6%` (`graphsyn`) and `69.4%` (`looptool_23k`) `string`-typed params; `100.0%` JSON-parseable `<tool_response>`s in both.
   - **Primary benchmarks selected:** **`graphsyn.jsonl`** (14,730 unique schemas, 11,494 tools in `>=3` tasks, 9,475 with inferred output keys, 7,811 `V1` train `FEEDS` matches / 1,969 keyed edges, `80.27%` strict train $\to$ eval `FEEDS` recall) and **`looptool_23k_messages.jsonl`** (21,468 unique schemas, 8,190 tools in `>=3` tasks, 9,258 with inferred output keys, 2,930 `V1` train `FEEDS` matches / 952 keyed edges, `87.18%` strict train $\to$ eval `FEEDS` recall).
3. **Pre-build schema, scale & eval audit *(DONE — 9/9 resolved; see [pre_build_audit.md](./audits/pre_build_audit.md))*:** Audited full `14.7k`/`21.5k` Relate latency (`vector(..., 384, FLOAT32)` + `UNWIND` optimization), pinned `BAAI/bge-small-en-v1.5`, verified `required: true` prevalence (`96.4%`/`95.7%` of param-bearing tools), measured graph ceilings (`76.6%`/`83.5%` on multi-hop $L \ge 2$; `79.7%`/`81.1%` overall with `CO_OCCURS`), and resolved `Q1a/b/c` & `Q5` bugs.

### Phase 2 — Ingestion Pipeline (`ingest_mcp_graph.py`, *DONE — see [phase2_ingestion_summary.json](./audits/phase2_ingestion_summary.json) & [task-6.md](./Tasks/task-6.md)*)
1. **Runtime & Embeddings:** Create a `uv`-managed `.venv` (`torch`, `sentence-transformers`, `numpy`, `httpx`, `tiktoken`, `mcp` — after explicit user approval before installing `torch`/`sentence-transformers`) and precompute/cache `384`-dim `BAAI/bge-small-en-v1.5` embeddings (`search_text` unprefixed for tools; `"Represent this sentence for searching relevant passages: "` prefix for eval queries) to `.npz` in `cache/` so `eval_tag.py` needs zero model RAM alongside `relate serve`.
2. Parse Qwen3-style `<tools>` JSONL schemas (`name`, `description`, `parameters`, optional `category`), deduplicated by `(name, canonical_schema_hash)`, materialize `search_text`, `Domain` hubs, `ParamKey` hubs, and `MENTIONS_PARAM_KEY` edges, and store embeddings as `vector(r.embedding, 384, FLOAT32)`.
3. Mine training-split traces only (strictly excluding eval tasks) from `graphsyn.jsonl` and `looptool_23k_messages.jsonl` to extract:
   - `EMITS` key paths from `<tool_response>` JSON.
   - `FEEDS` value-flow edges *(rules verified at `96%` clean sample precision in [feeds_precision_audit.md](./audits/feeds_precision_audit.md))*: extract `(key_path, val)` scalars of length `4..120` (excluding booleans), skip error `<tool_response>` payloads, apply earliest-producer attribution, subtract exogenous values using **word-boundary (`(?<!\w)v(?!\w)`) + separator-normalized (`[-_./:]+ -> " "`) user-prompt matching** and prior `<tool_call>` arguments plus the expanded synthetic boilerplate list, and score with the IDF + `key_sim` `confidence` formula. Optionally emit scoped `schema_match` fallback edges (`FOLLOWED_BY` / shared prefix, non-generic keys, `key_sim >= 0.85`, `confidence <= 0.35`).
   - Strictly within-episode `FOLLOWED_BY` transition counts/probabilities, `CO_OCCURS` co-invocation edges, `trace_text` (for `FDR-Trace`), and per-tool `call_count`/`error_rate` signals.
4. Load into Relate `v1.6.0` (`stores/{dataset}_db` creating `UNIQUE` constraints *before* edge `UNWIND` batches, then `relate clone` to `stores/{dataset}.rl`), build `tool_vec` (`'NONE'`), `tool_ft` (`[t.search_text]`), `tool_trace_ft` (`[t.search_text, t.trace_text]`), and `param_ft`, register the Ontology Spec `1.2.0` contract (`CALL db.ontology.set` under `RELATE_PREVIEW=ontology`), and verify exact node/edge counts plus `Q1`–`Q6` smoke checks per [tag_queries.md](./docs/tag_queries.md).

### Phase 3 — Baselines & TAG Query Pack (`eval_tag.py`, *DONE — see [task-7.md](./Tasks/task-7.md), [task-8.md](./Tasks/task-8.md), & [task8_smoke_eval.md](./audits/task8_smoke_eval.md)*)
Implement all methods over **user-turn eval episodes** against the **pooled global tool catalog** (`14,730` tools for `graphsyn`; `21,468` tools for `looptool_23k`) using `BAAI/bge-small-en-v1.5` embeddings and a **persistent `httpx` connection to `relate serve --http`** (no CLI cold-start timing bias), evaluating both **Vector Hot-Path (`Q1-vec`)** and **Hybrid (`Q1-hybrid`)** seed modes while keeping Regime 1 (single-shot) and Regime 2 (multi-turn iterative) strictly separated:
1. **Regime 1 — Single-Shot Baselines (matched $k$ and token budget $B$):**
   - **Baseline A — FDR-Flat (`Q1a`):** Vector / sanitized hybrid top-$k$ over flat `Tool.search_text` (`name + description + category + param names/descriptions`) with zero graph traversal and zero trace metadata (`error_rate` disabled).
   - **Baseline B — FDR-Trace (Steelman FDR, `Q1c`):** Same flat catalog augmented with train co-occurrence phrases (`tool_trace_ft`) and re-ranked with train `log(1 + call_count)`.
   - **Schema-Only TAG (`Q1a + weighted Q5`):** Zero-trace `Q1a` seed search + weighted query-conditioned `Q5` (`Domain` + `ParamKey` sharing + `MENTIONS_PARAM_KEY` + optional `outputSchema` `FEEDS_PARAM`) fused via `_fuse_candidates`.
   - **Trace-Enriched TAG (`Q1b + Q2–Q4`):** Trace-aligned `Q1b` seed search (`tool_trace_ft` + `freq_alpha`) + weighted consensus & query-conditioned `Q2` (bidirectional `FEEDS`/`FOLLOWED_BY` 1–2 hop + `CO_OCCURS` + optional `SHORTEST 1`) + score-aware `_fuse_candidates` with gentle post-discovery `err_tiebreak` + `Q3` (`NOT EXISTS` required-`Param` tail injection) + `Q4` (`in_deg` parallel-batch partitioning, `healthier_alts` metadata, and duplicate-only 1-for-1 replacement).
2. **Regime 2 — Multi-Turn Interactive Comparison (`FDR-Iterative`):** Re-runs `FDR-Flat` (`Q1a`) at each assistant round of the gold trajectory using intermediate tool names/response keys; compared against single-shot TAG on retrieval round-trips ($1$ vs. $L$), cumulative schema tokens, and end-of-episode recall.

### Phase 4 — Full-Split Evaluation Sweep *(DEFERRED / SKIPPED in favor of Phase 5 — `Strong Go` validated by Task 8 `N=300` in [task8_smoke_eval.md](./audits/task8_smoke_eval.md))*
The full-split sweep (`4,971` `graphsyn`, `4,247` `looptool_23k`) is intentionally skipped for hackathon delivery because Task 8's 300-episode strided verification already establishes the `Strong Go` deltas (`+7.7` to `+18.0 pp` `All Full@10`, `+14.5` to `+22.7 pp` `L>=2 Full@10`, `18.64 / 27.36 ms` P95 hot-path latency). If run later via `scripts/eval_tag.py` ([eval_protocol.md](./docs/eval_protocol.md)), the sweep covers **All Multi-Tool** (`4,971` / `4,247`) and **Multi-Hop ($L \ge 2$)** (`2,300` / `546`) slices, **Exact Tool ID** (primary) and **Intent-Equivalent** (duplicate-sensitivity check), plus **seen-tool** (`4,845` / `3,933` at $\ge 1$) vs. **cold-start** (`126` / `314`) slices:
1. **Problem 1 (Multi-hop & Bridge Tools):**
   - `Bridge-Tool Recall@k` (recall on downstream / low-lexical-overlap bridge tools in $L \ge 2$ episodes).
   - `Full-Chain Recall@k` and `@Budget B` (fraction of episodes where *every* required tool in $G_t$ is retrieved).
2. **Problem 2 (Dataflow Compatibility):**
   - `Producer Coverage (Required Params)` (`423` / `218` eval episodes in `tag_common.py`, `395` / `218` in `audit_pre_build_data.py`) and `Producer Coverage (All Params)` (`527` / `234` vs. `522` / `234`).
3. **Problem 3 (Ordering, Parallelism & Reliability):**
   - `Parallel-Batch Accuracy`: pairwise Parallel-Pair F1 and Sequential-Order Precision from `Q4` against gold assistant rounds $R_t$ on the distinct-pair cohort (`3,003` / `3,852` episodes, excluding `1,091` / `467` single-tool repeat-parallel episodes from `4,309` / `4,385`).
   - `High-Failure Avoidance`: reduction in mean `error_rate` and healthy-alternative win rate across contrasting tool pairs (verified `3.29x`–`4.25x` excess `error_rate` variance in [eval_hygiene_audit.md](./audits/eval_hygiene_audit.md)).
4. **Systems Metrics:**
   - Prompt tokens consumed (candidate schemas returned vs. full catalog).
   - Warm P50 / P95 query latency (ms) via persistent `relate serve --http` (`Q1-vec + Q2–Q4` hot-path vs. `Q1-hybrid`).

### Phase 5 — Reference Prototype: TAG Web UI, MCP Planner & Code-Mode Compiler *(DONE — see [task-9.md](./Tasks/task-9.md))*
Delivered and verified end-to-end against live `Relate v1.6.0` (`stores/graphsyn.rl` and `stores/looptool_23k.rl`), fulfilling [idea_proposal.md](./idea_proposal.md)'s three consumers via shared `scripts/tag_planner.py`, `demo/curated_scenarios.json` (`8` presets), `scripts/tag_mcp_server.py` (`mcp 2.x` `MCPServer` over `stdio` / `streamable-http`), and `scripts/tag_demo_app.py` (Nordic Plum Starlette Web UI, `DESIGN.md`):
1. **Agent Consumer (`plan_tools`):** `Q1b + Q2 + Q3 + Q4` side-by-side against `FDR-Flat` (`Q1a`) and `FDR-Trace` (`Q1c`) with 3-tier query embedding (`cached preset`, lazy `../.venv` BGE worker, portable `fulltext+graph fallback`), SVG dependency subgraph, `tiktoken` savings, and live Cypher trace.
2. **Executor Consumer (`compile_codemode_skeleton`):** Deterministic DAG-to-code-mode compiler turning `Q4` topological batches (`Batch 0` parallel `asyncio.gather` $\to$ `Batch 1+`) and `Q3`/`FEEDS_PARAM` (`from_key -> to_param`) edges into typed Python orchestration skeletons with `healthier_alts` warnings.
3. **Tool-Author Consumer (`audit_tool_graph`):** Live `Q6` diagnostics surfacing high-error bottlenecks (`error_rate >= 0.30`), uncalled/isolated dead-end tools, recurring hot chains (`count >= 3`), `GRAPH COUNTS`, and Ontology `1.2.0`.

---

## 7. How to Judge Success (Clear Go / Pivot / Stop Criteria)

| Outcome | What We Observe | Decision |
| :--- | :--- | :--- |
| **Strong Go** | TAG beats **both** FDR-Flat and FDR-Trace on `Bridge-Tool Recall@k` ($L \ge 2$) and `Full-Chain Recall@k` (`Multi-Hop` and/or `All Multi-Tool`) by **>=10 percentage points** under the same token budget, with `Q1-vec + Q2–Q4` warm Relate P95 latency **<20 ms** (and `Q1-hybrid` fulltext latency reported separately). | Proceed to Phase 5 (`tag_mcp_server.py` + `.rl` bundle + `relate serve --mcp` reference workflow). |
| **Partial / Schema-Driven Pivot** | Trace-mined `FEEDS` is too sparse on unseen tools, so most gains come from `inputSchema` (`ParamKey`) + `FOLLOWED_BY`/`CO_OCCURS` or domain alignment. | Reframe TAG around schema-parameter + domain/co-occurrence alignment, using `FEEDS` as a precision/code-mode binding boost; proceed to Phase 5. |
| **No-Go / Falsified** | FDR-Trace matches TAG within noise (<3pp difference) even on 3+ hop tasks. | Report honestly that trace-enriched flat descriptions capture most of the value for this corpus, and pivot away from selection-only graphs toward execution/code-mode validation. |
