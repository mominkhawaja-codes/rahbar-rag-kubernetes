# Part B evaluation: b261129t0833-b-r1

- Data kind: **real**  (generation by ['hosted'])
- Index: B  collection `rahbar`  index_id `None`
- Seed: 42   levels: e2e
- Golden set: eval\golden.jsonl, 38 questions for this index (human 8, synthetic 13 of which reviewed 8, origin not recorded 17)

| Metric | Value |
| --- | --- |
| B4 grounded answer rate (answerable) | 0.8286 |
| B4 expected answer found (answerable) | 0.7143 |
| B4 citation validity | 1.0 |
| B4 abstention correctness (unanswerable) | 1.0 |
| B4 false abstention rate (answerable) | 0.1714 |
| B4 faithful rate (proxy) | 1.0 |
| B4 unfaithful rate (proxy) | 0.0 |
| B4 latency p50 (s) | 1.8625 |
| B4 latency p95 (s) | 2.1907 |

| Stage | p50 ms | p95 ms | n |
| --- | --- | --- | --- |
| citation_check | 0.06 | 0.3695 | 38 |
| generation | 1281.65 | 1599.1375 | 38 |
| relevance_floor | 0.0 | 0.0 | 38 |
| retrieval | 554.88 | 592.282 | 38 |
| total | 1848.69 | 2182.4065 | 38 |
