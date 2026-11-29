"""E3: Batch A against Batch B, from saved evidence only (no embeddings, no index, no model).

Reads the coverage reports and the B3 per-question retrieval results of the two indexes, restricts the
retrieval comparison to the questions both indexes were asked, and writes drift.json and drift.md.

    python eval/e3_drift.py --out-dir eval/results/part-e/e3-drift

Document changes come from the Part A audit (eval/results/a3-batch-validation/step06-batch-b-audit);
golden-set coverage does not depend on the index at all, only on which golden questions apply.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parents[1]
METRICS = ("recall@3", "recall@5", "reciprocal_rank", "ndcg@5")
LABEL = {"reciprocal_rank": "mrr"}


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def mean(values: list[float]) -> float | None:
    return round(sum(values) / len(values), 4) if values else None


def matched_metrics(rows: list[dict], ids: set[str]) -> dict[str, Any]:
    """Mean of each retrieval metric over the answerable questions in `ids`, clean and with typos."""
    picked = [r for r in rows if r["id"] in ids and r.get("answerable") and "clean" in r]
    out: dict[str, Any] = {"questions": len(picked)}
    for variant in ("clean", "noisy"):
        out[variant] = {LABEL.get(m, m): mean([r[variant][m] for r in picked]) for m in METRICS}
    return out


def retrieval_changes(a_rows: list[dict], b_rows: list[dict], ids: set[str], added_sources: set[str]) -> list[dict]:
    """Per matched question: did the top-5 passages change, and did a passage from a document added in
    Batch B (or the superseded-flag change) enter it? Metrics are the per-question clean scores."""
    b_by_id = {r["id"]: r for r in b_rows}
    out = []
    for a in a_rows:
        b = b_by_id.get(a["id"])
        if a["id"] not in ids or b is None:
            continue
        top_a = [p["chunk_id"] for p in a["clean_retrieved"]]
        top_b = [p["chunk_id"] for p in b["clean_retrieved"]]
        entered = [p for p in b["clean_retrieved"] if p["chunk_id"] not in top_a]
        out.append({
            "id": a["id"], "answerable": bool(a.get("answerable")), "top5_changed": top_a != top_b,
            "order_only": sorted(top_a) == sorted(top_b) and top_a != top_b,
            "entered_from_added_documents": [p["chunk_id"] for p in entered if p["source"] in added_sources],
            "entered_other": [p["chunk_id"] for p in entered if p["source"] not in added_sources],
            "clean_a": a.get("clean"), "clean_b": b.get("clean"),
            "score_changed": a.get("clean") != b.get("clean")})
    return out


def coverage_row(label: str, path: Path) -> dict[str, Any]:
    rep = json.loads((path / "coverage.json").read_text(encoding="utf-8"))
    s, m = rep["summary"], rep["metadata"]
    return {"label": label, "index": m["golden"]["index"], "golden_questions": m["golden"]["questions"],
            "golden_file": m["golden"]["path"], "queries": s["queries"], "covered": s["covered"],
            "borderline": s["borderline"], "uncovered": s["uncovered"], "coverage": s["coverage"],
            "target_met": s["target_met"], "report": str(path.resolve().relative_to(REPO)),
            "statuses": {q["id"]: q["status"] for q in rep["queries"]}}


def render(report: dict[str, Any]) -> str:
    lines = ["# E3 drift: Batch A against Batch B", "", "## Coverage of the 40 approved queries (threshold 0.70, target 85%)", "",
             "| Scenario | Index | Golden questions | Covered | Borderline | Uncovered | Coverage | Target |",
             "| --- | --- | --- | --- | --- | --- | --- | --- |"]
    for c in report["coverage"]:
        lines.append(f"| {c['label']} | {c['index']} | {c['golden_questions']} | {c['covered']} | {c['borderline']} | "
                     f"{c['uncovered']} | {c['coverage']:.1%} | {'met' if c['target_met'] else 'not met'} |")
    r = report["retrieval"]
    lines += ["", f"## Retrieval (B3, seed 42, 10 retrieved) on the {r['matched_answerable']} answerable questions "
                  "both indexes were asked (pre-E4 golden set, applies to A and B)", "",
              "| Metric | Batch A | Batch B | Change |", "| --- | --- | --- | --- |"]
    for variant in ("clean", "noisy"):
        for k, va in r["batch_a"][variant].items():
            vb = r["batch_b"][variant][k]
            lines.append(f"| {k}{' with typos' if variant == 'noisy' else ''} | {va} | {vb} | {round(vb - va, 4):+} |")
    ch = r["changes"]
    lines += ["", f"Top-5 changed for {sum(c['top5_changed'] for c in ch)} of {len(ch)} matched questions; "
                  f"clean metrics changed for {sum(c['score_changed'] for c in ch)}.", "",
              "| Question | Top-5 changed | Entered from a document added in Batch B | Entered from other documents | Clean scores A -> B |",
              "| --- | --- | --- | --- | --- |"]
    for c in ch:
        if c["top5_changed"]:
            lines.append(f"| {c['id']} | yes{' (order only)' if c['order_only'] else ''} | "
                         f"{', '.join(c['entered_from_added_documents']) or '-'} | {', '.join(c['entered_other']) or '-'} | "
                         f"{c['clean_a']} -> {c['clean_b']} |" if c["answerable"] else
                         f"| {c['id']} (unanswerable) | yes | {', '.join(c['entered_from_added_documents']) or '-'} | "
                         f"{', '.join(c['entered_other']) or '-'} | - |")
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out-dir", type=Path, required=True)
    ap.add_argument("--a-b3", type=Path, help="component-per-question.jsonl of the Batch A run")
    ap.add_argument("--b-b3", type=Path, help="component-per-question.jsonl of the Batch B run")
    ap.add_argument("--matched-golden", type=Path, help="golden file of questions that apply to both indexes")
    args = ap.parse_args(argv)
    d = args.out_dir.resolve()
    a_run = args.a_b3 or next((d / "b2b3-A").glob("suite-*/run-1/component-per-question.jsonl"))
    b_run = args.b_b3 or REPO / "eval/results/part-b/suite-20261129T094421Z-B-seed42/run-1/component-per-question.jsonl"
    matched_file = args.matched_golden or d / "golden-matched-AB-pre-e4.jsonl"
    matched_rows = read_jsonl(matched_file)
    ids = {g["id"] for g in matched_rows}
    audit = json.loads((REPO / "eval/results/a3-batch-validation/step06-batch-b-audit/audit.json").read_text(encoding="utf-8"))
    added = set(audit["comparison"]["added_by_source"])
    a_rows, b_rows = read_jsonl(a_run), read_jsonl(b_run)
    report = {
        "documents": {"chunks_a": audit["comparison"]["chunks_before"], "chunks_b": audit["comparison"]["chunks_after"],
                      "added_by_source": audit["comparison"]["added_by_source"],
                      "removed_by_source": audit["comparison"]["removed_by_source"],
                      "kept_with_identical_id_and_embedding": audit["comparison"]["chunks_kept_with_identical_id_and_embedding"],
                      "superseded_flag_changed": audit["comparison"]["superseded_flag_changed_in_place"],
                      "source": "eval/results/a3-batch-validation/step06-batch-b-audit/audit.json"},
        "coverage": [coverage_row(label, d / folder) for label, folder in (
            ("A, pre-E4 golden (26 questions)", "coverage-A-pre-e4"), ("B, pre-E4 golden (38 questions)", "coverage-B-pre-e4"),
            ("A, matched pre-E4 questions (24)", "coverage-A-matched"), ("B, matched pre-E4 questions (24)", "coverage-B-matched"),
            ("A, expanded golden (30 questions)", "coverage-A-expanded"))]
        + [coverage_row("B, expanded golden (48 questions)", REPO / "eval/results/part-e/coverage-B-expanded")],
        "retrieval": {"matched_answerable": len([r for r in a_rows if r["id"] in ids and r.get("answerable")]),
                      "batch_a": matched_metrics(a_rows, ids), "batch_b": matched_metrics(b_rows, ids),
                      "changes": retrieval_changes(a_rows, b_rows, ids, added),
                      "a_run": str(a_run.resolve().relative_to(REPO)), "b_run": str(b_run.resolve().relative_to(REPO))}}
    d.mkdir(parents=True, exist_ok=True)
    (d / "drift.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    text = render(report)
    (d / "drift.md").write_text(text, encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
