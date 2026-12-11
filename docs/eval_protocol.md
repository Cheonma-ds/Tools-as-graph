# TAG Evaluation Protocol Specification

**Version:** `1.02`  
**AGY CLI Session ID:** `ea6217b7-9f91-47c0-aa6e-f41f02e92b4f`

## Changelog
- `1.02` — Synced Sections 3–4 with Phase 2/3 & Task 8 (`scripts/eval_tag.py`): clarified `tool_ft` (`Q1a`) vs. `tool_trace_ft` (`Q1b`/`Q1c`) in hybrid mode, updated `Schema-Only TAG` and `Trace-Enriched TAG` descriptions to trace-aligned `Q1b` + weighted query-conditioned `Q2`/`Q5` + score-aware fusion + duplicate-only `Q4` replacement, updated exact `'NONE'` hot-path latency note, and added reconciled `graphsyn` `D_t` episode counts (`423`/`527`).
- `1.01` — Reconciled pre-build audit issues ([pre_build_audit.md](../audits/pre_build_audit.md)): reconciled episode counts (`4,971`/`4,247` multi-tool vs. `4,309`/`4,385` total parallel-round incl. `1,091`/`467` same-tool repeats vs. `3,003`/`3,852` distinct-pair `Parallel-Batch Accuracy` cohort); separated zero-trace `Q1a` (`FDR-Flat`, `Schema-Only TAG`) from reliability-aware `Q1b` (`Trace-Enriched TAG`) and `Q1c` (`FDR-Trace`); pinned `BAAI/bge-small-en-v1.5` (`384`-dim) and specified both `Q1_vec` (`<20 ms` hot path) and `Q1_hybrid` (`tool_vec + tool_ft`) modes; mandated strictly within-episode `FOLLOWED_BY` and `CO_OCCURS` mining; added `All Multi-Tool` vs. `Multi-Hop (L >= 2)` slice reporting and `Producer Coverage (All Params)` companion metric; removed stale `relate-python` reference.
- `1.0` — Defined user-turn episode evaluation units, pooled-catalog duplicate normalization, single-shot vs. multi-turn baseline regimes, exact metric formulas, and `error_rate` avoidance criteria based on [eval_hygiene_audit.md](../audits/eval_hygiene_audit.md).

---

## 1. Split & Evaluation Unit: User-Turn Episodes

1. **Strict Task-Level Split:** `row_idx % 5 != 0` (`80%` train) vs. `row_idx % 5 == 0` (`20%` eval) across conversations in `graphsyn.jsonl` and `looptool_23k_messages.jsonl`. Zero eval conversations are read during graph ingestion, `FEEDS`/`FOLLOWED_BY`/`CO_OCCURS` mining, `error_rate` estimation, or `FDR-Trace` frequency boosting.
2. **User-Turn Episode Unit (Why not whole-conversation):** [eval_hygiene_audit.md](../audits/eval_hygiene_audit.md) confirmed that multi-turn conversations (notably `looptool_23k`) concatenate unrelated user topics across turns (e.g., `row 615`: nutrition $\to$ AliExpress $\to$ horoscope). Evaluating turn 0 against the whole conversation's tool union creates invalid misses.
   - Each eval **episode** $e = (c, u_t, H_t, R_t, G_t)$ covers one genuine user turn $u_t$ through all assistant `<tool_call>` rounds $R_t = [r_1, \dots, r_L]$ emitted before the next genuine user turn $u_{t+1}$.
   - Query input is $u_t$ (plus prior active tool names $H_t$ when $t > 0$; `t = 0` and `t > 0` may also be broken out).
   - Gold tool set is $G_t = \bigcup_{\ell=1}^{L} r_\ell$ (distinct `(name, canonical_schema_hash)` IDs).
3. **Reconciled Eval Episode Slices (`eval` split):**

| Slice | `graphsyn.jsonl` | `looptool_23k_messages.jsonl` |
|---|---:|---:|
| Total episodes with `>= 1` call | `23,275` | `15,431` |
| **Multi-tool episodes (`\|G_t\| >= 2` distinct tools)** | **`4,971`** | **`4,247`** |
| ↳ **Multi-hop episodes (`L >= 2` rounds & `\|G_t\| >= 2`)** | **`2,300`** | **`546`** |
| ↳ Single-round parallel multi-tool (`L = 1` & `\|G_t\| >= 2`) | `2,671` | `3,701` |
| Parallel-round episodes (`>= 1` round with `>= 2` calls total) | `4,309` | `4,385` |
| ↳ Same-tool repeat-parallel only (`\|G_t\| == 1`) | `1,091` | `467` |
| ↳ **Distinct-pair parallel (`\|P_gold_t\| >= 1`, `a != b`)** | **`3,003`** | **`3,852`** |

   *(The apparent discrepancy `4,385 > 4,247` in `looptool_23k` arose from `467` single-tool repeat-parallel episodes where `|G_t| == 1`. `Parallel-Batch Accuracy` evaluates over the `3,003` / `3,852` distinct-pair cohort.)*

4. **Generalization & Structural Sub-Slices (Reported Separately):**
   - **All Multi-Tool (`|G_t| >= 2`)** (`4,971` / `4,247`) vs. **Multi-Hop (`L >= 2`)** (`2,300` / `546`, where `FEEDS|FOLLOWED_BY` train coverage is `76.6%` / `83.5%` vs. `46.3%` / `11.8%` overall before `CO_OCCURS`, and `79.7%` / `81.1%` overall with within-episode `CO_OCCURS`).
   - **Seen-tool / unseen-task:** All $g \in G_t$ appeared $\ge 1$ times in train (`4,845` `graphsyn`, `3,933` `looptool_23k`; and sub-slice $\ge 3$ times: `4,377` / `3,457`).
   - **Cold-start / unseen-tool:** At least one $g \in G_t$ had `0` training calls (`126` `graphsyn`, `314` `looptool_23k`).

---

## 2. Pooled Global Catalog & Duplicate Hygiene

- **Catalog scope:** Every baseline retrieves over the **full pooled catalog** (`14,730` tools in `graphsyn`; `21,468` tools in `looptool_23k`), not the conversation's local `4–6` tool `<tools>` prompt block.
- **Exact vs. Intent-Equivalent Scoring:** Because `looptool_23k` has `655` extra schemas sharing a `name` and `1,193` sharing `(norm_description, sorted_param_names)`, define:
  $$\text{intent\_key}(t) = (\text{name}(t),\ \text{sorted\_param\_names}(t),\ \text{norm\_desc}(t))$$
  Report **Exact Tool ID** metrics (keyed by `(name, canonical_schema_hash)`) as primary, alongside **Intent-Equivalent** metrics as a duplicate-sensitivity check.

---

## 3. Fair Baseline Regimes & Fixed Embedding Config

- **Shared Embedding Model:** **`BAAI/bge-small-en-v1.5`** (`384`-dim, `FLOAT32`), embedded once over each tool's flat `search_text` (`name + description + category + param names/descriptions`) with no passage prefix, and over eval queries using BGE's `"Represent this sentence for searching relevant passages: "` retrieval prefix.
- **Seed Modes:** Evaluate **Vector Hot-Path (`Q1-vec`, exact `'NONE'` `.rl`: `18.64 ms` P95 on `graphsyn`, `27.36 ms` P95 on `looptool_23k`)** and **Hybrid Lexical+Vector (`Q1-hybrid`: `tool_vec + tool_ft` for zero-trace `Q1a`; `tool_vec + tool_trace_ft` for trace-aware `Q1b`/`Q1c` over sanitized query tokens)** consistently across all methods in the same comparison table.
- **Ingestion Hygiene:** Train `FOLLOWED_BY` and `CO_OCCURS` edges **strictly within user-turn episodes** (resetting context on each genuine user prompt).

Never mix single-shot and multi-turn oracle-assisted baselines in the same leaderboard row:

### Regime 1 — Single-Shot Retrieval (Fixed $k \in \{5, 10, 20\}$ and Fixed Token Budget $B \in \{1500, 3000, 6000\}$)

All methods share the **exact same embedding model** and **persistent warm Relate HTTP connection** (`relate serve --http` over `httpx.Client`):

1. **FDR-Flat (`Q1a`):** Relate `Q1a-vec` / `Q1a-hybrid` over flat `Tool.search_text` (`name + description + category + param names/descriptions`) with **zero graph traversal and zero trace metadata** (`error_rate` filtering/penalties disabled).
2. **FDR-Trace *(Steelman FDR)* (`Q1c`):** Same flat catalog augmented with train-split co-occurrence phrases (`tool_trace_ft`) and re-ranked by train `log(1 + call_count)`, with zero graph traversal.
3. **Schema-Only TAG (`Q1a + weighted Q5`):** Zero-trace `Q1a` seed search + weighted query-conditioned `Q5` (`Domain` + `ParamKey` sharing + `MENTIONS_PARAM_KEY` + optional `outputSchema` `FEEDS_PARAM`) via score-aware fusion (`_fuse_candidates`), zero runtime trace edges.
4. **Trace-Enriched TAG (`Q1b + Q2 + Q3 + Q4`):** Trace-aligned `Q1b` seed search (matching `Q1c` top-`80` seeds without destructive seed-stage `error_rate` penalties) + weighted consensus & query-conditioned `Q2` (bidirectional `FEEDS`/`FOLLOWED_BY` 1–2 hop + `CO_OCCURS` + optional `SHORTEST 1`) + score-aware fusion with gentle post-discovery `err_tiebreak` + `Q3` (`NOT EXISTS` unsatisfied required-`Param` tail injection) + `Q4` (`in_deg` parallel-stage partitioning + `healthier_alts` executor metadata and duplicate-only 1-for-1 swaps), using train-split traces only.

### Regime 2 — Multi-Turn Interactive Comparison (Turns & Cumulative Tokens)

- **FDR-Iterative:** Re-runs `FDR-Flat` (`Q1a`) at each assistant round $\ell \in \{1, \dots, L\}$ using $u_t$ plus the prior round's gold tool names and `<tool_response>` keys, taking the union of retrieved sets across rounds.
- Reported against single-shot TAG on **Retrieval Round-Trips** ($1$ vs. $L$), **Cumulative Schema Tokens Consumed**, and **End-of-Episode `Full-Chain Recall`**.

---

## 4. Exact Metric Formulas

Let $C_k$ be the ordered set of top-$k$ tools (or top tools fitting within token budget $B$) returned for episode $e$:

1. **`Bridge-Tool Recall@k` (Problem 1 — evaluated on Multi-Hop $L \ge 2$ episodes):**
   For multi-hop episodes ($L \ge 2$), define bridge tools $B_t \subseteq G_t$ as gold tools that either (a) appear only in rounds $\ell \ge 2$ downstream of an earlier tool in $e$, or (b) have lexical token overlap $\le 1$ with $u_t$ while feeding/preceding another gold tool.
   $$\text{Bridge-Tool Recall@k} = \frac{|C_k \cap B_t|}{|B_t|} \quad (\text{averaged over episodes with } |B_t| \ge 1)$$
2. **`Full-Chain Recall@k` / `@B` (Problem 1 — reported for both All Multi-Tool and Multi-Hop $L \ge 2$):**
   $$\text{Full-Chain Recall@k} = \mathbb{I}[G_t \subseteq C_k]$$
3. **`Producer Coverage` (Problem 2):**
   Let $D_t$ be the set of `(consumer_tool, required_param)` pairs in episode $e$ that have a ground-truth upstream dependency in $e$ (either an in-episode `value_flow` match or a train-verified `FEEDS_PARAM` edge from an earlier tool in $e$; covers `423` `graphsyn` and `218` `looptool_23k` eval episodes in `tag_common.py` after mapping nested `a.b` argument paths to top-level `Param`s, vs. `395`/`218` in `audit_pre_build_data.py`). Among those whose consumer $g_c \in C_k$:
   $$\text{Producer Coverage} = \frac{|\{(g_c, p_{\text{in}}) \in D_t : g_c \in C_k \land \exists g_p \in C_k \text{ with } (g_p \to p_{\text{in}}) \in \text{FEEDS\_PARAM} \cup \text{gold\_flow}\}|}{|\{(g_c, p_{\text{in}}) \in D_t : g_c \in C_k\}|}$$
   Also report **`Producer Coverage (All Params)`** (including optional parameters: `527` `graphsyn` / `234` `looptool_23k` eval episodes in `tag_common.py`, vs. `522`/`234` in `audit_pre_build_data.py`) as a companion sensitivity check.
4. **`Parallel-Batch Accuracy` (Problem 3 — evaluated on Distinct-Pair Parallel cohort: `3,003` / `3,852` episodes):**
   Ground truth is derived directly from assistant rounds $R_t$:
   - **Gold parallel pairs $P^{\text{gold}}_t$:** unordered pairs $\{a, b\} \subseteq r_\ell$ ($a \ne b$) called in the **same** assistant turn ($|r_\ell| \ge 2$) with no in-episode `value_flow` edge between them.
   - **Gold sequential pairs $S^{\text{gold}}_t$:** ordered pairs $(a, b)$ across rounds $r_{\ell_1} \to r_{\ell_2}$ ($\ell_1 < \ell_2$) linked by an in-episode `value_flow` or `FEEDS` edge (`517` `graphsyn` / `233` `looptool_23k` eval episodes).
   Evaluate TAG `Q4`'s predicted execution stages (`in_deg = 0` vs. `out_edges` DAG topological order; excluding `CO_OCCURS` from `in_deg`) via **Parallel-Pair Precision / Recall / F1** and **Sequential-Order Precision**, compared against FDR's trivial baselines (`all-parallel` and `all-sequential`).
5. **`High-Failure Avoidance` (Problem 3):**
   Verified valid by [eval_hygiene_audit.md](../audits/eval_hygiene_audit.md) (`3.29x`–`4.25x` excess `error_rate` variance; `29` competing pairs in `graphsyn` and `586` in `looptool_23k` differing by $\ge 20\text{pp}$). Evaluated on episodes involving tools from those contrasting clusters:
   - Mean empirical train `error_rate` of retrieved tools in $C_k$.
   - **Healthy-Alternative Win Rate:** fraction of contrasting episodes where the low-error tool (`err <= 0.10`) ranks above the high-error counterpart (`err >= 0.30`).
6. **Systems Metrics:**
   - **Prompt Schema Tokens:** Exact `tiktoken` token count of serialized `<tools>` JSONL schemas in $C_k$ vs. full catalog (`14,730` / `21,468` tools).
   - **Warm Query Latency (`P50` / `P95` ms):** Measured inside a warm persistent `relate serve --http` session via `httpx.Client` across $\ge 500$ queries (reporting `Q1-vec + Q2–Q4` hot-path latency and `Q1-hybrid` fulltext latency separately from query-embedding inference time).
