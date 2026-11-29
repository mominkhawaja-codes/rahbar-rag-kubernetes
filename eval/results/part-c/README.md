# Part C evidence: `top_k` change experiment and release gate (29 Nov 2026)

One controlled change: `top_k` 5 (baseline) against 4 and 1 (candidates). Index `93481e3de295` (642 chunks),
embedding model `nomic-embed-text`, 38 golden questions, seed 42, prompt `v6`, temperature 0, hosted
`openai/gpt-oss-20b`. Method, thresholds and exit codes: `docs/RELEASE-GATE.md`. All of these are real
measurements; nothing was edited after it was written.

## Where each piece of evidence is

| Level | Baseline `top_k = 5` | Candidate `top_k = 4` | Candidate `top_k = 1` |
| --- | --- | --- | --- |
| B2 module (embedding) | **reused**: `../part-b/suite-20261129T073256Z-B-seed42/run-1/results.json` (not affected by `top_k`) | the same file, reused | the same file, reused |
| B3 component (retrieval) | `b3-topk5/` (rerun with `--top-k 5`) | `b3-topk4/` | `b3-topk1/` |
| B4 end to end | **reused**: `../part-b/suite-20261129T083328Z-B-seed42/run-1/` (two real runs exist; run 1 is the cold one) | `b4-topk4/suite-20261129T102309Z-B-seed42/run-1/`, traces `../../../traces/part-b/20261129T102303Z-B-seed42/` | **not run** (no hosted request spent) |
| Gate report | | `gate/gate-topk4.json` | `gate/gate-topk1.json` |

Also measured for context, not gated: `b3-topk3/` (typo recall@5 0.8857, would be stopped by the typo rule) and
`b3-topk8/` (identical to `top_k = 5`). The Part B evidence (`../part-b/`) is unchanged; B3 is deterministic, so
each setting has one run.

## Gate decisions

| Candidate | Decision | Exit | Why |
| --- | --- | --- | --- |
| `top_k = 4` | **PASS** | 0 | all 11 rules hold (below) |
| `top_k = 1` | **FAIL** | 1 | 3 rules violated on real retrieval evidence; 6 end-to-end rules could not be evaluated because there is no end-to-end run |

Neither is an ERROR: the evidence of both is comparable (same seed, index, embedding model and question set;
`top_k` 5 against 4 and 1). ERROR (exit 2) is reserved for evidence the gate cannot trust.

### `top_k = 4` against the baseline

| Metric | Baseline (5) | Candidate (4) | Needed | |
| --- | --- | --- | --- | --- |
| recall@5 | 0.9429 | 0.9429 | >= 0.9229 | PASS |
| recall@5 with typos | 0.9429 | 0.9143 | >= 0.8929 | PASS |
| MRR | 0.8143 | 0.8143 | >= 0.7643 | PASS |
| grounded answer rate | 0.8286 | 0.9143 | >= 0.7786 | PASS |
| abstention correctness | 1.0 | 1.0 | >= 1.0 | PASS |
| faithful rate (proxy) | 1.0 | 0.9688 | >= 0.90 | PASS |
| unfaithful rate (proxy) | 0.0 | 0.0 | <= 0.05 | PASS |
| citation rejection rate | 0.1471 (5 of 34) | 0.0588 (2 of 34) | <= 0.1971 | PASS |
| p95 latency (s) | 2.1907 | 2.3279 | <= 3.5 | PASS |
| embedding gap, determinism | 0.3798, 0.0 | same file | | PASS (reused) |

Also observed (not gated): expected answer found 0.8000 against 0.7143; false abstention 0.0857 against 0.1714;
citation validity 1.0 in both (by construction); latency p50 1.78 s against 1.86 s; generation p50 1205 ms against
1282 ms; retrieval p50 550 ms against 555 ms.

### `top_k = 1`

Violated: recall@5 0.6857 (needs 0.9229), recall@5 with typos 0.6857 (needs 0.8929), MRR 0.6857 (needs 0.7643).
Not evaluable (metric missing): grounded answer rate, abstention correctness, both faithfulness rules, citation
rejection rate, p95 latency. The decision is FAIL because of the three violations alone; the report lists the two
groups separately (`violated_rules`, `missing_evidence_rules`).

## Checks on the `top_k = 4` run (from its saved traces)

38 requests, 38 traces, all with `pipeline.top_k = 4` and exactly 4 retrieved passages; provider `hosted`,
`openai/gpt-oss-20b`, seed 42, temperature 0, cache `skip` (none cached); index `93481e3de295`, 642 chunks, the
same embedding model digest; 0 request errors, 0 generation failures; the summary's `index_id` is filled from the
traces. Outcomes: 32 answered, 4 abstained (q02 and the three unanswerable ones), 2 `citation_failed` (q05, q10).

## What the PASS does and does not show

- It shows that, on this golden set and seed, `top_k = 4` stays inside every threshold. It does **not** show that
  4 is better than 5, and the gate does not claim it.
- The baseline and the candidate are one run each. In Part B the same configuration swapped 4 of 38 outcomes
  between two runs (q12, s02, s11, h07), all of them citation rejections. The candidate differs from baseline
  run 1 on five questions: q13, q19, s11 and h07 were rejected there and answered here, q05 was answered there and
  rejected here. That is the size of the run-to-run variation, so the higher grounded rate (0.9143 against 0.8286)
  and the lower rejection rate (0.0588 against 0.1471) are within what repeating the baseline can produce.
  q13 and q19 were rejected in both baseline runs, which is suggestive, not proof.
- The expected saving did not appear: p95 latency is 0.14 s higher (2.33 s against 2.19 s), p50 and generation
  p50 slightly lower. A single run each; no conclusion either way.
- Faithfulness 0.9688 is 31 faithful and 1 uncertain of 32. The uncertain one is q19: "Attendance is not
  optional." is flagged because its negation is not in the cited text. The proxy is coarse (`docs/EVALUATION.md`).
- Citation validity (1.0) cannot show the rejected answers; the rejection rate does.
- The `top_k = 1` FAIL rests on retrieval evidence only. No end-to-end run was made for it.
- The candidate run's `git_commit` (15cfbb2) is the commit the tree was based on; the `--top-k` code that produced
  it is committed with this evidence.
