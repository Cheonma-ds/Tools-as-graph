# Task 3 Audit: Pooled-Catalog Duplicates, Episode Boundaries & `error_rate` Signal

**Version:** `1.01`  
**AGY CLI Session ID:** `1748f71c-a245-48e6-9d47-ff1b7ef480e9`

## Changelog
- `1.01` — Reconciled the `Eval Episode Counts` table and Section 1 summary ([pre_build_audit.md](./pre_build_audit.md) Item 3): separated total parallel-round episodes (`4,309` / `4,385`, which include `1,091` / `467` single-tool repeat-parallel turns) from multi-tool parallel episodes (`3,218` / `3,918`) and distinct-pair `Parallel-Batch Accuracy` episodes (`3,003` / `3,852`).
- `1.0` — Completed Task 3 empirical hygiene audit on `graphsyn.jsonl` and `looptool_23k_messages.jsonl`: measured catalog duplicate rates, spot-checked 20+20 pooled BM25 misses, identified user-turn topic-shift boundaries, and tested per-tool `error_rate` variance against uniform binomial noise.

---

## 1. Executive Summary

1. **Multi-turn conversations shift topics across user turns — evaluate at the User-Turn Episode level:** Inspecting sampled `looptool_23k_messages.jsonl` conversations (median 5 user turns) revealed independent user requests concatenated into one trajectory (e.g., `row 615`: nutrition query in turn 0 $\to$ AliExpress item in turn 1 $\to$ Leo horoscope + SoundCloud in turn 2). Scoring turn 0 against the whole conversation's tool union creates invalid misses. Evaluating per **user-turn episode** (all `<tool_call>` rounds between user turn $u_t$ and $u_{t+1}$, conditioned on $u_t$ and prior conversation context) yields **`4,971`** multi-tool eval episodes (`|G_t| >= 2` distinct tools) in `graphsyn.jsonl` (`2,300` multi-hop $L \ge 2$, `3,003` distinct-pair parallel; `4,309` total parallel-round including `1,091` same-tool repeats) and **`4,247`** in `looptool_23k_messages.jsonl` (`546` multi-hop $L \ge 2$, `3,852` distinct-pair parallel; `4,385` total parallel-round including `467` same-tool repeats).
2. **Duplicate / near-duplicate tools are rare in `graphsyn.jsonl` (`<0.7%`) and moderate in `looptool_23k_messages.jsonl` (`~3.1%`–`8.6%`):** In `graphsyn.jsonl` (`14,730` schemas), only `12` extra schemas share a tool `name` (`58` share exact normalized description + param names). In `looptool_23k_messages.jsonl` (`21,468` schemas / `20,813` unique names), `655` extra schemas share a `name` (`1,193` share exact normalized description + param names), explaining `2 / 106` BM25 top-10 misses (`1.9%`). Reporting both **Exact Tool ID Recall@k** and **Intent-Equivalent Recall@k** (grouping identical `(name, sorted_params, norm_desc)` variants) keeps scoring fair.
3. **`error_rate` is a real, non-uniform tool signal (not synthetic noise):** Across tools with `>= 5` training calls, observed `error_rate` variance is **4.25x** (`graphsyn`) and **3.29x** (`looptool_23k`) higher than expected under a uniform binomial error rate, with **`29 / 80`** (`graphsyn`) and **`586 / 1,479`** (`looptool_23k`) competing similar-intent tool pairs differing in `error_rate` by **`>= 20pp`**. `High-Failure Avoidance` is therefore measurable and meaningful on both corpora.

---

## 2. Pooled-Catalog Duplicate & Near-Duplicate Rates

Measured by [audit_eval_hygiene.py](../scripts/audit_eval_hygiene.py) (raw output in [eval_hygiene_audit.json](./eval_hygiene_audit.json)):

| Metric | `graphsyn.jsonl` | `looptool_23k_messages.jsonl` |
|---|---:|---:|
| Unique `(name, canonical_schema_hash)` tools | 14,730 | 21,468 |
| Unique tool `name`s | 14,718 | 20,813 |
| Per-sample `<tools>` pool size (`min / p50 / p95 / max`) | `1 / 4 / 15 / 39` | `1 / 6 / 10 / 40` |
| Names with `>1` schema (`extra schemas`) | `9` (`12`) | `419` (`655`) |
| Extra schemas sharing `(name, sorted_param_names)` | 2 | 252 |
| Extra schemas sharing normalized `description` | 97 | 1,849 |
| Extra schemas sharing `(norm_description, sorted_param_names)` | 58 | 1,193 |

**Typical duplicate cause:** In `looptool_23k`, identical tools such as `Search Tweets` appear with identical parameter names (`count`, `cursor`, `q`, `result_filter`, `tweet_search_mode`) and descriptions, differing only in minor parameter schema details (`d2b3044b1dc6` vs. `00074d6cdf4a`). In `graphsyn`, `get_current_time` variants differ slightly in phrasing (`"Get the current time"` vs. `"Get the current time in a specific timezone"`).

---

## 3. BM25 Pooled-Catalog Spot-Check (20 Eval Conversations per Corpus)

Running pure-Python BM25 over the pooled catalog (`name + description + category + param_names + param_descriptions`) using only turn-0 prompt `u_0` against the full conversation tool set:

| Metric | `graphsyn.jsonl` | `looptool_23k_messages.jsonl` |
|---|---:|---:|
| Eval conversations sampled | 20 (`47` gold tools) | 20 (`119` gold tools) |
| BM25 Tool `Recall@10` / `Recall@20` | `42.55%` / `44.68%` | `10.92%` / `13.45%` |
| Full-Chain `Recall@10` | `15.0%` | `5.0%` |
| Misses: `low_lexical_or_bridge` | `22 / 27` (`81.5%`) | `96 / 106` (`90.6%`) |
| Misses: `semantic_or_ranking_miss` | `5 / 27` (`18.5%`) | `8 / 106` (`7.5%`) |
| Misses: `near_duplicate_collision` | `0 / 27` (`0.0%`) | `2 / 106` (`1.9%`) |

**Key takeaway:** Spot-checking `looptool_23k` rows `615`, `7390`, and `16905` showed why turn-0 vs. whole-conversation recall was artificially depressed (`10.92%`) and confirms that **user-turn episode evaluation** (conditioning on user turn $u_t$ + prior turns/active tools, evaluated against the tools called in response to $u_t$) is required. Even within single-turn multi-tool episodes (like `looptool_23k` `row 16905`: `Get Valid Cities for Gas Price Prediction`, `Airport Direct Routes`, `VIN Decoder`), lexical retrieval still misses low-overlap tools (`2/3` missed at top-10).

### Eval Episode Counts (`eval` Split, `row_idx % 5 == 0`)

| Episode Slice | `graphsyn.jsonl` | `looptool_23k_messages.jsonl` |
|---|---:|---:|
| Total user-turn episodes with `>= 1` tool call | 23,275 | 15,431 |
| Episodes with `>= 2` total calls (incl. same-tool repeats) | 6,863 | 4,853 |
| Multi-tool episodes (`>= 2` distinct tools, `\|G_t\| >= 2`) | **4,971** | **4,247** |
| Multi-hop episodes (`L >= 2` rounds & `\|G_t\| >= 2`) | **2,300** | **546** |
| Parallel-round episodes (`>= 1` round with `>= 2` calls total) | 4,309 | 4,385 |
| ↳ Same-tool repeat-parallel only (`\|G_t\| == 1`) | 1,091 | 467 |
| ↳ Multi-tool with parallel round (`\|G_t\| >= 2`) | **3,218** | **3,918** |
| ↳ Distinct-pair parallel episodes (`\|P_gold_t\| >= 1`, `a != b`) | **3,003** | **3,852** |

---

## 4. `error_rate` Signal & Recovery Diagnostics (`train` Split)

Measured across tools with `>= 5` training calls (`row_idx % 5 != 0`):

| Diagnostic | `graphsyn.jsonl` | `looptool_23k_messages.jsonl` |
|---|---:|---:|
| Tools with `>= 5` training calls | 3,363 | 5,175 |
| Pooled `<tool_response>` error rate | `16.21%` | `13.67%` |
| Observed `error_rate` std vs. Binomial expectation under uniform $p$ | `0.2642` vs. `0.1281` (**4.25x** var ratio) | `0.2124` vs. `0.1171` (**3.29x** var ratio) |
| Error buckets (`0%` / `(0,20%]` / `(20,50%]` / `>50%`) | `2,301` / `276` / `371` / `415` | `3,149` / `735` / `951` / `340` |
| Post-error action (`retry_same` / `switch_other` / `stop_or_text`) | `5,165` / `2,081` / `568` | `984` / `273` / `7,112` |
| Competing similar-intent pairs (`>= 5` calls each) | 80 | 1,479 |
| Competing pairs differing by `>= 20pp` `error_rate` | **29 (`36.3%`)** | **586 (`39.6%`)** |

**Representative real error contrasts:**
- `graphsyn.jsonl`: `Italy Scheduled Flights Level` (`66.7%` over 6 calls) vs. `Singapore Scheduled Flights Level API` (`0.0%` over 18 calls).
- `looptool_23k_messages.jsonl`: `properties_get_hotel_photos_deprecated_for_hotels` (`46.7%` over 15 calls) vs. `properties_get_details_deprecated_for_hotels` (`0.0%` over 9 calls); `matchodds_for_handballapi` (`30.8%` over 13 calls) vs. `matchincidents_for_handballapi` (`0.0%` over 21 calls).
