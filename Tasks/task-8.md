# Task 8: Fix Diagnosed Retrieval & Ranking Flaws in `scripts/eval_tag.py`

**Version:** `1.01`  
**AGY CLI Session ID:** `ea6217b7-9f91-47c0-aa6e-f41f02e92b4f`  
**Status:** `DONE`

## Changelog
- `1.01` — Implemented and verified all four retrieval/ranking fixes across `scripts/eval_tag.py` and `docs/tag_queries.md` (`v1.04`); passed Gate 1 (`--limit 100` with `--use-shortest`), Gate 2 (`--limit 300 --latency-runs 500` saved to `audits/task8_smoke_eval.{json,md}`), and Gate 3 (`py_compile`, hygiene, and git sync).
- `1.0` — Created Task 8 specification documenting the four root causes diagnosed in Phase 3's 100-episode smoke audit ([phase3_smoke_eval.md](../audits/phase3_smoke_eval.md)), unified single-hyperparameter fixes for `Q1b`, `Q2`, fusion (`Trace-Enriched TAG` and `Schema-Only TAG`), `Q3` injection, and `Q4` `healthier_alts`, plus Verification Gates 1–3 prior to Phase 4's full evaluation sweep.

---

## 1. Problem Statement & Diagnosed Phase 3 Root Causes

Phase 3's 100-episode smoke verification ([phase3_smoke_eval.md](../audits/phase3_smoke_eval.md)) established clean infrastructure parity, `0` Lucene/Relate errors, and solid `L >= 2` / `ProdCov` / `Q4` signals, while diagnosing four concrete retrieval and ranking bugs causing `Trace-Enriched TAG` (`Q1b + Q2–Q4`) and `Schema-Only TAG` (`Q1a + Q5`) to drop already-retrieved gold chains against steelman `FDR-Trace` (`Q1c`):

| Dataset (`N=100`, `hybrid`) | `Q1a` (`FDR-Flat`) | `Q1b` (Phase 3 seeds) | `Q1c` (`FDR-Trace`) | `Q1b[:8] ∪ Q2[:20]` | Phase 3 `TAG` `@10` |
|---|---:|---:|---:|---:|---:|
| `graphsyn` | 24 | 23 | 31 | 48 | 37 (`-11` lost) |
| `looptool_23k` | 29 | 18 | 45 | 45 | 29 (`-16` lost) |

1. **`Q1b` seed self-sabotage (`29 -> 18` on `looptool_23k` before `Q2` runs):**
   - Phase 3 `Q1B_VEC` / `Q1B_HYBRID` omitted `tool_trace_ft` (hybrid) and `log(1 + call_count)` (`freq_alpha = 0.02`) that `Q1c` (`FDR-Trace`) used, and multiplied tightly clustered BGE `[0.80, 0.90]` scores by `(1 - 0.08 * error_rate)`, knocking rank `0..5` gold tools out of `Q1b[:8]`. Aligning `Q1b` to `Q1c` drops `0`-gold-seed episodes (`37 -> 31` on `graphsyn`; `35 -> 20` on `looptool_23k`) and raises `Q1b[:8] ∪ Q2` ceiling (`48 -> 55` and `45 -> 70`).
2. **Unweighted `Q2` expansion (`max(w)` over 8 seeds, no query cosine, `LIMIT 20` truncation):**
   - Passing unweighted `$seed_ids` treated noisy rank-7 seeds identically to rank-0 seeds; `max(w)` ignored multi-seed consensus; omitting `vector.similarity.cosine(cand.embedding, $query_vec)` elevated low-relevance neighbors; and `LIMIT 20` truncated valid 1-hop bridges (`+2` to `+4` full chains unlocked between `20` and `40–45`).
3. **Blind `_rrf_merge` clobbering (`Trace-Enriched TAG` and `Schema-Only TAG`):**
   - `_rrf_merge(..., anchor_k=2, rrf_k=4, w_q2=0.95)` blindly pushed `Q2` ranks `0..19` ahead of `Q1b` ranks `2..7` regardless of actual bridge strength or `Q1b` score, and similarly caused `Schema-Only TAG` (`Q1a + Q5`) to lose on `graphsyn` (`0.24 -> 0.20` `hybrid`, `0.20 -> 0.13` `vec`) via weak `ParamKey` peers.
4. **`Q4` `healthier_alts` slot stealing on `looptool_23k` (`72/100` triggers):**
   - In Relate's `[0, 1]` rebounded cosine scale, `alt_sim_min = 0.85` (`0.70` raw BGE cosine) matched distinct sibling endpoints inside `_for_<api>` / `category` domains (`same_name = 0` across all `350` audited `looptool_23k` contrasting pairs; `51/213` gold tools in the smoke slice have `error_rate >= 0.25`). Unconditionally **inserting** `alt_id` before `t` stole `@10` slots on `72/100` `looptool_23k` episodes (`0.2900` `@10` vs `0.6200` `@B=6000`).

---

## 2. Planned Fixes (Single Shared Hyperparameter Set)

All changes lock **one shared `PARAMS` configuration** across both `graphsyn` and `looptool_23k` (zero per-dataset tuning), maintain strict `row_idx % 5` train/eval isolation, preserve zero-trace parity between `FDR-Flat` and `Schema-Only TAG`, and run against the exact Phase 2 `stores/*.rl` bundles (`Relate v1.6.0`, `'NONE'` vector index):

1. **Align `Q1b` (`Q1B_VEC`, `Q1B_HYBRID`) with `Trace-Enriched TAG` trace access:**
   - Use `tool_trace_ft` in `Q1B_HYBRID` and `* (1.0 + $freq_alpha * log(1.0 + coalesce(t.call_count, 0)))` in both `Q1B_VEC` and `Q1B_HYBRID`.
   - Remove the destructive multiplicative `error_rate` penalty from initial `top-80` seed retrieval (`Q1b` matches `Q1c` top-`80` seeds identically, cleanly isolating flat vs. graph traversal), returning `error_rate` and `call_count` for gentle post-discovery tie-breaking and `Q4` inspection.
2. **Upgrade `Q2_EXPAND` (and seed-weighted `Q5_SCHEMA_ONLY`):**
   - Pass rank-decayed seed weights `$seeds = [{id, weight: 1 / (1 + 0.25 * rank)}]` via `UNWIND $seeds AS s MATCH (seed:Tool {id: s.id})`.
   - Deduplicate multiple edges per `(seed, cand)` with `max(w) AS per_seed_w`, then aggregate across distinct seeds via `sum(s.weight * per_seed_w) AS raw_bridge_score` and `count(DISTINCT s.id) AS seed_support`.
   - Score with `vector.similarity.cosine(cand.embedding, $query_vec) AS query_sim` (`bridge_score = raw_bridge_score * max(0.05, query_sim - 0.5)`), widen `k_bridges = 45` (`k_cold = 40` for `Q5`), and apply the same weighted-seed + `query_sim` pattern to `Q5_SCHEMA_ONLY` (preserving zero trace data).
3. **Replace blind `_rrf_merge` with score-aware, absolute-calibrated `_fuse_candidates`:**
   - Keep `anchor_k = 2` top `Q1` seeds anchored, then rank remaining candidates by `w_q1 * q1_rel + w_graph * sec_norm + w_qsim * out_of_pool_sim - err_tiebreak * trusted_err`, where `sec_norm` combines absolute saturation `g / (g + g_sat)` with relative score/rank (`0.4 + 0.6 * g_rel`) so weak graph/schema edges (e.g., sparse `ParamKey` matches on `graphsyn`) cannot overwhelm strong `Q1` seeds while genuine multi-seed bridges and domain peers rise cleanly into `@5` / `@10` / `@20`.
   - Set `Q3` gap injection to `q3_inject_after = 8, max_q3_inject = 2` so missing required-parameter producers fill slots `8..9` without evicting high-confidence `Q2` bridges in slots `2..7`.
4. **Fix `Q4` `healthier_alts` slot competition:**
   - Tighten `Q4_BATCH_AND_ALTS`: require `coalesce(t.call_count, 0) >= 5`, `warn_err = 0.30`, and `alt_sim_min = 0.92`, returning `alt.name` alongside `id`, `err`, `calls`, `sim` as structured executor metadata (sorted in Python by `(-sim, err)`).
   - Never insert `alt` as an extra `@10` slot; execute a **1-for-1 replacement** (`t -> alt`) only when `t` and `alt` are high-confidence functional near-duplicates (`alt.name == t.name` or (`alt.sim >= 0.96` and description token `jaccard >= 0.75` and name token `jaccard >= 0.50`)), while gentle post-discovery `err_tiebreak = 0.05` (for `call_count >= 5`) lowers mean error rate across uncorroborated candidates.
5. **Sync normative documentation:**
   - Update [docs/tag_queries.md](../docs/tag_queries.md) (`v1.04`) with updated `Q1b`, `Q2`, `Q4`, and `Q5` Cypher templates.

---

## 3. Verification Gates & Measured Results

- [x] **Gate 1 (`--limit 100` strided, `vec` + `hybrid`, `--use-shortest`):** `0` HTTP/Cypher/Lucene `42N06` errors (`15/15` adversarial FT checks), `100/100` `FDR-Flat` vs. `Schema-Only TAG` `Q1a` parity, `max_tokens_seen <= B` across `{1500, 3000, 6000}`, and stage losses resolved (`graphsyn hybrid`: `Q1b[:8] ∪ Q2 = 55`, `Final@10 = 40` vs. Phase 3 `37`; `looptool_23k hybrid`: `Q1b[:8] ∪ Q2 = 70`, `Final@10 = 60` vs. Phase 3 `29`).
- [x] **Gate 2 (`--limit 300 --latency-runs 500`, `vec` + `hybrid`):** Saved to [audits/task8_smoke_eval.json](../audits/task8_smoke_eval.json) and [audits/task8_smoke_eval.md](../audits/task8_smoke_eval.md). Under one shared `PARAMS` configuration across both corpora:
  - `Trace-Enriched TAG` beats both `FDR-Flat` and `FDR-Trace` across all 4 `(dataset, seed_mode)` settings on `All Full@10` (`+7.7` to `+18.0 pp` over `FDR-Trace`; `+8.3` to `+25.3 pp` over `FDR-Flat`), `All Full@20` (`+7.0` to `+17.0 pp`), `Full@B=3000`/`6000` (`+7.0` to `+28.3 pp`), `L>=2 Full@10` (`+14.5` to `+22.7 pp`), `L>=2 Bridge@10` (`+6.2` to `+13.3 pp`), `ProdCov Req@10` (`0.8750–0.9231` vs. `0.4286–0.6500`), `Mean Err@10` (`-19%` to `-33%`), `Alt Win@10` (`+3.3` to `+27.8 pp`), and Regime 2 `FDR-Iterative` (`1` round vs. `1.16–2.83` rounds).
  - `Schema-Only TAG` beats `FDR-Flat` on `@10` in all 4 settings (`+0.7 pp` `graphsyn` `vec`/`hybrid`; `+4.0 / +5.0 pp` `looptool_23k` `vec`/`hybrid`), eliminating Phase 3's RRF clobbering loss.
  - Warm `N=500` latencies on exact `'NONE'` `.rl` stores: `graphsyn` `TAG_hot_path_total_vec = 17.43 / 18.64 ms` (`Q2 = 3.63 / 4.27 ms`), `looptool_23k` `TAG_hot_path_total_vec = 21.52 / 27.36 ms` (`Q2 = 3.66 / 4.98 ms`).
- [x] **Gate 3 (Hygiene & Git Sync):** Clean `py_compile`, zero scratch files in tracked paths, updated `repomap.md`, committed atomically, and pushed to `origin/main`.
