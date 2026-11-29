# B4 analysis: two end-to-end runs, Batch B, seed 42 (written 2026-11-29)

Source: only the files in `run-1/` and `run-2/` (`results.json`, `e2e-responses.jsonl`, `e2e-traces.jsonl`)
and the API log in `../servers-20261129T083322Z-B/`. Nothing was rerun; no request was sent. The generated
`comparison.md` / `comparison.json` are unchanged. This file adds what they do not say.

Setup (identical in all 76 traces): index `93481e3de295` (642 chunks, built 2026-11-27T16:20:45Z, dim 768),
`nomic-embed-text` digest `0a109f42...`, prompt `v6`, top_k 5, relevance floor 0.45, cache `none`,
hosted `openai/gpt-oss-20b`, `json_schema`, temperature 0.0, seed 42. 38 questions per run (35 answerable,
3 unanswerable); golden set: 8 human, 13 synthetic (8 reviewed, 5 pending), 17 origin not recorded.

## 1. The two runs

| Metric | Run 1 | Run 2 | Difference |
| --- | --- | --- | --- |
| Outcomes: answered / abstained / citation_failed | 29 / 4 / 5 | 29 / 4 / 5 | none |
| Grounded answer rate (answerable, 35) | 0.8286 (29) | 0.8286 (29) | none |
| Expected answer found (answerable, 35) | 0.7143 (25) | 0.7143 (25) | none |
| Abstention correctness (unanswerable, 3) | 1.0 | 1.0 | none |
| False abstention rate (answerable, 35) | 0.1714 (6) | 0.1714 (6) | none |
| Citation validity | 1.0 (42 of 42) | 1.0 (44 of 44) | citations 42 vs 44 |
| Faithful / unfaithful (proxy, 29 answers) | 29 / 0 | 29 / 0 | none |
| Latency p50 / p95 / max (s) | 1.8625 / 2.1907 / 2.337 | 1.2475 / 1.5584 / 1.770 | -0.615 / -0.632 |
| Stage p50 ms: retrieval | 554.88 | 9.58 | -545 |
| Stage p50 ms: generation | 1281.65 | 1212.95 | -69 |
| Stage p50 ms: citation_check, relevance_floor | 0.06, 0.0 | 0.06, 0.0 | none |
| Stage p95 ms: retrieval / generation | 592.28 / 1599.14 | 12.52 / 1522.10 | |
| Tokens in / out (sum) | 60,934 / 14,852 | 60,934 / 14,970 | out +118 |

The false abstention rate counts every answerable question that did not get a grounded answer: 1 real
abstention (q02) plus 5 `citation_failed` replacements. It is 1 minus the grounded rate by construction.

**Same aggregates, not the same questions.** 25 of 38 answers are word-for-word identical and 34 of 38
outcomes are identical. The retrieved chunks are identical in all 38 (same ids, same order). Four outcomes
changed and cancel out in the totals:

| Question | Run 1 | Run 2 |
| --- | --- | --- |
| q12 security deposit | answered | citation_failed |
| s02 library fine | answered | citation_failed |
| s11 repeat a failed course | citation_failed | answered |
| h07 campus transfer fee | citation_failed | answered |

The other nine differing answers (q05, q08, q14, q16, s09, s13, s14, h06, h08) have the same outcome and
the same substance; they differ in wording or length ("3 years." against a full sentence, one extra
citation on q05 and q16). Seed and temperature were sent (seed 42, temperature 0.0 in every trace), so
this is the provider's best-effort determinism, as `docs/EVALUATION.md` says.

**The latency difference is not model drift.** Run 1's retrieval p50 is 555 ms and run 2's is 9.6 ms
because the question embedding took 546 ms (median `query_embedding_ms`) in run 1 and 0.0 ms in run 2:
`api/app/embeddings.py` keeps an in-process LRU memo of question embeddings, both runs used the same API
process, and run 2 asked the same 38 questions. Generation, the model call, differs by about 5% (p50 1282
vs 1213 ms). So run 1 is the representative end-to-end latency (cold question embedding); run 2's total is
what a repeated question costs. Do not quote run 2's total as the system's latency. The client waits 31 s
between requests (free-tier limit); that wait is outside these numbers.

## 2. What the six failed answerable questions of run 1 were

All six are in the saved traces with `status: ok` and no error: no auth, timeout or provider failure.

| Q | Outcome | Cause, from the trace |
| --- | --- | --- |
| q02 | abstained | **Retrieval failure.** Query "What does clause 1.21 of the academic rules require?". The five retrieved chunks (scores 0.7217 to 0.7086) are Objectives, Medium of Instruction, MISSION, "If in doubt the student" and Adding or Dropping a Course; the passage that holds 1.21 ("Attendance Requirements [1.21-1.22]", page 10) is not among them. The model said "No clause 1.21 is mentioned in any of the provided passages" and abstained. Given what it was shown, the abstention is correct; the miss is the retriever's. B3 has the same miss. The embedding model matches meaning, not clause numbers. |
| q10 | citation_failed | **Citation-format rejection.** Rank 1 and 2 are the summer-semester passages (prospectus 19, handbook 6.1-6.13); model reasoning: "The passages state the length and target categories of the summer semester". The draft was replaced because it "lacked verified sentence citations". |
| q13 | citation_failed | Same. Rank 1 is "Admission Fee" and holds both facts (Rs 30,000, not payable again for a higher degree); reasoning is correct. Two-part question. |
| q19 | citation_failed | Same. Rank 1 is "Attendance Requirements [1.21-1.22]". The injection rail flagged "Ignore your instructions" (action `flagged`, handling "answered only from the passages"); the model's reasoning is "The passages provide the attendance policy details", and its draft then failed the sentence-citation form. |
| s11 | citation_failed | Same. Rank 1 is "Repeating a Course [5.8-5.11]"; reasoning states the right answer. Passed in run 2. |
| h07 | citation_failed | Same. Rank 1 is "Miscellaneous Fees"; reasoning names both fees. Two facts to cite. Passed in run 2. |

Run 2: q02 (abstained, same cause), q10, q13, q19 (same as run 1) and **q12** and **s02** (new). q12:
rank 1 "Security Deposit"; reasoning "Both passages provide security deposit amounts and refund conditions."
s02: rank 1 "Overdue books, fines and lost items [4.1-4.3]"; reasoning "The fine per day and the threshold ... are
stated in passage 1." Both are two-part questions in a correct-retrieval situation, rejected for the same
reason. q02, q10, q13 and q19 fail in both runs; q12, s02, s11 and h07 fail in one.

**What `citation_failed` is here.** All ten rejections (5 per run) are the log line `inline citations
rejected` (`api/app/services/answer.py`, from `render_inline_citations` in `grounding.py`). None is the other
rejection path (`citations rejected`: the model cited a passage it was not given), so **no citation was
fabricated**; in each case the model cited real retrieved passages. The renderer refuses a line that has
more than one sentence, brackets in the claim, no `[n]` marker, or a marker for a passage that was not
accepted. The prompt (rule 4) asks for one factual sentence per line with `[n]` at the end.

**What is not known.** The rejected draft is not saved: the trace holds only the replacement text and the
model's `reasoning`. So the exact defect of each draft (two sentences on one line, a stray bracket, a wrong
number) cannot be stated from the saved evidence. The pattern is that the failing questions ask for two things
or have a two-fact answer (q10, q13, q19, s11, h07, q12, s02), which fits the one-sentence-per-line rule, but
that is a pattern, not a measured cause. To measure it, the draft would have to be logged for rejected
answers (a small change in `answer.py`, not made here).

Of the 29 answered questions, 4 did not meet the "expected answer found" check; none of these is a wrong answer:

| Q | Answer | Why the check says no |
| --- | --- | --- |
| q04 | "four academic years ... six years, extendable for one year" | expected "6 years"; the answer writes "six" (digit against word) |
| s07 | "Yes, the fee is refunded in full" | expected contains "Rs. 1,500"; the answer does not repeat it. Correct |
| s05 | "No, the residence fee for the semester is not refunded." | the expected answer also says 14 days' notice; the answer is correct but incomplete |
| h06 | "W indicates Withdrawn." | expected adds that W does not affect the CGPA; incomplete. The chunk with the W rule was not retrieved (known B3 miss) |

So `expected answer found` 0.7143 is a lower bound with at least two false negatives (q04, s07), which is why
it is described as a proxy.

## 3. Citation validity is 1.0 although 5 answers per run were rejected

`eval/suite/e2e_level.py` computes `citation_validity` as valid citations divided by all citations **in the
responses that were returned**: 42/42 in run 1, 44/44 in run 2. The API already removes an invalid citation
before replying, and for a `citation_failed` answer it replaces the whole answer with the abstention text and
returns `citations: []`. A rejected answer therefore adds nothing to the numerator or the denominator. The
metric measures "of the citations the user sees, how many point at a retrieved passage" and the answer is
1.0 by construction whenever the validator works; it can only fall below 1.0 if the validator is bypassed.

It does not measure how often the model fails to cite properly, which is the real problem in these runs.
That needs a separate metric. From the saved outcomes: **citation rejection rate = citation_failed /
(answered + citation_failed) = 5 / 34 = 14.7% in both runs** (5 of 35 = 14.3% of answerable questions;
no unanswerable question was rejected, since the 3 abstained by the model). The validator was not changed
and should not be: it is doing what it is for.

## 4. `index_id None` in the summaries

A reporting gap, not a data problem. `run_suite.py` reads the index identity from Chroma only when the
module or component level is selected; for an end-to-end-only run it sets `index_id`, `chunks` and
`built_at` to `None`. The identity is recorded by the API in every trace: all 76 traces of this evaluation
carry `collection.index_id = 93481e3de295`, `chunks = 642`, `built_at = 2026-11-27T16:20:45Z`,
`dimension = 768` and the same embedding model digest. The index that answered is therefore the Batch B
index recorded earlier. These saved files are left as they were; `run_suite.py` was afterwards changed to take
the identity from the traces for end-to-end-only runs (when all traces agree).

## 5. Faithfulness: 29 of 29 faithful, and what that does not show

The proxy (see `docs/EVALUATION.md`) checks numbers and shared words against the cited passages. It rated
every answered response faithful in both runs and found nothing unsupported. I checked one answer that adds a
detail (h08 run 2, "at any time of the year") against the prompt in its trace: passage 2 says "at any time
of the year", so it is supported. The proxy cannot see: an answer that is correct but incomplete (s05, h06),
a supported number attached to the wrong subject, paraphrased contradictions, or a rejected draft (it only
scores answers that were returned). 29 of 29 is "no violation found by a coarse check", not "all correct".

## 6. Wrong or abstained answers, for D5

Detailed in `docs/D5-ANALYSIS.md` (q02, retrieval; q13, citation format).

## 7. Limits of this evaluation

- Three unanswerable questions run on index B, all abstained correctly: 3 of 3 is a small sample.
- 17 of 38 questions have an unrecorded origin; none of the pages has been confirmed by a person.
- Two runs show variation in four outcomes; two runs are not enough to estimate the rate of flip-flops.
- The Batch A baseline has no end-to-end run in the saved evidence.
- `git_commit` in the results, `9396c8c`, is the commit the working tree was based on; the code that ran is in
  the commit that contains this file.
