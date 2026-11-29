# Part C: one change, and the release gate

Assignment 03, C1 and C2 (native Python). The Kubernetes roll-out (C3, F2, F3) is Rafay's; the
interface for it is at the end.

## C1: the one change is `top_k`

`top_k` is how many retrieved passages go into the prompt (`TOP_K`, default 5, `api/app/config.py`).
It is the only variable that differs between baseline and candidate. The index (`93481e3de295`, 642 chunks),
embedding model (`nomic-embed-text`), golden set (38 questions), seed (42), prompt (`v6`), temperature (0)
and generation model are the same.

**It really changes what the model sees.** The API retrieves `k=settings.top_k` passages and builds the prompt
from them (`api/app/services/answer.py`). The suite checks this instead of trusting a label:
`run_suite.py --top-k N` makes the component level retrieve exactly N passages, and at the end-to-end level it
compares N with the `pipeline.top_k` in every trace and records how many passages each request retrieved
(`e2e.top_k_observed`, `e2e.passages_retrieved_per_request`). A mismatch is a problem and the run fails.
`scripts/run_part_b_native.py --top-k N` sets `TOP_K=N` for the API and passes the same N to the suite.

| Level | What the change touches | How it is handled |
| --- | --- | --- |
| B2 module (embedding) | nothing: top_k does not enter the embedding model | the baseline's B2 is reused for the candidate and the gate report says `reused_levels: [module]`. The module rules still run, so a candidate that did change the embedding would be caught |
| B3 component (retrieval) | the number of passages retrieved | rerun for each setting with `--top-k N`. Recall@5 of a run with N < 5 is recall within N, as production would give |
| B4 end to end (answers) | the passages the model reads, the prompt length, the latency | one hosted run per candidate |

The Part B B3 retrieved 10 passages (a measurement setting). The production setting is 5, so the baseline for
C1 is a B3 rerun with `--top-k 5`. Its recall figures equal the Part B ones; its MRR is 0.8143 against 0.8175
because a hit at rank 6 to 10 no longer counts. The Part B evidence is unchanged.

### Settings, and what is already known (local B3, no hosted calls)

| top_k | recall@3 / @5 | MRR | recall@5 with typos | MRR with typos | Retrieval alone against the gate |
| --- | --- | --- | --- | --- | --- |
| **5 (baseline)** | 0.9429 / 0.9429 | 0.8143 | 0.9429 | 0.7938 | |
| 1 | 0.6857 / 0.6857 | 0.6857 | 0.6857 | 0.6857 | fails recall@5, typo recall@5, MRR |
| 3 | 0.9429 / 0.9429 | 0.8143 | 0.8857 | 0.7810 | fails typo recall@5 (drop 0.0572 > 0.05) |
| **4** | 0.9429 / 0.9429 | 0.8143 | 0.9143 | 0.7881 | holds |
| 8 | 0.9429 / 0.9429 | 0.8143 | 0.9429 | 0.7938 | holds; identical to 5, only more tokens |

Results are in `eval/results/part-c/b3-topk<N>/`: seed 42, one run each (Part B showed B3 is deterministic).

Chosen candidates:

- **Candidate that should fail: `top_k = 1`.** One passage cannot hold a two-part answer or survive a typo; retrieval
  alone already loses almost a third of the answerable questions.
- **Candidate that may pass: `top_k = 4`.** It gives the model one passage less (a shorter prompt, lower cost and
  latency) and retrieval holds. Whether it passes is decided by the end-to-end run, not assumed.
  `top_k = 3` was measured too and is stopped by the typo rule: evidence of a threshold biting, not a demo.
  `top_k = 8` adds nothing retrieval-wise and is not worth a hosted run.

The thresholds were written before these B3 numbers were known and were not changed after.

## C2: the release gate

`eval/release-gate.yaml` (thresholds, each rule with its reason) and `eval/release_gate.py` (the gate).

```
python eval/release_gate.py --config eval/release-gate.yaml \
    --baseline  <b3 results.json> <b4 results.json> <b2 results.json> \
    --candidate <b3 results.json> <b4 results.json> <b2 results.json> \
    --report eval/results/part-c/gate-<name>.json
```

Each side is a list of `results.json` files written by `run_suite.py`; every level is taken from the first file
that has it. Giving the same file to both sides (the B2 file) is how a level is reused.

| Rule | Level | Threshold | Why |
| --- | --- | --- | --- |
| recall@5 | component | may drop at most 0.02 | the assignment's example; one lost question of 35 is 0.029, so none may be lost |
| recall@5 with typos | component | at most 0.05 | noisier, so looser; two lost questions fail |
| MRR | component | at most 0.05 | rank quality (baseline 0.81) |
| grounded answer rate | e2e | at most 0.05 | baseline 0.8286; one more failure (0.029) is tolerated, two (0.057) are not |
| abstention correctness | e2e | not below baseline | required by the assignment; baseline 1.0 on 3 questions |
| faithful rate (proxy) | e2e | at least 0.90 | baseline 1.0; not 1.0 because the proxy is coarse |
| unfaithful rate (proxy) | e2e | at most 0.05 | one unsupported answer in 29 is 0.034 |
| citation rejection rate | e2e | at most baseline + 0.05 | baseline 5 of 34 = 0.147. Citation validity is 1.0 by construction and cannot show rejections |
| p95 latency | e2e | at most 3.5 s | baseline p95 2.19 s on a cold run; about 1.6 times |
| embedding gap, determinism | module | gap drop at most 0.01; determinism at most 1e-6 | the embedding must still separate paraphrases and be deterministic |

Rules are `max_drop`, `max_increase`, `min` and `max`; a drop exactly equal to the limit passes. A rule whose
metric is missing from the evidence **fails** (`required: true`, the default), or is skipped only when
`required: false` is set explicitly. The citation rejection rate is computed from the saved outcomes:
`citation_failed / (answered + citation_failed)`.

### Exit codes and evidence that is refused

| Exit | Decision | Meaning |
| --- | --- | --- |
| 0 | PASS | every rule holds |
| 1 | FAIL | a rule is violated, or a required metric is missing |
| 2 | ERROR | the evidence or configuration cannot be trusted: unreadable file, not a `run_suite.py` result, stub data, a run with problems, failed or cached answers, a different seed, embedding model, index id, question set or end-to-end question list, top_k not recorded or not changed, or an invalid configuration (unknown key, bad rule, negative value) |

A report is written whenever the path is writable, and an unwritable report path never turns a failure into a
pass. It records the decision, every check (baseline, candidate, threshold, limit, reason), the files used with
their SHA-256, the configuration and its hash, and which levels were reused. Index id and top_k come from the
results or, for the Part B end-to-end results that printed `index_id None`, from the `e2e-traces.jsonl` beside them.

## Interface for the Kubernetes Job (Rafay)

- Command: `python eval/release_gate.py --config /config/release-gate.yaml --baseline ... --candidate ... --report /data/results/gate.json`. The Job's status follows the exit code (0 succeeded, non-zero failed).
- `eval/release-gate.yaml` is the content of a ConfigMap key. Changing a value (for example the p95 latency limit) changes the decision without rebuilding the image; a unit test shows it.
- Needs Python with PyYAML and the `eval/` folder; no network, no model. The results to compare come from `run_suite.py` runs (`--top-k N`, `--results-dir`), with the candidate's API started with `TOP_K=N` and its own collection name.
- The candidate evaluation itself: `python eval/run_suite.py --index B --levels component,e2e --top-k N --trace-dir <TRACE_DIR> --api <candidate service> --min-request-interval 31`.

## Results (29 Nov 2026)

Evidence, per level and per candidate, with the exact files: `eval/results/part-c/README.md`. Decisions:

| Candidate | Decision | Exit | Report |
| --- | --- | --- | --- |
| `top_k = 4` (baseline 5) | **PASS** | 0 | `eval/results/part-c/gate/gate-topk4.json` |
| `top_k = 1` (baseline 5) | **FAIL** | 1 | `eval/results/part-c/gate/gate-topk1.json` |

- **Baseline** `top_k = 5`: B2 reused from Part B (not affected by `top_k`), B3 rerun with `--top-k 5`
  (`b3-topk5`), B4 reused from Part B run 1 (`top_k = 5` in its traces).
- **`top_k = 4`:** B2 reused, B3 `b3-topk4`, B4 a genuine hosted run (38 questions, all traces `top_k = 4` with exactly 4
  passages, hosted provider, no cached answers, no failures). All 11 rules pass: recall@5 0.9429 (0.9429), typo
  recall@5 0.9143 (0.9429), MRR 0.8143 (0.8143), grounded 0.9143 (0.8286), abstention 1.0 (1.0), faithful 0.9688,
  unfaithful 0.0, citation rejection 0.0588 (0.1471), p95 2.33 s (limit 3.5 s, baseline 2.19 s).
- **`top_k = 1`:** FAIL from three genuine quality violations on real retrieval evidence (recall@5 0.6857, typo
  recall@5 0.6857, MRR 0.6857). The six end-to-end rules could not be evaluated because no end-to-end run exists for
  it; the gate counts a missing required metric as a failure, and the report separates the two groups
  (`violated_rules`: 3, `missing_evidence_rules`: 6). It is **not** an ERROR: the evidence is comparable. This FAIL
  would stand with an end-to-end run added, since the retrieval violations alone decide it.
- The gate was run unchanged: no threshold, metric or validation was modified between measuring and deciding. The only
  gate change after the first version is the added `violated_rules` / `missing_evidence_rules` report fields
  (the decision logic is the same; tested).

### Limits

- A PASS means "inside the thresholds on this golden set and seed", not "better". Baseline and candidate are single
  runs, and Part B showed 4 of 38 outcomes flipping between two runs of one configuration (citation rejections), so
  the candidate's higher grounded rate (0.9143 against 0.8286) and lower rejection rate are within that variation.
  Latency did not improve (p95 2.33 s against 2.19 s). The gate has no noise model; repeating the candidate run
  would be the way to tighten the evidence.
- Faithfulness is the rule-based proxy; the candidate's 0.9688 is 31 faithful and 1 uncertain (q19, a negation the
  proxy cannot match), see `docs/EVALUATION.md`.
- Three unanswerable questions make abstention correctness a coarse rule: it can only be 1.0, 0.67, 0.33 or 0.
- The baseline B4 and B2 files come from Part B (Part B B2 ran on a 39-question golden set, which does not affect B2).
- Not done here (Rafay): the Kubernetes Job, the ConfigMap, the second Deployment, rollout and rollback (C3, F2, F3).
