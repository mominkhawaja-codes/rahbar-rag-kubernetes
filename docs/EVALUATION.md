# Part B: golden set and three-level offline evaluation

Assignment 03, Part B (paper 4.2.5, Table 1). Everything here runs natively against the
indexes built and preserved in Part A; nothing is re-indexed.

| Level | What it measures | Code | Needs |
| --- | --- | --- | --- |
| B1 golden set | 25+ questions with ground truth, provenance and review state | `eval/golden.jsonl`, `eval/golden_tool.py`, `eval/suite/golden.py` | nothing |
| B2 module | embedding model alone: paraphrase vs unrelated cosine and gap, ms per chunk, determinism | `eval/suite/module_level.py`, `eval/embedding_pairs.yaml` | Ollama, Chroma |
| B3 component | retrieval alone: recall@3, recall@5, MRR, nDCG@5, and the same with seeded typos | `eval/suite/component_level.py` | Ollama, Chroma |
| B4 end to end | the real API: grounded answers, citation validity, abstention, faithfulness proxy, latency p50/p95 and per stage | `eval/suite/e2e_level.py` | API (+ its `TRACE_DIR`), Groq key |

`eval/run_suite.py` runs any subset with one command; `scripts/run_part_b_native.py` starts the
right servers on this laptop and calls it. `eval/golden.yaml` and `eval/run_eval.py` are
unchanged: CI and the Assignment 02 gate keep using them.

## B1: the golden set

`eval/golden.jsonl`, one question per line: `id`, `question`, `expected_answer`, `answerable`,
`evidence` (`document`, `page`, `section`, `page_note`, `page_verified`), `type`, `difficulty`,
`hard_reason`, `origin` (`human`, `synthetic` or `null`), `author`, `review` (`status`,
`reviewer`, `date`, `note`), `applies_to` (`A`, `B` or both), `source`. An evidence item may
list `alternatives` (`document`, `section`, `page`): other passages that state the same answer.
A retrieved chunk is relevant if it matches the item or one of its alternatives, and the item
still counts once. Give an alternative the section that actually states the answer (h06 uses
`grading-page.html`, "Letter Code Interpretation", not the whole document).

What it holds now:

- **q01 to q19** are `eval/golden.yaml` converted without changing question, expected answer,
  type or answerability. Their origin was never recorded, so `origin` is `null`; only someone who
  knows who wrote them should change it. Their pages come from the indexed chunks' own metadata
  and are marked unverified; q10's clause matches two pages (28 and 49), so its page is `null`
  with both candidates listed. q17 and q18 (hostel fee, hostel curfew) apply to index A only:
  Batch B adds a hostel policy, so their expected behaviour on B is for a reviewer to decide
  (and is part of the Part E3 drift).
- **s01 to s14** are synthetic candidates drafted by an AI assistant from named indexed passages
  (`source` gives the chunk id): 9 Batch B questions, 2 Batch A, and 3 unanswerable ones whose
  topics (parking, laptop loans, a swimming pool) occur in none of the 642 chunks. As of
  29 Nov 2026: s06 is rejected (duplicate of h03); 8 candidates are approved with a reviewer
  and date; s01, s03, s05, s08 and s13 are still pending.
- **h01 to h08** are human-written (Momin h01 to h04, Rafay h05 to h08).
- **Not yet done by people:** no page has been confirmed by a person (`page_verified` is
  false everywhere), q10's page is open, and the origin of q01 to q19 is unrecorded.

`python eval/golden_tool.py validate` lists each requirement as MET or PENDING (exit 0 only
when all are met), and says how many of the counted questions are still unreviewed candidates.

### Writing and reviewing questions (Momin and Rafay)

Serve an index first so the tool can show passages and find pages (any Chroma on a copy, e.g.
`E:\tools\chroma-venv\Scripts\chroma.exe run --path E:\rahbar-a3-work\batch_b\chroma --port 8000`).

```
python eval/golden_tool.py evidence "residence fee"   # where a phrase is: document, page, clause
python eval/golden_tool.py add                        # write your own question (origin human)
python eval/golden_tool.py review                     # approve, edit or reject the s.. candidates
python eval/golden_tool.py pages                      # confirm or correct the derived pages
python eval/golden_tool.py validate
```

- `add` asks for your name, the question, the expected answer, and for each supporting passage
  the document file name, the page you read it on and the clause. Write the question yourself,
  from the source document, before looking at what the system answers. At least 8 are needed
  across the group; aim for what the set lacks: unanswerable questions, paraphrased or
  multi-passage ones, and Batch B ones.
- `review` shows each pending candidate with its passage. Approve only after reading the passage
  and checking the expected answer; edit if the wording or answer is wrong; reject if it is not
  a fair question. Your name and today's date are recorded. At least 8 must be reviewed.
- Every action saves at once; you can stop with `q` and continue later.

## Running the evaluation

On this laptop, with the repository's Python (it has uvicorn and the API's dependencies):

```
# B2 + B3 on Batch B (no key, about 2 minutes)
.\.venv\Scripts\python.exe scripts\run_part_b_native.py --index B --levels module,component

# all three levels, twice with the same seed (asks for the Groq key, hidden)
.\.venv\Scripts\python.exe scripts\run_part_b_native.py --index B --levels module,component,e2e --seed 42 --repeat 2

# the Batch A baseline instead of Batch B
.\.venv\Scripts\python.exe scripts\run_part_b_native.py --index A --levels module,component
```

- **Selecting the index.** `--index B` serves `E:\rahbar-a3-work\batch_b\chroma` (Batch A +
  Batch B, 642 chunks) and uses the questions with `B` in `applies_to`. `--index A` serves a copy
  of `E:\rahbar-a3-work\baseline_batch_a\chroma` (612 chunks) made once at
  `E:\rahbar-a3-work\eval_batch_a\`, so the preserved baseline is never opened by a server.
- **The Groq key.** Typed at a hidden prompt, or taken from `LLM_API_KEY` if set in that shell.
  It is passed only to the API process; afterwards every saved file is searched for it.
- **Evaluation settings of the API (this run only).** `CACHE_BACKEND=none` (no cached answers;
  the suite fails if any answer reports `cached`), `TEMPERATURE=0`, `LLM_SEED=<seed>`,
  `TRACE_DIR=traces/part-b/<run>`. Production defaults are unchanged: without `LLM_SEED` no seed
  is sent.
- **Time.** End to end uses the hosted model at one request per 31 s (the free tier), so about
  15 minutes per run for the Batch B questions; `--repeat 2` doubles it.

`eval/run_suite.py` directly, against servers you started (or in the Kubernetes evaluation
Job), takes the endpoints from flags or the environment: `CHROMA_HOST`, `CHROMA_PORT`,
`CHROMA_COLLECTION`, `EMBED_MODEL`, `OLLAMA_URL`, `EVAL_API_URL`, `EVAL_TRACE_DIR`,
`EVAL_RESULTS_DIR`:

```
python eval/run_suite.py --index B --levels component --seed 42 --chroma-port 8000
python eval/run_suite.py --index B --levels e2e --api http://api --trace-dir /data/traces --min-request-interval 31
```

Exit code 0 means it ran correctly; 1 means it could not (a dependency down, a failed request, a
cached answer, an invalid golden file, or with `--require-golden` an unmet golden requirement);
2 is a usage error.

## Results

`eval/results/part-b/suite-<UTC time>-<index>-seed<seed>/`:

- `run-N/results.json`: every metric, plus `provenance` (data kind `real` or `stub`, embedding
  model, Chroma collection and `index_id`, API, git commit, and the golden-set composition: how
  many questions are human, synthetic, reviewed or of unrecorded origin);
- `run-N/summary.md`: the summary table; `component-per-question.jsonl`;
  `e2e-responses.jsonl` (every API reply) and `e2e-traces.jsonl` (their traces);
- `comparison.json` and `comparison.md` with `--repeat 2`: each metric in both runs, the
  difference, how many end-to-end answers were identical, and the sources of remaining variation.

Server logs of the native launcher are in `eval/results/part-b/servers-<time>-<index>/`, traces
in `traces/part-b/`. `eval/results/part-b-smoke/` holds the checks of the implementation on
28 Nov 2026 (B2 + B3 on Batch B, twice with seed 42): real measurements, but with an unreviewed
golden set, so they are not the assignment's Part B results.

Evidence index and the B4 results of 29 Nov 2026 (two runs, 38 questions, seed 42):
`eval/results/part-b/README.md`, `eval/results/part-b/suite-20261129T083328Z-B-seed42/analysis.md`;
root-cause analysis of two real failures: `docs/D5-ANALYSIS.md`.

## What each metric means, and its limits

- **Citation validity (B4) is 1.0 by construction.** It is valid citations over the citations *in returned
  answers*. An answer whose citations fail the API's check is replaced by an abstention with no citations
  (`outcome: citation_failed`), so it leaves both numerator and denominator. Read it with the outcome counts and
  the citation rejection rate, `citation_failed / (answered + citation_failed)` (5 of 34 in both runs).
- **Latency of a repeated run.** The API memoises question embeddings in process, so a second run of the same
  questions against the same API skips the embedding (retrieval p50 555 ms in run 1, 9.6 ms in run 2). Quote the
  first run's latency.
- **`index_id` in an end-to-end-only summary.** The two B4 runs of 29 Nov printed `None` because Chroma is not
  queried at that level; their traces name `93481e3de295`. `run_suite.py` now takes the identity from the traces
  when every trace agrees (`provenance.index_identity_from` says `api traces`) and never invents one; the saved
  B4 files were not edited.
- **Which B3 is final.** `suite-20261129T094421Z-B-seed42` (38 questions); the 39-question B3 in
  `suite-20261129T073256Z-B-seed42` is kept as history (it still contained the rejected s06).

- **Retrieval relevance (B3).** A retrieved chunk is relevant to an evidence item when it comes
  from the same document and the same clause (clause ranges such as `[5.4-5.7]` count), else the
  same page, else just the document. Each evidence item gains once, at its first matching rank;
  recall@k is the share of evidence items found in the top k, MRR uses the first relevant rank
  among 10 retrieved, nDCG@5 uses binary gain. Retrieval uses the API's own `ChromaRetriever`,
  so the `superseded == False` filter applies exactly as in production. Limit: only the listed
  documents count. The 2026 prospectus restates many handbook rules and often ranks first; it
  counts as a miss until a reviewer adds it as alternative evidence.
- **Noise (B3).** About 15% of the longer words of each question get one typo (swap, drop,
  double, neighbouring key), seeded by the run seed and the question id.
- **Faithfulness proxy (B4).** For each sentence of an answer, from the passages its trace
  says the model was given: *unsupported* if it cites nothing or contains a number found in no
  given passage; *uncertain* if a number occurs only in a passage it does not cite, it negates
  something the cited text does not, or fewer than half of its content words occur in the cited
  text; *supported* otherwise. An answer is *faithful* if every sentence is supported,
  *unfaithful* if any is unsupported, *uncertain* otherwise. It is deterministic and computed
  from stored traces, so it never calls a model again. **It is not factual verification:** it
  cannot tell that a supported number is attached to the wrong subject, misses paraphrased
  contradictions without negation words, and treats any shared wording as support. Read the
  uncertain cases by hand.
- **Expected answer found (B4).** Every number in the expected answer occurs in the answer (or,
  without numbers, 60% of its content words). A proxy for correctness, not a grade.
- **Latency (B4).** p50/p95 of the client's wall-clock per request, and per stage from the
  traces (`trace_summary.py`).
- **Reproducibility.** One seed drives the B2 chunk sample, the B3 typos and the provider seed.
  B2 and B3 are deterministic given the same model and index (measured: identical in both runs).
  Generation is only best-effort deterministic; the comparison reports what still differed.
