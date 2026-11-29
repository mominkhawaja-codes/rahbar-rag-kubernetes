"""The Part B golden set (eval/golden.jsonl): loading, filtering by index, and the check
against the assignment's requirements (B1).

One JSON object per line. Fields:
    id, question, expected_answer, answerable,
    evidence: [{document, page, section, page_note, page_verified?, page_candidates?}],
    type, difficulty ("standard" | "hard" | null), hard_reason,
    origin ("human" | "synthetic" | null = not recorded), author,
    review: {status, reviewer, date, note}, applies_to (["A"], ["B"] or both), source
`origin` null means the provenance was never recorded; it is neither human nor synthetic until
someone who knows says so. A synthetic question counts as reviewed only when a named person
approved or edited it on a recorded date.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from . import REPO

GOLDEN = REPO / "eval" / "golden.jsonl"
REQUIRED_FIELDS = ("id", "question", "expected_answer", "answerable", "evidence", "difficulty",
                   "origin", "review", "applies_to")
ORIGINS = {"human", "synthetic", None}
REVIEW_STATES = {None, "pending", "approved", "edited", "rejected", "not_required"}
REVIEWED = {"approved", "edited"}
INDEXES = {"A", "B"}


def load(path: Path = GOLDEN) -> list[dict[str, Any]]:
    rows = []
    for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if line.strip():
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError as exc:
                raise ValueError(f"{path}:{n}: not valid JSON: {exc}") from exc
    return rows


def save(rows: list[dict[str, Any]], path: Path = GOLDEN) -> None:
    tmp = path.with_suffix(".tmp")
    tmp.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    tmp.replace(path)


def for_index(rows: list[dict], index: str) -> list[dict]:
    """The questions that apply to one index (rejected candidates are left out)."""
    return [r for r in rows if index in r.get("applies_to", [])
            and (r.get("review") or {}).get("status") != "rejected"]


def batch_b_documents() -> set[str]:
    index = REPO / "corpus" / "batch_b" / "_index.json"
    if not index.exists():
        return set()
    return {e["file"] for e in json.loads(index.read_text(encoding="utf-8"))}


def structural_errors(rows: list[dict]) -> list[str]:
    errors, seen = [], set()
    for r in rows:
        rid = r.get("id", "?")
        for f in REQUIRED_FIELDS:
            if f not in r:
                errors.append(f"{rid}: missing field {f!r}")
        if rid in seen:
            errors.append(f"{rid}: duplicate id")
        seen.add(rid)
        if r.get("origin") not in ORIGINS:
            errors.append(f"{rid}: origin must be human, synthetic or null")
        if (r.get("review") or {}).get("status") not in REVIEW_STATES:
            errors.append(f"{rid}: unknown review status {(r.get('review') or {}).get('status')!r}")
        if not set(r.get("applies_to") or []) or not set(r.get("applies_to") or []) <= INDEXES:
            errors.append(f"{rid}: applies_to must be a non-empty subset of {sorted(INDEXES)}")
        if r.get("answerable") and not r.get("evidence"):
            errors.append(f"{rid}: answerable but no evidence document")
        if r.get("answerable") is False and r.get("evidence"):
            errors.append(f"{rid}: unanswerable but lists evidence")
        review = r.get("review") or {}
        if review.get("status") in REVIEWED and not (review.get("reviewer") and review.get("date")):
            errors.append(f"{rid}: reviewed without a reviewer name and date")
        if r.get("origin") == "human" and not r.get("author"):
            errors.append(f"{rid}: human question without an author")
    return errors


def requirements(rows: list[dict]) -> list[dict[str, Any]]:
    """Each B1 requirement: what is needed, what the file has, and whether it is met."""
    live = [r for r in rows if (r.get("review") or {}).get("status") != "rejected"]
    answerable = [r for r in live if r.get("answerable")]
    with_pages = [r for r in answerable
                  if r.get("evidence") and all(e.get("document") and e.get("page") is not None
                                               for e in r["evidence"])]
    pages_checked = [r for r in with_pages if all(e.get("page_verified") for e in r["evidence"])]
    b_docs = batch_b_documents()
    batch_b = [r for r in live if any(e.get("document") in b_docs for e in r.get("evidence") or [])]
    human_all = [r for r in live if r.get("origin") == "human"]
    # a human question whose expected answer or wording is still undecided does not count yet
    human = [r for r in human_all if (r.get("review") or {}).get("status") != "pending"]
    synthetic = [r for r in live if r.get("origin") == "synthetic"]
    reviewed = [r for r in synthetic if (r.get("review") or {}).get("status") in REVIEWED]

    def req(name: str, needed: int, have: list, detail: str = "") -> dict[str, Any]:
        unreviewed = sum(1 for r in have if r.get("origin") == "synthetic"
                         and (r.get("review") or {}).get("status") == "pending")
        if unreviewed and "pending review" not in detail:
            detail = "; ".join(x for x in (detail, f"{unreviewed} of these are synthetic candidates "
                                                   "still pending review") if x)
        return {"requirement": name, "needed": needed, "have": len(have), "ok": len(have) >= needed,
                "ids": [r["id"] for r in have], "detail": detail, "unreviewed_candidates": unreviewed}

    return [
        req("questions in total", 25, live),
        req("answerable, with document and page", 15, with_pages,
            f"{len(answerable)} answerable; pages checked against the source by a person: "
            f"{len(pages_checked)}"),
        req("unanswerable (correct behaviour is to abstain)", 5,
            [r for r in live if r.get("answerable") is False]),
        req("hard (paraphrased, several chunks, or Batch B)", 5,
            [r for r in live if r.get("difficulty") == "hard"]),
        req("Batch B coverage (evidence in a Batch B document)", 1, batch_b),
        req("written by hand by the group (origin human)", 8, human,
            f"{len(human_all)} written, {len(human_all) - len(human)} held back as pending a decision"
            if len(human_all) != len(human) else ""),
        req("synthetic questions reviewed by hand", 8, reviewed,
            f"{len(synthetic)} synthetic; pending review: "
            f"{sum(1 for r in synthetic if (r.get('review') or {}).get('status') == 'pending')}"),
        {"requirement": "origin not recorded (neither human nor synthetic)", "needed": None,
         "have": sum(1 for r in live if r.get("origin") is None), "ok": None,
         "ids": [r["id"] for r in live if r.get("origin") is None],
         "detail": "labelled only by someone who knows who wrote them"},
    ]


def report(rows: list[dict]) -> tuple[str, bool]:
    lines, ok = [], True
    errors = structural_errors(rows)
    for e in errors:
        lines.append(f"ERROR   {e}")
    for r in requirements(rows):
        if r["ok"] is None:
            lines.append(f"INFO    {r['requirement']}: {r['have']}  {r['detail']}")
            continue
        ok &= r["ok"]
        mark = "MET    " if r["ok"] else "PENDING"
        lines.append(f"{mark} {r['requirement']}: {r['have']} of {r['needed']}"
                     + (f"  ({r['detail']})" if r["detail"] else ""))
    return "\n".join(lines), ok and not errors
