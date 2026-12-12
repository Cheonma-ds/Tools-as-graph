# Public Tool-Call Dataset Used in TAG

**Version:** `1.0`  
**AGY CLI Session ID:** `55e95481-897d-48b9-9906-5cbee1401a48`

## Changelog
- `1.0` — Replaced the verbatim upstream Hugging Face dataset card with a concise project note documenting the publicly available dataset used by TAG, how it is split and used, download instructions, and citations.

---

## Dataset Source

This directory holds the publicly available **[To-Tool-Call Datasets](https://huggingface.co/datasets/zhangdw/to-tool-call-datasets)** corpus from Hugging Face (`10` harmonized Qwen3-format JSONL files, `244,949` conversations, `~2.2 GB` total). The raw `*.jsonl` files are gitignored so the repository stays lightweight; the prebuilt Relate databases are already shipped in [`stores/graphsyn.rl`](../../stores/graphsyn.rl) and [`stores/looptool_23k.rl`](../../stores/looptool_23k.rl).

---

## How TAG Uses This Dataset

1. **Corpus Selection:** After auditing all `10` subsets (`66,208` declared tool schemas, `0%` with declared `outputSchema`; see [`audits/to_tool_call_audit.md`](../../audits/to_tool_call_audit.md)), we selected the two large multi-turn subsets that pair thousands of unique tools with `100%` JSON-parseable `<tool_response>` payloads:
   - **`graphsyn.jsonl`** (`78,444` conversations → **`14,730` unique tools**): broad multi-domain tool catalog with rich multi-step chains (`41%` multi-tool).
   - **`looptool_23k_messages.jsonl`** (`23,040` conversations → **`21,468` unique tools**): RapidAPI / ToolBench-style catalog with domain categories, heavy parallel calling (`78%` multi-tool), and real variation in tool error rates.
2. **Strict 80% / 20% Train–Eval Split (`row_idx % 5`):**
   - **80% Training Split (`row_idx % 5 != 0`):** Used offline by `scripts/ingest_mcp_graph.py` to build the Relate graph—extracting `Tool`/`Param`/`OutputKey`/`Domain` nodes, `384`-dim `BAAI/bge-small-en-v1.5` tool embeddings, exogenous-subtracted `FEEDS` / `FEEDS_PARAM` dataflow edges (`96%` audited clean precision), within-turn `FOLLOWED_BY` / `CO_OCCURS` usage edges, and historical `call_count` / `error_rate` statistics.
   - **20% Unseen Eval Split (`row_idx % 5 == 0`):** Strictly excluded from graph construction and used only to benchmark **Tools as Graphs** against **Plain Flat Search** and **History-Boosted Flat Search** across the full pooled catalogs (`14,730` and `21,468` tools).

---

## Re-Downloading the Raw Files (Optional)

You only need the raw JSONLs if you want to rebuild `stores/*.rl` from scratch or re-run `scripts/eval_tag.py`:

```bash
hf download zhangdw/to-tool-call-datasets graphsyn.jsonl looptool_23k_messages.jsonl \
  --type dataset \
  --local-dir trace_datasets/to-tool-call-datasets
```

---

## Citations & License Attribution

The harmonized Hugging Face dataset card is released under **Apache-2.0**, while individual upstream corpora retain their original licenses and citation terms.

- **Harmonized Corpus:** Dawei Zhang (2026), *To-Tool-Call Datasets: Unified Qwen3-Style Tool-Call Training Corpora*. Hugging Face Dataset: [https://huggingface.co/datasets/zhangdw/to-tool-call-datasets](https://huggingface.co/datasets/zhangdw/to-tool-call-datasets)
- **LoopTool-23k (`looptool_23k_messages.jsonl`):** [https://huggingface.co/datasets/zhangkangning/LoopTool-23k](https://huggingface.co/datasets/zhangkangning/LoopTool-23k) (ToolBench / RapidAPI-style multi-turn trajectories)
- **GraphSyn (`graphsyn.jsonl`):** GraphSyn synthetic multi-step tool-graph rollouts included in `zhangdw/to-tool-call-datasets`

```bibtex
@misc{to_tool_call_datasets2026,
  title        = {To-Tool-Call Datasets: Unified Qwen3-Style Tool-Call Training Corpora},
  author       = {Dawei Zhang},
  year         = {2026},
  howpublished = {Hugging Face Dataset},
  url          = {https://huggingface.co/datasets/zhangdw/to-tool-call-datasets}
}
```
