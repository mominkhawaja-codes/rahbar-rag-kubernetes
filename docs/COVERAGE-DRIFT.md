# Part E: golden-set coverage and drift

Assignment 03, Part E (paper 4.2.7). This file covers E1 and E2 so far (the framework and the query
candidates). E3 (drift) and E4 (new golden questions) are not done yet.

## What the assignment says, and how we read it

> E2. For each live query find the most similar golden question. Report the share above a similarity threshold you
> choose and justify (the paper's example flags a gap when under 85 percent reach a score). List the uncovered
> queries and group them into topics.
> E4. ... A script returns a non-zero exit code when coverage falls below your threshold.

Two different numbers are in that text, and we keep them apart:

- the **similarity threshold** (the "score" a query must reach): our choice, calibrated and justified below, 0.70;
- the **coverage target** (the share of queries that must reach it): the paper's 85 percent, which we read as the
  level under which a gap is flagged. It is configurable (`coverage_target`).

This is an interpretation, not a quoted requirement: "85 percent reach a score" could also be read as a similarity
value of 0.85. We chose the first reading because the sentence says the *share* that reaches a score is under
85 percent. E4's "your threshold" is then the coverage target. Both numbers are in `eval/coverage-config.yaml` and
are printed in every report, so a different reading changes one line.

## E2: how coverage is measured (`eval/coverage.py`)

1. Embed each query and each golden question that applies to the chosen index (`--index A` or `B`; rejected
   questions are excluded) with the API's model (`nomic-embed-text`) and the same `search_query:` prefix on both sides.
2. For each query, the cosine similarity to every golden question; keep the top three (id, question, score).
3. Status by the best score: **covered** at or above the threshold (0.70); **borderline** from 0.60 up to it
   (reported for a human, not counted as covered); **uncovered** below 0.60.
4. Coverage = covered queries / all queries. The target is met when it reaches `coverage_target` (0.85).
5. The uncovered and borderline queries are listed with their declared topic and grouped by it. Topics are declared
   when the query is written and are to be revised by people after the first measurement.
6. Output: `coverage.json` (metadata and every result) and `coverage.md`. Metadata: model and its digest, config and
   its SHA-256, the query file and its SHA-256, the golden file, its SHA-256 and the ids used, the git commit, the
   counts of reviewed and observed queries. Embeddings are deterministic (Part B), so a rerun gives the same numbers.
7. Exit codes: **0** target met, **1** below the target, **2** input that cannot be trusted (unreadable or malformed
   query file, fewer than 40 queries, wrong split, a query identical to a golden question, an unreviewed query with
   `--require-reviewed`, a bad configuration, no golden questions, the embedding service unreachable).

Commands: `coverage.py validate` (no embeddings), `calibrate`, `score --index B --out-dir <dir>`, `table`.

## The threshold, fixed before any query was scored

Calibration (`coverage.py calibrate`, output in `eval/results/part-e/calibration/calibration.json`) uses only the
Part B pairs; it never reads the query file.

| Pair group (source) | n | lowest | highest |
| --- | --- | --- | --- |
| Paraphrases (`embedding_pairs.yaml`; 10 from Assignment 02, the rest AI-drafted, unreviewed) | 17 | **0.7264** | 0.9701 |
| Different topics, same domain (`embedding_pairs.yaml`, same provenance) | 16 | 0.3353 | **0.5704** |
| Near misses: same topic, different answer (`cache_pairs.yaml`, Assignment 02) | 12 | 0.6197 | 0.9957 |

- **Rule, written before scoring:** the largest multiple of 0.05 that does not exceed the lowest labelled paraphrase.
  That is **0.70**: all 17 paraphrases reach it, none of the 16 different-topic pairs does (the highest is 0.5704,
  0.13 below), and the margin under the lowest paraphrase is 0.026.
- The different-topic pairs are all questions about this university's rules, so the 0.57 ceiling is already a
  same-domain figure, not an easy "unrelated" one.
- **0.60** (borderline floor) sits just above that ceiling: anything between 0.60 and 0.70 is neither clearly the same
  topic nor clearly different, and is left to a person.
- **Limit that no threshold can fix:** 11 of the 12 near-miss pairs score 0.70 or more (up to 0.9957: "above" against
  "below 2.00", an added "not"). Cosine similarity says two questions are about the same thing, not that they have the
  same answer. Coverage here means "the golden set has a question about this topic", not "the golden question has
  this query's answer". This is why the report also lists the nearest question for each query so a person can check.
- **Caveats:** the paraphrase and different-topic pairs are mostly AI-drafted and unreviewed, and are phrased more
  formally than real student messages. A casual query may land in the borderline band although a golden question
  covers it. The threshold was not adjusted after seeing any live query, and must not be.

## E1: the 40 query candidates (`eval/queries/live-queries.jsonl`)

**Origin: every query is an AI-drafted candidate. None is observed user traffic** (`observed: false`,
`origin: ai-drafted-candidate`); there is no real user log, and the few queries the team typed into the API during
Assignment 03 (in `traces/native-batch-b*`) are tests, not usage. The assignment asks for queries "as if from users",
so authored queries are acceptable if labelled as such. All 40 are `review.status: pending`: until Momin and Rafay
approve, edit or replace them, the set is a draft. `eval/queries/review-table.md` is the table to do that in.

| | Count | Topics |
| --- | --- | --- |
| Intended covered (based on a golden question, reworded, not copied) | 28 | academic 10 (warning CGPA, absence condonation, degree duration, add/drop, withdrawal refund, freeze, Dean's list, summer semester, grade points, repeating a course); fees 5 (tuition, security deposit, admission fee, transcript, campus transfer); hostel 4 (room fee x2, curfew, leaving); library 3 (limit, fine, suspension); appeals 2 (time limit, fee refund); faculty policy 2 (IP years, where to apply); student affairs 2 (replacement card, grade W) |
| Intended uncovered, in the corpus but not in the golden set | 8 | bonafide certificate, counselling centre, hostel eligibility, library membership, who may appeal and who decides, start-up reporting duties, financial assistance or study loan, mobile phones in the examination hall. For each, `supported_by` names the indexed passage found when the query was drafted (top-1 retrieval score 0.77 to 0.87), so each can become an answerable golden question in E4 |
| Intended uncovered, outside the index | 4 | campus shuttle times (the Batch B shuttle notice exists but was quarantined, so it is not in the index), cafeteria hours, an international student's visa documents, pets in the hostel (no clause in the hostel policy). Top-1 retrieval for these is weak or off-topic (0.60 to 0.71); this is observed, not proof of absence. They would be unanswerable golden questions |

Areas covered: academic, fees, hostel, library, transport, appeals, faculty policy, student affairs, examinations,
admissions. The intended split is recorded before scoring and compared with the measured one afterwards
(`disagreeing_with_intent`).

**Expected first result:** 28 of 40 intended covered is 70 percent, below the 85 percent target, so the first score
exits 1 by design. E4 should raise it. The final number is whatever the measurement gives, not 28.

## Results so far (29 Nov 2026, index B, threshold 0.70, floor 0.60, target 85%)

The 40 queries were approved by Khawaja Momin Shafique on 2026-11-29 (origin unchanged: AI-drafted candidates, not
observed traffic). Both measurements use the same query file (SHA-256 `49abe841...`), the same model digest
`0a109f42...` and the same configuration.

| | Golden questions (B) | Covered | Borderline | Uncovered | Coverage | Target 85% | Exit |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Initial: `eval/results/part-e/coverage-B-initial/` | 38 | 28 | 9 | 3 | 70.0% | not met | 1 |
| After E4: `eval/results/part-e/coverage-B-expanded/` | 48 | 35 | 4 | 1 | 87.5% | met | 0 |

E4 added ten golden questions `e01` to `e10` (eight answerable, two unanswerable), drafted by an AI assistant from
verified indexed passages and reviewed by Khawaja Momin Shafique (e03 and e08 edited by the reviewer); origin
`synthetic`, `page_verified` false. Seven queries moved to covered (L29, L30, L31, L32, L36, L39, L40) and their nearest
golden question is now the matching new one. L33, L34 and L35 were already counted covered, through a neighbouring
question on a different clause or a spurious match (h03, h08, the laptop-loan question s13); their nearest question is
now the right new one (e06, e07, e08), so the number did not move but the gap is genuinely closed.

Remaining: L37 (shuttle, uncovered) and L38 (cafeteria, borderline 0.616, its nearest question e02 is a spurious
match on opening hours); L02, L13 and L23 are borderline although q03, q13 and h03 do cover them (casual wording scores
0.68 to 0.70). The rise was achieved by writing golden questions on the uncovered topics, not by changing the
threshold or the queries; because the new questions were written for these gaps, the rise shows the gaps closed, not
how well the set covers future queries.

## E3: Batch A against Batch B (`eval/results/part-e/e3-drift/`, `eval/e3_drift.py`)

The assignment: "Ingest Batch B, re-run the Part B suite, and report what changed and why". Three different things
changed and they must not be confused: the documents, the golden set, and the queries. The 40 queries were identical
in every comparison below. Nothing here ran a model for generation (no Groq).

### 1. What changed in the documents (existing Part A evidence, `eval/results/a3-batch-validation/`)

| | Batch A (preserved baseline) | Batch B |
| --- | --- | --- |
| Index id | `da2497c88c1a` | `93481e3de295` |
| Chunks | 612 | 642 (+30) |
| Added (indexed) | | library rules 6, hostel policy 6, exam appeals 6, 2026 faculty policy revision 7, student-affairs FAQ 5 |
| Quarantined, never indexed | | 2 exact duplicates (fee page, 2019-20 annual report), 1 near-duplicate (appeals reissue, cosine 0.9919), 1 corrupt PDF (clubs guide), 1 with missing title and version (shuttle notice) |
| Changed in place | | the 7 chunks of the 2022 faculty policy: `superseded` false to true (replaced by the 2026 revision, archived) |
| Deleted or re-embedded | | none: all 612 Batch A chunks kept with identical id and embedding; no orphans |

The baseline folder was hash-checked again before this work: unchanged (18 files OK).

### 2. Query coverage (same 40 queries, threshold 0.70, floor 0.60, target 85%)

| Scenario | Golden questions | Covered | Borderline | Uncovered | Coverage |
| --- | --- | --- | --- | --- | --- |
| A, pre-E4 golden | 26 | 19 | 16 | 5 | 47.5% |
| B, pre-E4 golden | 38 | 28 | 9 | 3 | 70.0% |
| **A and B, matched** (the 24 pre-E4 questions that apply to both) | 24 | 15 | 16 | 9 | **37.5% on both** |
| A, expanded golden (+e05, e08, e09, e10) | 30 | 22 | 14 | 4 | 55.0% |
| B, expanded golden (+e01 to e10) | 48 | 35 | 4 | 1 | 87.5% (target met) |

- **A against B (pre-E4, 47.5% against 70.0%) is explained by which golden questions apply, not by drift in the
  documents.** Coverage compares a query with golden questions, never with an index. On the matched 24 questions the
  two indexes give the same result for every one of the 40 queries (15 covered, identical per query), as they must.
- Ten queries are covered on B but not on A before E4 (L14, L20, L21, L22, L24, L25, L26, L27, L33, L34): their
  nearest golden questions concern the library, appeals, transcripts, start-up and ID-card topics that exist only
  in Batch B documents, so the questions apply to B only. This is the golden set following the new documents
  (the 14 B-only questions), as it was written after Batch B was known. It is not evidence that users changed.
- On A the hostel queries L16 to L19 are covered by golden q17 and q18, which apply to A only and are labelled
  unanswerable there (no hostel document in Batch A). On B the hostel policy exists, so q17 and q18 would be answerable;
  they are excluded from B and not re-measured (a label drift left open).
- A, expanded: the A-applicable new questions (e05, e08, e09, e10) raise A from 47.5% to 55.0%; the others apply to B.

### 3. Retrieval (B3, seed 42, 10 passages retrieved; Batch A run: `e3-drift/b2b3-A/`, Batch B run: Part B's final B3)

The existing Part B results were not sufficient (they exist for B only), so B2 and B3 were run locally on a copy of
the preserved Batch A baseline (index `da2497c88c1a`, 612 chunks, `index_id` recorded in the results). The
comparison is restricted to the **21 answerable questions that both indexes were asked** (24 matched pre-E4
questions, 3 unanswerable); the full-set figures differ in population and are not compared.

| Metric (21 matched questions) | A | B | Change |
| --- | --- | --- | --- |
| recall@3 / recall@5 | 0.9048 / 0.9048 | 0.9048 / 0.9048 | none |
| MRR | 0.7434 | 0.7434 | none |
| nDCG@5 | 0.7817 | 0.7817 | none |
| with typos: recall@5 / MRR / nDCG@5 | 0.9524 / 0.7397 / 0.7939 | identical | none |

- **No retrieval-quality drift was measured on the shared questions.** Every metric is identical, and the per-question
  scores are identical for all 24. The top-5 passages changed for 4 of the 24: q06 (a chunk of the appeals procedure
  entered), q12 (hostel fees-and-deposit and two FAQ chunks entered), and the unanswerable s13 and s14 (a library and a
  hostel chunk). All four entering passages come from documents added in Batch B; none changed a score. This is the
  mechanism by which new documents could displace correct passages; here it did not.
- B2 (embedding model) on A: same pair statistics as before (gap 0.3798, determinism 0.0). Embedding time is not
  compared (a different chunk sample, a loaded machine).
- Populations differ in the full runs (A: 30 questions, B: 38 pre-E4 or 48 expanded), so the headline B3 figures of
  the two indexes cannot be compared directly; do not read 0.913 (A, 23 answerable) against 0.9429 (B, 35) as drift.
- Not measured: the 14 B-only questions on index A (their answers do not exist there), q17 and q18 on B, and any
  end-to-end (B4) comparison; B4 on A would need hosted generation and was not run.
- Faculty policy: in Batch A the 2022 policy was active (superseded false), so retrieval about start-ups could only
  return it; in Batch B the 2026 revision is returned instead (Part A audit). No golden question about it applies to
  both indexes, so the effect is documented but not scored here.

### 4. What the evidence supports

- **Document drift (supported by Part A):** five documents added, five rejected, one supersession, 30 chunks added,
  none removed or changed; this is a change of content, measured by the audits.
- **Retrieval drift on shared questions (not supported):** metrics unchanged; passage lists changed for 4 of 24
  without effect on any score.
- **Coverage change (supported, but it is golden-set growth):** the coverage gap between A and B and the rise from 70.0%
  to 87.5% follow from which golden questions exist. Real query-distribution drift cannot be claimed: the queries are
  authored candidates, identical in every run.
- **Remaining uncovered topics (expanded B):** the shuttle (L37, uncovered), cafeteria hours (L38, borderline 0.616 via a
  spurious match) and three covered-in-substance queries scored borderline for casual wording (L02, L13, L23).

Files: `drift.md` and `drift.json` (generated by `eval/e3_drift.py`), `coverage-{A-pre-e4,B-pre-e4,A-matched,B-matched,
A-expanded}/`, `golden-pre-e4.jsonl` (the unchanged `origin/dev` golden set, SHA-256 `3714e5fd...`),
`golden-matched-AB-pre-e4.jsonl` (its 24 questions that apply to both indexes), `b2b3-A/`. B-pre-E4 reuses the same
inputs as `../coverage-B-initial/`.

## Human steps before the first real measurement

1. Momin and Rafay review `eval/queries/review-table.md`: replace, edit or approve each query, then record
   `review.status`, reviewer and date in the JSONL file (`coverage.py validate --require-reviewed` must pass).
2. Agree the interpretation of "85 percent" above (or change `coverage_target`) before scoring.
3. Then `python eval/coverage.py score --index B --out-dir eval/results/part-e/coverage-B --require-reviewed`.

## Not done yet

Nothing required for Part E. Open items: a B4 comparison on Batch A (hosted generation, not run), and re-measuring
q17 and q18 on Batch B. The golden set now has 48 questions for index B, so a later Part B or release-gate comparison
against the 38-question Part B evidence is not like for like.
