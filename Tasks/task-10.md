# Task 10: Multi-Session Full Project, Logic, Relate Capability & Web UI Audit Plan

**Version:** `1.04`  
**AGY CLI Session ID:** `d1705556-0ef4-4f1c-8264-6939363abbcb`  
**Status:** `IN_PROGRESS`

## Changelog
- `1.04` — Completed Sub-Task `10.6` ([audits/task10_06_webui_ux_audit.md](../audits/task10_06_webui_ux_audit.md)), delivering the 6-dimension Web UI UX teardown (with live port-8089 API evidence) and buildable redesign blueprint.
- `1.03` — Completed Sub-Task `10.2` ([audits/task10_02_results_and_eval_audit.md](../audits/task10_02_results_and_eval_audit.md)), verifying all `N=300`/`N=500` metrics, cross-doc consistency, `8` curated scenario texts, sub-cohort 95% CIs, and Phase-4 runtime/recommendation.
- `1.02` — Completed Sub-Task `10.1` ([audits/task10_01_system_explainer.md](../audits/task10_01_system_explainer.md)), covering the plain-English timeline (`Tasks 1–9`), dataset/`V1` trace-mining explainer, Relate schema diagram, `Q1–Q6` overview, dependency map, and glossary.
- `1.01` — Added **Sub-Task 10.3 (Graph Retrieval Logic & Algorithmic Soundness Audit)** positioned directly after `10.1` (system explainer) and `10.2` (empirical results) with a strict evidence-proof bar against nitpicking; renumbered `10.3`–`10.6` to `10.4`–`10.7`, narrowed `10.4` to runtime/MCP/Code-Mode/code health so context stays even leaner, and added tiered git-branch execution guidance to `10.7`.
- `1.0` — Created multi-session master audit plan dividing project understanding, empirical results verification, live runtime/code audit, Relate `v1.6.0` capability gap analysis, Web UI UX teardown/blueprint, and final roadmap synthesis into 6 thin, context-safe slices (`10.1`–`10.6`).

---

## 1. Why This Audit Exists

Phases 1–3 and Phase 5 (`Tasks/task-1.md` through `Tasks/task-9.md`) produced working ingestion pipelines, two persistent `Relate v1.6.0` `.rl` stores (`14.7k` and `21.5k` tools), `N=300` evaluation benchmarks, an `mcp 2.x` server, and a local Web UI (`scripts/tag_demo_app.py`), while intentionally skipping Phase 4's full evaluation sweep (`4,971` / `4,247` episodes) to build a demo first.

However, the project now has four critical clarity and quality gaps:
1. **Owner comprehension gap:** Heavy iterative agent work across `~13,100` lines of scripts and docs makes it hard for the project owner to see clearly what was built, how the pieces connect, and what the benchmark numbers actually prove.
2. **Graph retrieval logic opacity & soundness check:** While flat retrieval is intuitive, the exact multi-stage graph retrieval mechanics (`Q1a/b/c`, weighted `Q2`, score-aware fusion, `Q3` gap injection, `Q4` DAG/swaps, `Q5` schema-only) need both a clear step-by-step logical explanation and a rigorous, **evidence-backed** check for any logic flaws that measurably hurt evaluation results.
3. **Web UI failure:** The current local Web UI (`scripts/tag_demo_app.py`, `1,744` lines) does not visually communicate [idea_proposal.md](../idea_proposal.md) at a glance—if the owner cannot understand what the UI is demonstrating, a Neo4j hackathon judge watching a **1–2 minute Devpost demo video** won't either.
4. **Relate visibility & untapped features:** We need an honest inventory of (a) Relate `v1.6.0` capabilities already used in code but hidden/under-explained in [README.md](../README.md) and the UI, and (b) high-leverage `Relate v1.6.0` features we have not yet explored (`SEARCH`, `BINARY` RaBitQ `ef=100`, `FLOAT16`, `ALL SHORTEST` predicate pushdown, `--classify`, `PROFILE` operator counters, `--read-only=live`, `db.ontology.apply()`, etc.).

---

## 2. Multi-Session Guardrails (Mandatory for Every Sub-Task `10.1`–`10.7`)

To prevent context overload and premature rewrites, every session executing a sub-task **must** obey these five rules:

1. **One sub-task per fresh session:** Do not combine two sub-tasks in one session.
2. **Strict read budget:** Read **only** the files listed in that sub-task's **Read Budget**. Do not bulk-read unrelated scripts, raw JSONLs, or full `demo/curated_scenarios.json` vector arrays (`384`-float arrays waste tokens—inspect text fields via a short Python snippet instead). Use `codebase-memory-mcp` (`get_file_outline` / `get_code_snippet` / `search_graph`) before reading large Python files (`> 600` lines).
3. **Audit-only (zero product code edits):** Sub-tasks `10.1`–`10.7` are strictly diagnostic and planning sessions. Do **not** edit `scripts/*.py`, `README.md`, `DESIGN.md`, or `stores/*.rl` during Task 10—only write the sub-task's audit report under `audits/task10_*.md`, check off the sub-task in `Tasks/task-10.md`, and update `repomap.md`.
4. **Plain-English & evidence-first standard:** Write every audit report for a smart human owner and a Neo4j judge—translate every acronym (`FDR-Flat`, `FDR-Trace`, `Q1a/b/c`, `Q2`–`Q6`, `FEEDS`, `FEEDS_PARAM`, `V1`, `L>=2`) into concrete examples. Cite exact file paths, line ranges, and measured numbers; never invent numbers or manufacture theoretical flaws without empirical proof.
5. **Single-process `.rl` rule & clean teardown:** Any read-only live probe against `stores/graphsyn.rl` or `stores/looptool_23k.rl` must ensure no other Relate process holds that `.rl` file, use `--read-only`, and verify zero lingering `relate serve` or `--embed-worker` processes before finishing.

---

## 3. Master Slice Overview & Progress Tracker

| Slice | Focus | Target Output | Read Budget (Approx.) | Status |
|---|---|---|---|---|
| **10.1** | Plain-English Architecture, Data & History ("What Was Built?") | [audits/task10_01_system_explainer.md](../audits/task10_01_system_explainer.md) | `~1,800` lines | `[x]` Done |
| **10.2** | Results, Metrics, Curated Scenarios & Phase-4 Gap ("What Proof Do We Have?") | [audits/task10_02_results_and_eval_audit.md](../audits/task10_02_results_and_eval_audit.md) | `~1,100` lines | `[x]` Done |
| **10.3** | Graph Retrieval Logic & Algorithmic Soundness Audit ("How Does Graph Retrieval Work, and Are Any Flaws Proven to Hurt Results?") | [audits/task10_03_graph_logic_audit.md](../audits/task10_03_graph_logic_audit.md) | `~1,500` lines | `[ ]` Pending |
| **10.4** | Live Runtime, MCP Server & Code-Mode Engineering Audit ("What Works vs. Fragile/Unwired?") | [audits/task10_04_runtime_and_code_audit.md](../audits/task10_04_runtime_and_code_audit.md) | `~1,500` lines | `[ ]` Pending |
| **10.5** | Relate `v1.6.0` Capabilities Audit ("Used & Hidden in README" vs. "Unused & Worth Exploring") | [audits/task10_05_relate_capabilities_audit.md](../audits/task10_05_relate_capabilities_audit.md) | `~1,000` lines | `[ ]` Pending |
| **10.6** | Local Web UI, Visual Narrative & Judge-UX Teardown ("Why It's Confusing + Redesign Blueprint") | [audits/task10_06_webui_ux_audit.md](../audits/task10_06_webui_ux_audit.md) | `~1,950` lines | `[x]` Done |
| **10.7** | Master Synthesis, Devpost Checklist & Tiered Branch Action Plan (`Tasks 11+`) | [audits/task10_07_master_roadmap.md](../audits/task10_07_master_roadmap.md) | `~1,500` lines *(only `10.1`–`10.6` outputs)* | `[ ]` Pending |

---

## 4. Detailed Sub-Task Specifications

---

### Sub-Task 10.1: Plain-English System, Data & Graph Explainer ("What Was Actually Built?")

**Goal:** Eliminate the "I don't understand what the coding agents built" fog by producing a clear, human-readable map of the entire TAG system—from raw dataset to `.rl` graph to runtime retrieval—anchored to actual code.

**Strict Read Budget:**
- [idea_proposal.md](../idea_proposal.md) (`31` lines)
- [plan.md](../plan.md) (`201` lines)
- [docs/tag_queries.md](../docs/tag_queries.md) (`362` lines)
- [scripts/ingest_mcp_graph.py](../scripts/ingest_mcp_graph.py) (`648` lines)
- [scripts/tag_common.py](../scripts/tag_common.py) (`1,071` lines — outline first, then read key parsing/splitting/mining functions only)
- **Do NOT read:** `scripts/tag_demo_app.py`, `scripts/tag_planner.py`, `scripts/eval_tag.py`, `audits/*.json`, `demo/curated_scenarios.json`.

**Audit Checklist:**
- [x] **10.1.1 Project Timeline in 1 Page:** Summarize Tasks 1–9 in plain language (what problem each task solved, what assumptions from `idea_proposal.md` had to be corrected, and exactly what Phase 4 skipped and why).
- [x] **10.1.2 Dataset & Trace-Mining Explainer:** Explain in plain English what `graphsyn.jsonl` (`14,730` tools) and `looptool_23k_messages.jsonl` (`21,468` tools) actually contain, why the other 8 subsets were dropped, how the strict `row_idx % 5` train/eval split works, and how `V1` exogenous-subtracted `FEEDS` mining recovers output→input dataflow when `outputSchema` is `0%`.
- [x] **10.1.3 Visual Graph Schema & Edge Meanings:** Draw a clean Mermaid diagram of all 5 node types (`Tool`, `Param`, `ParamKey`, `OutputKey`, `Domain`) and all 9 relationship types (`ACCEPTS`, `HAS_KEY`, `MENTIONS_PARAM_KEY`, `EMITS`, `FEEDS_PARAM`, `FEEDS`, `FOLLOWED_BY`, `CO_OCCURS`, `IN_DOMAIN`), explaining in one plain sentence what each one actually enables.
- [x] **10.1.4 Query Pack Overview (`Q1a/b/c`, `Q2`–`Q6`):** Give a concise high-level summary of what each query takes in and returns, and which consumer (Agent, Executor, Author) uses it *(deep algorithmic/mathematical audit of the retrieval logic happens in `10.3`)*.
- [x] **10.1.5 Codebase Dependency Map & Glossary:** Map how `tag_common.py` → `precompute_embeddings.py` → `ingest_mcp_graph.py` → `stores/*.rl` → `tag_planner.py` → `{eval_tag.py, tag_mcp_server.py, tag_demo_app.py}` connect, and include a concise jargon-free glossary.

**Deliverable & Exit Gate:**
- Create `audits/task10_01_system_explainer.md` (`Version: 1.0`, single session ID, changelog).
- Update `repomap.md` and mark `10.1` `[x]` in `Tasks/task-10.md`.

---

### Sub-Task 10.2: Results, Benchmarks, Curated Scenarios & Phase-4 Risk Audit ("What Proof Do We Actually Have?")

**Goal:** Audit every quantitative result and demo fixture so the owner knows what is rock-solid, what is weak or caveated, whether any numbers conflict across docs, and whether skipping Phase 4's full sweep leaves a real risk.

**Strict Read Budget:**
- [docs/eval_protocol.md](../docs/eval_protocol.md) (`98` lines)
- [audits/task8_smoke_eval.md](../audits/task8_smoke_eval.md) (`168` lines)
- [audits/phase3_smoke_eval.md](../audits/phase3_smoke_eval.md) (`111` lines)
- [audits/feeds_precision_audit.md](../audits/feeds_precision_audit.md) (`110` lines)
- [audits/pre_build_audit.md](../audits/pre_build_audit.md) (`124` lines)
- [audits/phase2_ingestion_summary.json](../audits/phase2_ingestion_summary.json)
- [scripts/eval_tag.py](../scripts/eval_tag.py) (`1,510` lines — **do not read whole file**; use outline/targeted reads only to verify metric formulas and strided sampling logic for `--limit 300`)
- Inspect `demo/curated_scenarios.json` **only via a Python one-liner** that strips `query_vec` floats and prints `id`, `dataset`, `category`, `title`, `prompt`, `gold_tools`, and summary metadata.
- **Do NOT read:** `scripts/tag_demo_app.py`, `scripts/tag_planner.py`, raw `demo/curated_scenarios.json`, `relate-1.6.0-release-notes.md`.

**Audit Checklist:**
- [x] **10.2.1 Plain-English Metric Translation:** Explain every reported metric (`All Full@10`, `L>=2 Full@10`, `L>=2 Bridge@10`, `ProdCov Req@10`, `Mean Err@10`, `Alt Win@10`, `Parallel F1`, `FDR-Iterative` rounds/tokens, warm P50/P95 latency) in plain words—what a score of `0.4133` vs `0.3033` actually means for an agent in practice.
- [x] **10.2.2 Honest Strengths vs. Weaknesses Inventory:** Separate clear wins (e.g., `L>=2` bridge/full-chain recall, required-param producer coverage, error reduction, Regime 2 round-trip savings) from honest limitations or caveats (e.g., `looptool_23k` `27.36 ms` P95 vs `<20 ms` gate on `'NONE'`, `Schema-Only TAG` modest `+0.7`–`+5.0 pp` gains, `59%`/`49%` episodes still missed at `@10`, `looptool_23k`'s `22,108` `schema_match` vs `800` `value_flow` edges).
- [x] **10.2.3 Cross-Document Consistency Check:** Verify numbers in `README.md`, `plan.md`, `Tasks/task-8.md`, `audits/task8_smoke_eval.md`, and `audits/task8_smoke_eval.json` match with zero contradictions or stale figures.
- [x] **10.2.4 Curated Scenarios Human-Readability Audit:** Inspect all 8 entries in `demo/curated_scenarios.json` (text only). Are the prompts natural and self-explanatory to a judge? Do they clearly showcase Multi-Hop Bridge, Dataflow Gap (`Q3`), Parallel DAG (`Q4`), and Reliability Swap, or are some prompts synthetic/obscure?
- [x] **10.2.5 Phase-4 Full-Sweep Decision Analysis:** Check how `--limit 300` sampled episodes (strided vs first-N), compute approximate confidence intervals on `N=300` (and smaller sub-cohorts like `L>=2` `looptool_23k` or `D_t` `ProdCov`), estimate wall-clock runtime of the full `4,971 / 4,247` sweep, and give a clear recommendation: *Keep `N=300`*, *Run full Phase 4*, or *Run targeted `L>=2` + `D_t` slice*.

**Deliverable & Exit Gate:**
- Create `audits/task10_02_results_and_eval_audit.md` (`Version: 1.0`, single session ID, changelog).
- Update `repomap.md` and mark `10.2` `[x]` in `Tasks/task-10.md`.

---

### Sub-Task 10.3: Graph Retrieval Logic & Algorithmic Soundness Audit ("How Does Graph Retrieval Work, and Are Any Flaws Proven to Hurt Results?")

**Goal:** (1) Teach the project owner the **exact step-by-step logic** of TAG's graph retrieval vs. flat retrieval in crystal-clear plain English, and (2) rigorously verify that the logic has no major hidden flaws that degrade test results—enforcing a **strict proof bar** so no speculative or cosmetic "flaws" are invented.

> **Why positioned right after `10.1` and `10.2`:** `10.1` establishes what the graph contains and `10.2` establishes the actual benchmark scores and stage-retention numbers (`audits/task8_smoke_eval.json`). With both in hand, `10.3` can prove *empirically* whether any step in the retrieval pipeline is dropping gold chains, leaking baseline signals, or losing accuracy.

**Strict Read Budget:**
- `audits/task10_01_system_explainer.md` (reference only—do not re-read `tag_common.py` or `ingest_mcp_graph.py`)
- `audits/task10_02_results_and_eval_audit.md`
- [docs/tag_queries.md](../docs/tag_queries.md) (`362` lines)
- **Retrieval-logic functions ONLY** in [scripts/tag_planner.py](../scripts/tag_planner.py) (use `codebase-memory-mcp` `get_file_outline` + `get_code_snippet` to read only `PARAMS`, `Q1`–`Q5` Cypher templates, `_run_q1`, `_make_weighted_seeds`, `_fuse_candidates`, `_apply_q3_injection`, `_derive_dag_stages`, `_is_functional_duplicate`, and the core `plan_tools` retrieval flow—skip process-pool, embedding worker, Code-Mode compiler, and Q6 audit code, which belong to `10.4`).
- Targeted Python queries against `audits/task8_smoke_eval.json` (and optional read-only diagnostic replay on a small slice of `stores/graphsyn.rl` / `stores/looptool_23k.rl` to verify hypotheses with real numbers).
- **Do NOT read:** `scripts/tag_demo_app.py`, `scripts/tag_mcp_server.py`, `relate-1.6.0-release-notes.md`, `DESIGN.md`.

**Mandatory Evidence Bar (Anti-Nitpicking Rule):**
Every logic finding in this audit **must** be classified into one of three buckets:
1. **Verified Sound (No Change Needed):** The logic matches intent, preserves baseline fairness, and empirical stage data confirms it works as designed.
2. **Confirmed Structural Ceiling (Data Limit, Not a Logic Bug):** Episodes fail because the training graph genuinely lacks an edge or seed (e.g., cold-start tools or `0`-gold-seed queries), not because the algorithm mishandled available signal.
3. **Proven Logic Flaw (Must Include 3-Part Proof):** Only flag a flaw if you provide all three:
   - *(a) Exact Code/Formula Citation* (`file:line` and mathematical/Cypher mechanism),
   - *(b) Concrete Failure Trace* (at least one real held-out eval episode or scenario where available graph signal was mis-scored, dropped, or corrupted), and
   - *(c) Quantified Test-Result Impact* (how many eval episodes in `task8_smoke_eval.json` or a live read-only diagnostic slice are actually harmed, proving fixing it would move a metric meaningfully—not just a theoretical edge case).

**Audit Checklist:**
- [ ] **10.3.1 Plain-English Walkthrough of Graph Retrieval vs. Flat Retrieval:** Walk step by step through how `FDR-Flat (Q1a)`, `FDR-Trace (Q1c)`, `Schema-Only TAG (Q1a + Q5)`, and `Trace-Enriched TAG (Q1b + Q2 + Q3 + Q4)` actually make decisions—using concrete numbers from 1 real `graphsyn` episode and 1 real `looptool_23k` episode showing exact scores at each stage (`Q1b seed rank` → `Q2 bridge score` → `_fuse_candidates` final rank → `Q3` injection → `Q4` DAG stage).
- [ ] **10.3.2 Baseline Fairness & Zero-Leakage Verification:** Verify mathematically and in code that:
  - `FDR-Flat` (`Q1a`) and `Schema-Only TAG` (`Q1a + Q5`) receive zero trace data (`call_count`, `error_rate`, `trace_text`, `FEEDS`, `FOLLOWED_BY`, `CO_OCCURS`, trace-inferred `OutputKey`s).
  - `FDR-Trace` (`Q1c`) and `Trace-Enriched TAG` (`Q1b`) share identical top-80 seed scoring so gains truly isolate graph traversal rather than an unfair seed advantage.
  - Train/eval split (`row_idx % 5`) cannot leak eval episodes into mined graph edges or `trace_text`.
- [ ] **10.3.3 Stage-by-Stage Loss & Bottleneck Diagnosis (Where Are Gold Chains Actually Lost?):** Trace the funnel on `graphsyn` and `looptool_23k`:
  - **Stage 1 (`Q1b` Seed Retrieval):** How many misses are `0`-gold-seed misses (semantic ceiling) vs. rank-cutoff losses (`m_seeds = 8`)?
  - **Stage 2 (`Q2` Expansion & `Q2_SHORTEST`):** Audit rank-decayed seed weights (`1 / (1 + 0.25 * rank)`), edge weights (`FEEDS` vs `FOLLOWED_BY` vs `CO_OCCURS`), `min_feeds_conf = 0.36` (which filters out `schema_match <= 0.35`), the `max(0.05, query_sim - 0.5)` multiplier (does `query_sim - 0.5` accidentally crush legitimate low-lexical-overlap bridge tools?! Check empirically!), and whether `Q2_SHORTEST` helps or is a no-op.
  - **Stage 3 (`_fuse_candidates` Ranking):** Audit why gold chains already present in `Q1b[:8] ∪ Q2` still drop before `@10` (Task 8 reported `55 -> 40` on `graphsyn` and `70 -> 60` on `looptool_23k` on `N=100`). Prove whether those drops are an avoidable scoring/anchoring flaw (`anchor_k=2`, `g_sat`, `w_q1/w_graph/w_qsim`, `err_tiebreak`) or unavoidable noise from competing neighbors.
  - **Stage 4 (`Q3` Required-Param Injection & `Q4` Ordering/Swaps):** Verify whether `q3_inject_after=8, max_q3_inject=2`, `Q4`'s `in_deg` DAG stage assignment (including cycle handling and `FEEDS` directionality), and `Q4`'s duplicate-only 1-for-1 `healthier_alts` swap have any proven error cases or unintended regressions.
  - **Stage 5 (`Q5` Schema-Only TAG):** Explain with evidence why `Q5` gains `+4–5 pp` on `looptool_23k` vs `+0.7 pp` on `graphsyn` (structural `category` absence vs. any fixable scoring flaw).
- [ ] **10.3.4 Verdict Summary:** Explicit table listing every audited component (`Q1a/b/c`, `Q2`, `Q2_SHORTEST`, `_fuse_candidates`, `Q3`, `Q4`, `Q5`), its status (`Verified Sound` / `Structural Ceiling` / `Proven Flaw`), proof summary, and whether it warrants a Tier-2 branch fix.

**Deliverable & Exit Gate:**
- Create `audits/task10_03_graph_logic_audit.md` (`Version: 1.0`, single session ID, changelog).
- Update `repomap.md` and mark `10.3` `[x]` in `Tasks/task-10.md`.

---

### Sub-Task 10.4: Live Runtime, MCP Server & Code-Mode Engineering Audit ("What Actually Works vs. Fragile or Unwired?")

**Goal:** Inspect and live-test the non-scoring runtime layers of `scripts/tag_planner.py` (Relate `.rl` pool, 3-tier embedder, Code-Mode compiler, `Q6` health auditor) and `scripts/tag_mcp_server.py` against the shipped `stores/*.rl` bundles to verify what works reliably end-to-end vs. what is fragile, bloated, or half-wired.

**Strict Read Budget:**
- **Runtime / engineering sections ONLY** of [scripts/tag_planner.py](../scripts/tag_planner.py) (process pool, embed worker, `compile_codemode_skeleton`, `audit_tool_graph`, serialization/error paths—do not re-audit the scoring math already covered in `10.3`).
- [scripts/tag_mcp_server.py](../scripts/tag_mcp_server.py) (`160` lines)
- **Do NOT read:** `scripts/tag_demo_app.py`, `scripts/eval_tag.py`, `scripts/ingest_mcp_graph.py`, `relate-1.6.0-release-notes.md`.

**Live Read-Only Verification Commands:**
- Verify no running `relate serve` holds `stores/*.rl`, then run targeted read-only Python probes via `.venv/bin/python` against `scripts/tag_planner.py` and `scripts/tag_mcp_server.py` (`stdio` client test) across both `graphsyn` and `looptool_23k`:
  - `plan_tools` on curated presets, a custom realistic prompt (both `../.venv` BGE worker and forced `fulltext+graph fallback`), and an adversarial punctuation prompt.
  - `compile_codemode_skeleton` on multi-stage + parallel + zero-edge + cycle-edge cases.
  - `audit_tool_graph` on both stores.
- Confirm `0` lingering child processes (`relate serve`, `--embed-worker`) after probes exit.

**Audit Checklist:**
- [ ] **10.4.1 Live Functional Matrix:** Report verified pass/fail, latency, and RSS for every tool/method (`plan_tools`, `compile_codemode_skeleton`, `audit_tool_graph`, MCP `stdio`, MCP `streamable-http`, all 3 embedding tiers).
- [ ] **10.4.2 Idea-Proposal & Plan Wiring Gap Check:** Explicitly check what is wired vs. unwired in runtime endpoints:
  - Is `Q2_SHORTEST` exposed/enabled in live `plan_tools`?
  - Is `Schema-Only TAG` (`Q5`) callable live or only inside `eval_tag.py`?
  - Are interactive edge-layer ablations (toggling `FEEDS` vs `FOLLOWED_BY` vs `CO_OCCURS` on/off for live demo proof) supported?
  - Does `compile_codemode_skeleton` accurately detect diamond/redundant calls, unsatisfied required parameters, cycles, and parallel waves, or is it emitting minimal stubs?
  - Does `healthier_alts` visibly fire on live scenarios?
- [ ] **10.4.3 Code Health, Bloat & Concurrency Inspection:** Why is `tag_planner.py` `2,366` lines? Identify dead/duplicated helpers, silent fallbacks, race conditions, or `.rl` single-process lock contention hazards.
- [ ] **10.4.4 Judge Clone-and-Run Fragility Check:** Trace what happens on a brand-new machine *without* `../.venv` (only `TAG/.venv` + `relate v1.6.0` + tracked `stores/*.rl`): what works identically, what degrades to `fulltext+graph fallback`, and how convincing is fallback retrieval quality on custom typed prompts?

**Deliverable & Exit Gate:**
- Create `audits/task10_04_runtime_and_code_audit.md` (`Version: 1.0`, single session ID, changelog).
- Update `repomap.md` and mark `10.4` `[x]` in `Tasks/task-10.md`.

---

### Sub-Task 10.5: Relate `v1.6.0` Capabilities Audit ("Used & Hidden in README" vs. "Unused & Worth Exploring")

**Goal:** Directly target the **30-point *Relate & Connected Context*** hackathon judging criterion by auditing (A) every Relate feature TAG already uses that isn't clearly showcased in `README.md` or the UI, and (B) every `Relate v1.6.0` capability we haven't used yet that could strengthen performance, elegance, or judge wow-factor.

**Strict Read Budget:**
- [relate-1.6.0-release-notes.md](../relate-1.6.0-release-notes.md) (`135` lines)
- [README.md](../README.md) (`167` lines)
- [Tasks/task-6.md](../Tasks/task-6.md) (`114` lines)
- [docs/tag_queries.md](../docs/tag_queries.md) (`362` lines)
- `/home/pranay/.gemini/skills/relate/SKILL.md` (and relevant sibling reference docs in that skill folder if needed for syntax confirmation)
- **Do NOT read:** `scripts/tag_demo_app.py`, `scripts/eval_tag.py`, `scripts/tag_common.py`, `audits/*.json`.

**Live Read-Only Verification Commands:**
- Run lightweight read-only CLI checks on `stores/graphsyn.rl` (ensure no `relate serve` is running first):
  - `relate info --database stores/graphsyn.rl`
  - `relate query --database stores/graphsyn.rl --read-only --classify --json "<Q1a_hybrid>"` and `"<Q2>"` (inspect `queryType`, plan tree, and `01N00`/`01N01` deprecation notifications!).
  - Test native `v1.6.0` `SEARCH n IN (VECTOR INDEX tool_vec FOR ... LIMIT 10) SCORE AS s` and `PROFILE` operator counters (`vector_scan`, `expand_into`, `hash_join`, shortest-path rung) on `stores/graphsyn.rl`.
  - Check `CALL dbms.listCapabilities()` and `CALL db.ontology.get('json')` under `--preview ontology`.

**Audit Checklist:**
- [ ] **10.5.1 Part A — Used in TAG, Hidden or Under-Sold in `README.md` & UI:** Audit every Relate capability already powering TAG (`UNWIND` seek optimization, `NOT EXISTS` gap detection in `Q3`, `CALL (seed) { UNION ALL }` read-only subqueries in `Q5`, in-query `vector.similarity.cosine` reranking, `SHORTEST 1` predicate pushdown, `db.stats.retrieve('GRAPH COUNTS')`, Ontology `1.2.0` + `UNIQUE` constraints, Lucene query escaping, `relate clone` directory→`.rl` workflow, persistent HTTP Query API v2). Identify exact gaps in `README.md` and propose concrete additions.
- [ ] **10.5.2 Part B — Unused `Relate v1.6.0` Capabilities Worth Exploring:** Evaluate each candidate on **Judge Impact (30-pt rubric) × Engineering Effort × Risk**:
  1. **Native Cypher `SEARCH` clause + `CALL () { ... }`:** Eliminates `01N01`/`01N00` deprecation notifications observed in Task 6—verify live whether `SEARCH` cleanly replaces `db.index.vector.queryNodes` / `db.index.fulltext.queryNodes` in `Q1a/b/c`.
  2. **`BINARY` RaBitQ vector companion (`ef=100`) & `FLOAT16` storage:** Task 7 already observed `1.0000` Recall@20 at `3.9–5.2 ms` P95 on real BGE embeddings (which would push *both* stores cleanly under the `<20 ms` P95 gate, vs `27.36 ms` today on `looptool_23k`), plus `FLOAT16` cuts bundle size/RSS. Assess exact rebuild effort & recall/latency trade-off.
  3. **`ALL SHORTEST` / `SHORTEST 1` with relationship predicate pushdown (`-[r:FEEDS|FOLLOWED_BY WHERE ...]->+`):** Verify live latency and how to make multi-hop path discovery visible to judges.
  4. **`relate query --classify` & `PROFILE` operator counters (`vector_scan`, `expand_into`, `hash_join`, shortest-path rung):** Assess exposing live `PROFILE`/plan-proof inside the UI or README so Neo4j judges see Relate's actual query engine working.
  5. **Directory store + `--read-only=live` (Live Trace-Mining Mode):** Assess whether demonstrating a live background trace ingestion appending new `FEEDS`/`FOLLOWED_BY` edges while an agent reads concurrently is feasible and compelling, or out-of-scope complexity.
  6. **`db.ontology.apply()`, `relate import --graph-type`, native `relate serve --mcp` (`read_cypher` + `get_schema`), and Bolt / WASM / Python surfaces:** Assess which are worth adding vs. explicitly documenting as non-goals.
- [ ] **10.5.3 Clear "Must Adopt / Nice-to-Have / Skip" Ranking:** Produce a crisp decision table so the owner can pick exactly which Relate upgrades to include before submission.

**Deliverable & Exit Gate:**
- Create `audits/task10_05_relate_capabilities_audit.md` (`Version: 1.0`, single session ID, changelog).
- Update `repomap.md` and mark `10.5` `[x]` in `Tasks/task-10.md`.

---

### Sub-Task 10.6: Local Web UI, Visual Narrative & Judge-UX Teardown ("Why It's Confusing + Redesign Blueprint")

**Goal:** Directly diagnose why the current Web UI (`scripts/tag_demo_app.py`) looks bad and fails to explain what TAG does—both to the project owner and to a Devpost judge—and design a clean, concrete **UI Redesign Blueprint** grounded in [idea_proposal.md](../idea_proposal.md) and the Devpost **1–2 minute demo video** format.

**Strict Read Budget:**
- [idea_proposal.md](../idea_proposal.md) (`31` lines)
- [DESIGN.md](../DESIGN.md) (`155` lines)
- [scripts/tag_demo_app.py](../scripts/tag_demo_app.py) (`1,744` lines — read cleanly in 2–3 sequential chunks covering routes, HTML/CSS, and JS/SVG renderer)
- Text-only summary of `demo/curated_scenarios.json` (via Python one-liner stripping `query_vec` floats).
- **Do NOT read:** `scripts/tag_planner.py`, `scripts/eval_tag.py`, `scripts/ingest_mcp_graph.py`, `relate-1.6.0-release-notes.md`.

**Live Inspection (Read-Only):**
- Briefly launch `.venv/bin/python scripts/tag_demo_app.py --port 8089` (or inspect rendered HTML + sample `/api/health`, `/api/scenarios`, `/api/plan`, `/api/codemode`, `/api/audit` JSON responses via `httpx`/`curl`), then stop the server and verify `0` lingering `relate serve` processes.

**Audit Checklist:**
- [x] **10.6.1 Brutally Honest UX Diagnosis (What's Broken Today):** Audit `scripts/tag_demo_app.py` across 6 dimensions with exact file/line evidence:
  1. **15-Second Comprehension Test:** If you land on `/` knowing nothing about `Q1a`/`Q1c`/`graphsyn`, can you immediately tell what problem is being solved? List every piece of unexplained jargon, raw ID, or cognitive dead-end.
  2. **Visual Hierarchy & Aesthetic Review:** Evaluate typography, spacing, card clutter, color overuse/contrast, layout density, and how `DESIGN.md` translated into actual rendered HTML/CSS.
  3. **Graph Visualization Audit:** Critique the SVG dependency graph—node overlaps, unreadable labels, edge type distinguishability (`FEEDS` vs `FOLLOWED_BY` vs `CO_OCCURS`), spatial layout of parallel stages vs sequential steps, and interactivity (hover, click, edge-layer toggles).
  4. **Side-by-Side Proof Audit:** Does the comparison between `FDR-Flat`, `FDR-Trace`, and `TAG` visually scream *"Flat search missed Tool X; Relate's graph found Tool X via Edge Y in Z ms"*—or is it buried in three similar-looking lists?
  5. **Consumer Flow Audit (Agent / Executor / Tool Author):** Do the tabs cleanly map to the 3 consumers in `idea_proposal.md`, and does Code-Mode visibly link graph stages to generated parallel/sequential code?
  6. **1–2 Minute Video Readiness:** Trace what a screen recording of the current UI looks like for 90 seconds—where would a judge get bored or lost?
- [x] **10.6.2 Concrete UI Redesign Blueprint:** Specify the exact target design before any rewrite starts:
  - **Information architecture & screen wireframe** (ASCII layout for the Hero Workbench + tabs/drawers).
  - **Exact plain-English copy rewrites** (replacing raw internal labels like `Q1a`, `Q1c`, `ProdCov`, `in_deg` with judge-friendly labels + hover tooltips for technical identifiers).
  - **Interactive "Prove the Graph" mechanics** (e.g., live edge-layer toggles for *Typed Dataflow* / *Trace Sequences* / *Co-occurrence*; hover-linking DAG nodes ↔ Code-Mode lines; 1-click "What can consume this output?" hop explorer; collapsible Live Cypher + `PROFILE` Glass-Box drawer).
  - **Honest Eval Scorecard panel** (bringing the verified `N=300` benchmark proof directly into the UI in one glanceable strip/tab).
  - **Curated demo scenario storytelling** (how scenarios should be titled, framed with "Prompt → What Flat Search Missed → How Relate Fixed It", and ordered for a 90-second demo).
  - **Cut list:** What clutter in the current `1,744`-line `tag_demo_app.py` should be deleted or simplified.

**Deliverable & Exit Gate:**
- Create `audits/task10_06_webui_ux_audit.md` (`Version: 1.0`, single session ID, changelog).
- Update `repomap.md` and mark `10.6` `[x]` in `Tasks/task-10.md`.

---

### Sub-Task 10.7: Master Audit Synthesis, Devpost Checklist & Tiered Branch Action Plan (`Tasks 11+`)

**Goal:** Synthesize the six focused audit reports (`10.1`–`10.6`) into one crisp decision memo and prioritized, branch-isolated execution plan so the project owner has full visibility and can approve exact next tasks (`Task 11+`) before any code changes begin.

**Strict Read Budget:**
- `audits/task10_01_system_explainer.md`
- `audits/task10_02_results_and_eval_audit.md`
- `audits/task10_03_graph_logic_audit.md`
- `audits/task10_04_runtime_and_code_audit.md`
- `audits/task10_05_relate_capabilities_audit.md`
- `audits/task10_06_webui_ux_audit.md`
- [README.md](../README.md) (`167` lines)
- [plan.md](../plan.md) (`201` lines)
- **Do NOT read:** any Python scripts (`scripts/*.py`) or raw `.json` audit files—rely strictly on verified findings from `10.1`–`10.6`.

**Audit Checklist:**
- [ ] **10.7.1 One-Page "State of TAG" Executive Summary:** Plain-English synthesis of what works today, whether any retrieval logic flaws were proven, what is confusing, and where the highest-ROI improvements sit.
- [ ] **10.7.2 Devpost Hackathon Compliance Audit:** Check every requirement from `relate.devpost.com` (never inventing numerical judge scores—track strictly as a pass/gap engineering checklist):
  - Project description ("what connects to what")
  - Public GitHub repository + required **`relate`** repository topic tag
  - Persistent `.rl` stores tracked and directly inspectable
  - Live working code + zero-friction clone-and-run README
  - **1–2 minute demo video** storyboard (beat-by-beat 0:00–1:45 script tied directly to the redesigned UI)
- [ ] **10.7.3 Owner Decision Gates:** Present the key architectural/scope forks explicitly with options, trade-offs, and a clear recommendation (proven logic fixes if any, Phase 4 full sweep vs `N=300`, `.rl` store `BINARY ef=100` / `SEARCH` syntax upgrade, `--read-only=live` demo, and UI design direction).
- [ ] **10.7.4 Prioritized Thin-Sliced & Branch-Isolated Build Plan (`Tasks 11+`):** Group approved follow-up work strictly by blast-radius tier so `main` stays shippable at all times:
  - **Tier 3 Branch (if approved — Store/Index rebuilds, e.g., `feat/relate-v16-store-upgrade`):** Test candidate `.rl` bundles in gitignored temp paths first; replace tracked `stores/*.rl` only after recall/latency/eval parity passes.
  - **Tier 2 Branch (if approved — Retrieval Logic / Planner / Queries, e.g., `fix/retrieval-logic`):** One isolated change at a time against `main`'s `audits/task8_smoke_eval.json` baseline; merge only on verified benchmark win + zero regressions.
  - **Tier 1 Branch (UI Overhaul & Docs, e.g., `feat/webui-redesign`):** Redesign `scripts/tag_demo_app.py`, `DESIGN.md`, `demo/curated_scenarios.json`, and `README.md` cleanly on top of finalized `main`.

**Deliverable & Exit Gate:**
- Create `audits/task10_07_master_roadmap.md` (`Version: 1.0`, single session ID, changelog).
- Update `repomap.md`, mark `10.7` `[x]` and `Tasks/task-10.md` `Status: DONE`.

---

## 5. Copy-Paste Session Kickoff Prompts

Use one prompt per fresh session to keep context clean:

- **Session 1 (`10.1`):** `"Execute Sub-Task 10.1 from Tasks/task-10.md. Strictly follow its Read Budget, Do-Not-Read rules, and Audit-Only guardrails. Produce audits/task10_01_system_explainer.md in plain English."`
- **Session 2 (`10.2`):** `"Execute Sub-Task 10.2 from Tasks/task-10.md. Strictly follow its Read Budget (do not dump raw curated_scenarios.json vectors) and Audit-Only guardrails. Produce audits/task10_02_results_and_eval_audit.md."`
- **Session 3 (`10.3`):** `"Execute Sub-Task 10.3 from Tasks/task-10.md. Strictly follow its Read Budget, Mandatory Evidence Bar (no speculative flaws without 3-part proof), and Audit-Only guardrails. Produce audits/task10_03_graph_logic_audit.md."`
- **Session 4 (`10.4`):** `"Execute Sub-Task 10.4 from Tasks/task-10.md. Strictly follow its Read Budget, run live read-only checks on stores/*.rl (cleanly stopping all child processes), and produce audits/task10_04_runtime_and_code_audit.md."`
- **Session 5 (`10.5`):** `"Execute Sub-Task 10.5 from Tasks/task-10.md. Strictly follow its Read Budget, run read-only Relate v1.6.0 --classify/PROFILE probes on stores/graphsyn.rl, and produce audits/task10_05_relate_capabilities_audit.md."`
- **Session 6 (`10.6`):** `"Execute Sub-Task 10.6 from Tasks/task-10.md. Strictly follow its Read Budget, inspect scripts/tag_demo_app.py and live API payloads (stopping the server afterward), and produce audits/task10_06_webui_ux_audit.md with a concrete UI redesign blueprint."`
- **Session 7 (`10.7`):** `"Execute Sub-Task 10.7 from Tasks/task-10.md. Read only the six task10_01..06 audit reports plus README.md and plan.md, and produce audits/task10_07_master_roadmap.md."`
