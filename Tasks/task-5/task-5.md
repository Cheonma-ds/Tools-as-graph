# Task 5: Pre-Implementation Audit Checklist (9 Open Issues)

**Version:** `1.0`  
**AGY CLI Session ID:** `1748f71c-a245-48e6-9d47-ff1b7ef480e9`  
**Status:** `DONE`

## Changelog
- `1.0` — Created `Tasks/task-5/task-5.md` recording the completed pre-implementation audit checklist across all 9 open issues (4 documentation bugs/contradictions and 5 empirical/environment assumptions) prior to Phases 2–4.

---

**Goal:** Diagnose, empirically verify, resolve, and reconcile all 4 documentation bugs/contradictions and 5 untested assumptions before building `ingest_mcp_graph.py` and `eval_tag.py`.

---

## Part A — 4 Bugs & Contradictions in Existing Docs

### 1. `FDR-Flat` trace-metadata leakage & `null` `error_rate` filtering in `Q1`
- [x] **1.1 Diagnose:** Verified empirically on `Relate v1.5.0` that `WHERE t.error_rate <= 0.5` silently drops `error_rate: null` nodes, `Q1` scaled scores by `error_rate` (leaking trace metadata into `FDR-Flat` and `Schema-Only TAG`), `db.index.fulltext.queryNodes` rejects Lucene punctuation/empty strings and lacks `{limit: $k_ft}`, and `tool_ft` omitted parameter text ([eval_protocol.md](../../docs/eval_protocol.md) §3 parity).
- [x] **1.2 Design:** Unified `t.search_text` + `t.trace_text` (`2.1x` faster single-prop fulltext), split `Q1` into zero-trace `Q1a` (`Q1a-vec` / sanitized `Q1a-hybrid`), null-safe reliability-aware `Q1b`, and `FDR-Trace` `Q1c`.
- [x] **1.3 Update Docs:** Updated [docs/tag_queries.md](../../docs/tag_queries.md) (`v1.01`), [docs/eval_protocol.md](../../docs/eval_protocol.md) (`v1.01`), [plan.md](../../plan.md) (`v1.05`), and [audits/pre_build_audit.md](../../audits/pre_build_audit.md) (`v1.0`).

### 2. `Schema-Only TAG` (`Q5`) & `IN_DOMAIN` coverage collapse on `graphsyn.jsonl`
- [x] **2.1 Diagnose:** Verified `outputSchema` is `0/14,730` (`graphsyn`) and `0/21,468` (`looptool_23k`), rendering `Q5`'s `(peer)-[:EMITS]->(:OutputKey)` empty under zero traces. `graphsyn` has `0` `category` tools (`0%` eval pair coverage) and `816` prefix-paired tools (`0.48%` eval pair coverage) vs. `60.3%` `category` pair coverage on `looptool_23k`. Non-generic `Param` sharing + param-in-peer-text covers `35.6%` (`graphsyn`) and `63.9%` (`looptool_23k`).
- [x] **2.2 Design:** Added `(:ParamKey {id, leaf_key, df, is_generic})` hubs (`df <= 50` yields `12.44`/`10.35` raw peer deg) and `(:Tool)-[:MENTIONS_PARAM_KEY]->(:ParamKey)` edges, and rewrote `Q5` via `CALL (seed) { UNION ALL }` (`4.64 ms` P50 / `5.07 ms` P95 at `21,468` tools).
- [x] **2.3 Update Docs:** Updated [docs/tag_queries.md](../../docs/tag_queries.md) (`v1.01`), [docs/eval_protocol.md](../../docs/eval_protocol.md) (`v1.01`), [plan.md](../../plan.md) (`v1.05`), and [audits/pre_build_audit.md](../../audits/pre_build_audit.md) (`v1.0`).

### 3. Arithmetic contradiction in parallel-episode vs. multi-tool episode counts (`4,385 > 4,247`)
- [x] **3.1 Diagnose:** Reproduced exact eval split counts ([audits/pre_build_data_audit.json](../../audits/pre_build_data_audit.json)): `4,385` (`looptool_23k`) and `4,309` (`graphsyn`) counted any parallel round (`>=2` calls), including `467` (`looptool_23k`) and `1,091` (`graphsyn`) same-tool repeat-parallel episodes (`|G_t| == 1`). Multi-tool parallel-round episodes are `3,918` / `3,218`, and distinct-pair `|P_gold_t| >= 1` (`a != b`) cohorts are `3,852` / `3,003`.
- [x] **3.2 Design:** Separated total parallel-round counts (`4,309`/`4,385`), same-tool repeat counts (`1,091`/`467`), and distinct-pair `Parallel-Batch Accuracy` cohorts (`3,003`/`3,852`).
- [x] **3.3 Update Docs:** Reconciled [audits/eval_hygiene_audit.md](../../audits/eval_hygiene_audit.md) (`v1.01`), [docs/eval_protocol.md](../../docs/eval_protocol.md) (`v1.01`), [plan.md](../../plan.md) (`v1.05`), and [audits/pre_build_audit.md](../../audits/pre_build_audit.md) (`v1.0`).

### 4. Stale `to_arrow()` / Arrow IPC capability claim
- [x] **4.1 Diagnose:** Confirmed [plan.md](../../plan.md) (`v1.04`) already replaced Section 4 row 5, while `plan.md` line 177 (`embedded`), `docs/eval_protocol.md` line 79 (`relate-python`), and `Tasks/task-4/task-4.md` §1 retained residual references.
- [x] **4.2 Design:** Standardized all active runtime specs on `relate serve --http` (`httpx` persistent client), `--mcp`, and `.rl`/directory stores.
- [x] **4.3 Update Docs:** Updated [plan.md](../../plan.md) (`v1.05`), [docs/eval_protocol.md](../../docs/eval_protocol.md) (`v1.01`), [Tasks/task-4/task-4.md](../task-4/task-4.md) (`v1.02`), and [audits/pre_build_audit.md](../../audits/pre_build_audit.md) (`v1.0`).

---

## Part B — 5 Untested Assumptions

### 5. Relate exact $O(N)$ vector-scan latency at `14.7k`–`21.5k` tools vs. `<20 ms` P95 gate
- [x] **5.1 Benchmark:** Benchmarked `14,730` and `21,468` tools (`384`-dim) in [scripts/bench_relate_scale.py](../../scripts/bench_relate_scale.py), [scripts/profile_relate_queries.py](../../scripts/profile_relate_queries.py), and 21.5k `UNWIND` runs: `vector(..., 384, FLOAT32)` reduced `Q1_vec` from `27.24 ms` P95 (`LIST<FLOAT>`) to `8.07 ms` P95 (`14.7k`) and `11.84 ms` P95 (`21.5k`), and `UNWIND` + explicit 1–2 hop / `UNION ALL` cut `Q2` (`168 ms -> 2.05 ms` P95), `Q3` (`23.8 ms -> 2.08 ms` P95), `Q4` (`2.61 ms` P95), and `Q5` (`35.2 ms -> 5.07 ms` P95).
- [x] **5.2 Design:** Verified `Q1-vec + Q2–Q4` meets `<20 ms` P95 even at `21,468` tools, while quantifying `tool_ft` single-prop fulltext overhead (`32.6 ms` P50 at `14.7k`) separately for `Q1-hybrid`.
- [x] **5.3 Update Docs:** Recorded full benchmark tables in [audits/pre_build_audit.md](../../audits/pre_build_audit.md) (`v1.0`) and [audits/relate_scale_benchmark.json](../../audits/relate_scale_benchmark.json), and updated [plan.md](../../plan.md) (`v1.05`), [docs/tag_queries.md](../../docs/tag_queries.md) (`v1.01`), and [docs/eval_protocol.md](../../docs/eval_protocol.md) (`v1.01`).

### 6. Missing embedding model & Python ML runtime
- [x] **6.1 Diagnose:** Audited RTX 4070 (`8 GB`), `9.7 GiB RAM`, broken `llama-server` symlink, system Python `3.12` (missing ML packages), `uv` wheel cache (`numpy`, `onnxruntime`, `pyarrow`, `mcp`), and cached HF `.safetensors` models (`BAAI/bge-small-en-v1.5`, `all-MiniLM-L6-v2`, `nomic-embed-text-v1.5`).
- [x] **6.2 Verify & Benchmark:** Pinned `BAAI/bge-small-en-v1.5` (`384`-dim, `CLS` pooling, BGE query instruction prefix, `Q4` `$alt_sim_min = 0.85` calibration) and specified a `uv`-managed `.venv` + `.npz` embedding precomputation workflow (gated on user sign-off before installing `torch`/`sentence-transformers` at Phase 2 start).
- [x] **6.3 Update Docs:** Updated [plan.md](../../plan.md) (`v1.05`), [docs/tag_queries.md](../../docs/tag_queries.md) (`v1.01`), [docs/eval_protocol.md](../../docs/eval_protocol.md) (`v1.01`), and [audits/pre_build_audit.md](../../audits/pre_build_audit.md) (`v1.0`).

### 7. Prevalence of `required: true` parameters in `graphsyn` and `looptool_23k` schemas
- [x] **7.1 Diagnose:** Verified `96.4%` (`graphsyn`) and `95.7%` (`looptool_23k`) of param-bearing tools populate non-empty `"required"`, covering `63.96%`/`57.88%` of params, `66.1%`/`88.5%` of train `FEEDS_PARAM` edges, and `395`/`218` eval episodes in `D_t` (`522`/`234` including optional params).
- [x] **7.2 Design:** Kept `Q3` strict on `required: true` and added `Producer Coverage (All Params)` as a companion metric.
- [x] **7.3 Update Docs:** Updated [docs/eval_protocol.md](../../docs/eval_protocol.md) (`v1.01`), [plan.md](../../plan.md) (`v1.05`), and [audits/pre_build_audit.md](../../audits/pre_build_audit.md) (`v1.0`).

### 8. Actual `FEEDS` / `FOLLOWED_BY` graph coverage across the `4,971` / `4,247` multi-tool eval episodes
- [x] **8.1 Diagnose:** Measured exact graph coverage ([audits/pre_build_data_audit.json](../../audits/pre_build_data_audit.json) + `CO_OCCURS`): `FEEDS | FOLLOWED_BY` covers `76.6%` (`graphsyn`) / `83.5%` (`looptool_23k`) of multi-hop (`L >= 2`) episodes, and `46.3%` / `11.8%` overall before `CO_OCCURS` (`79.7%` / `81.1%` overall with within-episode `CO_OCCURS`); identified `24x` cross-topic `FOLLOWED_BY` inflation across user turns (`looptool_23k`) and `~30%` prompt bias toward first tools.
- [x] **8.2 Design:** Mandated strictly within-episode `FOLLOWED_BY` and `CO_OCCURS` mining, bidirectional `Q2` expansion, and separate reporting of `Multi-Hop (L >= 2)` and `All Multi-Tool` slices.
- [x] **8.3 Update Docs:** Updated [plan.md](../../plan.md) (`v1.05`), [docs/tag_queries.md](../../docs/tag_queries.md) (`v1.01`), [docs/eval_protocol.md](../../docs/eval_protocol.md) (`v1.01`), and [audits/pre_build_audit.md](../../audits/pre_build_audit.md) (`v1.0`).

### 9. Gap between `plan.md` (stops at offline eval) and `idea_proposal.md`'s code-mode & MCP prototype goals
- [x] **9.1 Diagnose:** Mapped [idea_proposal.md](../../idea_proposal.md) selection/sequencing/parallelism/code-mode/3-consumer claims against [plan.md](../../plan.md) and [relate_surface_verification.md](../../audits/relate_surface_verification.md).
- [x] **9.2 Design:** Defined Phase 5 (`tag_mcp_server.py`: `plan_tools`, `compile_codemode_skeleton`, `audit_tool_graph` over `.rl` / `--read-only=live`) gated behind Phase 4, and expanded `Q6` in [docs/tag_queries.md](../../docs/tag_queries.md) to include uncalled/dead-end and hot-chain queries.
- [x] **9.3 Update Docs:** Updated [plan.md](../../plan.md) (`v1.05`), [docs/tag_queries.md](../../docs/tag_queries.md) (`v1.01`), and [audits/pre_build_audit.md](../../audits/pre_build_audit.md) (`v1.0`).
