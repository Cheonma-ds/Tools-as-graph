# Task 7: Implement & Verify Phase 3 Evaluation Harness (`scripts/eval_tag.py`)

**Version:** `1.0`  
**AGY CLI Session ID:** `68d94d19-1635-4459-ba9b-13c0f22e2f74`  
**Status:** `TODO`

## Changelog
- `1.0` — Created Phase 3 implementation and verification specification covering `scripts/eval_tag.py` (Regime 1 baselines + TAG, Regime 2 `FDR-Iterative`, exact metric evaluators, `v1.6.0` vector-quantization/latency checks, and verification gates prior to the full Phase 4 benchmark sweep).

---

## 1. Goal & Scope

Build and verify **`scripts/eval_tag.py`** to implement all Regime 1 and Regime 2 baselines and TAG retrieval pipelines against live **`Relate v1.6.0`** (`relate serve --http` on `stores/graphsyn.rl` and `stores/looptool_23k.rl`) using the precomputed `384`-dim `BAAI/bge-small-en-v1.5` `.npz` caches in `cache/`.

**Phase 3 boundary:**
- **In scope (Task 7):** Implement `scripts/eval_tag.py`, validate every query path (`Q1a`, `Q1b`, `Q1c`, `Q2`–`Q5`, `FDR-Iterative`), resolve the open `Q2`/`tool_vec` technical checks below, verify baseline parity/isolation and deterministic metric scoring on smoke cohorts, and validate warm P50/P95 Relate latency.
- **Next step (Phase 4, once Task 7 passes):** Run the full multi-dataset evaluation sweep across all `4,971` (`graphsyn`) and `4,247` (`looptool_23k`) eval episodes and apply the Go / Pivot / Stop gate in [plan.md](../plan.md#L193-L199).

---

## 2. Verified Phase 2 Assets Already in Place

- **Relate runtime & stores ([phase2_ingestion_summary.json](../audits/phase2_ingestion_summary.json)):**
  - Installed binary: `Relate v1.6.0` (remember post-verb CLI flags: `relate serve --database ... --http <port> --read-only`).
  - `stores/graphsyn.rl` (`45.07 MB`, `14,730` `Tool`s, `2,932` `FEEDS`, `6,434` `FOLLOWED_BY`, `13,373` `CO_OCCURS`, `4,971` eval episodes; `serve_rl_rss_mb: 411.0`).
  - `stores/looptool_23k.rl` (`63.86 MB`, `21,468` `Tool`s, `22,908` `FEEDS`, `1,319` `FOLLOWED_BY`, `10,602` `CO_OCCURS`, `4,247` eval episodes; `serve_rl_rss_mb: 545.9`).
  - Both stores currently use `tool_vec` with explicit `vector.quantization.type: 'NONE'` and Ontology Spec `1.2.0`.
- **Precomputed `.npz` embeddings ([precompute_embeddings.py](../scripts/precompute_embeddings.py)):**
  - `cache/{dataset}_tool_embeddings.npz`: keys `tool_ids`, `tool_embeddings`.
  - `cache/{dataset}_eval_embeddings.npz`: keys `episode_ids`, `query_embeddings` (prefixed `query_text`), `raw_query_embeddings` (`raw_prompt`), `iter_keys` (`"{episode_id}::r{r_idx}"`), `iter_embeddings`.
  - Using cached `.npz` embeddings keeps `torch`/`sentence-transformers` out of memory while `relate serve` runs (`9.7 GiB` host RAM constraint).
- **Shared helpers ([tag_common.py](../scripts/tag_common.py)):**
  - `parse_corpus_split`, `RelateClient`, `sanitize_ft_query`, `free_port`, `wait_for_http`, `get_rss_mb`.
  - `CorpusData.eval_episodes` already extracts `episode_id`, `source_file`, `row_idx`, `ep_idx`, `t_idx`, `raw_prompt`, `prior_tools`, `query_text`, `iter_queries`, `rounds`, `gold_tools`, and `in_ep_flows`.

---

## 3. Files to Read Before Coding

- **[docs/tag_queries.md](../docs/tag_queries.md)** (`v1.03`): Exact Cypher for `Q1a-vec`, `Q1a-hybrid`, `Q1b`, `Q1c`, `Q2` (+ `SHORTEST 1`), `Q3`, `Q4`, `Q5`, and `$safe_query_text` fallback rules.
- **[docs/eval_protocol.md](../docs/eval_protocol.md)** (`v1.01`): Regime 1 & 2 rules, episode slices (`All Multi-Tool`, `Multi-Hop L >= 2`, `Seen-Tool` vs. `Cold-Start`), `Exact ID` vs. `Intent-Equivalent`, and exact metric equations.
- **[plan.md](../plan.md)** (`v1.05`, Sections 6–7): Phase 3–4 deliverables and Go/Pivot/Stop thresholds.
- **[Tasks/task-6.md](./task-6.md)** (`v1.01`): `Relate v1.6.0` vector quantization, fulltext caching/escaping, `SHORTEST 1`, and read-only subquery rules.
- **[scripts/tag_common.py](../scripts/tag_common.py)** & **[scripts/ingest_mcp_graph.py](../scripts/ingest_mcp_graph.py)**: Existing `RelateClient`, `_start_relate_serve` pattern, and `eval_episodes` structure.
- **[audits/phase2_ingestion_summary.json](../audits/phase2_ingestion_summary.json)**: Exact store counts and `Q1`–`Q6` smoke-hit observations.

---

## 4. Open Technical Tensions to Resolve & Verify in Phase 3

1. **Exact `NONE` vs. calibrated `BINARY` (`ef`) vector index trade-off on real `bge-small-en-v1.5` embeddings:**
   - [task-6.md](./task-6.md) measured `Q1a_vec + Q2 + Q3 + Q4` P95 sum at `~20.47 ms` under `NONE` on `21,468` tools (right on the `<20 ms` gate), whereas calibrated `BINARY` (`ef=100`) ran `~11.5 ms` (`5.51 ms` `Q1a_vec` P95) with `0.9725` synthetic `Recall@20`.
   - Measure real `Q1-vec + Q2–Q4` warm P50/P95 on both `stores/*.rl` bundles first, and check exact cosine vs. `BINARY` (`ef=100`) recall on real `cache/*.npz` embeddings if `NONE` exceeds `20 ms` P95. Any index setting must stay identical across all baselines (`FDR-Flat`, `FDR-Trace`, `TAG`).
2. **`looptool_23k` `Q2` coverage & edge-threshold calibration (`schema_match` vs. `value_flow`):**
   - [phase2_ingestion_summary.json](../audits/phase2_ingestion_summary.json) recorded `"q2": 0` on the single arbitrary smoke seed and `22,108` `schema_match` vs. `800` `value_flow` `FEEDS` edges on `looptool_23k`.
   - Verify on multi-hop (`L >= 2`) episodes whether `Q2` expands normally across real `looptool_23k` seeds and check `schema_match` confidence (`<= 0.35`) vs. `$min_feeds_conf` (`0.35`), `$min_follow_prob`, `$min_co_prob`, `$m_seeds`, and `$k_bridges`. Lock one fixed hyperparameter set without tuning per eval dataset.
3. **Strict baseline parity & zero leakage:**
   - `FDR-Flat` (`Q1a`) and `Schema-Only TAG` (`Q1a + Q5`) must never use `error_rate`, `call_count`, `trace_text`, `FOLLOWED_BY`, `CO_OCCURS`, or trace-mined `FEEDS`.
   - `Q1a-hybrid` / `Q1b-hybrid` / `Q1c-hybrid` must apply `sanitize_ft_query()` and fall back cleanly to the vector-only query when sanitized text is empty (`""` throws Lucene `42N06`).
   - Keep Regime 1 (`single-shot`) and Regime 2 (`FDR-Iterative`) strictly separated in outputs.

---

## 5. Implementation Checklist (`scripts/eval_tag.py`)

- [ ] **5.1 Runtime & Data Loading**
  - Reuse `.venv` packages (`httpx`, `numpy`, `tiktoken`) and launch `relate serve --database stores/{dataset}.rl --http <port> --read-only` via a persistent `RelateClient` (never cold CLI per query; zero `torch` loaded alongside `relate serve`).
  - Load `CorpusData.eval_episodes` (via `parse_corpus_split`) aligned by `episode_id` with `cache/{dataset}_eval_embeddings.npz`, plus `tiktoken` JSON schema token counts per catalog tool.
  - Provide clean CLI flags: `--datasets` (`graphsyn looptool_23k`), `--k-values` (`5 10 20`), `--budgets` (`1500 3000 6000`), `--seed-modes` (`vec hybrid`), `--limit` (smoke subset vs. full eval), `--latency-runs` (`>= 500`), `--output-json`, `--output-md`.

- [ ] **5.2 Regime 1 & Regime 2 Retrieval Pipelines**
  - **FDR-Flat (`Q1a-vec`, `Q1a-hybrid`):** Top-`k` / top-`@B` strictly from `Q1a` (`tool_vec` / `tool_ft`), zero trace fields.
  - **FDR-Trace (`Q1c-vec`, `Q1c-hybrid`):** Top-`k` / top-`@B` from `Q1c` (`tool_vec` + `tool_trace_ft` + `log(1 + call_count)`), zero graph hops.
  - **Schema-Only TAG (`Q1a + Q5`):** `Q1a` seeds + `Q5` (`Domain`, `ParamKey`, `MENTIONS_PARAM_KEY`, `schema_match`), merged/ranked deterministically without runtime trace edges.
  - **Trace-Enriched TAG (`Q1b + Q2 + Q3 + Q4`):** `Q1b` reliability-aware seeds -> `Q2` bidirectional bridge/co-occurrence expansion (+ optional `SHORTEST 1` anchor bridging) -> `Q3` missing required-`Param` producer completion -> `Q4` induced `FEEDS` topological stage partitioning (`in_deg` excluding `CO_OCCURS`) & healthier-alternative surfacing.
  - **Regime 2 (`FDR-Iterative`):** Multi-round `Q1a` retrieval over `ep["iter_queries"]` (`iter_embeddings`), tracking retrieval round-trips ($1$ vs. $L$), cumulative schema tokens across rounds, and end-of-episode union recall.

- [ ] **5.3 Exact Metric & Slice Evaluators ([eval_protocol.md](../docs/eval_protocol.md))**
  - **Slices:** `All Multi-Tool` (`4,971` / `4,247`), `Multi-Hop L >= 2` (`2,300` / `546`), `Seen-Tool` (`>=1` and `>=3`), and `Cold-Start` (`0` train calls), scored under both **`Exact Tool ID`** (primary) and **`Intent-Equivalent`** (`(name, sorted_param_names, norm_desc)`).
  - **Problem 1:** `Bridge-Tool Recall@k` ($L \ge 2$, downstream rounds $\ge 2$ or prompt lexical overlap $\le 1$ feeding/preceding another gold tool) and `Full-Chain Recall@k` & `@B` (`tiktoken` schema token packing).
  - **Problem 2:** `Producer Coverage (Required Params)` and `Producer Coverage (All Params)` over `(consumer_tool, param)` pairs with in-episode `value_flow` or train-verified `FEEDS_PARAM` upstream dependency.
  - **Problem 3:** `Parallel-Batch Accuracy` (Parallel-Pair P/R/F1 & Sequential-Order Precision vs. trivial `all-parallel` / `all-sequential` baselines on the `3,003` / `3,852` distinct-pair parallel cohorts) and `High-Failure Avoidance` (mean `error_rate` in $C_k$ and Healthy-Alternative Win Rate on contrasting clusters).
  - **Systems:** Mean prompt schema tokens vs. full catalog (`14,730` / `21,468`) and warm P50/P95 Relate query latency (`Q1-vec + Q2–Q4` hot-path vs. `Q1-hybrid`, excluding `.npz` lookup time).

---

## 6. Verification Checklist (Exit Gate for Task 7)

- [ ] **Smoke run end-to-end (`--limit 100` on `graphsyn` and `looptool_23k`):** Zero HTTP 4xx/5xx errors, zero Lucene `42N06` errors (including punctuation-only / empty sanitized queries), and valid non-empty JSON/Markdown report output.
- [ ] **Baseline isolation & parity check:** Confirm `FDR-Flat` and `Schema-Only TAG` share identical `Q1a` seeds; confirm `Schema-Only TAG` (`Q5`) produces non-zero expansion on `graphsyn` (via `ParamKey` / `MENTIONS_PARAM_KEY`) and `looptool_23k`; confirm `row_idx % 5 == 0` strict split isolation.
- [ ] **`Q2` & `Q3` non-trivial firing check:** Confirm `Q2` and `Q3` actually retrieve bridge/producer candidates across `L >= 2` episodes on **both** `graphsyn` and `looptool_23k` (investigating and resolving `looptool_23k`'s smoke `"q2": 0` observation).
- [ ] **Metric denominator & budget sanity:** Verify token-budget `@B` selections fit within $B$, distinct-pair parallel cohort sizes align with audited expectations (`3,003` / `3,852` on full eval), and `Producer Coverage` episode counts match [eval_protocol.md](../docs/eval_protocol.md) (`395`/`218` required, `522`/`234` all params).
- [ ] **Warm latency benchmark (`>= 500` queries):** Record warm P50/P95 latency for `Q1-vec + Q2–Q4` vs. `Q1-hybrid` on both `14.7k` and `21.5k` `.rl` stores, and confirm `NONE` vs. calibrated `BINARY` decision before Phase 4 full sweep.
- [ ] **Docs & Git sync:** Update [repomap.md](../repomap.md), update this task file (`Tasks/task-7.md` -> `DONE` with verification notes), and commit + verify push to `origin/main`.
