# Task 2: Refine & Precision-Audit Prompt-Subtracted Value-Flow (`FEEDS`) Mining

**Version:** `1.04`  
**AGY CLI Session ID:** `68d94d19-1635-4459-ba9b-13c0f22e2f74`

## Changelog
- `1.04` — Moved from `Tasks/task-2/task-2.md` to `Tasks/task-2.md` and updated relative links.
- `1.03` — Tidied stale Section 1/Section 3 phrasing (`Remaining Work` $\to$ `Work Executed & Scope Decisions`) and explicitly recorded the intentional retention of the `>= 4` character floor (`<4`-digit numeric IDs excluded to prevent count/limit/page collisions).
- `1.02` — **COMPLETED:** Executed precision audit across 70 stratified edges (`50` clean + `20` dropped) via [audit_feeds_precision.py](../scripts/audit_feeds_precision.py), evaluated `V1` refinements, `confidence` scoring, and scoped `schema_match` via [eval_feeds_refinements.py](../scripts/eval_feeds_refinements.py), published [feeds_precision_audit.md](../audits/feeds_precision_audit.md), and updated [plan.md](../plan.md) to `v1.02`.
- `1.01` — Updated with Task 1 audit evidence from `zhangdw/to-tool-call-datasets`: confirmed 62.1% (`graphsyn.jsonl`) and 75.7% (`looptool_23k_messages.jsonl`) prompt-echo drop rates using the baseline extractor in `scripts/audit_to_tool_call.py`, and narrowed remaining work to precision auditing, IDF/boilerplate tuning, and `FEEDS` confidence scoring on those two corpora. (`1.0` was the initial unanchored task specification.)

---

## 1. The Exact Tension

[plan.md](../plan.md#L13-L14) mines `[:FEEDS]` value-flow edges from runtime `<tool_response>` payloads into subsequent `<tool_call>` arguments. Without filtering, matching strings/IDs/paths of length `>= 4` misattributes values that originated in the **user prompt** or **earlier tool arguments** (for example, an entity ID or city name mentioned by the user, echoed in Tool A's response, and passed independently to Tool B).

**Already confirmed in Task 1 ([to_tool_call_audit.md](../audits/to_tool_call_audit.md)):**
- Implementing basic exogenous prompt + prior-argument subtraction with earliest-producer attribution in [scripts/audit_to_tool_call.py](../scripts/audit_to_tool_call.py) already dropped **62.1%** of naive `FEEDS` candidates in `graphsyn.jsonl` (leaving `9,149` clean matches) and **75.7%** in `looptool_23k_messages.jsonl` (leaving `3,567` clean matches).
- **Task 2 resolved** the precision of those surviving clean edges, fixed substring/normalization/error-payload edge cases, and finalized edge `confidence` and scoped `schema_match` rules ([feeds_precision_audit.md](../audits/feeds_precision_audit.md)).

---

## 2. Files to Read (No Re-Exploration Needed)

- **[plan.md](../plan.md)** (v1.01, Section 0.1, Section 5, Phase 2.2): Current prompt-subtracted `FEEDS` rule and target schema.
- **[scripts/audit_to_tool_call.py](../scripts/audit_to_tool_call.py)**: Existing extraction prototype (`extract_scalar_values`, `extract_prompt_tokens`, `value_in_exogenous`, `BOILERPLATE_VALUES`, and earliest-producer attribution).
- **[audits/to_tool_call_audit.md](../audits/to_tool_call_audit.md)**: Measured naive vs. clean `FEEDS` counts and 80/20 clean `FEEDS` recall (`63.5%` on `graphsyn`, `60.1%` on `looptool_23k`).
- **Target data files:** `trace_datasets/to-tool-call-datasets/graphsyn.jsonl` and `looptool_23k_messages.jsonl` (already local).

---

## 3. Work Executed & Scope Decisions

### A. Precision audit on surviving clean `FEEDS` edges *(Done)*
- Sampled `50` surviving `(producer_tool, from_key) -> (consumer_tool, to_param)` edges (`25` `graphsyn.jsonl` + `25` `looptool_23k_messages.jsonl`) plus `20` dropped prompt-echo edges (`10 + 10`) in [feeds_sample_for_review.json](../audits/feeds_sample_for_review.json), achieving **96%** (`48/50`) clean precision and **95%** (`19/20`) dropped-echo accuracy.
- Evaluated failure modes in [eval_feeds_refinements.py](../scripts/eval_feeds_refinements.py):
  - Adopted word-boundary (`(?<!\w)v(?!\w)`) + separator-normalized (`[-_./:]+ -> " "`) prompt subtraction, error-response exclusion, and expanded synthetic boilerplate (`V1`).
  - Intentionally retained the `4 <= len(s) <= 120` scalar floor (`<4`-digit numeric IDs remain excluded to avoid high-collision false positives on counts, limits, pages, and ratings while maintaining `80.27%` / `87.18%` held-out `FEEDS` recall).
  - Tracked `(from_key, to_param)` pairs (`1,969` keyed edges in `graphsyn`, `952` in `looptool_23k`), showing `59.0%` and `57.7%` have `key_similarity >= 0.65`.

### B. Calibrate `FEEDS` weighting & schema-match hybrid *(Done)*
- Defined `confidence = (1 - exp(-count / 2)) * (0.65 * min(1, mean_idf / 6.0) + 0.35 * key_sim(from_key, to_param))`, down-weighting single coincidental canned dates (`0.213` vs. `P25` `0.373` / `0.394`) without hard-dropping legitimate high-DF domain entities (`"AAPL"`, `"MSFT"`).
- Measured scoped `schema_match` (`key_sim >= 0.85` on non-generic keys within `FOLLOWED_BY` or shared service prefix), recovering **22/91 (24.2%)** missing eval edges on `looptool_23k` (avg degree `6.49`) and **11/361 (3.0%)** on `graphsyn`.

---

## 4. Target Artifacts (Completed)

1. **Precision Audit Report ([audits/feeds_precision_audit.md](../audits/feeds_precision_audit.md), v1.0):**
   - Annotated 70-edge stratified sample ([feeds_sample_for_review.json](../audits/feeds_sample_for_review.json)): `96%` clean sample precision (`24/25` `graphsyn`, `24/25` `looptool_23k`), `95%` dropped-echo accuracy (`19/20`), and finalized `V1` + IDF/key-similarity `confidence` rules ([feeds_refinement_eval.json](../audits/feeds_refinement_eval.json)).
2. **Updated [plan.md](../plan.md) (`v1.02`):**
   - Added finalized `V1` filtering rules, `FEEDS` `confidence` formula, scoped `schema_match` rules, and corrected strict train $\to$ eval `FEEDS` recall (`80.27%` `graphsyn`, `87.18%` `looptool_23k`) to Section 5 and Phase 1/2.2.
