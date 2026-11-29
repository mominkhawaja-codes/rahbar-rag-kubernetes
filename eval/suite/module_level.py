"""B2, module level: the embedding model on its own.

* paraphrase versus unrelated question pairs (eval/embedding_pairs.yaml): mean cosine of each
  group and the gap between them, embedded as the API embeds a question (query prefix);
* embedding time per chunk on a fixed, seeded sample of indexed chunks, embedded as the indexer
  embeds them (document prefix, the indexer's chunk text), batched as the indexer batches;
* determinism: the same texts embedded twice in separate requests, largest absolute difference.
"""

from __future__ import annotations

import math
import random
import statistics
import time
from pathlib import Path
from typing import Any

import httpx
import yaml  # type: ignore[import-untyped]
from app.embeddings import query_prefix
from pipeline.embed import BATCH_SIZE, document_prefix, embedding_text
from pipeline.models import Chunk

from . import REPO

PAIRS = REPO / "eval" / "embedding_pairs.yaml"


def embed_raw(texts: list[str], model: str, ollama_url: str, timeout: float = 120.0) -> list[list[float]]:
    """One /api/embed request with the texts exactly as given (prefixes already applied)."""
    r = httpx.post(f"{ollama_url.rstrip('/')}/api/embed", json={"model": model, "input": texts},
                   timeout=timeout)
    r.raise_for_status()
    vectors = r.json()["embeddings"]
    if len(vectors) != len(texts):
        raise RuntimeError(f"asked for {len(texts)} vectors, got {len(vectors)}")
    return vectors


def cosine(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    return dot / (math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b)))


def _stats(values: list[float]) -> dict[str, float]:
    return {"n": len(values), "mean": round(statistics.fmean(values), 4),
            "stdev": round(statistics.stdev(values), 4) if len(values) > 1 else 0.0,
            "min": round(min(values), 4), "max": round(max(values), 4)}


def sample_chunks(collection: Any, n: int, seed: int) -> list[Chunk]:
    got = collection.get(include=["documents", "metadatas"])
    rows = sorted(zip(got["ids"], got["documents"], got["metadatas"], strict=True))
    picked = random.Random(seed).sample(rows, min(n, len(rows)))
    return [Chunk(id=i, text=d, source=m["source"], section=m.get("section", ""),
                  page=m.get("page", 0), doc_version=str(m.get("doc_version", "")),
                  superseded=bool(m.get("superseded"))) for i, d, m in picked]


def run(collection: Any, model: str, ollama_url: str, seed: int, sample_size: int = 64,
        single_calls: int = 16, determinism_texts: int = 10, pairs_path: Path = PAIRS) -> dict[str, Any]:
    pairs = yaml.safe_load(pairs_path.read_text(encoding="utf-8"))
    qp = query_prefix(model)
    out: dict[str, Any] = {"model": model, "query_prefix": qp, "document_prefix": document_prefix(model)}

    groups: dict[str, dict[str, Any]] = {}
    for group in ("paraphrase", "unrelated"):
        items = pairs[group]
        vectors = embed_raw([qp + t for p in items for t in (p["a"], p["b"])], model, ollama_url)
        sims = [cosine(vectors[2 * i], vectors[2 * i + 1]) for i in range(len(items))]
        groups[group] = {**_stats(sims), "pairs": [{"id": p["id"], "a": p["a"], "b": p["b"],
                                                    "cosine": round(s, 4)}
                                                   for p, s in zip(items, sims, strict=True)]}
    out["pairs"] = {**groups, "origin": pairs.get("origin"),
                    "gap": round(groups["paraphrase"]["mean"] - groups["unrelated"]["mean"], 4),
                    "overlap": {"lowest_paraphrase": groups["paraphrase"]["min"],
                                "highest_unrelated": groups["unrelated"]["max"],
                                "separated": groups["paraphrase"]["min"] > groups["unrelated"]["max"]}}

    chunks = sample_chunks(collection, sample_size, seed)
    texts = [document_prefix(model) + embedding_text(c) for c in chunks]
    embed_raw([texts[0]], model, ollama_url)                  # warm-up: load the model first
    started = time.perf_counter()
    for i in range(0, len(texts), BATCH_SIZE):
        embed_raw(texts[i:i + BATCH_SIZE], model, ollama_url)
    batched = (time.perf_counter() - started) * 1000 / len(texts)
    singles = []
    for t in texts[:single_calls]:
        t0 = time.perf_counter()
        embed_raw([t], model, ollama_url)
        singles.append((time.perf_counter() - t0) * 1000)
    out["timing"] = {
        "sample": {"seed": seed, "chunks": len(chunks), "ids": [c.id for c in chunks]},
        "batched_ms_per_chunk": round(batched, 2), "batch_size": BATCH_SIZE,
        "single_call_ms": {"n": len(singles), "mean": round(statistics.fmean(singles), 2),
                           "p50": round(statistics.median(singles), 2), "max": round(max(singles), 2)},
        "chars_per_chunk_mean": round(statistics.fmean(len(t) for t in texts), 1),
        "note": "wall-clock on this machine, model already loaded; includes the HTTP round trip",
    }

    first = [embed_raw([t], model, ollama_url)[0] for t in texts[:determinism_texts]]
    second = [embed_raw([t], model, ollama_url)[0] for t in texts[:determinism_texts]]
    diffs = [max(abs(x - y) for x, y in zip(a, b, strict=True)) for a, b in zip(first, second, strict=True)]
    out["determinism"] = {
        "texts": len(first), "max_abs_difference": max(diffs),
        "identical_vectors": sum(1 for d in diffs if d == 0.0),
        "min_cosine_between_repeats": round(min(cosine(a, b) for a, b in zip(first, second, strict=True)), 10),
        "dimension": len(first[0]) if first else None,
    }
    return out
