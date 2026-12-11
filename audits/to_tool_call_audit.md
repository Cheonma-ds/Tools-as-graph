# Deterministic Audit: `zhangdw/to-tool-call-datasets`

- **Files audited:** 10 JSONL files (completed in 19.77s)
- **Global unique tools (by `name`):** 45,360
- **Global unique tools (by `name + canonical schema`):** 66,208
- **Tool schemas shared across >=2 files:** 16,396

## Per-File Breakdown

| File | Samples | Multi-Tool Tasks | Parallel Turns | JSON Resp Rate | Unique Tools (Schema) | Called Tools (>=3 tasks) | Inferred Output Keys | String Params | Prompt-Echo Drop (FEEDS) | Eval Multi-Tool Seen (>=1 / >=3) | Eval Seq Edge Recall | Eval Clean FEEDS Recall |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `apigen_mt_5k.jsonl` | 11,631 | 10,672 (91.8%) | 0 | 100.0% | 26 (name: 67) | 40 / 67 | 20 | 78.6% | 31.3% (17,114 clean) | 99.0% / 98.4% | 98.1% | 98.6% |
| `buttoninstruct.jsonl` | 17,531 | 13,747 (78.4%) | 5,623 | 100.0% | 21,093 (name: 13,874) | 6,289 / 19,032 | 11,376 | 2.7% | 31.2% (51,212 clean) | 39.2% / 2.3% | 35.6% | 34.4% |
| `glaive_function_calling_v2.jsonl` | 16,948 | 11 (0.1%) | 3 | 100.0% | 9,388 (name: 905) | 1,101 / 8,367 | 4,305 | 58.8% | 0.0% (1 clean) | 33.3% / 0.0% | 25.0% | — |
| `graphsyn.jsonl` | 78,444 | 32,126 (41.0%) | 17,202 | 100.0% | 14,730 (name: 14,730) | 11,494 / 13,630 | 9,475 | 68.6% | 62.1% (9,149 clean) | 78.6% / 48.1% | 51.0% | 63.5% |
| `hardgen_bfcl_multi_turn.jsonl` | 8,281 | 8,235 (99.4%) | 8,186 | 100.0% | 130 (name: 631) | 276 / 588 | 79 | 61.4% | 52.4% (1,243 clean) | 93.9% / 89.9% | 91.9% | 93.3% |
| `looptool_23k_messages.jsonl` | 23,040 | 17,954 (77.9%) | 13,372 | 100.0% | 21,468 (name: 20,814) | 8,190 / 13,966 | 9,258 | 69.4% | 75.7% (3,567 clean) | 66.1% / 34.5% | 53.4% | 60.1% |
| `tau_train.jsonl` | 6,450 | 6,391 (99.1%) | 0 | 100.0% | 16 (name: 16) | 12 / 13 | 9 | 87.2% | 25.3% (13,660 clean) | 99.8% / 99.3% | 99.4% | 99.9% |
| `toolace.jsonl` | 5,560 | 1,006 (18.1%) | 1,709 | 100.0% | 10,063 (name: 9,276) | 423 / 4,754 | 229 | 75.8% | 44.4% (20 clean) | 17.8% / 1.0% | 28.1% | 0.0% |
| `when2call.jsonl` | 10,050 | 8 (0.1%) | 32 | 100.0% | 5,250 (name: 3,360) | 1,262 / 2,576 | 4 | 38.3% | 0.0% (0 clean) | 0.0% / 0.0% | — | — |
| `xlam_function_calling_60k.jsonl` | 67,014 | 22,941 (34.2%) | 33,838 | 100.0% | 6,872 (name: 3,657) | 3,835 / 4,751 | 4 | 38.9% | 0.0% (0 clean) | 91.0% / 77.7% | — | — |
