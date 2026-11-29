# Same-seed comparison (seed 42): b261129t0833-b-r1 vs b261129t0833-b-r2

| Metric | Run 1 | Run 2 | Difference |
| --- | --- | --- | --- |
| B4 grounded answer rate (answerable) | 0.8286 | 0.8286 | identical |
| B4 expected answer found (answerable) | 0.7143 | 0.7143 | identical |
| B4 citation validity | 1.0 | 1.0 | identical |
| B4 abstention correctness (unanswerable) | 1.0 | 1.0 | identical |
| B4 false abstention rate (answerable) | 0.1714 | 0.1714 | identical |
| B4 faithful rate (proxy) | 1.0 | 1.0 | identical |
| B4 unfaithful rate (proxy) | 0.0 | 0.0 | identical |
| B4 latency p50 (s) | 1.8625 | 1.2475 | -0.615 |
| B4 latency p95 (s) | 2.1907 | 1.5584 | -0.6323 |

End-to-end answers identical: 25 of 38; outcomes identical: 34. Differing: q05, q08, q12, q14, q16, s02, s09, s11, s13, s14, h06, h07, h08.

Possible sources of remaining variation:
- B2 and B3 use the embedding model and the index only; with the same seed and model the inputs are identical, so any difference comes from the model server (e.g. a different thread count or hardware path changing floating-point summation order).
- B4 generation is not guaranteed deterministic: the seed is passed to the provider as a best-effort hint (hosted APIs document it as such), and temperature 0 still allows different tokens when the provider batches requests differently.
- Latency always varies (network, provider load, machine load); it is reported, never expected to match.
