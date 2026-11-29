"""Part B suite: golden validation, retrieval metrics, the faithfulness proxy, seeded noise,
two-run comparison and output handling. No network, no model, no index."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import run_suite  # noqa: E402
from suite import e2e_level, golden, metrics, noise, report  # noqa: E402


def q(qid: str, **kw) -> dict:
    row = {"id": qid, "question": f"Question {qid}?", "expected_answer": "2.00", "answerable": True,
           "evidence": [{"document": "rules.pdf", "page": 3, "section": "5.4"}], "type": "ordinary",
           "difficulty": "standard", "hard_reason": None, "origin": None, "author": None,
           "review": {"status": None, "reviewer": None, "date": None, "note": None},
           "applies_to": ["A", "B"], "source": "test"}
    row.update(kw)
    return row


# ------------------------------------------------------------------ B1 golden set
def test_the_real_golden_file_is_valid_and_never_claims_unrecorded_human_work() -> None:
    rows = golden.load()
    assert golden.structural_errors(rows) == []
    assert len(rows) >= 25
    assert all(r["origin"] in (None, "synthetic") for r in rows if not str(r.get("author") or "").strip()
               or r["origin"] != "human")
    # nothing is marked reviewed by a person unless a person recorded it
    for r in rows:
        if r["review"]["status"] in golden.REVIEWED:
            assert r["review"]["reviewer"] and r["review"]["date"]
    converted = [r for r in rows if r["source"].startswith("eval/golden.yaml")]
    assert len(converted) == 19 and all(r["origin"] is None for r in converted)


def test_conversion_kept_the_19_questions_and_answers_unchanged() -> None:
    import yaml

    original = yaml.safe_load((golden.REPO / "eval" / "golden.yaml").read_text(encoding="utf-8"))
    original = original if isinstance(original, list) else original["questions"]
    by_id = {r["id"]: r for r in golden.load()}
    for o in original:
        new = by_id[o["id"]]
        assert new["question"] == o["question"] and new["expected_answer"] == o.get("expect")
        assert new["answerable"] is (not o.get("must_abstain", False)) and new["type"] == o["type"]
        assert [e["section"] for e in new["evidence"]] == [r["section"] for r in o.get("relevant") or []]


def test_a_pending_human_question_is_not_counted_as_written_by_hand() -> None:
    held = {"status": "pending", "reviewer": None, "date": None, "note": "undecided"}
    rows = [q("h1", origin="human", author="A Person"),
            q("h2", origin="human", author="A Person", review=held)]
    req = {r["requirement"]: r for r in golden.requirements(rows)}["written by hand by the group (origin human)"]
    assert req["have"] == 1 and req["ids"] == ["h1"] and "1 held back" in req["detail"]


def test_alternative_evidence_counts_only_when_it_matches_its_own_section() -> None:
    ev = [{"document": "a.pdf", "page": 1, "section": "2.8",
           "alternatives": [{"document": "b.html", "page": 1, "section": "Letter Code Interpretation"}]}]
    other_section = {"source": "b.html", "section": "Description of Grades", "page": 1}
    unrelated = {"source": "c.pdf", "section": "2.8", "page": 1}
    alternative = {"source": "b.html", "section": "Letter Code Interpretation", "page": 1}
    assert not metrics.is_relevant(ev[0], other_section) and not metrics.is_relevant(ev[0], unrelated)
    assert metrics.retrieval_scores(ev, [other_section, unrelated])["recall@5"] == 0.0
    scores = metrics.retrieval_scores(ev, [other_section, alternative])
    assert scores["recall@5"] == 1.0 and scores["reciprocal_rank"] == 0.5
    # the item still counts once, even when the primary and the alternative are both retrieved
    both = metrics.retrieval_scores(ev, [{"source": "a.pdf", "section": "Rules [2.4-2.11]", "page": 12}, alternative])
    assert both["recall@5"] == 1.0 and both["reciprocal_rank"] == 1.0


def test_requirements_report_met_and_pending() -> None:
    rows = ([q(f"h{i}", origin="human", author="A Person", difficulty="hard") for i in range(8)]
            + [q(f"s{i}", origin="synthetic", review={"status": "approved", "reviewer": "B",
                                                      "date": "2026-11-28", "note": None})
               for i in range(8)]
            + [q(f"u{i}", answerable=False, evidence=[], expected_answer=None) for i in range(5)]
            + [q(f"x{i}") for i in range(4)])
    reqs = {r["requirement"]: r for r in golden.requirements(rows)}
    assert reqs["questions in total"]["ok"] and reqs["written by hand by the group (origin human)"]["ok"]
    assert reqs["synthetic questions reviewed by hand"]["ok"]
    assert not reqs["Batch B coverage (evidence in a Batch B document)"]["ok"]   # rules.pdf is not Batch B
    pending = [q("p", origin="synthetic", review={"status": "pending", "reviewer": None, "date": None,
                                                 "note": None})]
    assert not {r["requirement"]: r for r in golden.requirements(pending)}[
        "synthetic questions reviewed by hand"]["ok"]


def test_structural_errors_catch_unrecorded_reviews_and_authors() -> None:
    errors = golden.structural_errors([
        q("a", origin="synthetic", review={"status": "approved", "reviewer": None, "date": None, "note": None}),
        q("b", origin="human", author=None),
        q("b"),
        q("c", answerable=False),                     # unanswerable but lists evidence
        q("d", applies_to=["C"]),
    ])
    assert any("reviewed without a reviewer" in e for e in errors)
    assert any("human question without an author" in e for e in errors)
    assert any("duplicate id" in e for e in errors)
    assert any("unanswerable but lists evidence" in e for e in errors)
    assert any("applies_to" in e for e in errors)


def test_for_index_filters_by_index_and_drops_rejected() -> None:
    rows = [q("a", applies_to=["A"]), q("b", applies_to=["B"]),
            q("c", review={"status": "rejected", "reviewer": "x", "date": "d", "note": None})]
    assert [r["id"] for r in golden.for_index(rows, "A")] == ["a"]
    assert [r["id"] for r in golden.for_index(rows, "B")] == ["b"]


# ------------------------------------------------------------------ B3 retrieval metrics
def ref(source: str, section: str, page: int = 1) -> dict:
    return {"source": source, "section": section, "page": page}


def test_retrieval_scores_recall_mrr_and_ndcg() -> None:
    evidence = [{"document": "rules.pdf", "page": 24, "section": "5.4"}]
    retrieved = [ref("x.pdf", "A"), ref("rules.pdf", "Warning [5.4-5.7]", 24), ref("y.pdf", "B")]
    s = metrics.retrieval_scores(evidence, retrieved)
    assert s["recall@3"] == 1.0 and s["recall@5"] == 1.0
    assert s["reciprocal_rank"] == 0.5
    assert s["ndcg@5"] == pytest.approx(1 / 1.5849625, rel=1e-6)          # 1/log2(3)
    miss = metrics.retrieval_scores(evidence, [ref("x.pdf", "A")] * 5)
    assert miss == {"recall@3": 0.0, "recall@5": 0.0, "reciprocal_rank": 0.0, "ndcg@5": 0.0}


def test_two_evidence_items_and_repeated_chunks_are_counted_once() -> None:
    evidence = [{"document": "a.pdf", "page": 1, "section": "1.1"},
                {"document": "a.pdf", "page": 2, "section": "2.1"}]
    retrieved = [ref("a.pdf", "One [1.1-1.2]"), ref("a.pdf", "One [1.1-1.2]"), ref("z", "z"),
                 ref("z", "z"), ref("a.pdf", "Two [2.1]")]
    s = metrics.retrieval_scores(evidence, retrieved)
    assert s["recall@3"] == 0.5 and s["recall@5"] == 1.0 and s["reciprocal_rank"] == 1.0
    assert s["ndcg@5"] < 1.0


def test_relevance_falls_back_to_page_then_document() -> None:
    assert metrics.is_relevant({"document": "h.html", "page": 1, "section": None}, ref("h.html", "x", 1))
    assert not metrics.is_relevant({"document": "h.html", "page": 2, "section": None}, ref("h.html", "x", 1))
    assert metrics.is_relevant({"document": "h.html", "page": None, "section": None}, ref("h.html", "x", 9))
    assert not metrics.is_relevant({"document": "a.pdf", "page": 1, "section": "5.4"}, ref("b.pdf", "5.4"))


# ------------------------------------------------------------------ B4 faithfulness proxy
OFFERED = [
    {"n": 1, "source": "faq.md", "section": "1. Student cards [1.1-1.3]", "page": "1",
     "text": "1.2 To replace a lost card, report the loss and pay a fee of Rs. 500. "
             "1.3 A replacement card is issued within 3 working days."},
    {"n": 2, "source": "lib.pdf", "section": "4. Fines [4.1-4.2]", "page": "1",
     "text": "4.1 The fine for an overdue book is Rs. 20 per day."},
]
M1, M2 = "[faq.md / 1. Student cards [1.1-1.3]]", "[lib.pdf / 4. Fines [4.1-4.2]]"


def test_supported_answer_is_faithful() -> None:
    result = metrics.faithfulness(f"A replacement card costs Rs. 500. {M1}\n"
                                  f"It is issued within 3 working days. {M1}", OFFERED)
    assert result["verdict"] == "faithful"
    assert [s["label"] for s in result["sentences"]] == ["supported", "supported"]


def test_a_number_in_no_passage_is_unsupported() -> None:
    result = metrics.faithfulness(f"A replacement card costs Rs. 750. {M1}", OFFERED)
    assert result["verdict"] == "unfaithful" and "750" in result["sentences"][0]["reason"]


def test_a_number_from_an_uncited_passage_is_uncertain() -> None:
    result = metrics.faithfulness(f"The overdue fine is Rs. 20 per day. {M1}", OFFERED)
    assert result["verdict"] == "uncertain" and "does not cite" in result["sentences"][0]["reason"]


def test_a_sentence_without_citation_and_an_unsupported_negation() -> None:
    assert metrics.faithfulness("Cards are free.", OFFERED)["verdict"] == "unfaithful"
    neg = metrics.faithfulness(f"A lost card is not replaced. {M1}", OFFERED)
    assert neg["verdict"] == "uncertain" and "negation" in neg["sentences"][0]["reason"]


def test_low_word_overlap_is_uncertain_not_supported() -> None:
    result = metrics.faithfulness(f"Graduation ceremonies happen in December. {M2}", OFFERED)
    assert result["verdict"] == "uncertain"


def test_numbers_are_normalised() -> None:
    assert metrics.numbers("Rs. 1,500 and 80% and 2.00") == {"1500", "80%", "2"}


def test_passages_are_parsed_from_the_stored_prompt() -> None:
    user = ('Passages:\n\n<passage n="1" source="faq.md" section="Cards [1.1]" page="1">\n'
            "Fee Rs. 500.\n</passage>\n\nQuestion (from a student; ...):\nHow much?")
    (p,) = metrics.passages_from_prompt([{"role": "system", "content": "s"},
                                         {"role": "user", "content": user}])
    assert (p["source"], p["section"], p["text"]) == ("faq.md", "Cards [1.1]", "Fee Rs. 500.")


def test_expected_answer_proxy() -> None:
    assert e2e_level.expected_found("4 books for 14 days", "You may borrow 4 books for 14 days.")
    assert not e2e_level.expected_found("Rs. 68,000", "It costs Rs. 52,000.")
    assert e2e_level.expected_found("Only the lab", "Only the lab must be repeated.")
    assert e2e_level.expected_found(None, "anything") is None


# ------------------------------------------------------------------ seeded noise
def test_noise_is_seeded_per_question_and_changes_the_query() -> None:
    text = "How many working days does a student have to appeal an examination result?"
    a, b = noise.perturb(text, 0.15, 42, "s06"), noise.perturb(text, 0.15, 42, "s06")
    assert a == b and a != text
    assert noise.perturb(text, 0.15, 43, "s06") != a or noise.perturb(text, 0.15, 44, "s06") != a
    assert noise.perturb("Is it ok?", 0.5, 1, "x") == "Is it ok?"           # no word over 3 letters


# ------------------------------------------------------------------ comparison and output
def results(run_id: str, recall: float, answer: str) -> dict:
    return {"run_id": run_id, "seed": 42, "index": "B", "levels": ["component", "e2e"],
            "provenance": {"data_kind": "stub", "data_kind_reason": "test"},
            "component": {"clean": {"recall@3": recall, "recall@5": recall, "mrr": 0.5, "ndcg@5": 0.6},
                          "noisy": {"recall@5": 0.5, "mrr": 0.4, "ndcg@5": 0.5}},
            "e2e": {"grounded_answer_rate": 1.0, "latency_seconds": {"p50": 1.0, "p95": 2.0},
                    "faithfulness": {"faithful_rate": 1.0, "unfaithful_rate": 0.0},
                    "per_question": [{"id": "q1", "response": {"answer": answer, "outcome": "answered"}}]},
            "problems": []}


def test_compare_reports_identical_and_differing_metrics() -> None:
    comp = report.compare(results("r1", 0.8, "Rs. 500."), results("r2", 0.75, "Rs. 500 only."))
    by = {m["metric"]: m for m in comp["metrics"]}
    assert by["B3 MRR"]["identical"] and by["B3 recall@3"]["difference"] == pytest.approx(-0.05)
    assert comp["same_seed"] and comp["differing_answers"] == ["q1"]
    assert "B4 generation is not guaranteed deterministic" in "".join(comp["possible_sources_of_variation"])
    assert "| B3 recall@3 | 0.8 | 0.75 |" in report.comparison_table(comp)


def test_summary_table_marks_the_data_kind() -> None:
    table = report.summary_table(results("r1", 0.8, "x"))
    assert "Data kind: **stub**" in table and "| B3 recall@5 | 0.8 |" in table


class FakeRetriever:
    def __init__(self) -> None:
        self.calls = 0

    def collection(self, refresh: bool = False):
        return SimpleNamespace(metadata={"built_at": "t"}, count=lambda: 3)

    def index_id(self) -> str:
        return "idx1"

    def retrieve(self, question: str, k: int):
        self.calls += 1
        return [SimpleNamespace(chunk_id="c1", source="rules.pdf", section="Warning [5.4-5.7]", page=3,
                                score=0.8, doc_version="2026", superseded=False)]


def test_run_suite_writes_timestamped_runs_and_a_comparison(tmp_path: Path, monkeypatch) -> None:
    gold = tmp_path / "golden.jsonl"
    gold.write_text("".join(json.dumps(r) + "\n" for r in [q("a"), q("b", answerable=False, evidence=[],
                                                                    expected_answer=None)]), encoding="utf-8")
    monkeypatch.setattr(run_suite, "retriever_for", lambda args: FakeRetriever())
    code = run_suite.main(["--index", "B", "--levels", "component", "--seed", "7", "--repeat", "2",
                           "--golden", str(gold), "--results-dir", str(tmp_path / "out")])
    assert code == 0
    (base,) = (tmp_path / "out").iterdir()
    assert base.name.startswith("suite-") and base.name.endswith("-B-seed7")
    first = json.loads((base / "run-1" / "results.json").read_text(encoding="utf-8"))
    assert first["component"]["clean"]["recall@5"] == 1.0 and first["provenance"]["index_id"] == "idx1"
    assert (base / "run-1" / "component-per-question.jsonl").exists()
    comp = json.loads((base / "comparison.json").read_text(encoding="utf-8"))
    assert all(m["identical"] for m in comp["metrics"])


def test_run_suite_fails_when_the_index_is_unreachable(tmp_path: Path, monkeypatch) -> None:
    class Down(FakeRetriever):
        def collection(self, refresh: bool = False):
            raise ConnectionError("no chroma")

    gold = tmp_path / "golden.jsonl"
    gold.write_text(json.dumps(q("a")) + "\n", encoding="utf-8")
    monkeypatch.setattr(run_suite, "retriever_for", lambda args: Down())
    assert run_suite.main(["--index", "A", "--levels", "component", "--golden", str(gold),
                           "--results-dir", str(tmp_path / "out")]) == 1


def test_e2e_scoring_flags_errors_cache_and_computes_faithfulness() -> None:
    answer = f"A replacement card costs Rs. 500. {M1}"
    prompt = {"messages": [{"role": "system", "content": "s"}, {"role": "user", "content":
              'Passages:\n\n<passage n="1" source="faq.md" section="1. Student cards [1.1-1.3]" page="1">\n'
              + OFFERED[0]["text"] + "\n</passage>\n\nQuestion (from a student; x):\nHow much?"}]}
    rows = [
        {"id": "s08", "request_id": "r-s08", "answerable": True, "expected_answer": "Rs. 500", "seconds": 1.5,
         "error": None, "response": {"answer": answer, "answered_from_context": True, "outcome": "answered",
                                     "citations": [{"source": "faq.md", "section": "1. Student cards [1.1-1.3]"}],
                                     "retrieved": [{"source": "faq.md", "section": "1. Student cards [1.1-1.3]"}],
                                     "provider": "hosted", "cached": False}},
        {"id": "s12", "request_id": "r-s12", "answerable": False, "expected_answer": None, "seconds": 0.5,
         "error": None, "response": {"answer": "not covered", "answered_from_context": False, "citations": [],
                                     "retrieved": [], "outcome": "abstained", "provider": "hosted"}},
        {"id": "x", "request_id": "r-x", "answerable": True, "expected_answer": "1", "seconds": 9.0,
         "error": "ConnectError: refused", "response": {}},
    ]
    s = e2e_level.score(rows, {"r-s08": {"trace_id": "r-s08", "prompt": prompt, "timestamp": "2026-11-28T00:00:00Z"}})
    assert s["errors"] == 1 and s["error_ids"] == ["x"]
    assert s["citation_validity"] == 1.0 and s["abstention_correctness"] == 1.0
    assert s["faithfulness"]["faithful"] == 1 and s["expected_answer_found_rate"] == 1.0
    assert s["latency_seconds"]["n"] == 2 and s["providers"] == ["hosted"]


# ------------------------------------------------------------------ hosted failure handling
FAILED = {"answer": "I couldn't produce a reliable answer right now.", "answered_from_context": False,
          "outcome": "generation_failed", "citations": [], "retrieved": [], "provider": "hosted", "cached": False}
OK_ANSWER = {"answer": "Rs. 500", "answered_from_context": True, "outcome": "answered", "provider": "hosted",
             "citations": [{"source": "faq.md", "section": "1"}], "retrieved": [{"source": "faq.md", "section": "1"}],
             "cached": False}


def test_ask_all_stops_after_three_generation_failures_in_a_row(monkeypatch) -> None:
    asked: list[str] = []

    def fake_ask(client, api, question, request_id=None):
        asked.append(request_id)
        return dict(FAILED)

    monkeypatch.setattr(e2e_level, "ask", fake_ask)
    rows = e2e_level.ask_all("http://x", [q(f"q{i}") for i in range(10)], "r", 5.0, 0.0)
    assert len(rows) == 3 and len(asked) == 3          # not ten: the rest would fail the same way


def test_a_success_resets_the_failure_streak(monkeypatch) -> None:
    replies = iter([FAILED, FAILED, OK_ANSWER, FAILED, FAILED, OK_ANSWER])
    monkeypatch.setattr(e2e_level, "ask", lambda *a, **k: dict(next(replies)))
    assert len(e2e_level.ask_all("http://x", [q(f"q{i}") for i in range(6)], "r", 5.0, 0.0)) == 6


def test_a_run_with_failed_generation_is_not_a_correct_run(tmp_path: Path, monkeypatch) -> None:
    gold = tmp_path / "golden.jsonl"
    gold.write_text("".join(json.dumps(q(f"q{i}")) + "\n" for i in range(5)), encoding="utf-8")
    monkeypatch.setattr(e2e_level, "ask", lambda *a, **k: dict(FAILED))
    code = run_suite.main(["--index", "B", "--levels", "e2e", "--golden", str(gold),
                           "--results-dir", str(tmp_path / "out")])
    assert code == 1
    (base,) = (tmp_path / "out").iterdir()
    res = json.loads((base / "run-1" / "results.json").read_text(encoding="utf-8"))
    assert res["e2e"]["generation_failed_ids"] == ["q0", "q1", "q2"]      # partial rows are kept and saved
    assert any("failed in generation" in p for p in res["problems"])
    assert any("stopped early after 3 of 5" in p for p in res["problems"])


def test_only_selects_questions_and_rejects_unknown_ids(tmp_path: Path, monkeypatch) -> None:
    gold = tmp_path / "golden.jsonl"
    gold.write_text("".join(json.dumps(q(i)) + "\n" for i in ("a", "b", "c")), encoding="utf-8")
    seen: list[str] = []
    monkeypatch.setattr(e2e_level, "ask", lambda c, api, question, request_id=None: (seen.append(request_id),
                                                                                    dict(OK_ANSWER))[1])
    assert run_suite.main(["--index", "B", "--levels", "e2e", "--only", "b", "--golden", str(gold),
                           "--results-dir", str(tmp_path / "o1")]) == 0
    assert len(seen) == 1 and seen[0].endswith("-b")
    assert run_suite.main(["--index", "B", "--levels", "e2e", "--only", "nope", "--golden", str(gold),
                           "--results-dir", str(tmp_path / "o2")]) == 1
    assert len(seen) == 1                                                   # nothing was asked


def test_key_check_reports_a_rejection_without_echoing_the_key() -> None:
    import httpx

    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
    import run_part_b_native as launcher

    secret = "gsk_test_secret_value"
    seen: dict = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["auth"] = request.headers["authorization"]
        return httpx.Response(401, json={"error": {"message": "Invalid API Key"}})

    message = launcher.check_key(secret, transport=httpx.MockTransport(handler))
    assert message and "401" in message and secret not in message and seen["auth"] == f"Bearer {secret}"
    assert launcher.check_key(secret, transport=httpx.MockTransport(lambda r: httpx.Response(200, json={}))) is None
    assert launcher.check_key(secret, transport=httpx.MockTransport(lambda r: httpx.Response(503))) is None


def test_index_identity_comes_from_traces_only_when_they_agree() -> None:
    one = {"collection": {"index_id": "abc123", "chunks": 642, "built_at": "2026-11-27T16:20:45Z"}}
    assert run_suite.trace_index_identity([one, dict(one)]) == {
        "index_id": "abc123", "chunks": 642, "built_at": "2026-11-27T16:20:45Z"}
    other = {"collection": {"index_id": "zzz", "chunks": 612, "built_at": None}}
    assert run_suite.trace_index_identity([one, other]) is None      # mixed indexes: record nothing
    assert run_suite.trace_index_identity([]) is None
    assert run_suite.trace_index_identity([{"collection": {}}]) is None   # no id: never invented


def test_observed_top_k_reads_what_the_api_traces_say() -> None:
    traces = [{"pipeline": {"top_k": 4}}, {"pipeline": {"top_k": 4}}, {"pipeline": {}}]
    assert run_suite.observed_top_k(traces) == [4]
    assert run_suite.observed_top_k([{"pipeline": {"top_k": 5}}, {"pipeline": {"top_k": 4}}]) == [4, 5]
    assert run_suite.observed_top_k([]) == []


def test_top_k_flag_is_validated_and_defaults_to_none() -> None:
    assert run_suite.parse(["--index", "B"]).top_k is None
    assert run_suite.parse(["--index", "B", "--top-k", "4"]).top_k == 4
    with pytest.raises(SystemExit):
        run_suite.parse(["--index", "B", "--top-k", "0"])


def test_index_conflict_between_the_api_and_the_measured_collection_is_a_problem() -> None:
    trace = {"collection": {"index_id": "api111", "chunks": 642, "built_at": "t"}}
    assert "api111" in run_suite.index_conflict("chroma222", [trace])
    assert run_suite.index_conflict("api111", [trace]) is None
    assert run_suite.index_conflict(None, [trace]) is None            # no component level: nothing to compare
    assert run_suite.index_conflict("chroma222", []) is None          # no traces: unknown, not a conflict


def test_a_baked_commit_is_used_when_there_is_no_git_checkout(monkeypatch) -> None:
    monkeypatch.setenv("GIT_COMMIT", "abc1234")
    assert run_suite.git_commit() == "abc1234"
    monkeypatch.setenv("GIT_COMMIT", "unknown")
    assert run_suite.git_commit() != "unknown"
