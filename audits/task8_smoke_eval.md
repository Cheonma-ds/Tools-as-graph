# Task 8 Verification Evaluation Report (`N=300` Strided, `N=500` Warm Latency)

**Version:** `1.01`  
**AGY CLI Session ID:** `ea6217b7-9f91-47c0-aa6e-f41f02e92b4f`

## Changelog
- `1.01` — Added side-by-side delta summary comparing Task 8 (`N=300`) `Trace-Enriched TAG` and `Schema-Only TAG` against `FDR-Flat`, `FDR-Trace`, Regime 2 `FDR-Iterative`, and Phase 3 (`N=100`, [phase3_smoke_eval.md](./phase3_smoke_eval.md)) across Exact & Intent-Equivalent metrics, stage retention, and warm latencies.
- `1.0` — Generated evaluation report via `scripts/eval_tag.py` across Regime 1, Regime 2, and warm Relate latency benchmarks.

---

## Executive Delta Summary (Task 8 `N=300` vs. Baselines & Phase 3 `N=100`)

### 1. `Trace-Enriched TAG` vs. `FDR-Flat`, `FDR-Trace`, and Phase 3 (`phase3_smoke_eval.md`)

*(Note: `graphsyn` has `0` duplicate `intent_key` schemas so Exact = Intent; `looptool_23k` has `61` exact-`intent_key` duplicates across `21,468` tools and showed identical Exact and Intent-Equivalent Full-Chain Recall on all `300` strided episodes across all 4 methods.)*

| Dataset (`Mode`) | Metric | `FDR-Flat` (`N=300`) | `FDR-Trace` (`N=300`) | Phase 3 `TAG` (`N=100`) | Task 8 `TAG` (`N=300`) | Δ vs. `FDR-Trace` | Δ vs. Phase 3 `TAG` |
|---|---|---:|---:|---:|---:|---:|---:|
| `graphsyn` (`vec`) | `All Full@10` (Exact / Intent) | 0.1600 | 0.1833 | 0.3500 | **0.3633** | **+18.0 pp** | +1.3 pp |
| `graphsyn` (`vec`) | `All Full@20` / `@B=3000` / `@B=6000` | 0.2200 / 0.2567 / 0.3300 | 0.2700 / 0.3000 / 0.3500 | 0.4300 / 0.4500 / 0.5100 | **0.4400 / 0.4867 / 0.5500** | **+17.0 / +18.7 / +20.0 pp** | +1.0 / +3.7 / +4.0 pp |
| `graphsyn` (`vec`) | `L>=2 Bridge@10` / `L>=2 Full@10` | 0.2825 / 0.1159 | 0.3253 / 0.1377 | 0.3891 / 0.2558 | **0.4532 / 0.3551** | **+12.8 / +21.7 pp** | +6.4 / +9.9 pp |
| `graphsyn` (`vec`) | `ProdCov Req@10` / `Mean Err@10` / `Alt Win@10` | 0.5000 / 0.0899 / 0.2963 | 0.4706 / 0.1003 / 0.2593 | 0.8000 / 0.0275 / 0.8333 | **0.9200 / 0.0672 / 0.5370** | **+44.9 pp / -33% / +27.8 pp** | +12.0 pp / +0.0397 / -29.6 pp |
| `graphsyn` (`hybrid`) | `All Full@10` (Exact / Intent) | 0.2167 | 0.3033 | 0.3700 | **0.4133** | **+11.0 pp** | +4.3 pp |
| `graphsyn` (`hybrid`) | `All Full@20` / `@B=3000` / `@B=6000` | 0.2833 / 0.3167 / 0.3533 | 0.3400 / 0.3533 / 0.3633 | 0.4500 / 0.4900 / 0.5200 | **0.5100 / 0.5667 / 0.6467** | **+17.0 / +21.3 / +28.3 pp** | +6.0 / +7.7 / +12.7 pp |
| `graphsyn` (`hybrid`) | `L>=2 Bridge@10` / `L>=2 Full@10` | 0.3192 / 0.1377 | 0.4172 / 0.2246 | 0.4395 / 0.2791 | **0.5201 / 0.3696** | **+10.3 / +14.5 pp** | +8.1 / +9.1 pp |
| `graphsyn` (`hybrid`) | `ProdCov Req@10` / `Mean Err@10` / `Alt Win@10` | 0.5882 / 0.0862 / 0.3889 | 0.6500 / 0.0884 / 0.3704 | 0.8182 / 0.0270 / 0.9167 | **0.9231 / 0.0668 / 0.5370** | **+27.3 pp / -24% / +16.7 pp** | +10.5 pp / +0.0398 / -38.0 pp |
| `looptool_23k` (`vec`) | `All Full@10` (Exact / Intent) | 0.2567 | 0.2633 | 0.3000 | **0.3400** | **+7.7 pp** | +4.0 pp |
| `looptool_23k` (`vec`) | `All Full@20` / `@B=3000` / `@B=6000` | 0.3300 / 0.3833 / 0.4600 | 0.3667 / 0.3867 / 0.4733 | 0.4200 / 0.4300 / 0.5400 | **0.4367 / 0.4567 / 0.5467** | **+7.0 / +7.0 / +7.3 pp** | +1.7 / +2.7 / +0.7 pp |
| `looptool_23k` (`vec`) | `L>=2 Bridge@10` / `L>=2 Full@10` | 0.2095 / 0.2045 | 0.2667 / 0.2045 | 0.4000 / 0.3846 | **0.3286 / 0.3636** | **+6.2 / +15.9 pp** | -7.1 / -2.1 pp |
| `looptool_23k` (`vec`) | `ProdCov Req@10` / `Mean Err@10` / `Alt Win@10` | 0.3333 / 0.1365 / 0.1948 | 0.5000 / 0.1312 / 0.2911 | 1.0000 / 0.0429 / 0.4737 | **0.8750 / 0.1063 / 0.3787** | **+37.5 pp / -19% / +8.8 pp** | -12.5 pp / +0.0634 / -9.5 pp |
| `looptool_23k` (`hybrid`) | `All Full@10` (Exact / Intent) | 0.2567 | 0.4000 | 0.2900 | **0.5100** | **+11.0 pp** | **+22.0 pp** |
| `looptool_23k` (`hybrid`) | `All Full@20` / `@B=3000` / `@B=6000` | 0.3600 / 0.3867 / 0.4700 | 0.4467 / 0.4567 / 0.5000 | 0.4300 / 0.4900 / 0.6200 | **0.5900 / 0.6267 / 0.6933** | **+14.3 / +17.0 / +19.3 pp** | **+16.0 / +13.7 / +7.3 pp** |
| `looptool_23k` (`hybrid`) | `L>=2 Bridge@10` / `L>=2 Full@10` | 0.2095 / 0.0909 | 0.3667 / 0.3182 | 0.4000 / 0.3846 | **0.5000 / 0.5455** | **+13.3 / +22.7 pp** | +10.0 / +16.1 pp |
| `looptool_23k` (`hybrid`) | `ProdCov Req@10` / `Mean Err@10` / `Alt Win@10` | 0.5000 / 0.1312 / 0.3383 | 0.4286 / 0.1278 / 0.4190 | 1.0000 / 0.0550 / 0.5737 | **0.8889 / 0.1017 / 0.4519** | **+46.0 pp / -20% / +3.3 pp** | -11.1 pp / +0.0467 / -12.2 pp |

### 2. `Schema-Only TAG` (`Q1a + Q5`) & Regime 2 `FDR-Iterative` vs. Single-Shot TAG

- **`Schema-Only TAG` (`@10` vs. `FDR-Flat`):**
  - `graphsyn` (`vec` / `hybrid`): `0.1667` vs `0.1600` (**+0.7 pp**) and `0.2233` vs `0.2167` (**+0.7 pp**), eliminating Phase 3's `-7.0 pp` / `-4.0 pp` RRF clobbering loss.
  - `looptool_23k` (`vec` / `hybrid`): `0.2967` vs `0.2567` (**+4.0 pp**) and `0.3067` vs `0.2567` (**+5.0 pp**), `@B=3000`/`6000` `hybrid` reaching `0.4333` / `0.5233` vs `0.3867` / `0.4700`.
- **Single-Shot `Trace-Enriched TAG` (`1` round) vs. Regime 2 `FDR-Iterative` (`N=300`):**
  - `graphsyn` (`vec` / `hybrid`): TAG **`0.3633 / 0.4133`** (`1,096 / 1,053` tok, `1` round) vs `FDR-Iterative` `0.1767 / 0.2733` (`1,976 / 1,972` cumul tok, `1.84` rounds); on `L>=2`, TAG **`0.3551 / 0.3696`** vs `0.1522 / 0.2609` (`3,009 / 3,035` cumul tok, `2.83` rounds).
  - `looptool_23k` (`vec` / `hybrid`): TAG **`0.3400 / 0.5100`** (`1,424 / 1,277` tok, `1` round) vs `FDR-Iterative` `0.2733 / 0.2900` (`1,497 / 1,441` cumul tok, `1.16` rounds); on `L>=2`, TAG **`0.3636 / 0.5455`** vs `0.3182 / 0.3182` (`2,834 / 2,670` cumul tok, `2.07` rounds).
- **Stage Retention (`N=300` `hybrid`):**
  - `graphsyn`: `Q1b@10 = 91`, `Q1b[:8] ∪ Q2 = 184`, `Post-Fusion@10 = 125`, `Post-Q3@10 = 124`, `Final@10 = 124`, `Final@20 = 153` (`Q4` triggers=`4`, swaps=`0`, `0` lost in `Q4`).
  - `looptool_23k`: `Q1b@10 = 120`, `Q1b[:8] ∪ Q2 = 198`, `Post-Fusion@10 = 153`, `Post-Q3@10 = 154`, `Final@10 = 153`, `Final@20 = 177` (`Q4` triggers=`238`, swaps=`56`, only `1` episode difference in `Q4`).
- **Warm Latencies (`N=500`, live `Relate v1.6.0` exact `'NONE'` index):**
  - `graphsyn`: `Q1b_vec` `8.80 / 9.55 ms`, `Q2` `3.63 / 4.27 ms`, `Q3` `2.59 / 3.37 ms`, `Q4` `2.26 / 2.59 ms`, `Q5` `7.16 / 17.41 ms`, **`TAG_hot_path_total_vec = 17.43 / 18.64 ms`** (`< 20 ms` P95; Phase 3 was `16.37 / 18.39 ms`).
  - `looptool_23k`: `Q1b_vec` `12.09 / 13.94 ms`, `Q2` `3.66 / 4.98 ms`, `Q3` `2.66 / 3.66 ms`, `Q4` `2.71 / 5.97 ms`, `Q5` `8.93 / 20.23 ms`, **`TAG_hot_path_total_vec = 21.52 / 27.36 ms`** (Phase 3 was `20.13 / 23.64 ms`).

---

## Detailed Report (`N=300` Strided Evaluation)

**Hyperparameters:** `m_seeds=8`, `seed_decay=0.25`, `k_bridges=45`, `k_cold=40`, `min_feeds_conf=0.36`, `min_follow_prob=0.1`, `min_co_prob=0.1`, `freq_alpha=0.02`, `err_tiebreak=0.05`, `w_q2=0.85`, `g_sat_q2=0.06`, `w_q5=0.85`, `g_sat_q5=0.35`, `warn_err=0.3`, `alt_sim_min=0.92`

## Dataset: `graphsyn` (`300` eval episodes, `14,730` tools)

- **Full cohorts:** `{"eval_multi": 4971, "multi_hop_l2": 2300, "bridge_eps": 2254, "seen_ge1": 4845, "seen_ge3": 4377, "cold_start": 126, "p_gold_eps": 3003, "s_gold_eps": 517, "dt_req_eps": 423, "dt_req_pairs": 512, "dt_all_eps": 527, "dt_all_pairs": 726, "contrasting_high_err_eps": 59, "contrasting_any_eps": 139}`
- **FT punctuation safety:** `{"adversarial_calls": 15, "empty_fallbacks": 9, "errors": 0}`
- **Oracle `Q4` staging:** `{"episodes_checked": 200, "parallel_precision": 0.9073, "parallel_recall": 0.9534, "parallel_f1": 0.9298, "seq_order_precision": 0.5686}`

### Regime 1 (`seed_mode=vec`, `@10` / `@20` & `@B=3000`/`6000`)

| Method | All Full@10 | Intent@10 | All Full@20 | L>=2 Bridge@10 | L>=2 Full@10 | ProdCov Req@10 | Mean Err@10 | Alt Win@10 | Full@B=3000 | Full@B=6000 | Par F1@20 | Seq Prec@20 | Seq Rec@20 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| FDR-Flat | 0.1600 | 0.1600 | 0.2200 | 0.2825 | 0.1159 | 0.5000 | 0.0899 | 0.2963 | 0.2567 | 0.3300 | 0.9778 | — | 0.0000 |
| FDR-Trace | 0.1833 | 0.1833 | 0.2700 | 0.3253 | 0.1377 | 0.4706 | 0.1003 | 0.2593 | 0.3000 | 0.3500 | 0.9793 | — | 0.0000 |
| Schema-Only TAG | 0.1667 | 0.1667 | 0.2100 | 0.2807 | 0.1232 | 0.5000 | 0.0900 | 0.3148 | 0.2467 | 0.3167 | 0.9756 | — | 0.0000 |
| Trace-Enriched TAG | 0.3633 | 0.3633 | 0.4400 | 0.4532 | 0.3551 | 0.9200 | 0.0672 | 0.5370 | 0.4867 | 0.5500 | 0.8952 | 0.5263 | 0.9091 |

- **Diagnostics (`vec`):** `{"seed_parity_ok": 300, "seed_parity_total": 300, "q1a_full10_eps": 48, "q5_nonempty": 294, "s8_u_q5_full_eps": 57, "schema_tag_full10_eps": 50, "q1b_top10_full_eps": 55, "q1b_s8_zero_gold_eps": 112, "q2_nonempty": 300, "q2_new_gold_eps": 118, "q2_l2_nonempty": 138, "q2_l2_eps": 138, "s8_u_q2_full_eps": 161, "post_fusion_full10_eps": 110, "post_q3_full10_eps": 109, "final_full10_eps": 109, "final_full20_eps": 132, "q3_gaps": 300, "q3_with_producers": 91, "q4_alts_triggered": 10, "q4_alts_swapped": 0, "ft_empty_fallbacks": 0}`
- **Max packed tokens (`vec`):** `{"FDR-Flat": {"1500": 1500, "3000": 3000, "6000": 6000}, "FDR-Trace": {"1500": 1500, "3000": 3000, "6000": 6000}, "Schema-Only TAG": {"1500": 1500, "3000": 3000, "6000": 6000}, "Trace-Enriched TAG": {"1500": 1500, "3000": 3000, "6000": 6000}}`

### Regime 1 (`seed_mode=hybrid`, `@10` / `@20` & `@B=3000`/`6000`)

| Method | All Full@10 | Intent@10 | All Full@20 | L>=2 Bridge@10 | L>=2 Full@10 | ProdCov Req@10 | Mean Err@10 | Alt Win@10 | Full@B=3000 | Full@B=6000 | Par F1@20 | Seq Prec@20 | Seq Rec@20 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| FDR-Flat | 0.2167 | 0.2167 | 0.2833 | 0.3192 | 0.1377 | 0.5882 | 0.0862 | 0.3889 | 0.3167 | 0.3533 | 0.9827 | — | 0.0000 |
| FDR-Trace | 0.3033 | 0.3033 | 0.3400 | 0.4172 | 0.2246 | 0.6500 | 0.0884 | 0.3704 | 0.3533 | 0.3633 | 0.9849 | — | 0.0000 |
| Schema-Only TAG | 0.2233 | 0.2233 | 0.2833 | 0.3229 | 0.1449 | 0.5882 | 0.0881 | 0.4259 | 0.3233 | 0.3667 | 0.9822 | — | 0.0000 |
| Trace-Enriched TAG | 0.4133 | 0.4133 | 0.5100 | 0.5201 | 0.3696 | 0.9231 | 0.0668 | 0.5370 | 0.5667 | 0.6467 | 0.9076 | 0.5217 | 0.9231 |

- **Diagnostics (`hybrid`):** `{"seed_parity_ok": 300, "seed_parity_total": 300, "q1a_full10_eps": 65, "q5_nonempty": 293, "s8_u_q5_full_eps": 77, "schema_tag_full10_eps": 67, "q1b_top10_full_eps": 91, "q1b_s8_zero_gold_eps": 79, "q2_nonempty": 300, "q2_new_gold_eps": 132, "q2_l2_nonempty": 138, "q2_l2_eps": 138, "s8_u_q2_full_eps": 184, "post_fusion_full10_eps": 125, "post_q3_full10_eps": 124, "final_full10_eps": 124, "final_full20_eps": 153, "q3_gaps": 300, "q3_with_producers": 92, "q4_alts_triggered": 4, "q4_alts_swapped": 0, "ft_empty_fallbacks": 0}`
- **Max packed tokens (`hybrid`):** `{"FDR-Flat": {"1500": 1500, "3000": 3000, "6000": 6000}, "FDR-Trace": {"1500": 1500, "3000": 3000, "6000": 6000}, "Schema-Only TAG": {"1500": 1500, "3000": 3000, "6000": 6000}, "Trace-Enriched TAG": {"1500": 1500, "3000": 3000, "6000": 6000}}`

### Regime 2 (`FDR-Iterative`, `@10`)

| Seed Mode | Slice | Mean Rounds | End Full@10 | Mean Union Tokens | Mean Cumul Tokens |
|---|---|---:|---:|---:|---:|
| vec | all_multi | 1.84 | 0.1767 | 1236.4 | 1976.1 |
| vec | multi_hop_l2 | 2.83 | 0.1522 | 1400.8 | 3008.9 |
| hybrid | all_multi | 1.84 | 0.2733 | 1239.5 | 1972.4 |
| hybrid | multi_hop_l2 | 2.83 | 0.2609 | 1441.7 | 3034.9 |

### Warm Latency (`N >= 500` persistent HTTP queries)

| Query | N | P50 (ms) | P95 (ms) | Mean (ms) |
|---|---:|---:|---:|---:|
| `Q1a_vec` | 500 | 8.57 | 9.31 | 8.65 |
| `Q1a_hybrid` | 500 | 16.20 | 23.27 | 17.07 |
| `Q1b_vec` | 500 | 8.80 | 9.55 | 8.89 |
| `Q1b_hybrid` | 500 | 18.91 | 28.36 | 20.06 |
| `Q1c_hybrid` | 500 | 18.92 | 28.63 | 20.00 |
| `Q2` | 500 | 3.63 | 4.27 | 3.66 |
| `Q3` | 500 | 2.59 | 3.37 | 2.64 |
| `Q4` | 500 | 2.26 | 2.59 | 2.30 |
| `Q5` | 500 | 7.16 | 17.41 | 8.58 |
| `TAG_hot_path_total_vec` | 500 | 17.43 | 18.64 | 17.49 |
| `TAG_hybrid_total` | 500 | 27.37 | 37.61 | 28.65 |
| `Schema_TAG_vec_total` | 500 | 15.92 | 26.08 | 17.24 |

## Dataset: `looptool_23k` (`300` eval episodes, `21,468` tools)

- **Full cohorts:** `{"eval_multi": 4247, "multi_hop_l2": 546, "bridge_eps": 491, "seen_ge1": 3933, "seen_ge3": 3457, "cold_start": 314, "p_gold_eps": 3852, "s_gold_eps": 233, "dt_req_eps": 218, "dt_req_pairs": 268, "dt_all_eps": 234, "dt_all_pairs": 300, "contrasting_high_err_eps": 185, "contrasting_any_eps": 413}`
- **FT punctuation safety:** `{"adversarial_calls": 15, "empty_fallbacks": 9, "errors": 0}`
- **Oracle `Q4` staging:** `{"episodes_checked": 200, "parallel_precision": 0.9721, "parallel_recall": 1.0, "parallel_f1": 0.9859, "seq_order_precision": 0.9333}`

### Regime 1 (`seed_mode=vec`, `@10` / `@20` & `@B=3000`/`6000`)

| Method | All Full@10 | Intent@10 | All Full@20 | L>=2 Bridge@10 | L>=2 Full@10 | ProdCov Req@10 | Mean Err@10 | Alt Win@10 | Full@B=3000 | Full@B=6000 | Par F1@20 | Seq Prec@20 | Seq Rec@20 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| FDR-Flat | 0.2567 | 0.2567 | 0.3300 | 0.2095 | 0.2045 | 0.3333 | 0.1365 | 0.1948 | 0.3833 | 0.4600 | 0.9883 | — | 0.0000 |
| FDR-Trace | 0.2633 | 0.2633 | 0.3667 | 0.2667 | 0.2045 | 0.5000 | 0.1312 | 0.2911 | 0.3867 | 0.4733 | 0.9890 | — | 0.0000 |
| Schema-Only TAG | 0.2967 | 0.2967 | 0.3733 | 0.2238 | 0.2500 | 0.6000 | 0.1409 | 0.3070 | 0.3833 | 0.4533 | 0.9896 | — | 0.0000 |
| Trace-Enriched TAG | 0.3400 | 0.3400 | 0.4367 | 0.3286 | 0.3636 | 0.8750 | 0.1063 | 0.3787 | 0.4567 | 0.5467 | 0.9342 | 0.3077 | 0.8889 |

- **Diagnostics (`vec`):** `{"seed_parity_ok": 300, "seed_parity_total": 300, "q1a_full10_eps": 77, "q5_nonempty": 300, "s8_u_q5_full_eps": 127, "schema_tag_full10_eps": 89, "q1b_top10_full_eps": 79, "q1b_s8_zero_gold_eps": 121, "q2_nonempty": 300, "q2_new_gold_eps": 99, "q2_l2_nonempty": 44, "q2_l2_eps": 44, "s8_u_q2_full_eps": 152, "post_fusion_full10_eps": 106, "post_q3_full10_eps": 104, "final_full10_eps": 102, "final_full20_eps": 131, "q3_gaps": 291, "q3_with_producers": 73, "q4_alts_triggered": 268, "q4_alts_swapped": 70, "ft_empty_fallbacks": 0}`
- **Max packed tokens (`vec`):** `{"FDR-Flat": {"1500": 1500, "3000": 3000, "6000": 6000}, "FDR-Trace": {"1500": 1500, "3000": 3000, "6000": 6000}, "Schema-Only TAG": {"1500": 1500, "3000": 3000, "6000": 6000}, "Trace-Enriched TAG": {"1500": 1500, "3000": 3000, "6000": 6000}}`

### Regime 1 (`seed_mode=hybrid`, `@10` / `@20` & `@B=3000`/`6000`)

| Method | All Full@10 | Intent@10 | All Full@20 | L>=2 Bridge@10 | L>=2 Full@10 | ProdCov Req@10 | Mean Err@10 | Alt Win@10 | Full@B=3000 | Full@B=6000 | Par F1@20 | Seq Prec@20 | Seq Rec@20 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| FDR-Flat | 0.2567 | 0.2567 | 0.3600 | 0.2095 | 0.0909 | 0.5000 | 0.1312 | 0.3383 | 0.3867 | 0.4700 | 0.9890 | — | 0.0000 |
| FDR-Trace | 0.4000 | 0.4000 | 0.4467 | 0.3667 | 0.3182 | 0.4286 | 0.1278 | 0.4190 | 0.4567 | 0.5000 | 0.9914 | — | 0.0000 |
| Schema-Only TAG | 0.3067 | 0.3067 | 0.3833 | 0.2381 | 0.1136 | 0.3333 | 0.1331 | 0.2966 | 0.4333 | 0.5233 | 0.9898 | — | 0.0000 |
| Trace-Enriched TAG | 0.5100 | 0.5100 | 0.5900 | 0.5000 | 0.5455 | 0.8889 | 0.1017 | 0.4519 | 0.6267 | 0.6933 | 0.9437 | 0.2903 | 0.9000 |

- **Diagnostics (`hybrid`):** `{"seed_parity_ok": 300, "seed_parity_total": 300, "q1a_full10_eps": 77, "q5_nonempty": 300, "s8_u_q5_full_eps": 147, "schema_tag_full10_eps": 92, "q1b_top10_full_eps": 120, "q1b_s8_zero_gold_eps": 66, "q2_nonempty": 300, "q2_new_gold_eps": 137, "q2_l2_nonempty": 44, "q2_l2_eps": 44, "s8_u_q2_full_eps": 198, "post_fusion_full10_eps": 153, "post_q3_full10_eps": 154, "final_full10_eps": 153, "final_full20_eps": 177, "q3_gaps": 290, "q3_with_producers": 58, "q4_alts_triggered": 238, "q4_alts_swapped": 56, "ft_empty_fallbacks": 0}`
- **Max packed tokens (`hybrid`):** `{"FDR-Flat": {"1500": 1500, "3000": 3000, "6000": 6000}, "FDR-Trace": {"1500": 1500, "3000": 3000, "6000": 6000}, "Schema-Only TAG": {"1500": 1500, "3000": 3000, "6000": 6000}, "Trace-Enriched TAG": {"1500": 1500, "3000": 3000, "6000": 6000}}`

### Regime 2 (`FDR-Iterative`, `@10`)

| Seed Mode | Slice | Mean Rounds | End Full@10 | Mean Union Tokens | Mean Cumul Tokens |
|---|---|---:|---:|---:|---:|
| vec | all_multi | 1.16 | 0.2733 | 1346.2 | 1497.1 |
| vec | multi_hop_l2 | 2.07 | 0.3182 | 1805.0 | 2833.5 |
| hybrid | all_multi | 1.16 | 0.2900 | 1310.5 | 1440.7 |
| hybrid | multi_hop_l2 | 2.07 | 0.3182 | 1782.0 | 2669.7 |

### Warm Latency (`N >= 500` persistent HTTP queries)

| Query | N | P50 (ms) | P95 (ms) | Mean (ms) |
|---|---:|---:|---:|---:|
| `Q1a_vec` | 500 | 11.91 | 13.76 | 12.15 |
| `Q1a_hybrid` | 500 | 20.83 | 29.49 | 21.74 |
| `Q1b_vec` | 500 | 12.09 | 13.94 | 12.33 |
| `Q1b_hybrid` | 500 | 23.64 | 34.55 | 24.88 |
| `Q1c_hybrid` | 500 | 23.67 | 34.42 | 24.84 |
| `Q2` | 500 | 3.66 | 4.98 | 3.79 |
| `Q3` | 500 | 2.66 | 3.66 | 2.71 |
| `Q4` | 500 | 2.71 | 5.97 | 3.25 |
| `Q5` | 500 | 8.93 | 20.23 | 10.49 |
| `TAG_hot_path_total_vec` | 500 | 21.52 | 27.36 | 22.08 |
| `TAG_hybrid_total` | 500 | 32.98 | 45.27 | 34.63 |
| `Schema_TAG_vec_total` | 500 | 21.14 | 32.52 | 22.63 |
