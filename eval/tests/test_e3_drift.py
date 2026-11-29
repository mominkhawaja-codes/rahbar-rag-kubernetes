"""E3 drift report: matched-question metrics and retrieval changes, from synthetic rows only."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import e3_drift as drift  # noqa: E402


def row(qid, recall5, top, answerable=True):
    scores = {"recall@3": recall5, "recall@5": recall5, "reciprocal_rank": recall5, "ndcg@5": recall5}
    r = {"id": qid, "answerable": answerable,
         "clean_retrieved": [{"chunk_id": c, "source": c.rsplit("-", 1)[0]} for c in top]}
    if answerable:
        r.update(clean=scores, noisy=scores)
    return r


def test_matched_metrics_use_only_the_shared_answerable_questions() -> None:
    rows = [row("q1", 1.0, ["a-1"]), row("q2", 0.0, ["a-2"]), row("only-here", 1.0, ["a-3"]),
            row("s1", 0.0, ["a-4"], answerable=False)]
    out = drift.matched_metrics(rows, {"q1", "q2", "s1"})
    assert out["questions"] == 2 and out["clean"]["recall@5"] == 0.5 and out["noisy"]["mrr"] == 0.5


def test_retrieval_changes_name_the_added_document_and_ignore_unshared_questions() -> None:
    a = [row("q1", 1.0, ["rules-1", "rules-2"]), row("q2", 1.0, ["rules-3"]), row("only-a", 1.0, ["x-1"])]
    b = [row("q1", 1.0, ["rules-1", "hostel-9"]), row("q2", 1.0, ["rules-3"]), row("only-b", 1.0, ["y-1"])]
    out = {c["id"]: c for c in drift.retrieval_changes(a, b, {"q1", "q2"}, {"hostel"})}
    assert set(out) == {"q1", "q2"}
    assert out["q1"]["top5_changed"] and out["q1"]["entered_from_added_documents"] == ["hostel-9"]
    assert not out["q1"]["score_changed"] and not out["q2"]["top5_changed"]


def test_order_only_change_is_not_reported_as_a_new_passage() -> None:
    a, b = [row("q1", 1.0, ["r-1", "r-2"])], [row("q1", 1.0, ["r-2", "r-1"])]
    c = drift.retrieval_changes(a, b, {"q1"}, {"hostel"})[0]
    assert c["top5_changed"] and c["order_only"] and c["entered_from_added_documents"] == []
