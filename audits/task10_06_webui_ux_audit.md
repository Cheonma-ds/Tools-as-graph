# Sub-Task 10.6: Local Web UI, Visual Narrative & Judge-UX Teardown ("Why It's Confusing + Redesign Blueprint")

**Version:** `1.0`  
**AGY CLI Session ID:** `d1705556-0ef4-4f1c-8264-6939363abbcb`

## Changelog
- `1.0` — Created Sub-Task 10.6 Web UI UX teardown (6-dimension diagnosis backed by file/line evidence and live port-8089 API inspection) and concrete redesign blueprint directly buildable on current `main`.

---

## Executive Verdict: Why It's Confusing Today — and the Single Shift That Fixes It

`scripts/tag_demo_app.py` (`1,744` lines) was built like an **internal evaluation debugger**, not a **product demo for [idea_proposal.md](../idea_proposal.md)**.

When a user or Neo4j hackathon judge opens `http://127.0.0.1:8080`, the first screen shows **30 stacked tool cards** and **~120 tiny status pills** arranged in three equal-width text columns (`FDR-Flat (Q1a)`, `FDR-Trace (Q1c)`, `TAG (Q1b + Q2–Q4)`), while the actual Relate dependency graph—the single visual that makes TAG's thesis obvious—is **pushed ~1,800px below the fold** (`scripts/tag_demo_app.py:783-833`). When you finally scroll down to it, the SVG graph draws `FOLLOWED_BY` edges directly on top of `FEEDS` edges pixel-for-pixel, hides every dataflow key (`user.pk -> pk`, `hotel_id -> hotel_id`) inside `<title>` hover tooltips on `1.8px` lines, truncates long `looptool_23k` names at `24` characters so distinct tools look identical, and mixes 2–4 real chain tools with 6–8 unrelated distractors.

**The single shift that fixes everything:** Flip Tab 1 from a **Text-List Debugger** into a **Graph-First Story Workbench**:
1. **Put the Interactive Relate Graph front and center above the fold** (`62%` width), focused by default on the **connected dependency chain** (with a 1-click toggle to `Show All Top-10`), using **separate curved edge lanes** so `FEEDS` never collides with `FOLLOWED_BY` and rendering **dataflow keys directly on the graph** (`user.pk → pk`).
2. **Replace the 30-card wall with a `38%` "What Flat Search Missed → How Relate Found It" diff panel**, keeping the full 3-column Top-10 list behind an optional expandable drawer for deep inspection.
3. **Wire Tab 2 (Code-Mode Executor) to the focused chain** using the already-working `POST /api/codemode` list-of-IDs endpoint (verified live at **`9.95 ms`** on `main`) instead of emitting 350-character `asyncio.gather` lines that call Indonesian earthquake tools during an NYC air-quality query.
4. **Add an honest `N=300` Eval Scorecard tab** and convert Tab 4 into a persistent **Live Relate Glass-Box Drawer** accessible from any screen.

---

## Part 1 (`10.6.1`): Brutally Honest 6-Dimension UX Diagnosis

Every finding below is backed by exact line ranges in [scripts/tag_demo_app.py](../scripts/tag_demo_app.py), [DESIGN.md](../DESIGN.md), [audits/task10_02_results_and_eval_audit.md](./task10_02_results_and_eval_audit.md), and live read-only HTTP probes run against `.venv/bin/python scripts/tag_demo_app.py --port 8089`.

### 1.1 — 15-Second Comprehension Test (What a First-Time Visitor Sees)

If you land on `/` knowing nothing about `Q1a`, `Q1c`, or `graphsyn`, **you cannot tell what problem TAG solves within 15 seconds**:
- **Zero plain-English thesis above the fold:** Lines `710-711` display `"Tools as Graphs (TAG)"` and `"Typed dataflow & trace-mined tool graphs running live on Relate v1.6.0"`, followed immediately by telemetry (`Relate v1.6.0 · 399.3 MB RSS · Ontology 1.2.0`, `Embedding: cached preset` at `720-721, 1014-1021`), four jargon tabs (`3. Graph Health Audit (Q6)` at `728`), query controls (`Seed Search Mode: hybrid / vec`, `Top-K: k = 10` at `740-753`), a two-column diagnostic box (`766-775`), four KPI cards (`1083-1104`), and three dense columns of ranked tools (`783-818`). On a `1080p` laptop/monitor, those headers + controls + KPIs + 30 cards consume **`~520px`** before the first tool card and **`~1,800px`** before the graph SVG (`820-833`).
- **Jargon & raw-identifier inventory:**

| Location (`tag_demo_app.py`) | What Renders on Screen Today | Why It Confuses a Human or Judge |
|---|---|---|
| `717-718` | `graphsyn (14.7k)` / `looptool_23k (21.5k)` | Internal JSONL filenames, not human domains (*Multi-Domain APIs* vs. *21.5k RapidAPI Endpoints*). |
| `728` | `3. Graph Health Audit (Q6)` | `Q6` means nothing outside `docs/tag_queries.md`. |
| `740-745` | `Seed Search Mode: hybrid / vec` | Exposes retrieval internals as top-bar controls; sounds like a search tuning knob rather than an agent planner. |
| `787, 799, 811` | `FDR-Flat (Q1a)` / `FDR-Trace (Q1c)` / `TAG (Q1b + Q2–Q4)` | Five unexplained acronyms (`FDR`, `Q1a`, `Q1c`, `Q1b`, `Q2–Q4`) in the three primary column headers. |
| `1020` | `Embedding: cached preset` | Tells a live-demo judge *"this looks pre-recorded / cached"* even though Relate is running live queries underneath! (`mode` refers only to the 384-dim query vector lookup, not the Relate graph query.) |
| `1159, 1174` | Raw enum pills: `q2_bridge`, `q3_producer`, `q4_dup_swap`, `+vs FDR` | Internal Python enum strings dumped verbatim onto badges. |
| `824, 844, 858, 870, 886, 887, 898, 909, 933, 944` | **Literal backticks rendered in HTML** (10 places!), e.g., `` (`Batch 0` → `Batch 1+`) ``, `` (`error_rate >= 0.30`) ``, `` (`count >= 3`) `` | Raw Markdown backticks inside `HTML_TEMPLATE` strings render literally as `` `Batch 0` `` on screen—immediately looking unfinished. |
| `1161` | `swapped latest_earthquake_for_indonesia_latest_weather_and_earthquake` | 64-character tool slug crammed inside a `11px` rounded pill. |

- **Three misleading KPI numbers observed live on port `8089`:**
  1. **Cold first-frame latency spike (`10.6x` slower than warm):** `RelateStorePool.prewarm()` spawns `relate serve` processes at startup, but never executes a warmup query. Live probes on `graphsyn-bridge-football` showed **first-request `tag_relate_hot_ms = 277.04–291.65 ms`** (`Q1b = 230.32 ms`) and **`381.85 ms`** on `looptool-bridge-instagram`, whereas the **second request dropped to `26.05 ms`** (`Q1b = 15.97 ms, Q2 = 3.72 ms, Q3 = 2.81 ms, Q4 = 3.55 ms`). Any judge opening the page for the first time sees `292 ms` on frame 1!
  2. **Confusing `Q3` gap counter (`1102`):** Displays `Q3 required-param gaps inspected: 10` (or `14` on hotels, `15` on airvisual). In `/api/plan`, `q3_gaps` includes every top-level required param whose `candidate_producers` is empty (`slug`, `locale`, `username`—inputs the *user* supplies, not missing upstream tools). Showing `14 gaps inspected` makes it look like 14 errors occurred.
  3. **Counter-intuitive single-turn token KPI (`1090-1093, 1106-1108`):** On `graphsyn-bridge-football`, the three column pills read `FDR-Flat: 690 tok`, `FDR-Trace: 628 tok`, `TAG: 752 tok`. Because TAG returns 10 schemas just like the baselines, TAG's single-turn token count is often *higher* (`752` vs. `628`–`690`), while the KPI subtitle buries the real win (`0.062%` of `1,213,908` catalog tokens) and never mentions Regime 2 multi-turn savings (`1,053` vs. `3,035` cumulative tokens on `graphsyn L>=2`).

---

### 1.2 — Visual Hierarchy & Aesthetic Review (`DESIGN.md` vs. Rendered Reality)

[DESIGN.md](../DESIGN.md) defines a tasteful **Nordic Plum** palette (`#14151A` charcoal ground, `#ECECF1` text, `#D8B4FE` plum, `#6EE7B7` mint, `#7DD3FC` sky, `#FDA4AF` rose) and clean type pairings. However, the rendered implementation breaks visual hierarchy in four concrete ways:

1. **Severe color-meaning collisions across the UI:**
   - **Mint (`#6EE7B7`)** means **7 unrelated things**: Relate online pill (`204`), gold ground-truth card border & `gold` badge (`464, 533`), `q4_dup_swap` reliability swap badge (`532`), `FEEDS` dataflow edge (`827, 1228`), `parallel` execution badge (`1287`), `Output Key` table text (`1312`), and Cypher trace latency (`1434`).
   - **Plum (`#D8B4FE`)** means **6 unrelated things**: active navigation/dataset buttons (`179, 233, 294`), `Embedding` status pill (`206, 1021`), `q3_producer` badge (`531`), `CO_OCCURS` edge (`829, 1230`), `Input Param` table text (`1314`), and—most confusingly—**SVG `q2_bridge` node borders (`1213`) use Plum while card `q2_bridge` badges (`530`) use Sky Blue!**
   - **Sky Blue (`#7DD3FC`)** is misnamed `--warning` in CSS (`70`, inherited from `DESIGN.md:26`), even though it is used for `q2_bridge` (`530`), `FOLLOWED_BY` (`828, 1229`), `sequential` (`1287`), `Uncalled Tools` (`1351`), and `fallback` embedding mode (`1021`)—none of which are warnings, while real warnings (`err >= 30%`, `Why Flat Search Fails`) use Rose (`#FDA4AF`).
2. **Card-inside-card fatigue & compressed whitespace:** Inside Tab 1 (`783-818`), 3 columns × 10 rows create **30 bordered sub-cards** inside 3 bordered column cards inside the viewport, each carrying 3–5 pill badges (`#rank`, `Stage X`, `provenance`, `gold`, `+vs FDR`, `err %`, `schema_tokens`). Every row looks equally heavy, so the eye has no focal anchor. Meanwhile, `DESIGN.md:123` calls for `section: 40px` and `gutter-lg: 24px`, but `tag_demo_app.py` squeezes panels to `16px–18px` (`113, 214, 243, 362, 398`).
3. **Broken UI promises & rough edges:**
   - Tab 2 subtitle (`858`) promises *"Verified OutputKey -> Param bindings & **unresolved required inputs**"*, yet `renderCodemode` (`1301-1336`) **never renders `cm.unresolved_gaps`** (live `/api/codemode` returns those exact gaps, e.g., `slug`, `domain`, `locale`, `ig`, `response_type`, and silently drops them in the UI).
   - Tab 3's `Q6 Query Latency` KPI (`1361`) computes `bottlenecks_ms + hot_chains_ms` and drops `uncalled_ms` and `summary_ms`. Live on `looptool_23k`, `/api/audit` ran 4 Q6 queries totaling **`134.65 ms`** (`10.72 + 46.02 + 49.20 + 28.71`), but the UI displays **`59.9 ms`**!
   - `alert("Query failed: ...")` (`1509`) uses a blocking browser dialog instead of an inline banner.
   - Google Fonts (`45-47`) relies on external `fonts.googleapis.com` CDN; offline/air-gapped judges fall back to system fonts (`ui-sans-serif`, `ui-monospace`).

---

### 1.3 — Graph Visualization Audit (`renderGraphSvg`, lines `1186-1277`)

The SVG graph is supposed to be the centerpiece of *Tools as Graphs*, yet `renderGraphSvg` has **six concrete visual/functional defects** verified against live `/api/plan` payloads:

1. **Pixel-for-pixel edge occlusion (`1234-1260`):** When both a `FEEDS` edge and a `FOLLOWED_BY` edge connect the same `(src, dst)` pair across stages (`1245-1249`), both compute the exact same cubic Bezier (`x1 = a.x + nodeW`, `x2 = b.x - 4`, `mx = (x1 + x2) / 2`). Because `FOLLOWED_BY` renders after `FEEDS` in `graphsyn-bridge-football` (`Get Sport Categories` → `Get Football Tournaments by Category`) and `looptool-bridge-instagram` (`profile_by_url` → `activity`), **the blue `FOLLOWED_BY` line draws completely over the green `FEEDS` line, hiding the typed dataflow arrow!**
2. **Severe 24-char truncation collisions on `looptool_23k` (`1215`):** `nodeW = 224` (`1194`) slices names at `24` characters (`t.name.slice(0, 24) + "…"`). In live `/api/plan` on `looptool-rel-airvisual`, rank `#4` (`realtorschoollist_for_realtor_data_api_for_real_estate`) and rank `#6` (`realtorschoollist_for_realtor_api_for_real_estate_data`) **render with the exact same label (`realtorschoollist_for_re…`)**, and `search_username_for_instagram_bulk_profile_scrapper` truncates to `search_username_for_inst…` (hiding `_bulk_profile_scrapper`).
3. **Spaghetti clutter from plotting all 10 candidates & every edge type:**
   - `graphsyn-bridge-football` puts **8 nodes in Stage 0** and **2 in Stage 1**, with **`11` edges (`5` same-stage, `2` backward)**—including unrelated tools like `MMA Search API` and `E-Sports Category Schedules`.
   - `graphsyn-dag-hotels` plots **`25` edges (`7 FEEDS`, `7 FOLLOWED_BY`, `11 CO_OCCURS`, `4` same-stage, `5` backward)** across 10 nodes.
   - `looptool-bridge-instagram` plots **`13` edges (`6` same-stage, `3` backward)** and draws a low-confidence `schema_match` edge (`weight: 0.35, count: 0`, `get_feed_data_for_instagram_fast` → `get_following_by_username_for_instagram_profile`) with the **exact same solid `1.8px` green stroke** as a `value_flow` `0.78` (`count: 17`) edge.
4. **Tight gap collisions (`1193-1194, 1242-1244`):** `colW = 290` and `nodeW = 224` leave only `66px` between columns, while same-stage arcs push `curveX = a.x + nodeW + 34 + (idx % 3) * 14` (`34–62px` right) into that same `66px` corridor—crashing into cross-stage arrows. Backward edges (`1250-1255`) slice horizontally across Stage 0 cards.
5. **Invisible dataflow contract (`1256-1259`):** The whole thesis of `idea_proposal.md` (`user.pk → pk`, `hotel_id → hotel_id`, `[].id → id`) is trapped inside `<title>` hover tooltips on `1.8px`-wide SVG `<path>` elements. In a screenshot or Devpost video, **zero edge labels are visible**.
6. **Zero interactivity & wasted horizontal canvas (`1200`):** `svgW = Math.max(720, stages.length * colW + padX * 2)` renders a `720px`-wide graph inside a `1,312px`-wide container—leaving **`~590px` of dead black space** on the right. There is no click-to-inspect, no hover neighbor highlighting, and no edge-type filter (`FEEDS` vs `FOLLOWED_BY` vs `CO_OCCURS`).

---

### 1.4 — Side-by-Side Proof Audit

Does Tab 1 immediately scream *"Flat search missed Tool X; Relate's graph found Tool X via Edge Y in 26 ms"*? **No—it whispers it inside 30 competing cards:**
- **Buried gold recoveries:** On `looptool-bridge-instagram`, `FDR-Flat` gets **`0/3`** gold tools and `TAG` gets **`3/3`**. Yet inside `#tag-list`, the 3 gold tools sit at ranks **`#5`**, **`#7`**, and **`#9`** below 4 non-gold distractors (`#1 user_information_metadata...`, `#2 profile_by_url...`, `#3 activity...`, `#4 get_following...`)! Visually, 70% of the TAG column looks like non-gold noise.
- **No per-tool causal explanation:** A TAG card shows a bare `q2_bridge` or `q3_producer` pill (`1174`), never *"Recovered because `search_username` emits `user.pk` → required param `pk`"*—even though `/api/plan` already returns `graph_edges` with `from_key`, `to_param`, `count`, and `weight`!
- **2:1 screen real estate given to baselines:** `FDR-Flat` and `FDR-Trace` occupy `66%` of the comparison grid (`783-818`), duplicating 20 cards of failure when a compact **Missed Gold / Hit Summary** + expandable list communicates the gap in 1/4 the space.
- **No aggregate benchmark proof anywhere in the app:** A skeptical judge seeing a single curated preset cannot tell if `3/3` vs `0/3` is a cherry-picked anecdote or a systematic `N=300` win (`+11.0` to `+22.7 pp` across held-out episodes), because `tag_demo_app.py` contains **zero benchmark scorecard**.

---

### 1.5 — Consumer Flow Audit (Agent / Executor / Tool Author vs. `idea_proposal.md:17`)

[idea_proposal.md](../idea_proposal.md#L17) promises one Relate graph serving three consumers: **Agent** (selection), **Executor** (Code-Mode plan validation & compilation), and **Tool Author** (uncalled/broken tool audit).

| Tab (`tag_demo_app.py`) | Consumer | What Works on `main` | What's Broken in the Current UI |
|---|---|---|---|
| **Tab 1** (`780-834`) | **Agent** | Live `Q1b+Q2+Q3+Q4` vs `Q1a` & `Q1c` comparison works end-to-end. | **Double-compute bug (`1482-1504`):** `runAllPlan()` calls `/api/plan` AND `/api/codemode` with the *same query string*, forcing Relate to re-run `Q1a/b/c+Q2+Q3+Q4` twice (`14–16` Cypher steps in `/api/codemode`)! Also buries the SVG graph and never groups by "Rescued vs. Missed". |
| **Tab 2** (`837-877`) | **Executor** | Live probe proved passing `query_or_tool_ids: [focused_ids]` to existing `POST /api/codemode` already works on `main` in **`9.95 ms`** (`hotels`) and generates a clean 20-line 2-stage Python pipeline! | Because `runAllPlan()` passes the query string instead of focused IDs, Tab 2 compiles **all `k=10` noisy tools** (`looptool-rel-airvisual` emits an NYC air-quality script calling `weather_in_indonesia...` and `realtorschoollist...`, with 350-char `asyncio.gather` lines!). Also **never renders `unresolved_gaps`** (`858` vs `1301`), has no DAG↔code hover linking, and emits `res_auto_suggest[""]["hotel_id"]` for `[].hotel_id` (`graphsyn-dag-hotels`). |
| **Tab 3** (`880-915`) | **Tool Author** | Live `Q6` queries surface real insights fast (`looptool_23k`: `8,491` uncalled tools, `1,067` high-error tools, `stock_get_daily_dividend_data_for_yh_finance_v2` blocking `29` downstream consumers; `graphsyn`: `Get Events -> Get Media by Event ID` `121` calls). | Jargon title `(Q6)`; no plain-English author questions (*"Which broken tools block downstream pipelines?"*); uncalled table shows raw alphabetical paths (`/1.3/add_working_days`) with no filtering; latency KPI omits 2 of 4 `Q6` queries (`59.9 ms` shown vs `134.65 ms` actual). |
| **Tab 4** (`918-950`) | **Judge Proof** | Shows parameterized Cypher statements, params, and live `db.ontology.get` metadata. | Passive separate tab (`Q1–Q4` duplicated from Tab 1 + Tab 2 double-call); displays `Q2_shortest · 0 rows` on every single scenario without explanation; dumps Ontology `1.2.0` labels/rels as flat chips instead of showing how the 5 node types connect. |

---

### 1.6 — 1–2 Minute Devpost Video Readiness (Frame-by-Frame Failure Trace)

If we screen-recorded `scripts/tag_demo_app.py` today at `1920×1080` for a 90-second Devpost video:
- **`0:00–0:15` (Opening hook):** The viewer sees `Embedding: cached preset`, `399.3 MB RSS`, `FDR-Flat (Q1a)`, `FDR-Trace (Q1c)`, `291.65 ms` cold latency, and a wall of 30 small gray boxes. **No graph is even visible on screen.** A judge asks *"Wait, is this a vector search benchmark table?"*
- **`0:15–0:35` (Scrolling for the graph):** You scroll down past 30 cards to find the SVG graph. On `graphsyn-bridge-football`, 8 nodes sit in Stage 0, `FEEDS` is hidden underneath `FOLLOWED_BY`, and the edge key `[].id -> id` is invisible unless you pause your mouse for 2 seconds over a `1.8px` line to trigger a native browser tooltip (which barely shows in compressed 1080p video).
- **`0:35–0:55` (Switching to Tab 2 Code-Mode):** You click Tab 2 to show automated Python orchestration—and the screen fills with a horizontal-scrolling `asyncio.gather(...)` line calling 8 unrelated tools (`realtorschoollist` inside an air-quality prompt, or `MMA Search API` inside a football league query).
- **`0:55–1:15` (Switching to `looptool_23k` presets):** Selecting `looptool-q3-youtube-jsearch` or `looptool-rel-airvisual` puts `[Prior active tools: ange_rates_for_other_major_currencies_...]` and `*_deprecated_for_airvisual` on screen, making the demo look like messy synthetic data.
- **`1:15–1:30` (Conclusion):** There is no `N=300` scorecard in the UI, so you have to Alt-Tab to `README.md` or a slide deck to prove TAG wins consistently—breaking video flow.

---

## Part 2 (`10.6.2`): Concrete UI Redesign Blueprint

Everything below is designed to sit **directly on top of current `main`'s live endpoints** (`/api/health`, `/api/scenarios`, `/api/plan`, `/api/codemode`, `/api/audit`) unless explicitly marked `[Optional tag_planner.py upgrade]`.

### 2.1 — Information Architecture & ASCII Wireframes

#### Global Shell & Navigation
- **Top Bar (single clean row, `~64px` height):**
  - Left: Brand mark + **"Tools as Graphs"** + 1-line subtitle: *"Relate turns flat MCP tool catalogs into typed dataflow & trace-mined execution graphs."*
  - Right: Dataset switcher (**`Multi-Domain APIs (14.7k)`** | **`RapidAPI Catalog (21.5k)`**), live **`Relate v1.6.0 · Live`** status pill (hover reveals `.rl` path, RSS, Ontology 1.2.0), and **`[>_ Live Relate Cypher]`** toggle button that opens the Glass-Box Proof Drawer from *any* tab.
- **4 Consumer-Aligned Tabs:**
  1. **`1. Agent Selection`** — Graph-first workbench: Interactive Relate dependency graph + Flat-vs-Graph diff (`Idea Consumer #1`).
  2. **`2. Code-Mode Executor`** — Focused DAG-to-Python compiler with hover-linked bindings (`Idea Consumer #2`).
  3. **`3. Tool Author Insights`** — Actionable reliability, caching, and dead-tool audit (`Idea Consumer #3`).
  4. **`4. Eval Scorecard (N=300)`** — Verified held-out benchmark proof + honest caveats (`Judge Credibility`).

#### Tab 1 Wireframe: Graph-First Hero Workbench (`1440×900` fits above the fold!)

```text
+---------------------------------------------------------------------------------------------------+
| [TAG] Tools as Graphs — Typed dataflow & trace-mined tool graphs   [Multi-Domain 14.7k | RapidAPI 21.5k] |
|       (● Relate v1.6.0 Live)  [>_ Live Relate Cypher]                                             |
+---------------------------------------------------------------------------------------------------+
| [1. Agent Selection]   [2. Code-Mode Executor]   [3. Tool Author Insights]   [4. Eval Scorecard]  |
+---------------------------------------------------------------------------------------------------+
| Scenario: [Instagram Profile -> Posts & Followers (0/3 -> 3/3) v]   [Advanced: Hybrid / Vec] [Run]|
| Prompt:   "Can you retrieve recent posts and the follower list for the Instagram profile          |
|            'johnsmith'? I need both sets of data for analysis."                                   |
| ------------------------------------------------------------------------------------------------- |
| STORY BAR: [x Flat Search Missed 3/3]  Flat text lacks 'pk' ID bridge -> [✓ Relate Graph Found 3/3]|
+---------------------------------------------------------------------------------------------------+
| [Gold Chain: 3/3 (Flat 0/3)]  [Relate Query: 26 ms]  [Catalog Pruned: 21,468 -> 10 (0.04%)]  [2 Stages] |
+---------------------------------------------------------------------------------------------------+
|                                                              |                                    |
|  RELATE DEPENDENCY GRAPH                                     |  WHY GRAPH BEAT FLAT SEARCH        |
|  Scope: [(●) Connected Chain (4)] [All Top-10]               |  --------------------------------  |
|  Edges: [✓ Dataflow] [✓ Sequence] [○ Co-occurs]              |  ★ RESCUED BY RELATE GRAPH (2)     |
|                                                              |  + search_username (Stage 0)       |
|   STAGE 0 (Run Parallel)       STAGE 1 (After Stage 0)       |    via Missing Required Param 'pk' |
|  +-----------------------+    +-------------------------+    |    Supplies user.pk -> followers   |
|  | ★ search_username     |    | ★ followers_by_pk       |    |    [Gold] [Include in Code-Mode ✓] |
|  |   instagram_bulk...   |====|   instagram_bulk...     |    |                                    |
|  |   [Dataflow Producer] |user|   [Graph Bridge]        |    |  + followers_by_pk (Stage 1)       |
|  +-----------------------+ .pk+-------------------------+    |    via Typed Dataflow (user.pk->pk)|
|       \----(Sequence)-------->  (16 trace runs · conf 0.78)  |    Missed by Flat & Trace search   |
|                                                              |                                    |
|  +-----------------------+                                   |  ✓ ALREADY IN TOP-10 (1)           |
|  | ★ get_feed_by_username|                                   |  • get_feed_by_username (Stage 0)  |
|  |   instagram_bulk...   |  (parallel: no upstream dep)      |    Note: 75% historical error rate |
|  +-----------------------+                                   |                                    |
|                                                              |  --------------------------------  |
|  [Click node to inspect inputs/outputs] [Compile to Code ->] |  ▸ Compare Full Top-10 Lists (10)  |
+--------------------------------------------------------------+------------------------------------+
```

#### Tab 2 Wireframe: Interactive DAG-to-Code Compiler (Focused Chain by Default)

```text
+---------------------------------------------------------------------------------------------------+
| SCOPE: Compiling 3 connected chain tools (9.95 ms)  [Edit Selected Tools v]  [Reset to Chain]     |
+---------------------------------------------------------------------------------------------------+
| LEFT (45%): EXECUTION PLAN & TYPED WIRING          | RIGHT (55%): PYTHON CODE-MODE SKELETON       |
|                                                    |                              [Copy Python]   |
|  Stage 0 · Run in Parallel (asyncio.gather)        |  async def execute_pipeline(ctx, inputs):    |
|   [search_username]  [get_feed_by_username]        |    # Stage 0: parallel batch (2 calls)       |
|                                                    |    res_search, res_feed = await gather(      |
|  Stage 1 · Wait for Stage 0                        |      ctx.call_tool("search_username", {      |
|   [followers_by_pk]  <- wired from Stage 0         |        "ig": inputs["ig"],                   |
|                                                    |        "response_type": inputs["resp_type"], |
|  TYPED DATAFLOW BINDINGS (Hover highlights code)   |      }), ...                                 |
|  Producer        Output     -> Consumer    Param   |    )                                         |
|  search_username .user.pk   -> followers   .pk     |    # Stage 1: sequential step                |
|                                                    |    res_followers = await ctx.call_tool(      |
|  USER INPUTS NEEDED (from unresolved_gaps)         |      "followers_by_pk", {                  |
|  • ig (string)   • response_type (string)          |        "pk": res_search["user"]["pk"],  <--  |
|                                                    |      })                                      |
|  VS. UNORDERED FLAT LIST: Flat returns 0 stages    |    return {"stage_0": ..., "stage_1": ...}   |
+----------------------------------------------------+----------------------------------------------+
```

#### Tab 3 & Tab 4 Summary Wireframes
- **Tab 3 (`Tool Author Insights`):** Reorganizes `Q6` around 3 plain-English author questions:
  1. *"Where are unreliable tools breaking downstream pipelines?"* (High-error bottlenecks table with `error_rate`, `calls`, and `Blocked Downstream Consumers` + inline search filter).
  2. *"Which tool pairs run repeatedly and should be fused or cached?"* (Hot recurring chains with clickable `from_key -> to_param` badges).
  3. *"Which tools in my catalog are never used?"* (`Uncalled Tools` count + toggle between `Isolated Dead-Ends` vs `Schema-Linked`, with text filter).
- **Tab 4 (`Eval Scorecard (N=300)`):** Clean 2-panel layout showing the verified `N=300` regime comparison cards, full metric table (`All Full@10`, `L>=2 Full@10`, `L>=2 Bridge@10`, `ProdCov Req@10`, `Mean Err@10`, `Full@B=6000`, `FDR-Iterative`, `Warm Latency P50/P95`), and an explicit "Methodology & Honest Caveats" callout.
- **Persistent Glass-Box Drawer (`[>_ Live Relate Cypher]`):** Slides out from bottom/right on any tab showing (a) deduplicated Cypher steps from the active user action (`Q1b`, `Q2`, `Q3`, `Q4` or `codemode` or `Q6`) with latencies & row counts, (b) visual 5-node Ontology `1.2.0` mini-map (`Tool`—`FEEDS`/`FOLLOWED_BY`/`CO_OCCURS`→`Tool`, `Tool`—`ACCEPTS`→`Param`—`HAS_KEY`→`ParamKey`, `Tool`—`EMITS`→`OutputKey`, `Tool`—`IN_DOMAIN`→`Domain`), and (c) copy-pasteable `relate query` / `relate serve --mcp` CLI commands.

---

### 2.2 — Exact Plain-English Copy Rewrites & Strict Semantic Color Contract

#### Plain-English Copy Map (with Technical Hover Tooltips for Neo4j Reviewers)

| Location (`tag_demo_app.py`) | Current Label | Redesigned Plain-English Label | Technical Hover / Sub-label |
|---|---|---|---|
| `717` | `graphsyn (14.7k)` | `Multi-Domain APIs (14.7k)` | `Store: stores/graphsyn.rl · 14,730 tools` |
| `718` | `looptool_23k (21.5k)` | `RapidAPI Catalog (21.5k)` | `Store: stores/looptool_23k.rl · 21,468 tools` |
| `728` | `3. Graph Health Audit (Q6)` | `3. Tool Author Insights` | `Relate Q6 graph bottleneck, hot-chain & dead-tool audit` |
| `729` | `4. Live Relate Proof` | `4. Eval Scorecard (N=300)` + Global `[>_ Live Relate Cypher]` drawer | `Held-out N=300 evaluation & live Relate Cypher trace` |
| `740` | `Seed Search Mode` (`hybrid`/`vec`) | Move inside `[Search Options ▾]`: `Matcher: Hybrid (Text+Vector) / Vector-Only` | `Controls Q1a/Q1b/Q1c initial seed retrieval` |
| `787` | `FDR-Flat (Q1a)` | `Flat Description Search` | `Baseline FDR-Flat (Q1a): zero trace history` |
| `799` | `FDR-Trace (Q1c)` | `Flat Search + Trace Popularity` | `Baseline FDR-Trace (Q1c): description + trace text & call_count` |
| `811` | `TAG (Q1b + Q2–Q4)` | `TAG Graph Planner` | `Relate Q1b seeds + Q2 graph bridge + Q3 param producer + Q4 DAG staging` |
| `1020` | `Embedding: cached preset` | `Query Vector: BGE-v1.5 (pre-embedded) · Graph Query: Live Relate` *(or `Live Relate Fulltext+Graph` for custom text without `../.venv`)* | `Preset uses stored 384-d BAAI/bge-small-en-v1.5 query vector; all Cypher runs live on Relate v1.6.0` |
| `1102` | `Q3 required-param gaps inspected: 14` | `User inputs required: 14` *(or `Producers injected: 1`)* | `Q3 checks missing required Params via NOT EXISTS; candidate producers injected before Q4` |
| `1159` | `+vs FDR` | `+Graph Only` | `Not in Flat Description Search top-k` |
| `1174` | `seed` / `q2_bridge` / `q3_producer` / `q4_dup_swap` | `Direct Match` / `Graph Bridge` / `Missing-Input Producer` / `Reliable Swap` | `Provenance: Q1b seed / Q2 FEEDS+FOLLOWED_BY / Q3 NOT EXISTS producer / Q4 duplicate swap` |
| `1161` | `swapped <64-char name>` | `Replaced flaky alt` *(hover shows full replaced tool name & error drop)* | `Q4 duplicate-only swap (` + old error rate vs new + `)` |
| `824, 844, ...` | Literal `` `Batch 0` ``, `` `count >= 3` `` | HTML `<code>Batch 0</code>` or plain styled tags (zero raw backticks!) | — |

#### Strict Nordic Plum Semantic Color Contract (1 Color = 1 Meaning)
Fix [DESIGN.md](../DESIGN.md) token misuse by enforcing strict visual separation:
- **Mint (`#6EE7B7`):** **Typed Dataflow (`FEEDS`) & Verified Gold Hits** only (gold badges, `FEEDS` edges, `OutputKey -> Param` bindings, positive `TAG` win deltas).
- **Sky Blue (`#7DD3FC`):** **Trace Sequences (`FOLLOWED_BY`) & Parallel Execution Waves** only (`FOLLOWED_BY` edges, `Stage N` / `asyncio.gather` badges). Rename CSS `--warning` (`tag_demo_app.py:70`) to `--seq` / `--info` so Sky is never confused with a warning.
- **Plum (`#D8B4FE`):** **TAG Focus, Primary Actions & `CO_OCCURS`** only (active buttons/tabs, `Q3` producer tags, `CO_OCCURS` dashed peer edges, selected node highlight). **Fix the collision:** `q2_bridge` card badges and SVG borders must use the same color (Sky `#7DD3FC` for sequence/bridge, or Mint `#6EE7B7` for typed dataflow bridge).
- **Coral Rose (`#FDA4AF`):** **Errors, Bottlenecks & Baseline Misses** only (`error_rate >= 30%`, `Flat Search Missed`, high-error `Q6` bottlenecks).

---

### 2.3 — Interactive "Prove the Graph" Mechanics

Every interactive feature below is explicitly tagged by whether it works **today on `main`** or requires an optional backend upgrade:

1. **`[Builds on current main API]` Smart Graph Focus + Separate Edge Lanes + Visible Key Labels:**
   - **Connected Chain Default:** Filter `graph_edges` + `q4_stages` client-side to tools that participate in at least one `FEEDS`/`FOLLOWED_BY` edge (or are `is_gold` / `q3_producer` / `q2_bridge`), keeping the default graph crisp (`3–5` nodes instead of `10`). Provide a 1-click **`Scope: Connected Chain (4) | All Top-10 (10)`** toggle in the graph toolbar.
   - **Zero-Occlusion Parallel Lanes:** When `FEEDS` and `FOLLOWED_BY` connect the same `(src, dst)`, offset `FEEDS` vertically (`cy - 10`) with a solid `2.4px` Mint `#6EE7B7` arrow and `FOLLOWED_BY` (`cy + 10`) with a `1.8px` Sky `#7DD3FC` arrow (`stroke-dasharray="6 3"`). Draw `CO_OCCURS` faded (`0.35` opacity, dotted) and off by default unless toggled on. Visually distinguish `match_kind === "schema_match"` (thin dotted) from `value_flow` (solid weighted stroke).
   - **Visible Dataflow Key Pills on Canvas:** Render a rounded dark `#0E0F13` pill centered on every `FEEDS` edge showing `from_key → to_param` (e.g., `user.pk → pk`, `hotel_id → hotel_id`, `[].id → id`).
   - **Clean `looptool_23k` Node Titles:** Parse `*_for_<provider>` names in JS into **2 readable lines**—bold action title (`search_username`, `realtorschoollist`) on line 1 and muted provider subtitle (`instagram_bulk_profile_scrapper`, `realtor_data_api`) on line 2 (full string on hover)—completely eliminating the duplicate `realtorschoollist_for_re…` collision.
   - **Wide Responsive Layout:** Size SVG `viewBox` dynamically to the graph card width (`820–920px`) with `140–180px` horizontal stage gaps so edge key pills fit without crowding.
2. **`[Builds on current main API]` Live Edge-Layer Toggles (Client-Side Visual Ablation):**
   - Checkboxes directly above the SVG: `[✓] Typed Dataflow (FEEDS)` · `[✓] Trace Sequences (FOLLOWED_BY)` · `[ ] Co-occurs (CO_OCCURS)`.
   - Toggling a layer immediately hides/dims those edges and highlights which nodes lose their upstream connection—visually proving why typed `FEEDS` + `FOLLOWED_BY` edges matter.
3. **`[Builds on current main API]` 1-Click Node Inspector ("What feeds this? What can consume its output?"):**
   - Clicking any SVG node dims non-adjacent nodes/edges (`0.2` opacity), highlights all incoming (`FEEDS` / `FOLLOWED_BY`) and outgoing edges in bright stroke, and opens an inline Node Inspector card showing: (a) why Relate selected it (`seed`, `q2_bridge`, `q3_producer`, `q4_dup_swap`), (b) incoming producers (`← Tool (key → param)`), (c) outgoing consumers (`→ Tool (key → param)`), (d) historical reliability (`calls`, `error_rate`), and (e) a `[✓ Include in Code-Mode]` toggle.
4. **`[Builds on current main API]` Focused Code-Mode Compilation + Hover-Linking:**
   - Fix `runAllPlan()` (`tag_demo_app.py:1482-1504`): call **only** `POST /api/plan` on initial run. When the user switches to Tab 2 (or clicks `Compile Chain to Code ->`), call `POST /api/codemode` passing `query_or_tool_ids` as the **list of focused chain tool IDs** (already supported on `main`, verified `9.95 ms` live!).
   - Render `cm.unresolved_gaps` in a clean **"User Inputs Needed (`inputs[...]`) "** chip strip (fulfilling the broken promise at `858`).
   - Add bidirectional hover-linking: hovering a row in `Typed Dataflow Bindings` highlights both the corresponding Stage badge and the exact `ctx.call_tool(...)` block / `# <- producer.key` line in the Python viewer.
5. **`[Builds on current main API]` Cold-Start Warmup in `lifespan` + Glass-Box Cypher Drawer:**
   - Run one lightweight warmup query during `create_app()` `lifespan` (`prewarm=True`) so the very first user click displays warm `~26 ms` latency instead of cold `~292 ms`.
   - Render the Glass-Box Cypher drawer from `lastPlan.cypher_trace` (deduplicated!), hide or annotate `Q2_shortest (0 rows)` cleanly (*"Pairwise shortest-path fallback — 0 extra hops needed because Q2 covered seeds"*), and replace the flat Ontology chip list (`1453-1456`) with a crisp static SVG schema diagram showing how `Tool`, `Param`, `ParamKey`, `OutputKey`, and `Domain` connect.
6. **`[Optional tag_planner.py upgrade — Not Required for v1 UI]`:**
   - *True server-side edge-layer ablation:* Adding an `enabled_rels` parameter to `plan_tools()` so toggling `FEEDS` off re-ranks candidates live in Relate rather than only hiding SVG edges.
   - *Live `Schema-Only TAG (Q5)` comparison toggle:* Exposing `Q5` in `plan_tools()` for cold-start / zero-trace demos.
   - *Catalog-wide 1-hop explorer (`POST /api/neighbors`):* Clicking a tool and querying Relate for *all* 14.7k/21.5k downstream consumers (`-(:Tool)-[:FEEDS]->(other)`), not just edges inside the retrieved top-10 subgraph.
   - *Relate `PROFILE` execution counters:* Returning operator stats (`vector_scan`, `expand_into`, `hash_join`) in `cypher_trace`.
   - *Python array-key binding fix:* In `compile_codemode_skeleton()`, fixing `[].hotel_id` → `[0]["hotel_id"]` instead of emitting invalid `res_auto_suggest[""]["hotel_id"]` (observed live on `graphsyn-dag-hotels`).

---

### 2.4 — Honest `N=300` Eval Scorecard Panel (Tab 4 Content)

Bringing the verified numbers from [audits/task10_02_results_and_eval_audit.md](./task10_02_results_and_eval_audit.md) into Tab 4 prevents any judge from thinking TAG only works on 8 hand-picked presets.

**Interactive Scorecard Controls:** `[Dataset: Multi-Domain 14.7k | RapidAPI 21.5k]` × `[Seed Mode: Hybrid (Recommended) | Vector-Only]`

**Headline Cards (`hybrid` default):**
- **Complete Tool Chains Found (`All Full@10`):** `41.3%` vs `30.3%` (`+11.0 pp` on `graphsyn`) · `51.0%` vs `40.0%` (`+11.0 pp` on `looptool_23k`) vs. `FDR-Trace`
- **Multi-Hop Chains (`L>=2 Full@10`):** `37.0%` vs `22.5%` (`+14.5 pp` on `graphsyn`) · `54.5%` vs `31.8%` (`+22.7 pp` on `looptool_23k`)
- **Required Input Producer Found (`ProdCov Req@10`):** `92.3%` vs `65.0%` (`graphsyn`) · `88.9%` vs `42.9%` (`looptool_23k`)
- **Beats Multi-Turn Flat Retry in 1 Shot (`FDR-Iterative`):** `41.3%` (`1.0` rnd, `1,053` tok) vs `27.3%` (`1.84` rnds, `1,972` tok) on `graphsyn`; `51.0%` (`1.0` rnd, `1,277` tok) vs `29.0%` (`1.16` rnds, `1,441` tok) on `looptool_23k`

**Exact Benchmark Table (sourced verbatim from `audits/task10_02_results_and_eval_audit.md`):**

| Metric (Plain-English Meaning) | `graphsyn` (`hybrid`) `TAG` vs `FDR-Trace` | `graphsyn` (`vec`) `TAG` vs `FDR-Trace` | `looptool_23k` (`hybrid`) `TAG` vs `FDR-Trace` | `looptool_23k` (`vec`) `TAG` vs `FDR-Trace` |
|---|---|---|---|---|
| **All Full@10** (100% of gold tools in top 10) | **`0.4133`** vs `0.3033` (`+11.0 pp`) | **`0.3633`** vs `0.1833` (`+18.0 pp`) | **`0.5100`** vs `0.4000` (`+11.0 pp`) | **`0.3400`** vs `0.2633` (`+7.7 pp`) |
| **L>=2 Full@10** (multi-hop chains in top 10) | **`0.3696`** vs `0.2246` (`+14.5 pp`) | **`0.3261`** vs `0.1304` | **`0.5455`** vs `0.3182` (`+22.7 pp`) | **`0.3636`** vs `0.2045` (`+15.9 pp`) |
| **L>=2 Bridge@10** (hidden bridge recall) | **`0.5201`** vs `0.4172` (`+10.3 pp`) | **`0.4910`** vs `0.2740` (`+21.7 pp`) | **`0.5000`** vs `0.3667` (`+13.3 pp`) | **`0.3286`** vs `0.2667` (`+6.2 pp`) |
| **ProdCov Req@10** (producer found when consumer retrieved) | **`0.9231`** (`24/26`) vs `0.6500` | **`0.8750`** vs `0.5000` | **`0.8889`** (`8/9`) vs `0.4286` | **`0.8750`** vs `0.4286` |
| **Mean Err@10** (lower = fewer flaky tools) | **`0.0668`** vs `0.0884` (`-24%`) | **`0.0672`** vs `0.1003` (`-33%`) | **`0.1017`** vs `0.1278` (`-20%`) | **`0.0980`** vs `0.1205` (`-19%`) |
| **Full@B=6000** (under 6k token budget) | **`0.6467`** vs `0.3633` (`+28.3 pp`) | — | **`0.6933`** vs `0.5000` (`+19.3 pp`) | — |
| **Warm Relate Hot-Path Latency (P50 / P95)** | `27.37 / 37.61 ms` | `17.43 / 18.64 ms` | `32.98 / 45.27 ms` | `21.52 / 27.36 ms` |

**Mandatory "Honest Caveats" Box directly below the table:**
- Results are measured on a **strided `N=300` held-out sample** per store (`row_idx % 5 == 0`); smaller sub-cohorts (`looptool_23k ProdCov Req@10` `n=9`, `L>=2` `n=44`) carry wider confidence intervals pending a full Phase-4 sweep (`--limit 0`).
- Warm latencies measure Relate `v1.6.0` query execution (`httpx` local loop) on exact `'NONE'` vector indexes and **exclude BGE query-embedding inference**. `looptool_23k` (`vec`) P95 (`27.36 ms`) exceeds the `<20 ms` target (`graphsyn` passes at `18.64 ms`).
- In `N=300`, `49%–59%` of multi-tool episodes still miss `@10` (primarily `0`-gold-seed semantic misses and fusion rank-cutoffs).

---

### 2.5 — Curated Demo Scenario Framing & 90-Second Devpost Video Flow

#### Scenario Hygiene & Ordering (`demo/curated_scenarios.json`, anchored to `10.2.4`)
Do **not** open the dropdown with synthetic stitched prompts (`graphsyn-q3-gps`) or mid-chat `[Prior active tools: ...]` fragments (`looptool-q3-youtube-jsearch`, `looptool-rel-airvisual`). For the Web UI selector:
- **Order Hero Scenarios First (clean, single-turn `t_idx = 0` prompts):**
  1. **Hero #1 (Default Landing Screen): `Instagram Profile → Posts & Followers`** (`looptool-bridge-instagram`, `21.5k` tools) — Clean prompt, dramatic **`0/3` Flat → `3/3` TAG** win, visually clear `search_username --[user.pk → pk]--> followers_by_pk` bridge + parallel `get_feed_by_username`.
  2. **Hero #2: `Hotels.com Slug → Parallel Info & Reviews`** (`graphsyn-dag-hotels`, `14.7k` tools) — Shows **`2/4` → `4/4`** `1→3` parallel fan-out (`hotel_id → hotel_id`) AND flags `Get Hotels (100% error)`.
  3. **Hero #3: `Football Tournaments by Sport Category`** (`graphsyn-bridge-football`, `14.7k` tools) — Clean **`1/2` → `2/2`** upstream category discovery (`[].id → id`).
  4. **Hero #4: `Hotels.com Multi-Slug Ratings & Summary`** (`looptool-dag-hotels`, `21.5k` tools).
  5. **Keep w/ Re-frame:** `Lima Sports Event Details & Summary` (`graphsyn-rel-sports`) — re-frame as reliable upstream lookup (`0%` vs `33.3%` error).
- **Hide under `[Show Raw Multi-Turn Eval Presets (3)]` toggle (or replace post-audit):** `graphsyn-q3-gps`, `looptool-q3-youtube-jsearch`, and `looptool-rel-airvisual` so a casual viewer or video never stumbles onto `[Prior active tools: ...]` or `*_deprecated_for_airvisual`.
- **Standard 3-Line Story Card on Every Hero Preset:**
  - **Prompt:** *"Can you retrieve recent posts and the follower list for the Instagram profile 'johnsmith'?"*
  - **What Flat Search Missed (`0/3`):** Users ask for *"posts and followers"*, never the internal API field `pk`—so flat description search misses `search_username` and `followers_by_pk`.
  - **How Relate Fixed It (`3/3` in `26 ms`):** Relate finds the missing required `pk` producer (`Q3`) and follows a `FEEDS` dataflow edge (`user.pk → pk`) to recover the complete 2-stage plan.

#### Beat-by-Beat 90-Second Devpost Video Script (`1920×1080`)

| Time | Screen & Action | What Judge Sees | Spoken Narrative (Plain English) |
|---|---|---|---|
| **0:00–0:15** | Land on **Tab 1** (`Hero #1: Instagram`)—already loaded above the fold! | Crisp Nordic Plum graph showing `search_username --[user.pk → pk]--> followers_by_pk`, parallel `get_feed_by_username`, and **`Flat 0/3 → TAG 3/3 · 26 ms`** story bar. | *"AI agents fail at tool selection because catalogs are stored as flat lists. A query for Instagram posts and followers misses the hidden `pk` ID lookup—Flat search gets 0 of 3. Tools as Graphs models 21,500 MCP tools inside Relate v1.6.0, connecting outputs to inputs."* |
| **0:15–0:32** | Click **`search_username`** node in SVG; toggle **`Sequence`** / **`Co-occurs`** edge layers off/on. | Node Inspector highlights `user.pk → pk` edge (`16` trace runs, `conf 0.78`); toggling layers proves `FEEDS` dataflow vs `FOLLOWED_BY` sequences cleanly without overlap. | *"Here, Relate detects the missing required `pk` parameter, injects `search_username` in Stage 0, and traverses a typed `FEEDS` edge directly to `followers_by_pk` in Stage 1—in 26 milliseconds."* |
| **0:32–0:48** | Switch dataset to **`Multi-Domain APIs (14.7k)`** and click **`Hero #2: Hotels.com`**. | `1→3` parallel fan-out graph (`Hotel Slug Converter` → 3 review/info tools via `hotel_id → hotel_id`) + `2/4 → 4/4` diff. | *"On a 14,700-tool catalog, a hotel-slug prompt fans out into a 2-stage DAG: resolve the slug once, then run all three review and info calls in parallel."* |
| **0:48–1:05** | Click **`Compile Chain to Code →`** (switches to **Tab 2**). | Clean 20-line `execute_pipeline` Python with `Stage 0` → `asyncio.gather` `Stage 1`. Hover `hotel_id` binding to highlight the Python line. | *"For code-mode executors, TAG compiles the connected subgraph in 10 milliseconds into staged `asyncio.gather` Python—with dataflow bindings and user inputs already wired."* |
| **1:05–1:18** | Click **Tab 3 (`Tool Author Insights`)**, then **Tab 4 (`Eval Scorecard`)**. | Tab 3: `stock_get_daily_dividend_data` (`46.7%` err blocking `29` tools) & `8,491` uncalled tools. Tab 4: `N=300` `+11` to `+22.7 pp` wins & `1`-round vs `FDR-Iterative`. | *"Tool authors audit broken bottlenecks and dead endpoints in milliseconds. And across 300 held-out episodes per dataset, TAG beats both flat and multi-turn baselines in a single shot."* |
| **1:18–1:30** | Click **`[>_ Live Relate Cypher]`** drawer from Tab 4. | Live `Q1b`/`Q2`/`Q3`/`Q4` parameterized Cypher, Ontology `1.2.0` diagram, and `relate serve` CLI command. | *"Everything runs live on persistent `.rl` bundles with Ontology 1.2.0 and MCP support—clone the repo and inspect the graph yourself."* |

---

### 2.6 — Cut List for the 1,744-Line `scripts/tag_demo_app.py`

| Action | Lines (`tag_demo_app.py`) | What to Cut / Simplify | Why |
|---|---|---|---|
| **DELETE** | `1482-1504` | Eager parallel `POST /api/codemode` call using the raw query string inside `runAllPlan()` | Doubles Cypher work on every click, bloats Tab 4 with duplicate traces, and compiles 10 noisy tools instead of the focused chain. Call `/api/codemode` lazily on Tab 2 with focused `tool_ids`. |
| **DELETE** | `824, 844, 858, 870, 886, 887, 898, 909, 933, 944` | Literal Markdown backticks inside HTML headings/subtitles | Renders raw `` ` `` characters in the browser. |
| **DELETE / REPLACE** | `783-818`, `1126-1180` | Always-visible 3-column × 10-card wall (~30 cards / ~120 badges) | Pushes the graph `~1,800px` down; replace with `38%` **Rescued-Tools Diff Panel** + collapsible `<details>` for full Top-10 comparison. |
| **DELETE / REPLACE** | `1509` | `alert("Query failed: ...")` modal | Replace with non-blocking inline toast/banner. |
| **DELETE / HIDE** | `1020`, `720-721` | `Embedding: cached preset` and `399.3 MB RSS` in primary hero header | Move RSS/embedder internals into the Relate status tooltip/Glass-Box drawer so frame 1 stays clean. |
| **REPLACE** | `1186-1277` | `renderGraphSvg` (`720px` fixed min-width, 24-char slice, overlapping Bezier edges, hidden `<title>` labels) | Replace with responsive chain-focused SVG: `action + provider` 2-line labels, separate `FEEDS`/`FOLLOWED_BY` lanes, visible `from_key → to_param` edge pills, layer toggles, and 1-click Node Inspector. |
| **FIX** | `1301-1336` | `renderCodemode` ignoring `cm.unresolved_gaps` | Render `unresolved_gaps` as "User Inputs Needed" as promised by `858`. |
| **FIX** | `1361` | `bottlenecks_ms + hot_chains_ms` partial sum in Tab 3 | Sum all four `Q6` queries (`bottlenecks_ms + uncalled_ms + hot_chains_ms + summary_ms`). |
| **FIX** | `1618-1623` | `pool.prewarm()` without a warmup query | Run one cheap `RETURN 1` / preset warmup inside `lifespan` so frame-1 doesn't report `292 ms` cold latency. |
| **EXTRACT** | `39-1605` (`1,566` lines of inline `HTML_TEMPLATE` string) | Monolithic Python raw-string HTML/CSS/JS | **Recommended:** Split into `demo/static/{index.html,styles.css,app.js}` served via Starlette `StaticFiles`, shrinking `scripts/tag_demo_app.py` from `1,744` lines to **`~180` lines** of clean Python routes (zero risk of Python-escaped JS bugs and easy CSS/SVG iteration). *Alternative if single-file simplicity is preferred:* Rewrite cleanly inline in `~850–950` total lines after cutting the 30-card wall and duplicated Tab 4 scaffolding. |
