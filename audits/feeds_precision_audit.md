# Task 2 Audit: Prompt-Subtracted `FEEDS` Precision, Confidence Calibration & `schema_match` Hybrid

**Version:** `1.0`  
**AGY CLI Session ID:** `19709ab6-cb93-4920-b3e7-8a324df2e0ed`

## Changelog
- `1.0` — Completed Task 2 precision audit on `graphsyn.jsonl` and `looptool_23k_messages.jsonl`: inspected 70 stratified edges (`50` clean + `20` dropped), evaluated refined `V1` prompt-subtraction rules, calibrated `FEEDS` `confidence`, and measured scoped `schema_match` recovery.

---

## 1. Executive Summary

- **Clean `FEEDS` precision is high (`96%` overall in the 50-edge sample):** `24/25` sampled surviving edges in `graphsyn.jsonl` and `24/25` in `looptool_23k_messages.jsonl` represent valid producer-to-consumer dataflow (`90%` under strict non-generic/non-placeholder criteria). The main remaining false-positive mode is **cross-domain coincidental canned dates/placeholders** (e.g., `looptool_23k` `row 19948`: `united_states_job_postings_for_covid_19_economic_impact` $\to$ `kline_for_qvantana` via `"2023-01-15"`, `df=124`).
- **Dropped-edge verification (`95%` true prompt/prior-arg echoes):** `19/20` sampled dropped edges were genuine exogenous echoes. The single false drop (`graphsyn` `row 76913`: `"Month"` matched inside `"monthly"`) came from raw substring matching (`v_low in p`).
- **Refined `V1` filter fixes both ends without hurting recall:** Switching to word-boundary + separator-normalized prompt matching, expanded synthetic boilerplate, and `<tool_response>` error-payload exclusion recovers `60` (`graphsyn`) and `8` (`looptool_23k`) false drops while removing `256` (`graphsyn`) and `244` (`looptool_23k`) additional noisy matches—achieving **80.27%** (`graphsyn`) and **87.18%** (`looptool_23k`) strict held-out `FEEDS` edge recall.
- **Note on Task 1 `Eval Clean FEEDS Recall` discrepancy:** [to_tool_call_audit.md](./to_tool_call_audit.md) reported `63.5%` / `60.1%` because [audit_to_tool_call.py](../scripts/audit_to_tool_call.py) evaluated `eval` rows in interleaved `row_idx` order before later `train` rows were processed. Evaluating `eval` strictly after ingesting the full `train` split yields **`79.74%`** (`graphsyn`) / **`87.39%`** (`looptool_23k`) under `V0` and **`80.27%`** / **`87.18%`** under `V1`.

---

## 2. Corpus Diagnostics (`train` Split Only)

Measured by [audit_feeds_precision.py](../scripts/audit_feeds_precision.py) (`row_idx % 5 != 0`):

| Metric | `graphsyn.jsonl` | `looptool_23k_messages.jsonl` |
|---|---:|---:|
| Training conversations | 62,755 | 18,432 |
| Mixed `<tool_response>` + user text messages | 0 | 0 |
| Error `<tool_response>` payloads | 7,814 / 62,805 (12.4%) | 9,019 / 66,006 (13.7%) |
| Baseline `V0` naive $\to$ clean `FEEDS` matches | 19,823 $\to$ 8,008 | 11,729 $\to$ 3,179 |
| Clean `V0` matches originating from error responses | 1 | 13 |
| Drop breakdown (`prior_arg` / `prompt_token` / `both` / `sub_only` / `prior+sub`) | 4,231 / 1,776 / 3,481 / 973 / 1,354 | 1,266 / 2,868 / 3,089 / 763 / 564 |

**Top repeated values (corpus DF in train split):**
- `graphsyn.jsonl`: `"AAPL"` (2,057), `"2023"` (1,938), `"12345"` (1,721), `"2023-10-05"` (1,377), `"2023-10-15"` (1,261), `"2023-10-01"` (1,084), `"2023-01-01"` (949), `"2023-12-31"` (924), `"John Doe"` (923), `"Germany"` (885).
- `looptool_23k_messages.jsonl`: `"AAPL"` (1,958), `"2023-10-05T14:30:00Z"` (1,502), `"2023-10-05"` (1,140), `"TSLA"` (1,090), `"12345"` (1,067), `"United States"` (840), `"John Doe"` (824), `"123456789"` (792), `"2023"` (768), `"MSFT"` (734).

---

## 3. Stratified Manual Sample Audit (`50` Clean + `20` Dropped)

Sample saved in [feeds_sample_for_review.json](./feeds_sample_for_review.json) (deterministic reservoir sample, seed `42`).

### 3.1 Surviving Clean `FEEDS` Sample (`25` + `25`)

- **`graphsyn.jsonl` (`24/25` clearly valid, `1/25` borderline generic):**
  - Representative valid edges: `market_undervalued_large_caps.[].ticker -> symbols/get-sector-metrics.symbol` (`"INTC"`, `df=83`), `audioTranscoder.convertFormat.convertedAudio -> transcribeAudio.audio_file` (`df=2`), `GetDocumentCaretAnnotations.[].annotationId -> GetCaretAnnotation.annotationId` (`"CA123"`, `df=4`), `Search for Channels.channels[].id -> Channel Playlists.id` (`"UCBJycsmduvYEL83R_U4JriQ"`, `df=11`), `determineCoordinates.latitude -> Historical Weather Data.lat` (`"49.2769"`, `df=4`).
  - Borderline generic label (`1/25`): `row 67352` (`game.test_performance.[].time -> game.run_qa.test_cases[].test_time` via `"Morning"`, `df=375`).
  - Synthetic placeholder note: `row 5947` (`TikTok Video Full Info -> Get User Followers IDs` via `"1234567890"`, `df=373`) is a genuine in-trace link between same-domain tools, but `"1234567890"` is a high-DF synthetic ID that risks cross-tool collisions elsewhere.

- **`looptool_23k_messages.jsonl` (`24/25` valid within-task, `1/25` cross-domain false positive):**
  - Representative valid edges: `search_for_genius_song_lyrics.hits[].result.album.id -> album_details_for_genius_song_lyrics.is_id` (`"670828"`, `df=10`), `title_find_for_online_movie_database.[].tconst -> title_get_releases_for_online_movie_database.tconst` (`"tt0944947"`, `df=112`), `products_search_deprecated_for_sephora.products[].skuId -> products_check_availability_deprecated_for_sephora.skuid` (`"2210609"`, `df=2`), `auto_complete_for_priceline_com_provider.cities[].id -> search_hotels_for_priceline_com_provider.location_id` (`"3000035821"`, `df=22`).
  - Borderline generic/high-DF values (`3/25` valid in-context but low-specificity tokens): `row 2051` (`"AAPL"`, `df=1,958`, user wrote `"Apple"`), `row 6261` (`"AAPL"`, `df=1,958`), `row 1023` (`"city"`, `df=250`), `row 2898` (`"1234567"`, `df=120`).
  - Clear cross-domain false positive (`1/25`): `row 19948` (`united_states_job_postings_for_covid_19_economic_impact.[].date -> kline_for_qvantana.to` via `"2023-01-15"`, `df=124`). Both tools independently used the same canned date string; `key_sim("date", "to") = 0.0` and `count = 1`.

### 3.2 Dropped Prompt-Echo Sample (`10` + `10`)

- **`graphsyn.jsonl` (`9/10` correct drops, `1/10` false drop):**
  - `9/10` were confirmed exogenous user-prompt values (`"Bitcoin mining"`, `"01102"`, `"Germany"`, `"Binance"`, `"NVDA"`) or prior tool arguments (`"Berlin Integration Circle"`, `"2023.0"`, `"2023-01-10"`, `"AAPL"`).
  - `1/10` false drop: `row 76913` (`analyzeEnvironmentalData.visualization.x_axis.label -> visualization.create_chart.options.xAxis.title` via `"Month"`), wrongly dropped because `"month"` matched `"monthly"` under raw substring search.
- **`looptool_23k_messages.jsonl` (`10/10` correct drops):**
  - All 10 were genuine user-prompt or prior-argument values, including multi-word `"San Francisco"` (`row 12167`) and `"@skateboard_pro"` (`row 18734`, caught by substring because `prompt_tokens` retained the `@` prefix).

---

## 4. Finalized Filtering Rules, `confidence` Formula & `schema_match` Results

Evaluated by [eval_feeds_refinements.py](../scripts/eval_feeds_refinements.py) (results in [feeds_refinement_eval.json](./feeds_refinement_eval.json)):

### 4.1 Filter Rules (`V1` — Adopted for `ingest_mcp_graph.py`)

1. **Keyed scalar extraction:** Retain `(key_path, val_str)` for scalars `4 <= len(s) <= 120` (excluding booleans) from JSON `<tool_response>` and `<tool_call>.arguments`.
2. **Error-response exclusion:** Skip `<tool_response>` payloads matching error indicators (`error`/`err`/`exception` keys, `status` in `{error, failed, fail, false}`, HTTP status `>= 400`, or short error text).
3. **Word-boundary & separator-normalized exogenous subtraction:** Drop a candidate value `v` if:
   - `v` appeared in prior `<tool_call>.arguments`, OR
   - `v` matches a user-prompt token (case-insensitive), OR
   - `(?<!\w)re.escape(v.lower())(?!\w)` matches any user prompt (eliminates `"month"` inside `"monthly"` while still catching `"San Francisco"` and `"@skateboard_pro"`), OR
   - separator-normalized multi-token `v` (`[-_./:]+ -> " "`) matches the separator-normalized user prompt (catches `"new_york"` vs `"New York"`).
4. **Expanded synthetic boilerplate set:** Add synthetic/default constants (`default`, `english`, `en-us`, `en-gb`, `usd`, `eur`, `page`, `limit`, `city`, `high`, `medium`, `low`, `unknown`, `n/a`, `auto`, `1000`, `1200`, `1500`, `15000`, `12345`, `123456`, `67890`, `1234567`, `123456789`, `987654321`, `1234567890`, `john doe`, `jane smith`, `example.com`, `your_api_key`) to `BOILERPLATE_VALUES`.
5. **Continuous IDF instead of hard IDF cutoff:** Hard-dropping `idf < 5.0` hurts recall (`80.27% -> 78.96%` on `graphsyn`; `87.18% -> 80.42%` on `looptool_23k`) because legitimate domain tokens (`"AAPL"`, `"MSFT"`) have high DF. Keep `V1` and down-weight high-DF values via `confidence`.

### 4.2 Filter & Recall Comparison (Strict Train $\to$ Eval)

| File | Method | Train Matches | Unique Pairs | Keyed Edges (`sim >= 0.65`) | Held-Out `FEEDS` Recall |
|---|---|---:|---:|---:|---:|
| `graphsyn.jsonl` | `V0` (Task 1 baseline) | 8,008 | 1,522 | — | 79.74% |
| `graphsyn.jsonl` | **`V1` (Adopted: word-boundary + boilerplate + no-err)** | **7,811** | **1,476** | **1,969 (1,162 / 59.0%)** | **80.27% (1,469 / 1,830)** |
| `graphsyn.jsonl` | `V2` (`V1` + hard `idf >= 5.0`) | 7,329 | 1,408 | — | 78.96% |
| `looptool_23k_messages.jsonl` | `V0` (Task 1 baseline) | 3,179 | 865 | — | 87.39% |
| `looptool_23k_messages.jsonl` | **`V1` (Adopted: word-boundary + boilerplate + no-err)** | **2,930** | **800** | **952 (549 / 57.7%)** | **87.18% (619 / 710)** |
| `looptool_23k_messages.jsonl` | `V2` (`V1` + hard `idf >= 5.0`) | 2,601 | 717 | — | 80.42% |

### 4.3 `FEEDS` `confidence` Formula

For each keyed observation group `(producer, from_key, consumer, to_param)` with `count` clean train observations, mean corpus value IDF $\overline{\text{IDF}} = \frac{1}{\text{count}}\sum \ln\!\left(\frac{N_{\text{train}}+1}{\text{df}(v)+1}\right)$, and leaf key similarity $\text{key\_sim} \in [0, 1]$:

$$\text{confidence} = \left(1 - e^{-\text{count}/2}\right) \cdot \left(0.65 \cdot \min\!\left(1, \frac{\overline{\text{IDF}}}{6.0}\right) + 0.35 \cdot \text{key\_sim}(\text{from\_key}, \text{to\_param})\right)$$

The tool-level `[:FEEDS]` edge stores the maximum `confidence` across its `(from_key, to_param)` pairs (along with `from_key`, `to_param`, `count`, `match_kind`).
- **Observed quantiles:** `graphsyn` `P25=0.373`, `P50=0.466`, `P75=0.650`, `P90=0.872`; `looptool_23k` `P25=0.394`, `P50=0.555`, `P75=0.730`, `P90=0.865`.
- **False-positive separation:** A single coincidental canned-date edge like `row 19948` (`count=1`, `df=124` $\implies \text{IDF}=4.99$, `key_sim=0.0`) receives `confidence = 0.213`, sitting well below `P25` (`0.394`).

### 4.4 `schema_match` Hybrid Evaluation (Missing Eval `FEEDS` Edges)

On the eval `FEEDS` edges absent from `train` (`361` in `graphsyn`, `91` in `looptool_23k`):

- `FOLLOWED_BY` alone covers **67 / 361 (18.6%)** in `graphsyn` and **17 / 91 (18.7%)** in `looptool_23k`.
- Adding scoped `schema_match` (`key_sim >= 0.85` on non-generic keys within `FOLLOWED_BY` or shared `_for_<api>` / `ns.` tool prefix):
  - **`looptool_23k`:** Recovers **22 / 91 (24.2%)** missing edges (`32 / 91 = 35.2%` if generic keys like `id` are allowed), at an average degree of `6.49` edges per sampled tool.
  - **`graphsyn`:** Recovers **11 / 361 (3.0%)** via `FOLLOWED_BY`-scoped `schema_match` (prefix grouping rarely fires because `graphsyn` lacks uniform `_for_<api>` naming; avg prefix degree `0.01`).
- **Decision:** Keep `schema_match` **strictly scoped** (`key_sim >= 0.85`, excluding generic keys like `id`/`name`/`date`/`city`, restricted to `FOLLOWED_BY` or shared service/prefix pairs, capped at `confidence <= 0.35`) so it boosts cold-start recall on API-grouped catalogs (`looptool_23k`) without `O(N^2)` edge explosion.
