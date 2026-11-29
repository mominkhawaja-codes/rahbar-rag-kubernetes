"""Part B: one command for the three-level offline evaluation (Assignment 03).

    python eval/run_suite.py --index B --levels module,component,e2e --seed 42 --repeat 2

Levels (any subset): `module` (B2, needs Ollama and Chroma), `component` (B3, needs Ollama and
Chroma, no LLM), `e2e` (B4, needs the running API; for faithfulness also its TRACE_DIR).
Endpoints come from flags or the environment, so the same command runs on a laptop and in the
Kubernetes evaluation Job:

    CHROMA_HOST, CHROMA_PORT, CHROMA_COLLECTION, EMBED_MODEL, OLLAMA_URL,
    EVAL_API_URL, EVAL_TRACE_DIR, EVAL_RESULTS_DIR

Each invocation writes eval/results/part-b/suite-<UTC time>-<index>-seed<seed>/ (or under
EVAL_RESULTS_DIR): one run-N/ folder per repeat with results.json, summary.md and the
per-question files, plus comparison.json/.md when --repeat is 2 or more.

Exit codes: 0 ran correctly; 1 the evaluation could not run correctly (a dependency was
unreachable, a request failed, an answer came from the cache, the golden file is invalid);
2 bad arguments. A golden set whose human requirements are still pending is reported, not an
error, unless --require-golden is given.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))

from suite import REPO, e2e_level, golden  # noqa: E402
from suite.report import comparison_table, compare, write_run  # noqa: E402

LEVELS = ("module", "component", "e2e")


def env(name: str, default: str) -> str:
    return os.environ.get(name) or default


def parse(argv: list[str] | None = None) -> argparse.Namespace:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--index", choices=("A", "B"), required=True,
                    help="which golden questions apply: A (Batch A) or B (Batch A + B)")
    ap.add_argument("--levels", default="module,component",
                    help=f"comma-separated subset of {','.join(LEVELS)}")
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--repeat", type=int, default=1, help="run N times with the same seed and compare")
    ap.add_argument("--golden", type=Path, default=golden.GOLDEN)
    ap.add_argument("--require-golden", action="store_true",
                    help="fail if any golden-set requirement is still pending")
    ap.add_argument("--chroma-host", default=env("CHROMA_HOST", "localhost"))
    ap.add_argument("--chroma-port", type=int, default=int(env("CHROMA_PORT", "8000")))
    ap.add_argument("--collection", default=env("CHROMA_COLLECTION", "rahbar"))
    ap.add_argument("--embed-model", default=env("EMBED_MODEL", "nomic-embed-text"))
    ap.add_argument("--ollama-url", default=env("OLLAMA_URL", "http://127.0.0.1:11434"))
    ap.add_argument("--api", default=env("EVAL_API_URL", "http://127.0.0.1:8000"))
    ap.add_argument("--trace-dir", type=Path,
                    default=Path(os.environ["EVAL_TRACE_DIR"]) if os.environ.get("EVAL_TRACE_DIR") else None,
                    help="the API's TRACE_DIR; needed for faithfulness and per-stage latency")
    ap.add_argument("--results-dir", type=Path,
                    default=Path(env("EVAL_RESULTS_DIR", str(REPO / "eval" / "results" / "part-b"))))
    ap.add_argument("--only", default="",
                    help="comma-separated golden ids to run (e.g. h01 for a one-question smoke test)")
    ap.add_argument("--top-k", type=int, default=None,
                    help="the pipeline's TOP_K under test (Part C). Component level retrieves exactly this "
                         "many passages (default 10, the Part B setting); end to end it must equal the "
                         "API's TOP_K, which the traces are checked against")
    ap.add_argument("--noise-rate", type=float, default=0.15)
    ap.add_argument("--sample-size", type=int, default=64, help="B2 chunks timed")
    ap.add_argument("--timeout", type=float, default=150.0)
    ap.add_argument("--min-request-interval", type=float, default=0.0,
                    help="seconds between e2e requests (31 for the Groq free tier)")
    args = ap.parse_args(argv)
    args.levels = [x.strip() for x in args.levels.split(",") if x.strip()]
    if not args.levels or set(args.levels) - set(LEVELS):
        ap.error(f"--levels must be a subset of {LEVELS}")
    if args.top_k is not None and args.top_k < 1:
        ap.error("--top-k must be at least 1")
    if args.repeat < 1:
        ap.error("--repeat must be at least 1")
    return args


def git_commit() -> str | None:
    baked = os.environ.get("GIT_COMMIT")           # set in the evaluator image, which has no .git
    if baked and baked != "unknown":
        return baked
    try:
        return subprocess.run(["git", "rev-parse", "HEAD"], cwd=REPO, capture_output=True,
                              text=True, timeout=10).stdout.strip() or None
    except Exception:  # noqa: BLE001 - not a git checkout (e.g. inside an image)
        return None


def retriever_for(args: argparse.Namespace) -> Any:
    from app.config import Settings
    from app.retrieval.chroma import ChromaRetriever

    return ChromaRetriever(Settings(retriever="chroma", chroma_host=args.chroma_host,
                                    chroma_port=args.chroma_port, collection=args.collection,
                                    embed_model=args.embed_model, ollama_url=args.ollama_url))


def observed_top_k(traces: Any) -> list[int]:
    """The top_k the API says it used, and that the retrieval trace really holds that many (or fewer
    only when the index has fewer chunks): one value means every request used the same setting."""
    seen = set()
    for t in traces:
        k = (t.get("pipeline") or {}).get("top_k")
        if isinstance(k, int):
            seen.add(k)
    return sorted(seen)


def index_conflict(measured_index_id: str | None, traces: list[dict]) -> str | None:
    """A problem text when the API's traces name a different index from the Chroma collection measured at the
    component or module level (the two levels must look at the same collection); None when they agree or
    either side is unknown."""
    recorded = trace_index_identity(traces)
    if measured_index_id and recorded and recorded["index_id"] != measured_index_id:
        return (f"the API answered from index {recorded['index_id']} but the Chroma collection measured at the "
                f"component level is {measured_index_id}: they must be the same collection")
    return None


def trace_index_identity(traces: list[dict]) -> dict[str, Any] | None:
    """The index the API reported in its traces, if every trace names the same one."""
    seen = {(c.get("index_id"), c.get("chunks"), c.get("built_at"))
            for c in (t.get("collection") or {} for t in traces)}
    if len(seen) != 1:
        return None
    index_id, chunks, built_at = seen.pop()
    return {"index_id": index_id, "chunks": chunks, "built_at": built_at} if index_id else None


def run_once(args: argparse.Namespace, rows: list[dict], run_id: str, run_dir: Path) -> tuple[dict, bool]:
    questions = golden.for_index(rows, args.index)
    if args.only:
        wanted = [x.strip() for x in args.only.split(",") if x.strip()]
        unknown = [x for x in wanted if x not in {q["id"] for q in questions}]
        if unknown:
            return {"run_id": run_id, "index": args.index, "seed": args.seed, "levels": args.levels,
                    "problems": [f"--only: no such question for index {args.index}: {unknown}"]}, False
        questions = [q for q in questions if q["id"] in wanted]
    problems: list[str] = []
    results: dict[str, Any] = {"run_id": run_id, "index": args.index, "seed": args.seed,
                               "levels": args.levels, "started": datetime.now(UTC).isoformat()}
    extra: dict[str, list[dict]] = {}
    retriever: Any = None
    if {"module", "component"} & set(args.levels):
        retriever = retriever_for(args)
        try:
            collection = retriever.collection(refresh=True)
            meta = dict(collection.metadata or {})
            index_id, count = retriever.index_id(), collection.count()
        except Exception as exc:  # noqa: BLE001
            problems.append(f"Chroma {args.chroma_host}:{args.chroma_port}/{args.collection} unreachable: {exc}")
            return {**results, "problems": problems}, False
    else:
        meta, index_id, count, collection = {}, None, None, None

    if "module" in args.levels:
        from suite import module_level
        try:
            results["module"] = module_level.run(collection, args.embed_model, args.ollama_url,
                                                 args.seed, sample_size=args.sample_size)
        except Exception as exc:  # noqa: BLE001
            problems.append(f"module level failed: {type(exc).__name__}: {exc}")
    if "component" in args.levels:
        from suite import component_level
        try:
            comp = component_level.run(retriever, questions, args.seed, noise_rate=args.noise_rate,
                                       k=args.top_k or 10)
            extra["component-per-question.jsonl"] = comp.pop("per_question")
            results["component"] = comp
        except Exception as exc:  # noqa: BLE001
            problems.append(f"component level failed: {type(exc).__name__}: {exc}")
    if "e2e" in args.levels:
        rows_e2e = e2e_level.ask_all(args.api, questions, run_id, args.timeout, args.min_request_interval)
        traces = None
        if args.trace_dir:
            time.sleep(1)                       # the API appends the last trace after replying
            traces = e2e_level.load_traces(args.trace_dir, run_id)
        e2e = e2e_level.score(rows_e2e, traces)
        extra["e2e-responses.jsonl"] = rows_e2e
        if traces:
            extra["e2e-traces.jsonl"] = list(traces.values())
        e2e["per_question"] = [{k: r[k] for k in ("id", "request_id", "answerable", "seconds", "error",
                                                  "grounded", "citation_validity", "expected_found",
                                                  "faithfulness", "response")} for r in rows_e2e]
        e2e["_traces"] = list((traces or {}).values())      # removed again before saving
        results["e2e"] = e2e
        if e2e["errors"]:
            problems.append(f"{e2e['errors']} e2e request(s) failed: {e2e['error_ids']}")
        if e2e["generation_failed_ids"]:
            reasons = sorted({g.get("error") or g.get("reason") or "?" for t in (traces or {}).values()
                              for g in t.get("guardrails", []) if g.get("rail") == "generation_fallback"})
            problems.append(f"{len(e2e['generation_failed_ids'])} answer(s) failed in generation "
                            f"({', '.join(reasons) or 'see the API log'}): {e2e['generation_failed_ids']}")
        if len(rows_e2e) < len(questions):
            problems.append(f"stopped early after {len(rows_e2e)} of {len(questions)} questions")
        if e2e["cached_answers"]:
            problems.append(f"answers came from the cache ({e2e['cached_answers']}): run the API "
                            "with CACHE_BACKEND=none")
        observed = observed_top_k((traces or {}).values())
        e2e["top_k_observed"] = observed
        e2e["passages_retrieved_per_request"] = sorted(
            {len((t.get("retrieval") or {}).get("results") or []) for t in (traces or {}).values()})
        conflict = index_conflict(index_id if collection is not None else None, list((traces or {}).values()))
        if conflict:
            problems.append(conflict)
        if args.top_k is not None and traces and observed != [args.top_k]:
            problems.append(f"the API's traces report top_k {observed}, not the requested {args.top_k}: "
                            "start the API with TOP_K set to the value under test")
        if args.trace_dir and e2e["traces_found"] < len(rows_e2e):
            problems.append(f"only {e2e['traces_found']} of {len(rows_e2e)} traces found in {args.trace_dir}")

    index_source = "chroma" if collection is not None else None
    if collection is None and "e2e" in args.levels:
        recorded = trace_index_identity((results.get("e2e") or {}).get("_traces") or [])
        if recorded:
            index_id, count, meta = recorded["index_id"], recorded["chunks"], {"built_at": recorded["built_at"]}
            index_source = "api traces"
    results.get("e2e", {}).pop("_traces", None)
    providers = (results.get("e2e") or {}).get("providers", [])
    stub = any(p in ("stub", "fixed", "scripted") for p in providers)
    results["provenance"] = {
        "data_kind": "stub" if stub else "real",
        "data_kind_reason": (f"generation by {providers}" if "e2e" in args.levels else
                             "embeddings from Ollama and retrieval from Chroma; no generation"),
        "embedding_model": args.embed_model, "ollama_url": args.ollama_url,
        "chroma": f"{args.chroma_host}:{args.chroma_port}", "collection": args.collection,
        "index_id": index_id, "chunks": count, "built_at": meta.get("built_at"),
        "index_identity_from": index_source,
        "top_k": args.top_k if args.top_k is not None else (10 if "component" in args.levels else None),
        "top_k_set_by": "--top-k" if args.top_k is not None else "default",
        "api": args.api if "e2e" in args.levels else None,
        "git_commit": git_commit(),
        "golden": {"file": str(args.golden.relative_to(REPO) if args.golden.is_relative_to(REPO) else args.golden),
                   "questions_for_index": len(questions),
                   "origin": {str(k): sum(1 for q in questions if q.get("origin") == k)
                              for k in ("human", "synthetic", None)},
                   "synthetic_reviewed": sum(1 for q in questions if q.get("origin") == "synthetic"
                                             and (q.get("review") or {}).get("status") in golden.REVIEWED)},
    }
    results["finished"] = datetime.now(UTC).isoformat()
    results["problems"] = problems
    write_run(run_dir, results, extra)
    return results, not problems


def main(argv: list[str] | None = None) -> int:
    args = parse(argv)
    try:
        rows = golden.load(args.golden)
    except (OSError, ValueError) as exc:
        print(f"cannot read the golden set: {exc}", file=sys.stderr)
        return 1
    text, golden_ok = golden.report(rows)
    print(text)
    if golden.structural_errors(rows):
        print("the golden set has structural errors", file=sys.stderr)
        return 1
    if args.require_golden and not golden_ok:
        print("golden-set requirements pending (--require-golden)", file=sys.stderr)
        return 1

    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    base = args.results_dir / f"suite-{stamp}-{args.index}-seed{args.seed}"
    runs, all_ok = [], True
    for n in range(1, args.repeat + 1):
        run_id = f"b{stamp[2:13]}-{args.index}-r{n}".lower()
        print(f"\n=== run {n} of {args.repeat}: {run_id} ({', '.join(args.levels)})", flush=True)
        results, ok = run_once(args, rows, run_id, base / f"run-{n}")
        runs.append(results)
        all_ok &= ok
        for p in results.get("problems", []):
            print(f"PROBLEM: {p}", file=sys.stderr)
    if len(runs) >= 2:
        comp = compare(runs[0], runs[1])
        (base / "comparison.json").write_text(json.dumps(comp, indent=2), encoding="utf-8")
        (base / "comparison.md").write_text(comparison_table(comp), encoding="utf-8")
    print(f"\nresults: {base}")
    print((base / "run-1" / "summary.md").read_text(encoding="utf-8") if (base / "run-1" / "summary.md").exists() else "")
    return 0 if all_ok else 1


if __name__ == "__main__":
    sys.exit(main())
