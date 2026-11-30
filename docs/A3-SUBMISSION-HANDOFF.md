# Assignment 03 Kubernetes submission handoff

## Git and submission archive

| Destination | Include |
| --- | --- |
| Git | The reviewed A3 indexer write guard and tests, API single-attempt generation and readiness changes, evaluator preflight and tests, A3 overlays, evaluator manifest, rollback demo manifest, and setup documentation. |
| Git | Curated Part F text evidence under `eval/results/a3-part-f-2026-11-30/`, including the failed k5 status and summary, rollback and policy records, measured resource samples, and explicitly synthetic gate fixtures, reports, logs and ConfigMap snapshots. Keep the previously tracked A3 evidence in place. |
| Submission appendix or local archive | The 12 original JPGs in `eval/results/a3-part-f-2026-11-30/screenshots/` and later captures for missing evidence. The originals show local PowerShell paths and internal addresses. Label the inventory timeout and retrieval-only Job accurately. |
| Local only | `CHECKPOINT.md`, untracked recovery and snapshot artifacts from `eval/results/a3-k8s-batch-a-2026-11-28/`, raw state or vectors, backups, source document copies, credentials and full live prompt traces. |

Exclude the unrelated working-tree edit to `k8s/overlays/dev/kustomization.yaml`.
Its `co#` prefix breaks YAML parsing. Keep it out of the A3 commits.

## Pull request draft

**Title:** Finalize Assignment 03 Kubernetes isolation and Part F evidence

**Summary:** Add candidate-only Chroma write protection, isolated k5/k4
evaluation APIs, single-attempt hosted generation and preflight checks.
Document candidate indexing, retrieval-only Kubernetes evaluation,
NetworkPolicy probes, rollback with the restored index and embedding pins,
PVC persistence, observability, and resource samples. Include clearly
labelled offline gate evidence for PASS, FAIL, and the isolated ConfigMap
threshold change.

**Offline checks:** 104 focused tests passed. The CI-pinned Ruff version
passed on the changed Python files. Six A3 overlays rendered and passed
configuration assertions. The pinned mypy package was unavailable in the
offline cache.

**Limitations:** The hosted k5 reference exited 1 after a Chroma timeout on
`s10`, with 37 Groq attempts. Hosted k4, the real Kubernetes gate decision,
and gate-controlled release are pending. CLI startup samples complement the
API and Chroma measurements. Representative evaluator and indexer workload
measurements and the remaining appendix screenshots are still required.

## Suggested sequence

1. Review the cached branch state against the intended remote base before
   staging. Commit the A3 source, tests and manifests with explicit paths.
2. Commit the A3 documentation and curated text evidence separately. Check
   that the screenshot directory, local recovery files and dev edit are
   outside both commits.
3. Push the integration branch and open a follow-up PR to `dev`. Use the
   limitations above and keep the Part F checklist linked.
