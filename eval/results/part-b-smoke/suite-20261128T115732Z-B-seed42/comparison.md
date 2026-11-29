# Same-seed comparison (seed 42): b261128t1157-b-r1 vs b261128t1157-b-r2

| Metric | Run 1 | Run 2 | Difference |
| --- | --- | --- | --- |
| B2 paraphrase pairs, mean cosine | 0.8605 | 0.8605 | identical |
| B2 unrelated pairs, mean cosine | 0.4807 | 0.4807 | identical |
| B2 similarity gap | 0.3798 | 0.3798 | identical |
| B2 embedding ms per chunk (batched) | 126.05 | 127.67 | 1.62 |
| B2 embedding ms per call (single chunk, p50) | 370.53 | 356.49 | -14.04 |
| B2 determinism: max abs difference | 0.0 | 0.0 | identical |
| B3 recall@3 | 0.9643 | 0.9643 | identical |
| B3 recall@5 | 0.9643 | 0.9643 | identical |
| B3 MRR | 0.8433 | 0.8433 | identical |
| B3 nDCG@5 | 0.872 | 0.872 | identical |
| B3 recall@5 with typos | 1.0 | 1.0 | identical |
| B3 MRR with typos | 0.8405 | 0.8405 | identical |
| B3 nDCG@5 with typos | 0.8812 | 0.8812 | identical |

Possible sources of remaining variation:
- B2 and B3 use the embedding model and the index only; with the same seed and model the inputs are identical, so any difference comes from the model server (e.g. a different thread count or hardware path changing floating-point summation order).
- B4 generation is not guaranteed deterministic: the seed is passed to the provider as a best-effort hint (hosted APIs document it as such), and temperature 0 still allows different tokens when the provider batches requests differently.
- Latency always varies (network, provider load, machine load); it is reported, never expected to match.
