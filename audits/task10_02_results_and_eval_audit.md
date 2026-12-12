# Sub-Task 10.2: Results, Benchmarks, Curated Scenarios & Phase-4 Risk Audit

**Version:** `1.0`  
**AGY CLI Session ID:** `d8370603-1628-4e4c-abf7-9555bb9aac05`

## Changelog
- `1.0` — Created Sub-Task 10.2 empirical results, metric translation, cross-document consistency, curated scenario readability, and Phase-4 confidence-interval/runtime audit.

---

## Executive Verdict: What Our Proof Actually Shows

1. **Core retrieval win is real and statistically solid:** On `N=300` strided held-out episodes ([audits/task8_smoke_eval.md](./task8_smoke_eval.md)), `Trace-Enriched TAG` (`Q1b + Q2–Q4`) beats both `FDR-Flat` (`Q1a`) and steelman `FDR-Trace` (`Q1c`) across all 4 `(dataset, seed_mode)` settings on `All Full@10` (`+7.7` to `+18.0 pp` over `FDR-Trace`; conservative unpaired 95% CIs exclude zero in all 4 runs), `L>=2 Full@10` (`+14.5` to `+22.7 pp`), and `Mean Err@10` (`-19%` to `-33%`), while outperforming multi-turn `FDR-Iterative` in `1` round instead of `1.16–2.83` rounds.
2. **Two `plan.md` `Strong Go` thresholds were technically missed on `looptool_23k` (`vec`):** In [plan.md](../plan.md#L199), `Strong Go` requires `>=10 pp` gains on `L>=2 Bridge@10` / `Full-Chain Recall@10` and `<20 ms` warm P95 hot-path latency. `graphsyn` meets both (`18.64 ms` P95; `+12.8/+21.7 pp`), whereas `looptool_23k` (`vec`) hits `+6.2 pp` on `L>=2 Bridge@10`, `+7.7 pp` on `All Full@10` (`+15.9 pp` on `L>=2 Full@10`), and **`27.36 ms`** warm P95 on exact `'NONE'` vectors.
3. **Small `N=300` sub-cohort denominators create wide error bars on secondary claims:** While `All Full@10` (`n=300`) is well-powered, `looptool_23k` `ProdCov Req@10` rests on just **`8/9` vs. `3/7`** active pairs (`19` total pairs in the 300-episode sample), `looptool_23k` `L>=2` has only **`44`** episodes (`95%` CI `±14 pp`), `graphsyn` `Alt Win@10` has **`9`** contrasting episodes, and `cold_start` has **`4`** (`graphsyn`) and **`22`** (`looptool_23k`) episodes.
4. **Curated demo presets need cleanup before recording:** Only **`2–3`** of the `8` entries in `demo/curated_scenarios.json` read cleanly to an outsider; `3` leak mid-conversation `[Prior active tools: ...]` fragments or stitched synthetic prompts (`graphsyn-q3-gps`, `looptool-q3-youtube-jsearch`, `looptool-rel-airvisual`).
5. **Phase-4 recommendation:** Run the full `9,218`-episode sweep (`--limit 0`, **`~25–43 minutes`** unattended, zero code changes needed) **once** after Sub-Tasks `10.3` and `10.5` finalize any Tier-2/Tier-3 updates—eliminating `n=9` sub-cohort fragility before hackathon submission.

---

## 1. Plain-English Metric Translation (`10.2.1`)

Every metric in [audits/task8_smoke_eval.md](./task8_smoke_eval.md) is computed by `MetricAccumulator` ([scripts/eval_tag.py](../scripts/eval_tag.py#L576-L850)) following [docs/eval_protocol.md](../docs/eval_protocol.md#L74-L98):

| Metric | What It Measures in Plain English | Concrete `hybrid` Score (`TAG` vs. `FDR-Trace`) | Practical Meaning for an Agent |
|---|---|---|---|
| **`All Full@10`** | Fraction of multi-tool user requests where **100% of gold tools** appear in the top 10 returned tools (`G_t <= C_10`). | `graphsyn`: **`0.4133`** (`124/300`) vs. `0.3033` (`91/300`)<br>`looptool_23k`: **`0.5100`** (`153/300`) vs. `0.4000` (`120/300`) | Out of 300 real user turns, TAG hands the LLM every tool it needs upfront on **`+33` more requests** (`124` vs. `91`; `153` vs. `120`)—no extra search turn needed. *(Note: `Intent@10` equals `All Full@10` across all 4 methods, slices, and `k` in `N=300`.)* |
| **`L>=2 Full@10`** | Same all-or-nothing check, restricted to **multi-hop tasks** (`>=2` sequential rounds). | `graphsyn`: **`0.3696`** (`51/138`) vs. `0.2246` (`31/138`)<br>`looptool_23k`: **`0.5455`** (`24/44`) vs. `0.3182` (`14/44`) | On multi-step chains where later tools depend on earlier results, TAG puts the complete chain in top-10 **`+14.5` to `+22.7 pp`** more often. |
| **`L>=2 Bridge@10`** | Average recall on hidden **bridge tools** (downstream round `>=2` tools or `<=1` word overlap with the prompt). | `graphsyn`: **`0.5201`** (`n=137`) vs. `0.4172`<br>`looptool_23k`: **`0.5000`** (`n=35`) vs. `0.3667` | Flat trace search finds ~`37%–42%` of bridge tools; graph expansion recovers **half (`50%–52%`)** of them. |
| **`ProdCov Req@10`** | *Conditional* producer coverage: when a downstream consumer needing a `FEEDS_PARAM` input lands in top-10, how often is a valid upstream producer also in top-10? ([eval_tag.py](../scripts/eval_tag.py#L655-L670)) | `graphsyn`: **`0.9231`** (`24/26`) vs. `0.6500` (`13/20`)<br>`looptool_23k`: **`0.8889`** (`8/9`) vs. `0.4286` (`3/7`) | When the agent gets the final tool, **~`89%–92%`** of the time TAG also supplies the producer that fills its required parameter (vs. `43%–65%` for `FDR-Trace`). *Unconditional* (`both / total D_t pairs`): `24/35 = 0.6857` vs. `13/35 = 0.3714` (`graphsyn`) and `8/19 = 0.4211` vs. `3/19 = 0.1579` (`looptool_23k`). |
| **`Mean Err@10`** | Mean observed training `error_rate` across retrieved top-10 tools that have trace responses (`eval_tag.py:806`). | `graphsyn`: **`0.0668`** vs. `0.0884` (`-24%`)<br>`looptool_23k`: **`0.1017`** vs. `0.1278` (`-20%`) | Returned tool sets fail **`20%–24%` less often** in historical runs (`33%` less on `graphsyn vec`: `0.0672` vs. `0.1003`). |
| **`Alt Win@10`** | On episodes touching competing low-error (`<=10%`) vs. high-error (`>=30%`) tools, how often the healthy tool outranks the flaky one (both absent = `0`). | `graphsyn`: **`0.5370`** (`n=9`) vs. `0.3704`<br>`looptool_23k`: **`0.4519`** (`n=32`) vs. `0.4190` | When contrasting reliable vs. unreliable tools exist, TAG puts the healthier option first more often (active-only when at least one appears: `0.8333` vs. `0.5556` `graphsyn`; `0.5819` vs. `0.5446` `looptool_23k`). |
| **`Par F1@20` / `Seq Prec@20` / `Seq Rec@20`** | At `k=20`, measures whether pairs among retrieved gold tools are correctly separated into **same-stage parallel** vs. **ordered sequential** batches ([eval_tag.py](../scripts/eval_tag.py#L737-L780)). | `graphsyn`: Par F1 `0.9076` (vs. `FDR-Flat` `0.9827`), Seq Prec **`0.5217`**, Seq Rec **`0.9231`**<br>`looptool_23k`: Par F1 `0.9437` (vs. `0.9890`), Seq Prec **`0.2903`**, Seq Rec **`0.9000`** | **Crucial nuance:** `FDR-Flat` scores `0.98+` `Par F1` only because the harness runs it in `all_parallel` mode (guessing *everything* is parallel, giving **`0.0000` `Seq Rec`**; its `all-sequential` twin scores `0.0000` `Par F1` and `0.0513` `Seq Prec`). Only TAG identifies sequential order (`90%–92%` `Seq Rec`), though `Seq Prec` has false-positive sequential edges (`24/46` `graphsyn`, `9/31` `looptool_23k`). |
| **`Full@B=3000 / 6000`** | Full-chain recall when packing top-ranked `<tools>` schemas up to an exact `tiktoken` token cap (`1,500` / `3,000` / `6,000` vs. `1.39M` / `2.14M` full catalog). | `@B=6000`: `graphsyn` **`0.6467`** vs. `0.3633`; `looptool_23k` **`0.6933`** vs. `0.5000` | Under the same prompt-token cap (`~0.06%–0.43%` of full catalog), TAG recovers **`+19.3` to `+28.3 pp`** more full tool chains (`@10` uses only `1,053–1,424` tokens). |
| **`FDR-Iterative` (Regime 2)** | Re-running `FDR-Flat` (`Q1a`) at every gold assistant round using prior tool names + response keys (`@10`). | `graphsyn`: TAG **`0.4133`** (`1` rnd, `1,053` tok) vs. Iter `0.2733` (`1.84` rnd, `1,972` tok)<br>`looptool_23k`: TAG **`0.5100`** (`1` rnd, `1,277` tok) vs. Iter `0.2900` (`1.16` rnd, `1,441` tok) | Even when flat search gets multiple interactive retry rounds with oracle intermediate tool outputs, single-shot TAG beats it by **`+14.0` to `+22.0 pp`** using **`1` retrieval call** and fewer cumulative tokens (especially on `L>=2`: `1,053` vs. `3,035` tokens on `graphsyn`). |
| **Warm Latency (`N=500`)** | Persistent `httpx` Relate `v1.6.0` query round-trip time (excluding BGE query embedding inference). | `TAG_hot_path_total_vec`: `17.43 / 18.64 ms` (`graphsyn`), `21.52 / 27.36 ms` (`looptool_23k`)<br>`TAG_hybrid_total`: `27.37 / 37.61 ms`, `32.98 / 45.27 ms` | Vector hot-path `Q2+Q3+Q4` adds only **`~8.5–14.6 ms`** on top of `Q1b_vec`; fulltext hybrid adds `~10–21 ms` P95. |

---

## 2. Honest Strengths vs. Weaknesses Inventory (`10.2.2`)

### Verified Strengths
1. **Consistent, wide-margin Regime 1 wins:** Across all 4 `(dataset, seed_mode)` runs, `Trace-Enriched TAG` beats `FDR-Trace` by **`+7.7` to `+18.0 pp`** (`All Full@10`), **`+14.5` to `+22.7 pp`** (`L>=2 Full@10`), and **`+7.0` to `+28.3 pp`** (`Full@B=3000/6000`).
2. **Dataflow & reliability lift without bloating tokens:** `ProdCov Req@10` jumps from `42.9%–65.0%` (`FDR-Trace`) to **`87.5%–92.3%`**, `Mean Err@10` drops **`19%–33%`**, and `max_tokens_seen <= B` passes strictly (`1500/3000/6000`).
3. **Beats multi-turn `FDR-Iterative` in one round:** Single-shot TAG (`1` round) beats multi-round `FDR-Iterative` (`1.16–2.83` rounds) in all 4 settings by **`+6.7` to `+22.0 pp`** (`+10.9` to `+22.7 pp` on `L>=2`), cutting cumulative schema tokens up to `2.9x` on `graphsyn` `L>=2`.
4. **High `V1` edge precision & zero runtime errors:** [audits/feeds_precision_audit.md](./feeds_precision_audit.md#L13-L15) verified **`96%`** clean `FEEDS` precision (`48/50`) and `95%` dropped-echo precision (`19/20`); Task 8 verified **`300/300`** `Q1a` seed parity and **`0`** Lucene `42N06` errors across `15/15` adversarial punctuation calls.
5. **Phase 3 → Task 8 bug fixes worked cleanly:** Task 8 eliminated Phase 3's `-4` to `-16` episode drops from `_rrf_merge` / `Q4` slot-stealing (`looptool_23k hybrid All Full@10`: `0.2900 -> 0.5100`, `+22.0 pp`; `Schema-Only TAG` no longer underperforms `FDR-Flat`).
6. **Cold-start anti-popularity insight (`looptool_23k hybrid`, `n=22`):** On cold-start episodes (`>=1` tool with `0` train calls), zero-trace `Schema-Only TAG` (`6/22 = 0.2727`) and `FDR-Flat` (`6/22`) double `FDR-Trace` (`3/22 = 0.1364`) and `Trace-Enriched TAG` (`3/22`), confirming that popularity weighting hurts unseen tools while `Domain`/`ParamKey` preserves recall.

### Honest Limitations & Caveats
1. **Latency gate miss on `looptool_23k` (`vec`) and slower `hybrid` path:** Exact `'NONE'` `TAG_hot_path_total_vec` P95 is **`27.36 ms`** on `looptool_23k` (exceeding `plan.md:199`'s `<20 ms` gate; `graphsyn` passes at `18.64 ms`). Meanwhile, `hybrid`—which drives TAG's highest accuracy (`0.4133` / `0.5100`)—runs **`37.61 ms`** (`graphsyn`) and **`45.27 ms`** (`looptool_23k`) P95, and **all latency numbers exclude live BGE query embedding time**.
2. **`looptool_23k` (`vec`) misses `>=10 pp` on two headline deltas:** `All Full@10` is **`+7.7 pp`** (`0.3400` vs. `0.2633`) and `L>=2 Bridge@10` is **`+6.2 pp`** (`0.3286` vs. `0.2667`).
3. **`49%–59%` of multi-tool episodes still miss `@10`:** In `hybrid` mode, `176/300` (`58.7%`) `graphsyn` and `147/300` (`49.0%`) `looptool_23k` episodes still miss `@10`. Diagnostics ([audits/task8_smoke_eval.md](./task8_smoke_eval.md#L85), [L141](./task8_smoke_eval.md#L141)) split this into two buckets for Sub-Task `10.3`: **`79/300` and `66/300`** `0`-gold-seed misses (`Q1b[:8]` misses every gold tool), plus **`60` (`184 -> 124`) and `45` (`198 -> 153`)** chains already in `Q1b[:8] ∪ Q2` that fall outside `@10` during fusion.
4. **`Schema-Only TAG` (`Q5`) gains are modest (`+0.7` to `+5.0 pp`):** On `graphsyn` (where `category` is `0%`), `Q5` gains only **`+0.7 pp`** (`+2/300` episodes in both `vec` and `hybrid`) while adding **`17.41 ms` P95** (`26.08 ms` total); on `looptool_23k` it gains `+4.0 / +5.0 pp` (`+12 / +15` episodes, 95% CIs still span zero at `N=300`).
5. **`looptool_23k` `schema_match` edge skew (`96.5%` dead weight at query time):** [audits/phase2_ingestion_summary.json](./phase2_ingestion_summary.json#L84-L86) shows `looptool_23k` stores `22,908` `FEEDS` edges, of which **`22,108` (`96.5%`)** are `schema_match` and only **`800` (`3.5%`)** are runtime `value_flow`. Because `schema_match` confidence is capped at `<= 0.35` (`MAX_SCHEMA_MATCH_CONF = 0.35`, [eval_protocol.md](../docs/eval_protocol.md#L65)) while `Q2`/`Q3`/`Q4` enforce `min_feeds_conf = 0.36` ([task8_smoke_eval.md](./task8_smoke_eval.md#L56)), **every `schema_match` edge is filtered out at runtime**—inflating `looptool_23k.rl` size and headline `FEEDS` counts without affecting `Q2`–`Q4`. *(On `graphsyn`, `1,457 / 2,932` = `49.7%` are `schema_match` and similarly filtered.)*
6. **Low retrieved `Seq Prec@20` (`0.2903–0.5263`):** Although Oracle `Q4` achieves `0.5686` (`graphsyn`) and `0.9333` (`looptool_23k`) sequential precision on clean gold sets, retrieved `Seq Prec@20` drops to `0.5217` (`24/46`) and `0.2903` (`9/31`), meaning `Q4` predicts some spurious sequential dependencies among co-retrieved tools (mostly `FOLLOWED_BY` edges without `FEEDS` dataflow, `eval_tag.py:776-780`).
7. **`FDR-Iterative` compares against `Q1a`, not `Q1c`:** Regime 2 iteratively re-queries `Q1a` (`FDR-Flat`, [eval_tag.py](../scripts/eval_tag.py#L1277)), so `FDR-Iterative` lacks `tool_trace_ft` and `call_count` boosting—making `looptool_23k hybrid` single-shot `FDR-Trace` (`0.4000`) score higher than `FDR-Iterative` (`0.2900`).
8. **Task 8 `Alt Win@10` drops vs. Phase 3 are expected:** Removing Phase 3's destructive seed `error_rate` penalty raised `Mean Err@10` (`0.0270 -> 0.0668` `graphsyn`, `0.0550 -> 0.1017` `looptool_23k`) and lowered `Alt Win@10` (`0.9167 -> 0.5370`), because Phase 3 achieved low error by throwing away needed high-traffic gold tools (`N=100 -> N=300` also changed denominator `n`).

---

## 3. Cross-Document Consistency Check (`10.2.3`)

A programmatic cross-check of [audits/task8_smoke_eval.json](./task8_smoke_eval.json) and [audits/phase2_ingestion_summary.json](./phase2_ingestion_summary.json) against [README.md](../README.md), [Tasks/task-8.md](../Tasks/task-8.md), [audits/task8_smoke_eval.md](./task8_smoke_eval.md), [plan.md](../plan.md), [docs/tag_queries.md](../docs/tag_queries.md), and [docs/eval_protocol.md](../docs/eval_protocol.md) confirmed **`0` numeric mismatches** across all **22** headline `N=300` / `N=500` table figures and all store node/relationship totals (`156,255 / 243,807` for `graphsyn.rl`; `203,019 / 366,094` for `looptool_23k.rl`).

However, **7 cross-document inconsistencies or stale claims** exist and should be cleaned up post-audit:

| # | Conflict / Staleness | Locations | Exact Evidence & Impact |
|---|---|---|---|
| 1 | **Unqualified `"satisfied the Strong Go gate"` claim** | [plan.md](../plan.md#L7), [plan.md](../plan.md#L174) vs. [plan.md](../plan.md#L199) | `plan.md` says Task 8 satisfied `Strong Go` without noting that `looptool_23k` (`vec`) P95 is `27.36 ms` (`> 20 ms` gate) and `L>=2 Bridge@10` is `+6.2 pp` (`< 10 pp` gate). |
| 2 | **Stale synthetic bundle sizes & pre-Task-8 latencies in `docs/tag_queries.md`** | [docs/tag_queries.md](../docs/tag_queries.md#L22), [L84](../docs/tag_queries.md#L84), [L227](../docs/tag_queries.md#L227) vs. [task8_smoke_eval.md](./task8_smoke_eval.md#L97-L168) | `tag_queries.md` still cites `33.62 / 48.9 MB` (actual `.rl` sizes: `45.07 / 63.86 MiB`), `~13.48–14.85 ms` `Q1-hybrid` (actual `Q1a_hybrid` P95: `23.27 / 29.49 ms`), and `Q3` `1.79 / 2.08 ms` (actual Task 8 `Q3`: `2.59–3.66 ms`). |
| 3 | **`MiB` vs. `MB` unit drift** | [README.md](../README.md#L158-L159) (`MiB`) vs. [phase2_ingestion_summary.json](./phase2_ingestion_summary.json#L6), [L65](./phase2_ingestion_summary.json#L65) & [repomap.md](../repomap.md#L71-L72) (`MB`) | Exact bytes on disk are `47,263,744` (`45.07 MiB` = `47.26 MB`) and `66,957,312` (`63.86 MiB` = `66.96 MB`). Both use binary `MiB` value, with `MB` label in `phase2_ingestion_summary.json` / `repomap.md`. |
| 4 | **`--use-shortest` command drift & missing JSON flag** | [README.md](../README.md#L150) vs. [Tasks/task-8.md](../Tasks/task-8.md#L58) & [eval_tag.py](../scripts/eval_tag.py#L1478-L1485) | `README.md` includes `--use-shortest` in the reproduction command; `Tasks/task-8.md` Gate 2 omits it, and `eval_tag.py` does not record `use_shortest` in `task8_smoke_eval.json` metadata. |
| 5 | **1-edge `value_flow` count shift on `graphsyn`** | [feeds_precision_audit.md](./feeds_precision_audit.md#L86) (`1,476` pairs) vs. [phase2_ingestion_summary.json](./phase2_ingestion_summary.json#L26) (`1,475` `value_flow` `FEEDS`) | Minor `1`-edge delta between standalone Task 2 audit script and `tag_common.py` ingestion (likely `schema_hash` or catalog-pair filtering). |
| 6 | **Three duplicate counts on `looptool_23k`** | [eval_protocol.md](../docs/eval_protocol.md#L44) (`655` / `1,193`) vs. [task8_smoke_eval.md](./task8_smoke_eval.md#L16) (`61`) | `655` = schemas sharing a `name`; `1,193` = sharing `(norm_desc, sorted_params)` (different names); `61` = sharing exact `intent_key` `(name, sorted_params, norm_desc)`. Consistent, but easily misread without explicit labels. |
| 7 | **`graphsyn` `D_t` episode count (`395` vs. `423`)** | [pre_build_audit.md](./pre_build_audit.md#L100) (`395`) vs. [eval_protocol.md](../docs/eval_protocol.md#L84) & [task8_smoke_eval.md](./task8_smoke_eval.md#L60) (`423`) | Already reconciled in `eval_protocol.md` (nested `a.b` argument mapping to top-level `Param`s adds `28` episodes), though `pre_build_audit.md` retains the pre-mapping count. |

---

## 4. Curated Scenarios Human-Readability Audit (`10.2.4`)

Inspected all `8` entries in `demo/curated_scenarios.json` (`episode_id`, `raw_prompt`, `query_text`, `gold_tools`, `gold_rounds`, `why_fdr_fails`, `how_tag_fixes`—vectors stripped):

| # | Scenario ID (`dataset`) | Category | Prompt & Context Quality | What It Shows | Verdict |
|---|---|---|---|---|---|
| 1 | `graphsyn-bridge-football` (`graphsyn`) | Multi-Hop Bridge | **Clean, natural single-turn prompt:** *"Can you list all professional football tournaments under the 'Men's Leagues' category?"* Zero leakage. | `Get Sport Categories` (Batch 0) → `Get Football Tournaments by Category` (Batch 1); `FDR` hits `1/2`. | **Keep (Hero #1)** |
| 2 | `graphsyn-dag-hotels` (`graphsyn`) | Parallel + Sequential DAG | **Clean prompt**, but `gold_rounds` has an awkward quirk: `Hotel Slug to ID Converter` repeats **8 consecutive rounds** before 3 parallel Batch-1 calls. | `1 -> 3` fan-out (`hotel_id -> hotel_id`) + `Get Hotels` (`100%` error) Q4 warning; `FDR` hits `2/4`. | **Keep w/ Cleanup** (collapse/explain repeated slug round) |
| 3 | `graphsyn-q3-gps` (`graphsyn`) | Dataflow Gap (`Q3`) | **Synthetic stitched mashup:** mixes emailing a restored film + autonomous car GPS + nearby powerplants, plus `[Prior active tools: restoreFilm]`. Also `Q2` and `Q3` overlap without clearly isolating `Q3`. | `sendFile` + `getGPSCoordinates` → `GetPowerplantsByRadiusAndGPS`; `FDR` hits `1/3`. | **Replace** (synthetic prompt + prior-tool leak) |
| 4 | `graphsyn-rel-sports` (`graphsyn`) | Reliability & Bridge | **Natural prompt**, slightly generic (*"major sports event in Lima... January 15th"*). Reliability is warning-only (`Event Details API` `33.3%` err) rather than a visible 1-for-1 swap. | `Event Details` (`0%` err) → `Event Summary` (`eventId -> event_id`). | **Keep w/ Re-framing** (or merge reliability + swap demo) |
| 5 | `looptool-bridge-instagram` (`looptool_23k`) | Multi-Hop Bridge | **Clean, self-explanatory prompt:** *"Can you retrieve recent posts and the follower list for the Instagram profile 'johnsmith'?"* Zero prior-tool leakage. | `FDR-Flat` gets **`0/3`**; `Q3` + `Q2` recover username→`pk` converter (Batch 0) + 2 parallel endpoints (Batch 1). | **Keep (Hero #2)** |
| 6 | `looptool-dag-hotels` (`looptool_23k`) | Parallel + Sequential DAG | **Clean prompt**, zero leakage, concise 2-round trace. Minor redundancy: repeats the Hotels.com slug→reviews story of Scenario 2. | `hotel_slug_convert` → parallel `reviews_scores` + `reviews_summary`; `FDR` hits `1/3`. | **Keep** (or differentiate from Scenario 2) |
| 7 | `looptool-q3-youtube-jsearch` (`looptool_23k`) | Dataflow Gap (`Q3`) | **Mid-conversation fragment:** starts with *"Also, can you..."* and appends **`[Prior active tools: web_search_for_neo_google_search, video_details_for_youtube_search, products_v2_list_recommended_for_target]`**—confusing to any judge. | Strong `Q3` `channel_id` gap + `85.7%` error ranking contrast, buried under noisy chat history. | **Replace** (find a clean `t_idx = 0` `Q3` scenario) |
| 8 | `looptool-rel-airvisual` (`looptool_23k`) | Reliability & Duplicate Swap | **Bad fragment + noisy names:** *"from the list you shared?"* leaks truncated **`ange_rates_for_other_major_currencies_for_exchange_rate_provider`**, and both gold tools are `*_deprecated_for_airvisual` across 3 rounds (`cities -> auto_complete -> cities`). | Demonstrates live `Q4` healthier-alt swap (`60% -> <10%` err), but raw prompt/tool names look broken on screen. | **Replace** (find a clean `t_idx = 0` swap scenario) |

**Takeaway for Sub-Task `10.6` (Web UI) & Devpost Video:** Scenarios `1`, `5`, and `6` (plus cleaned-up `2`) work immediately for a 90-second judge demo; Scenarios `3`, `7`, and `8` hurt credibility if shown unedited because `[Prior active tools: ...]` and `"from the list you shared?"` look like prompt-injection artifacts or broken chats.

---

## 5. Phase-4 Full-Sweep Decision Analysis (`10.2.5`)

### How `--limit 300` Sampled Episodes
In [scripts/eval_tag.py](../scripts/eval_tag.py#L1130-L1133), `--limit 300` uses **deterministic even striding** (`all_truths[int(i * len(all_truths) / limit)]`), not first-`N` truncation. It mirrors full-split cohort mix accurately:
- **`graphsyn`:** `L>=2` is `138/300` (**`46.0%`**) vs. `2,300/4,971` (**`46.3%`**); `cold_start` is `4/300` (`1.3%`) vs. `126/4,971` (`2.5%`).
- **`looptool_23k`:** `L>=2` is `44/300` (**`14.7%`**) vs. `546/4,247` (**`12.9%`**); `cold_start` is `22/300` (`7.3%`) vs. `314/4,247` (`7.4%`).

### Exact Sample Counts & Wilson 95% Confidence Intervals (`N=300` vs. Full Phase 4)

| Dataset (`Seed Mode`) & Metric | `N=300` Score (`k/n`) | Wilson 95% CI | `FDR-Trace` (`k/n`, 95% CI) | Δ (Conservative Unpaired 95% CI) | Full Phase-4 `n` | Verdict on Precision |
|---|---|---|---|---|---|---|
| `graphsyn` (`hybrid`) `All Full@10` | `0.4133` (`124/300`) | `[0.359, 0.470]` | `0.3033` (`91/300`, `[0.254, 0.358]`) | **`+11.0 pp`** (`[+3.4, +18.6]`) | `4,971` | **Solid** (`±5.5 pp` → `±1.4 pp` at full) |
| `graphsyn` (`vec`) `All Full@10` | `0.3633` (`109/300`) | `[0.311, 0.419]` | `0.1833` (`55/300`, `[0.144, 0.231]`) | **`+18.0 pp`** (`[+11.0, +25.0]`) | `4,971` | **Solid** |
| `looptool_23k` (`hybrid`) `All Full@10` | `0.5100` (`153/300`) | `[0.454, 0.566]` | `0.4000` (`120/300`, `[0.346, 0.456]`) | **`+11.0 pp`** (`[+3.1, +18.9]`) | `4,247` | **Solid** |
| `looptool_23k` (`vec`) `All Full@10` | `0.3400` (`102/300`) | `[0.289, 0.395]` | `0.2633` (`79/300`, `[0.217, 0.316]`) | **`+7.7 pp`** (`[+0.4, +15.0]`) | `4,247` | **Borderline** (lower bound `+0.4 pp`) |
| `graphsyn` (`hybrid`) `L>=2 Full@10` | `0.3696` (`51/138`) | `[0.294, 0.453]` | `0.2246` (`31/138`, `[0.163, 0.301]`) | **`+14.5 pp`** (`[+3.9, +25.2]`) | `2,300` | **Solid** |
| `looptool_23k` (`hybrid`) `L>=2 Full@10` | `0.5455` (`24/44`) | `[0.401, 0.683]` | `0.3182` (`14/44`, `[0.200, 0.466]`) | **`+22.7 pp`** (`[+2.6, +42.9]`) | `546` | **Noisy** (`n=44`, `±14 pp` width) |
| `looptool_23k` (`vec`) `L>=2 Full@10` | `0.3636` (`16/44`) | `[0.238, 0.511]` | `0.2045` (`9/44`, `[0.112, 0.345]`) | `+15.9 pp` (`[-2.6, +34.5]`) | `546` | **Under-powered** (unpaired CI crosses 0) |
| `graphsyn` (`hybrid`) `ProdCov Req@10` | `0.9231` (`24/26`) | `[0.759, 0.979]` | `0.6500` (`13/20`, `[0.433, 0.819]`) | `+27.3 pp` (uncond `24/35` vs `13/35`) | `423` eps (`512` pairs) | **Small** (`n=26` / `35`) |
| `looptool_23k` (`hybrid`) `ProdCov Req@10` | **`0.8889` (`8/9`)** | **`[0.565, 0.980]`** | **`0.4286` (`3/7`, `[0.158, 0.750]`)** | `+46.0 pp` (uncond `8/19` vs `3/19`) | `218` eps (`268` pairs) | **Fragile** (single-digit denominator!) |
| `Schema-Only` vs `FDR-Flat` (`looptool_23k hyb`) | `0.3067` (`92/300`) | `[0.257, 0.361]` | `0.2567` (`77/300`, `[0.211, 0.309]`) | `+5.0 pp` (`[-2.2, +12.2]`) | `4,247` | **Under-powered** (`graphsyn` `+0.7 pp` `[-6.0, +7.3]`) |
| `Cold-Start` (`looptool_23k hyb`) | `0.1364` (`3/22` TAG) | `[0.047, 0.333]` | `0.2727` (`6/22` Schema-TAG) | `-13.6 pp` | `314` (`126` `graphsyn`) | **Under-powered** (`n=4` / `n=22`) |

### Wall-Clock Runtime Estimate & Options Comparison

Observed `N=300` runtime in [audits/task8_smoke_eval.json](./task8_smoke_eval.json) is **`138.33 s`** (`graphsyn`) + **`161.53 s`** (`looptool_23k`) = **`5.0 minutes`** total (including `~42–52 s` per dataset for `N=500` latency benchmarks and `200` Oracle `Q4` checks, leaving `~96–110 s` for `300` episodes + startup = `~0.32–0.37 s/ep` including Python `MetricAccumulator` / `tiktoken` / `Regime 2` overhead, or `~140–154 ms/ep` in pure Relate query time).

| Option | Episodes Run | Estimated Total Wall-Clock | Code Edits Required? | Statistical Payoff |
|---|---|---|---|---|
| **A. Keep `N=300` Only** | `300 + 300` (`600`) | `0 min` (already done) | None | Leaves `looptool_23k ProdCov Req@10` at **`n=9`**, `L>=2` at **`n=44`**, `Alt Win@10` (`graphsyn`) at **`n=9`**, and `Schema-Only TAG` CIs crossing `0`. |
| **B. Targeted `L>=2` + `D_t` + `cold_start` Slice** | `~2,690 + ~990` (`~3,680`) | `~10–22 min` | **Yes** (must add cohort-filter CLI flag to `eval_tag.py`) | Fixes sub-cohort CIs, but leaves headline `All Multi-Tool` at `N=300` and risks custom slice-filtering bugs. |
| **C. Full Phase-4 Sweep (`--limit 0`)** *(Recommended)* | **`4,971 + 4,247` (`9,218`)** | **`~25–43 min` unattended** (`~12–23 min` `graphsyn` + `~11–20 min` `looptool_23k`) | **None** (`--limit 0` already supported in [eval_tag.py](../scripts/eval_tag.py#L1469)) | Tightens `All Full@10` CIs to **`±1.4 pp`**, expands `looptool_23k L>=2` (`44 -> 546`), `ProdCov Req` (`9 -> 268` pairs), `cold_start` (`4/22 -> 126/314`), and settles `Schema-Only TAG` (`+5 pp` at `N=4,247` has `±1.9 pp` CI!). |

### Recommendation
**Run Option C (Full Phase-4 Sweep via `--limit 0`), timed ONCE after Sub-Tasks `10.3` and `10.5` conclude:**
- Do **not** run it right now before `10.3` (retrieval logic audit) and `10.5` (Relate `v1.6.0` `BINARY ef=100` / `SEARCH` syntax audit) finish, because any approved Tier-2 logic change or Tier-3 `.rl` rebuild would require re-running it.
- Once `main` is locked after those decisions, a single unattended `~30–40 minute` run (`--limit 0`) replaces every `n=9` / `n=44` smoke caveat with complete `9,218`-episode proof using existing code. *(What would change this: only if a hard external deadline left `< 45 min` total before video capture, in which case `N=300` already proves the core `All Full@10` and `graphsyn` `L>=2` claims.)*
