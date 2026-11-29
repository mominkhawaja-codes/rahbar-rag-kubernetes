"""Part E coverage: classification, the measurement, input validation and exit codes.
A fake embedder stands in for Ollama; no network, no model, no index."""

from __future__ import annotations

import copy
import json
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import coverage as cov  # noqa: E402

SCRIPT = Path(__file__).resolve().parents[1] / "coverage.py"
CONFIG = yaml.safe_load(cov.CONFIG.read_text(encoding="utf-8"))


def query(qid: str, text: str, intended: str = "covered", status: str = "pending", **kw) -> dict:
    row = {"id": qid, "query": text, "intended": intended, "topic": f"topic {qid}", "area": "academic",
           "basis": "covered-by-golden" if intended == "covered" else "in-corpus-not-in-golden",
           "origin": "ai-drafted-candidate", "observed": False,
           "review": {"status": status, "reviewer": "A" if status in ("approved", "edited") else None,
                      "date": "2026-11-30" if status in ("approved", "edited") else None, "note": None}}
    row.update(kw)
    return row


def gq(gid: str, text: str) -> dict:
    return {"id": gid, "question": text}


def fake_embed(vectors: dict[str, list[float]]):
    def embed(texts: list[str]) -> list[list[float]]:
        return [vectors[t] for t in texts]
    return embed


def unit(angle_cos: float) -> list[float]:
    """A 2-d vector whose cosine with [1, 0] is angle_cos."""
    return [angle_cos, (1 - angle_cos ** 2) ** 0.5]


# ------------------------------------------------------------------ classification and measurement
@pytest.mark.parametrize("score, expected", [(0.70, "covered"), (0.7001, "covered"), (0.6999, "borderline"),
                                             (0.60, "borderline"), (0.5999, "uncovered"), (0.0, "uncovered")])
def test_classify_threshold_and_floor_boundaries(score, expected) -> None:
    assert cov.classify(score, 0.70, 0.60) == expected


def test_measure_records_top_three_and_the_coverage_share() -> None:
    golden_rows = [gq("g1", "gold one"), gq("g2", "gold two"), gq("g3", "gold three"), gq("g4", "gold four")]
    vecs = {"gold one": [1.0, 0.0], "gold two": [-0.6, 0.8], "gold three": [0.0, -1.0], "gold four": [0.6, -0.8],
            "near": unit(0.95), "middle": unit(0.65), "far": [-0.9, -0.436]}
    queries = [query("L1", "near"), query("L2", "middle", "uncovered"), query("L3", "far", "uncovered")]
    res = cov.measure(queries, golden_rows, fake_embed(vecs), CONFIG)
    s, rows = res["summary"], {r["id"]: r for r in res["queries"]}
    assert len(rows["L1"]["top_matches"]) == 3                      # top three of four golden questions
    assert rows["L1"]["top_matches"][0] == {"id": "g1", "question": "gold one", "score": 0.95}
    scores = [m["score"] for m in rows["L1"]["top_matches"]]
    assert scores == sorted(scores, reverse=True)
    assert [rows[i]["status"] for i in ("L1", "L2", "L3")] == ["covered", "borderline", "uncovered"]
    assert (s["queries"], s["covered"], s["borderline"], s["uncovered"]) == (3, 1, 1, 1)
    assert s["coverage"] == pytest.approx(0.3333, abs=1e-4) and s["target_met"] is False
    assert res["uncovered_by_topic"] == {"topic L2": ["L2"], "topic L3": ["L3"]}


def test_borderline_is_reported_but_not_counted_as_covered() -> None:
    res = cov.measure([query("L1", "q")], [gq("g1", "g")], fake_embed({"q": unit(0.65), "g": [1.0, 0.0]}), CONFIG)
    assert res["queries"][0]["status"] == "borderline" and res["summary"]["covered"] == 0
    assert res["summary"]["borderline"] == 1


def test_intent_disagreement_is_listed_not_hidden() -> None:
    res = cov.measure([query("L1", "q", "covered"), query("L2", "r", "uncovered")], [gq("g1", "g")],
                      fake_embed({"q": [0.0, 1.0], "r": [1.0, 0.0], "g": [1.0, 0.0]}), CONFIG)
    assert res["summary"]["disagreeing_with_intent"] == ["L1", "L2"]
    assert res["summary"]["intended_uncovered_found_covered"] == 1


def test_rejected_queries_are_not_scored() -> None:
    res = cov.measure([query("L1", "q"), query("L2", "r", status="rejected")], [gq("g1", "g")],
                      fake_embed({"q": [1.0, 0.0], "g": [1.0, 0.0]}), CONFIG)
    assert res["summary"]["queries"] == 1


def test_target_met_at_exactly_the_target() -> None:
    cfg = {**CONFIG, "coverage_target": 0.5}
    res = cov.measure([query("L1", "q"), query("L2", "r")], [gq("g1", "g")],
                      fake_embed({"q": [1.0, 0.0], "r": [0.0, 1.0], "g": [1.0, 0.0]}), cfg)
    assert res["summary"]["coverage"] == 0.5 and res["summary"]["target_met"] is True


# ------------------------------------------------------------------ validation of the query set
def full_set() -> list[dict]:
    return ([query(f"L{i:02d}", f"covered query {i}") for i in range(1, 29)]
            + [query(f"L{i:02d}", f"uncovered query {i}", "uncovered") for i in range(29, 41)])


def test_the_shipped_query_file_is_valid_and_honest_about_its_origin() -> None:
    rows = cov.load_queries()
    assert cov.validate_queries(rows, CONFIG, cov.golden.load()) == []
    assert len(rows) == 40 and sum(r["intended"] == "covered" for r in rows) == 28
    assert all(r["observed"] is False and r["origin"] == "ai-drafted-candidate" for r in rows)
    assert all(r["review"]["status"] == "pending" for r in rows) or any(
        r["review"]["reviewer"] for r in rows if r["review"]["status"] != "pending")


@pytest.mark.parametrize("mutate, fragment", [
    (lambda rows: rows.pop(), "queries; at least 40"),
    (lambda rows: rows[0].update(id=rows[1]["id"]), "duplicate id"),
    (lambda rows: rows[0].update(query="  "), "empty query"),
    (lambda rows: rows[0].update(intended="maybe"), "intended must be"),
    (lambda rows: rows[0].update(basis="somewhere"), "basis must be"),
    (lambda rows: rows[0].update(basis="outside-corpus"), "covered-by-golden"),
    (lambda rows: rows[30].update(basis="covered-by-golden"), "cannot be covered-by-golden"),
    (lambda rows: rows[0].pop("topic"), "missing field 'topic'"),
    (lambda rows: rows[0].update(observed="yes"), "observed must be"),
    (lambda rows: rows[0]["review"].update(status="approved"), "without a reviewer"),
    (lambda rows: [r.update(intended="covered", basis="covered-by-golden") for r in rows[28:]], "intended-covered"),
])
def test_invalid_query_sets_are_reported(mutate, fragment) -> None:
    rows = full_set()
    mutate(rows)
    assert any(fragment in p for p in cov.validate_queries(rows, CONFIG)), cov.validate_queries(rows, CONFIG)


def test_a_query_copied_from_a_golden_question_is_refused() -> None:
    rows = full_set()
    rows[0]["query"] = "What  CGPA does an undergraduate need,  to stay off academic warning?"
    golden_rows = [gq("q01", "What CGPA does an undergraduate need to stay off academic warning?")]
    assert any("identical to golden question q01" in p for p in cov.validate_queries(rows, CONFIG, golden_rows))


def test_require_reviewed_demands_a_person_for_every_query() -> None:
    assert cov.validate_queries(full_set(), CONFIG, require_reviewed=True)
    rows = [query(r["id"], r["query"], r["intended"], "approved") for r in full_set()]
    assert cov.validate_queries(rows, CONFIG, require_reviewed=True) == []


# ------------------------------------------------------------------ configuration
@pytest.mark.parametrize("mutate", [
    lambda c: c.update(version=2), lambda c: c.update(surprise=1),
    lambda c: c.update(similarity_threshold=1.5), lambda c: c.update(similarity_threshold=True),
    lambda c: c.update(borderline_floor=0.9), lambda c: c.update(coverage_target=0),
    lambda c: c.update(top_n=0), lambda c: c.pop("model"),
])
def test_bad_configuration_is_refused(tmp_path, mutate) -> None:
    cfg = copy.deepcopy(CONFIG)
    mutate(cfg)
    path = tmp_path / "c.yaml"
    path.write_text(yaml.safe_dump(cfg), encoding="utf-8")
    with pytest.raises(cov.CoverageError):
        cov.load_config(path)


def test_the_shipped_threshold_is_the_pre_registered_one() -> None:
    assert CONFIG["similarity_threshold"] == 0.70 and CONFIG["coverage_target"] == 0.85
    assert CONFIG["borderline_floor"] == 0.60


# ------------------------------------------------------------------ exit codes
def write_queries(tmp_path: Path, rows: list[dict]) -> Path:
    p = tmp_path / "queries.jsonl"
    p.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    return p


def golden_file(tmp_path: Path) -> Path:
    row = {"id": "g1", "question": "gold question", "expected_answer": "x", "answerable": True,
           "evidence": [{"document": "d.pdf", "page": 1, "section": "1"}], "difficulty": "standard",
           "origin": "human", "author": "T", "review": {"status": "not_required"}, "applies_to": ["A", "B"]}
    p = tmp_path / "golden.jsonl"
    p.write_text(json.dumps(row) + "\n", encoding="utf-8")
    return p


def embedder_for(rows: list[dict], covered_ids: set[str]):
    vecs = {"gold question": [1.0, 0.0]}
    for r in rows:
        vecs[r["query"]] = [1.0, 0.0] if r["id"] in covered_ids else [0.0, 1.0]
    return fake_embed(vecs)


def run_score(tmp_path: Path, rows: list[dict], covered_ids: set[str], *extra: str) -> int:
    return cov.main(["score", "--index", "B", "--queries", str(write_queries(tmp_path, rows)),
                     "--golden", str(golden_file(tmp_path)), "--out-dir", str(tmp_path / "out"), *extra],
                    embed=embedder_for(rows, covered_ids))


def test_exit_0_when_the_target_is_met_and_reports_are_written(tmp_path) -> None:
    rows = full_set()
    code = run_score(tmp_path, rows, {r["id"] for r in rows[:36]})          # 36 of 40 = 90 percent
    report = json.loads((tmp_path / "out" / "coverage.json").read_text(encoding="utf-8"))
    assert code == 0 and report["summary"]["coverage"] == 0.9 and report["summary"]["target_met"]
    assert report["metadata"]["queries"]["count"] == 40 and report["metadata"]["queries"]["observed"] == 0
    assert report["metadata"]["golden"]["ids"] == ["g1"] and len(report["metadata"]["config"]["sha256"]) == 64
    assert "Coverage 90.0%" in (tmp_path / "out" / "coverage.md").read_text(encoding="utf-8")


def test_exit_1_when_coverage_is_below_the_target(tmp_path) -> None:
    rows = full_set()
    code = run_score(tmp_path, rows, {r["id"] for r in rows[:28]})          # 28 of 40 = 70 percent
    report = json.loads((tmp_path / "out" / "coverage.json").read_text(encoding="utf-8"))
    assert code == 1 and report["summary"]["target_met"] is False
    assert sorted(report["uncovered_by_topic"]) == sorted(f"topic L{i}" for i in range(29, 41))


def test_exit_2_for_untrustworthy_input(tmp_path) -> None:
    rows = full_set()[:30]                                                   # too few queries
    assert run_score(tmp_path, rows, set()) == 2
    assert cov.main(["score", "--index", "B", "--queries", str(tmp_path / "missing.jsonl"),
                     "--golden", str(golden_file(tmp_path))], embed=fake_embed({})) == 2
    rows = full_set()
    assert run_score(tmp_path, rows, set(), "--require-reviewed") == 2      # nobody has reviewed them
    bad = tmp_path / "bad.jsonl"
    bad.write_text("{not json\n", encoding="utf-8")
    assert cov.main(["validate", "--queries", str(bad)]) == 2


def test_an_unreachable_embedding_service_is_exit_2_not_a_pass(tmp_path) -> None:
    write_queries(tmp_path, full_set())
    proc = subprocess.run([sys.executable, str(SCRIPT), "score", "--index", "B", "--queries",
                           str(tmp_path / "queries.jsonl"), "--golden", str(golden_file(tmp_path)),
                           "--ollama-url", "http://127.0.0.1:9"], capture_output=True, text=True, timeout=120)
    assert proc.returncode == 2 and "INVALID" in proc.stderr


def test_validate_as_a_process_on_the_shipped_files() -> None:
    proc = subprocess.run([sys.executable, str(SCRIPT), "validate"], capture_output=True, text=True, timeout=60)
    assert proc.returncode == 0 and "40 queries" in proc.stdout


def test_review_table_lists_every_query_and_states_the_origin() -> None:
    text = cov.review_table(full_set())
    assert text.count("\n| L") == 40 and "not observed user traffic" in text
