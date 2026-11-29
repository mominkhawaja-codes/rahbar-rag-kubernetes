"""Part B on this laptop: start the right index (and, for end-to-end, the API with evaluation
settings), run eval/run_suite.py against them, stop everything.

    .\\.venv\\Scripts\\python.exe scripts\\run_part_b_native.py --index B --levels module,component
    .\\.venv\\Scripts\\python.exe scripts\\run_part_b_native.py --index B --levels module,component,e2e --repeat 2

Run it with the repository's own Python. For `e2e` it asks for the Groq key with a hidden
prompt (or reads LLM_API_KEY); the key goes only to the API process and is never printed or
written, and the saved files are searched for it afterwards.

Indexes (nothing is rebuilt):
  B  E:/rahbar-a3-work/batch_b/chroma            served as it is (the Batch B working copy)
  A  E:/rahbar-a3-work/baseline_batch_a/chroma   never served directly: copied once to
     E:/rahbar-a3-work/eval_batch_a/chroma, so the preserved baseline stays byte-identical.

The API runs with evaluation settings only for this run: CACHE_BACKEND=none (no answer reused),
TEMPERATURE=0, LLM_SEED=<seed> (best effort), TRACE_DIR=traces/part-b/<run>. Generation uses
Assignment 02's hosted model (Groq openai/gpt-oss-20b); --min-request-interval 31 keeps to the
free tier's rate limit.
"""

from __future__ import annotations

import argparse
import getpass
import os
import shutil
import socket
import subprocess
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

import httpx

REPO = Path(__file__).resolve().parents[1]
WORK = Path(os.environ.get("RAHBAR_WORK_DIR", "E:/rahbar-a3-work"))
CHROMA_BIN = Path(os.environ.get("CHROMA_BIN", "E:/tools/chroma-venv/Scripts/chroma.exe"))
OLLAMA = os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434")
PORT_CHROMA, PORT_API = 8806, 8096
HOSTED_BASE_URL = "https://api.groq.com/openai/v1"
procs: list[subprocess.Popen] = []


def stop_all() -> None:
    for p in procs:
        if p.poll() is None:
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(p.pid)], capture_output=True)


def fail(message: str, log: Path | None = None) -> int:
    print(f"FAILED: {message}", file=sys.stderr)
    if log and log.exists():
        print("\n".join(log.read_text(encoding="utf-8", errors="replace").splitlines()[-15:]),
              file=sys.stderr)
    return 1


def wait(url: str, ok, seconds: int, proc: subprocess.Popen) -> bool:
    end = time.time() + seconds
    while time.time() < end:
        if proc.poll() is not None:
            return False
        try:
            if ok(httpx.get(url, timeout=3)):
                return True
        except httpx.HTTPError:
            pass
        time.sleep(2)
    return False


def check_key(key: str, base_url: str = HOSTED_BASE_URL, transport: httpx.BaseTransport | None = None) -> str | None:
    """Ask the provider whether it accepts the key (a free model-list request, no generation).
    Returns a message only when the key is rejected; the key itself is never printed."""
    try:
        with httpx.Client(timeout=20, transport=transport) as client:
            r = client.get(f"{base_url}/models", headers={"Authorization": f"Bearer {key}"})
    except httpx.HTTPError as exc:
        print(f"warning: could not check the key ({type(exc).__name__}); continuing")
        return None
    if r.status_code in (401, 403):
        return (f"the provider rejected the API key (HTTP {r.status_code}). Check that it is a valid, "
                "active Groq key, pasted completely and without quotes or spaces, and that LLM_API_KEY "
                "in this shell is not an old value (it is used instead of the prompt when set)")
    if r.status_code >= 400:
        print(f"warning: the key check returned HTTP {r.status_code}; continuing")
    return None


def index_path(index: str) -> Path:
    if index == "B":
        return WORK / "batch_b" / "chroma"
    copy = WORK / "eval_batch_a" / "chroma"
    if not copy.exists():
        source = WORK / "baseline_batch_a" / "chroma"
        if not source.exists():
            raise SystemExit(f"Batch A baseline not found: {source}")
        print(f"copying the Batch A baseline to {copy} (the baseline itself is never served)")
        shutil.copytree(source, copy)
    return copy


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--index", choices=("A", "B"), required=True)
    ap.add_argument("--levels", default="module,component")
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--repeat", type=int, default=1)
    ap.add_argument("--min-request-interval", type=float, default=31.0)
    ap.add_argument("--require-golden", action="store_true")
    ap.add_argument("--top-k", type=int, default=None,
                    help="TOP_K under test (Part C): given to the API and to the suite")
    ap.add_argument("--results-dir", default="",
                    help="where run_suite writes results (default eval/results/part-b); Part C uses eval/results/part-c")
    ap.add_argument("--only", default="", help="golden ids to run, e.g. h01 for a one-question smoke test")
    args = ap.parse_args()
    e2e = "e2e" in args.levels
    try:
        import uvicorn  # noqa: F401
    except ImportError:
        return fail(f"{sys.executable} has no uvicorn: run this with .venv\\Scripts\\python.exe")
    for port in (PORT_CHROMA, PORT_API):
        with socket.socket() as s:
            s.settimeout(0.5)
            if s.connect_ex(("127.0.0.1", port)) == 0:
                return fail(f"port {port} is already in use")
    try:
        httpx.get(f"{OLLAMA}/api/tags", timeout=5).raise_for_status()
    except httpx.HTTPError as exc:
        return fail(f"Ollama is not answering at {OLLAMA}: {exc}")
    key = ""
    if e2e:
        key = (os.environ.get("LLM_API_KEY") or getpass.getpass("Groq API key (input hidden): ")).strip()
        if not key:
            return fail("no API key given")
        rejected = check_key(key)
        if rejected:
            return fail(rejected)

    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    logs = REPO / "eval" / "results" / "part-b" / f"servers-{stamp}-{args.index}"
    logs.mkdir(parents=True, exist_ok=True)
    traces = REPO / "traces" / "part-b" / f"{stamp}-{args.index}-seed{args.seed}"
    code = 1
    try:
        chroma = subprocess.Popen([str(CHROMA_BIN), "run", "--path", str(index_path(args.index)),
                                   "--port", str(PORT_CHROMA)], stdout=(logs / "chroma.log").open("w"),
                                  stderr=subprocess.STDOUT)
        procs.append(chroma)
        if not wait(f"http://localhost:{PORT_CHROMA}/api/v2/heartbeat", lambda r: r.status_code == 200,
                    120, chroma):
            return fail("Chroma did not start", logs / "chroma.log")
        suite_args = ["--index", args.index, "--levels", args.levels, "--seed", str(args.seed),
                      "--repeat", str(args.repeat), "--chroma-port", str(PORT_CHROMA),
                      "--ollama-url", OLLAMA]
        if args.require_golden:
            suite_args.append("--require-golden")
        if args.only:
            suite_args += ["--only", args.only]
        if args.results_dir:
            suite_args += ["--results-dir", args.results_dir]
        if args.top_k is not None:
            suite_args += ["--top-k", str(args.top_k)]
        if e2e:
            traces.mkdir(parents=True, exist_ok=True)
            api_env = {**os.environ, "RETRIEVER": "chroma", "CHROMA_HOST": "localhost",
                       "CHROMA_PORT": str(PORT_CHROMA), "CHROMA_COLLECTION": "rahbar",
                       "LLM_PROVIDER": "hosted", "HOSTED_BASE_URL": HOSTED_BASE_URL,
                       "LLM_MODEL": "openai/gpt-oss-20b", "HOSTED_JSON_MODE": "json_schema",
                       "LLM_TIMEOUT": "60", "OLLAMA_URL": OLLAMA, "EMBED_MODEL": "nomic-embed-text",
                       "TEMPERATURE": "0", "LLM_SEED": str(args.seed), "CACHE_BACKEND": "none",
                       **({"TOP_K": str(args.top_k)} if args.top_k is not None else {}),
                       "TRACE_DIR": str(traces), "LOG_LEVEL": "INFO", "LLM_API_KEY": key}
            api = subprocess.Popen([sys.executable, "-m", "uvicorn", "app.main:app", "--port", str(PORT_API)],
                                   stdout=(logs / "api-stdout.log").open("w", encoding="utf-8"),
                                   stderr=subprocess.STDOUT, env=api_env, cwd=REPO / "api")
            procs.append(api)
            if not wait(f"http://127.0.0.1:{PORT_API}/readyz",
                        lambda r: r.status_code == 200 and '"ready"' in r.text, 90, api):
                return fail("the API did not become ready", logs / "api-stdout.log")
            suite_args += ["--api", f"http://127.0.0.1:{PORT_API}", "--trace-dir", str(traces),
                           "--min-request-interval", str(args.min_request_interval)]
        sys.path.insert(0, str(REPO / "eval"))
        import run_suite

        code = run_suite.main(suite_args)
    finally:
        stop_all()
    if key:
        leaked = [str(p) for d in (REPO / "eval" / "results" / "part-b", REPO / "eval" / "results" / "part-c", traces) if d.exists()
                  for p in d.rglob("*") if p.is_file() and key in p.read_text(encoding="utf-8", errors="replace")]
        if leaked:
            return fail(f"the API key appears in: {leaked}")
        print("the API key appears in none of the saved files")
    return code


if __name__ == "__main__":
    sys.exit(main())
