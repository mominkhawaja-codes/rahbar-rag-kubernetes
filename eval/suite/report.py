"""Writing results, the summary table, and the comparison of two runs with the same seed."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

# (label, path into the results) for the summary table and the run comparison
SUMMARY_ROWS = [
    ("B2 paraphrase pairs, mean cosine", ("module", "pairs", "paraphrase", "mean")),
    ("B2 unrelated pairs, mean cosine", ("module", "pairs", "unrelated", "mean")),
    ("B2 similarity gap", ("module", "pairs", "gap")),
    ("B2 embedding ms per chunk (batched)", ("module", "timing", "batched_ms_per_chunk")),
    ("B2 embedding ms per call (single chunk, p50)", ("module", "timing", "single_call_ms", "p50")),
    ("B2 determinism: max abs difference", ("module", "determinism", "max_abs_difference")),
    ("B3 recall@3", ("component", "clean", "recall@3")),
    ("B3 recall@5", ("component", "clean", "recall@5")),
    ("B3 MRR", ("component", "clean", "mrr")),
    ("B3 nDCG@5", ("component", "clean", "ndcg@5")),
    ("B3 recall@5 with typos", ("component", "noisy", "recall@5")),
    ("B3 MRR with typos", ("component", "noisy", "mrr")),
    ("B3 nDCG@5 with typos", ("component", "noisy", "ndcg@5")),
    ("B4 grounded answer rate (answerable)", ("e2e", "grounded_answer_rate")),
    ("B4 expected answer found (answerable)", ("e2e", "expected_answer_found_rate")),
    ("B4 citation validity", ("e2e", "citation_validity")),
    ("B4 abstention correctness (unanswerable)", ("e2e", "abstention_correctness")),
    ("B4 false abstention rate (answerable)", ("e2e", "false_abstention_rate")),
    ("B4 faithful rate (proxy)", ("e2e", "faithfulness", "faithful_rate")),
    ("B4 unfaithful rate (proxy)", ("e2e", "faithfulness", "unfaithful_rate")),
    ("B4 latency p50 (s)", ("e2e", "latency_seconds", "p50")),
    ("B4 latency p95 (s)", ("e2e", "latency_seconds", "p95")),
]


def get(results: dict, path: tuple[str, ...]) -> Any:
    node: Any = results
    for key in path:
        if not isinstance(node, dict) or key not in node:
            return None
        node = node[key]
    return node


def _golden_line(g: dict) -> str:
    o = g.get("origin", {})
    return (f"{g.get('file')}, {g.get('questions_for_index')} questions for this index "
            f"(human {o.get('human', 0)}, synthetic {o.get('synthetic', 0)} of which reviewed "
            f"{g.get('synthetic_reviewed', 0)}, origin not recorded {o.get('None', 0)})")


def summary_table(results: dict) -> str:
    prov = results.get("provenance", {})
    lines = [f"# Part B evaluation: {results['run_id']}", "",
             f"- Data kind: **{prov.get('data_kind')}**  ({prov.get('data_kind_reason')})",
             f"- Index: {results['index']}  collection `{prov.get('collection')}`  "
             f"index_id `{prov.get('index_id')}`",
             f"- Seed: {results['seed']}   levels: {', '.join(results['levels'])}",
             f"- Golden set: {_golden_line(prov.get('golden') or {})}", "",
             "| Metric | Value |", "| --- | --- |"]
    for label, path in SUMMARY_ROWS:
        if path[0] in results["levels"]:
            value = get(results, path)
            lines.append(f"| {label} | {'' if value is None else value} |")
    stages = get(results, ("e2e", "latency_ms_by_stage")) or {}
    if stages:
        lines += ["", "| Stage | p50 ms | p95 ms | n |", "| --- | --- | --- | --- |"]
        lines += [f"| {s} | {v['p50']} | {v['p95']} | {v['n']} |" for s, v in stages.items()]
    if results.get("problems"):
        lines += ["", "## Problems", *[f"- {p}" for p in results["problems"]]]
    return "\n".join(lines) + "\n"


def write_run(run_dir: Path, results: dict, extra: dict[str, list[dict]] | None = None) -> None:
    run_dir.mkdir(parents=True, exist_ok=True)
    (run_dir / "results.json").write_text(json.dumps(results, indent=2, ensure_ascii=False),
                                          encoding="utf-8")
    (run_dir / "summary.md").write_text(summary_table(results), encoding="utf-8")
    for name, rows in (extra or {}).items():
        (run_dir / name).write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows),
                                    encoding="utf-8")


VARIATION_SOURCES = (
    "B2 and B3 use the embedding model and the index only; with the same seed and model the "
    "inputs are identical, so any difference comes from the model server (e.g. a different "
    "thread count or hardware path changing floating-point summation order).",
    "B4 generation is not guaranteed deterministic: the seed is passed to the provider as a "
    "best-effort hint (hosted APIs document it as such), and temperature 0 still allows "
    "different tokens when the provider batches requests differently.",
    "Latency always varies (network, provider load, machine load); it is reported, never "
    "expected to match.",
)


def compare(first: dict, second: dict) -> dict[str, Any]:
    rows = []
    for label, path in SUMMARY_ROWS:
        a, b = get(first, path), get(second, path)
        if a is None and b is None:
            continue
        diff = round(b - a, 6) if isinstance(a, (int, float)) and isinstance(b, (int, float)) else None
        rows.append({"metric": label, "run_1": a, "run_2": b, "difference": diff,
                     "identical": a == b})
    per_q = []
    for qa, qb in zip(get(first, ("e2e", "per_question")) or [], get(second, ("e2e", "per_question")) or [],
                      strict=False):
        if qa["id"] == qb["id"]:
            per_q.append({"id": qa["id"],
                          "same_answer": qa["response"].get("answer") == qb["response"].get("answer"),
                          "same_outcome": qa["response"].get("outcome") == qb["response"].get("outcome")})
    return {"same_seed": first["seed"] == second["seed"], "seed": first["seed"],
            "runs": [first["run_id"], second["run_id"]], "metrics": rows,
            "e2e_answers_identical": sum(1 for q in per_q if q["same_answer"]),
            "e2e_outcomes_identical": sum(1 for q in per_q if q["same_outcome"]),
            "e2e_questions_compared": len(per_q),
            "differing_answers": [q["id"] for q in per_q if not q["same_answer"]],
            "possible_sources_of_variation": list(VARIATION_SOURCES)}


def comparison_table(comp: dict) -> str:
    lines = [f"# Same-seed comparison (seed {comp['seed']}): {comp['runs'][0]} vs {comp['runs'][1]}",
             "", "| Metric | Run 1 | Run 2 | Difference |", "| --- | --- | --- | --- |"]
    lines += [f"| {r['metric']} | {r['run_1']} | {r['run_2']} | "
              f"{'identical' if r['identical'] else r['difference']} |" for r in comp["metrics"]]
    if comp["e2e_questions_compared"]:
        lines += ["", f"End-to-end answers identical: {comp['e2e_answers_identical']} of "
                      f"{comp['e2e_questions_compared']}; outcomes identical: "
                      f"{comp['e2e_outcomes_identical']}. Differing: "
                      f"{', '.join(comp['differing_answers']) or 'none'}."]
    lines += ["", "Possible sources of remaining variation:", *[f"- {s}" for s in comp["possible_sources_of_variation"]]]
    return "\n".join(lines) + "\n"
