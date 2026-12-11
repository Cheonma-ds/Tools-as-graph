# Task 9: Phase 5 Judge-Ready Prototype (Web UI + MCP 2.x Server + Curated Scenarios + `.rl` Shipping)

**Version:** `1.01`  
**AGY CLI Session ID:** `6ee48675-c2d8-4284-ae21-6239cbb385f4`  
**Status:** `DONE`

## Changelog
- `1.01` — Implemented and verified all Phase 5 deliverables (`DESIGN.md`, `scripts/tag_planner.py`, refactored `scripts/eval_tag.py`, `demo/curated_scenarios.json`, `scripts/tag_mcp_server.py`, `scripts/tag_demo_app.py`, `.gitignore`, `README.md`, `repomap.md`); passed Gates 1–4 across live `stores/graphsyn.rl` and `stores/looptool_23k.rl` in both `vector+hybrid via ../.venv` and `fulltext+graph fallback` modes with zero orphan processes.
- `1.0` — Created Task 9 specification defining Phase 5 architecture, shared planner extraction (`scripts/tag_planner.py`), `mcp 2.x` server (`scripts/tag_mcp_server.py`), curated scenarios (`demo/curated_scenarios.json`), Nordic Plum Web UI (`scripts/tag_demo_app.py`), `.rl` shipping (`.gitignore` + `README.md`), and Verification Gates 1–4.

---

## 1. Goal & Scope

Deliver the **Phase 5 Judge-Ready Prototype** backed by live **`Relate v1.6.0`** (`stores/graphsyn.rl` and `stores/looptool_23k.rl`, never mocked), fulfilling all three consumers from [idea_proposal.md](../idea_proposal.md):
1. **Agent consumer:** `plan_tools` comparing `FDR-Flat` (`Q1a`), `FDR-Trace` (`Q1c`), and `Trace-Enriched TAG` (`Q1b + Q2 + Q3 + Q4`) over live Relate graphs.
2. **Code-Mode Executor consumer:** `compile_codemode_skeleton` converting `Q4` topological batches + `Q3`/`FEEDS_PARAM` bindings + `healthier_alts` into an executable Python `asyncio.gather` pipeline skeleton.
3. **Tool Author consumer:** `audit_tool_graph` running live `Q6` diagnostics (`high_error_bottlenecks`, `uncalled_dead_ends`, `hot_chains`, `GRAPH COUNTS`, `Ontology 1.2.0`).

> **Scope note:** Phase 4's full 4,971 / 4,247 sweep in [plan.md](../plan.md) is intentionally skipped in favor of shipping Phase 5 hackathon artifacts, as Task 8's 300-episode verified benchmarks ([task8_smoke_eval.md](../audits/task8_smoke_eval.md)) already establish TAG's structural gains (`+7.7` to `+18.0 pp` `All Full@10`, `+14.5` to `+22.7 pp` `L>=2 Full@10`, `18.64 / 27.36 ms` P95 hot-path latency).

---

## 2. Locked Environment & Architectural Decisions

1. **Minimal `TAG/.venv` & `mcp 2.x` API:**
   - Uses `.venv` packages only (`mcp 2.x`, `starlette 1.10.0`, `uvicorn 0.56.0`, `httpx 0.29.0`, `numpy 2.5.5`, `tiktoken 0.14.0`). Do **not** install `torch` or `sentence-transformers` into `TAG/.venv`.
   - `FastMCP` was removed in `mcp 2.x`; `scripts/tag_mcp_server.py` uses **`from mcp.server.mcpserver import MCPServer`** (`transport='stdio'` and `transport='streamable-http'`).
2. **Three-Tier Live Query Embedding Strategy:**
   - **Tier 1 (`cached preset`):** `demo/curated_scenarios.json` (`< 250 KB`) stores curated `graphsyn` and `looptool_23k` eval scenarios with precomputed `384`-dim `BAAI/bge-small-en-v1.5` query vectors from `cache/*_eval_embeddings.npz` so presets execute full `Q1-vec + Q1-hybrid` instantaneously with zero PyTorch dependency.
   - **Tier 2 (`vector+hybrid via ../.venv`):** For arbitrary custom typed queries, if `/home/pranay/learning/relatedb/.venv/bin/python` (or local `sentence_transformers`) is accessible on the host, a lazy long-lived worker subprocess embeds queries using `BAAI/bge-small-en-v1.5` (`BGE_QUERY_PREFIX`).
   - **Tier 3 (`fulltext+graph fallback`):** If `../.venv` and local `sentence_transformers` are unavailable (e.g., fresh judge machine or sandboxed execution), arbitrary queries automatically route to live Relate fulltext (`tool_ft` / `tool_trace_ft`) + `Q2`–`Q4` graph traversal without vector cosine dependencies, surfacing the active `embedding_mode` explicitly in responses and the UI.
3. **Persistent `.rl` Shipping & Single-Process Rule:**
   - `.gitignore` keeps `stores/*_db/` ignored while tracking `stores/graphsyn.rl` (`46 MB`) and `stores/looptool_23k.rl` (`64 MB`) (each `< 100 MB` GitHub limit).
   - Per [relate-1.6.0-release-notes.md](../relate-1.6.0-release-notes.md), each `.rl` bundle admits **one** Relate process at a time. The runtime manager launches one read-only `relate serve --database ... --read-only --preview ontology` process per active store (`411 MB + 546 MB` RSS within `9.7 GiB` host RAM) and terminates all child `relate serve` + embedding worker processes cleanly on shutdown.
4. **Shared Query & Planner Logic (Zero Duplication):**
   - Extract Task 8 `PARAMS`, Cypher query constants, `_run_q1`, `_make_weighted_seeds`, `_fuse_candidates`, `_is_functional_duplicate`, and `_derive_dag_stages` into `scripts/tag_planner.py`, imported by both `scripts/eval_tag.py`, `scripts/tag_mcp_server.py`, and `scripts/tag_demo_app.py`.
5. **UI Design System ([DESIGN.md](../DESIGN.md)):**
   - Single-file clean HTML/CSS/vanilla JS (no npm/build step) implementing the **Nordic Plum** design system (`#14151A` surface, `#D8B4FE` orchid plum, `#7DD3FC` sky blue, `#6EE7B7` sage mint, `#FDA4AF` coral rose; `Bricolage Grotesque`, `Plus Jakarta Sans`, `JetBrains Mono`; tabular numerals; minimal, intuitive 4-tab layout).

---

## 3. Deliverables Checklist

- [x] **`DESIGN.md`** (`v1.0`): Nordic Plum design system specification saved in repo root.
- [x] **`scripts/tag_planner.py`**: Shared Task 8 Cypher/fusion/DAG planner + Relate `.rl` process pool + lazy 3-tier query embedder + live `plan_tools`, `compile_codemode_skeleton`, and `audit_tool_graph` engine (with exact parameterized Cypher trace and live Relate latency/RSS/Ontology reporting).
- [x] **`scripts/eval_tag.py` parity refactor**: Imported shared Task 8 symbols from `scripts/tag_planner.py` (`+23/-435` lines) with zero behavior change.
- [x] **`demo/curated_scenarios.json`**: `8` curated scenarios (`71.5 KB < 250 KB`) across `graphsyn` and `looptool_23k` covering Multi-Hop Bridge, Dataflow Gap (`Q3`), Parallel+Sequential DAG (`Q4`), and Reliability/Duplicate Swap with real `cache/*_eval_embeddings.npz` vectors.
- [x] **`scripts/tag_mcp_server.py`**: `mcp 2.x` (`MCPServer`) exposing `plan_tools`, `compile_codemode_skeleton`, and `audit_tool_graph` over `--transport stdio` and `--transport http` (`streamable-http`).
- [x] **`scripts/tag_demo_app.py`**: Starlette + Uvicorn Web UI (`http://127.0.0.1:8080`) with dataset toggle (`graphsyn` / `looptool_23k`), live Relate health/RSS/Ontology badge, embedding-mode indicator, Nordic Plum UI, and Tabs 1–4 (Agent Selection + SVG Graph, Code-Mode Executor, Graph Health Audit, Live Relate Proof).
- [x] **`.gitignore`, `README.md` (`v1.0`), `repomap.md` (`v1.07`)**: Track `stores/*.rl`, ignore `stores/*_db/`, document clone-and-run UX, architecture, verified `N=300` results, and direct Relate inspection commands.

---

## 4. Verification Gates & Recorded Results

- [x] **Gate 1 — Planner & Eval Parity:** `.venv/bin/python -m py_compile scripts/*.py` exited `0`; `.venv/bin/python scripts/eval_tag.py --datasets graphsyn --limit 25 --skip-regime2 --latency-runs 25 --use-shortest` passed cleanly (`25/25` `seed_parity_ok`, `0` Lucene/Cypher errors, `TAG_hot_path_total_vec` P50/P95 = `16.99 / 19.01 ms`).
- [x] **Gate 2 — MCP Server (`stdio` & `streamable-http`):** Automated `mcp.client.stdio` test against `scripts/tag_mcp_server.py` verified `list_tools()` (`['audit_tool_graph', 'compile_codemode_skeleton', 'plan_tools']`), `plan_tools()` (`cached preset`, `tag_full=True`), `compile_codemode_skeleton()` (`2` stages, `7` `FEEDS_PARAM` bindings, `async def execute_pipeline`), and `audit_tool_graph()` (`10` bottlenecks, `10` hot chains, Ontology `1.2.0`), plus HTTP `/mcp` initialize `200 OK` and `0` lingering child processes.
- [x] **Gate 3 — Web UI Routes & Both Embedding Modes:**
  - Verified `/`, `/api/health` (`Relate v1.6.0`, `graphsyn` `399.6–401.2 MB` RSS / `14,730` tools, `looptool_23k` `537.1–540.9 MB` RSS / `21,468` tools), `/api/scenarios` (`8` curated scenarios), `/api/plan` + `/api/codemode` (`8/8` scenarios `tag_full=True` vs `0–2` flat/trace hits, `27.34–42.23 ms` warm hot-path), and `/api/audit` across both stores (`graphsyn`: `1,370` uncalled, `1,163` high-error; `looptool_23k`: `8,491` uncalled, `1,067` high-error).
  - Verified custom free-text query in **`vector+hybrid via ../.venv`** (`embed_ms = 9.87 ms` warm GPU) **and** in **`fulltext+graph fallback`** (`mode_used=fulltext_fallback`, plus adversarial `"?? () [] :*!"` graceful warning with `0` `42N06` errors).
  - Verified clean `SIGTERM` shutdown with `0` lingering `relate serve` or `--embed-worker` child processes.
- [x] **Gate 4 — Hygiene, Docs & Git Sync:** Updated `Tasks/task-9.md` (`Status: DONE`), `repomap.md` (`v1.07`), verified `stores/graphsyn.rl` (`45.07 MB`) and `stores/looptool_23k.rl` (`63.86 MB`) `< 100 MB` each, committed atomically, and pushed to `origin/main`.
