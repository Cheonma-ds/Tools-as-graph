#!/usr/bin/env python3
"""Deterministic audit of zhangdw/to-tool-call-datasets for TAG suitability.

Streams all JSONL files in trace_datasets/to-tool-call-datasets and measures:
- Sample volume, multi-turn & parallel-call rates, <tool_response> JSON rate
- Unique tool catalog size (by name and by name+canonical_schema)
- Input parameter type distribution (generic string vs typed) & outputSchema presence
- Cross-task tool reuse distribution & 80/20 task-level split coverage
- Sequence (FOLLOWED_BY) & value-flow (FEEDS) edge density, plus prompt-echo rate
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import time
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Any

DATA_DIR = Path("/home/pranay/learning/relatedb/TAG/trace_datasets/to-tool-call-datasets")
OUT_DIR = Path("/home/pranay/learning/relatedb/TAG/audits")

RE_TOOLS_BLOCK = re.compile(r"<tools>(.*?)</tools>", re.DOTALL)
RE_TOOL_CALL = re.compile(r"<tool_call>(.*?)</tool_call>", re.DOTALL)
RE_TOOL_RESP = re.compile(r"<tool_response>(.*?)</tool_response>", re.DOTALL)

BOILERPLATE_VALUES = {
    "true", "false", "null", "none", "json", "http", "https",
    "success", "failed", "error", "open", "closed", "active", "inactive",
    "string", "object", "array", "integer", "number", "boolean",
}


def canonical_schema_hash(params: Any) -> str:
    """Return a short deterministic hash of a tool's parameter schema."""
    try:
        dumped = json.dumps(params or {}, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    except TypeError:
        dumped = str(params)
    return hashlib.sha1(dumped.encode("utf-8")).hexdigest()[:12]


def parse_tools_from_system(sys_text: str) -> list[dict[str, Any]]:
    """Extract tool JSON objects from the last non-empty <tools>...</tools> block."""
    blocks = [b.strip() for b in RE_TOOLS_BLOCK.findall(sys_text) if b.strip()]
    if not blocks:
        return []
    tools: list[dict[str, Any]] = []
    # Use the largest/last non-empty block (prose instructions contain empty <tools></tools>).
    block = max(blocks, key=len)
    for line in block.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
            if isinstance(obj, dict) and "name" in obj:
                tools.append(obj)
        except json.JSONDecodeError:
            continue
    return tools


def parse_tool_calls(text: str) -> list[tuple[str, Any]]:
    """Extract (name, arguments) pairs from <tool_call> blocks in assistant text."""
    calls: list[tuple[str, Any]] = []
    for raw in RE_TOOL_CALL.findall(text):
        raw = raw.strip()
        if not raw:
            continue
        try:
            obj = json.loads(raw)
        except json.JSONDecodeError:
            continue
        if isinstance(obj, dict) and isinstance(obj.get("name"), str):
            calls.append((obj["name"], obj.get("arguments", {})))
    return calls


def parse_tool_responses(text: str) -> list[tuple[str | None, Any, bool]]:
    """Extract (optional_tool_name, parsed_payload_or_raw, is_json) from <tool_response> blocks."""
    out: list[tuple[str | None, Any, bool]] = []
    for raw in RE_TOOL_RESP.findall(text):
        raw_s = raw.strip()
        if not raw_s:
            continue
        try:
            parsed = json.loads(raw_s)
        except json.JSONDecodeError:
            out.append((None, raw_s, False))
            continue

        # ToolACE-style list of {"name": ..., "results": ...}
        if (
            isinstance(parsed, list)
            and parsed
            and all(isinstance(x, dict) and "name" in x and ("results" in x or "result" in x) for x in parsed)
        ):
            for item in parsed:
                payload = item.get("results", item.get("result"))
                out.append((str(item["name"]), payload, True))
        else:
            out.append((None, parsed, True))
    return out


def extract_json_key_paths(obj: Any, prefix: str = "", depth: int = 0) -> set[str]:
    """Collect leaf/nested key paths from a parsed JSON response for outputSchema coverage."""
    if depth > 4:
        return set()
    keys: set[str] = set()
    if isinstance(obj, dict):
        for k, v in obj.items():
            path = f"{prefix}.{k}" if prefix else str(k)
            keys.add(path)
            if isinstance(v, (dict, list)):
                keys.update(extract_json_key_paths(v, path, depth + 1))
    elif isinstance(obj, list) and obj:
        # Sample first item to avoid blowing up on long lists.
        keys.update(extract_json_key_paths(obj[0], f"{prefix}[]" if prefix else "[]", depth + 1))
    return keys


def extract_scalar_values(obj: Any, depth: int = 0) -> set[str]:
    """Extract normalized non-trivial scalar strings (len >= 4) from JSON structures."""
    if depth > 5:
        return set()
    vals: set[str] = set()
    if isinstance(obj, dict):
        for v in obj.values():
            vals.update(extract_scalar_values(v, depth + 1))
    elif isinstance(obj, list):
        for item in obj[:25]:
            vals.update(extract_scalar_values(item, depth + 1))
    elif isinstance(obj, (str, int, float)) and not isinstance(obj, bool):
        s = str(obj).strip()
        if len(s) >= 4 and len(s) <= 120 and s.lower() not in BOILERPLATE_VALUES:
            vals.add(s)
    return vals


def extract_prompt_tokens(user_text: str) -> tuple[str, set[str]]:
    """Return lowercased user prompt text and token/quoted-literal set for prompt-echo subtraction."""
    lower = user_text.lower()
    tokens = set(re.findall(r"[A-Za-z0-9_./:@#-]{4,}", user_text))
    return lower, tokens


def value_in_exogenous(val: str, prompt_lowers: list[str], prompt_tokens: set[str], prior_arg_vals: set[str]) -> bool:
    if val in prior_arg_vals or val in prompt_tokens:
        return True
    v_low = val.lower()
    return any(v_low in p for p in prompt_lowers)


def split_bucket(row_idx: int) -> str:
    """Deterministic 80/20 task-level split."""
    return "eval" if (row_idx % 5 == 0) else "train"


def audit_single_file(path_str: str) -> dict[str, Any]:
    path = Path(path_str)
    fname = path.name

    stats: dict[str, Any] = {
        "file": fname,
        "samples": 0,
        "samples_with_tool_call": 0,
        "samples_with_tool_resp": 0,
        "samples_multi_distinct_tools": 0,
        "samples_multi_tool_turns": 0,
        "samples_with_parallel_turn": 0,
        "total_tool_calls": 0,
        "total_tool_resps": 0,
        "json_tool_resps": 0,
        "has_output_schema_tools": 0,
    }

    # Unique tool registries
    tool_schemas_by_key: dict[tuple[str, str], dict[str, Any]] = {}
    tool_names_seen: set[str] = set()
    tool_task_freq: Counter[tuple[str, str]] = Counter()
    tool_name_task_freq: Counter[str] = Counter()
    tool_emitted_keys: dict[tuple[str, str], set[str]] = defaultdict(set)

    # Train/eval split structures using canonical (name, schema_hash) tool keys
    train_tools: Counter[tuple[str, str]] = Counter()
    train_seq_edges: set[tuple[tuple[str, str], tuple[str, str]]] = set()
    train_feeds_clean: set[tuple[tuple[str, str], tuple[str, str]]] = set()

    eval_multi_tool_tasks = 0
    eval_all_tools_seen_1 = 0
    eval_all_tools_seen_3 = 0
    eval_cold_start_tasks = 0
    eval_seq_edges_total = 0
    eval_seq_edges_seen = 0

    feeds_naive_total = 0
    feeds_clean_total = 0
    eval_feeds_clean_total = 0
    eval_feeds_clean_seen = 0

    with path.open("r", encoding="utf-8") as f:
        for row_idx, line in enumerate(f):
            if not line.strip():
                continue
            row = json.loads(line)
            messages = row.get("messages", [])
            stats["samples"] += 1
            bucket = split_bucket(row_idx)

            # 1. Parse tools declared in system prompt
            local_tool_key_by_name: dict[str, tuple[str, str]] = {}
            if messages and messages[0].get("role") == "system":
                declared = parse_tools_from_system(messages[0].get("content", ""))
                for t in declared:
                    tname = str(t.get("name", ""))
                    if not tname:
                        continue
                    params = t.get("parameters")
                    shash = canonical_schema_hash(params)
                    tkey = (tname, shash)
                    tool_names_seen.add(tname)
                    if tkey not in tool_schemas_by_key:
                        tool_schemas_by_key[tkey] = {
                            "params": params,
                            "has_output_schema": "outputSchema" in t or "output_schema" in t or "returns" in t,
                        }
                        if tool_schemas_by_key[tkey]["has_output_schema"]:
                            stats["has_output_schema_tools"] += 1
                    local_tool_key_by_name[tname] = tkey

            # 2. Walk conversation turns
            prompt_lowers: list[str] = []
            prompt_tokens: set[str] = set()
            prior_arg_vals: set[str] = set()
            prior_resp_vals: list[tuple[tuple[str, str], set[str]]] = []  # (producer_tkey, values)
            pending_call_keys: list[tuple[str, str]] = []

            task_used_keys: list[tuple[str, str]] = []
            task_used_names: set[str] = set()
            assistant_tool_turns = 0
            has_parallel_turn = False
            has_resp = False

            # Track sequence per turn (prev turn tools -> next turn tools)
            prev_turn_keys: list[tuple[str, str]] = []
            task_seq_edges: list[tuple[tuple[str, str], tuple[str, str]]] = []
            task_feeds_clean: list[tuple[tuple[str, str], tuple[str, str]]] = []

            for msg in messages[1:]:
                role = msg.get("role")
                content = msg.get("content", "")
                if not isinstance(content, str):
                    continue

                if role == "user":
                    resps = parse_tool_responses(content)
                    if resps:
                        has_resp = True
                        for r_idx, (r_name, payload, is_json) in enumerate(resps):
                            stats["total_tool_resps"] += 1
                            if is_json:
                                stats["json_tool_resps"] += 1
                            # Match response to tool key
                            prod_key: tuple[str, str] | None = None
                            if r_name and r_name in local_tool_key_by_name:
                                prod_key = local_tool_key_by_name[r_name]
                            elif r_idx < len(pending_call_keys):
                                prod_key = pending_call_keys[r_idx]

                            if prod_key is not None and is_json:
                                tool_emitted_keys[prod_key].update(extract_json_key_paths(payload))
                                vals = extract_scalar_values(payload)
                                if vals:
                                    prior_resp_vals.append((prod_key, vals))
                        pending_call_keys = []
                    else:
                        pl, pt = extract_prompt_tokens(content)
                        prompt_lowers.append(pl)
                        prompt_tokens.update(pt)

                elif role == "assistant":
                    calls = parse_tool_calls(content)
                    if not calls:
                        continue
                    assistant_tool_turns += 1
                    if len(calls) >= 2:
                        has_parallel_turn = True

                    turn_keys: list[tuple[str, str]] = []
                    for cname, cargs in calls:
                        stats["total_tool_calls"] += 1
                        tkey = local_tool_key_by_name.get(cname) or (cname, "undeclared")
                        tool_names_seen.add(cname)
                        task_used_keys.append(tkey)
                        task_used_names.add(cname)
                        turn_keys.append(tkey)

                        # Value-flow matching against prior tool responses
                        arg_vals = extract_scalar_values(cargs)
                        if arg_vals and prior_resp_vals:
                            for v in arg_vals:
                                # Earliest producer attribution
                                earliest_naive: tuple[str, str] | None = None
                                for pkey, pvals in prior_resp_vals:
                                    if v in pvals and pkey != tkey:
                                        earliest_naive = pkey
                                        break
                                if earliest_naive is not None:
                                    feeds_naive_total += 1
                                    if not value_in_exogenous(v, prompt_lowers, prompt_tokens, prior_arg_vals):
                                        feeds_clean_total += 1
                                        task_feeds_clean.append((earliest_naive, tkey))

                        prior_arg_vals.update(arg_vals)

                    for pk in prev_turn_keys:
                        for ck in turn_keys:
                            if pk != ck:
                                task_seq_edges.append((pk, ck))
                    prev_turn_keys = turn_keys
                    pending_call_keys = turn_keys

            distinct_used = set(task_used_keys)
            if task_used_keys:
                stats["samples_with_tool_call"] += 1
            if has_resp:
                stats["samples_with_tool_resp"] += 1
            if len(distinct_used) >= 2:
                stats["samples_multi_distinct_tools"] += 1
            if assistant_tool_turns >= 2:
                stats["samples_multi_tool_turns"] += 1
            if has_parallel_turn:
                stats["samples_with_parallel_turn"] += 1

            for tk in distinct_used:
                tool_task_freq[tk] += 1
            for tn in task_used_names:
                tool_name_task_freq[tn] += 1

            if bucket == "train":
                for tk in distinct_used:
                    train_tools[tk] += 1
                train_seq_edges.update(task_seq_edges)
                train_feeds_clean.update(task_feeds_clean)
            else:
                if len(distinct_used) >= 2:
                    eval_multi_tool_tasks += 1
                    seen_1 = all(train_tools[tk] >= 1 for tk in distinct_used)
                    seen_3 = all(train_tools[tk] >= 3 for tk in distinct_used)
                    if seen_1:
                        eval_all_tools_seen_1 += 1
                    else:
                        eval_cold_start_tasks += 1
                    if seen_3:
                        eval_all_tools_seen_3 += 1

                    for e in task_seq_edges:
                        eval_seq_edges_total += 1
                        if e in train_seq_edges:
                            eval_seq_edges_seen += 1
                    for fe in task_feeds_clean:
                        eval_feeds_clean_total += 1
                        if fe in train_feeds_clean:
                            eval_feeds_clean_seen += 1

    # Parameter typing stats across unique (name, schema) tools
    total_params = 0
    string_params = 0
    other_typed_params = 0
    untyped_params = 0
    for meta in tool_schemas_by_key.values():
        params = meta.get("params")
        if not isinstance(params, dict):
            continue
        props = params.get("properties")
        if not isinstance(props, dict):
            continue
        for pdef in props.values():
            total_params += 1
            ptype = pdef.get("type") if isinstance(pdef, dict) else None
            if ptype == "string":
                string_params += 1
            elif ptype:
                other_typed_params += 1
            else:
                untyped_params += 1

    used_tools_count = len(tool_task_freq)
    tools_ge_2 = sum(1 for c in tool_task_freq.values() if c >= 2)
    tools_ge_3 = sum(1 for c in tool_task_freq.values() if c >= 3)
    tools_ge_5 = sum(1 for c in tool_task_freq.values() if c >= 5)
    tools_ge_10 = sum(1 for c in tool_task_freq.values() if c >= 10)
    tools_with_emitted_keys = sum(1 for tk in tool_task_freq if tool_emitted_keys.get(tk))

    stats.update({
        "unique_tools_declared_by_name": len(tool_names_seen),
        "unique_tools_declared_by_schema": len(tool_schemas_by_key),
        "unique_tools_actually_called_by_schema": used_tools_count,
        "called_tools_ge_2_tasks": tools_ge_2,
        "called_tools_ge_3_tasks": tools_ge_3,
        "called_tools_ge_5_tasks": tools_ge_5,
        "called_tools_ge_10_tasks": tools_ge_10,
        "called_tools_with_inferred_output_keys": tools_with_emitted_keys,
        "total_params": total_params,
        "string_params": string_params,
        "other_typed_params": other_typed_params,
        "untyped_params": untyped_params,
        "feeds_naive_matches": feeds_naive_total,
        "feeds_clean_matches": feeds_clean_total,
        "prompt_echo_drop_rate": round(1.0 - (feeds_clean_total / feeds_naive_total), 4) if feeds_naive_total else 0.0,
        "eval_multi_tool_tasks": eval_multi_tool_tasks,
        "eval_all_tools_seen_ge_1": eval_all_tools_seen_1,
        "eval_all_tools_seen_ge_3": eval_all_tools_seen_3,
        "eval_cold_start_tasks": eval_cold_start_tasks,
        "eval_seq_edges_total": eval_seq_edges_total,
        "eval_seq_edges_seen": eval_seq_edges_seen,
        "eval_feeds_clean_total": eval_feeds_clean_total,
        "eval_feeds_clean_seen": eval_feeds_clean_seen,
        # Keep key sets for cross-file overlap calculation (serialized separately)
        "_tool_schema_keys": sorted(f"{n}::{h}" for n, h in tool_schemas_by_key.keys()),
        "_tool_names": sorted(tool_names_seen),
    })
    return stats


def pct(num: int, den: int) -> str:
    return f"{(100.0 * num / den):.1f}%" if den else "0.0%"


def main() -> int:
    t0 = time.time()
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    files = sorted(str(p) for p in DATA_DIR.glob("*.jsonl"))
    if not files:
        print(f"No JSONL files found in {DATA_DIR}")
        return 1

    results: list[dict[str, Any]] = []
    with ProcessPoolExecutor(max_workers=min(len(files), os.cpu_count() or 4)) as ex:
        for res in ex.map(audit_single_file, files):
            results.append(res)

    # Cross-file overlap stats
    global_schema_keys: set[str] = set()
    global_names: set[str] = set()
    schema_file_counts: Counter[str] = Counter()
    for r in results:
        sk = set(r.pop("_tool_schema_keys"))
        nm = set(r.pop("_tool_names"))
        global_schema_keys.update(sk)
        global_names.update(nm)
        for k in sk:
            schema_file_counts[k] += 1

    shared_schemas_across_files = sum(1 for c in schema_file_counts.values() if c >= 2)

    summary = {
        "elapsed_sec": round(time.time() - t0, 2),
        "global_unique_tools_by_name": len(global_names),
        "global_unique_tools_by_schema": len(global_schema_keys),
        "shared_tool_schemas_across_files": shared_schemas_across_files,
        "files": results,
    }

    json_path = OUT_DIR / "to_tool_call_audit.json"
    with json_path.open("w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2)

    # Write concise Markdown report
    md_lines = [
        "# Deterministic Audit: `zhangdw/to-tool-call-datasets`",
        "",
        f"- **Files audited:** {len(results)} JSONL files (completed in {summary['elapsed_sec']}s)",
        f"- **Global unique tools (by `name`):** {summary['global_unique_tools_by_name']:,}",
        f"- **Global unique tools (by `name + canonical schema`):** {summary['global_unique_tools_by_schema']:,}",
        f"- **Tool schemas shared across >=2 files:** {shared_schemas_across_files:,}",
        "",
        "## Per-File Breakdown",
        "",
        "| File | Samples | Multi-Tool Tasks | Parallel Turns | JSON Resp Rate | Unique Tools (Schema) | Called Tools (>=3 tasks) | Inferred Output Keys | String Params | Prompt-Echo Drop (FEEDS) | Eval Multi-Tool Seen (>=1 / >=3) | Eval Seq Edge Recall | Eval Clean FEEDS Recall |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for r in results:
        em = r["eval_multi_tool_tasks"]
        seen_str = f"{pct(r['eval_all_tools_seen_ge_1'], em)} / {pct(r['eval_all_tools_seen_ge_3'], em)}" if em else "—"
        seq_str = pct(r["eval_seq_edges_seen"], r["eval_seq_edges_total"]) if r["eval_seq_edges_total"] else "—"
        feeds_str = pct(r["eval_feeds_clean_seen"], r["eval_feeds_clean_total"]) if r["eval_feeds_clean_total"] else "—"
        md_lines.append(
            f"| `{r['file']}` | {r['samples']:,} | {r['samples_multi_distinct_tools']:,} ({pct(r['samples_multi_distinct_tools'], r['samples'])}) "
            f"| {r['samples_with_parallel_turn']:,} | {pct(r['json_tool_resps'], r['total_tool_resps'])} "
            f"| {r['unique_tools_declared_by_schema']:,} (name: {r['unique_tools_declared_by_name']:,}) "
            f"| {r['called_tools_ge_3_tasks']:,} / {r['unique_tools_actually_called_by_schema']:,} "
            f"| {r['called_tools_with_inferred_output_keys']:,} "
            f"| {pct(r['string_params'], r['total_params'])} "
            f"| {pct(r['feeds_naive_matches'] - r['feeds_clean_matches'], r['feeds_naive_matches'])} ({r['feeds_clean_matches']:,} clean) "
            f"| {seen_str} | {seq_str} | {feeds_str} |"
        )

    md_path = OUT_DIR / "to_tool_call_audit.md"
    md_path.write_text("\n".join(md_lines) + "\n", encoding="utf-8")

    # Compact stdout summary (no context bloat)
    print("\n".join(md_lines))
    print(f"\nSaved: {json_path} and {md_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
