# Assignment 03 Part F evidence

30 November 2026, Minikube profile `minikube`, namespace `rahbar-a3`.
The demonstration used the existing images. It issued two stub-backed queries
for rollback traces and used local Ollama embeddings. Groq usage in this
session was zero.

| Requirement | Status | Evidence |
| --- | --- | --- |
| F1 Deployment, Service, vector store and persistence | Complete | [Cluster status and claims](cluster-status.txt), [collection identities](collection-status.jsonl), [namespace inventory](namespace-inventory.txt), and [Chroma persistence across pod replacement](../a3-k8s-batch-a-2026-11-28/a2-reliability/chroma-persistence/after.json). |
| F2 Ingestion Job and CronJob | Jobs verified, schedule configured | [Batch A/B Jobs and persisted lifecycle evidence](../a3-k8s-batch-a-2026-11-28/README.md). The weekly `reindex` schedule is Sunday at 03:00 cluster time. It stayed suspended during validation, so this evidence does not include a scheduled execution. |
| F2 Evaluator Job and release gate | Partial | The [retrieval-only Job](retrieval-job-log-tail.txt) completed with results on `a3-eval-results`. The [hosted k5 reference](reference-summary.json) exited 1 after `s10` returned 503 from a [Chroma timeout](s10-failure.json), with 37 Groq attempts across 38 traces. The [synthetic offline Jobs](synthetic-gate/README.md) demonstrated PASS, failing exit, and a changed outcome after an isolated ConfigMap edit. A valid full Kubernetes evaluation and a gate decision on real results remain pending. |
| F3 Candidate deployment and controlled release | Partial | The candidate has a separate Deployment, Service and 642-chunk collection. The [isolated faulty rollout and undo](rag-rollout-observed.txt) and [post-undo trace](rollback-trace-excerpts.jsonl) passed. A candidate stopped by the gate and a gated live promotion remain pending. |
| F4 Observability | Complete | [Current HTTP 200 metrics sample](metrics-current.prom), [stdout rollback traces](rollback-trace-excerpts.jsonl), and [prior port-forward, persistent traces and report tools](../a3-k8s-batch-a-2026-11-28/a3-api-observability/README.md). |
| F5 Resource sizing | Partial | [Live Metrics Server samples](resources-observed.txt), [configured requests and limits](resources-configuration.json), and [indexer and evaluator CLI startup samples](terminal-evidence/resource-preflight.jsonl). Metrics Server did not return workload samples for the [terminated Jobs](terminated-job-metrics.txt). Actual ingestion and evaluation CPU and memory still need to be measured. |
| NetworkPolicy | Verified on Calico | Both pods resolved the same Service addresses. The evaluator-labelled pod received HTTP 200 from the candidate API and Chroma. A pod without the evaluator label timed out on both connections. Both probe containers exited 0 after observing their expected results. [Observed probes](network-policy-observed.txt) and [live policy specs](network-policy-live.json). |

## Rollout and rollback

The [disposable RAG deployment](../../../k8s/demos/a3-rollout.yaml) uses
`RollingUpdate`, `maxUnavailable: 0`, and `maxSurge: 1`. A missing
collection name caused revision 2's readiness probe to return 503.
`kubectl rollout status` exited 1 with `ProgressDeadlineExceeded`.
The ready revision-1 endpoint stayed in the Service during the fault.
`kubectl rollout undo --to-revision=1` restored the previous template as
revision 3. Once the controller converged, `rollout status` succeeded.
A fresh trace from that endpoint showed the same candidate collection,
index `30dc6f07e968`, and `nomic-embed-text` digest as before the fault.
Both requests returned HTTP 200 using stub generation.
See the [Deployment and EndpointSlice snapshots](rag-rollout-snapshots.jsonl).

The earlier [healthy configuration rollout and synthetic probe fault](rollout-observed.txt)
used [this stub-only manifest](rollout-demo.yaml) and [readiness patch](fault-readiness-patch.json).
Both disposable deployments were scaled to zero after evidence collection.

## Submission evidence refresh

- [Live kubectl capture](terminal-evidence/kubectl-capture.txt) includes
  namespace inventory, PVCs, the suspended CronJob, ingestion and evaluator
  Job logs, rollout history, and the two original NetworkPolicy probe logs.
  [Readiness and metrics](terminal-evidence/readiness-and-metrics.txt) records
  HTTP 200 from both API processes.
- The [isolated preflight Job](terminal-evidence/resource-preflight-spec.json)
  ran the shipped indexer and evaluator commands with `--help` and no
  volume mounts. Child process measurements were 1,157.10 CPU-ms and
  22,228 KiB peak RSS for the indexer and 1,890.68 CPU-ms and 31,128 KiB
  for the evaluator. These are CLI startup measurements only.
- [PowerShell screenshot guide](terminal-evidence/SCREENSHOT-GUIDE.md)
  lists commands and labels for interactive capture. Twelve existing
  captures in `screenshots/` cover inventory, endpoints, ingestion and
  retrieval logs, NetworkPolicy, rollout history, and port-forward setup.
  Keep those originals in the submission archive. The inventory capture
  includes a TLS handshake timeout, the rollback capture shows revision
  history, and the metrics capture shows the forward setup. The saved
  command outputs and traces provide the corresponding detailed evidence.

## Submission checklist

- Preserve the hosted k5 result as a failed reference. The full run manifest,
  per-question results and trace export remain at
  `/data/results/hosted-30dc6f07e968-k5/` on `a3-eval-results`.
  The raw API traces are on `a3-traces-candidate-k5`. The
  [final Job log](a3-hosted-reference-k5.log) and [attempt count](k5-verification.jsonl)
  are copied here.
- Complete the deferred full Kubernetes evaluation, gate decision on real
  results, and gate-controlled release cases. Keep the
  [synthetic ConfigMap demonstration](synthetic-gate/README.md) and native
  Part C results separate from live candidate evidence.
- Use a fresh results subdirectory for any separately approved hosted
  comparison. Set the same `EVAL_RESULTS_DIR` for both Jobs and the gate.
  The earlier failed reference retains its original label and artifacts.
- Capture live evaluator and indexer CPU and memory. The current API,
  candidate API and Chroma samples were 29m/99Mi, 27m/118Mi and 5m/142Mi
  respectively.
- Complete the report appendix with successful inventory output, the
  full evaluation Job, gate and ConfigMap outputs labelled with their
  evidence type, and rollout status/undo with the restored trace. The
  existing screenshots and transcripts remain available for reference.
- Follow the [Git and archive handoff](../../../docs/A3-SUBMISSION-HANDOFF.md)
  to package the curated evidence.
