# Part B evaluation: b261129t0833-b-r2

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
| B4 latency p50 (s) | 1.2475 |
| B4 latency p95 (s) | 1.5584 |

| Stage | p50 ms | p95 ms | n |
| --- | --- | --- | --- |
| citation_check | 0.06 | 0.1515 | 38 |
| generation | 1212.945 | 1522.0955 | 38 |
| relevance_floor | 0.0 | 0.0 | 38 |
| retrieval | 9.575 | 12.5155 | 38 |
| total | 1242.535 | 1553.5295 | 38 |
