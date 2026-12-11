#!/usr/bin/env python3
"""Precompute BAAI/bge-small-en-v1.5 (384-dim, FLOAT32) embeddings into .npz caches.

Intended to run via the existing parent virtualenv that holds PyTorch + sentence-transformers
(/home/pranay/learning/relatedb/.venv/bin/python), so TAG's `.venv` stays lightweight and
Phase 3/4 evaluation requires zero embedding-model RAM alongside `relate serve`.
"""

from __future__ import annotations

import argparse
import os
import time
from pathlib import Path

import numpy as np
import torch
from sentence_transformers import SentenceTransformer

from tag_common import (
    BGE_MODEL_NAME,
    BGE_QUERY_PREFIX,
    CACHE_DIR,
    DATASET_FILES,
    EMBED_DIM,
    parse_corpus_split,
)


def encode_dedup(
    model: SentenceTransformer,
    texts: list[str],
    batch_size: int = 256,
) -> np.ndarray:
    """Encode strings in deduplicated order to avoid redundant forward passes."""
    if not texts:
        return np.zeros((0, EMBED_DIM), dtype=np.float32)

    unique_texts: list[str] = []
    idx_by_text: dict[str, int] = {}
    remap: list[int] = []
    for txt in texts:
        idx = idx_by_text.get(txt)
        if idx is None:
            idx = len(unique_texts)
            idx_by_text[txt] = idx
            unique_texts.append(txt)
        remap.append(idx)

    vecs = model.encode(
        unique_texts,
        batch_size=batch_size,
        normalize_embeddings=True,
        convert_to_numpy=True,
        show_progress_bar=True,
    ).astype(np.float32)
    return vecs[np.asarray(remap, dtype=np.int64)]


def precompute_dataset(
    dataset: str,
    model: SentenceTransformer,
    batch_size: int = 256,
    overwrite: bool = False,
) -> None:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    tool_npz = CACHE_DIR / f"{dataset}_tool_embeddings.npz"
    eval_npz = CACHE_DIR / f"{dataset}_eval_embeddings.npz"
    if not overwrite and tool_npz.exists() and eval_npz.exists():
        print(f"[{dataset}] Cached .npz files already exist; skipping (pass --overwrite to rebuild).")
        return

    t0 = time.time()
    corpus = parse_corpus_split(DATASET_FILES[dataset])
    print(f"[{dataset}] Parsed corpus in {time.time() - t0:.2f}s: {corpus.stats}")

    tool_ids = sorted(corpus.tools.keys())
    tool_texts = [corpus.tools[tid]["search_text"] for tid in tool_ids]
    print(f"[{dataset}] Encoding {len(tool_ids):,} tool descriptions (unprefixed)...")
    tool_vecs = encode_dedup(model, tool_texts, batch_size=batch_size)
    if tool_vecs.shape != (len(tool_ids), EMBED_DIM):
        raise RuntimeError(f"Unexpected tool_vecs shape {tool_vecs.shape}")
    np.savez(
        tool_npz,
        tool_ids=np.asarray(tool_ids),
        tool_embeddings=tool_vecs,
    )

    eps = corpus.eval_episodes
    ep_ids = [ep["episode_id"] for ep in eps]
    ep_queries = [BGE_QUERY_PREFIX + ep["query_text"] for ep in eps]
    ep_raw_queries = [BGE_QUERY_PREFIX + ep["raw_prompt"] for ep in eps]

    iter_keys: list[str] = []
    iter_texts: list[str] = []
    for ep in eps:
        if len(ep["rounds"]) >= 2:
            for r_idx in range(1, len(ep["iter_queries"])):
                iter_keys.append(f"{ep['episode_id']}::r{r_idx}")
                iter_texts.append(BGE_QUERY_PREFIX + ep["iter_queries"][r_idx])

    print(
        f"[{dataset}] Encoding {len(ep_ids):,} eval episode queries + "
        f"{len(iter_keys):,} Regime-2 round queries..."
    )
    all_q_vecs = encode_dedup(
        model,
        ep_queries + ep_raw_queries + iter_texts,
        batch_size=batch_size,
    )
    n_ep = len(ep_ids)
    ep_q_vecs = all_q_vecs[:n_ep]
    ep_raw_vecs = all_q_vecs[n_ep : 2 * n_ep]
    iter_vecs = all_q_vecs[2 * n_ep :]

    np.savez(
        eval_npz,
        episode_ids=np.asarray(ep_ids),
        query_embeddings=ep_q_vecs,
        raw_query_embeddings=ep_raw_vecs,
        iter_keys=np.asarray(iter_keys),
        iter_embeddings=iter_vecs,
    )
    print(
        f"[{dataset}] Saved {tool_npz.name} ({tool_npz.stat().st_size / 1e6:.1f} MB) and "
        f"{eval_npz.name} ({eval_npz.stat().st_size / 1e6:.1f} MB) in {time.time() - t0:.2f}s"
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--datasets",
        nargs="+",
        default=["graphsyn", "looptool_23k"],
        choices=sorted(DATASET_FILES.keys()),
        help="Datasets to precompute embeddings for.",
    )
    parser.add_argument("--batch-size", type=int, default=256)
    parser.add_argument("--overwrite", action="store_true")
    args = parser.parse_args()

    os.environ.setdefault("HF_HUB_OFFLINE", "1")
    os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")
    device = "cuda" if torch.cuda.is_available() else "cpu"
    print(f"Loading {BGE_MODEL_NAME} (offline) on device={device}...")
    model = SentenceTransformer(BGE_MODEL_NAME, device=device, local_files_only=True)

    for ds in args.datasets:
        precompute_dataset(ds, model, batch_size=args.batch_size, overwrite=args.overwrite)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
