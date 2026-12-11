# TAG Evaluation Report

**Version:** `1.0`  
**AGY CLI Session ID:** `7087c3ff-94b7-42e3-bb6e-7e79f6b1465a`

## Changelog
- `1.0` — Generated evaluation report via `scripts/eval_tag.py` across Regime 1, Regime 2, and warm Relate latency benchmarks.

---

**Hyperparameters:** `m_seeds=8`, `k_bridges=20`, `min_feeds_conf=0.36`, `min_follow_prob=0.1`, `min_co_prob=0.1`, `freq_alpha=0.02`, `err_penalty=0.08`

## Dataset: `graphsyn` (`100` eval episodes, `14,730` tools)

- **Full cohorts:** `{"eval_multi": 4971, "multi_hop_l2": 2300, "bridge_eps": 2254, "seen_ge1": 4845, "seen_ge3": 4377, "cold_start": 126, "p_gold_eps": 3003, "s_gold_eps": 517, "dt_req_eps": 423, "dt_req_pairs": 512, "dt_all_eps": 527, "dt_all_pairs": 726, "contrasting_high_err_eps": 59, "contrasting_any_eps": 139}`
- **FT punctuation safety:** `{"adversarial_calls": 15, "empty_fallbacks": 9, "errors": 0}`
- **Oracle `Q4` staging:** `{"episodes_checked": 71, "parallel_precision": 0.8778, "parallel_recall": 0.9634, "parallel_f1": 0.9186, "seq_order_precision": 0.5625}`

### Regime 1 (`seed_mode=vec`, `@10` / `@20` & `@B=3000`)

| Method | All Full@10 | All Full@20 | L>=2 Bridge@10 | L>=2 Full@10 | ProdCov Req@10 | Mean Err@10 | Alt Win@10 | Full@B=3000 | Par F1@20 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| FDR-Flat | 0.2000 | 0.2600 | 0.3109 | 0.1628 | 0.6667 | 0.0843 | 0.8333 | 0.3000 | 0.9412 |
| FDR-Trace | 0.2500 | 0.3000 | 0.3457 | 0.2093 | 0.5556 | 0.1018 | 0.6667 | 0.3200 | 0.9455 |
| Schema-Only TAG | 0.1300 | 0.2400 | 0.2740 | 0.0930 | 0.2857 | 0.1076 | 0.8333 | 0.2700 | 0.9388 |
| Trace-Enriched TAG | 0.3500 | 0.4300 | 0.3891 | 0.2558 | 0.8000 | 0.0275 | 0.8333 | 0.4500 | 0.9500 |

### Regime 1 (`seed_mode=hybrid`, `@10` / `@20` & `@B=3000`)

| Method | All Full@10 | All Full@20 | L>=2 Bridge@10 | L>=2 Full@10 | ProdCov Req@10 | Mean Err@10 | Alt Win@10 | Full@B=3000 | Par F1@20 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| FDR-Flat | 0.2400 | 0.3000 | 0.2895 | 0.1163 | 0.7778 | 0.0885 | 0.7500 | 0.3300 | 0.9492 |
| FDR-Trace | 0.3100 | 0.3300 | 0.3826 | 0.2093 | 0.7778 | 0.0924 | 0.6667 | 0.3500 | 0.9538 |
| Schema-Only TAG | 0.2000 | 0.3100 | 0.2934 | 0.0930 | 0.7143 | 0.1014 | 0.8333 | 0.3300 | 0.9492 |
| Trace-Enriched TAG | 0.3700 | 0.4500 | 0.4395 | 0.2791 | 0.8182 | 0.0270 | 0.9167 | 0.4900 | 0.9351 |

### Regime 2 (`FDR-Iterative`, `@10`)

| Seed Mode | Slice | Mean Rounds | End Full@10 | Mean Union Tokens | Mean Cumul Tokens |
|---|---|---:|---:|---:|---:|
| vec | all_multi | 1.64 | 0.2100 | 1226.5 | 1784.7 |
| vec | multi_hop_l2 | 2.49 | 0.1860 | 1406.3 | 2704.6 |
| hybrid | all_multi | 1.64 | 0.3000 | 1202.2 | 1722.5 |
| hybrid | multi_hop_l2 | 2.49 | 0.2558 | 1393.1 | 2603.0 |

### Warm Latency (`N >= 500` persistent HTTP queries)

| Query | N | P50 (ms) | P95 (ms) | Mean (ms) |
|---|---:|---:|---:|---:|
| `Q1a_vec` | 500 | 8.52 | 9.65 | 8.64 |
| `Q1a_hybrid` | 500 | 16.19 | 21.82 | 16.47 |
| `Q1b_vec` | 500 | 8.70 | 9.78 | 8.83 |
| `Q1b_hybrid` | 500 | 16.28 | 22.37 | 16.61 |
| `Q1c_hybrid` | 500 | 18.78 | 26.60 | 19.20 |
| `Q2` | 500 | 2.82 | 3.46 | 2.84 |
| `Q3` | 500 | 2.54 | 3.25 | 2.61 |
| `Q4` | 500 | 2.20 | 2.54 | 2.24 |
| `Q5` | 500 | 5.51 | 11.58 | 6.49 |
| `TAG_hot_path_total_vec` | 500 | 16.37 | 18.39 | 16.52 |
| `TAG_hybrid_total` | 500 | 23.94 | 30.42 | 24.31 |
| `Schema_TAG_vec_total` | 500 | 14.09 | 20.19 | 15.13 |

## Dataset: `looptool_23k` (`100` eval episodes, `21,468` tools)

- **Full cohorts:** `{"eval_multi": 4247, "multi_hop_l2": 546, "bridge_eps": 491, "seen_ge1": 3933, "seen_ge3": 3457, "cold_start": 314, "p_gold_eps": 3852, "s_gold_eps": 233, "dt_req_eps": 218, "dt_req_pairs": 268, "dt_all_eps": 234, "dt_all_pairs": 300, "contrasting_high_err_eps": 185, "contrasting_any_eps": 413}`
- **FT punctuation safety:** `{"adversarial_calls": 15, "empty_fallbacks": 9, "errors": 0}`
- **Oracle `Q4` staging:** `{"episodes_checked": 95, "parallel_precision": 1.0, "parallel_recall": 1.0, "parallel_f1": 1.0, "seq_order_precision": 0.8571}`

### Regime 1 (`seed_mode=vec`, `@10` / `@20` & `@B=3000`)

| Method | All Full@10 | All Full@20 | L>=2 Bridge@10 | L>=2 Full@10 | ProdCov Req@10 | Mean Err@10 | Alt Win@10 | Full@B=3000 | Par F1@20 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| FDR-Flat | 0.3100 | 0.3800 | 0.3833 | 0.2308 | 0.5000 | 0.1307 | 0.3140 | 0.4100 | 1.0000 |
| FDR-Trace | 0.3000 | 0.4400 | 0.4833 | 0.3077 | 0.3333 | 0.1259 | 0.4140 | 0.4600 | 1.0000 |
| Schema-Only TAG | 0.3500 | 0.4200 | 0.2833 | 0.3077 | 1.0000 | 0.1321 | 0.4140 | 0.5000 | 1.0000 |
| Trace-Enriched TAG | 0.3000 | 0.4200 | 0.4000 | 0.3846 | 1.0000 | 0.0429 | 0.4737 | 0.4300 | 0.9383 |

### Regime 1 (`seed_mode=hybrid`, `@10` / `@20` & `@B=3000`)

| Method | All Full@10 | All Full@20 | L>=2 Bridge@10 | L>=2 Full@10 | ProdCov Req@10 | Mean Err@10 | Alt Win@10 | Full@B=3000 | Par F1@20 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| FDR-Flat | 0.2900 | 0.4000 | 0.2833 | 0.1538 | 1.0000 | 0.1309 | 0.5140 | 0.4000 | 1.0000 |
| FDR-Trace | 0.4500 | 0.4900 | 0.4833 | 0.3846 | 0.6667 | 0.1284 | 0.5140 | 0.5100 | 1.0000 |
| Schema-Only TAG | 0.3800 | 0.4700 | 0.2833 | 0.2308 | 1.0000 | 0.1389 | 0.5140 | 0.5000 | 1.0000 |
| Trace-Enriched TAG | 0.2900 | 0.4300 | 0.4000 | 0.3846 | 1.0000 | 0.0550 | 0.5737 | 0.4900 | 0.9565 |

### Regime 2 (`FDR-Iterative`, `@10`)

| Seed Mode | Slice | Mean Rounds | End Full@10 | Mean Union Tokens | Mean Cumul Tokens |
|---|---|---:|---:|---:|---:|
| vec | all_multi | 1.15 | 0.3400 | 1420.7 | 1610.6 |
| vec | multi_hop_l2 | 2.15 | 0.4615 | 1986.8 | 3448.1 |
| hybrid | all_multi | 1.15 | 0.3300 | 1406.6 | 1534.1 |
| hybrid | multi_hop_l2 | 2.15 | 0.4615 | 1967.6 | 2947.9 |

### Warm Latency (`N >= 500` persistent HTTP queries)

| Query | N | P50 (ms) | P95 (ms) | Mean (ms) |
|---|---:|---:|---:|---:|
| `Q1a_vec` | 500 | 12.03 | 13.60 | 12.21 |
| `Q1a_hybrid` | 500 | 20.78 | 27.32 | 21.51 |
| `Q1b_vec` | 500 | 12.16 | 13.79 | 12.33 |
| `Q1b_hybrid` | 500 | 20.71 | 27.73 | 21.59 |
| `Q1c_hybrid` | 500 | 23.66 | 31.88 | 24.46 |
| `Q2` | 500 | 2.83 | 3.84 | 2.94 |
| `Q3` | 500 | 2.54 | 3.62 | 2.63 |
| `Q4` | 500 | 2.34 | 3.38 | 2.50 |
| `Q5` | 500 | 6.24 | 13.03 | 7.16 |
| `TAG_hot_path_total_vec` | 500 | 20.13 | 23.64 | 20.41 |
| `TAG_hybrid_total` | 500 | 28.93 | 37.57 | 29.66 |
| `Schema_TAG_vec_total` | 500 | 18.62 | 25.44 | 19.38 |
