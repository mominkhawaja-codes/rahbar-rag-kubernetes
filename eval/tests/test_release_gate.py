"""Release gate (C2): PASS, FAIL, thresholds at their boundaries, missing or incompatible evidence,
and the process exit codes a Kubernetes Job relies on. No network, no model, no index."""

from __future__ import annotations

import copy
import json
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import release_gate as gate  # noqa: E402

GATE_SCRIPT = Path(__file__).resolve().parents[1] / "release_gate.py"
REAL_CONFIG = Path(__file__).resolve().parents[1] / "release-gate.yaml"

BASE_COMPONENT = {"clean": {"recall@3": 0.9429, "recall@5": 0.9429, "mrr": 0.8175, "ndcg@5": 0.8479},
                  "noisy": {"recall@3": 0.8857, "recall@5": 0.9429, "mrr": 0.7938, "ndcg@5": 0.8315}}
BASE_E2E = {"errors": 0, "generation_failed_ids": [], "cached_answers": [],
            "outcomes": {"answered": 29, "abstained": 4, "citation_failed": 5},
            "grounded_answer_rate": 0.8286, "abstention_correctness": 1.0,
            "faithfulness": {"faithful_rate": 1.0, "unfaithful_rate": 0.0},
            "latency_seconds": {"p50": 1.86, "p95": 2.19},
            "per_question": [{"id": "q01"}, {"id": "q02"}]}
BASE_MODULE = {"pairs": {"gap": 0.3798}, "determinism": {"max_abs_difference": 0.0}}


def results(levels: dict, top_k: int | None, **prov) -> dict:
    provenance = {"data_kind": "real", "embedding_model": "nomic-embed-text", "index_id": "idx1",
                  "top_k": top_k, "golden": {"questions_for_index": 38}} | prov
    return {"run_id": "r", "seed": 42, "levels": list(levels), "provenance": provenance,
            "problems": [], **copy.deepcopy(levels)}


def write(path: Path, data: dict) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


@pytest.fixture
def cfg_path(tmp_path: Path) -> Path:
    cfg = yaml.safe_load(REAL_CONFIG.read_text(encoding="utf-8"))
    p = tmp_path / "gate.yaml"
    p.write_text(yaml.safe_dump(cfg), encoding="utf-8")
    return p


@pytest.fixture
def baseline(tmp_path: Path) -> list[Path]:
    return [write(tmp_path / "base" / "component.json", results({"component": BASE_COMPONENT}, 5)),
            write(tmp_path / "base" / "e2e" / "results.json", results({"e2e": BASE_E2E}, 5)),
            write(tmp_path / "base" / "module.json", results({"module": BASE_MODULE}, None))]


def candidate(tmp_path: Path, baseline: list[Path], *, component=None, e2e=None, top_k=3, name="cand",
              **prov) -> list[Path]:
    comp = copy.deepcopy(BASE_COMPONENT)
    for path, value in (component or {}).items():
        group, key = path.split(".")
        comp[group][key] = value
    e = copy.deepcopy(BASE_E2E)
    for path, value in (e2e or {}).items():
        node = e
        *parents, last = path.split(".")
        for part in parents:
            node = node[part]
        node[last] = value
    return [write(tmp_path / name / "component.json", results({"component": comp}, top_k, **prov)),
            write(tmp_path / name / "e2e" / "results.json", results({"e2e": e}, top_k, **prov)),
            baseline[2]]                                  # the embedding level is reused


def decide(cfg_path: Path, base: list[Path], cand: list[Path], tmp_path: Path) -> tuple[int, dict]:
    report = tmp_path / "report.json"
    code = gate.run(["--config", str(cfg_path), "--baseline", *map(str, base), "--candidate", *map(str, cand),
                     "--report", str(report)])
    return code, json.loads(report.read_text(encoding="utf-8"))


def by_id(report: dict, rule: str) -> dict:
    return next(c for c in report["checks"] if c["id"] == rule)


# ------------------------------------------------------------------ the decision
def test_a_candidate_that_holds_every_metric_passes(cfg_path, baseline, tmp_path, capsys) -> None:
    code, report = decide(cfg_path, baseline, candidate(tmp_path, baseline), tmp_path)
    assert code == 0 and report["decision"] == "PASS" and report["failed_rules"] == []
    assert report["reused_levels"] == ["module"] and "RELEASE GATE: PASS" in capsys.readouterr().out
    assert all(c["status"] == "PASS" for c in report["checks"])


def test_a_poor_candidate_fails_and_the_report_names_the_rules(cfg_path, baseline, tmp_path) -> None:
    cand = candidate(tmp_path, baseline, top_k=1,
                     component={"clean.recall@5": 0.40, "noisy.recall@5": 0.35, "clean.mrr": 0.40})
    code, report = decide(cfg_path, baseline, cand, tmp_path)
    assert code == 1 and report["decision"] == "FAIL"
    assert {"recall_at_5", "recall_at_5_with_typos", "mrr"} <= set(report["failed_rules"])
    assert "VIOLATED" in by_id(report, "recall_at_5")["reason"]
    assert set(report["violated_rules"]) == {"recall_at_5", "recall_at_5_with_typos", "mrr"}
    assert report["missing_evidence_rules"] == []


@pytest.mark.parametrize("recall, passes", [(0.9229, True), (0.9228, False)])   # baseline 0.9429, max drop 0.02
def test_recall_threshold_boundary(cfg_path, baseline, tmp_path, recall, passes) -> None:
    code, report = decide(cfg_path, baseline, candidate(tmp_path, baseline, component={"clean.recall@5": recall}),
                          tmp_path)
    assert (by_id(report, "recall_at_5")["status"] == "PASS") is passes
    assert code == (0 if passes else 1)


@pytest.mark.parametrize("field, value, rule, passes", [
    ("faithfulness.faithful_rate", 0.90, "faithful_rate", True),
    ("faithfulness.faithful_rate", 0.8999, "faithful_rate", False),
    ("faithfulness.unfaithful_rate", 0.05, "unfaithful_rate", True),
    ("faithfulness.unfaithful_rate", 0.0501, "unfaithful_rate", False),
    ("latency_seconds.p95", 3.5, "latency_p95_seconds", True),
    ("latency_seconds.p95", 3.5001, "latency_p95_seconds", False),
    ("abstention_correctness", 1.0, "abstention_correctness", True),
    ("abstention_correctness", 0.6667, "abstention_correctness", False),     # one wrong answer of 3
    ("grounded_answer_rate", 0.7786, "grounded_answer_rate", True),          # drop of exactly 0.05
    ("grounded_answer_rate", 0.7785, "grounded_answer_rate", False),
])
def test_end_to_end_threshold_boundaries(cfg_path, baseline, tmp_path, field, value, rule, passes) -> None:
    code, report = decide(cfg_path, baseline, candidate(tmp_path, baseline, e2e={field: value}), tmp_path)
    assert (by_id(report, rule)["status"] == "PASS") is passes
    assert code == (0 if passes else 1)


def test_citation_rejections_are_gated_although_citation_validity_cannot_show_them(cfg_path, baseline,
                                                                                   tmp_path) -> None:
    # baseline 5 of 34 = 0.1471; candidate 7 of 34 = 0.2059 -> increase 0.0588 > 0.05
    worse = candidate(tmp_path, baseline, e2e={"outcomes": {"answered": 27, "abstained": 4, "citation_failed": 7}})
    code, report = decide(cfg_path, baseline, worse, tmp_path)
    rejection = by_id(report, "citation_rejection_rate")
    assert code == 1 and rejection["status"] == "FAIL"
    assert rejection["baseline"] == pytest.approx(0.1471) and rejection["candidate"] == pytest.approx(0.2059)


def test_changing_a_threshold_changes_the_outcome_without_touching_the_evidence(cfg_path, baseline,
                                                                                 tmp_path) -> None:
    cand = candidate(tmp_path, baseline, e2e={"latency_seconds.p95": 3.0})
    assert decide(cfg_path, baseline, cand, tmp_path)[0] == 0
    cfg = yaml.safe_load(cfg_path.read_text(encoding="utf-8"))
    next(r for r in cfg["rules"] if r["id"] == "latency_p95_seconds")["value"] = 2.5
    cfg_path.write_text(yaml.safe_dump(cfg), encoding="utf-8")
    code, report = decide(cfg_path, baseline, cand, tmp_path)
    assert code == 1 and report["failed_rules"] == ["latency_p95_seconds"]


# ------------------------------------------------------------------ missing metrics
def test_a_missing_required_metric_fails_and_an_optional_one_is_skipped(cfg_path, baseline, tmp_path) -> None:
    cand = candidate(tmp_path, baseline)
    data = json.loads(cand[1].read_text(encoding="utf-8"))
    del data["e2e"]["faithfulness"]
    write(cand[1], data)
    code, report = decide(cfg_path, baseline, cand, tmp_path)
    assert code == 1 and by_id(report, "faithful_rate")["reason"].startswith("metric missing")

    cfg = yaml.safe_load(cfg_path.read_text(encoding="utf-8"))
    for r in cfg["rules"]:
        if r["id"] in ("faithful_rate", "unfaithful_rate"):
            r["required"] = False
    cfg_path.write_text(yaml.safe_dump(cfg), encoding="utf-8")
    code, report = decide(cfg_path, baseline, cand, tmp_path)
    assert code == 0 and by_id(report, "faithful_rate")["status"] == "SKIPPED"


def test_a_candidate_without_the_end_to_end_level_cannot_pass(cfg_path, baseline, tmp_path) -> None:
    cand = candidate(tmp_path, baseline)
    code, report = decide(cfg_path, baseline, [cand[0], cand[2]], tmp_path)
    assert code == 1 and "latency_p95_seconds" in report["failed_rules"]
    assert report["violated_rules"] == [] and "latency_p95_seconds" in report["missing_evidence_rules"]


# ------------------------------------------------------------------ evidence that cannot be trusted
@pytest.mark.parametrize("override, fragment", [
    ({"index_id": "other"}, "index_id"),
    ({"embedding_model": "mxbai"}, "embedding_model"),
    ({"golden": {"questions_for_index": 39}}, "questions differs"),
    ({"data_kind": "stub"}, "not a real evaluation"),
])
def test_incompatible_or_stub_evidence_is_an_error_not_a_decision(cfg_path, baseline, tmp_path, override,
                                                                  fragment) -> None:
    code, report = decide(cfg_path, baseline, candidate(tmp_path, baseline, **override), tmp_path)
    assert code == 2 and report["decision"] == "ERROR" and fragment in report["errors"][0]
    assert report["checks"] == []


def test_a_different_seed_is_an_error(cfg_path, baseline, tmp_path) -> None:
    cand = candidate(tmp_path, baseline)
    for p in cand[:2]:
        d = json.loads(p.read_text(encoding="utf-8"))
        d["seed"] = 7
        write(p, d)
    code, report = decide(cfg_path, baseline, cand, tmp_path)
    assert code == 2 and "seed" in report["errors"][0]


def test_a_candidate_that_changes_nothing_is_an_error(cfg_path, baseline, tmp_path) -> None:
    code, report = decide(cfg_path, baseline, candidate(tmp_path, baseline, top_k=5), tmp_path)
    assert code == 2 and "changes nothing" in report["errors"][0]


def test_a_failed_run_is_not_evidence(cfg_path, baseline, tmp_path) -> None:
    cand = candidate(tmp_path, baseline, e2e={"generation_failed_ids": ["q01"]})
    assert decide(cfg_path, baseline, cand, tmp_path)[0] == 2
    cand = candidate(tmp_path, baseline, name="c2")
    d = json.loads(cand[0].read_text(encoding="utf-8"))
    d["problems"] = ["Chroma unreachable"]
    write(cand[0], d)
    assert decide(cfg_path, baseline, cand, tmp_path)[0] == 2


def test_different_questions_in_the_end_to_end_runs_are_an_error(cfg_path, baseline, tmp_path) -> None:
    cand = candidate(tmp_path, baseline, e2e={"per_question": [{"id": "q01"}, {"id": "x99"}]})
    code, report = decide(cfg_path, baseline, cand, tmp_path)
    assert code == 2 and "different questions" in report["errors"][0]


def test_missing_unreadable_and_foreign_files_are_errors(cfg_path, baseline, tmp_path) -> None:
    assert decide(cfg_path, baseline, [tmp_path / "nope.json"], tmp_path)[0] == 2
    bad = tmp_path / "bad.json"
    bad.write_text("{not json", encoding="utf-8")
    assert decide(cfg_path, baseline, [bad], tmp_path)[0] == 2
    other = write(tmp_path / "other.json", {"hello": 1})
    assert decide(cfg_path, baseline, [other], tmp_path)[0] == 2


def test_index_identity_and_top_k_fall_back_to_the_traces_beside_the_results(cfg_path, baseline, tmp_path) -> None:
    """Part B's first end-to-end results printed index_id None; the traces still name it."""
    old = results({"e2e": BASE_E2E}, None, index_id=None)
    old["provenance"].pop("top_k")
    path = write(tmp_path / "old" / "results.json", old)
    trace = {"collection": {"index_id": "idx1"}, "pipeline": {"top_k": 5}}
    (path.parent / "e2e-traces.jsonl").write_text(json.dumps(trace) + "\n", encoding="utf-8")
    base = [baseline[0], path, baseline[2]]
    code, report = decide(cfg_path, base, candidate(tmp_path, baseline), tmp_path)
    assert code == 0 and report["baseline"]["settings"]["index_id"] == "idx1"
    assert report["baseline"]["settings"]["top_k"] == 5


# ------------------------------------------------------------------ the configuration
@pytest.mark.parametrize("mutate", [
    lambda c: c.update(version=2),
    lambda c: c.update(surprise=1),
    lambda c: c.update(variable="chunk_size"),
    lambda c: c.update(rules=[]),
    lambda c: c["rules"][0].update(rule="approximately"),
    lambda c: c["rules"][0].update(value=-0.1),
    lambda c: c["rules"][0].update(value="0.02"),
    lambda c: c["rules"][0].update(typo_key=1),
    lambda c: c["rules"][1].update(id=c["rules"][0]["id"]),
])
def test_a_bad_configuration_is_an_error(cfg_path, baseline, tmp_path, mutate) -> None:
    cfg = yaml.safe_load(cfg_path.read_text(encoding="utf-8"))
    mutate(cfg)
    cfg_path.write_text(yaml.safe_dump(cfg), encoding="utf-8")
    assert decide(cfg_path, baseline, candidate(tmp_path, baseline), tmp_path)[0] == 2


def test_the_shipped_configuration_is_valid() -> None:
    cfg = gate.load_config(REAL_CONFIG)
    assert {r["level"] for r in cfg["rules"]} == {"module", "component", "e2e"}
    assert all(r.get("why") for r in cfg["rules"])


# ------------------------------------------------------------------ as a process
def run_process(cfg: Path, base: list[Path], cand: list[Path], report: Path) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(GATE_SCRIPT), "--config", str(cfg), "--baseline", *map(str, base),
                           "--candidate", *map(str, cand), "--report", str(report)],
                          capture_output=True, text=True, timeout=60)


def test_process_exit_codes_are_0_for_pass_1_for_fail_2_for_error(cfg_path, baseline, tmp_path) -> None:
    ok = run_process(cfg_path, baseline, candidate(tmp_path, baseline), tmp_path / "ok.json")
    assert ok.returncode == 0 and "RELEASE GATE: PASS" in ok.stdout
    bad = run_process(cfg_path, baseline, candidate(tmp_path, baseline, name="bad",
                                                    component={"clean.recall@5": 0.1}), tmp_path / "bad.json")
    assert bad.returncode == 1 and "RELEASE GATE: FAIL" in bad.stdout and "recall_at_5" in bad.stdout
    err = run_process(cfg_path, baseline, [tmp_path / "missing.json"], tmp_path / "err.json")
    assert err.returncode == 2 and "RELEASE GATE: ERROR" in err.stdout
    for name, decision in (("ok", "PASS"), ("bad", "FAIL"), ("err", "ERROR")):
        assert json.loads((tmp_path / f"{name}.json").read_text(encoding="utf-8"))["decision"] == decision


def test_a_missing_configuration_file_exits_2(baseline, tmp_path) -> None:
    proc = run_process(tmp_path / "absent.yaml", baseline, candidate(tmp_path, baseline), tmp_path / "r.json")
    assert proc.returncode == 2


def test_an_unwritable_report_never_turns_a_fail_into_a_pass(cfg_path, baseline, tmp_path) -> None:
    blocker = tmp_path / "file"
    blocker.write_text("x", encoding="utf-8")
    code = gate.run(["--config", str(cfg_path), "--baseline", *map(str, baseline), "--candidate",
                     *map(str, candidate(tmp_path, baseline)), "--report", str(blocker / "r.json")])
    assert code != 0


def test_report_records_files_hashes_and_config(cfg_path, baseline, tmp_path) -> None:
    _, report = decide(cfg_path, baseline, candidate(tmp_path, baseline), tmp_path)
    assert report["config"]["sha256"] and len(report["baseline"]["files"][0]["sha256"]) == 64
    assert report["candidate"]["level_sources"]["module"] == report["baseline"]["level_sources"]["module"]
    assert report["gate_version"] == 1 and report["generated_at"]
