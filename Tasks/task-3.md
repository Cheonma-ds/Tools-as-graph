# Task 3: Finalize Graph Data Model (`OutputKey` / `Param` vs. `FEEDS`) and Evaluation Protocol

**Version:** `1.04`  
**AGY CLI Session ID:** `68d94d19-1635-4459-ba9b-13c0f22e2f74`
**Status:** `DONE`

## Changelog
- `1.04` — Moved from `Tasks/task-3/task-3.md` to `Tasks/task-3.md` and updated relative links.
- `1.03` — Completed Task 3: ran [audit_eval_hygiene.py](../scripts/audit_eval_hygiene.py) ([eval_hygiene_audit.md](../audits/eval_hygiene_audit.md)), finalized the dual-level Relate v1.5.0 schema + verified Cypher pack ([tag_queries.md](../docs/tag_queries.md)), locked down the episode-level eval protocol ([eval_protocol.md](../docs/eval_protocol.md)), and updated [plan.md](../plan.md) to `v1.03`.
- `1.02` — Synced with Task 2 outputs ([plan.md](../plan.md) `v1.02`, [feeds_precision_audit.md](../audits/feeds_precision_audit.md)): added Task 2's keyed `FEEDS` counts (`1,969` `graphsyn`, `952` `looptool_23k`), scoped `schema_match` constraints, and observed error `<tool_response>` payload rates (`12.4%` `graphsyn`, `13.7%` `looptool_23k`).
- `1.01` — Updated with Task 1 audit findings from `graphsyn.jsonl` and `looptool_23k_messages.jsonl`: anchored schema design on `0%` declared `outputSchema`, `~69%` `string` params, `9,475`/`9,258` tools with inferred `OutputKey`s, `(name, canonical_schema_hash)` keying, and `17,202`/`13,372` parallel-turn samples for `Parallel-Batch Accuracy` ground truth; removed `LiveMCPBench` assumptions. (`1.0` was the initial unanchored task specification.)

---

## 1. The Exact Tension

Two concrete design gaps remain in [plan.md](../plan.md) (`v1.02`) before writing `ingest_mcp_graph.py` and `eval_tag.py`:

1. **Role of `OutputKey` and `Param` vs. `Tool -> Tool` `[:FEEDS]`:**
   - Tasks 1 and 2 proved `0%` of tools declare `outputSchema` and **68.6%–69.4%** of parameters in `graphsyn.jsonl` and `looptool_23k_messages.jsonl` are typed generically as `string`, while **`9,475`** (`graphsyn`) and **`9,258`** (`looptool_23k`) called tools yield empirical JSON `OutputKey`s, yielding **`1,969`** (`graphsyn`) and **`952`** (`looptool_23k`) clean keyed `FEEDS` edges.
   - In [Section 5](../plan.md#L118-L131), `(:Tool)-[:EMITS]->(:OutputKey)` and `(:Tool)-[:ACCEPTS]->(:Param)` exist alongside `(:Tool)-[:FEEDS {from_key, to_param, ...}]->(:Tool)` (plus scoped `schema_match` fallback constraints from Task 2), but there is no edge linking `OutputKey` to `Param`, nor a finalized Cypher query showing how `OutputKey`/`Param` participate in Scenario A/B/C queries or cold-start schema alignment.
2. **Evaluation protocol over pooled SFT catalogs & fair baselines:**
   - Pooling `graphsyn.jsonl` (`14,730` tools) and `looptool_23k_messages.jsonl` (`21,468` tools) gives realistic retrieval scale, and their parallel-turn counts (`17,202` and `13,372` samples with `2+` `<tool_call>`s in one assistant turn) give explicit ground-truth parallel batches.
   - However, two eval rules must be pinned down before coding:
     - Separating single-shot baselines (`FDR-Flat`, `FDR-Trace`, `Schema-only TAG`, `Trace-enriched TAG`) from multi-turn `FDR-Iterative` so turn budgets aren't conflated.
     - Checking whether pooled catalogs contain functionally duplicate tools from other samples (e.g., `looptool_23k`'s `21,468` schemas vs `20,814` names, or near-duplicate descriptions across samples) that distort naive `Recall@k`.

---

## 2. Files to Read (No Re-Exploration Needed)

- **[idea_proposal.md](../idea_proposal.md)** (lines 11–15, 20–24): Type-reachability, structural compatibility, and parallel-batch composition goals.
- **[plan.md](../plan.md)** (`v1.02`, Sections 2, 5, 6 Phase 2–4): Target Relate schema (with Task 2 `FEEDS` `confidence` + scoped `schema_match` rules), Scenarios A–C, baselines, and metrics.
- **[audits/to_tool_call_audit.md](../audits/to_tool_call_audit.md)**: Verified tool counts, `OutputKey` yields, parallel-turn counts, and `graphsyn` (0 name collisions) vs. `looptool_23k` (`21,468` schemas / `20,814` names + `category` field) characteristics.
- **[audits/feeds_precision_audit.md](../audits/feeds_precision_audit.md)** (`v1.0`): Keyed `FEEDS` counts (`1,969` / `952`), scoped `schema_match` results, and observed error `<tool_response>` payload rates (`12.4%` in `graphsyn`, `13.7%` in `looptool_23k`).

---

## 3. Directions to Explore (Remaining Work)

### A. Decide the exact query role of `OutputKey` and `Param`
- Compare:
  - **Option 1 — Add `(:OutputKey)-[:MATCHES {kind, count, confidence}]->(:Param)`** (carrying both trace-mined `value_flow` and lexical/embedding `key_name <-> param_name` matches for cold-start tools) and test whether 3-hop traversal meets `<20 ms` P95 in Relate or needs a materialized `[:FEEDS]` shortcut edge.
  - **Option 2 — Keep `[:FEEDS]` on `Tool -> Tool` for 1–2 hop expansion**, and write the exact Scenario B Cypher query where `(:Param)` identifies unsatisfied required arguments and `(:OutputKey)` / `(:Param)` name matching acts as the cold-start fallback when `[:FEEDS]` is absent.

### B. Lock in exact metrics & pooled-catalog hygiene
- Define exact formulas for `Bridge-Tool Recall@k`, `Full-Chain Recall@k`, `Producer Coverage`, `Parallel-Batch Accuracy` (using assistant turns with `>=2` `<tool_call>`s in `graphsyn` / `looptool_23k` as gold parallel batches), and `High-Failure Avoidance` (Task 2 already confirmed error `<tool_response>` payloads appear at `12.4%` in `graphsyn` and `13.7%` in `looptool_23k`—verify whether `error_rate` actually varies meaningfully across alternative tools for the same intent or is just uniform synthetic noise).
- Spot-check top-$k$ FDR misses on 20 pooled `graphsyn` / `looptool_23k` queries to verify whether "wrong" retrieved tools are genuinely wrong or near-duplicate tools from another task.

---

## 4. Deliverables Completed

1. **Empirical Hygiene Audit ([eval_hygiene_audit.md](../audits/eval_hygiene_audit.md) `v1.0`, [audit_eval_hygiene.py](../scripts/audit_eval_hygiene.py), [eval_hygiene_audit.json](../audits/eval_hygiene_audit.json)):**
   - Diagnosed cross-turn topic shifts (`looptool_23k` `row 615`), establishing user-turn episodes (`4,971` `graphsyn`, `4,247` `looptool_23k` multi-tool eval episodes).
   - Quantified catalog duplicates (`graphsyn` `0.4%`–`0.7%`; `looptool_23k` `3.1%`–`8.6%`) and verified real `error_rate` variance (`4.25x` / `3.29x` over uniform binomial expectation, `29`/`586` contrasting pairs `>= 20pp`).
2. **Concrete Cypher Query Pack ([tag_queries.md](../docs/tag_queries.md) `v1.0`):**
   - Dual-level Relate v1.5.0 schema (`OutputKey -[:FEEDS_PARAM]-> Param` + materialized `Tool -[:FEEDS]-> Tool` + `Domain`), DDL/vector/fulltext/ontology setup, and `Q1`–`Q6` Cypher queries (`Q1`–`Q4` & `Q6` verified against `Relate v1.5.0` in `:memory:`).
3. **Evaluation Protocol Spec ([eval_protocol.md](../docs/eval_protocol.md) `v1.0`):**
   - Exact metric formulas, `Exact ID` + `Intent-Equivalent` scoring, and separated Regime 1 (single-shot) vs. Regime 2 (`FDR-Iterative`) comparison rules.
4. **Updated [plan.md](../plan.md) (`v1.03`):**
   - Synced Section 0.4, Section 5, and Phase 2–4 with the finalized schema, query pack, and evaluation protocol.
