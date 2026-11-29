"""Golden-set coverage of a query log (Assignment 03, Part E2).

For each query, find the most similar golden question (cosine similarity of their embeddings, the
same model and query prefix the API uses), call the query covered when the best score reaches a
threshold, and report the share covered. Exit codes: 0 coverage target met, 1 below the target,
2 invalid or untrustworthy input (bad query file, unreadable golden set, embedding service down).

    python eval/coverage.py validate                         # query file only, no embeddings
    python eval/coverage.py calibrate                        # check the threshold on labelled pairs
    python eval/coverage.py score --index B --out-dir eval/results/part-e/coverage-B
    python eval/coverage.py table                            # the human review table

`score` needs Ollama (embeddings only; no generation, no index). Interpretation of the assignment's
"85 percent" and the threshold method: docs/COVERAGE-DRIFT.md.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
from collections import defaultdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Callable

import httpx
import yaml  # type: ignore[import-untyped]

sys.path.insert(0, str(Path(__file__).resolve().parent))

from suite import REPO, golden  # noqa: E402
from suite.module_level import cosine, embed_raw  # noqa: E402

CONFIG = REPO / "eval" / "coverage-config.yaml"
QUERIES = REPO / "eval" / "queries" / "live-queries.jsonl"
PAIRS = REPO / "eval" / "embedding_pairs.yaml"
CACHE_PAIRS = REPO / "eval" / "cache_pairs.yaml"
OK, BELOW, INVALID = 0, 1, 2
INTENDED = {"covered", "uncovered"}
BASES = {"covered-by-golden", "in-corpus-not-in-golden", "outside-corpus"}
REVIEW_STATES = {"pending", "approved", "edited", "rejected"}
REQUIRED = ("id", "query", "intended", "topic", "area", "basis", "origin", "observed", "review")


class CoverageError(Exception):
    """Input that cannot be trusted: exit code 2."""


# ------------------------------------------------------------------ configuration and inputs
def load_config(path: Path = CONFIG) -> dict[str, Any]:
    try:
        cfg = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as exc:
        raise CoverageError(f"cannot read {path}: {exc}") from exc
    if not isinstance(cfg, dict) or cfg.get("version") != 1:
        raise CoverageError("the coverage configuration must be a mapping with version: 1")
    unknown = set(cfg) - {"version", "model", "similarity_threshold", "borderline_floor", "coverage_target",
                          "min_queries", "intended_covered_range", "min_intended_uncovered", "top_n",
                          "calibration"}
    if unknown:
        raise CoverageError(f"unknown configuration keys: {sorted(unknown)}")
    for key in ("similarity_threshold", "borderline_floor", "coverage_target"):
        v = cfg.get(key)
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not 0 < v <= 1:
            raise CoverageError(f"{key} must be a number in (0, 1]")
    if cfg["borderline_floor"] >= cfg["similarity_threshold"]:
        raise CoverageError("borderline_floor must be below similarity_threshold")
    if not isinstance(cfg.get("model"), str) or not isinstance(cfg.get("top_n"), int) or cfg["top_n"] < 1:
        raise CoverageError("model must be a string and top_n a positive integer")
    return cfg


def normalise(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", text.lower()).strip()


def load_queries(path: Path = QUERIES) -> list[dict[str, Any]]:
    try:
        rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    except (OSError, ValueError) as exc:
        raise CoverageError(f"cannot read the query file {path}: {exc}") from exc
    return rows


def validate_queries(rows: list[dict[str, Any]], cfg: dict[str, Any],
                     golden_rows: list[dict[str, Any]] | None = None, require_reviewed: bool = False) -> list[str]:
    """Return what is wrong with the query set (empty = usable)."""
    problems, seen = [], set()
    for r in rows:
        rid = r.get("id", "?")
        for f in REQUIRED:
            if f not in r:
                problems.append(f"{rid}: missing field {f!r}")
        if rid in seen:
            problems.append(f"{rid}: duplicate id")
        seen.add(rid)
        if not str(r.get("query") or "").strip():
            problems.append(f"{rid}: empty query")
        if r.get("intended") not in INTENDED:
            problems.append(f"{rid}: intended must be covered or uncovered")
        if r.get("basis") not in BASES:
            problems.append(f"{rid}: basis must be one of {sorted(BASES)}")
        if r.get("intended") == "covered" and r.get("basis") != "covered-by-golden":
            problems.append(f"{rid}: a covered query must have basis covered-by-golden")
        if r.get("intended") == "uncovered" and r.get("basis") == "covered-by-golden":
            problems.append(f"{rid}: an uncovered query cannot be covered-by-golden")
        if not isinstance(r.get("observed"), bool):
            problems.append(f"{rid}: observed must be true or false")
        status = (r.get("review") or {}).get("status")
        if status not in REVIEW_STATES:
            problems.append(f"{rid}: review.status must be one of {sorted(REVIEW_STATES)}")
        if require_reviewed and status not in {"approved", "edited"}:
            problems.append(f"{rid}: not approved by a person (review.status {status!r})")
        if status in {"approved", "edited"} and not ((r.get("review") or {}).get("reviewer")
                                                      and (r.get("review") or {}).get("date")):
            problems.append(f"{rid}: reviewed without a reviewer and date")
    live = [r for r in rows if (r.get("review") or {}).get("status") != "rejected"]
    covered = sum(1 for r in live if r.get("intended") == "covered")
    uncovered = sum(1 for r in live if r.get("intended") == "uncovered")
    lo, hi = cfg["intended_covered_range"]
    if len(live) < cfg["min_queries"]:
        problems.append(f"{len(live)} queries; at least {cfg['min_queries']} are needed")
    if not lo <= covered <= hi:
        problems.append(f"{covered} intended-covered queries; expected between {lo} and {hi}")
    if uncovered < cfg["min_intended_uncovered"]:
        problems.append(f"{uncovered} intended-uncovered queries; at least {cfg['min_intended_uncovered']} needed")
    if golden_rows is not None:
        questions = {normalise(g["question"]): g["id"] for g in golden_rows}
        for r in rows:
            copied = questions.get(normalise(str(r.get("query") or "")))
            if copied:
                problems.append(f"{r.get('id')}: identical to golden question {copied}")
    return problems


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


# ------------------------------------------------------------------ the measurement
def classify(score: float, threshold: float, floor: float) -> str:
    """covered at or above the threshold; borderline (reported, not counted) from the floor up to it."""
    if score >= threshold:
        return "covered"
    return "borderline" if score >= floor else "uncovered"


def nearest(query_vecs: list[list[float]], golden_vecs: list[list[float]], golden_rows: list[dict],
            top_n: int) -> list[list[dict[str, Any]]]:
    out = []
    for qv in query_vecs:
        scored = sorted(((cosine(qv, gv), g) for gv, g in zip(golden_vecs, golden_rows, strict=True)),
                        key=lambda x: (-x[0], x[1]["id"]))
        out.append([{"id": g["id"], "question": g["question"], "score": round(s, 4)} for s, g in scored[:top_n]])
    return out


def measure(queries: list[dict], golden_rows: list[dict], embed: Callable[[list[str]], list[list[float]]],
            cfg: dict[str, Any]) -> dict[str, Any]:
    """Pure measurement: the per-query results and the summary, no I/O except the embedder."""
    live = [q for q in queries if (q.get("review") or {}).get("status") != "rejected"]
    vectors = embed([q["query"] for q in live] + [g["question"] for g in golden_rows])
    qv, gv = vectors[:len(live)], vectors[len(live):]
    matches = nearest(qv, gv, golden_rows, cfg["top_n"])
    threshold, floor = cfg["similarity_threshold"], cfg["borderline_floor"]
    rows = []
    for q, top in zip(live, matches, strict=True):
        best = top[0]["score"] if top else 0.0
        status = classify(best, threshold, floor)
        rows.append({"id": q["id"], "query": q["query"], "intended": q["intended"], "topic": q["topic"],
                     "area": q["area"], "basis": q["basis"], "observed": q["observed"],
                     "top_matches": top, "best_score": best, "status": status,
                     "agrees_with_intent": (status == "covered") == (q["intended"] == "covered")})
    n = len(rows)
    covered = [r for r in rows if r["status"] == "covered"]
    gaps = [r for r in rows if r["status"] != "covered"]
    topics: dict[str, list[str]] = defaultdict(list)
    for r in gaps:
        topics[r["topic"]].append(r["id"])
    coverage = round(len(covered) / n, 4) if n else 0.0
    return {
        "summary": {"queries": n, "covered": len(covered),
                    "borderline": sum(1 for r in rows if r["status"] == "borderline"),
                    "uncovered": sum(1 for r in rows if r["status"] == "uncovered"),
                    "coverage": coverage, "coverage_target": cfg["coverage_target"],
                    "target_met": coverage >= cfg["coverage_target"],
                    "similarity_threshold": threshold, "borderline_floor": floor,
                    "intended_covered_found_covered": sum(1 for r in rows if r["intended"] == "covered"
                                                          and r["status"] == "covered"),
                    "intended_uncovered_found_covered": sum(1 for r in rows if r["intended"] == "uncovered"
                                                            and r["status"] == "covered"),
                    "disagreeing_with_intent": [r["id"] for r in rows if not r["agrees_with_intent"]]},
        "uncovered_by_topic": {t: ids for t, ids in sorted(topics.items())},
        "queries": rows}


def model_digest(model: str, ollama_url: str) -> str | None:
    try:
        tags = httpx.get(f"{ollama_url.rstrip('/')}/api/tags", timeout=10).json().get("models", [])
    except (httpx.HTTPError, ValueError):
        return None
    for m in tags:
        if m.get("name") in (model, f"{model}:latest"):
            return m.get("digest")
    return None


def git_commit() -> str | None:
    try:
        return subprocess.run(["git", "rev-parse", "HEAD"], cwd=REPO, capture_output=True, text=True,
                              timeout=10).stdout.strip() or None
    except Exception:  # noqa: BLE001
        return None


def make_embedder(cfg: dict[str, Any], ollama_url: str) -> Callable[[list[str]], list[list[float]]]:
    from app.embeddings import query_prefix

    prefix = query_prefix(cfg["model"])

    def embed(texts: list[str]) -> list[list[float]]:
        try:
            out: list[list[float]] = []
            for i in range(0, len(texts), 16):
                out += embed_raw([prefix + t for t in texts[i:i + 16]], cfg["model"], ollama_url)
            return out
        except (httpx.HTTPError, RuntimeError, KeyError, ValueError) as exc:
            raise CoverageError(f"the embedding service at {ollama_url} failed: {type(exc).__name__}: {exc}") from exc

    return embed


# ------------------------------------------------------------------ reports
def render_markdown(report: dict[str, Any]) -> str:
    s, m = report["summary"], report["metadata"]
    lines = [f"# Query coverage: {m['run_id']}", "",
             f"- Golden questions used: {m['golden']['questions']} (index {m['golden']['index']}), "
             f"queries: {s['queries']}",
             f"- Model `{m['model']}` (digest {str(m['model_digest'])[:12]}), query prefix on both sides, cosine similarity",
             f"- Covered = best similarity >= **{s['similarity_threshold']}**; borderline "
             f"[{s['borderline_floor']}, {s['similarity_threshold']}) is reported but not counted as covered",
             f"- **Coverage {s['coverage']:.1%}** ({s['covered']} of {s['queries']}); target {s['coverage_target']:.0%}: "
             f"**{'MET' if s['target_met'] else 'NOT MET'}**",
             f"- Borderline {s['borderline']}, uncovered {s['uncovered']}; queries whose measured status differs "
             f"from the intended one: {', '.join(s['disagreeing_with_intent']) or 'none'}", "",
             "| Query | Intended | Best | Status | Nearest golden question (top 3) |", "| --- | --- | --- | --- | --- |"]
    for r in report["queries"]:
        near = "; ".join(f"{t['id']} {t['score']:.3f}" for t in r["top_matches"])
        lines.append(f"| {r['id']} {r['query']} | {r['intended']} | {r['best_score']:.3f} | {r['status']} | {near} |")
    lines += ["", "## Not covered, by declared topic", ""]
    for topic, ids in report["uncovered_by_topic"].items():
        lines.append(f"- **{topic}**: {', '.join(ids)}")
    return "\n".join(lines) + "\n"


def review_table(rows: list[dict[str, Any]]) -> str:
    lines = ["# Live-query candidates for review", "",
             "Origin of every row: drafted by an AI assistant as a candidate, **not observed user traffic**. "
             "Edit, replace or approve each one; record the decision in `eval/queries/live-queries.jsonl` "
             "(`review.status` approved / edited / rejected, with your name and the date).", "",
             "| id | Query | Intended | Area | Declared topic | Basis | Based on / supported by | Decision (approve / edit / replace) |",
             "| --- | --- | --- | --- | --- | --- | --- | --- |"]
    for r in rows:
        lines.append(f"| {r['id']} | {r['query']} | {r['intended']} | {r['area']} | {r['topic']} | {r['basis']} | "
                     f"{r.get('based_on') or r.get('supported_by') or ''} | |")
    return "\n".join(lines) + "\n"


# ------------------------------------------------------------------ commands
def cmd_validate(args: argparse.Namespace) -> int:
    cfg = load_config(args.config)
    rows = load_queries(args.queries)
    problems = validate_queries(rows, cfg, golden.load(), args.require_reviewed)
    live = [r for r in rows if (r.get("review") or {}).get("status") != "rejected"]
    print(f"{len(live)} queries ({sum(1 for r in live if r['intended'] == 'covered')} intended covered, "
          f"{sum(1 for r in live if r['intended'] == 'uncovered')} intended uncovered); "
          f"reviewed by a person: {sum(1 for r in live if r['review']['status'] in ('approved', 'edited'))}")
    for p in problems:
        print(f"PROBLEM: {p}", file=sys.stderr)
    return OK if not problems else INVALID


def cmd_score(args: argparse.Namespace, embed: Callable[[list[str]], list[list[float]]] | None = None) -> int:
    cfg = load_config(args.config)
    rows = load_queries(args.queries)
    golden_rows = golden.for_index(golden.load(args.golden), args.index)
    problems = validate_queries(rows, cfg, None, args.require_reviewed)
    if not golden_rows:
        problems.append(f"no golden questions apply to index {args.index}")
    if problems:
        raise CoverageError("; ".join(problems))
    embed = embed or make_embedder(cfg, args.ollama_url)
    result = measure(rows, golden_rows, embed, cfg)
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    report = {"metadata": {
        "run_id": f"coverage-{args.index.lower()}-{stamp}", "generated_at": datetime.now(UTC).isoformat(),
        "git_commit": git_commit(), "model": cfg["model"], "model_digest": model_digest(cfg["model"], args.ollama_url),
        "query_prefix": "search_query: (both sides)", "ollama_url": args.ollama_url,
        "config": {"path": str(args.config.relative_to(REPO) if args.config.is_relative_to(REPO) else args.config),
                   "sha256": sha256(args.config), "values": cfg},
        "queries": {"path": str(args.queries.relative_to(REPO) if args.queries.is_relative_to(REPO) else args.queries),
                    "sha256": sha256(args.queries), "count": result["summary"]["queries"],
                    "reviewed_by_a_person": sum(1 for q in rows if (q.get("review") or {}).get("status")
                                                in ("approved", "edited")),
                    "observed": sum(1 for q in rows if q.get("observed"))},
        "golden": {"path": str(args.golden.relative_to(REPO) if args.golden.is_relative_to(REPO) else args.golden),
                   "sha256": sha256(args.golden), "index": args.index, "questions": len(golden_rows),
                   "ids": [g["id"] for g in golden_rows]}},
        **result}
    text = render_markdown(report)
    print(text)
    if args.out_dir:
        args.out_dir.mkdir(parents=True, exist_ok=True)
        (args.out_dir / "coverage.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
        (args.out_dir / "coverage.md").write_text(text, encoding="utf-8")
        print(f"report: {args.out_dir}")
    return OK if result["summary"]["target_met"] else BELOW


def cmd_calibrate(args: argparse.Namespace, embed: Callable[[list[str]], list[list[float]]] | None = None) -> int:
    """Where do labelled paraphrase, different-topic and near-miss question pairs fall, and does the
    configured threshold sit between them? Uses the Part B pairs; it never sees the query file."""
    cfg = load_config(args.config)
    embed = embed or make_embedder(cfg, args.ollama_url)
    pairs = yaml.safe_load(PAIRS.read_text(encoding="utf-8"))
    cache = yaml.safe_load(CACHE_PAIRS.read_text(encoding="utf-8"))["pairs"]

    def sims(items: list[dict], a: str, b: str) -> list[float]:
        v = embed([t for p in items for t in (p[a], p[b])])
        return [cosine(v[2 * i], v[2 * i + 1]) for i in range(len(items))]

    para, unrel = sims(pairs["paraphrase"], "a", "b"), sims(pairs["unrelated"], "a", "b")
    near_items = [p for p in cache if p["kind"] == "near_miss" and not p["same_answer"]]
    near = sims(near_items, "cached", "probe")
    t, floor = cfg["similarity_threshold"], cfg["borderline_floor"]
    out = {"model": cfg["model"], "threshold": t, "borderline_floor": floor,
           "paraphrase_pairs": {"n": len(para), "min": round(min(para), 4), "max": round(max(para), 4),
                                "below_threshold": sum(1 for s in para if s < t)},
           "unrelated_pairs": {"n": len(unrel), "min": round(min(unrel), 4), "max": round(max(unrel), 4),
                               "at_or_above_threshold": sum(1 for s in unrel if s >= t)},
           "near_miss_pairs": {"n": len(near), "min": round(min(near), 4), "max": round(max(near), 4),
                               "at_or_above_threshold": sum(1 for s in near if s >= t),
                               "note": "same topic, different answer (a number, direction or negation): "
                                       "no cosine threshold separates these from paraphrases"},
           "sources": {"paraphrase_unrelated": "eval/embedding_pairs.yaml (10 paraphrase pairs from Assignment 02, "
                                               "the rest AI-drafted and unreviewed)",
                       "near_miss": "eval/cache_pairs.yaml (Assignment 02)"}}
    out["threshold_between_groups"] = out["unrelated_pairs"]["max"] < t <= out["paraphrase_pairs"]["min"]
    out["margins"] = {"above_highest_unrelated": round(t - out["unrelated_pairs"]["max"], 4),
                      "below_lowest_paraphrase": round(out["paraphrase_pairs"]["min"] - t, 4)}
    print(json.dumps(out, indent=2))
    if args.out_dir:
        args.out_dir.mkdir(parents=True, exist_ok=True)
        (args.out_dir / "calibration.json").write_text(json.dumps(out, indent=2), encoding="utf-8")
    return OK if out["threshold_between_groups"] else BELOW


def cmd_table(args: argparse.Namespace) -> int:
    rows = load_queries(args.queries)
    text = review_table(rows)
    if args.out:
        args.out.write_text(text, encoding="utf-8")
        print(f"wrote {args.out}")
    else:
        print(text)
    return OK


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="command", required=True)
    for name in ("validate", "score", "calibrate", "table"):
        p = sub.add_parser(name)
        p.add_argument("--config", type=Path, default=CONFIG)
        p.add_argument("--queries", type=Path, default=QUERIES)
        if name in ("score", "calibrate"):
            p.add_argument("--ollama-url", default="http://127.0.0.1:11434")
            p.add_argument("--out-dir", type=Path, default=None)
        if name in ("validate", "score"):
            p.add_argument("--require-reviewed", action="store_true",
                           help="refuse queries that no person has approved or edited")
        if name == "score":
            p.add_argument("--index", choices=("A", "B"), required=True,
                           help="which golden questions apply: A (Batch A) or B (Batch A + B)")
            p.add_argument("--golden", type=Path, default=golden.GOLDEN)
        if name == "table":
            p.add_argument("--out", type=Path, default=None)
    return ap


def main(argv: list[str] | None = None, embed: Callable[[list[str]], list[list[float]]] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.command == "validate":
            return cmd_validate(args)
        if args.command == "score":
            return cmd_score(args, embed)
        if args.command == "calibrate":
            return cmd_calibrate(args, embed)
        return cmd_table(args)
    except CoverageError as exc:
        print(f"INVALID: {exc}", file=sys.stderr)
        return INVALID
    except Exception as exc:  # noqa: BLE001 - never let an unexpected failure look like success
        print(f"INVALID: unexpected {type(exc).__name__}: {exc}", file=sys.stderr)
        return INVALID


if __name__ == "__main__":
    sys.exit(main())
