# SYNTHETIC / OFFLINE DEMONSTRATION

These are fixture-based checks of the existing gate's Kubernetes execution.
The inputs represent no live index, query run, or candidate evaluation.
The demonstration used `rahbar-eval:a3-hosted-eval`, the existing
`eval/job.py gate` command, and the settings of the evaluator Job template in
`rahbar-a3` on Minikube. Each Job used a separate scratch volume and
read-only fixture and threshold ConfigMaps. This run made zero Groq requests.

The saved fixtures declare synthetic provenance. The unmodified gate
requires the `data_kind=real` input discriminator, so the harness sets it
only in disposable gate inputs. Those inputs retain the explicit synthetic
label, source data kind, and fake index identity. Exported reports are
labelled synthetic, and the live gate code and historical results are
preserved.

| Job | Clean Recall@5 | Allowed absolute drop | Decision and actual exit |
| --- | ---: | ---: | --- |
| [Original thresholds, passing fixture](a3-synthetic-gate-pass.report.json) | 0.94 | 0.02 | PASS, 0. All 11 checks passed. |
| [Original thresholds, regressing fixture](a3-synthetic-gate-fail.report.json) | 0.91 | 0.02 | FAIL, 1. Only `recall_at_5` failed. |
| [Edited isolated thresholds, same regressing fixture](a3-synthetic-gate-after-edit.report.json) | 0.91 | 0.04 | PASS, 0. All 11 checks passed. |

The baseline Recall@5 was 0.94. The FAIL and post-edit PASS report the same
baseline and candidate input hashes. The demo ConfigMap was restored to
0.02. The live ConfigMap had the same data and resource version before and
after the demonstration.

[Original isolated ConfigMap](configmap-before.json) ·
[Edited isolated ConfigMap](configmap-edited.json) ·
[Restored isolated ConfigMap](configmap-restored.json) ·
[Restoration verification](configmap-verification.json)

The `.log` and `.status.json` files preserve the actual Job output, Pod
exit codes and evidence hashes. For terminal capture, display the saved
before/edited/restored ConfigMaps and use:

```powershell
kubectl --context minikube -n rahbar-a3 get jobs -l evidence-kind=synthetic-offline
kubectl --context minikube -n rahbar-a3 logs job/a3-synthetic-gate-pass
kubectl --context minikube -n rahbar-a3 logs job/a3-synthetic-gate-fail
kubectl --context minikube -n rahbar-a3 logs job/a3-synthetic-gate-after-edit
```

The previous hosted reference remains failed. The live candidate still
requires a valid full Kubernetes evaluation and a gate decision on real
evidence.
