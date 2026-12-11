# Task 4: Verify Relate v1.5.0 CLI, Query Syntax, MCP Transport, and Python Bindings

**Version:** `1.02`  
**AGY CLI Session ID:** `1748f71c-a245-48e6-9d47-ff1b7ef480e9`  
**Status:** `DONE`

## Changelog
- `1.02` — Clarified Section 1 item 3 and Section 2 references to reflect that [plan.md](../../plan.md) (`v1.04`–`v1.05`) and [eval_protocol.md](../../docs/eval_protocol.md) (`v1.01`) removed all `to_arrow()` / `relate-python` runtime assumptions in favor of `Relate v1.5.0` HTTP Query API v2 ([pre_build_audit.md](../../audits/pre_build_audit.md) Item 4).
- `1.01` — Completed Task 4 verification ([relate_surface_verification.md](../../audits/relate_surface_verification.md), [smoke_test_relate.py](../../scripts/smoke_test_relate.py)): verified `--mcp stdio|PORT`, HTTP Query API v2, `Q1`–`Q5` warm latencies (`1.34 ms`–`6.04 ms` on 500 tools), Ontology Spec `1.1.0` `set`/`get`, `relate clone`, and `--read-only=live`; updated [plan.md](../../plan.md) to `v1.04`. (`1.0` was the initial task specification.)

---

## 1. The Exact Tension

[plan.md](../../plan.md) makes several concrete assumptions about the installed **Relate v1.5.0** capabilities and query syntax that diverge from (or are not confirmed in) [README.md](../../../relate/README.md):

1. **MCP transport mode on `relate serve`:** [plan.md](../../plan.md#L105) writes:
   `relate serve -d ./mcp_tools.rl --mcp stdio`
   However, [README.md](../../../relate/README.md#L225-L237) documents `relate serve --database ./friends --bolt 7687 --http 7474 --mcp 7475` and describes `serve` as **MCP (streamable HTTP)**, while MCP `stdio` is documented only under [`relate run <extension>`](../../../relate/README.md#L486-L487). Whether `relate serve` accepts `--mcp stdio` in v1.5.0 needs direct verification.
2. **Vector + Fulltext + Shortest-Path Cypher syntax:** [plan.md](../../plan.md#L106) and [Phase 1](../../plan.md#L130) mix Relate's documented `CREATE VECTOR INDEX`, `SEARCH`, and `vector.similarity.*` ([README.md](../../../relate/README.md#L213)) with Neo4j-style `db.index.vector.queryNodes` and `SHORTEST 1` syntax. Exact supported syntax, parameters, and hybrid scoring behavior in Relate v1.5.0 need a smoke test before designing the query pack.
3. **Ontology preview & Arrow surface *(resolved in `plan.md` `v1.04`)*:** Earlier drafts of `plan.md` cited `db.ontology.get()`, `RELATE_PREVIEW=ontology`, and `to_arrow()`, whereas [README.md](../../../relate/README.md#L132) documents `execute_arrow()` on the Python `Database` class and doesn't list `db.ontology.get()`. Task 4 verified `RELATE_PREVIEW=ontology` + `db.ontology.set`/`get`, confirmed `relate-db`/`to_arrow()` is unavailable without Rust/Python bindings, and replaced the `to_arrow()` claim in [plan.md](../../plan.md) with HTTP Query API v2 + built-in Ontology (`v1.04`–`v1.05`).
4. **Python in-process bindings:** [plan.md, Section 0.3](../../plan.md#L17-L18) notes `relate-db` is not installed (`ModuleNotFoundError`) and defaults to `relate serve`. Meanwhile, [README.md](../../../relate/README.md#L787-L796) shows `surfaces/relate-python` is right in the local `relate` checkout and builds via `maturin develop --release`. Knowing whether building `relate-python` locally works (or if `relate serve` over HTTP/Bolt is cleaner and fast enough for `<20 ms` P95) removes setup ambiguity.

---

## 2. Files to Read

Read these sections to see the exact claims and documentation mismatch:

- **[plan.md](../../plan.md)**
  - [Section 0.3](../../plan.md#L17-L18): Environment constraints (`Relate v1.5.0` at `/home/pranay/.local/bin/relate`, missing `relate-db`, `.rl` vs `.cl`, `relate serve` requirement).
  - [Section 4](../../plan.md#L106-L117): Relate capability table (`--read-only=live`, `relate serve -d ./mcp_tools.rl --mcp stdio`, `vector.similarity.cosine` / `db.index.vector.queryNodes` + `FULLTEXT` + `SHORTEST 1`, `db.ontology.get()`, `RELATE_PREVIEW=ontology`; earlier `to_arrow()` claim replaced in `v1.04`).
  - [Section 6, Phase 1.1](../../plan.md#L130) & [Phase 2.3](../../plan.md#L143): Smoke test & ontology verification steps.
- **[README.md](../../../relate/README.md)**
  - [Relate Features table](../../../relate/README.md#L209-L219): Vector search (`vector()`, `vector.similarity.*`, `CREATE VECTOR INDEX`, `SEARCH` clause), `--read-only=live`.
  - [Server — Bolt, HTTP, MCP](../../../relate/README.md#L225-L237): `relate serve` flags and streamable HTTP MCP transport.
  - [Python section](../../../relate/README.md#L99-L135) & [Python development](../../../relate/README.md#L787-L796): `execute_arrow()` and `surfaces/relate-python` `maturin` build.
  - [Extensions section](../../../relate/README.md#L484-L505): `relate run <name>` over MCP `stdio`.

---

## 3. Directions to Explore (Ease or Solve the Tension)

### A. Inspect local Relate v1.5.0 CLI & docs directly
- Check `relate --version`, `relate serve --help`, and `relate query --help` (or inspect `../relate/docs/` reference files for Cypher, vector/fulltext search, shortest paths, and MCP).
- Confirm:
  - Whether `relate serve` supports `--mcp stdio`, or only `--mcp <PORT>` (streamable HTTP), and how an MCP client connects to it.
  - Whether `db.ontology.get()` and `RELATE_PREVIEW=ontology` exist in v1.5.0 and what output they produce.

### B. Run an in-memory Cypher smoke test
- Execute a quick `:memory:` test script via `relate` covering every query primitive TAG needs:
  - `CREATE VECTOR INDEX` and `CREATE FULLTEXT INDEX` exact DDL syntax.
  - Hybrid query combining vector (`SEARCH` / `vector.similarity.cosine`) + fulltext + 1–2 hop pattern match + `SHORTEST 1` (or variable-length path).
  - Parameterized `UNWIND` batch ingestion into a directory store and `relate clone` to a `.rl` bundle.

### C. Benchmark persistent client options (`relate serve` HTTP/Bolt vs. local `relate-python`)
- Measure P50 / P95 warm-query latency for a representative 500-node hybrid TAG query via:
  1. `relate serve` HTTP Query API v2 (or Bolt via Python `neo4j` driver), which requires zero Rust compile.
  2. Optionally `surfaces/relate-python` (`maturin develop --release`) if a virtualenv + Rust toolchain are available and in-process `execute()` / `execute_arrow()` materially simplifies `eval_tag.py`.

---

## 4. Deliverables Completed

1. **Verified Relate v1.5.0 Smoke Test & Benchmark ([smoke_test_relate.py](../../scripts/smoke_test_relate.py), [relate_surface_verification.md](../../audits/relate_surface_verification.md) `v1.0`, [relate_surface_verification.json](../../audits/relate_surface_verification.json)):**
   - Confirmed `--mcp stdio` (`write_cypher`, `read_cypher`, `get_schema`) and `--mcp <PORT>` (streamable HTTP `POST /mcp`), `--read-only=live` (directory-only), `relate clone`, `relate info --database`, and Ontology `1.1.0` `db.ontology.set`/`get`.
   - Measured warm HTTP Query API v2 P50/P95 latencies (`1.34 ms`–`6.04 ms`) across `Q1`–`Q5` on 500 tools (384-dim embeddings) with zero Rust/C compilation.
2. **Updated [plan.md](../../plan.md) (`v1.04`):**
   - Updated Section 0.3, Section 4, and Phase 1.1 with verified `Relate v1.5.0` behavior and marked the Phase 1 Relate gate `DONE — Gate PASSED`.
