"""Evaluator Job entrypoint: layout, setup errors, exit-code propagation, the frozen golden population and the
ConfigMap handoff. The suite itself is replaced by a stand-in; no network, no model, no index."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest
import yaml
from httpx import Request, Response

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import job  # noqa: E402
import run_suite  # noqa: E402
from suite import golden  # noqa: E402

REPO = Path(__file__).resolve().parents[2]
FROZEN = REPO / "eval" / "results" / "part-e" / "e3-drift" / "golden-pre-e4.jsonl"
COMPONENT = {"clean": {"recall@3": 0.9429, "recall@5": 0.9429, "mrr": 0.8143, "ndcg@5": 0.8479},
             "noisy": {"recall@3": 0.8857, "recall@5": 0.9429, "mrr": 0.7938, "ndcg@5": 0.8315}}
E2E = {"errors": 0, "generation_failed_ids": [], "cached_answers": [], "outcomes": {"answered": 29, "citation_failed": 5},
       "grounded_answer_rate": 0.83, "abstention_correctness": 1.0,
       "faithfulness": {"faithful_rate": 1.0, "unfaithful_rate": 0.0}, "latency_seconds": {"p95": 2.2},
       "per_question": [{"id": "q01"}]}
MODULE = {"pairs": {"gap": 0.38}, "determinism": {"max_abs_difference": 0.0}}


@pytest.fixture
def env(tmp_path, monkeypatch):
    settings = {"EVAL_RESULTS_DIR": str(tmp_path / "results"), "EVAL_API_URL": "http://api-candidate",
                "EVAL_TRACE_DIR": str(tmp_path / "traces"), "EVAL_GOLDEN": str(FROZEN),
                "EVAL_GATE_CONFIG_DIR": str(tmp_path / "gate"), "CHROMA_COLLECTION": "rahbar-a3-candidate"}
    for key, value in settings.items():
        monkeypatch.setenv(key, value)
    (tmp_path / "gate").mkdir()
    config = (REPO / "eval" / "release-gate.yaml").read_text(encoding="utf-8")
    (tmp_path / "gate" / "release-gate.yaml").write_text(config, encoding="utf-8")
    return tmp_path


def fake_suite(monkeypatch, code=0, **overrides):
    seen = {}

    def main(argv):
        seen["argv"] = argv
        results_dir = Path(argv[argv.index("--results-dir") + 1])
        top_k = int(argv[argv.index("--top-k") + 1])
        run = results_dir / "suite-20261130T000000Z-B-seed42" / "run-1"
        run.mkdir(parents=True)
        res = {"run_id": "r", "seed": 42, "levels": ["module", "component", "e2e"], "problems": [],
               "provenance": {"data_kind": "real", "embedding_model": "nomic-embed-text", "index_id": "idx",
                              "top_k": top_k, "golden": {"questions_for_index": 38}},
               "module": MODULE, "component": COMPONENT, "e2e": E2E, **overrides}
        (run / "results.json").write_text(json.dumps(res), encoding="utf-8")
        return code

    monkeypatch.setattr(run_suite, "main", main)
    return seen


# ------------------------------------------------------------------ run
def test_run_passes_the_job_environment_to_the_suite_and_writes_a_manifest(env, monkeypatch) -> None:
    seen = fake_suite(monkeypatch)
    assert job.main(["run", "--label", "cand-k4", "--top-k", "4"]) == 0
    argv = seen["argv"]
    assert argv[argv.index("--top-k") + 1] == "4" and argv[argv.index("--index") + 1] == "B"
    assert argv[argv.index("--api") + 1] == "http://api-candidate" and "--trace-dir" in argv
    assert argv[argv.index("--min-request-interval") + 1] == "31"
    assert argv[argv.index("--golden") + 1] == str(FROZEN)
    manifest = json.loads((env / "results" / "cand-k4" / "run.json").read_text(encoding="utf-8"))
    assert manifest["exit_code"] == 0 and manifest["top_k"] == 4 and manifest["seed"] == 42
    assert manifest["suite_dir"].startswith("suite-") and manifest["chroma_collection"] == "rahbar-a3-candidate"
    assert manifest["golden"]["sha256"].startswith("3714e5fd")


def test_the_suite_exit_code_is_the_job_exit_code_and_is_recorded(env, monkeypatch) -> None:
    fake_suite(monkeypatch, code=1)
    assert job.main(["run", "--label", "x", "--top-k", "4"]) == 1
    assert json.loads((env / "results" / "x" / "run.json").read_text(encoding="utf-8"))["exit_code"] == 1


def test_a_label_is_used_once_so_results_are_never_overwritten(env, monkeypatch) -> None:
    fake_suite(monkeypatch)
    assert job.main(["run", "--label", "a", "--top-k", "5"]) == 0
    assert job.main(["run", "--label", "a", "--top-k", "5"]) == 2


@pytest.mark.parametrize("missing", ["EVAL_API_URL", "EVAL_TRACE_DIR"])
def test_e2e_without_the_api_or_its_trace_volume_is_a_setup_error(env, monkeypatch, missing) -> None:
    monkeypatch.delenv(missing)
    seen = fake_suite(monkeypatch)
    assert job.main(["run", "--label", "a", "--top-k", "5"]) == 2 and "argv" not in seen


def test_component_only_needs_no_api_and_bad_labels_or_golden_are_refused(env, monkeypatch) -> None:
    monkeypatch.delenv("EVAL_API_URL")
    monkeypatch.delenv("EVAL_TRACE_DIR")
    fake_suite(monkeypatch)
    assert job.main(["run", "--label", "c", "--top-k", "4", "--levels", "module,component"]) == 0
    assert job.main(["run", "--label", "../escape", "--top-k", "4"]) == 2
    assert job.main(["run", "--label", "gate", "--top-k", "4"]) == 2
    monkeypatch.setenv("EVAL_GOLDEN", str(env / "nope.jsonl"))
    assert job.main(["run", "--label", "d", "--top-k", "4", "--levels", "component"]) == 2


def test_hosted_comparison_admits_only_two_frozen_runs_with_matching_api_settings(env, monkeypatch) -> None:
    monkeypatch.setenv("EVAL_HOSTED_INDEX_ID", "idx")
    monkeypatch.setenv("EMBED_MODEL", "nomic-embed-text")
    observed = {"single_attempt": True, "top_k": 5, "seed": 42, "temperature": 0,
                "cache": "none", "collection": "rahbar-a3-candidate", "index_id": "idx",
                "embed_model": "nomic-embed-text"}

    def fake_ready(url, *, timeout):
        return Response(200, json={"evaluation": observed}, request=Request("GET", url))

    monkeypatch.setattr(job.httpx, "get", fake_ready)
    reference = ["run", "--label", "hosted-idx-k5", "--top-k", "5"]
    candidate = ["run", "--label", "hosted-idx-k4", "--top-k", "4"]
    seen = fake_suite(monkeypatch)
    assert job.main(candidate) == 2
    assert job.main([*reference, "--label", "another-label"]) == 2
    monkeypatch.setenv("EVAL_MIN_REQUEST_INTERVAL", "30")
    assert job.main(reference) == 2
    monkeypatch.setenv("EVAL_MIN_REQUEST_INTERVAL", "31")
    assert "argv" not in seen
    assert job.main(reference) == 0
    assert job.main(reference) == 2
    seen = fake_suite(monkeypatch)
    assert job.main(candidate) == 2
    assert "argv" not in seen
    observed.update(top_k=4)
    assert job.main(candidate) == 0
    assert job.main(candidate) == 2


# ------------------------------------------------------------------ gate
def two_runs(monkeypatch, candidate_overrides=None, candidate_k=4):
    fake_suite(monkeypatch)
    assert job.main(["run", "--label", "baseline", "--top-k", "5"]) == 0
    fake_suite(monkeypatch, **(candidate_overrides or {}))
    assert job.main(["run", "--label", "cand", "--top-k", str(candidate_k)]) == 0


def decision(env, name):
    return json.loads((env / "results" / "gate" / f"{name}.json").read_text(encoding="utf-8"))


def test_gate_pass_fail_and_error_are_saved_and_propagated(env, monkeypatch) -> None:
    two_runs(monkeypatch)
    assert job.main(["gate", "--baseline", "baseline", "--candidate", "cand"]) == 0
    assert decision(env, "baseline-vs-cand")["decision"] == "PASS"

    worse = {"component": {**COMPONENT, "clean": {**COMPONENT["clean"], "recall@5": 0.40}}}
    fake_suite(monkeypatch, **worse)
    assert job.main(["run", "--label", "bad", "--top-k", "1"]) == 0
    assert job.main(["gate", "--baseline", "baseline", "--candidate", "bad"]) == 1
    assert "recall_at_5" in decision(env, "baseline-vs-bad")["violated_rules"]

    assert job.main(["gate", "--baseline", "baseline", "--candidate", "never-run"]) == 2
    assert decision(env, "baseline-vs-never-run")["decision"] == "ERROR"


def test_a_threshold_edit_in_the_mounted_config_changes_the_outcome(env, monkeypatch) -> None:
    two_runs(monkeypatch)
    assert job.main(["gate", "--baseline", "baseline", "--candidate", "cand"]) == 0
    cfg_file = env / "gate" / "release-gate.yaml"
    cfg = yaml.safe_load(cfg_file.read_text(encoding="utf-8"))
    next(r for r in cfg["rules"] if r["id"] == "latency_p95_seconds")["value"] = 1.0
    cfg_file.write_text(yaml.safe_dump(cfg), encoding="utf-8")
    assert job.main(["gate", "--baseline", "baseline", "--candidate", "cand", "--report-name", "after-edit"]) == 1
    assert decision(env, "after-edit")["failed_rules"] == ["latency_p95_seconds"]


def test_a_gate_report_is_not_overwritten_and_a_missing_config_is_an_error(env, monkeypatch) -> None:
    two_runs(monkeypatch)
    assert job.main(["gate", "--baseline", "baseline", "--candidate", "cand"]) == 0
    assert job.main(["gate", "--baseline", "baseline", "--candidate", "cand"]) == 2     # the same name again
    (env / "gate" / "release-gate.yaml").unlink()
    assert job.main(["gate", "--baseline", "baseline", "--candidate", "cand", "--report-name", "n2"]) == 2


def test_a_run_whose_suite_reported_problems_cannot_pass_the_gate(env, monkeypatch) -> None:
    two_runs(monkeypatch, candidate_overrides={"problems": ["the API traces report top_k [5], not 4"]})
    assert job.main(["gate", "--baseline", "baseline", "--candidate", "cand"]) == 2


def test_different_index_identity_between_baseline_and_candidate_is_an_error(env, monkeypatch) -> None:
    """A separate collection has its own index_id: the gate refuses to compare it with another build."""
    fake_suite(monkeypatch)
    assert job.main(["run", "--label", "baseline", "--top-k", "5"]) == 0
    other = {"data_kind": "real", "embedding_model": "nomic-embed-text", "index_id": "other-collection",
             "top_k": 4, "golden": {"questions_for_index": 38}}
    fake_suite(monkeypatch, provenance=other)
    assert job.main(["run", "--label", "cand", "--top-k", "4"]) == 0
    assert job.main(["gate", "--baseline", "baseline", "--candidate", "cand"]) == 2
    assert "index_id" in decision(env, "baseline-vs-cand")["errors"][0]


# ------------------------------------------------------------------ frozen golden and the ConfigMap
def test_the_frozen_golden_file_gives_the_38_question_population_of_the_part_b_and_c_evidence() -> None:
    assert job.sha256_text(FROZEN).startswith("3714e5fd445f1810")
    ids = [r["id"] for r in golden.for_index(golden.load(FROZEN), "B")]
    assert len(ids) == 38
    for evidence in ("eval/results/part-b/suite-20261129T083328Z-B-seed42/run-1/results.json",
                     "eval/results/part-c/b4-topk4/suite-20261129T102309Z-B-seed42/run-1/results.json"):
        saved = json.loads((REPO / evidence).read_text(encoding="utf-8"))["e2e"]["per_question"]
        assert [q["id"] for q in saved] == ids
    current = [r["id"] for r in golden.for_index(golden.load(REPO / "eval" / "golden.jsonl"), "B")]
    assert len(current) == 48 and set(ids) < set(current)               # the expanded set only adds questions


def test_the_configmap_equals_the_gate_configuration_and_is_regenerable() -> None:
    manifest = yaml.safe_load((REPO / "eval" / "handoff" / "a3-release-gate.configmap.yaml").read_text(encoding="utf-8"))
    source = (REPO / "eval" / "release-gate.yaml").read_text(encoding="utf-8").replace("\r\n", "\n")
    assert manifest["kind"] == "ConfigMap" and manifest["metadata"]["name"] == "a3-release-gate"
    assert manifest["data"]["release-gate.yaml"].replace("\r\n", "\n") == source
    assert yaml.safe_load(job.render_configmap())["data"]["release-gate.yaml"].replace("\r\n", "\n") == source


def test_the_image_files_name_a_non_root_user_and_an_allow_list() -> None:
    dockerfile = (REPO / "eval" / "Dockerfile").read_text(encoding="utf-8")
    assert "USER 10001" in dockerfile and "ENTRYPOINT" in dockerfile and "golden-pre-e4.jsonl" in dockerfile
    for line in dockerfile.splitlines():
        if line.startswith("COPY eval/") and not line.startswith("COPY eval/*.py"):
            for part in line.split()[1:-1]:
                assert list(REPO.glob(part)), part
    allow = (REPO / "eval" / "Dockerfile.dockerignore").read_text(encoding="utf-8").splitlines()
    assert "*" in allow and "!eval/results/part-e/e3-drift/golden-pre-e4.jsonl" in allow
    assert not [a for a in allow if a.startswith("!") and "results" in a and "golden-pre-e4" not in a]
