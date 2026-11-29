# E3 drift: Batch A against Batch B

## Coverage of the 40 approved queries (threshold 0.70, target 85%)

| Scenario | Index | Golden questions | Covered | Borderline | Uncovered | Coverage | Target |
| --- | --- | --- | --- | --- | --- | --- | --- |
| A, pre-E4 golden (26 questions) | A | 26 | 19 | 16 | 5 | 47.5% | not met |
| B, pre-E4 golden (38 questions) | B | 38 | 28 | 9 | 3 | 70.0% | not met |
| A, matched pre-E4 questions (24) | A | 24 | 15 | 16 | 9 | 37.5% | not met |
| B, matched pre-E4 questions (24) | B | 24 | 15 | 16 | 9 | 37.5% | not met |
| A, expanded golden (30 questions) | A | 30 | 22 | 14 | 4 | 55.0% | not met |
| B, expanded golden (48 questions) | B | 48 | 35 | 4 | 1 | 87.5% | met |

## Retrieval (B3, seed 42, 10 retrieved) on the 21 answerable questions both indexes were asked (pre-E4 golden set, applies to A and B)

| Metric | Batch A | Batch B | Change |
| --- | --- | --- | --- |
| recall@3 | 0.9048 | 0.9048 | +0.0 |
| recall@5 | 0.9048 | 0.9048 | +0.0 |
| mrr | 0.7434 | 0.7434 | +0.0 |
| ndcg@5 | 0.7817 | 0.7817 | +0.0 |
| recall@3 with typos | 0.9048 | 0.9048 | +0.0 |
| recall@5 with typos | 0.9524 | 0.9524 | +0.0 |
| mrr with typos | 0.7397 | 0.7397 | +0.0 |
| ndcg@5 with typos | 0.7939 | 0.7939 | +0.0 |

Top-5 changed for 4 of 24 matched questions; clean metrics changed for 0.

| Question | Top-5 changed | Entered from a document added in Batch B | Entered from other documents | Clean scores A -> B |
| --- | --- | --- | --- | --- |
| q06 | yes | examination-appeals-procedure-2026-md-0003 | - | {'recall@3': 1.0, 'recall@5': 1.0, 'reciprocal_rank': 1.0, 'ndcg@5': 1.0} -> {'recall@3': 1.0, 'recall@5': 1.0, 'reciprocal_rank': 1.0, 'ndcg@5': 1.0} |
| q12 | yes | hostel-residence-policy-2026-html-0002, student-affairs-faq-2026-md-0004, student-affairs-faq-2026-md-0002 | - | {'recall@3': 1.0, 'recall@5': 1.0, 'reciprocal_rank': 1.0, 'ndcg@5': 1.0} -> {'recall@3': 1.0, 'recall@5': 1.0, 'reciprocal_rank': 1.0, 'ndcg@5': 1.0} |
| s13 (unanswerable) | yes | library-borrowing-rules-2026-pdf-0002 | - | - |
| s14 (unanswerable) | yes | hostel-residence-policy-2026-html-0002 | - | - |
