# Task 1: Resolve Dataset Choice, Trace Sparsity & Unseen-Tool Signal

**Status:** `DONE`  
**Version:** `1.02`  
**AGY CLI Session ID:** `68d94d19-1635-4459-ba9b-13c0f22e2f74`

## Changelog
- `1.02` — Moved from `Tasks/task-1/task-1.md` to `Tasks/task-1.md` and updated relative links.
- `1.01` — Closed Task 1 after reframing around protocol-agnostic proof on `zhangdw/to-tool-call-datasets`, downloading all 10 subsets locally, running the deterministic audit, selecting `graphsyn.jsonl` and `looptool_23k_messages.jsonl` as primary benchmarks, and recording exact coverage/sparsity results. (`1.0` was the initial task specification targeting `LiveMCPBench` / `MCPToolBench++` / `to-tool-call-datasets`.)

---

## 1. What the Task Was & Why

[plan.md](../plan.md) originally replaced `ox-alpha/traces` with `ICIP/LiveMCPBench` (527 tools across only 95 tasks), `MCPToolBench++`, and `zhangdw/to-tool-call-datasets`. Because MCP tools rarely declare `outputSchema`, TAG's `[:FEEDS]` and `[:FOLLOWED_BY]` edges depend heavily on trace mining—creating a core risk under a strict task-level train/eval split: **does the dataset simultaneously give us a large enough tool catalog for flat description retrieval (FDR) to struggle, high cross-task tool reuse so trace edges exist on held-out tasks, and structured JSON tool outputs from which `outputSchema` / dataflow can be recovered?**

During discussion, we also recognized that proving the thesis in [idea_proposal.md](../idea_proposal.md) is **protocol-agnostic**: `LiveMCPBench`'s 95 tasks are too sparse, and we do not need MCP-specific server namespaces or pre-declared `outputSchema`s if a single harmonized tool-call corpus provides `inputSchema`s, `<tool_call>` sequences, and JSON `<tool_response>` payloads.

---

## 2. Files Read to Surface & Resolve the Tension

- **[idea_proposal.md](../idea_proposal.md)** (lines 5–8, 20–24): Core thesis—typed data dependencies + mined usage structure outperform flat description retrieval.
- **[plan.md](../plan.md)** (v1.0, Sections 0.1–0.4, 1, 6 Phase 1, 7): Missing `outputSchema`, generic `string` inputs, `LiveMCPBench` 95-task limit, strict split rule, and Phase 1 Go/No-Go gate (`>=200` tools, `>=3` traces per tool).
- **[trace_datasets/to-tool-call-datasets/README.md](../trace_datasets/to-tool-call-datasets/README.md)**: Unified Qwen3 `messages` schema (`<tools>`, `<tool_call>`, `<tool_response>`) and per-file profiles across 10 source corpora (244,949 samples).

---

## 3. What Was Done

1. **Sequential rate-limit-free dataset download:** Downloaded all 10 JSONL files + `README.md` (~2.35 GB) from `zhangdw/to-tool-call-datasets` into `trace_datasets/to-tool-call-datasets/` via sequential resumable `curl` (`resolve/main/...`) with size verification and zero HF tokens or 429 errors.
2. **Deterministic audit across all 244,949 samples:** Wrote and ran [scripts/audit_to_tool_call.py](../scripts/audit_to_tool_call.py) (19.77s runtime) measuring:
   - Declared `outputSchema` rate and `inputSchema` generic `string` parameter rate.
   - Unique tools deduplicated by both `name` and `(name, canonical_schema_hash)`, plus undeclared/hallucinated call rate.
   - `<tool_response>` JSON parseability and inferred `OutputKey` yield.
   - Per-tool task frequency (`>=3` tasks) and 80/20 task-level split coverage (seen tools at `>=1` and `>=3`, sequence `FOLLOWED_BY` recall, clean `FEEDS` recall).
   - Prompt-echo false-positive rate in `FEEDS` value-flow extraction (comparing naive `length >= 4` matching vs. exogenous prompt subtraction).

---

## 4. Results & Decisions

Full tables are stored in [audits/to_tool_call_audit.md](../audits/to_tool_call_audit.md) and [audits/to_tool_call_audit.json](../audits/to_tool_call_audit.json).

### Key Global Findings
- **0 / 66,208** declared tool schemas include `outputSchema`, confirming empirically that output structure must be inferred from runtime `<tool_response>` payloads.
- **68.6%–69.4%** of parameters in the primary multi-turn subsets are generically typed as `string`, confirming why naive type-matching fails without dataflow or semantic key matching.

### Primary Benchmark Subsets Selected (Pass All Criteria)

| Subset | Samples | Multi-Tool Tasks | Parallel Turns | Declared Unique Schemas | Called Tools (`>=3` tasks) | Inferred Output Keys | JSON Resp Rate | Prompt-Echo Drop (`FEEDS`) | Eval Seen (`>=1` / `>=3`) | Eval Seq Recall | Eval Clean `FEEDS` Recall |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **`graphsyn.jsonl`** | 78,444 | 32,126 (41.0%) | 17,202 | 14,730 (0 collisions) | 11,494 / 13,630 | 9,475 | 100.0% (78,700) | 62.1% (9,149 clean) | 78.6% / 48.1% | 51.0% | 63.5% |
| **`looptool_23k_messages.jsonl`** | 23,040 | 17,954 (77.9%) | 13,372 | 21,468 (20,814 names) | 8,190 / 13,966 | 9,258 | 100.0% (82,396) | 75.7% (3,567 clean) | 66.1% / 34.5% | 53.4% | 60.1% |

- **Declaration fidelity:** `178,096 / 178,109` calls in `graphsyn.jsonl` and `110,853 / 110,856` calls in `looptool_23k_messages.jsonl` match their declared `<tools>` schemas.
- **Domain grouping:** `looptool_23k_messages.jsonl` retains ToolBench `category` metadata on tools, enabling optional domain/category cold-start edges alongside `graphsyn.jsonl`'s namespace-free 14,730-tool catalog.

### Why the Remaining 8 Subsets Were Excluded as Primary Catalogs
- **Catalog too small for FDR to fail:** `tau_train.jsonl` (16 schemas), `apigen_mt_5k.jsonl` (26 declared schemas + 41 undeclared alias call names), `hardgen_bfcl_multi_turn.jsonl` (130 declared schemas + 502 undeclared alias call names; useful only as a secondary parallel-calling stress test).
- **Missing `<tool_response>`s or single-turn:** `xlam_function_calling_60k.jsonl` (4 responses), `when2call.jsonl` (4 responses, 8 multi-tool tasks), `toolace.jsonl` (335 responses, 17.8% eval seen), `glaive_function_calling_v2.jsonl` (11 multi-tool tasks).
- **Excessive one-off tool churn:** `buttoninstruct.jsonl` (21,093 schemas, 51,212 clean `FEEDS`, but only 2.3% of eval multi-tool tasks have all tools seen `>=3` times).

---

## 5. Artifacts Produced

1. [trace_datasets/to-tool-call-datasets/](../trace_datasets/to-tool-call-datasets/) — Full local copy of all 10 JSONL files + `README.md`.
2. [scripts/audit_to_tool_call.py](../scripts/audit_to_tool_call.py) — Reusable deterministic audit script.
3. [audits/to_tool_call_audit.md](../audits/to_tool_call_audit.md) & [audits/to_tool_call_audit.json](../audits/to_tool_call_audit.json) — Complete per-file and cross-file audit metrics.
4. Updated [plan.md](../plan.md) (v1.01), [task-2.md](./task-2.md) (v1.01), and [task-3.md](./task-3.md) (v1.01) to anchor around `graphsyn.jsonl` and `looptool_23k_messages.jsonl` and eliminate redundant exploration.
