# Evaluation Job handoff (Assignment 03, F2 and F3)

The Kubernetes manifests wire up this handoff. The evaluator image build and a live Job run
remain pending. The Python runner has offline test coverage (`eval/tests/test_job.py`, `test_release_gate.py`, `test_suite.py`).

## 1. What is delivered

| File | Purpose |
| --- | --- |
| `eval/Dockerfile`, `eval/Dockerfile.dockerignore`, `eval/requirements.txt` | the evaluator image: same base image, digest and non-root user (UID/GID 10001) as `api/Dockerfile`; only `httpx`, `pydantic`, `pyyaml`, `chromadb-client`, `posthog`; an allow-list keeps documents, indexes, results and keys out of the build context |
| `eval/job.py` | the Job entrypoint: `run` (the Part B suite with the Job's environment), `gate` (the Part C gate on two runs), `configmap` |
| `eval/handoff/a3-release-gate.configmap.yaml` | the `a3-release-gate` ConfigMap for namespace `rahbar-a3`, equal to `eval/release-gate.yaml` (a test checks it) |
| `eval/results/part-e/e3-drift/golden-pre-e4.jsonl` | the frozen golden set (copied into the image at `/app/eval/golden/golden-pre-e4.jsonl`) |
| `eval/run_suite.py` (small changes) | `GIT_COMMIT` build argument recorded in results; a problem is raised when the API answers from a different index than the Chroma collection measured |

Image build (from the repository root; your choice of builder, none was run by me):

```
docker build -f eval/Dockerfile --build-arg GIT_COMMIT=$(git rev-parse HEAD) -t rahbar-eval:<commit> .
minikube image load rahbar-eval:<commit>        # if the image was built outside minikube
```

Design: the image holds the code only. It writes only to `EVAL_RESULTS_DIR` (the results volume) and `/tmp`
(`PYTHONDONTWRITEBYTECODE` is set), so `readOnlyRootFilesystem: true` in `k8s/eval-job.yaml` is expected to work.
It holds no key: the API holds the model key. It needs no GPU, no OCR and no model runtime.

## 2. Commands (the container's `args`; the entrypoint is `python /app/eval/job.py`)

```
run   --label NAME --top-k N [--levels module,component,e2e] [--index B] [--seed 42]
gate  --baseline NAME --candidate NAME [--report-name NAME]
configmap                          # prints the ConfigMap built from eval/release-gate.yaml
```

Examples (one Job at a time; each `run` of the e2e level takes about 20 minutes: 38 hosted requests, one every 31 s):

```yaml
args: ["run", "--label", "ref-k5",  "--top-k", "5"]          # reference: stable settings on the candidate collection
args: ["run", "--label", "cand-k4", "--top-k", "4"]          # the candidate
args: ["run", "--label", "cand-k1", "--top-k", "1", "--levels", "module,component"]   # retrieval-only candidate
args: ["gate", "--baseline", "ref-k5", "--candidate", "cand-k4"]
args: ["gate", "--baseline", "ref-k5", "--candidate", "cand-k4", "--report-name", "after-threshold-edit"]
```

The Job manifest provides these evaluation inputs:

| Variable | Used by | Meaning |
| --- | --- | --- |
| `EVAL_API_URL` | run, e2e | the Service under test, e.g. `http://api-candidate` (required for e2e) |
| `EVAL_TRACE_DIR` | run, e2e | **the API's `TRACE_DIR`, mounted in the evaluator** (required for e2e, see section 4) |
| `CHROMA_HOST`, `CHROMA_PORT`, `CHROMA_COLLECTION` | run, module and component | the Chroma Service (default `chroma:8000`) and the collection the API under test reads |
| `EMBED_MODEL`, `OLLAMA_URL` | run | the embedding model and Ollama (as in `rahbar-config`) |
| `EVAL_GOLDEN` | run | the golden file; default the frozen 38-question file in the image |
| `EVAL_MIN_REQUEST_INTERVAL` | run | seconds between e2e requests, default 31 (Groq free tier) |
| `EVAL_RESULTS_DIR` | run, gate | default `/data/results` |
| `EVAL_GATE_CONFIG_DIR` | gate | default `/etc/rahbar/release-gate`; the file `release-gate.yaml` in it is the gate configuration |

`top_k` is checked, not trusted: `run --top-k N` makes the component level retrieve exactly N passages and, at the e2e
level, fails if any trace of the API reports another `top_k`; `e2e.passages_retrieved_per_request` records how many
passages each request really retrieved.

## 3. Exit codes and results layout

| Command | Exit | Meaning |
| --- | --- | --- |
| `run` | 0 / 1 / 2 | ok / the suite reported a problem (a failed request, a cached answer, a wrong `top_k`, a different index, a failed generation) / the Job was set up wrongly (missing `EVAL_API_URL` or `EVAL_TRACE_DIR`, a label already used, a bad label, no golden file) |
| `gate` | 0 / 1 / 2 | PASS / FAIL (a rule violated, or a required metric missing) / ERROR (evidence or configuration that cannot be trusted) |

The process exit code is the Job's: a failed gate fails the Job. A report is written for PASS, FAIL and ERROR.

```
/data/results/<label>/run.json                           settings, exit code, golden path and SHA-256
/data/results/<label>/suite-<UTC>-B-seed42/run-1/        results.json, summary.md, e2e-responses.jsonl, e2e-traces.jsonl,
                                                         component-per-question.jsonl
/data/results/gate/<baseline>-vs-<candidate>.json        the decision, every check, the files and their SHA-256
```

A label and a gate report name are each used once (the Job refuses to overwrite). Use a new `--report-name` after a
threshold edit.

## 4. What the evaluated APIs must look like

Both the reference (stable settings) and the candidate API are started with the evaluation settings that Part B used:
`LLM_PROVIDER=hosted` (Groq `openai/gpt-oss-20b`, `HOSTED_JSON_MODE=json_schema`), `TEMPERATURE=0`, `LLM_SEED=42`,
`CACHE_BACKEND=none` (the suite fails if any answer comes from the cache), `TOP_K=<N>`, `TRACE_DIR=<a volume>`.

- **Traces reach the evaluator** through the `a3-traces-candidate` PVC.
  The API writes to `/data/traces`, and the Job mounts it read-only at the
  same path. Schedule both on the same Minikube node for this ReadWriteOnce
  claim. Faithfulness, stage latency, `top_k`, and index identity use those files.
- **Evaluator network access** covers `api-candidate` and Chroma on TCP 8000,
  plus the existing Ollama endpoint for embedding measurements.
- **Same collection for the two sides of a comparison** (section 5).

## 5. Index identity: why the native evidence does not carry over

`index_id` is a random value written by the indexer for each build (`indexer/pipeline/incremental.py`). The native
Part B and C results are on index `93481e3de295` (642 chunks, built on the laptop). Any index built in the cluster, and
the separate collection `rahbar-a3-candidate`, has a different id. The gate requires the same seed, embedding model,
**index id**, question set and question list on both sides, and returns ERROR otherwise. This is deliberate and was
not relaxed. It follows that:

- The native results (`top_k = 4` PASS, `top_k = 1` FAIL) are **history, not evidence of a Kubernetes outcome.**
  Latency differs too (pods, network). Whether the cluster gives the same decision has to be measured there.
- A comparison in the cluster needs the baseline measured **on the same collection as the candidate**:

  1. Collection X is the one under evaluation (for F3 literally: `rahbar-a3-candidate`, built by a separate indexer
     Job). Run `ref-k5` against a service that serves X with `TOP_K=5`, then `cand-k4` against a service that serves X
     with `TOP_K=4`, then `gate`. The two services can be the same Deployment re-rolled with a different `TOP_K`,
     or two Deployments pointing at X. `CHROMA_COLLECTION` for each Job must be X.
  2. Stable and candidate on the same collection (the candidate Deployment only changes `TOP_K`): the same
     procedure, with X = the stable collection. This is the simplest, but the candidate then has no collection of its
     own.

  Promotion to the live Deployment then changes its image or settings (and collection, if X differs), which is what
  `rollout undo` reverses; the gate itself compares behaviour on one collection, not collections with each other.
- The golden file must be the same on both sides: the frozen file (default). It yields exactly the 38 B-applicable
  questions of the Part B and C evidence (checked by a test against both saved result files). The expanded set
  (48 questions, `eval/golden.jsonl`) would make a comparison with the native evidence an ERROR, which is correct;
  in the cluster both sides use the same file, so either works if both do. Use the frozen file.

Hosted cost per comparison: two e2e runs (about 38 requests each). A retrieval-only candidate such as `top_k = 1` needs
only `--levels module,component` for itself, but its reference run must then also contain those levels; its gate result
is FAIL on retrieval, with the e2e rules reported as not evaluable.

## 6. The gate ConfigMap and the F2 demonstration

Apply `eval/handoff/a3-release-gate.configmap.yaml` in namespace `rahbar-a3` before enabling a Job. The key is `release-gate.yaml`, mounted read-only at `/etc/rahbar/release-gate`. The rules and
the reason for each value are in `eval/release-gate.yaml` and `docs/RELEASE-GATE.md`; they were fixed before the
candidates were measured and were not tuned.

**One edit that flips a passing result:** in the ConfigMap set the rule `latency_p95_seconds` from `value: 3.5` to
`value: 1.0`, then run `gate` again with a new `--report-name`. The rule is absolute on the candidate (`max`), the hosted
model call alone takes about 1.2 s at the median (Part B and C), so a p95 above 1.0 s is expected and the gate fails
on that one rule only (`failed_rules: ["latency_p95_seconds"]`). Restore 3.5 afterwards. A ConfigMap volume
updates in the running pod after about a minute; creating a new Job after `kubectl apply` avoids waiting.

## 7. Historical native results (reference only)

| Candidate | `top_k` | Native decision | Why |
| --- | --- | --- | --- |
| stable / baseline | 5 | | |
| passing | 4 | PASS (`eval/results/part-c/gate/gate-topk4.json`) | all 11 rules held; p95 2.33 s |
| failing | 1 | FAIL (`gate-topk1.json`) | recall@5, recall@5 with typos and MRR violated (0.6857); e2e not run |
| not used | 3 | not gated | typo recall@5 dropped 0.0572 against a 0.05 limit |

## 8. Controlled cluster validation

Follow the [Kubernetes guide](../k8s/README.md#f2-evaluation-job-and-f3-candidate-preparation)
to build and load the images, prepare the separate candidate collection, and
validate PVC permissions. The Job is suspended. Use the separate
`a3-hosted-k5` and `a3-hosted-k4` overlays for hosted runs on the same
frozen candidate index. Set the evaluator Service URL and trace claim for
the matching overlay. The Job checks the live retrieval setting and
single-attempt generation through `/readyz`, then reserves its fixed label
on the results PVC before sending any questions. Keep those reservations
to prevent a duplicate run. Record Job exits and PVC artifacts and collect
F5 samples during the required Jobs.

The example Jobs pin the verified candidate index through
`EVAL_HOSTED_INDEX_ID`. On a fresh build, set this variable to the verified
new index ID and use `hosted-<index-id>-k5` and `hosted-<index-id>-k4`.
For a separately approved retry on the same index, use a fresh shared
`EVAL_RESULTS_DIR` subdirectory for the comparison and gate so the existing
run artifacts retain their reserved labels.

The current evaluator image packages the frozen golden questions but omits
`corpus/batch_b/_index.json`, which the B1 coverage report uses to recognize
Batch B evidence. This explains the coverage warning in the Kubernetes
retrieval log. An offline comparison against the repository manifest found
15 Batch B-applicable frozen cases citing listed Batch B documents.
