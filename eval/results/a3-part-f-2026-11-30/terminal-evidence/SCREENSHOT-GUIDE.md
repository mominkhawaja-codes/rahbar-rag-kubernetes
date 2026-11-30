# Capture Part F screenshots in PowerShell

Run these commands from the repository root. Open Windows Terminal or
PowerShell, enlarge the window to show the full command and output, then
use **Win+Shift+S** and select the full terminal window. Save the captures
with the labels below. Use consecutive screenshots for long output and keep
each command visible in the first shot. These commands read from `minikube`
and make no hosted generation requests.

## F1 and F2 · resources, storage and Job status

```powershell
kubectl --context minikube -n rahbar-a3 get all,pvc,configmap,cronjob,job
kubectl --context minikube -n rahbar-a3 get endpointslice -l 'kubernetes.io/service-name in (api,api-candidate,chroma)'
kubectl --context minikube -n rahbar-a3 logs job/a3-cache-index-change-01 --tail=15
kubectl --context minikube -n rahbar-a3 logs job/a3-retrieval-k5-01 --tail=35
```

Label the evaluation Job screenshot **retrieval only**. The hosted reference
failed and the gate screenshots remain pending.

## F3 · rollout history, previous undo and restored trace

```powershell
kubectl --context minikube -n rahbar-a3 rollout history deployment/a3-part-f-rag-rollout
$evidence = 'eval/results/a3-part-f-2026-11-30'
Get-Content "$evidence/rag-rollout-observed.txt"
Get-Content "$evidence/rollback-trace-excerpts.jsonl"
```

Label the last two outputs as saved evidence from the real rollout and
undo. If original live screenshots are required, capture the commands
during an approved isolated demo. Reading these files does not rerun it.

## NetworkPolicy · allowed and denied traffic

```powershell
kubectl --context minikube -n rahbar-a3 get networkpolicy
kubectl --context minikube -n rahbar-a3 get pod a3-part-f-net-allow a3-part-f-net-deny
kubectl --context minikube -n rahbar-a3 logs a3-part-f-net-allow
kubectl --context minikube -n rahbar-a3 logs a3-part-f-net-deny
```

The denial probe exited 0 because it observed the expected timeouts.

## F4 · structured logs and metrics endpoint

In the first terminal, start a loopback-only port-forward:

```powershell
kubectl --context minikube -n rahbar-a3 port-forward --address 127.0.0.1 svc/api 18034:80
```

In a second terminal, capture the readiness and metrics responses and the
previously saved structured trace. Stop the port-forward with **Ctrl+C**.

```powershell
Invoke-RestMethod http://127.0.0.1:18034/readyz | ConvertTo-Json -Depth 6
(Invoke-WebRequest -UseBasicParsing http://127.0.0.1:18034/metrics).Content -split "`n" |
  Select-String '^rahbar_requests_total|^rahbar_cache_total'
Get-Content 'eval/results/a3-k8s-batch-a-2026-11-28/a3-api-observability/traces/traces-2026-11-28-a3-cache-api-694f5646b9-fp4x9.jsonl' -TotalCount 1
```

## F5 · resource measurements

```powershell
kubectl --context minikube -n rahbar-a3 top pod --containers
kubectl --context minikube -n rahbar-a3 logs job/a3-part-f-resource-preflight -c indexer
kubectl --context minikube -n rahbar-a3 logs job/a3-part-f-resource-preflight -c evaluator
```

Label the two Job outputs **CLI startup samples**. They do not measure
ingestion or evaluation workload sizing.
