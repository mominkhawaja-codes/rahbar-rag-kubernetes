# Same-seed comparison (seed 42): b261129t0732-b-r1 vs b261129t0732-b-r2

| Metric | Run 1 | Run 2 | Difference |
| --- | --- | --- | --- |
| B2 paraphrase pairs, mean cosine | 0.8605 | 0.8605 | identical |
| B2 unrelated pairs, mean cosine | 0.4807 | 0.4807 | identical |
| B2 similarity gap | 0.3798 | 0.3798 | identical |
| B2 embedding ms per chunk (batched) | 126.94 | 127.66 | 0.72 |
| B2 embedding ms per call (single chunk, p50) | 364.96 | 394.65 | 29.69 |
| B2 determinism: max abs difference | 0.0 | 0.0 | identical |
| B3 recall@3 | 0.9444 | 0.9444 | identical |
| B3 recall@5 | 0.9444 | 0.9444 | identical |
| B3 MRR | 0.8225 | 0.8225 | identical |
| B3 nDCG@5 | 0.8522 | 0.8522 | identical |
| B3 recall@5 with typos | 0.9444 | 0.9444 | identical |
| B3 MRR with typos | 0.7995 | 0.7995 | identical |
| B3 nDCG@5 with typos | 0.8362 | 0.8362 | identical |

Possible sources of remaining variation:
- B2 and B3 use the embedding model and the index only; with the same seed and model the inputs are identical, so any difference comes from the model server (e.g. a different thread count or hardware path changing floating-point summation order).
- B4 generation is not guaranteed deterministic: the seed is passed to the provider as a best-effort hint (hosted APIs document it as such), and temperature 0 still allows different tokens when the provider batches requests differently.
- Latency always varies (network, provider load, machine load); it is reported, never expected to match.
