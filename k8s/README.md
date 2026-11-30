# Run Assignment 03 ingestion on Minikube

Use `k8s/overlays/a3` for A1 and A2. It deploys into `rahbar-a3`, with its own
Chroma 1.0.12 StatefulSet and claim and the collection `rahbar-a3`. The
`ragops-data` PVC backs `/data/lake`, `/data/quarantine`, `/data/archive`,
`/data/state` and `/data/reports`. The initial `indexer` Job and weekly
`reindex` CronJob use the same pod template. Both start suspended. The overlay
deploys ingestion resources only. Assignment 02 keeps its own namespace,
configuration and `rahbar.local` Ingress.

These PowerShell commands are for the live validation pass. They assume an
existing running `minikube` profile with a default dynamic StorageClass and
host Ollama reachable from the cluster at `host.minikube.internal:11434`.
Run from the repository root with the nine verified files and `_index.json`
already in `corpus/raw`. The [Batch B notes](../corpus/batch_b/README.md) explain
the generated samples and the shared faculty-policy document ID.

## Prepare the namespace and seed Batch A

Build and load a distinct A3 tag when live work is approved. Use the existing
indexer Dockerfile. The lake will be uploaded from the host.

```powershell
$ErrorActionPreference = 'Stop'
$context = 'minikube'
$minikube = (Get-Command minikube -ErrorAction SilentlyContinue).Source
if (!$minikube) { throw 'Add the Minikube executable to PATH before continuing' }
function Invoke-A3 {
    & kubectl --context $context --namespace rahbar-a3 @args
    if ($LASTEXITCODE -ne 0) { throw "kubectl failed: $($args -join ' ')" }
}

kubectl --context $context get storageclass
ollama list
# If nomic-embed-text is missing, run: ollama pull nomic-embed-text
& $minikube -p $context ssh -- curl -fsS http://host.minikube.internal:11434/api/tags
if ($LASTEXITCODE -ne 0) { throw 'Host Ollama is unreachable from Minikube' }
docker build -t rahbar-indexer:a3 ./indexer
if ($LASTEXITCODE -ne 0) { throw 'Indexer image build failed' }
& $minikube -p $context image load rahbar-indexer:a3
if ($LASTEXITCODE -ne 0) { throw 'Indexer image load failed' }

Invoke-A3 apply -k k8s/overlays/a3
Invoke-A3 rollout status statefulset/chroma --timeout=300s
Invoke-A3 apply -f k8s/overlays/a3/lake-tools.yaml
Invoke-A3 wait --for=condition=Ready pod/lake-tools --timeout=180s
Invoke-A3 get pvc
Invoke-A3 exec lake-tools '--' mkdir -p /data/lake /data/quarantine /data/archive /data/state /data/reports
Invoke-A3 exec lake-tools '--' python -c "from pathlib import Path; assert not any(Path('/data/lake').iterdir())"
```

The last command checks that this is a fresh lake. For later uploads, pause
the schedule and wait for all indexer Jobs to finish. `Forbid` covers Jobs
created by the CronJob controller. It does not serialize manually started Jobs.
Use one writer at a time, including file uploads.

```powershell
$work = Join-Path ([IO.Path]::GetTempPath()) ('rahbar-a3-' + [guid]::NewGuid().ToString('N'))
$stageA = Join-Path $work 'batch-a'
python corpus/make_batch_b.py --stage-a $stageA
if ($LASTEXITCODE -ne 0) { throw 'Batch A preparation failed' }

function Publish-A3LakeFiles($directory) {
    Push-Location $directory
    try {
        foreach ($file in Get-ChildItem -File | Where-Object Name -ne '_index.json') {
            Invoke-A3 cp --no-preserve $file.Name "lake-tools:/data/lake/$($file.Name)"
        }
        Invoke-A3 cp --no-preserve _index.json lake-tools:/data/lake/_index.incoming.json
        Invoke-A3 exec lake-tools '--' mv /data/lake/_index.incoming.json /data/lake/_index.json
    } finally { Pop-Location }
}

Publish-A3LakeFiles $stageA
$resume = Join-Path $work 'resume-job.yaml'
Set-Content -LiteralPath $resume -Encoding Ascii -Value @('spec:', '  suspend: false')
Invoke-A3 patch job/indexer --type=merge --patch-file $resume
Invoke-A3 wait --for=condition=complete job/indexer --timeout=65m
Invoke-A3 logs job/indexer -c indexer
```

Apply the overlay before the initial resume. Reapplying its suspended Job
while it is running would stop that Job's pods. The initial run should produce
612 chunks from nine documents, with zero quarantines. Confirm that the
`ingest finished` log and `/data/state/index-state.json` agree.

## Verify the no-op and add Batch B

In a second terminal, forward only the A3 Chroma Service on localhost.

```powershell
kubectl --context minikube -n rahbar-a3 port-forward --address 127.0.0.1 svc/chroma 18003:8000
```

Back in the first terminal, use a Python environment with the existing
indexer dependencies, including `chromadb-client==1.0.12`, for the audit.

```powershell
function Save-A3State($label) {
    $directory = New-Item -ItemType Directory -Path (Join-Path $work $label)
    Push-Location $directory.FullName
    try {
        Invoke-A3 cp lake-tools:/data/state/index-state.json ./index-state.json
    } finally { Pop-Location }
}

Save-A3State 'state-a'
python eval/tools/a3_index_audit.py --port 18003 --collection rahbar-a3 --state-dir "$work/state-a" --out "$work/audit-a.json" --manifest "$work/chunks-a.json"
if ($LASTEXITCODE -ne 0) { throw 'Batch A audit failed' }

Invoke-A3 create job batch-a-rerun --from=cronjob/reindex
Invoke-A3 wait --for=condition=complete job/batch-a-rerun --timeout=65m
Invoke-A3 logs job/batch-a-rerun -c indexer
```

Confirm that the rerun embeds zero chunks and zero verification texts and
keeps the same `index_id`. For Batch B, start from a fresh copy of the live
manifest so the preparation script preserves the Batch A metadata. Upload
only the Batch B files and publish the merged manifest last.

```powershell
$stageB = New-Item -ItemType Directory -Path (Join-Path $work 'batch-b')
Push-Location $stageB.FullName
try {
    Invoke-A3 cp lake-tools:/data/lake/_index.json ./_index.json
} finally { Pop-Location }
python corpus/make_batch_b.py --stage-b $stageB.FullName
if ($LASTEXITCODE -ne 0) { throw 'Batch B preparation failed' }
Publish-A3LakeFiles $stageB.FullName

Invoke-A3 create job batch-b --from=cronjob/reindex
Invoke-A3 wait --for=condition=complete job/batch-b --timeout=65m
Invoke-A3 logs job/batch-b -c indexer
Save-A3State 'state-b'
python eval/tools/a3_index_audit.py --port 18003 --collection rahbar-a3 --state-dir "$work/state-b" --compare "$work/chunks-a.json" --out "$work/audit-b.json"
if ($LASTEXITCODE -ne 0) { throw 'Batch B audit failed' }
Invoke-A3 exec lake-tools '--' ls -l /data/quarantine /data/archive /data/reports
Push-Location $work
try {
    Invoke-A3 cp lake-tools:/data/reports ./reports
} finally { Pop-Location }
```

The [native reference run](../eval/results/a3-batch-validation/README.md)
accepted five Batch B files, quarantined five, embedded 30 new chunks and
reached 642 total. All 612 original vectors and chunk IDs were retained, with
the seven old faculty-policy chunks marked superseded. Check the audit's
comparison as well as its consistency result.

## Restore and check persistence

Generate lifecycle Jobs from the same suspended CronJob template so they use
the same collection, mounts, permissions and limits. Use unique Job names.

```powershell
function Invoke-A3Lifecycle($name, $action, $file) {
    $job = Invoke-A3 create job $name --from=cronjob/reindex --dry-run=client -o json | ConvertFrom-Json
    $container = $job.spec.template.spec.containers | Where-Object name -eq 'indexer'
    $container | Add-Member -NotePropertyName command -NotePropertyValue @('python', '-m', 'pipeline.run') -Force
    $container | Add-Member -NotePropertyName args -NotePropertyValue @($action, $file) -Force
    $filePath = Join-Path $work "$name.json"
    [IO.File]::WriteAllText($filePath, ($job | ConvertTo-Json -Depth 30))
    Invoke-A3 create -f $filePath
    Invoke-A3 wait --for=condition=complete "job/$name" --timeout=65m
    Invoke-A3 logs "job/$name" -c indexer
}

Invoke-A3Lifecycle 'restore-older-policy' '--restore' 'faculty-entrepreneurship-and-technical-start-ups-policy.pdf'
Save-A3State 'state-restored-older'
python eval/tools/a3_index_audit.py --port 18003 --collection rahbar-a3 --state-dir "$work/state-restored-older" --query "For how many years can a faculty start-up use the university's intellectual property at no initial cost?"
if ($LASTEXITCODE -ne 0) { throw 'Older policy audit failed' }
Invoke-A3Lifecycle 'restore-newer-policy' '--restore' 'faculty-entrepreneurship-policy-2026-revision.pdf'
Save-A3State 'state-restored-newer'
python eval/tools/a3_index_audit.py --port 18003 --collection rahbar-a3 --state-dir "$work/state-restored-newer" --query "For how many years can a faculty start-up use the university's intellectual property at no initial cost?"
if ($LASTEXITCODE -ne 0) { throw 'Newer policy audit failed' }
```

The active-only search should switch between versions. With both versions
still indexed, each restore should flip 14 chunk flags and embed zero chunks.
The same helper supports `--archive`. To finish A2 validation, use a synthetic
document to demonstrate one-file replacement and deletion. Update its stored
hash and size in the lake manifest when editing, and remove its manifest entry
as well as its file when deleting. Run a new Job for each change and compare
its state and chunks to the previous audit. Then recreate the A3 Chroma pod
and run an unchanged Job to check persistence.

```powershell
Invoke-A3 delete pod chroma-0
Invoke-A3 rollout status statefulset/chroma --timeout=300s
Invoke-A3 create job persistence-rerun --from=cronjob/reindex
Invoke-A3 wait --for=condition=complete job/persistence-rerun --timeout=65m
Invoke-A3 logs job/persistence-rerun -c indexer
Invoke-A3 exec lake-tools '--' ls -l /data/lake /data/quarantine /data/archive /data/state /data/reports
```

Restart the A3 port-forward if it closed with the old Chroma pod. The rerun
should report zero embeddings and keep the previous `index_id`. Capture CPU and memory with
`Invoke-A3 top pod -l app=indexer --containers` while a Job is active. The
[integration checklist](../docs/K8S-INTEGRATION-CHECKLIST.md) lists the
additional retry and later API acceptance checks.

When file transfer and evidence collection are finished, close the
port-forward and run `Invoke-A3 delete pod lake-tools`. The PVCs remain. Keep
the CronJob suspended until the controlled validation is finished.

Use the [A3 API and trace overlay](#run-the-a3-api-and-persist-traces) with
the namespaced `rahbar-config` and Chroma Service. A future evaluation Job
can reach the API Service through an explicit NetworkPolicy and mount a
results PVC. The A3 overlay leaves the Assignment 02 Ingress separate.

## Live validation checkpoint

[The Kubernetes evidence](../eval/results/a3-k8s-batch-a-2026-11-28/README.md)
records the Batch A retry, no-op rerun, Batch B ingestion and document lifecycle
Jobs, same-process cache invalidation, isolated backup restoration,
interrupted-Job recovery, and Chroma pod replacement. After recovery and
replacement, the collection held 642 chunks at index ID `a7ea00b43ec0`, with
the original synthetic hostel policy and the 2026 faculty revision active.
The weekly CronJob remained suspended.
The local Assignment 02 API and UI were temporarily paused during validation.
Keep the restoration settings in the local recovery notes.

## Run the A3 API and persist traces

Apply this add-on after the ingestion overlay is ready and its `rahbar-a3`
collection is populated. The Deployment retains the name `a3-cache-api` to
adopt the earlier single-pod cache demonstration. It serves one Uvicorn
worker through the `api` ClusterIP Service, uses the A3 Chroma and Ollama
settings, and generates answers via Groq. The `a3-traces` claim persists
per-pod JSONL files at `/data/traces` with UID/GID 10001. The same trace
records go to container stdout. Use demo questions and control access to
the volume because traces include prompts and retrieved document text.

```powershell
# Build and load only if the tracing-capable local tag is unavailable in Minikube.
docker build -t rahbar-api:a3 ./api
& $minikube -p $context image load rahbar-api:a3

# Create once. The masked input is passed to kubectl on stdin.
$maskedKey = Read-Host 'Groq API key for rahbar-a3' -AsSecureString
if ($maskedKey.Length -eq 0) { throw 'A key is required' }
$keyBuffer = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($maskedKey)
try {
    $secret = @{
        apiVersion = 'v1'; kind = 'Secret'; type = 'Opaque'
        metadata = @{name = 'rahbar-a3-hosted'; namespace = 'rahbar-a3'}
        stringData = @{LLM_API_KEY = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($keyBuffer)}
    }
    $secret | ConvertTo-Json -Depth 4 -Compress |
        kubectl --context minikube -n rahbar-a3 create -f - -o name
    if ($LASTEXITCODE -ne 0) { throw 'Secret creation failed' }
} finally {
    [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($keyBuffer)
    Remove-Variable secret, maskedKey, keyBuffer -ErrorAction SilentlyContinue
}

Invoke-A3 apply --dry-run=server -k k8s/overlays/a3-api
Invoke-A3 apply -k k8s/overlays/a3-api
Invoke-A3 rollout status deployment/a3-cache-api --timeout=90s
Invoke-A3 get pvc a3-traces
```

Run `kubectl --context minikube -n rahbar-a3 port-forward --address 127.0.0.1 svc/api 18034:80`
in a second terminal. From the first terminal, send the same question twice
on a fresh API process, then ask about the synthetic student-card policy.

```powershell
$prefix = 'a3-f4-' + [guid]::NewGuid().ToString('N').Substring(0,8)
$normal = 'What is the curfew for hostel residents from Sunday to Thursday?'
function Invoke-A3Trace($suffix, $question) {
    $id = "$prefix-$suffix"
    $response = Invoke-WebRequest -UseBasicParsing -Uri 'http://127.0.0.1:18034/api/ask' `
        -Method Post -ContentType 'application/json' -Headers @{'X-Request-ID'=$id} `
        -Body (@{question=$question} | ConvertTo-Json -Compress)
    $response.Headers['X-Cache']
    $response.Content
}
Invoke-A3Trace 'miss' $normal
Invoke-A3Trace 'hit' $normal
Invoke-A3Trace 'injection' 'How much does it cost to replace a lost student card?'
((Invoke-WebRequest -UseBasicParsing 'http://127.0.0.1:18034/metrics').Content -split "`n") |
    Select-String 'rahbar_cache_total|rahbar_retrieval_seconds_count|rahbar_generation_seconds_count'
Invoke-A3 logs deploy/a3-cache-api -c api --tail=150 | Select-String $prefix
Invoke-A3 top pods --containers

$traceExport = New-Item -ItemType Directory -Path (Join-Path ([IO.Path]::GetTempPath()) $prefix)
$pod = Invoke-A3 get pods -l 'app=api,validation=cache-invalidation' -o jsonpath='{.items[0].metadata.name}'
Push-Location $traceExport.FullName
try { Invoke-A3 cp -c api "${pod}:/data/traces" ./traces } finally { Pop-Location }
$traceDir = Join-Path $traceExport.FullName 'traces'
python eval/tools/trace_show.py "$prefix-hit" --dir $traceDir
python eval/tools/trace_summary.py --dir $traceDir --last 1h
```

The cache-hit trace links to the request that built the prompt. Finish active
work and end the Service port-forward before testing persistence. Restarting
this Deployment resets its in-memory cache.

```powershell
$oldUid = Invoke-A3 get pod $pod -o jsonpath='{.metadata.uid}'
$oldClaim = Invoke-A3 get pvc a3-traces -o jsonpath='{.metadata.uid}'
$originalFiles = Get-ChildItem -LiteralPath $traceDir -Filter '*.jsonl'
Invoke-A3 rollout restart deployment/a3-cache-api
Invoke-A3 rollout status deployment/a3-cache-api --timeout=90s
$newPod = Invoke-A3 get pods -l 'app=api,validation=cache-invalidation' -o jsonpath='{.items[0].metadata.name}'
if ((Invoke-A3 get pod $newPod -o jsonpath='{.metadata.uid}') -eq $oldUid) { throw 'Pod UID did not change' }
if ((Invoke-A3 get pvc a3-traces -o jsonpath='{.metadata.uid}') -ne $oldClaim) { throw 'Trace PVC changed' }
Push-Location $traceExport.FullName
try { Invoke-A3 cp -c api "${newPod}:/data/traces" ./traces-after } finally { Pop-Location }
foreach ($file in $originalFiles) {
    $copied = Join-Path (Join-Path $traceExport.FullName 'traces-after') $file.Name
    if ((Get-FileHash -LiteralPath $file.FullName).Hash -ne (Get-FileHash -LiteralPath $copied).Hash) {
        throw "Trace changed: $($file.Name)"
    }
}
```

The [live API and trace evidence](../eval/results/a3-k8s-batch-a-2026-11-28/a3-api-observability/README.md)
records readiness, cache provenance, retrieved-injection handling, metrics,
and trace-file persistence. The three-query smoke sample measured about
159m CPU and 94.8 MiB working set for the API and 31.5m CPU and 69.3 MiB for
Chroma. The API CPU request was raised from 100m to 200m after this sample.
Chroma's limits were retained for ingestion phases. The Metrics API had no
samples for completed ingestion pods, so the earlier full-corpus Docker peak
of 1129.8 MiB remains the reference for the 1536 MiB indexer limit. Capture
API, Chroma, and Job resource samples during the future evaluation run to
complete the F5 measurements.

## Earlier isolated API cache-invalidation demonstration

Use one API pod and one worker in `rahbar-a3`, with `RETRIEVER=chroma`,
`CHROMA_HOST=chroma`, `CHROMA_PORT=8000`, `CHROMA_COLLECTION=rahbar-a3`,
`EMBED_MODEL=nomic-embed-text`, and the same reachable Ollama endpoint as
the indexer. Pin `CACHE_BACKEND=memory` for this single-process proof.
`LLM_PROVIDER=stub` can serve a grounded quote for a suitable question
without credentials. Use the configured hosted provider with a namespaced
Secret if the chosen demonstration question needs real generation.
Allow API egress to DNS, Chroma and Ollama. The existing Chroma ingress
policy admits pods labelled `app: api`. Port-forward the A3 API to localhost.

With the same API process and question, record a cited answer with
`X-Cache: miss`, then `hit`. After a controlled index update, confirm the
new index ID and the next `miss`, followed by `hit` on the new answer.
The retriever refreshes the index ID before cache lookup, and the cache
generation changes with that ID. A restarted pod would also have an empty
in-memory cache, so keep the pod and worker running throughout the check.
Use a dedicated A3 Redis service if the acceptance check needs Redis or
multiple API replicas. Full tracing and evaluation can be configured separately.

## F2 evaluation Job and F3 candidate preparation

The evaluation Job is shipped suspended, and the candidate API starts at
zero replicas. The [evaluator handoff](../docs/EVALUATION-JOB.md) defines the
runner's inputs, output layout, and exit codes.

### Prepare before the first cluster run

Use `kubectl kustomize k8s/overlays/a3-candidate` to render the candidate.
It uses its own Service and `a3-traces-candidate` PVC. Build the merged
API as `rahbar-api:a3-eval` with `api/Dockerfile` and the evaluator as
`rahbar-eval:a3` with `eval/Dockerfile` from the repository root. Load both
tags into the RAHBAR Minikube profile before starting either workload.

Populate only `rahbar-a3-candidate` in a separate indexer Job using a
read-only verified Batch B corpus snapshot copied into a separate writable
lake. Use separate state, quarantine, archive, and report paths. Check its
document set, index ID, embedding model, and dimensions. Keep the candidate
collection frozen for all evaluation Jobs in a comparison.

### Candidate snapshot verification exception

The candidate at index `30dc6f07e968` matched all 642 Batch B chunk IDs,
text hashes, metadata, and document versions. Exact vector fingerprint
verification **failed for 72 vectors**. Across eight sampled mismatches,
the largest coordinate difference was `1.49e-8` and the lowest cosine
similarity was `0.9999999999999992`. The Chroma write log matched the export
bytes for five sampled vectors, which points to precision changes in the
cosine index. Four active-only retrieval probes returned the same top-five
IDs in the same order. This exception permits a non-generative smoke test.
The full evaluation and release-gate result remain pending.

### Deploy for controlled validation

When approved for live validation, install the candidate overlay, apply
`eval/handoff/a3-release-gate.configmap.yaml`, and apply `k8s/eval-job.yaml`.
The latter installs the results PVC and network rules alongside the
suspended Job. Start the candidate API only after its image, collection,
and existing `rahbar-a3-hosted` Secret are ready. Verify Service readiness,
non-root storage permissions, and PVC co-location on Minikube before
enabling evaluation.

### Run the reference, candidate, and gate

Both hosted runs read `rahbar-a3-candidate` at index `30dc6f07e968`.
The `a3-hosted-k5` and `a3-hosted-k4` overlays use separate Services,
Deployments, and trace PVCs. Both Deployments start at zero replicas.
They set `HOSTED_SINGLE_ATTEMPT=true`, `CACHE_BACKEND=none`,
`TEMPERATURE=0`, and `LLM_SEED=42`. The evaluator verifies the serving
API's `/readyz` evaluation settings before asking any questions. It pins
the frozen 38-question dataset and a minimum 31-second interval.

Build and load the hosted-evaluation images from the repository root:

```powershell
docker build -t rahbar-api:a3-hosted-eval api
docker build -f eval/Dockerfile -t rahbar-eval:a3-hosted-eval .
minikube -p minikube image load rahbar-api:a3-hosted-eval
minikube -p minikube image load rahbar-eval:a3-hosted-eval
```

Apply the two overlays and the evaluator network policies. On a fresh cluster
the suspended evaluator scaffold can also be applied. If `a3-eval` already
exists, leave it suspended and use the updated template for a fresh Job name.
For each approved run scale only its Deployment
(`a3-cache-api-candidate-k5` or `a3-cache-api-candidate-k4`) to one and wait
for readiness.

For each run or gate, copy the Job resource from `k8s/eval-job.yaml`, set
a unique `metadata.name`, and replace `args` as below before creating it.
Set `spec.suspend: false` only for the approved Job. Keep `backoffLimit: 0`
and `restartPolicy: Never`. The hosted Job reserves the two labels below on
the results PVC before execution. Leave the reservations in place even if a
run fails. The k4 Job requires successful k5 evidence.

| Step | `EVAL_API_URL` / trace claim | Job arguments |
| --- | --- | --- |
| Reference | `http://api-candidate-k5` / `a3-traces-candidate-k5` (scaffold defaults) | `["run", "--label", "hosted-30dc6f07e968-k5", "--top-k", "5"]` |
| Candidate | `http://api-candidate-k4` / `a3-traces-candidate-k4` | `["run", "--label", "hosted-30dc6f07e968-k4", "--top-k", "4"]` |
| Compare | Scaffold mounts can be retained | `["gate", "--baseline", "hosted-30dc6f07e968-k5", "--candidate", "hosted-30dc6f07e968-k4"]` |

The evaluator mounts the candidate trace PVC read-only at `/data/traces`.
It writes fresh run and gate reports to the `a3-eval-results` PVC at
`/data/results`. The delivered C2 ConfigMap exposes `release-gate.yaml`
read-only under `/etc/rahbar/release-gate`. The image entrypoint forwards
gate exit codes directly: `0` for PASS, `1` for FAIL, and `2` for ERROR.
Native results under `eval/results` remain historical evidence. The gate
uses the fresh PVC results, checks index identity, and rejects a comparison
with a different index ID.

For F2, rerun the gate against the same PVC results with a new report name
after an approved threshold edit. For F3, leave the stable Deployment at
its prior revision if the gate rejects the candidate. Before a future
promotion, pin the stable image, collection, and embedding settings in the
pod template or versioned ConfigMaps. Enable a rolling strategy with
`maxUnavailable: 0` and verify capacity for one surge pod. Keep the old
image and collection available for `kubectl rollout undo` and confirm the
restored pins in a fresh trace. Capture live evaluator and indexer Job
resource samples for F5.

### Isolated rollback demonstration

Use a fresh deployment name or a fresh `rahbar-a3` namespace with the A3
pipeline already deployed. The [rollout demo](demos/a3-rollout.yaml) uses
local embeddings, stub generation, and read-only Chroma retrieval.

```powershell
Invoke-A3 create -f k8s/demos/a3-rollout.yaml
$demo = 'deployment/a3-part-f-rag-rollout'
Invoke-A3 rollout status $demo --timeout=110s
Invoke-A3 set env $demo CHROMA_COLLECTION=rahbar-a3-part-f-intentionally-missing
Invoke-A3 rollout status $demo --timeout=110s
Invoke-A3 get endpointslice -l kubernetes.io/service-name=a3-part-f-rag-rollout
Invoke-A3 rollout undo $demo --to-revision=1
Invoke-A3 rollout status $demo --timeout=110s
```

The faulty rollout should exceed its progress deadline while the prior
endpoint remains Ready. If the controller still reports the failed revision
immediately after undo, check that the Deployment's observed generation
has caught up and read the restored rollout status.

Generate a fresh query trace on the restored deployment and pause the demo:

```powershell
$probe = @'
import httpx
reply = httpx.post("http://127.0.0.1:8000/api/ask",
    json={"question": "What CGPA puts a student on academic warning?"},
    headers={"X-Request-ID": "part-f-rollout-after-undo"}, timeout=35)
reply.raise_for_status()
print(reply.json()["request_id"])
'@
$probe | kubectl --context minikube -n rahbar-a3 exec -i $demo -- python -
Invoke-A3 logs $demo --tail=15
Invoke-A3 scale $demo --replicas=0
```

The [Part F evidence index](../eval/results/a3-part-f-2026-11-30/README.md)
records the actual rollback, the restored collection and embedding digest,
and the pending gate-controlled release work.
