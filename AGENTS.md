# Project Agent Contract (`TAG`)

**Version:** `1.03`  
**AGY CLI Session ID:** `6ee48675-c2d8-4284-ae21-6239cbb385f4`

## Changelog
- `1.03` — Synced Section 3 and Section 5 with Phase 5 completion (`README.md`, `DESIGN.md`, `Tasks/task-9.md`, `scripts/tag_planner.py`, `scripts/tag_mcp_server.py`, `scripts/tag_demo_app.py`, shipped `stores/*.rl`, and minimal `.venv` packages).
- `1.02` — Updated Section 8 to mandate immediate remote sync (`git push`) after every commit and align git author checks with repo-local `.git/config` + `.git/hooks/post-commit`.
- `1.01` — Expanded `AGENTS.md` from version-only contract (`1.0`) to cover required reading order, mandatory `repomap.md` maintenance, Relate `v1.6.0` build-time alignment (`relate-1.6.0-release-notes.md`), repo setup/run commands, hackathon requirements & judging criteria tracking (non-scoring), code sanitation / simplicity standards, and git best practices.
- `1.0` — Created `AGENTS.md` to establish the project-wide document versioning, session-ID tracking, and changelog contract.

---

## 1. Documentation Contract (Mandatory)

Whenever creating or updating any Markdown documentation or planning artifact in this repository (`plan.md`, `repomap.md`, `README.md`, files in `Tasks/`, `docs/`, `audits/`, etc.), you **must** include and maintain the following metadata at the top of the document:

1. **Incremental Version Number:**
   - New documents start at `1.0`.
   - Every update increments the version by `0.01` (e.g., `1.0` → `1.01` → `1.02`).
2. **Single AGY CLI Session ID:**
   - Record **only one** `AGY CLI Session ID` in the document: the session ID of the session that updated the document to its **current** version.
   - When updating an existing document in a new session, **replace** the previous session ID with the current session ID rather than appending a list of historical session IDs.
3. **Concise Bulleted Changelog:**
   - Maintain a brief bulleted `## Changelog` summarizing **what changed from what and why** for each version increment.

---

## 2. Repository Map (`repomap.md`) Maintenance (Mandatory)

Maintain [repomap.md](./repomap.md) as the living structural index of the repository:
- List the directory tree, where each tracked file lives, why that directory/location exists, and a **one-line summary** of what each file is about.
- **Update `repomap.md` in the same change** whenever you create, move, rename, repurpose, or delete any file in the repo (following the Documentation Contract above).

---

## 3. Required Reading Before Coding

Before proposing edits or writing code, read only the relevant sections of these core documents so decisions stay anchored to audited reality rather than assumptions:

| Document | Why Read It |
|---|---|
| [repomap.md](./repomap.md) | Orient quickly across folders, scripts, audits, and specs without blind file scanning. |
| [README.md](./README.md) | Clone-and-run overview, `N=300` summary, Web UI / MCP launch commands, and direct `.rl` inspection examples. |
| [DESIGN.md](./DESIGN.md) | Nordic Plum dark-mode design system tokens governing `scripts/tag_demo_app.py`. |
| [idea_proposal.md](./idea_proposal.md) | Understand the product thesis: typed dataflow + trace-mined tool graphs, three consumers (agent, executor, author), and `.rl` portability. |
| [plan.md](./plan.md) | Master 5-phase execution roadmap, corrected proposal assumptions, and Go/Pivot/Stop criteria. |
| [relate-1.6.0-release-notes.md](./relate-1.6.0-release-notes.md) | **Mandatory before any Relate schema, query, CLI, or server work.** Installed runtime is **Relate `v1.6.0`**, while earlier Phase 1 docs/scripts (`plan.md` v1.05, `tag_queries.md` v1.01, `smoke_test_relate.py`) were verified against `v1.5.0`. |
| [docs/tag_queries.md](./docs/tag_queries.md) | Authoritative Relate schema (`Tool`, `Param`, `ParamKey`, `OutputKey`, `Domain`), DDL indexes, ontology contract, and `Q1`–`Q6` Cypher query pack. |
| [docs/eval_protocol.md](./docs/eval_protocol.md) | Authoritative train/eval split (`row_idx % 5`), user-turn episode rules, baseline isolation (`Q1a`/`Q1b`/`Q1c`), and exact metric formulas. |
| [audits/pre_build_audit.md](./audits/pre_build_audit.md) | Empirical resolution of the 9 pre-build design/scale/coverage issues (`UNWIND` seeks, `FLOAT32` vectors, `bge-small-en-v1.5`, host RAM limits). |
| [Tasks/task-1..9](./Tasks/) | Task records & audit provenance across Phase 0 through Phase 5 ([task-9.md](./Tasks/task-9.md)). |

---

## 4. Relate `v1.6.0` Engineering Rules (Read `relate-1.6.0-release-notes.md` First)

We build against **Relate `v1.6.0`** (`/home/pranay/.local/bin/relate`), not `v1.5.0`. Apply these `v1.6.0` facts from the start:

1. **Ontology Schema Strictness (`1.2.0`):** `CALL db.ontology.set($doc)` now validates via `ontology-graph-spec` (`0.14.3`) and **requires `"type": "<REL_TYPE>"`** on every relationship entry (omitting it fails `HTTP 400`). Accepted `1.0.0`/`1.1.0` docs re-stamp to **`1.2.0`** on `db.ontology.get`, and `CALL dbms.listCapabilities()` uses **`ontology.supported_version`** (not `ontology.supported.version`). Include `"labels": {"identifier": "<Label>"}` on node definitions if `db.ontology.apply()` is used.
2. **Vector Index Quantization & Latency Trade-off:** `CREATE VECTOR INDEX` without `vector.quantization.type` defaults to `BINARY` (RaBitQ binary companion: fast ~`3–5 ms` at `21.5k` tools, approximate IDs, expansion factor floored at `24`), while the packed `f32` matrix was removed so exact `vector.quantization.type: 'NONE'` scans run slightly slower (`~13–14 ms` P95 at `21.5k`). Explicitly choose and document the shared index config across all baselines (`FDR-Flat`, `FDR-Trace`, `TAG`) and verify real `BAAI/bge-small-en-v1.5` recall before locking DDL. Always construct node vectors with explicit `vector($vec, 384, FLOAT32)` (untyped vectors now default to `FLOAT16`).
3. **Fulltext Speed & Sanitization:** `v1.6.0` caches inverted corpora and reads posting lists (`Q1-hybrid` and `Q1c` drop to `~3–15 ms`), and supports backslash-escaped Lucene syntax (`\/`, `\:`, `\(`) and exact phrases. However, empty strings `""` and unescaped Lucene punctuation still fail `42N06`, so keep `$safe_query_text` regex sanitization + empty-query fallback to `Q1*-vec`.
4. **Read-Only Subqueries & MCP:** Read-only `CALL { ... }` / `CALL (seed) { ... }` subqueries now classify as `r`, so `Q1`–`Q5` work on `relate serve --mcp` (`read_cypher`) and `--read-only=live`. Use `relate query --classify` to check query types/plans without executing.
5. **`SHORTEST` Predicate Pushdown:** Relationship predicates inside `SHORTEST 1` (`-[r:FEEDS|FOLLOWED_BY WHERE ...]->+`) now run in search time rather than exhaustive trail enumeration—use this for confidence-filtered pairwise path completion.
6. **CLI Flag Placement & Store Format:** Always place `-d` / `--database` and `--read-only` **after** lifecycle verbs (`relate serve -d ...`, `relate info --database ...`); pre-verb placement exits `2`. `.rl` / directory stores checkpointed on `v1.6.0` use manifest `v9/v10` and cannot be opened by `v1.5.0`.

---

## 5. Environment Setup & Repo Commands

- **Host constraints:** Ubuntu on WSL, RTX 4070 (`8 GB` VRAM), `9.7 GiB` RAM. Keep embedding computation separate from `relate serve` or precompute `.npz` caches so `relate serve` and Python fit comfortably in RAM.
- **Verify Relate:**
  ```bash
  relate --version            # Expect: Relate v1.6.0
  ```
- **Current audit & verification scripts (Python 3.12 + `httpx`):**
  ```bash
  python3 scripts/audit_to_tool_call.py
  python3 scripts/audit_feeds_precision.py
  python3 scripts/eval_feeds_refinements.py
  python3 scripts/audit_eval_hygiene.py
  python3 scripts/audit_pre_build_data.py
  python3 scripts/smoke_test_relate.py        # Note: update ontology rel "type" for v1.6.0 before re-running
  python3 scripts/bench_relate_scale.py
  ```
- **Phase 5 Judge-Ready Prototype (`TAG/.venv` with `mcp 2.x`, `starlette`, `uvicorn`, `httpx`, `numpy`, `tiktoken` — zero `torch`/`sentence-transformers`):**
  ```bash
  # Launch interactive Nordic Plum Web UI (http://127.0.0.1:8080) over shipped stores/*.rl
  .venv/bin/python scripts/tag_demo_app.py --port 8080

  # Run TAG MCP 2.x planner server (stdio or streamable-http)
  .venv/bin/python scripts/tag_mcp_server.py --transport stdio --dataset graphsyn
  .venv/bin/python scripts/tag_mcp_server.py --transport http --port 8001 --dataset graphsyn
  ```
- **Running Relate directly on shipped `.rl` bundles (`HTTP Query API v2` / `MCP`):**
  ```bash
  # Note: each .rl bundle admits one Relate process at a time
  relate serve --database stores/graphsyn.rl --http 7474 --mcp 8000 --read-only --preview ontology
  ```
- **Python ML environment (`../.venv` vs. `TAG/.venv`):** Keep `TAG/.venv` lightweight (`mcp`, `starlette`, `uvicorn`, `httpx`, `numpy`, `tiktoken`); `scripts/tag_planner.py` optionally invokes `../.venv/bin/python` (`--embed-worker`) lazily for custom live BGE query embeddings and falls back to Relate fulltext+graph traversal when absent. Cached HuggingFace weights (`BAAI/bge-small-en-v1.5`) live under `~/.cache/huggingface/hub/`.
- **Dataset reproduction:** `trace_datasets/to-tool-call-datasets/*.jsonl` (`2.2 GB`, gitignored) comes from `zhangdw/to-tool-call-datasets` on HuggingFace. Keep any fresh-clone setup instructions clear on how to fetch or generate a reproducible subset/store.

---

## 6. Hackathon Requirements & Judging Criteria (Tracking Guardrail — Do Not Score)

Keep every implementation, demo, store artifact, and `README.md` aligned with these requirements. **Track compliance continuously as an engineering checklist; never assign or invent numerical judge scores.**

### Submission Requirements
1. **Zero-friction clone-and-run:** Judges must be able to clone the repository, run documented setup/start commands, and inspect the live graph without asking questions.
2. **Clear use case & graph connectivity:** Explicitly show what problem TAG solves and what connects to what (`Tool`, `Param`, `ParamKey`, `OutputKey`, `Domain`, `FEEDS`, `FEEDS_PARAM`, `FOLLOWED_BY`, `CO_OCCURS`, `IN_DOMAIN`, `ACCEPTS`, `EMITS`).
3. **Persistent Relate store:** Ship or deterministically materialize a persistent Relate database (`.rl` bundle or directory store) that judges can open and query directly (`relate query`, `relate serve --http`, or `relate serve --mcp`).
4. **Working code with Relate actually running:** All claims, retrieval queries, and MCP/code-mode flows must execute against a live `Relate v1.6.0` instance—never mocked or static JSON fakes.

### Judging Criteria to Track
- **Creativity (10 pts):** Highlight what makes modeling an MCP/tool ecosystem as a typed dataflow + trace-mined Relate graph original compared to standard RAG/flat tool search.
- **Relate and connected context (30 pts):** Ensure Relate's graph relationships, vector/fulltext indexes, `SHORTEST` / multi-hop Cypher traversals, ontology, and judge exploration instructions actively drive the core use case.
- **Functionality and completeness (25 pts):** Keep core pipelines (`ingest_mcp_graph.py`, `eval_tag.py`, Phase 5 `tag_mcp_server.py` / code-mode compiler) working end-to-end rather than half-wired prototypes.
- **Usefulness (20 pts):** Make the intended users (AI agents selecting tools, code-mode executors wiring pipelines, tool authors auditing broken/unused tools) and concrete before/after failure fixes unmistakable.
- **Documentation and reproducibility (15 pts):** Provide a crystal-clear `README.md`, single-command reproducibility, exact dependency/environment setup, and copy-pasteable Relate inspection commands.

---

## 7. Code Sanitation & Simplicity Guidelines

- **Simple over clever:** Prefer flat modules, explicit functions, plain dataclasses/dicts, and linear scripts over deep class hierarchies, premature plugin frameworks, or unnecessary wrappers.
- **Single-purpose & readable:** Keep functions focused with shallow nesting and early returns; extract shared logic into one helper instead of duplicating data-parsing or Cypher-query helpers across scripts.
- **Parameterized Cypher only:** Never string-interpolate user text, tool IDs, or embeddings into Cypher; always pass `$parameters` via `httpx` JSON payloads (and sanitize `$safe_query_text` for fulltext calls).
- **Fail loudly, zero silent fallback:** Never swallow Relate Cypher/HTTP errors, missing parameters, or empty inputs; validate inputs at boundaries and keep train/eval data splits (`row_idx % 5`) strictly isolated.
- **Hygiene before finishing:** Remove dead code, unused imports, hardcoded `/tmp` leftovers, and ad-hoc debug prints; never leave scratch `.rl` / directory stores inside tracked paths unless intended as a deliverable.

---

## 8. Git Best Practices

- **Inspect before staging:** Always run `git status` and `git diff` before staging so generated caches, scratch outputs, or unrelated edits never slip in.
- **Never commit heavy or ephemeral artifacts:** Keep `trace_datasets/**/*.jsonl` (`2.2 GB`), `.venv/`, `__pycache__/`, `*.auth-token`, `.relate.lock`, and `.relate.writer` untracked via `.gitignore`. Only commit a persistent Relate store (`.rl` or directory) deliberately for hackathon reproducibility, checking file sizes first (`<100 MB` for standard GitHub).
- **Small, atomic, logically scoped commits:** Group related code + doc + `repomap.md` updates into clean commits with imperative, descriptive messages (`feat:`, `fix:`, `docs:`, `chore:`).
- **Non-destructive workflow:** Prefer clean branches or explicit commits; never run `git reset --hard`, `git clean -fd`, or `git push --force` without explicit user approval.
- **Check identity before first commit:** Verify repo-local `git config user.name` and `git config user.email` are explicitly configured before authoring commits.
- **Always mirror commits to `origin`:** Every local commit must also land on `origin` (`git@github.com:Cheonma-ds/Tools-as-graph.git`). A local `.git/hooks/post-commit` hook auto-pushes unsandboxed commits; when committing inside an offline sandbox (where the hook logs a warning), immediately run `git push -u origin <branch>` outside the sandbox right after committing.
