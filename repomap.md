# Repository Map (`TAG`)

**Version:** `1.15`  
**AGY CLI Session ID:** `d1705556-0ef4-4f1c-8264-6939363abbcb`

## Changelog
- `1.15` — Added `demo/static/{index.html,styles.css,app.js}` and updated `scripts/tag_demo_app.py` summary after rebuilding the Web UI into the Graph-First Story Workbench (`audits/task10_06_webui_ux_audit.md` blueprint).
- `1.14` — Synced `README.md` (`v1.02`) summary after rewriting it in plain, judge-readable language with a real Flat vs. Graph walkthrough, benchmark methodology, dataset citations, and glossary.
- `1.13` — Added `audits/task10_06_webui_ux_audit.md` (Sub-Task `10.6` Web UI UX teardown and redesign blueprint) and updated `Tasks/task-10.md` (`v1.04`, `10.6` marked Done).
- `1.12` — Added `audits/task10_02_results_and_eval_audit.md` (Sub-Task `10.2` results, curated scenarios, and Phase-4 audit) and updated `Tasks/task-10.md` (`v1.03`, `10.2` marked Done).
- `1.11` — Added `audits/task10_01_system_explainer.md` (Sub-Task `10.1` plain-English system explainer) and updated `Tasks/task-10.md` (`v1.02`, `10.1` marked Done).
- `1.10` — Synced `Tasks/task-10.md` (`v1.01`) summary to reflect the 7-session audit plan (`10.1`–`10.7`) with the evidence-backed Graph Retrieval Logic & Algorithmic Soundness Audit (`10.3`).
- `1.09` — Added `Tasks/task-10.md` defining the 6-session full project, Relate `v1.6.0` capability, and Web UI UX audit plan (`10.1`–`10.6`).
- `1.08` — Synced `AGENTS.md` (`v1.03`), `plan.md` (`v1.07`), and `docs/tag_queries.md` (`v1.06`) summaries after marking Phase 4 deferred on Task 8 evidence and Phase 5 `DONE`.
- `1.07` — Added Phase 5 deliverables (`DESIGN.md`, `README.md`, `Tasks/task-9.md`, `demo/curated_scenarios.json`, `scripts/tag_planner.py`, `scripts/tag_mcp_server.py`, `scripts/tag_demo_app.py`), tracked persistent `stores/*.rl` bundles (`stores/*_db/` ignored via `.gitignore`), and updated `scripts/eval_tag.py` summary to share `tag_planner.py`.
- `1.06` — Synced `plan.md` (`v1.06`), `docs/eval_protocol.md` (`v1.02`), and `docs/tag_queries.md` (`v1.05`) summaries with `Relate v1.6.0`, Phase 2–3 completion, and Task 8 updates.
- `1.05` — Added Task 8 specification (`Tasks/task-8.md`) and 300-episode verification artifacts (`audits/task8_smoke_eval.md`, `audits/task8_smoke_eval.json`); updated `docs/tag_queries.md` (`v1.04`) and `scripts/eval_tag.py` summaries for weighted `Q2`/`Q5`, `Q1b` alignment, score-aware fusion, and tightened `Q4` metadata/duplicate replacement.
- `1.04` — Added Phase 3 evaluation harness (`scripts/eval_tag.py`) and smoke verification artifacts (`audits/phase3_smoke_eval.md`, `audits/phase3_smoke_eval.json`).
- `1.03` — Flattened `Tasks/task-1..6/task-1..6.md` to `Tasks/task-1..6.md` (removing subfolders) and added `Tasks/task-7.md` for Phase 3 implementation and verification.
- `1.02` — Added Phase 2 scripts (`scripts/tag_common.py`, `scripts/precompute_embeddings.py`, `scripts/ingest_mcp_graph.py`), `audits/phase2_ingestion_summary.json`, and gitignored `cache/` / `stores/`; updated `Relate v1.6.0` entries (`docs/tag_queries.md`, `scripts/smoke_test_relate.py`, `audits/relate_surface_verification.md`, `.gitignore`).
- `1.01` — Added `Tasks/task-6/task-6.md` covering the Relate `v1.5.0 -> v1.6.0` upgrade and implementation findings.
- `1.0` — Initial `repomap.md` indexing all current root docs, task specs, schema/eval specifications, audit reports, scripts, and dataset artifacts.

---

## Directory Structure & Purposes

```text
TAG/
├── AGENTS.md                        # Mandatory project rules, reading guide, setup, hackathon criteria, and git/code contracts
├── DESIGN.md                        # Nordic Plum dark-mode design system specification for the Phase 5 Web UI
├── README.md                        # Clone-and-run guide, problem framing, schema summary, and verified benchmarks
├── .gitignore                       # Ignores 2.2 GB raw JSONLs, Python caches/venvs, cache/, stores/*_db/, and Relate locks
├── repomap.md                       # Living index of every tracked file's location, purpose, and one-line summary
├── idea_proposal.md                 # Original product vision and thesis for Tools as Graphs on Relate
├── plan.md                          # Master validation and 5-phase build plan with audited metrics and Go/Pivot/Stop gates
├── relate-1.6.0-release-notes.md    # Official Relate v1.6.0 GitHub release notes pinned as the engine contract reference
├── Tasks/                           # Phase-0 through Phase-5 task specs and completion records
├── demo/                            # Curated eval scenarios with precomputed 384-dim query vectors for zero-PyTorch presets
├── docs/                            # Normative graph schema, Cypher query pack, and evaluation protocol specs
├── audits/                          # Deterministic empirical audit reports (Markdown) and raw benchmark measurements (JSON)
├── scripts/                         # Executable Python audit, ingestion, planner, MCP server, Web UI, and eval scripts
├── cache/                           # Precomputed BAAI/bge-small-en-v1.5 .npz embedding caches (gitignored)
├── stores/                          # Shipped portable .rl bundles (tracked) alongside intermediate *_db/ directories (gitignored)
└── trace_datasets/                  # Locally downloaded HuggingFace tool-call datasets (raw JSONLs gitignored)
```

---

## File-by-File Index

### Root
- `AGENTS.md` — Project-wide agent contract (`v1.03`) covering documentation versioning, required reading, `repomap.md` maintenance, Relate v1.6.0 rules, Phase 5 setup/run commands, hackathon criteria, code quality, and git workflow.
- `DESIGN.md` — Nordic Plum dark-mode design system tokens (colors, typography, spacing, radii, motion) governing the interactive Web UI.
- `README.md` — Judge-friendly root guide (`v1.02`) with a plain-English Flat Search vs. Tools as Graphs walkthrough, dataset role & BibTeX citations, benchmark methodology & verified results, Relate schema/mode rationale, setup/run commands, and a quick glossary.
- `.gitignore` — Excludes large raw JSONL trace files (`2.2 GB`), `.venv/`, `cache/`, intermediate `stores/*_db/` directories, Python bytecode caches, and Relate lock markers while tracking `stores/*.rl`.
- `repomap.md` — Canonical repository map listing where every file lives, why it sits there, and a one-line summary.
- `idea_proposal.md` — Original proposal defining Tools as Graphs (TAG), its three consumers (agent, tool author, executor), and why RelateDB fits.
- `plan.md` — Master validation and build plan (`v1.07`) aligned to `Relate v1.6.0` / Ontology `1.2.0`, marking Phases 1–3 and Phase 5 `DONE` (Phase 4 full sweep deferred on Task 8 `N=300` `Strong Go` evidence).
- `relate-1.6.0-release-notes.md` — Verbatim GitHub release notes for Relate `v1.6.0` documenting breaking changes, Cypher conformance, and performance/storage updates.

### `Tasks/` — Task Specifications & Audit Logs
- `Tasks/task-1.md` — Task 1 record selecting `graphsyn.jsonl` and `looptool_23k_messages.jsonl` after auditing all 10 `to-tool-call-datasets` corpora.
- `Tasks/task-2.md` — Task 2 record documenting `V1` exogenous-subtracted `FEEDS` precision audit, confidence formula, and scoped `schema_match`.
- `Tasks/task-3.md` — Task 3 record finalizing the dual-level Relate schema, user-turn episode units, and Cypher query/eval specs.
- `Tasks/task-4.md` — Task 4 record summarizing Relate `v1.5.0` surface verification (`--http`, `--mcp`, `--read-only=live`, `clone`, ontology).
- `Tasks/task-5.md` — Task 5 checklist closing 9 pre-implementation documentation bugs and empirical scale/runtime/coverage assumptions.
- `Tasks/task-6.md` — Task 6 record detailing the Relate `v1.5.0` → `v1.6.0` upgrade, live surface/query verification, and engineering findings for Phases 2–5.
- `Tasks/task-7.md` — Task 7 specification and verification checklist for implementing Phase 3 (`scripts/eval_tag.py`).
- `Tasks/task-8.md` — Task 8 specification and verification record fixing Phase 3's four retrieval/ranking flaws (`Q1b`, `Q2`/`Q5`, score-aware fusion, `Q4` `healthier_alts`) prior to Phase 4.
- `Tasks/task-9.md` — Task 9 specification and verification record for the Phase 5 judge-ready prototype (Web UI, `mcp 2.x` server, curated scenarios, and `.rl` bundle shipping).
- `Tasks/task-10.md` — Task 10 multi-session master audit plan (`10.1`–`10.7`) covering plain-English system explanation, benchmark/Phase-4 verification, evidence-backed graph retrieval logic audit, live runtime/code audit, Relate `v1.6.0` capability gap matrix, Web UI UX teardown/redesign blueprint, and tiered branch action plan.

### `demo/` & `stores/` — Curated Fixtures & Portable Relate Bundles
- `demo/curated_scenarios.json` — Eight curated held-out `graphsyn` and `looptool_23k` scenarios with precomputed `384`-dim BGE-v1.5 query vectors and failure/fix explanations.
- `demo/static/index.html` — Graph-First Story Workbench HTML5 shell (Agent Selection, Code-Mode Executor, Tool Author Insights, Eval Scorecard, and Live Relate Proof drawer).
- `demo/static/styles.css` — Nordic Plum dark-mode stylesheet enforcing strict 1-color-1-meaning semantic tokens and responsive graph/code layouts.
- `demo/static/app.js` — Interactive frontend controller, zero-occlusion SVG dependency graph renderer, focused Code-Mode compiler UI, Q6 audit filters, and `N=300` scorecard.
- `stores/graphsyn.rl` — Persistent portable Relate `v1.6.0` bundle (`45.07 MB`, `14,730` tools, Ontology `1.2.0`) for zero-setup clone-and-run execution.
- `stores/looptool_23k.rl` — Persistent portable Relate `v1.6.0` bundle (`63.86 MB`, `21,468` tools, Ontology `1.2.0`) for zero-setup clone-and-run execution.

### `docs/` — Normative Technical Specs
- `docs/tag_queries.md` — Finalized `Relate v1.6.0` DDL (`'NONE'` vector index), dual-level + hub graph schema, Ontology `1.2.0` contract, and `Q1`–`Q6` Cypher query pack (`v1.06` synced with `scripts/tag_planner.py` and fulltext fallback variants).
- `docs/eval_protocol.md` — Episode-level split rules, baseline regimes (`FDR-Flat`, `FDR-Trace`, `Schema-Only TAG`, `Trace-Enriched TAG`, `FDR-Iterative`), and metric formulas (`v1.02` synced with Task 8 and reconciled `D_t`).

### `audits/` — Empirical Audits & Benchmark Artifacts
- `audits/to_tool_call_audit.md` — Summary report across all 10 `to-tool-call-datasets` files (244,949 samples, `0%` `outputSchema`, `~69%` `string` params).
- `audits/to_tool_call_audit.json` — Raw per-file and cross-file counts generated by `scripts/audit_to_tool_call.py`.
- `audits/feeds_precision_audit.md` — Precision audit report on 70 stratified `FEEDS` edges (`96%` clean precision) and `V1` confidence calibration.
- `audits/feeds_sample_for_review.json` — Deterministic 70-edge (`50` clean + `20` dropped) stratified reservoir sample inspected in Task 2.
- `audits/feeds_refinement_eval.json` — Raw `V0`/`V1`/`V2` filter recall and scoped `schema_match` comparison metrics from Task 2.
- `audits/eval_hygiene_audit.md` — Audit report on catalog duplicates, user-turn topic-shift boundaries, and real `error_rate` variance across competing tools.
- `audits/eval_hygiene_audit.json` — Raw duplicate counts, BM25 miss diagnostics, and `error_rate` variance metrics from `scripts/audit_eval_hygiene.py`.
- `audits/relate_surface_verification.md` — Task 4 verification report (`v1.6.0`-updated) for Relate CLI flags, HTTP Query API v2, MCP transports, ontology, and 500-tool latencies.
- `audits/relate_surface_verification.json` — Raw 500-tool smoke-test timings and surface probe results from `scripts/smoke_test_relate.py`.
- `audits/pre_build_audit.md` — Consolidated Task 5 audit resolving 4 spec bugs and 5 empirical scale, embedding, `required`-param, coverage, and Phase 5 questions.
- `audits/pre_build_data_audit.json` — Raw dataset audit output backing Task 5 Items 2, 3, 7, and 8 (`scripts/audit_pre_build_data.py`).
- `audits/relate_scale_benchmark.json` — Full `14.7k`/`21.5k` Relate `v1.5.0` latency, RSS, and `.rl` bundle measurements from `scripts/bench_relate_scale.py`.
- `audits/phase2_ingestion_summary.json` — Verified Phase 2 Relate `v1.6.0` node/relationship counts, `.rl` bundle sizes, server RSS, and `Q1`–`Q6` smoke checks for `graphsyn` and `looptool_23k`.
- `audits/phase3_smoke_eval.md` — Phase 3 100-episode verification smoke report across Regime 1, Regime 2, and 500-query warm Relate latencies on `graphsyn.rl` and `looptool_23k.rl`.
- `audits/phase3_smoke_eval.json` — Raw Phase 3 smoke evaluation metrics, cohort checks, diagnostics, and 500-query latency percentiles generated by `scripts/eval_tag.py`.
- `audits/task8_smoke_eval.md` — Task 8 300-episode verification report and side-by-side deltas vs. `FDR-Flat`, `FDR-Trace`, `FDR-Iterative`, and Phase 3 across `graphsyn.rl` and `looptool_23k.rl`.
- `audits/task8_smoke_eval.json` — Raw Task 8 300-episode evaluation metrics, stage-retention diagnostics, and 500-query warm Relate latency percentiles generated by `scripts/eval_tag.py`.
- `audits/task10_01_system_explainer.md` — Sub-Task 10.1 plain-English architecture, dataset/V1 trace-mining, Relate graph schema, Q1–Q6 overview, codebase dependency map, and glossary.
- `audits/task10_02_results_and_eval_audit.md` — Sub-Task 10.2 audit translating all metrics, separating wins from caveats, verifying cross-doc consistency, critiquing curated scenarios, and assessing Phase-4 CIs/runtime.
- `audits/task10_06_webui_ux_audit.md` — Sub-Task 10.6 6-dimension Web UI UX teardown (backed by live port-8089 API inspection) and buildable redesign blueprint, plain-English copy map, 90-second video flow, and cut list.

### `scripts/` — Audit, Ingestion & Benchmark Python Scripts
- `scripts/tag_common.py` — Shared corpus parser, strict `row_idx % 5` train/eval splitter, `V1` trace miner, Ontology `1.2.0` spec, and persistent Relate HTTP v2 client.
- `scripts/precompute_embeddings.py` — Precomputes `384`-dim `FLOAT32` `BAAI/bge-small-en-v1.5` tool and eval-query `.npz` caches using the existing GPU parent `.venv`.
- `scripts/ingest_mcp_graph.py` — Loads TAG graphs into Relate `v1.6.0` directory stores (`UNIQUE` constraints, `'NONE'` vector + fulltext indexes, Ontology `1.2.0`), clones `.rl` bundles, and verifies counts/`Q1`–`Q6`.
- `scripts/tag_planner.py` — Shared Task 8 Cypher/fusion/DAG planner, Relate `.rl` store pool, lazy 3-tier query embedder (`--embed-worker`), Code-Mode compiler, and Q6 health auditor.
- `scripts/tag_mcp_server.py` — Phase 5 `mcp 2.x` (`MCPServer`) exposing `plan_tools`, `compile_codemode_skeleton`, and `audit_tool_graph` over `stdio` or `streamable-http` on live `.rl` stores.
- `scripts/tag_demo_app.py` — Thin Starlette + Uvicorn server with startup query warmup serving the `demo/static/` Graph-First Story Workbench (`http://127.0.0.1:8080`) over live `stores/*.rl`.
- `scripts/eval_tag.py` — Phase 3/4 evaluation harness (sharing `tag_planner.py`) implementing Regime 1 (`FDR-Flat`, `FDR-Trace`, `Schema-Only TAG`, `Trace-Enriched TAG`), Regime 2 (`FDR-Iterative`), and warm Relate latency benchmarks.
- `scripts/audit_to_tool_call.py` — Streams all 10 `to-tool-call-datasets` JSONLs to measure schema, reuse, sequence, and prompt-subtracted `FEEDS` statistics.
- `scripts/audit_feeds_precision.py` — Extracts key-preserving train `FEEDS` matches, computes value DFs, and builds the 70-edge stratified review sample.
- `scripts/eval_feeds_refinements.py` — Benchmarks `V0`/`V1`/`V2` exogenous filters, IDF+key-similarity confidence scoring, and scoped `schema_match` recovery.
- `scripts/audit_eval_hygiene.py` — Measures catalog equivalence duplicates, BM25 miss failure modes, and binomial `error_rate` variance on primary subsets.
- `scripts/audit_pre_build_data.py` — Computes zero-trace schema signals, reconciled user-turn episode counts, `required` param coverage, and train-to-eval graph ceilings.
- `scripts/smoke_test_relate.py` — Runs a 500-tool end-to-end `Relate v1.6.0` ingestion, `clone`, Ontology `1.2.0`, HTTP v2 latency, MCP stdio/HTTP, and `--read-only=live` check.
- `scripts/bench_relate_scale.py` — Benchmarks `14,730` and `21,468` tool graphs comparing `LIST<FLOAT>` vs. `vector(..., 384, FLOAT32)` on Relate.
- `scripts/profile_relate_queries.py` — Profiles `EXPLAIN` plans and latencies for `UNWIND` vs. `IN` seeks and `tool_ft` index variants at `14.7k` scale.

### `trace_datasets/` — Local Benchmark Corpora
- `trace_datasets/to-tool-call-datasets/README.md` — Upstream dataset card documenting the 10 Qwen3-format tool-call subsets from HuggingFace.
- `trace_datasets/to-tool-call-datasets/*.jsonl` — Ten local JSONL files (`2.2 GB` total, gitignored), with `graphsyn.jsonl` and `looptool_23k_messages.jsonl` selected as primary TAG benchmarks.
