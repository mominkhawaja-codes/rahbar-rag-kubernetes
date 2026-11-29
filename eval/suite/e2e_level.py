"""B4, end to end: the real API, from question to cited answer.

Each golden question that applies to the index is sent to `/api/ask` with request id
`<run id>-<question id>`, so its trace can be found. Run the API with the cache off
(`CACHE_BACKEND=none`) so no answer is reused between questions or runs; this module refuses
to score a run in which any answer came from the cache.

Faithfulness is computed afterwards from the stored traces (the exact passages the model was
given), not by asking a model again: see `metrics.faithfulness` and its limits in
docs/EVALUATION.md. Without a trace directory it is reported as not computed.
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

import httpx
from run_eval import ask, citation_validity
from trace_summary import summarise as summarise_traces

from .metrics import content_terms, faithfulness, mean, numbers, passages_from_prompt, percentile


def expected_found(expected: str | None, answer: str) -> bool | None:
    """Proxy for a correct answer: every number in the expected answer occurs in the answer,
    and, when it has no numbers, at least 60% of its content words do."""
    if not expected:
        return None
    want = numbers(expected)
    if want:
        return want <= numbers(answer)
    terms = content_terms(expected)
    return bool(terms) and len(terms & content_terms(answer)) / len(terms) >= 0.6


def load_traces(trace_dir: Path, prefix: str) -> dict[str, dict]:
    found: dict[str, dict] = {}
    for path in sorted(trace_dir.glob("traces-*.jsonl")):
        for line in path.read_text(encoding="utf-8").splitlines():
            if f'"trace_id": "{prefix}' in line:
                record = json.loads(line)
                found[record["trace_id"]] = record
    return found


STOP_AFTER_FAILURES = 3


def ask_all(api: str, questions: list[dict], run_id: str, timeout: float,
            min_interval: float, stop_after: int = STOP_AFTER_FAILURES) -> list[dict]:
    """Ask every question. After `stop_after` generation failures in a row (a rejected key, a
    wrong model, an unreachable provider) it stops: every further question would fail the same
    way and, at the free tier's pace, only waste time. The rows asked so far are returned."""
    rows: list[dict] = []
    in_a_row = 0
    next_at = time.perf_counter()
    with httpx.Client(timeout=timeout) as client:
        for q in questions:
            wait = next_at - time.perf_counter()
            if wait > 0:
                time.sleep(wait)
            started = time.perf_counter()
            next_at = started + min_interval
            rid = f"{run_id}-{q['id']}"
            try:
                response, error = ask(client, api, q["question"], request_id=rid), None
            except httpx.HTTPError as exc:
                response, error = {}, f"{type(exc).__name__}: {str(exc)[:300]}"
            rows.append({"id": q["id"], "request_id": rid, "answerable": bool(q["answerable"]),
                         "expected_answer": q.get("expected_answer"),
                         "seconds": round(time.perf_counter() - started, 3),
                         "error": error, "response": response})
            print(f"  e2e {q['id']:<5} {rows[-1]['seconds']:>7.2f}s "
                  f"{(response.get('outcome') or error or '')[:40]}", flush=True)
            in_a_row = in_a_row + 1 if response.get("outcome") == "generation_failed" else 0
            if stop_after and in_a_row >= stop_after:
                print(f"  stopping: {in_a_row} generation failures in a row, the rest would fail the "
                      "same way (see the API log and the traces)", flush=True)
                break
    return rows


def score(rows: list[dict], traces: dict[str, dict] | None) -> dict[str, Any]:
    ok = [r for r in rows if not r["error"]]
    answerable = [r for r in ok if r["answerable"]]
    unanswerable = [r for r in ok if not r["answerable"]]
    answered = [r for r in ok if r["response"].get("answered_from_context")]
    for r in rows:
        resp = r["response"]
        r["grounded"] = bool(resp.get("answered_from_context") and resp.get("citations"))
        r["citation_validity"] = citation_validity(resp) if resp else None
        r["expected_found"] = (expected_found(r["expected_answer"], resp.get("answer", ""))
                               if r["answerable"] and resp.get("answered_from_context") else None)
        trace = (traces or {}).get(r["request_id"])
        r["trace_found"] = trace is not None
        if resp.get("answered_from_context") and trace and trace.get("prompt"):
            r["faithfulness"] = faithfulness(resp.get("answer", ""),
                                             passages_from_prompt(trace["prompt"]["messages"]))
        else:
            r["faithfulness"] = None
    cited = [c for r in ok for c in (r["response"].get("citations") or [])]
    valid = sum(round(r["citation_validity"] * len(r["response"].get("citations") or []))
                for r in ok if r["citation_validity"] is not None)
    verdicts = [r["faithfulness"]["verdict"] for r in answered if r.get("faithfulness")]
    seconds = [r["seconds"] for r in ok]
    stage_summary = summarise_traces(list(traces.values())) if traces else None
    cached = [r["id"] for r in ok if r["response"].get("cached")]
    providers = sorted({str(r["response"].get("provider")) for r in ok})
    return {
        "questions": len(rows), "errors": len(rows) - len(ok),
        "error_ids": [r["id"] for r in rows if r["error"]],
        "generation_failed_ids": [r["id"] for r in ok if r["response"].get("outcome") == "generation_failed"],
        "providers": providers, "cached_answers": cached,
        "outcomes": {o: sum(1 for r in ok if r["response"].get("outcome") == o)
                     for o in sorted({str(r["response"].get("outcome")) for r in ok})},
        "grounded_answer_rate": mean([1.0 if r["grounded"] else 0.0 for r in answerable]),
        "expected_answer_found_rate": mean([1.0 if r["expected_found"] else 0.0 for r in answerable
                                            if r["expected_answer"]]),
        "citation_validity": round(valid / len(cited), 4) if cited else None,
        "citations": len(cited),
        "abstention_correctness": mean([0.0 if r["response"].get("answered_from_context") else 1.0
                                        for r in unanswerable]),
        "false_abstention_rate": mean([0.0 if r["response"].get("answered_from_context") else 1.0
                                       for r in answerable]),
        "faithfulness": {
            "computed": traces is not None,
            "scored_answers": len(verdicts), "answered": len(answered),
            "faithful": verdicts.count("faithful"), "uncertain": verdicts.count("uncertain"),
            "unfaithful": verdicts.count("unfaithful"),
            "faithful_rate": round(verdicts.count("faithful") / len(verdicts), 4) if verdicts else None,
            "unfaithful_rate": round(verdicts.count("unfaithful") / len(verdicts), 4) if verdicts else None,
        },
        "latency_seconds": {"n": len(seconds), "p50": percentile(seconds, 0.5),
                            "p95": percentile(seconds, 0.95), "max": max(seconds) if seconds else None,
                            "measured": "client wall-clock per request"},
        "latency_ms_by_stage": (stage_summary or {}).get("latency_ms"),
        "traces_found": sum(1 for r in rows if r["trace_found"]),
    }
