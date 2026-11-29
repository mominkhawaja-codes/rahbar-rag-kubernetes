# Same-seed comparison (seed 42): b261129t0944-b-r1 vs b261129t0944-b-r2

| Metric | Run 1 | Run 2 | Difference |
| --- | --- | --- | --- |
| B3 recall@3 | 0.9429 | 0.9429 | identical |
| B3 recall@5 | 0.9429 | 0.9429 | identical |
| B3 MRR | 0.8175 | 0.8175 | identical |
| B3 nDCG@5 | 0.8479 | 0.8479 | identical |
| B3 recall@5 with typos | 0.9429 | 0.9429 | identical |
| B3 MRR with typos | 0.7938 | 0.7938 | identical |
| B3 nDCG@5 with typos | 0.8315 | 0.8315 | identical |

Possible sources of remaining variation:
- B2 and B3 use the embedding model and the index only; with the same seed and model the inputs are identical, so any difference comes from the model server (e.g. a different thread count or hardware path changing floating-point summation order).
- B4 generation is not guaranteed deterministic: the seed is passed to the provider as a best-effort hint (hosted APIs document it as such), and temperature 0 still allows different tokens when the provider batches requests differently.
- Latency always varies (network, provider load, machine load); it is reported, never expected to match.
