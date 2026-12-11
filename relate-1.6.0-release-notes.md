# Relate v1.6.0 Release Notes

**Version:** `1.0`  
**AGY CLI Session ID:** `895474ac-5048-4b3c-b74c-aaf55fcf1b80`

## Changelog
- `1.0` — Created `relate-1.6.0-release-notes.md` saving the official Relate v1.6.0 GitHub release notes.

---

**Tag:** `v1.6.0` (Latest) · `@github-actions` released this 3 days ago · 297 commits to `main` since this release · Commit `2b53582`

## Release notes

### Highlights

- **Cypher Scenario Coverage up to 100%** — relate now fulfills all of the relevant 34100 Cypher scenarios from Neo4j
- **Performance Improvments across the board** in graph pattern matching, vector search, import, store open and more - re-run your benchmarks.
- **The Java client now runs on Android** — `ai.relatedb:relate-android` is a first-class AAR on Maven Central, with 64-bit `arm64-v8a` and `x86_64` natives (16 KB page aligned, minimum API 26), published with every release: the same embedded API as the desktop jar, now in your pocket. Example:

  ```groovy
  implementation 'ai.relatedb:relate-android:1.6.0'
  ```

- **Ask what a statement would do, without running it** — `relate query --classify` plans the statement exactly as sent (parameters bound, nothing executed) and reports the plan-derived query type, plan tree and plan-time notifications, rendered like an `EXPLAIN` run; every client surface gained the same entry point — Python, JavaScript, Java, Go, Swift, .NET, the WASM bundle, the C ABI — and a `PROFILE`-prefixed write classifies as the write without touching the graph. Example:

  ```bash
  relate query --classify --mode envelope "PROFILE CREATE (n)"
  ```

- **Vector stores shrank, and vector search got leaner** — vectors are stored as packed buffers instead of one JSON number per coordinate (a 10,000 × 384 `FLOAT32` store's checkpoint goes 63 MB → 21 MB; its open peak 306 → 82 MiB over Parquet, 441 → 54 MiB over JSON), the packed `f32` search matrix is deleted (about 404 MiB less resident memory at 100,000 × 1024, with exact scans staying within about 1.4× of its speed), and `BINARY`-quantized indexes — the DDL default — are served by the binary companion automatically: exact scores, recall@10 measured 1.000 on real embedding sets (unstructured data trades recall for scan work through the expansion factor, floored at 24). Example:

  ```cypher
  PROFILE MATCH (n:Doc) SEARCH n IN (VECTOR INDEX doc FOR $q LIMIT 10) SCORE AS s
  RETURN n.id, s
  ```

- **Shortest paths honor relationship predicates at search speed** — `-[r:R WHERE …]->` and relationship property maps ride the shortest-path search's own admission instead of enumerating every trail: on a 300-node braided chain with a 200-hop bound, a predicate that skips nothing went from no answer in 43.5 s to about a millisecond, and a cut that leaves no route is proven by exhaustion. Unbound, open and repeated-end `SHORTEST` selectors run on the same engine. Example:

  ```cypher
  MATCH (a:Seg {id: 1}), (b:Seg {id: 150})
  MATCH p = ALL SHORTEST (a)-[r:R WHERE NOT r.k IN $cut]->{0,200}(b)
  RETURN size(relationships(p)) AS hops
  ```

---

### Changes by area

#### Performance & memory
- Full-text `SEARCH` and the `db.index.fulltext.query*` procedures read the index's posting lists and cache the inverted corpus across statements — absent and rare terms no longer scan the whole population, and repeated scans of one index inside a statement stop re-scanning per row (`#1286`).
- A range filter on an unindexed key whose bound is a parameter is priced from the parameter's value, so the planner picks the cheaper start for selective and unselective bounds alike; a cached plan re-checks on every hit and re-plans when a later value's selectivity moves.
- `substring()`, `left()`, `right()` and string slicing are about 26× faster at long ASCII offsets.
- Small maps got cheaper: up to 16 entries live in a fitted sorted vector — a list of 500k one-key maps peaks near 230 MB instead of 625 MB.
- Projection items that don't read the row are built once per run and shared across rows, and row-mapping `WITH` and `RETURN … NEXT` boundaries stream instead of collecting — `UNWIND range(1, 6000000)` pipelines that used to refuse at the 256 MB single-value cap now answer (`#1314`, `#1348`).
- `reduce()` no longer re-walks or copies its accumulator per step — a 100k-element list carried through 10,000 steps drops from 3.3 s to 20 ms, and appending to a list accumulator is linear.
- Expression-bodied local functions expand inline at the call site: up to 21× faster per call, and they no longer count against the nested-evaluation budget.
- Opening a store with `FLOAT32` vectors no longer pays a per-coordinate dispatch on the open path — a 100k-vector open is back to about 1.01× the instructions of the build before that regression.
- `FLOAT16` and `BFLOAT16` vectors take two bytes per coordinate in memory and on disk, and a vector stored without a declared coordinate type now defaults to `FLOAT16`; declared coordinate types are never narrowed.
- A re-created vector index uses its companion again, a cancelled companion build stops at the next chunk boundary, and `SEARCH` on a `BINARY` index returns the exact top-k up to the estimator's stated error (the expansion factor must now be positive and at most 1000).
- A cancelled or timed-out hub-heavy shortest-path search returns within about a millisecond of the cancel (`#1160`), and `SHORTEST k` between a node and itself no longer hangs when no closed trail runs through it.

#### Cypher language & conformance
- `SHOW DATABASES YIELD` exposes the verbose id and polled columns — `databaseID`, `serverID`, `lastCommittedTxn`, `replicationLag` and the primaries/secondaries counts — beside the thirteen defaults a bare `SHOW DATABASES` keeps.
- Temporal strings parse and reject exactly as the reference engine does: strict year widths (unsigned years are four digits, signed years up to nine, expanded year-month/ordinal/quarter spellings at any width), week-date tails and day-of-week bounds, sub-nanosecond fractions and second-of-minute 60 refused, lowercase `t`/`z` designators and `T`-designated times accepted, negative week years parsed, and whitespace against designators, separators and zone tails rejected.
- Zoned datetimes behave like the reference: `[UTC]`/`[GMT]` ids stay in the value across rendering, comparison and the wire, DST fall-back literals resolve at the earlier occurrence, zoned datetime ± duration re-resolves the offset across DST, far-year arithmetic no longer errors early, and `duration.between` decomposes pairs on the start's local timeline — month-end, DST-crossing, mixed naive/zoned and time+datetime pairs all answer the reference's durations.
- Arithmetic answers what the reference answers: number-literal products fold their literals first and re-fold rewritten chains around negated constants, duration scaling and division are component-wise and bit-exact, and duration overflows carry the reference's `ArgumentError` texts while repeated or out-of-order components are refused outright.
- Type mismatches the reference refuses during semantic analysis are now compile-time errors with its own sentences — boolean positions, arithmetic operands, builtin argument shapes and arities (`toUpper(1)`, `trim(1)`, `keys()`), map-projection targets, map-form `SET` right-hand sides, nested aggregates and `LOAD CSV` field arithmetic — instead of silent zero-row results or per-row runtime errors.
- Names resolve before anything folds: an unbound variable behind a short-circuited boolean operand (`true OR zz`) is the compile-time undefined-variable error, and property access on a statically-known non-map scalar is refused up front.
- Aggregation matches the reference: an aggregate beside a constant's or a parameter's property access (`count(*) * $p.x`) is accepted, a `NEXT`-chain column beside an aggregate must be a grouping key, an aggregate in a `WHERE` beside a quantified pattern is refused, and invalid percentile arguments reject even over empty input.
- Writes are checked per-write: uniqueness and key constraints fire at each write (not just over the statement's final state), property-existence constraints check when the explicit transaction commits (bounded by the statement timeout), a node deleted with its relationships in separate clauses succeeds, `SET` on a null target skips the right-hand side, and reads after writes see every write across the 1,024-row batching boundary (`#1190`, `#1342`).
- Pattern semantics: a quantified pattern's inner `WHERE` sees a singleton declared later in the pattern, parenthesised label-expression groups answer exactly (`(City&Person)&City` no longer matches everything), `[:A&B]` matches nothing, a doubled `IS` binds then introduces, and juxtaposed node patterns are rejected in `MATCH`, `CREATE`/`MERGE` and comprehensions with the reference's message (`#1095`).
- Regular expressions are the Java dialect: lookahead and lookbehind, backreferences, `\R` and `\Q…\E` are accepted, a chained `=~` is a syntax error, and class escapes (`\w`, `\s`, `\d` and complements) and POSIX bracket classes are ASCII as Java reads them — a pattern that relied on Unicode-wide classes spells `\p{L}` now (`#1199`).
- `CALL` bodies follow the reference's composition rules: nested procedure calls are judged by their call site, void calls keep their rows in `EXISTS`/`COUNT`, distinct `UNION` arms inside `COUNT` are judged branch-by-branch, a conditional whose arms disagree is refused at plan time, and an updating query with an in-query `YIELD` returns no rows (`#1092`, `#1150`, `#1300`).
- Scope rules: `WITH DISTINCT * WHERE` keeps procedure-yielded, `MERGE`-bound and subquery-exported variables in scope (`#1143`), a variable imported through `CALL (x) { … }` is an outer value inside the body, and a `UNION` arm's `CALL (*) { … } RETURN *` declares only its own columns (`#1337`).
- Grammar odds and ends: `ALL` after `RETURN`/`WITH` is a variable when no return item can follow, closed unions mixing `NOT NULL` with `NOTHING` parse, a parenthesised label predicate works in `INSERT` property maps, a quoted string-literal map key is a syntax error, and a parenthesised operand followed by `-` is a subtraction, not a pattern (`#1239`).
- Relationship patterns accept the openCypher Unicode dash and arrowhead spellings — `MATCH (a)-[r]–(b)` parses and runs, mixing the Unicode and ASCII forms freely at every position — while arithmetic minus stays ASCII (`#1345`).
- `CALL { … } IN TRANSACTIONS` bodies that both read and write run one execution per row, so each execution observes the earlier executions of its batch (`#1093`); the preview `local-callables` surface gained `DEFINE PROCEDURE p() :: VOID`, unit-subquery treatment for a local procedure ending a body, and the right redundant-procedure notification (`#1053`).
- Ontology procedures (`preview: ontology`): `db.ontology.set` accepts any released Ontology Graph Spec version and re-stamps to the latest — now `1.2.0` — with the published spec library's validation and canonical forms, `apply` handles property-less endpoint nodes and answers one map per skipped part, and the capability row is renamed `ontology.supported_version` (`#1084`, `#1094`, `#1372`).
- Full-text query syntax supports exact phrase terms (`"multi word"`, `field:"multi word"^2`) matching adjacent tokens within one indexed field, backslash-escapes every Lucene query-syntax character, and names the offending character in its syntax errors.
- Index hints: an unfulfillable hint — a `TEXT` hint over a non-string value, a property occurring only under `XOR` — is refused at compile time, while a hint on a label-disjunction arm and a pattern's inline property map now fulfil it (`#1182`, `#1230`).
- Statement metadata and admin edges: a negative `SKIP`/`LIMIT` after `SHOW … YIELD` is a syntax error, a non-string `SHOW DATABASE $name` parameter an argument error, `SHOW DATABASES` inside a nested body is the off-system rejection, a standalone `CALL` on an empty store answers its signature columns (`CALL db.labels()` lists `label` with no rows) (`#1225`), and a `SEARCH`-driven label-less `MATCH` no longer raises the spurious all-nodes-scan notification (`#1429`).
- Access modes: a statement whose `CALL` subquery only reads is classified `r` — read-only surfaces accept it now (`#1434`) — and a write inside an explicit transaction on a read-only database is refused at the statement, as in auto-commit, instead of only at commit (`#1437`).
- Odds and ends: a property value over the 8175-byte index-key cap fails when it lands on an indexed property (`#1198`), `point.withinBBox` answers null for non-point arguments, the temporal `truncate` builtins take the reference's unit names, null-argument error and unit-vs-kind codes, `linenumber()`/`file()` work after a non-aggregating `WITH`, and `LOAD CSV` fails on an unclosed quote and keeps its row variable visible inside `CALL` bodies.

#### CLI
- `relate import --graph-type` derives a graph type from the import's headers — the id column becomes the key, other properties are typed and optional, each relationship type gets a pattern — so the imported store refuses a mistyped value or a duplicate key afterwards, at the same import cost (`#1110`).
- `--load-csv-max-bytes` (and `RELATE_LOAD_CSV_MAX_BYTES`) raises the per-file `LOAD CSV` cap from its 8 MiB default up to 64 MiB, and the over-limit refusal now names the cap and every way past it (`#1288`).
- The `--logical-graph-size-limit` refusal names the refused write's size and the flag (`#1419`), and a hop bound above the 2000 ceiling is told to lower the path bound to the resolved limit instead of a flag that cannot admit it (`#1412`).
- `relate push` writes to Neo4j 2026.04 again — each batch is sent at the lowest typed-JSON dialect its values need, where one fixed dialect used to be rejected (so `push` could not write to that server at all while `pull` worked) (`#1075`) — and it no longer stops on graph-type endpoint constraints when planning merge keys (`#1416`).
- `relate pull` from a Neo4j 5.x source copies node and relationship uniqueness constraints instead of skipping them, so the pulled store refuses duplicate keys and `push` plans real merge keys (`#1147`).
- A failed multi-statement run reports the true durability partition — autocommit statements and committed blocks count as committed, the still-open transaction's statements do not (`#1149`).
- Flags before the verb no longer vanish: a pre-verb `--database` on `serve`, `info`, `import`, `pull` and `push` is redirected to its post-verb spelling, and pre-verb riders on `relate run` are refused at parse instead of silently running writable.
- A rejected flag is never suggested back as its own correction (`skill list --force` no longer offers `Did you mean '--force'?`) (`#1231`), and a leading UTF-8 byte-order mark no longer breaks piped scripts on Windows (`#1457`).

#### Bindings & clients
- A UUID keeps its type across every surface: `uuid()` results and stored UUID properties compare equal to Python `uuid.UUID` parameters, the HTTP typed response tags them `UUID` where it tagged `STRING` before, the C ABI gained the value kind, and every client reads its natural UUID type (`#1097`).
- Node client: `Database#close()` and `Connection#close()` release handles — closing a file store is the one way it becomes reopenable in the same process, and closing a connection rolls back its open transaction (`#1141`).
- WASM: explicit transactions — `begin()`, `commit()` and `rollback()` run statements (a whole `executeScript` included) inside one transaction, they see their own uncommitted writes, and `commit()` answers the store's bookmark (`#1251`).
- WASM: `setStatementTimeout(ms)` stops one statement without killing the worker (`#1420`), `execute()` takes a per-call options object — `{ readOnly: true }` arms the read access mode for one statement (`#1425`) — `open` takes the engine knobs other surfaces read from the environment (`#1107`), and `parseEnvelope` reads 64-bit integers exactly where `JSON.parse` rounds (`#1111`).
- The WASM walk engine is explicitly stack-safe: deep variable-length traversals no longer abort with `Maximum call stack size exceeded` (1.5.0 trapped around 450 hops on the default stack).
- Python: `Connection.memory_usage()` reports the engine's logical memory charge as a named tuple (`#1189`), far-year dates cross as canonical ISO strings instead of raising (`#1291`), and a writable open-then-close with nothing committed writes no byte.
- The C ABI's error shape carries a machine-readable `kind` beside the classification, and the embedded clients surface the engine's own storage, lock and IO messages instead of a fixed internal error (`#1087`).
- Rust: `Connection::commit_cancellable` stops a commit from another thread, and the static-check errors now carry the offending operand's byte-range span (`Error::unlocated()` reads the plain form).
- Arrow export refuses an inexact `FLOAT64` vector coordinate at write instead of silently rounding it (`#1423`).

#### Servers & protocols
- Under the typed Query API content type, request payload shapes match the wire contract exactly — `Integer`/`Float` and vector coordinates are JSON strings, a `Point` is its EWKT string (the legacy `coordinates` object no longer folds to a map), a `Vector` carries its `coordinatesType`, and anything else is a 400 naming the parameter and tag.
- Typed request parameters on `relate serve` bind the Cypher type their `$type` tag names — temporals bind temporal types, a UUID binds UUID, and a Vector honors its coordinates type (`#1077`).
- The HTTP CORS preflight allows `DELETE`, so a browser from an allowlisted origin can roll back an open transaction.
- MCP read/write tools and HTTP read transactions quote a gated statement's syntax error as sent — the caret lands at the caller's own column, never inside a wrapped `EXPLAIN` (`#1224`).

#### Storage & durability
- Read-only and ephemeral opens (`--load`, `--read-only`, `serve --read-only`, `clone`) load a plain folder of markdown straight into memory with zero disk mutations — no sidecar, lock or WAL files appear on the source directory, and a folder of non-hidden markdown files (or a committed ontology) is detected on its own (`#1379`).
- Wide-column Parquet checkpoints store uniform vector properties as typed fixed-size columns instead of base64 in the residual JSON column (the storage manifest version bumps, with automatic migration of older stores on open).
- JSON-snapshot opens stream rows into bounded install slices — the transient memory beyond the snapshot's own bytes roughly halves (22.5 MB → 11.7 MB on a 7.2 MB checkpoint), and many concurrent re-opens cost about 1.6× the held state instead of 2.0×.
- JSON and markdown checkpoints keep a stored UUID a UUID on disk, and UUID cells render unquoted in table and CSV output (the Cypher literal form is `uuid('…')`).
- A markdown vault that opens is a vault whose every node is fully loaded — unparseable frontmatter fails the open naming the file and the line (`#1089`).
- Vault label keys are enforced end to end: a key that disagrees with its filename, a `(label, key)` pair held by two files, and a wikilink onto a claimed identity all refuse at the open or the checkpoint, naming the file(s) (`#1377`).
- Opening a folder that holds files but no store of any release names the two ways forward — the markdown snapshot format or a new directory — instead of a misleading migration error (`#1426`).
- Concurrent first opens of a store still carrying legacy ownership markers serialize instead of failing spuriously.
- A process forked after a parallel store load no longer hangs in its first `connect` (Python `multiprocessing` with `fork`).

#### Agent-friendliness
- The structured plan document (Python, the C ABI, the clients over it, MCP) now carries the operator counter groups the CLI, HTTP and Bolt output already had — `vector_scan`, `expand_into` and `hash_join` under an operator's `actual` — and `PROFILE` names the shortest-path rung that served a `MATCH` (`#1114`).
- MCP `write_cypher` returns the rows of a statement ending in `RETURN` beside its mutation counters.

#### Packaging & compliance
- Every Linux artifact honors the documented `glibc 2.35` floor again — the Node client's native library and the arm64 CLI required `glibc 2.39` and refused to load on Debian 12 and Ubuntu 22.04; the release now fails if any shipped Linux binary exceeds the floor (`#1148`).

#### Docs & guides
- The API docs now explain how the two store forms share: a native directory store admits one writer plus read-only readers, while a `.rl` bundle admits one process at a time — choose a directory store when a reader must run beside a long-lived writer.

#### Internal
- Plus this release's internal maintenance pull requests — no user-facing change; the complete list is in the full changelog below.
