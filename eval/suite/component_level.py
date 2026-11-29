"""B3, component level: retrieval alone, no LLM.

Uses the API's own `ChromaRetriever`, so the query embedding, the `superseded == False` filter
(lifted only for questions about earlier versions) and the scores are exactly what the API's
generator would be given. Every answerable golden question that applies to the index is asked
twice: as written, and with seeded typos (noise.py). Unanswerable questions are reported by
their top-1 similarity only, since they have nothing to recall.
"""

from __future__ import annotations

from typing import Any

from app.retrieval.chroma import ChromaRetriever, wants_history

from .metrics import mean, retrieval_scores
from .noise import perturb

METRICS = ("recall@3", "recall@5", "reciprocal_rank", "ndcg@5")


def _refs(passages: list) -> list[dict[str, Any]]:
    return [{"chunk_id": p.chunk_id, "source": p.source, "section": p.section, "page": p.page,
             "score": p.score, "doc_version": p.doc_version, "superseded": p.superseded}
            for p in passages]


def aggregate(rows: list[dict], variant: str) -> dict[str, Any]:
    scored = [r[variant] for r in rows if r["answerable"]]
    out = {m.replace("reciprocal_rank", "mrr"): mean([s[m] for s in scored]) for m in METRICS}
    out["questions"] = len(scored)
    return out


def run(retriever: ChromaRetriever, questions: list[dict], seed: int, noise_rate: float = 0.15,
        k: int = 10) -> dict[str, Any]:
    rows = []
    for q in questions:
        noisy_query = perturb(q["question"], noise_rate, seed, q["id"])
        row: dict[str, Any] = {"id": q["id"], "answerable": bool(q["answerable"]),
                               "difficulty": q.get("difficulty"), "origin": q.get("origin"),
                               "superseded_filter": not wants_history(q["question"]),
                               "noisy_question": noisy_query}
        for variant, text in (("clean", q["question"]), ("noisy", noisy_query)):
            refs = _refs(retriever.retrieve(text, k=k))
            row[f"{variant}_retrieved"] = refs[:5]
            if q["answerable"]:
                row[variant] = {m: round(v, 4) for m, v in
                                retrieval_scores(q["evidence"], refs).items()}
            row[f"{variant}_top1"] = refs[0]["score"] if refs else None
        rows.append(row)
    clean, noisy = aggregate(rows, "clean"), aggregate(rows, "noisy")
    delta = {m: (round(noisy[m] - clean[m], 4) if clean[m] is not None and noisy[m] is not None
                 else None) for m in clean if m != "questions"}
    unanswerable_top1 = [r["clean_top1"] for r in rows if not r["answerable"] and r["clean_top1"] is not None]
    return {
        "k_retrieved": k, "noise": {"kind": "seeded typos", "rate": noise_rate, "seed": seed},
        "clean": clean, "noisy": noisy, "delta_noisy_minus_clean": delta,
        "unanswerable_top1_similarity": {"n": len(unanswerable_top1),
                                         "max": max(unanswerable_top1) if unanswerable_top1 else None},
        "by_difficulty": {d: aggregate([r for r in rows if r["difficulty"] == d], "clean")
                          for d in sorted({str(r["difficulty"]) for r in rows if r["answerable"]})
                          if d != "None"},
        "per_question": rows,
    }
