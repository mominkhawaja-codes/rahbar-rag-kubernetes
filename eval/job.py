"""Kubernetes Job entrypoint for the evaluator image (Assignment 03, F2 and F3).

    python eval/job.py run  --label baseline  --top-k 5 [--levels module,component,e2e]
    python eval/job.py run  --label cand-k4   --top-k 4
    python eval/job.py gate --baseline baseline --candidate cand-k4 [--report-name NAME]
    python eval/job.py configmap > eval/handoff/a3-release-gate.configmap.yaml

`run` is `eval/run_suite.py` with the Job's environment filled in; `gate` is `eval/release_gate.py` over two
labelled runs. Nothing here decides anything: the suite and the gate do, and their exit code is this process's
exit code, so the Job fails when the gate fails.

Results layout under EVAL_RESULTS_DIR (the results volume), one folder per label, never overwritten:

    <results>/<label>/run.json                              what was run, with which settings, and its exit code
    <results>/<label>/suite-<UTC>-B-seed42/run-1/...        results.json, summary.md, e2e-responses.jsonl, ...
    <results>/gate/<baseline>-vs-<candidate>.json           the gate decision (PASS, FAIL or ERROR), always written

Environment (all optional unless stated): EVAL_RESULTS_DIR (default /data/results), EVAL_API_URL (required for
e2e), EVAL_TRACE_DIR (required for e2e: the API's TRACE_DIR as mounted in the evaluator), EVAL_GOLDEN (default
the frozen 38-question file in the image), CHROMA_HOST, CHROMA_PORT, CHROMA_COLLECTION, EMBED_MODEL, OLLAMA_URL,
EVAL_MIN_REQUEST_INTERVAL (default 31 seconds, the Groq free tier), EVAL_GATE_CONFIG_DIR (default
/etc/rahbar/release-gate; the file release-gate.yaml in it is the gate configuration).

Exit codes: run: 0 ok, 1 the suite reported a problem, 2 the Job was set up wrongly. gate: 0 PASS, 1 FAIL,
2 ERROR (untrustworthy evidence or configuration).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parent))

import release_gate  # noqa: E402
import run_suite  # noqa: E402

SETUP = 2
LABEL = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,62}$")
DEFAULT_GOLDEN = Path(__file__).resolve().parent / "golden" / "golden-pre-e4.jsonl"
FROZEN_B_SHA256 = "3714e5fd445f1810da5582c56f7ecbfcda7c4075734ff147687094be5871339b"
CONFIG_NAME = "release-gate.yaml"


def results_root() -> Path:
    return Path(os.environ.get("EVAL_RESULTS_DIR") or "/data/results")


def fail_setup(message: str) -> int:
    print(f"SETUP ERROR: {message}", file=sys.stderr)
    return SETUP


def golden_path() -> Path:
    return Path(os.environ.get("EVAL_GOLDEN") or DEFAULT_GOLDEN)


def sha256_text(path: Path) -> str:
    """SHA-256 of a text file with line endings normalised, so a Windows checkout (CRLF) and the image (LF) agree."""
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def suite_results(label_dir: Path) -> Path | None:
    """The results.json of the single run that `run` wrote under a label, from its manifest."""
    try:
        manifest = json.loads((label_dir / "run.json").read_text(encoding="utf-8"))
        return label_dir / manifest["suite_dir"] / "run-1" / "results.json"
    except (OSError, ValueError, KeyError):
        return None


def hosted_preflight(args: argparse.Namespace, root: Path, golden_sha: str, interval: str,
                     index_id: str, api: str) -> str | None:
    """Limit this comparison to one run per k on the frozen 38-question population."""
    label_prefix = f"hosted-{index_id}-k"
    if (args.index != "B" or args.seed != 42 or args.top_k not in (5, 4)
            or args.label != f"{label_prefix}{args.top_k}" or golden_sha != FROZEN_B_SHA256):
        return "hosted comparison requires the frozen Batch B dataset, seed 42, and its reserved k5/k4 labels"
    try:
        if not float(interval) >= 31:
            return "hosted comparison requires a request interval of at least 31 seconds"
        if args.top_k == 4:
            reference = root / f"{label_prefix}5"
            manifest = json.loads((reference / "run.json").read_text(encoding="utf-8"))
            results = suite_results(reference)
            if manifest["exit_code"] != 0 or results is None or not results.is_file():
                return "hosted candidate requires completed reference evidence"
    except (OSError, ValueError, KeyError):
        return "invalid pacing or missing reference evidence"

    expected = {
        "single_attempt": True, "top_k": args.top_k, "temperature": 0, "seed": 42, "cache": "none",
        "collection": os.environ.get("CHROMA_COLLECTION"), "index_id": index_id,
        "embed_model": os.environ.get("EMBED_MODEL"),
    }
    try:
        readiness = httpx.get(f"{api.rstrip('/')}/readyz", timeout=10).raise_for_status().json()
    except (httpx.HTTPError, ValueError) as exc:
        return f"evaluation API readiness check failed: {type(exc).__name__}"
    if not isinstance(readiness, dict) or readiness.get("evaluation") != expected:
        return "evaluation API settings differ from the Job (check top_k, single-attempt mode and index)"
    return None


def cmd_run(args: argparse.Namespace) -> int:
    if not LABEL.match(args.label) or args.label == "gate":
        return fail_setup("--label must be letters, digits, dot, dash or underscore (at most 63 characters); "
                          "'gate' is reserved for the gate reports")
    levels = [x.strip() for x in args.levels.split(",") if x.strip()]
    root, golden = results_root(), golden_path()
    label_dir = root / args.label
    if label_dir.exists():
        return fail_setup(f"{label_dir} already exists: a label is used once, so results are never overwritten")
    if not golden.exists():
        return fail_setup(f"golden file {golden} not found (set EVAL_GOLDEN)")
    golden_sha = sha256_text(golden)
    min_interval = os.environ.get("EVAL_MIN_REQUEST_INTERVAL") or "31"
    suite_args = ["--index", args.index, "--levels", ",".join(levels), "--seed", str(args.seed),
                  "--top-k", str(args.top_k), "--golden", str(golden), "--results-dir", str(label_dir),
                  "--min-request-interval", min_interval]
    if "e2e" in levels:
        trace_dir = os.environ.get("EVAL_TRACE_DIR")
        api = os.environ.get("EVAL_API_URL")
        if not api or not trace_dir:
            return fail_setup("the e2e level needs EVAL_API_URL and EVAL_TRACE_DIR (the API's trace volume, mounted "
                              "here): without traces there is no faithfulness, top_k or index check")
        hosted_index_id = os.environ.get("EVAL_HOSTED_INDEX_ID")
        if hosted_index_id:
            problem = hosted_preflight(args, root, golden_sha, min_interval, hosted_index_id, api)
            if problem:
                return fail_setup(problem)
        suite_args += ["--api", api, "--trace-dir", trace_dir]
    if {"module", "component"} & set(levels):
        suite_args += ["--chroma-host", os.environ.get("CHROMA_HOST", "chroma"),
                       "--chroma-port", os.environ.get("CHROMA_PORT", "8000")]
    try:
        label_dir.mkdir(parents=True)
    except FileExistsError:
        return fail_setup(f"{label_dir} already exists: refusing to repeat the run")
    try:
        code = run_suite.main(suite_args)
    except SystemExit as exc:                       # argparse rejecting a flag value
        code = SETUP if exc.code not in (0, None) else 0
    suite_dir = next(iter(sorted(label_dir.glob("suite-*"))), None) if label_dir.exists() else None
    manifest: dict[str, Any] = {
        "label": args.label, "exit_code": code, "finished": datetime.now(UTC).isoformat(),
        "suite_dir": suite_dir.name if suite_dir else None, "index": args.index, "levels": levels,
        "seed": args.seed, "top_k": args.top_k, "min_request_interval": min_interval,
        "api": os.environ.get("EVAL_API_URL"), "trace_dir": os.environ.get("EVAL_TRACE_DIR"),
        "chroma_collection": os.environ.get("CHROMA_COLLECTION"), "embed_model": os.environ.get("EMBED_MODEL"),
        "golden": {"path": str(golden), "sha256": golden_sha}}
    (label_dir / "run.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(f"run manifest: {label_dir / 'run.json'} (exit code {code})")
    return code


def cmd_gate(args: argparse.Namespace) -> int:
    root = results_root()
    config = Path(os.environ.get("EVAL_GATE_CONFIG_DIR") or "/etc/rahbar/release-gate") / CONFIG_NAME
    name = args.report_name or f"{args.baseline}-vs-{args.candidate}"
    if not LABEL.match(name):
        return fail_setup("--report-name must be letters, digits, dot, dash or underscore")
    report = root / "gate" / f"{name}.json"
    if report.exists():
        return fail_setup(f"{report} already exists: give a new --report-name (for example after a threshold edit)")
    paths = {}
    for side, label in (("baseline", args.baseline), ("candidate", args.candidate)):
        paths[side] = suite_results(root / label) or root / label / "missing" / "results.json"
    # an unreadable or incomplete side is not guessed at: the gate turns it into an ERROR decision and report
    return release_gate.run(["--config", str(config), "--baseline", str(paths["baseline"]),
                             "--candidate", str(paths["candidate"]), "--report", str(report)])


CONFIGMAP_HEADER = """# ConfigMap for the Part C release gate (Assignment 03, F2). Generated from eval/release-gate.yaml by
#   python eval/job.py configmap > eval/handoff/a3-release-gate.configmap.yaml
# and checked against that file by eval/tests/test_job.py. For the F2 demonstration edit the value in the cluster
# (kubectl edit configmap a3-release-gate -n rahbar-a3) and run a new gate Job. Mounted read-only at
# /etc/rahbar/release-gate; the evaluator reads release-gate.yaml from there.
apiVersion: v1
kind: ConfigMap
metadata:
  name: a3-release-gate
  namespace: rahbar-a3
data:
  release-gate.yaml: |
"""


def render_configmap(source: Path | None = None) -> str:
    text = (source or Path(__file__).resolve().parent / CONFIG_NAME).read_text(encoding="utf-8")
    return CONFIGMAP_HEADER + "".join(("    " + line if line.strip() else line) for line in text.splitlines(True))


def cmd_configmap(args: argparse.Namespace) -> int:
    sys.stdout.write(render_configmap())
    return 0


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="command", required=True)
    run = sub.add_parser("run", help="run the Part B suite at one top_k and label the results")
    run.add_argument("--label", required=True)
    run.add_argument("--top-k", type=int, required=True)
    run.add_argument("--levels", default="module,component,e2e")
    run.add_argument("--index", choices=("A", "B"), default="B")
    run.add_argument("--seed", type=int, default=42)
    gate = sub.add_parser("gate", help="apply the release gate to two labelled runs")
    gate.add_argument("--baseline", required=True)
    gate.add_argument("--candidate", required=True)
    gate.add_argument("--report-name", default="")
    sub.add_parser("configmap", help="print the a3-release-gate ConfigMap built from eval/release-gate.yaml")
    return ap


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return {"run": cmd_run, "gate": cmd_gate, "configmap": cmd_configmap}[args.command](args)


if __name__ == "__main__":
    sys.exit(main())
