# D5: root-cause analysis of genuine failures (Part B end-to-end, Batch B, seed 42)

Both analyses use only the saved trace of the failing request
(`eval/results/part-b/suite-20261129T083328Z-B-seed42/run-1/e2e-traces.jsonl`, trace ids
`b261129t0833-b-r1-q02` and `...-q13`). Both questions fail the same way in run 2. These are real answers
from the hosted model on the Batch B index, not injected faults.

## Failure 1: q02 abstained on an answerable question (retrieval)

1. **Symptom:** "What does clause 1.21 of the academic rules require?" returns "The documents do not cover clause 1.21." (`outcome: abstained`, no citations); the golden answer is "100%" (attendance), evidence handbook page 10, clause 1.21.
2. **Trace evidence:** retrieval ran (`status: ran`, filter `superseded == false`, 5 results, scores 0.7217 to 0.7086, all above the 0.45 floor); the retrieved sections are Objectives, Medium of Instruction, MISSION, "If in doubt the student" and Adding or Dropping a Course; none is the clause 1.21 section. The passage that does ("Attendance Requirements [1.21-1.22]") is not in the top 5.
3. **Root cause:** the question names a clause number and no topic words, and the embedding model (`nomic-embed-text`) matches meaning, not numbering, so the query vector is closest to generic handbook chunks. The same question asked in words (q19) retrieves that chunk at rank 1 (0.7946).
4. **Why it was not caught downstream:** the relevance floor (0.45) is far below these scores, so it passed all five; the model then read the five passages, found no clause 1.21 and correctly abstained (`model_reasoning`: "No clause 1.21 is mentioned in any of the provided passages"). The abstention is faithful; the miss is in retrieval.
5. **Remedy to test (not applied):** hybrid retrieval with a keyword or clause-number match, or rewriting "clause 1.21" into the topic; then rerun B3/B4. Raising the floor would not help (the wrong chunks score 0.71).

## Failure 2: q13 answer discarded by the citation check (generation format)

1. **Symptom:** "How much is the admission fee and do FAST graduates pay it again for a higher degree?" returns "I could not find this in the university documents I have" (`outcome: citation_failed`); golden answer Rs 30,000, with a no-second-payment rule.
2. **Trace evidence:** rank 1 is `fee-structure-page.html` / "Admission Fee" (0.7683) and contains both facts ("Rs 30,000 is payable once ... not payable again"); the model's own reasoning says "Passage 1 states the fee amount and that it is not payable again for higher degree". Guardrail: `citation_check`, `replaced_with_abstention`, "the answer lacked verified sentence citations"; the API log line is `inline citations rejected`.
3. **Root cause (class):** retrieval and comprehension were right; the model's draft did not satisfy the renderer's sentence-citation form (prompt rule 4: one factual sentence per line, `[n]` at the end, no other bracketed text), so `render_inline_citations` returned nothing and the answer was replaced. It is not a fabricated citation: the other rejection path (`citations rejected`) never fired in these runs.
4. **What the trace cannot show:** the rejected draft is not stored, so the exact defect (for example two sentences on one line for a two-part question) is not proven. Same failure in both runs, same 261 output tokens, so it is stable for this question at temperature 0 and seed 42.
5. **Remedy to test (not applied):** log the rejected draft, then either tighten the prompt for multi-fact questions or split the line in the renderer; the citation check itself must stay strict. Measure by the citation rejection rate (5 of 34 here), not by citation validity (see `analysis.md` section 3).
