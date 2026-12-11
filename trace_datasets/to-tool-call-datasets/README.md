---
license: apache-2.0
pretty_name: "To-Tool-Call Datasets"
task_categories:
- text-generation
- question-answering
language:
- en
tags:
- tool-use
- tool-call
- function-calling
- agent
- qwen3
- sft
- grpo
- multi-turn
- parallel-tool-calling
- jsonl
size_categories:
- 100K<n<1M
---

# 🛠️ To-Tool-Call Datasets

### A unified Qwen3-style tool-call corpus for SFT, GRPO, and agent training

<p align="center" style="text-align:center; white-space:nowrap;"><a href="https://huggingface.co/datasets/zhangdw/to-tool-call-datasets"><img src="https://img.shields.io/badge/Hugging%20Face-Dataset-yellow?logo=huggingface" alt="Hugging Face Dataset" style="display:inline-block; vertical-align:middle; margin:0 3px;"></a>&nbsp;<img src="https://img.shields.io/badge/License-Apache--2.0-blue" alt="License Apache 2.0" style="display:inline-block; vertical-align:middle; margin:0 3px;">&nbsp;<img src="https://img.shields.io/badge/Samples-244%2C949-00b894" alt="244,949 samples" style="display:inline-block; vertical-align:middle; margin:0 3px;">&nbsp;<img src="https://img.shields.io/badge/Files-10%20JSONL-6c5ce7" alt="10 JSONL files" style="display:inline-block; vertical-align:middle; margin:0 3px;">&nbsp;<img src="https://img.shields.io/badge/Format-Qwen3%20messages-fd79a8" alt="Qwen3 messages format" style="display:inline-block; vertical-align:middle; margin:0 3px;"></p>

<p align="center">
  <b>To-Tool-Call Datasets</b> is a curated mirror of public tool-call and function-calling corpora, re-serialized into one training-ready <code>messages</code> JSONL convention.
</p>

<p align="center">
  <a href="#-quick-start"><b>Quick Start</b></a> ·
  <a href="#-dataset-at-a-glance"><b>At a Glance</b></a> ·
  <a href="#-format-contract"><b>Format</b></a> ·
  <a href="#-source-profiles"><b>Sources</b></a> ·
  <a href="#-training-notes"><b>Training Notes</b></a>
</p>

---

> [!IMPORTANT]
> This repository is a **format-harmonization layer**, not a new claim of ownership over the upstream datasets. The aggregate card is Apache-2.0, while individual sources retain their original licenses, access rules, and citation requirements. Please check the upstream source before commercial use, redistribution, or benchmark reporting.

## ✨ Why This Dataset?

Public tool-call datasets ship in many incompatible schemas — OpenAI `tool_calls`, ShareGPT, ToolBench raw, BFCL JSON, Glaive-style XML, etc. Training a single model on the union of them requires harmonizing:

1. **Container**: `{"messages": [{"role", "content"}, ...]}`, one JSON object per line.
2. **Tool inventory**: rendered inside the system prompt under a `# Tools\n\n<tools>{...JSONL...}</tools>` block (Qwen3 chat template convention).
3. **Tool call**: emitted by `assistant` as a `<tool_call>{"name": ..., "arguments": ...}</tool_call>` block inside `content` (no separate `tool_calls` field).
4. **Tool response**: replayed as a `user` message wrapping `<tool_response>{...}</tool_response>`.
5. **Tool schema**: **flat** form — `{"name", "description", "parameters", ...}` — *not* the nested `{"type": "function", "function": {...}}` form.

Every sample in every file in this repo conforms to the above. You can `cat *.jsonl` and feed directly to a Qwen3 tokenizer with `apply_chat_template`.

This dataset is designed to make the common training decisions explicit:

- **Which data should I use for single-turn function calling, multi-turn execution, or parallel calls?**
- **Can I concatenate multiple public corpora without changing the chat template?**
- **Where do tool inventories, tool calls, and tool responses live in the serialized conversation?**
- **Which sources contain final natural-language labels instead of only `<tool_call>` supervision?**

## 📦 Dataset at a Glance

<table>
  <tr>
    <td align="center"><b>244,949</b><br/>training samples</td>
    <td align="center"><b>10</b><br/>public source files</td>
    <td align="center"><b>~2.4 GB</b><br/>JSONL on disk</td>
    <td align="center"><b>1</b><br/>unified format</td>
  </tr>
  <tr>
    <td align="center"><b>Multi-turn</b><br/>agent trajectories</td>
    <td align="center"><b>Parallel calls</b><br/>multiple tools per turn</td>
    <td align="center"><b>Tool responses</b><br/>executed observations</td>
    <td align="center"><b>Text labels</b><br/>clarify / refuse / summarize</td>
  </tr>
</table>

### Included source inventory

`APIGen-MT` · `ButtonInstruct` · `Glaive Function Calling v2` · `GraphSyn` · `BFCL-style HardGen` · `LoopTool-23k` · `τ-bench train` · `ToolACE` · `When2Call` · `xLAM Function Calling 60k`

### Training signal map

| Goal | Good starting files | Why |
|---|---|---|
| Long-horizon multi-turn behavior | `apigen_mt_5k.jsonl`, `looptool_23k_messages.jsonl`, `tau_train.jsonl` | Higher median message counts and repeated tool-response rounds. |
| Parallel tool calling | `hardgen_bfcl_multi_turn.jsonl`, `xlam_function_calling_60k.jsonl`, `toolace.jsonl`, `buttoninstruct.jsonl` | Large share of labels with 2+ `<tool_call>` blocks in one assistant turn. |
| General function-calling coverage | `graphsyn.jsonl`, `glaive_function_calling_v2.jsonl`, `xlam_function_calling_60k.jsonl` | Large scale and broad tool-schema diversity. |
| Tool-use decision boundary | `when2call.jsonl`, `looptool_23k_messages.jsonl` | Useful for when-to-call and non-call/text-label behavior. |
| Fixed-domain support agents | `tau_train.jsonl` | Stable retail / airline tool inventory with realistic support conversations. |

## 🚀 Quick Start

Download a single file with the Hugging Face CLI:

```bash
hf download zhangdw/to-tool-call-datasets looptool_23k_messages.jsonl \
  --type dataset \
  --local-dir data/to-tool-call-datasets
```

Stream one source file with `datasets`:

```python
from datasets import load_dataset

url = "https://huggingface.co/datasets/zhangdw/to-tool-call-datasets/resolve/main/looptool_23k_messages.jsonl"
ds = load_dataset("json", data_files=url, split="train", streaming=True)

sample = next(iter(ds))
print(sample["messages"][0]["role"])   # system
print(sample["messages"][-1]["role"])  # assistant, usually the label to predict
```

Stream a mixed training set:

```python
from datasets import load_dataset

base = "https://huggingface.co/datasets/zhangdw/to-tool-call-datasets/resolve/main"
files = [
    f"{base}/graphsyn.jsonl",
    f"{base}/xlam_function_calling_60k.jsonl",
    f"{base}/looptool_23k_messages.jsonl",
    f"{base}/tau_train.jsonl",
]

train = load_dataset("json", data_files=files, split="train", streaming=True)
for sample in train:
    messages = sample["messages"]
    # Apply assistant-only loss masking in your trainer.
    break
```

Local JSONL inspection still works directly:

```python
import json

samples = []
for fname in ["looptool_23k_messages.jsonl", "tau_train.jsonl", ...]:
    with open(fname) as f:
        for line in f:
            samples.append(json.loads(line))

print(samples[0]["messages"][0]["role"])   # 'system'
print(samples[0]["messages"][-1]["role"])  # 'assistant'  (label to predict)
```

## 🗂️ Dataset Files

| File | Samples | Size | Median msgs / sample | Median user turns | Last-assistant output mix |
|---|---:|---:|---:|---:|---|
| `apigen_mt_5k.jsonl` | 11,631 | 274.5 MB | 11 | 5 | 100% single tool_call |
| `buttoninstruct.jsonl` | 17,531 | 117.4 MB | 5 | 2 | 77% single / 23% parallel |
| `glaive_function_calling_v2.jsonl` | 16,948 | 80.2 MB | 5 | 2 | ~100% single |
| `graphsyn.jsonl` | 78,444 | 681.9 MB | 5 | 2 | 83% single / 17% parallel |
| `hardgen_bfcl_multi_turn.jsonl` | 8,281 | 198.5 MB | 7 | 3 | 15% single / 85% parallel |
| `looptool_23k_messages.jsonl` | 23,040 | 441.3 MB | 11 | 5 | 63% single / 25% parallel / 12% text |
| `tau_train.jsonl` | 6,450 | 116.0 MB | 9 | 4 | 100% single |
| `toolace.jsonl` | 5,560 | 34.4 MB | 3 | 1 | 69% single / 31% parallel |
| `when2call.jsonl` | 10,050 | 53.5 MB | 3 | 1 | ~100% single |
| `xlam_function_calling_60k.jsonl` | 67,014 | 356.3 MB | 3 | 1 | 50% single / 50% parallel |
| **Total** | **244,949** | **~2.4 GB** | — | — | — |

"Last-assistant output mix" classifies the **last assistant message** (usually the label being learned) by counting `<tool_call>` blocks:
- **single** = exactly one `<tool_call>`
- **parallel** = two or more `<tool_call>` blocks in the same turn
- **text** = no `<tool_call>` (a clarification / refusal / summary in natural language)

## 🧱 Format Contract

Every file follows the same container, role set, tool-rendering convention, and tool-call syntax.

| Component | Unified convention |
|---|---|
| Container | One JSON object per line: `{"messages": [{"role", "content"}, ...]}`. |
| Tool inventory | Pre-rendered in the system prompt under `# Tools` and `<tools>...</tools>`. |
| Tool schema | Flat tool objects: `{"name", "description", "parameters", ...}`. |
| Assistant tool call | Serialized inside `assistant.content` as `<tool_call>{"name": ..., "arguments": ...}</tool_call>`. |
| Tool response | Replayed as a `user` message containing `<tool_response>...</tool_response>`. |
| Chat template | Use Qwen3 chat templating with `tools=None`; tools are already inside the system message. |

Minimal example:

```json
{
  "messages": [
    {"role": "system",    "content": "<system prompt with # Tools block>"},
    {"role": "user",      "content": "<user query>"},
    {"role": "assistant", "content": "<tool_call>\n{\"name\": \"...\", \"arguments\": {...}}\n</tool_call>"},
    {"role": "user",      "content": "<tool_response>\n{...json...}\n</tool_response>"},
    {"role": "assistant", "content": "<tool_call>...</tool_call>"}
  ]
}
```

System prompt template, idealized:

```text
You are an assistant operating in a tool-using multi-turn conversation.
... (task description) ...

# Tools

You may call one or more functions to assist with the user query.

You are provided with function signatures within <tools></tools> XML tags:
<tools>
{"name": "fn_a", "description": "...", "parameters": {"type": "object", "properties": {...}, "required": [...]}}
{"name": "fn_b", "description": "...", "parameters": {...}}
</tools>

For each function call, return a json object with function name and arguments within <tool_call></tool_call> XML tags:
<tool_call>
{"name": <function-name>, "arguments": <args-json-object>}
</tool_call>
```

> [!NOTE]
> The tool inventory is **JSONL inside the `<tools>` block**: one tool per line, no commas, not a JSON array.

## 🧭 Example Workflows

<details open>
<summary><b>Inspect one sample and its final label</b></summary>

```python
import json

path = "looptool_23k_messages.jsonl"
with open(path, "r", encoding="utf-8") as f:
    sample = json.loads(next(f))

messages = sample["messages"]
label = messages[-1]

print(len(messages))
print(label["role"])
print(label["content"][:500])
```

</details>

<details>
<summary><b>Count single, parallel, and text labels</b></summary>

```python
import json
from collections import Counter

counter = Counter()

with open("xlam_function_calling_60k.jsonl", "r", encoding="utf-8") as f:
    for line in f:
        label = json.loads(line)["messages"][-1]["content"]
        n_calls = label.count("<tool_call>")
        if n_calls == 0:
            counter["text"] += 1
        elif n_calls == 1:
            counter["single"] += 1
        else:
            counter["parallel"] += 1

print(counter)
```

</details>

<details>
<summary><b>Render Qwen3 training text</b></summary>

```python
from transformers import AutoTokenizer

tokenizer = AutoTokenizer.from_pretrained("Qwen/Qwen3-8B")

text = tokenizer.apply_chat_template(
    sample["messages"],
    tokenize=False,
    add_generation_prompt=False,
    tools=None,  # Tools are already pre-rendered in the system message.
)
```

</details>

## 🧩 Source Profiles

<details open>
<summary><b><code>apigen_mt_5k.jsonl</code> — APIGen-MT-5K multi-turn agent traces</b></summary>

- **Source**: Salesforce APIGen-MT, multi-turn agentic trajectories with stable user persona and verified tool execution.
- **Samples**: 11,631. The original 5k source is expanded here by trajectory-level segmentation.
- **Shape**: long horizons with median 11 messages and median 5 user turns; max 51 messages.
- **System prompt**: large and uniform at roughly 19k characters.
- **Tool response presence**: 10,754 / 11,631 samples contain at least one `<tool_response>` round.
- **Best for**: stable long-horizon multi-turn behavior with grounded user follow-ups.

</details>

<details>
<summary><b><code>buttoninstruct.jsonl</code> — ButtonInstruct UI-action traces</b></summary>

- **Samples**: 17,531; median 5 messages and median 2 user turns.
- **Output mix**: 77.5% single tool_call / 22.5% parallel tool_call.
- **Tool response presence**: 65.9% of samples.
- **Best for**: compact parallel-call patterns over button / UI action APIs.

</details>

<details>
<summary><b><code>glaive_function_calling_v2.jsonl</code> — Glaive Function Calling v2</b></summary>

- **Samples**: 16,948.
- **Shape**: mostly short conversations; median 5 messages and median 2 user turns.
- **Output mix**: almost all single tool calls, with only 3 parallel labels.
- **Tool response presence**: 45.3% of samples.
- **Best for**: general-purpose function-calling fundamentals.

</details>

<details>
<summary><b><code>graphsyn.jsonl</code> — GraphSyn-style synthetic tool-graph rollouts</b></summary>

- **Samples**: 78,444, the largest file in the repository.
- **Shape**: median 5 messages / 2 user turns, with a long tail up to 257 messages / 249 user turns.
- **System prompt**: median 5.4k characters, with high variance from variable tool-pool sizes.
- **Output mix**: 83% single / 17% parallel tool_call.
- **Tool response presence**: 40.8% of samples.
- **Note**: some samples end with a user turn; train-time masking should label only assistant turns.
- **Best for**: large-scale tool-graph coverage and broad general capability.

</details>

<details>
<summary><b><code>hardgen_bfcl_multi_turn.jsonl</code> — BFCL-style parallel hard cases</b></summary>

- **Samples**: 8,281; median 7 messages and median 3 user turns.
- **Output mix**: 85% parallel tool_call, the most parallel-heavy file here.
- **System prompt**: largest median prompt size at roughly 20k characters.
- **Tool response presence**: 77% of samples.
- **Best for**: teaching parallel function calling and multi-step BFCL-like patterns.

</details>

<details>
<summary><b><code>looptool_23k_messages.jsonl</code> — LoopTool-23k reformatted to messages</b></summary>

- **Source**: [LoopTool-23k](https://huggingface.co/datasets/zhangkangning/LoopTool-23k), originally released as Alpaca-style `{instruction, input, output}` triples.
- **Samples**: 23,040; median 11 messages and median 5 user turns.
- **Output mix**: 62.8% single / 24.8% parallel / 12.4% text-only.
- **Tool response presence**: 74.3% of samples.
- **Conversion notes**: minor source-template deviations were normalized; ToolBench-style `category` fields are retained in tool schemas.
- **Best for**: refusal, clarification, final-answer behavior, and ToolBench / RapidAPI-style APIs.

</details>

<details>
<summary><b><code>tau_train.jsonl</code> — τ-bench training trajectories</b></summary>

- **Samples**: 6,450; median 9 messages and median 4 user turns.
- **System prompt**: constant 14,103 characters across every sample.
- **Output mix**: 100% single tool_call.
- **Tool response presence**: 99.3% of samples.
- **Best for**: realistic retail / airline customer-support flows with a stable tool inventory.

</details>

<details>
<summary><b><code>toolace.jsonl</code> — Team-ACE ToolACE</b></summary>

- **Samples**: 5,560; mostly single-turn with median 3 messages and median 1 user turn.
- **Output mix**: 69.3% single / 30.7% parallel.
- **Tool response presence**: 5.5% of samples.
- **Best for**: clean first-tool-call supervision with meaningful parallel-call coverage.

</details>

<details>
<summary><b><code>when2call.jsonl</code> — when-to-call supervision</b></summary>

- **Samples**: 10,050; single-turn with median 3 messages and median 1 user turn.
- **Output mix**: almost entirely single tool_call.
- **Tool response presence**: nearly zero, with 4 / 10,050 samples containing tool responses.
- **Best for**: short-prompt tool-selection precision.

</details>

<details>
<summary><b><code>xlam_function_calling_60k.jsonl</code> — Salesforce xLAM function-calling 60k</b></summary>

- **Samples**: 67,014, the second-largest file.
- **Shape**: single-turn with median 3 messages and median 1 user turn.
- **Output mix**: 50% single / 50% parallel, the most balanced split in this repository.
- **Tool response presence**: nearly zero, with 4 / 67,014 samples containing tool responses.
- **Best for**: large-scale single-vs-parallel decision boundaries with compact system prompts.

</details>

## ✅ Compatibility & Known Differences

All 10 files share the same container, role set, tool-call syntax, and flat schema. There are two source-level differences worth tracking during training:

| Difference | Impact |
|---|---|
| `<tool_response>` coverage varies widely | Some files are first-tool-call-only supervision; others contain executed multi-turn trajectories. Both are compatible with assistant-only loss masking. |
| `category` exists only in LoopTool tool schemas | It is retained from the ToolBench origin as an additional string field in the system prompt. Other files omit it. |

## 🧪 Training Notes

- **Loss masking**: compute loss only on `assistant` turns. `<tool_call>` blocks live inside `assistant.content`, so standard assistant-only masking is sufficient.
- **Tool execution during training**: not required. Observed tool outputs are already serialized as `<tool_response>` content in `user` turns.
- **Tokenizer / chat template**: use Qwen3 `apply_chat_template(messages, tools=None, tokenize=False)`. Do not pass a separate `tools` argument unless you intentionally re-render the system prompt.
- **Source weighting**: avoid blindly sampling proportional to file size if your target behavior is parallel calling, long-horizon execution, or refusal / clarification behavior. Pick mixtures based on the signal map above.
- **Evaluation hygiene**: if evaluating BFCL-like or τ-bench-like settings, check for source overlap and keep train/eval provenance explicit.

## 🛠️ Maintenance Notes

This public snapshot is maintained as a normalized JSONL corpus. The important invariants are:

- keep `messages` as the only top-level training field;
- keep tool inventories pre-rendered inside `system.content`;
- keep assistant calls inside `<tool_call>...</tool_call>` blocks;
- keep observed tool outputs inside user-side `<tool_response>...</tool_response>` blocks;
- document any source-specific schema field that is retained instead of removed.

When adding a new source, prefer a separate JSONL file plus a new row in the file table instead of silently changing an existing source file.

## ⚖️ License

This repository is released under Apache 2.0. Individual sources retain their original licenses; check each upstream dataset for terms before commercial use.

## 📚 Citation

If this aggregate repo is useful, please cite the upstream sources of the files you actually train on: APIGen-MT, ButtonInstruct, Glaive, GraphSyn, BFCL-style HardGen, LoopTool, τ-bench, ToolACE, When2Call, xLAM, and any other original releases you rely on.

You may also cite this harmonized dataset card:

```bibtex
@misc{to_tool_call_datasets2026,
  title        = {To-Tool-Call Datasets: Unified Qwen3-Style Tool-Call Training Corpora},
  author       = {Dawei Zhang},
  year         = {2026},
  howpublished = {Hugging Face Dataset},
  url          = {https://huggingface.co/datasets/zhangdw/to-tool-call-datasets}
}
```

---

<div align="center">

<b>One format, many tool-call sources: ready for agent SFT, GRPO, and controlled mixture design.</b>

</div>
