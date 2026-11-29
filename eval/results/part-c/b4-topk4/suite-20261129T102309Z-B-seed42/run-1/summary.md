# Part B evaluation: b261129t1023-b-r1

- Data kind: **real**  (generation by ['hosted'])
- Index: B  collection `rahbar`  index_id `93481e3de295`
- Seed: 42   levels: e2e
- Golden set: eval\golden.jsonl, 38 questions for this index (human 8, synthetic 13 of which reviewed 8, origin not recorded 17)

| Metric | Value |
| --- | --- |
| B4 grounded answer rate (answerable) | 0.9143 |
| B4 expected answer found (answerable) | 0.8 |
| B4 citation validity | 1.0 |
| B4 abstention correctness (unanswerable) | 1.0 |
| B4 false abstention rate (answerable) | 0.0857 |
| B4 faithful rate (proxy) | 0.9688 |
| B4 unfaithful rate (proxy) | 0.0 |
| B4 latency p50 (s) | 1.7795 |
| B4 latency p95 (s) | 2.3279 |

| Stage | p50 ms | p95 ms | n |
| --- | --- | --- | --- |
| citation_check | 0.06 | 0.2415 | 38 |
| generation | 1205.18 | 1748.509 | 38 |
| relevance_floor | 0.0 | 0.01 | 38 |
| retrieval | 550.475 | 583.655 | 38 |
| total | 1773.93 | 2321.519 | 38 |
