"""Release gate (Assignment 03, C2): compare a candidate's Part B results with the baseline's.

    python eval/release_gate.py --config eval/release-gate.yaml \\
        --baseline <results.json> [<results.json> ...] --candidate <results.json> [...] \\
        [--report gate-report.json]

Each side is one or more `results.json` files written by eval/run_suite.py; each level (module,
component, e2e) is taken from the first file that has it. A level may be reused on both sides when
the change cannot affect it (the same file given to both): the report says so.

Exit codes (what a Kubernetes Job or CI step sees):
    0  PASS   every rule holds
    1  FAIL   at least one rule is violated or a required metric is missing
    2  ERROR  the evidence or the configuration cannot be trusted (unreadable, stub data, a
              failed run, different seed / index / embedding model / question set, nothing changed)
Anything that is not a clean PASS is non-zero, and a report is written in every case it can be.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import yaml  # type: ignore[import-untyped]

PASS, FAIL, ERROR = 0, 1, 2
LEVELS = ("module", "component", "e2e")
RULES = {"max_drop", "max_increase", "min", "max"}
NEEDS_BASELINE = {"max_drop", "max_increase"}
EPS = 1e-9


class GateError(Exception):
    """Evidence or configuration that cannot be trusted: exit code 2."""


# ------------------------------------------------------------------ configuration
def load_config(path: Path) -> dict[str, Any]:
    try:
        text = path.read_text(encoding="utf-8")
        cfg = json.loads(text) if path.suffix == ".json" else yaml.safe_load(text)
    except (OSError, ValueError, yaml.YAMLError) as exc:
        raise GateError(f"cannot read the gate configuration {path}: {exc}") from exc
    if not isinstance(cfg, dict) or cfg.get("version") != 1:
        raise GateError("the gate configuration must be a mapping with version: 1")
    unknown = set(cfg) - {"version", "variable", "require_variable_changed", "rules"}
    if unknown:
        raise GateError(f"unknown configuration keys: {sorted(unknown)}")
    if cfg.get("variable") != "top_k":
        raise GateError("variable must be top_k (the only controlled variable this gate understands)")
    rules = cfg.get("rules")
    if not isinstance(rules, list) or not rules:
        raise GateError("the configuration has no rules")
    seen: set[str] = set()
    for r in rules:
        if not isinstance(r, dict):
            raise GateError(f"a rule must be a mapping: {r!r}")
        extra = set(r) - {"id", "level", "metric", "rule", "value", "required", "why"}
        rid = r.get("id")
        if extra or not rid or rid in seen:
            raise GateError(f"rule {rid!r}: unknown keys {sorted(extra)} or missing/duplicate id")
        seen.add(rid)
        if r.get("level") not in LEVELS or r.get("rule") not in RULES or not r.get("metric"):
            raise GateError(f"rule {rid}: needs level {LEVELS}, rule {sorted(RULES)} and a metric")
        value = r.get("value")
        if isinstance(value, bool) or not isinstance(value, (int, float)) or value < 0:
            raise GateError(f"rule {rid}: value must be a non-negative number")
        if "required" in r and not isinstance(r["required"], bool):
            raise GateError(f"rule {rid}: required must be true or false")
    return cfg


# ------------------------------------------------------------------ evidence
def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _trace_facts(results_path: Path) -> dict[str, Any]:
    """Index identity and top_k as the API recorded them, from the e2e-traces.jsonl beside the results."""
    traces = results_path.parent / "e2e-traces.jsonl"
    index_ids, top_ks = set(), set()
    if traces.exists():
        for line in traces.read_text(encoding="utf-8").splitlines():
            if line.strip():
                t = json.loads(line)
                index_ids.add((t.get("collection") or {}).get("index_id"))
                top_ks.add((t.get("pipeline") or {}).get("top_k"))
    index_ids.discard(None)
    top_ks.discard(None)
    return {"index_id": index_ids.pop() if len(index_ids) == 1 else None,
            "top_k": top_ks.pop() if len(top_ks) == 1 else None}


def citation_rejection_rate(e2e: dict[str, Any]) -> float | None:
    """citation_failed / (answered + citation_failed): how often a drafted answer was thrown away
    by the citation check. Citation validity cannot show this (rejected answers carry no citations)."""
    outcomes = e2e.get("outcomes")
    if not isinstance(outcomes, dict):
        return None
    failed = outcomes.get("citation_failed", 0)
    attempted = outcomes.get("answered", 0) + failed
    return round(failed / attempted, 4) if attempted else None


def load_side(name: str, paths: list[Path]) -> dict[str, Any]:
    """Merge one side's results files: {level: data}, plus the settings the files declare."""
    if not paths:
        raise GateError(f"no {name} results given")
    levels: dict[str, dict[str, Any]] = {}
    sources: dict[str, str] = {}
    files = []
    settings: dict[str, set] = {"seed": set(), "embedding_model": set(), "index_id": set(), "top_k": set(),
                                "questions": set()}
    for path in paths:
        try:
            results = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise GateError(f"{name}: cannot read {path}: {exc}") from exc
        if not isinstance(results, dict) or "provenance" not in results or "levels" not in results:
            raise GateError(f"{name}: {path} is not a results.json written by run_suite.py")
        prov = results["provenance"]
        if prov.get("data_kind") != "real":
            raise GateError(f"{name}: {path} holds {prov.get('data_kind')!r} data, not a real evaluation")
        if results.get("problems"):
            raise GateError(f"{name}: {path} reports problems: {results['problems']}")
        e2e = results.get("e2e")
        if isinstance(e2e, dict) and (e2e.get("errors") or e2e.get("generation_failed_ids")
                                      or e2e.get("cached_answers")):
            raise GateError(f"{name}: {path} has failed, generation-failed or cached e2e answers")
        facts = _trace_facts(path) if "e2e" in results["levels"] else {}
        found = [lv for lv in LEVELS if lv in results["levels"] and isinstance(results.get(lv), dict)]
        if not found:
            raise GateError(f"{name}: {path} contains no module, component or e2e results")
        supplied = []
        for lv in found:
            if lv in levels:
                continue
            data = dict(results[lv])
            if lv == "e2e":
                data["citation_rejection_rate"] = citation_rejection_rate(data)
            levels[lv] = data
            sources[lv] = str(path)
            supplied.append(lv)
        if not supplied:
            files.append({"path": str(path), "sha256": _sha256(path), "levels": [], "run_id": results.get("run_id")})
            continue                       # nothing was taken from this file: its settings do not count
        found = supplied
        settings["seed"].add(results.get("seed"))
        settings["embedding_model"].add(prov.get("embedding_model"))
        settings["index_id"].add(prov.get("index_id") or facts.get("index_id"))
        if found != ["module"]:            # the embedding level depends on neither the questions nor top_k
            settings["questions"].add((prov.get("golden") or {}).get("questions_for_index"))
            top_k = prov.get("top_k") if prov.get("top_k") is not None else facts.get("top_k")
            settings["top_k"].add(top_k)
        files.append({"path": str(path), "sha256": _sha256(path), "levels": found, "run_id": results.get("run_id")})
    merged: dict[str, Any] = {}
    for key, values in settings.items():
        values.discard(None)
        if len(values) > 1:
            raise GateError(f"{name}: its files disagree on {key}: {sorted(map(str, values))}")
        merged[key] = next(iter(values)) if values else None
    return {"levels": levels, "sources": sources, "files": files, "settings": merged}


def check_compatible(cfg: dict[str, Any], base: dict[str, Any], cand: dict[str, Any]) -> list[str]:
    """Return the differences that make a comparison meaningless (empty = comparable)."""
    problems = []
    for key in ("seed", "embedding_model", "index_id", "questions"):
        b, c = base["settings"][key], cand["settings"][key]
        if b is None or c is None:
            problems.append(f"{key} is not recorded in the evidence ({'baseline' if b is None else 'candidate'})")
        elif b != c:
            problems.append(f"{key} differs: baseline {b!r}, candidate {c!r}")
    b_k, c_k = base["settings"]["top_k"], cand["settings"]["top_k"]
    if b_k is None or c_k is None:
        problems.append("top_k is not recorded in the evidence")
    elif cfg.get("require_variable_changed", True) and b_k == c_k:
        problems.append(f"top_k is {b_k} on both sides: the candidate changes nothing")
    for lv in ("component", "e2e"):
        if lv in base["levels"] and lv in cand["levels"] and lv == "e2e":
            b_ids = [q.get("id") for q in base["levels"][lv].get("per_question", [])]
            c_ids = [q.get("id") for q in cand["levels"][lv].get("per_question", [])]
            if b_ids != c_ids:
                problems.append("the end-to-end runs answered different questions")
    return problems


# ------------------------------------------------------------------ rules
def metric(data: dict[str, Any] | None, path: str) -> float | None:
    node: Any = data
    for part in path.split("."):
        if not isinstance(node, dict) or part not in node:
            return None
        node = node[part]
    return float(node) if isinstance(node, (int, float)) and not isinstance(node, bool) else None


def apply_rule(rule: dict[str, Any], base: float | None, cand: float | None) -> dict[str, Any]:
    kind, value = rule["rule"], float(rule["value"])
    out: dict[str, Any] = {"id": rule["id"], "level": rule["level"], "metric": rule["metric"], "rule": kind,
                           "threshold": value, "baseline": base, "candidate": cand, "why": rule.get("why", "")}
    required = rule.get("required", True)
    if cand is None or (kind in NEEDS_BASELINE and base is None):
        missing = "candidate" if cand is None else "baseline"
        out.update(status="FAIL" if required else "SKIPPED", passed=not required, kind="missing",
                   reason=f"metric missing in the {missing} evidence" + ("" if required else " (rule not required)"))
        return out
    if kind == "max_drop":
        limit, ok = base - value, cand >= base - value - EPS          # type: ignore[operator]
        reason = f"candidate {cand:g} must be at least {limit:.4f} (baseline {base:g} minus {value:g})"
    elif kind == "max_increase":
        limit, ok = base + value, cand <= base + value + EPS          # type: ignore[operator]
        reason = f"candidate {cand:g} must be at most {limit:.4f} (baseline {base:g} plus {value:g})"
    elif kind == "min":
        limit, ok = value, cand >= value - EPS
        reason = f"candidate {cand:g} must be at least {value:g}"
    else:
        limit, ok = value, cand <= value + EPS
        reason = f"candidate {cand:g} must be at most {value:g}"
    out.update(limit=round(limit, 6), status="PASS" if ok else "FAIL", passed=ok,
               kind=None if ok else "violated",
               reason=reason if ok else "VIOLATED: " + reason)
    return out


def evaluate(cfg: dict[str, Any], base: dict[str, Any], cand: dict[str, Any]) -> dict[str, Any]:
    problems = check_compatible(cfg, base, cand)
    if problems:
        raise GateError("the evidence is not comparable: " + "; ".join(problems))
    checks = [apply_rule(r, metric(base["levels"].get(r["level"]), r["metric"]),
                         metric(cand["levels"].get(r["level"]), r["metric"])) for r in cfg["rules"]]
    reused = [lv for lv in LEVELS if base["sources"].get(lv) and base["sources"].get(lv) == cand["sources"].get(lv)]
    # a level taken from the same file on both sides is reused: the change cannot move it
    return {"checks": checks, "reused_levels": reused}


# ------------------------------------------------------------------ output
def render(report: dict[str, Any]) -> str:
    lines = [f"RELEASE GATE: {report['decision']}   (exit {report['exit_code']})", ""]
    if report.get("errors"):
        lines += [f"ERROR: {e}" for e in report["errors"]]
        return "\n".join(lines)
    b, c = report["baseline"]["settings"], report["candidate"]["settings"]
    lines += [f"variable: top_k  baseline {b['top_k']}  ->  candidate {c['top_k']}",
              f"same: seed {b['seed']}, embedding model {b['embedding_model']}, index {b['index_id']}, "
              f"{b['questions']} questions", ""]
    lines.append(f"{'rule':<26}{'level':<11}{'baseline':>10}{'candidate':>11}  {'need':<10}result")
    for ch in report["checks"]:
        need = {"max_drop": ">=", "max_increase": "<=", "min": ">=", "max": "<="}[ch["rule"]]
        limit = ch.get("limit")
        lines.append(f"{ch['id']:<26}{ch['level']:<11}{_fmt(ch['baseline']):>10}{_fmt(ch['candidate']):>11}  "
                     f"{need + ' ' + _fmt(limit) if limit is not None else '':<10}{ch['status']}")
    if report["reused_levels"]:
        lines += ["", f"reused on both sides (unaffected by the change): {', '.join(report['reused_levels'])}"]
    failed = [ch for ch in report["checks"] if ch["status"] == "FAIL"]
    if failed:
        lines += ["", f"{len(report['violated_rules'])} rule(s) violated, "
                      f"{len(report['missing_evidence_rules'])} not evaluable (metric missing). Reasons:"]
        lines += [f"- {ch['id']}: {ch['reason']}" for ch in failed]
    return "\n".join(lines)


def _fmt(v: Any) -> str:
    return "-" if v is None else f"{v:g}"


def build_report(decision: str, code: int, cfg_path: Path, cfg: dict[str, Any] | None,
                 base: dict[str, Any] | None, cand: dict[str, Any] | None,
                 result: dict[str, Any] | None, errors: list[str]) -> dict[str, Any]:
    def side(s: dict[str, Any] | None) -> dict[str, Any] | None:
        return None if s is None else {"files": s["files"], "level_sources": s["sources"], "settings": s["settings"]}

    return {"gate": "release-gate", "gate_version": 1, "decision": decision, "exit_code": code,
            "generated_at": datetime.now(UTC).isoformat(),
            "config": {"path": str(cfg_path), "sha256": _sha256(cfg_path) if cfg_path.exists() else None,
                       "rules": cfg["rules"] if cfg else None},
            "baseline": side(base), "candidate": side(cand),
            "checks": (result or {}).get("checks", []), "reused_levels": (result or {}).get("reused_levels", []),
            "errors": errors,
            "failed_rules": [c["id"] for c in (result or {}).get("checks", []) if c["status"] == "FAIL"],
            # a rule the candidate broke, against a rule that could not be evaluated for lack of evidence
            "violated_rules": [c["id"] for c in (result or {}).get("checks", []) if c.get("kind") == "violated"],
            "missing_evidence_rules": [c["id"] for c in (result or {}).get("checks", [])
                                       if c.get("kind") == "missing" and c["status"] == "FAIL"]}


def run(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--config", type=Path, required=True)
    ap.add_argument("--baseline", type=Path, nargs="+", required=True)
    ap.add_argument("--candidate", type=Path, nargs="+", required=True)
    ap.add_argument("--report", type=Path, default=None, help="where to write the JSON report")
    args = ap.parse_args(argv)
    cfg = base = cand = result = None
    errors: list[str] = []
    try:
        cfg = load_config(args.config)
        base = load_side("baseline", args.baseline)
        cand = load_side("candidate", args.candidate)
        result = evaluate(cfg, base, cand)
        failed = any(c["status"] == "FAIL" for c in result["checks"])
        decision, code = ("FAIL", FAIL) if failed else ("PASS", PASS)
    except GateError as exc:
        decision, code, errors = "ERROR", ERROR, [str(exc)]
    except Exception as exc:  # noqa: BLE001 - never let an unexpected problem look like a pass
        decision, code, errors = "ERROR", ERROR, [f"unexpected {type(exc).__name__}: {exc}"]
    report = build_report(decision, code, args.config, cfg, base, cand, result, errors)
    print(render(report))
    if args.report:
        try:
            args.report.parent.mkdir(parents=True, exist_ok=True)
            args.report.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
            print(f"\nreport: {args.report}")
        except OSError as exc:
            print(f"cannot write the report: {exc}", file=sys.stderr)
            return ERROR if code == PASS else code
    return code


if __name__ == "__main__":
    sys.exit(run())
