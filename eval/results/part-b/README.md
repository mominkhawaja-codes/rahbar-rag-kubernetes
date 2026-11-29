# Part B evidence index (Batch B, seed 42)

Every folder here, what it is, and whether it counts. Times are the UTC stamps in the folder names
(29 Nov 2026). "Counts" means it is a result to report; the rest is kept as evidence of how we got there.

| Folder | What it is | Counts as |
| --- | --- | --- |
| `suite-20261129T073256Z-B-seed42/` (+ `servers-20261129T073254Z-B/`) | B2 module and B3 component, two runs, real Ollama and Chroma, no generation. Identical in both runs. **Golden set of 39 questions for B (s06 still live; s06 was rejected afterwards).** | **Completed real evaluation: B2** (the golden set does not affect B2). **B3 here is historical**, superseded by the 38-question rerun below |
| `suite-20261129T094421Z-B-seed42/` | B3 component only, two runs, **final golden set of 38 questions for B**, seed 42, real Ollama and Chroma (index `93481e3de295`), no generation, no B2. Identical in both runs, question by question. | **Completed real evaluation: final B3** |
| `../part-b-h06-alternative-evidence/` | Targeted B3 rerun after adding alternative evidence for h06; README inside. Same numbers, h06 still a miss. | Supporting check |
| `suite-20261129T083328Z-B-seed42/` (+ `servers-20261129T083322Z-B/`, `../../../traces/part-b/20261129T083322Z-B-seed42/`) | B4 end to end, **two runs of 38 questions**, hosted Groq `openai/gpt-oss-20b`, 0 request errors, 0 generation failures, 0 cached answers. `analysis.md` is the written analysis; `comparison.md` is generated. | **Completed real evaluation: B4** |
| `suite-20261129T083122Z-B-seed42/` (+ `servers-20261129T083116Z-B/`, traces `...083116Z...`) | One question (h01) end to end, to prove the key and the hosted path before the full run. Answered, cited. | Preliminary smoke test, not a result |
| `servers-20261129T074923Z-B/` | First hosted attempt: the API stopped within seconds. No traces, no results. | Failed attempt |
| `servers-20261129T075148Z-B/` + traces `...075148Z...` (22 traces) | Second hosted attempt: Groq returned HTTP 401 on all 22 requests (`generation_failed`, "hosted LLM returned HTTP 401"); stopped by hand at s05. Not scored. | **Failed authentication attempt** (cause: the key was rejected; the launcher now checks the key first and stops after 3 failures) |
| `../part-b-smoke/` | 28 Nov implementation checks of B2 and B3 with an unreviewed golden set; README inside. | Preliminary, not a result |

`servers-<time>/` holds the Chroma and API logs of each launch, `traces/part-b/<run>/` the per-request traces.
No API key appears in any saved file (searched for the key shape and, at run time, for the exact key).

## Final B3 (38 questions, seed 42, two identical runs) against the historical 39-question B3

| B3 metric | Historical (39, with s06) | Final (38) |
| --- | --- | --- |
| Answerable questions scored | 36 | 35 |
| recall@3 / recall@5 | 0.9444 / 0.9444 | 0.9429 / 0.9429 |
| MRR | 0.8225 | 0.8175 |
| nDCG@5 | 0.8522 | 0.8479 |
| With typos: recall@3 / recall@5 | 0.8889 / 0.9444 | 0.8857 / 0.9429 |
| With typos: MRR / nDCG@5 | 0.7995 / 0.8362 | 0.7938 / 0.8315 |

Typos cost recall@3 0.0572, MRR 0.0237 and nDCG@5 0.0164, and none at recall@5. The two misses are q02 (clause
number only) and h06 (the W definition is not retrieved). Hard questions: recall@5 1.0 (11); standard: 0.8571 (7).
s06 was a hit, so removing it lowers every figure slightly.

## Headline results of the B4 runs (details in `suite-20261129T083328Z-B-seed42/analysis.md`)

| Metric | Run 1 | Run 2 |
| --- | --- | --- |
| Grounded answer rate (answerable, 35) | 0.8286 | 0.8286 |
| Expected answer found (proxy) | 0.7143 | 0.7143 |
| Abstention correctness (3 unanswerable) | 1.0 | 1.0 |
| False abstention rate | 0.1714 | 0.1714 |
| Citation validity (of returned citations) | 1.0 (42/42) | 1.0 (44/44) |
| Citation rejections (answers replaced) | 5 of 34 attempted | 5 of 34 attempted |
| Faithful by rule-based proxy | 29 of 29 | 29 of 29 |
| Latency p50 / p95 (s) | 1.86 / 2.19 | 1.25 / 1.56 |

Read with care:

- The aggregates match but 4 question outcomes swapped between runs (q12, s02 failed only in run 2; s11, h07
  only in run 1); 25 of 38 answers are word-for-word identical.
- Run 2's latency is lower because the API memoised the question embeddings (retrieval p50 555 ms to 9.6 ms);
  run 1 is the representative figure.
- Citation validity is 1.0 by construction; the real problem is the 5 rejected answers (14.7%).
- The two B4 summaries print `index_id None` (end-to-end-only runs did not read Chroma). Those files are
  unchanged; the traces carry `93481e3de295` (642 chunks) in all 76 requests. `run_suite.py` now reads the
  identity from the traces for future end-to-end-only runs and records `index_identity_from`.
- The first B3 (39 questions) included s06, a duplicate of h03 that was rejected afterwards. The final B3 and
  B4 both use the same 38 questions. Final B3 against the historical one: only s06 left the set; every other
  question retrieved the same chunks and scored the same, so the aggregates moved only through s06
  (see the table above).
- `git_commit` in the results files is the commit the working tree was based on (9396c8c); the suite code that
  produced them is committed together with this evidence, so use the commit that contains this README.
