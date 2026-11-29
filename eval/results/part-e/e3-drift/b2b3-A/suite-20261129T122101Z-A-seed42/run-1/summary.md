# Part B evaluation: b261129t1221-a-r1

- Data kind: **real**  (embeddings from Ollama and retrieval from Chroma; no generation)
- Index: A  collection `rahbar`  index_id `da2497c88c1a`
- Seed: 42   levels: module, component
- Golden set: eval\golden.jsonl, 30 questions for this index (human 2, synthetic 9 of which reviewed 8, origin not recorded 19)

| Metric | Value |
| --- | --- |
| B2 paraphrase pairs, mean cosine | 0.8605 |
| B2 unrelated pairs, mean cosine | 0.4807 |
| B2 similarity gap | 0.3798 |
| B2 embedding ms per chunk (batched) | 140.78 |
| B2 embedding ms per call (single chunk, p50) | 835.93 |
| B2 determinism: max abs difference | 0.0 |
| B3 recall@3 | 0.913 |
| B3 recall@5 | 0.913 |
| B3 MRR | 0.7657 |
| B3 nDCG@5 | 0.8007 |
| B3 recall@5 with typos | 0.9565 |
| B3 MRR with typos | 0.7623 |
| B3 nDCG@5 with typos | 0.8118 |
