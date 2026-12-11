# Pre-Build Audit Report: 9 Open Documentation & Assumption Issues

**Version:** `1.0`  
**AGY CLI Session ID:** `1748f71c-a245-48e6-9d47-ff1b7ef480e9`

## Changelog
- `1.0` — Initial pre-build audit resolving 4 documentation bugs/contradictions (`Q1` `FDR-Flat` leakage/`null` filtering, `Q5` zero-trace collapse on `graphsyn.jsonl`, `4,385 > 4,247` parallel episode count contradiction, and residual `to_arrow()`/`embedded` Python claims) and empirically auditing 5 untested assumptions (Relate `14.7k`/`21.5k` latency & `UNWIND`/`FLOAT32` optimization, embedding model & ML runtime, `required: true` parameter prevalence, train-to-eval graph coverage ceiling, and Phase 5 MCP/code-mode prototype scope).

---

## Summary of Findings & Decisions

All empirical checks were executed deterministically against `graphsyn.jsonl` (`78,444` samples, `14,730` unique tools) and `looptool_23k_messages.jsonl` (`23,040` samples, `21,468` unique tools) under the strict 80/20 split (`row_idx % 5 != 0` train vs. `row_idx % 5 == 0` eval), and against `Relate v1.5.0` via HTTP Query API v2 (`scripts/audit_pre_build_data.py`, `scripts/bench_relate_scale.py`, `scripts/profile_relate_queries.py`; raw JSON artifacts in `audits/pre_build_data_audit.json` and `audits/relate_scale_benchmark.json`).

---

## Part A — 4 Documentation Bugs & Contradictions

### 1. `FDR-Flat` Trace-Metadata Leakage, `null` `error_rate`, `tool_ft` Parity & Fulltext Sanitization
- **Empirical Verification (`Relate v1.5.0` `:memory:`):**
  - `WHERE t.error_rate <= 0.5` silently dropped node `t1` (`error_rate: null`), returning only `t2`; `WHERE coalesce(t.error_rate, 0.0) <= 0.5` returned both.
  - `Q1` in [tag_queries.md](../docs/tag_queries.md) also multiplied scores by `(1.0 - 0.5 * coalesce(t.error_rate, 0.0))`, leaking trace-mined `error_rate` into both `FDR-Flat` and `Schema-Only TAG`.
  - `CALL db.index.fulltext.queryNodes('tool_ft', ...)` threw `syntax error` on raw prompt punctuation (`(`, `)`, `[`, `]`, `:`) or empty strings `""`, defaulted to unbounded result rows without `{limit: $k_ft}`, and indexed `[t.name, t.description, t.category]` without parameter names/descriptions (diverging from [eval_protocol.md](../docs/eval_protocol.md) §3).
- **Resolution:**
  - Precompute `t.search_text` (`name + description + category + param names/descriptions`) and index `CREATE FULLTEXT INDEX tool_ft FOR (t:Tool) ON EACH [t.search_text]` (which also halved fulltext query latency vs. 3-property indexing).
  - Split `Q1` into `Q1a` (zero-trace `FDR-Flat` & `Schema-Only TAG` with `Q1a-vec` and sanitized `{limit: $k_ft}` `Q1a-hybrid` modes), `Q1b` (null-safe `coalesce(t.error_rate, 0.0)` reliability-aware `Trace-Enriched TAG`), and `Q1c` (`FDR-Trace` over `tool_trace_ft` + `log(1 + call_count)`).

### 2. `Schema-Only TAG` (`Q5`) & `IN_DOMAIN` Coverage Collapse on `graphsyn.jsonl`
- **Empirical Measurements (`audits/pre_build_data_audit.json`):**

| Schema-Only Signal | `graphsyn.jsonl` (`14,730` tools / `4,971` eval multi) | `looptool_23k_messages.jsonl` (`21,468` tools / `4,247` eval multi) |
|---|---:|---:|
| Declared `outputSchema` | `0` (`0.0%`) | `0` (`0.0%`) |
| Tools with `category` (with `>=1` peer) | `0` (`0`) | `12,575` (`11,196`) |
| Tools with `_for_` / `.` / `/` prefix (with `>=1` peer) | `1,721` (`816`) | `12,997` (`11,272`) |
| Eval multi-tool episodes with `same_category` pair | `0` (`0.0%`) | `2,563` (`60.3%`) |
| Eval multi-tool episodes with `same_prefix` pair | `24` (`0.48%`) | `2,506` (`59.0%`) |
| Eval episodes sharing non-generic `Param` (`df <= 50` / all) | `774` (`15.6%`) / `1,304` (`26.2%`) | `537` (`12.6%`) / `1,292` (`30.4%`) |
| Eval episodes with `Param` leaf in peer text | `1,046` (`21.0%`) | `447` (`10.5%`) |
| Union of any schema signal above | `1,769` (`35.6%`) | `2,714` (`63.9%`) |

- **Root Bug Found:** Because `outputSchema` is `0%` in both datasets, `Q5`'s `(peer)-[:EMITS]->(:OutputKey)-[:FEEDS_PARAM {match_kind: 'schema_match'}]->(req)` yielded **0** matches under a true zero-trace regime.
- **Resolution:** Added linear-size `(:ParamKey {id, leaf_key, df, is_generic})` hubs (`(:Param)-[:HAS_KEY]->(:ParamKey)`) and `(:Tool)-[:MENTIONS_PARAM_KEY]->(:ParamKey)` edges for non-generic keys (`df <= 50`), and rewrote `Q5` via `CALL (seed) { ... UNION ALL ... }` combining `IN_DOMAIN`, `MENTIONS_PARAM_KEY`, `ParamKey` sharing (`df <= 50`), and optional `outputSchema` `FEEDS_PARAM`, reranked by `vector.similarity.cosine(peer.embedding, $query_vec)` (`4.64 ms` P50 / `5.07 ms` P95 at `21,468` tools).

### 3. Arithmetic Contradiction in Parallel vs. Multi-Tool Episode Counts (`4,385 > 4,247`)
- **Empirical Reproduction (`eval` split `row_idx % 5 == 0`):**

| Eval Episode Slice | `graphsyn.jsonl` | `looptool_23k_messages.jsonl` | Notes |
|---|---:|---:|---|
| Episodes with `>= 1` tool call | `23,275` | `15,431` | Full eval episode count |
| Episodes with `>= 2` total calls | `6,863` | `4,853` | Includes same-tool repeats |
| **Multi-tool (`\|G_t\| >= 2` distinct tools)** | **`4,971`** | **`4,247`** | Primary multi-tool eval set |
| Multi-hop (`L >= 2` & `\|G_t\| >= 2` distinct) | `2,300` | `546` | (`3,164` / `702` if `L >= 2` any calls) |
| Any parallel round (`>= 1` round with `>= 2` calls) | `4,309` | `4,385` | Includes same-tool repeats (`\|G_t\| == 1`) |
| ↳ Same-tool repeat-parallel only (`\|G_t\| == 1`) | `1,091` | `467` | e.g., `get_weather("NYC")` + `get_weather("LA")` |
| ↳ Multi-tool with parallel round (`\|G_t\| >= 2`) | `3,218` | `3,918` | `3,218 + 1,091 = 4,309`; `3,918 + 467 = 4,385` |
| **Distinct-pair parallel (`\|P_gold_t\| >= 1`, `a != b`)** | **`3,003`** | **`3,852`** | Exact `Parallel-Batch Accuracy` denominator |

- **Resolution:** Reconciled [eval_hygiene_audit.md](./eval_hygiene_audit.md), [eval_protocol.md](../docs/eval_protocol.md), and [plan.md](../plan.md) to explicitly separate total parallel-round episodes (`4,309` / `4,385`) from same-tool repeats (`1,091` / `467`) and report `3,003` / `3,852` as the distinct-pair `Parallel-Batch Accuracy` evaluation cohort.

### 4. Residual `to_arrow()` / `relate-python` / `embedded` Claims
- **Verification:** `plan.md` (`v1.04`) had already replaced `to_arrow()` in Section 4 row 5 with `Built-in Ontology`, but residual `embedded` / `relate-python` phrasing remained in `plan.md` line 177, `docs/eval_protocol.md` line 79, `plan.md` Section 4 intro, and present-tense problem statements in `Tasks/task-4/task-4.md`.
- **Resolution:** Standardized all active specs on `Relate v1.5.0` via `relate serve --http` (`httpx` persistent client), `--mcp`, and `.rl`/directory stores.

---

## Part B — 5 Untested Assumptions Audited Empirically

### 5. Relate $O(N)$ Vector-Scan Latency & Query-Plan Optimization at `14.7k`–`21.5k` Scale
- **Empirical Measurements (`scripts/bench_relate_scale.py`, `scripts/profile_relate_queries.py`, 384-dim vectors):**

| Configuration / Query | `14,730` (`LIST<FLOAT>`) P50 / P95 | `14,730` (`vector(..., FLOAT32)`) P50 / P95 | `21,468` (`vector(..., FLOAT32)`) P50 / P95 |
|---|---:|---:|---:|
| Serve `.rl` RSS / File Size | `587.8 MB` / `34.77 MB` | `388.2 MB` / `85.39 MB` | `562.2 MB` / `124.34 MB` |
| `Q1_vec_k20` (`db.index.vector.queryNodes`) | `24.92 / 27.24 ms` | **`7.53 / 8.07 ms`** | **`10.54 / 11.84 ms`** |
| `tool_ft` standalone (`3-prop` / `1-prop`) | `—` | `68.61 ms` / `32.61 ms` | `~100 ms` / `~48 ms` |
| `Q2` old (`WHERE id IN $ids` + `*1..2`) | `144.35 / 151.21 ms` | `143.83 / 150.17 ms` | `161.06 / 168.24 ms` |
| **`Q2` fixed (`UNWIND` + explicit 1–2 hop)** | `—` | **`1.67 ms` P50** | **`1.68 / 2.05 ms`** |
| `Q3` old (`WHERE cand.id IN $sel_ids`) | `15.71 / 17.20 ms` | `15.86 / 16.94 ms` | `21.88 / 23.84 ms` |
| **`Q3` fixed (`UNWIND $sel_ids`)** | `—` | **`1.52 ms` P50** | **`1.79 / 2.08 ms`** |
| **`Q4` (`UNWIND` + `COUNT {}`)** | `1.95 / 2.63 ms` | `1.92 / 2.69 ms` | **`1.87 / 2.61 ms`** |
| **`Q5` (`CALL (seed) { UNION ALL }` vs naive)** | `—` | `—` | **`4.64 / 5.07 ms`** *(vs `33.05 / 35.19 ms`)* |

- **Key Findings:**
  1. Using native `vector(r.embedding, 384, FLOAT32)` instead of `LIST<FLOAT>` cuts `Q1` vector scan latency by **3.4x** (`27.24 ms -> 8.07 ms` P95 at `14.7k`) and server RSS by `200 MB`.
  2. Rewriting `Q2`, `Q3`, `Q4`, and `Q5` to use `UNWIND` unique-index seeks, explicit 1-hop/2-hop branches (avoiding `*1..2`), and `CALL (seed) { UNION ALL }` cuts graph traversal latency by **12x–80x** (`1.68–4.64 ms` P50 at `21,468` tools!).
  3. **Hot-path TAG (`Q1a/b-vec + Q2 + Q3 + Q4`) meets `<20 ms` P95** even at `21,468` tools (`~15–19 ms`), whereas `db.index.fulltext.queryNodes` (`32.6 ms` single-prop at `14.7k`) adds `~33–50 ms` when lexical hybrid search is enabled (`~2.3 min` vs. `~8 min` total eval runtime per baseline over `9,218` episodes). Both modes are specified cleanly.

### 6. Embedding Model & Python ML Runtime Audit
- **Environment State:**
  - Hardware: NVIDIA RTX 4070 Laptop GPU (`8 GB` VRAM), `28` logical CPUs, **`9.7 GiB` system RAM** (`4.0 GiB` swap).
  - System `python3` (`3.12.3`) lacks `numpy`, `torch`, `sentence_transformers`, `onnxruntime`, `pyarrow`.
  - `/home/pranay/.local/bin/llama-server` is a broken symlink (`/home/pranay/llama.cpp` absent; no `.gguf` files on disk).
  - `uv` (`/home/pranay/.local/bin/uv`) is present with cached wheels for `numpy`, `onnxruntime`, `pyarrow`, `pandas`, `mcp`, `httpx`, `tiktoken`, `tokenizers`.
  - `~/.cache/huggingface/hub/` already caches three complete `.safetensors` models: `BAAI/bge-small-en-v1.5` (`384`-dim), `sentence-transformers/all-MiniLM-L6-v2` (`384`-dim), and `nomic-ai/nomic-embed-text-v1.5` (`768`-dim).
- **Decision:** Pin **`BAAI/bge-small-en-v1.5` (`384`-dim, `FLOAT32`)** (cached locally, strong retrieval quality, keeps Relate scan under `<12 ms` P95). Queries use BGE's `"Represent this sentence for searching relevant passages: "` prefix; passages use unprefixed `search_text`; `Q4` `$alt_sim_min` calibrated to `0.85` in Relate `[0, 1]` rebounded cosine space (`0.70` raw cosine) due to BGE-v1.5's `[0.6, 1.0]` similarity distribution. Precompute and cache embeddings to `.npz` in a `uv`-managed `.venv` (installing `torch` + `sentence-transformers` + cached `numpy`/`mcp` after explicit user sign-off at Phase 2 start) so `eval_tag.py` needs zero model RAM alongside `relate serve`.

### 7. Prevalence of `required: true` Parameters
- **Empirical Measurements (`audits/pre_build_data_audit.json`):**
  - `graphsyn.jsonl`: `11,933 / 12,374` (`96.4%`) param-bearing tools (`81.0%` of `14,730`) have non-empty `"required"`; `18,875 / 29,512` (`63.96%`) params are `required: true`; `1,301 / 1,969` (`66.1%`) train `FEEDS_PARAM` edges target `required` params. Eval `D_t` covers **`395`** episodes (`482` pairs) on required params (`522` episodes / `693` pairs including optional).
  - `looptool_23k_messages.jsonl`: `16,044 / 16,766` (`95.7%`) param-bearing tools (`74.7%` of `21,468`) have non-empty `"required"`; `24,357 / 42,083` (`57.88%`) params are `required: true`; `843 / 952` (`88.5%`) train `FEEDS_PARAM` edges target `required` params. Eval `D_t` covers **`218`** episodes (`268` pairs) on required params (`234` episodes / `300` pairs including optional).
- **Decision:** Keep `Q3` focused on `required: true` and report `Producer Coverage (Required Params)` alongside `Producer Coverage (All Params)`.

### 8. Actual `FEEDS` / `FOLLOWED_BY` / `CO_OCCURS` Coverage Ceiling on Eval Episodes
- **Empirical Measurements (`audits/pre_build_data_audit.json` + `CO_OCCURS` check):**

| Eval Cohort & Train Graph Edge | `graphsyn.jsonl` | `looptool_23k_messages.jsonl` |
|---|---:|---:|
| **Multi-Hop (`L >= 2`) Eval Episodes** | **`2,300`** (`2,257` seen `>=1`) | **`546`** (`523` seen `>=1`) |
| ↳ `FEEDS` (`value_flow` any / `>=0.35`) | `482` (`21.0%`) / `415` (`18.0%`) | `201` (`36.8%`) / `182` (`33.3%`) |
| ↳ Within-episode `FOLLOWED_BY` (`any` / `>=0.10`) | `1,744` (`75.8%`) / `1,715` (`74.6%`) | `456` (`83.5%`) / `443` (`81.1%`) |
| ↳ **Union `FEEDS \| FOLLOWED_BY` (within-ep)** | **`1,762` (`76.6%`)** / `1,734` (`75.4%`) | **`456` (`83.5%`)** / `450` (`82.4%`) |
| **All Multi-Tool (`\|G_t\| >= 2`) Eval Episodes** | **`4,971`** (`4,845` seen `>=1`) | **`4,247`** (`3,933` seen `>=1`) |
| ↳ Single-round parallel (`L = 1`) share | `2,671` (`53.7%`) | `3,701` (`87.1%`) |
| ↳ Union `FEEDS \| FOLLOWED_BY` (within-ep) | `2,302` (`46.3%`) | **`500` (`11.8%`)** |
| ↳ **With within-episode `CO_OCCURS`** | **`3,964` (`79.7%`)** | **`3,446` (`81.1%`)** |

- **Two Critical Ingestion & Query Fixes:**
  1. Mining `FOLLOWED_BY` across user-turn boundaries inflates edges in `looptool_23k` from `1,319` to `31,309` (`24x` cross-topic noise). `FOLLOWED_BY` and `CO_OCCURS` **must** be mined strictly within user-turn episodes.
  2. In `28.9%` (`665/2,300` `graphsyn`) and `31.1%` (`170/546` `looptool_23k`) of multi-hop episodes, prompts match the *first* tool better than later tools. `Q2` now expands **bidirectionally** (`FEEDS|FOLLOWED_BY` upstream 1–2 hops + downstream 1 hop + `CO_OCCURS` 1 hop, while `Q4` keeps `in_deg` / DAG edges strictly on directed `FEEDS` / `FOLLOWED_BY`).

### 9. Phase 5 Reference Prototype (MCP Planner & Code-Mode DAG Compiler)
- **Gap Identified:** [idea_proposal.md](../idea_proposal.md) specifies code-mode composition, an `.rl` registry alongside an MCP server, and three consumers (agent, tool author, executor), whereas `plan.md` stopped at Phase 4 offline eval and `relate serve --mcp` exposes only raw Cypher tools.
- **Resolution:** Added **Phase 5 (`tag_mcp_server.py`)** to `plan.md` (gated on Phase 4) wrapping `relate serve --http` with `plan_tools`, `compile_codemode_skeleton` (deterministic parallel/sequential stages + `FEEDS_PARAM` bindings), and `audit_tool_graph` (`Q6`), plus expanded `Q6` in `docs/tag_queries.md` to cover uncalled/dead-end tools and hot subgraphs.
