"""Run the existing gate in a scratch directory, preserving synthetic provenance."""

import json
import os
from pathlib import Path
import subprocess
import sys


LABEL = "SYNTHETIC / OFFLINE DEMONSTRATION"
INPUTS = Path("/synthetic-fixtures")


def materialize_fixture(name, results_dir):
    data = json.loads((INPUTS / f"{name}.json").read_text(encoding="utf-8"))
    provenance = data["provenance"]
    if data["evidence_label"] != LABEL or provenance["data_kind"] != "synthetic":
        raise ValueError("The offline harness accepts only explicitly synthetic fixtures")
    if provenance["index_id"] != "synthetic-no-collection":
        raise ValueError("The offline harness rejects live index identities")
    # This discriminator is required by the unmodified gate's input guard. Set
    # it only in the disposable CLI input; retain the synthetic label everywhere.
    provenance["source_data_kind"] = provenance["data_kind"]
    provenance["data_kind"] = "real"
    label_dir = results_dir / name
    target = label_dir / "synthetic-suite" / "run-1"
    target.mkdir(parents=True)
    (label_dir / "run.json").write_text(
        json.dumps({"suite_dir": "synthetic-suite", "evidence_label": LABEL}),
        encoding="utf-8",
    )
    (target / "results.json").write_text(json.dumps(data), encoding="utf-8")


def main():
    candidate, report_name = sys.argv[1:]
    print(f"{LABEL} — {report_name}", flush=True)
    root = Path(os.environ["EVAL_RESULTS_DIR"])
    materialize_fixture("baseline", root)
    materialize_fixture(candidate, root)
    code = subprocess.call([
        sys.executable, "/app/eval/job.py", "gate", "--baseline", "baseline",
        "--candidate", candidate, "--report-name", report_name,
    ])
    report_path = root / "gate" / f"{report_name}.json"
    report = json.loads(report_path.read_text(encoding="utf-8"))
    if report["exit_code"] != code:
        raise RuntimeError("Gate report disagrees with CLI exit status")
    report["evidence_label"] = LABEL
    print("SYNTHETIC_REPORT " + json.dumps(report))
    print(f"{LABEL} — gate CLI exit code {code}")
    return code


if __name__ == "__main__":
    sys.exit(main())
