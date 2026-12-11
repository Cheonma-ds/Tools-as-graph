#!/usr/bin/env python3
"""Task 2 Pass 1: Key-preserving FEEDS extraction, diagnostics, and stratified sampling.

Reads graphsyn.jsonl and looptool_23k_messages.jsonl (train split: row_idx % 5 != 0),
preserves (from_key -> to_param) provenance, checks mixed user+tool_response turns and
error payloads, computes corpus value document frequency (DF), and dumps a deterministic
stratified sample (25 clean + 10 dropped per file) for manual precision auditing.
"""

from __future__ import annotations

import json
import random
import re
from collections import Counter
from pathlib import Path
from typing import Any

from audit_to_tool_call import (
    BOILERPLATE_VALUES,
    DATA_DIR,
    RE_TOOL_RESP,
    canonical_schema_hash,
    extract_prompt_tokens,
    parse_tool_calls,
    parse_tool_responses,
    parse_tools_from_system,
    split_bucket,
    value_in_exogenous,
)

OUT_DIR = Path("/home/pranay/learning/relatedb/TAG/audits")
TARGET_FILES = ["graphsyn.jsonl", "looptool_23k_messages.jsonl"]

ERROR_KEYS = {"error", "err", "errors", "exception", "traceback", "fault"}
ERROR_TEXT_RE = re.compile(
    r"\b(error|failed|failure|invalid|not found|unauthorized|forbidden|timeout|exception)\b",
    re.IGNORECASE,
)


def extract_keyed_scalars(
    obj: Any, prefix: str = "", depth: int = 0
) -> list[tuple[str, str, str]]:
    """Extract (key_path, normalized_scalar_str, value_type) for len 4..120 scalars."""
    if depth > 5:
        return []
    out: list[tuple[str, str, str]] = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            path = f"{prefix}.{k}" if prefix else str(k)
            out.extend(extract_keyed_scalars(v, path, depth + 1))
    elif isinstance(obj, list):
        p = f"{prefix}[]" if prefix else "[]"
        for item in obj[:25]:
            out.extend(extract_keyed_scalars(item, p, depth + 1))
    elif isinstance(obj, (str, int, float)) and not isinstance(obj, bool):
        s = str(obj).strip()
        if 4 <= len(s) <= 120 and s.lower() not in BOILERPLATE_VALUES:
            vtype = "str" if isinstance(obj, str) else "num"
            out.append((prefix or "<root>", s, vtype))
    return out


def looks_like_error_payload(payload: Any) -> bool:
    """Heuristic check for error/failure <tool_response> JSON payloads."""
    if isinstance(payload, dict):
        for k, v in payload.items():
            kl = str(k).lower()
            if kl in ERROR_KEYS and v not in (None, False, "", [], {}):
                return True
            if kl in ("status", "state", "ok", "success"):
                if isinstance(v, bool) and not v:
                    return True
                if isinstance(v, str) and v.lower() in ("error", "failed", "fail", "false"):
                    return True
            if kl in ("status_code", "code", "http_status") and isinstance(v, int) and v >= 400:
                return True
    dumped = json.dumps(payload, ensure_ascii=False)[:400]
    return bool(ERROR_TEXT_RE.search(dumped)) and len(dumped) < 250


def truncate_json(obj: Any, limit: int = 240) -> str:
    try:
        s = json.dumps(obj, ensure_ascii=False)
    except TypeError:
        s = str(obj)
    return s if len(s) <= limit else s[:limit] + "..."


def analyze_file(fname: str, seed: int = 42) -> dict[str, Any]:
    path = DATA_DIR / fname
    rng_clean = random.Random(seed)
    rng_drop = random.Random(seed + 1)

    train_samples = 0
    mixed_user_resp_msgs = 0
    total_train_resps = 0
    error_train_resps = 0

    naive_train_edges = 0
    clean_train_edges = 0
    clean_from_error_resp = 0
    drop_reason_counts: Counter[str] = Counter()
    val_doc_freq: Counter[str] = Counter()

    # Reservoir samples (25 clean, 10 dropped)
    clean_reservoir: list[dict[str, Any]] = []
    drop_reservoir: list[dict[str, Any]] = []
    clean_seen = 0
    drop_seen = 0

    with path.open("r", encoding="utf-8") as f:
        for row_idx, line in enumerate(f):
            if not line.strip() or split_bucket(row_idx) != "train":
                continue
            train_samples += 1
            row = json.loads(line)
            messages = row.get("messages", [])

            local_tool_key_by_name: dict[str, tuple[str, str]] = {}
            if messages and messages[0].get("role") == "system":
                for t in parse_tools_from_system(messages[0].get("content", "")):
                    tname = str(t.get("name", ""))
                    if tname:
                        local_tool_key_by_name[tname] = (
                            tname,
                            canonical_schema_hash(t.get("parameters")),
                        )

            prompt_lowers: list[str] = []
            prompt_tokens: set[str] = set()
            prompt_snippets: list[str] = []
            prior_arg_vals: set[str] = set()
            # list of (producer_tkey, val_to_keys_map, is_error_resp, payload_snippet)
            prior_resps: list[tuple[tuple[str, str], dict[str, str], bool, str]] = []
            pending_call_keys: list[tuple[str, str]] = []
            doc_vals_seen: set[str] = set()

            for msg in messages[1:]:
                role = msg.get("role")
                content = msg.get("content", "")
                if not isinstance(content, str):
                    continue

                if role == "user":
                    resps = parse_tool_responses(content)
                    if resps:
                        stripped_outside = RE_TOOL_RESP.sub("", content).strip()
                        if stripped_outside:
                            mixed_user_resp_msgs += 1
                            pl, pt = extract_prompt_tokens(stripped_outside)
                            prompt_lowers.append(pl)
                            prompt_tokens.update(pt)
                            prompt_snippets.append(stripped_outside[:200])

                        for r_idx, (r_name, payload, is_json) in enumerate(resps):
                            total_train_resps += 1
                            prod_key: tuple[str, str] | None = None
                            if r_name and r_name in local_tool_key_by_name:
                                prod_key = local_tool_key_by_name[r_name]
                            elif r_idx < len(pending_call_keys):
                                prod_key = pending_call_keys[r_idx]

                            if prod_key is not None and is_json:
                                is_err = looks_like_error_payload(payload)
                                if is_err:
                                    error_train_resps += 1
                                keyed = extract_keyed_scalars(payload)
                                if keyed:
                                    val_map: dict[str, str] = {}
                                    for kpath, val, _ in keyed:
                                        val_map.setdefault(val, kpath)
                                        doc_vals_seen.add(val)
                                    prior_resps.append(
                                        (prod_key, val_map, is_err, truncate_json(payload))
                                    )
                        pending_call_keys = []
                    else:
                        pl, pt = extract_prompt_tokens(content)
                        prompt_lowers.append(pl)
                        prompt_tokens.update(pt)
                        prompt_snippets.append(content.strip()[:220])

                elif role == "assistant":
                    calls = parse_tool_calls(content)
                    if not calls:
                        continue
                    turn_keys: list[tuple[str, str]] = []
                    turn_arg_vals: set[str] = set()
                    for cname, cargs in calls:
                        tkey = local_tool_key_by_name.get(cname) or (cname, "undeclared")
                        turn_keys.append(tkey)
                        arg_keyed = extract_keyed_scalars(cargs)
                        for to_param, val, vtype in arg_keyed:
                            doc_vals_seen.add(val)
                            turn_arg_vals.add(val)
                            if not prior_resps:
                                continue
                            # Earliest producer attribution
                            hit = None
                            for pkey, vmap, is_err, psnip in prior_resps:
                                if val in vmap and pkey != tkey:
                                    hit = (pkey, vmap[val], is_err, psnip)
                                    break
                            if hit is None:
                                continue
                            pkey, from_key, is_err, psnip = hit
                            naive_train_edges += 1

                            # Determine exact drop reason if exogenous
                            in_prior = val in prior_arg_vals
                            in_tok = val in prompt_tokens
                            in_sub = any(val.lower() in p for p in prompt_lowers)
                            is_exog = in_prior or in_tok or in_sub

                            rec = {
                                "file": fname,
                                "row_idx": row_idx,
                                "producer_tool": pkey[0],
                                "from_key": from_key,
                                "consumer_tool": tkey[0],
                                "to_param": to_param,
                                "matched_value": val,
                                "val_type": vtype,
                                "is_error_resp": is_err,
                                "user_prompts": prompt_snippets[:3],
                                "producer_resp_snippet": psnip,
                                "consumer_args_snippet": truncate_json(cargs, 200),
                            }

                            if is_exog:
                                reasons = []
                                if in_prior:
                                    reasons.append("prior_arg")
                                if in_tok:
                                    reasons.append("prompt_token")
                                if in_sub and not in_tok:
                                    reasons.append("prompt_substring_only")
                                reason = "+".join(reasons) if reasons else "prompt_sub"
                                drop_reason_counts[reason] += 1
                                rec["drop_reason"] = reason
                                drop_seen += 1
                                if len(drop_reservoir) < 10:
                                    drop_reservoir.append(rec)
                                else:
                                    j = rng_drop.randint(0, drop_seen - 1)
                                    if j < 10:
                                        drop_reservoir[j] = rec
                            else:
                                clean_train_edges += 1
                                if is_err:
                                    clean_from_error_resp += 1
                                rec["drop_reason"] = None
                                clean_seen += 1
                                if len(clean_reservoir) < 25:
                                    clean_reservoir.append(rec)
                                else:
                                    j = rng_clean.randint(0, clean_seen - 1)
                                    if j < 25:
                                        clean_reservoir[j] = rec

                    prior_arg_vals.update(turn_arg_vals)
                    pending_call_keys = turn_keys

            for dv in doc_vals_seen:
                val_doc_freq[dv] += 1

    # Attach corpus DF to every sampled edge
    for rec in clean_reservoir + drop_reservoir:
        rec["val_train_df"] = val_doc_freq[rec["matched_value"]]

    top_clean_vals = []
    # Also report top repeated values in corpus
    top_df = val_doc_freq.most_common(25)

    return {
        "file": fname,
        "train_samples": train_samples,
        "mixed_user_resp_msgs": mixed_user_resp_msgs,
        "total_train_resps": total_train_resps,
        "error_train_resps": error_train_resps,
        "naive_train_edges": naive_train_edges,
        "clean_train_edges": clean_train_edges,
        "clean_from_error_resp": clean_from_error_resp,
        "drop_reason_counts": dict(drop_reason_counts),
        "top_25_value_df": top_df,
        "clean_sample": clean_reservoir,
        "dropped_sample": drop_reservoir,
    }


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    report: dict[str, Any] = {}
    for fname in TARGET_FILES:
        res = analyze_file(fname)
        report[fname] = res
        print(
            f"[{fname}] train={res['train_samples']:,} mixed_user_resp={res['mixed_user_resp_msgs']} "
            f"err_resps={res['error_train_resps']:,}/{res['total_train_resps']:,} "
            f"naive={res['naive_train_edges']:,} clean={res['clean_train_edges']:,} "
            f"clean_from_err={res['clean_from_error_resp']:,} drops={res['drop_reason_counts']}"
        )

    out_path = OUT_DIR / "feeds_sample_for_review.json"
    out_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Wrote sample to {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
