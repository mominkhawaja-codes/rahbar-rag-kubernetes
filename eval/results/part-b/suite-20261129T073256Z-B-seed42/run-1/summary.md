# Part B evaluation: b261129t0732-b-r1

- Data kind: **real**  (embeddings from Ollama and retrieval from Chroma; no generation)
- Index: B  collection `rahbar`  index_id `93481e3de295`
- Seed: 42   levels: module, component
- Golden set: eval\golden.jsonl, 39 questions for this index (human 8, synthetic 14 of which reviewed 8, origin not recorded 17)

| Metric | Value |
| --- | --- |
| B2 paraphrase pairs, mean cosine | 0.8605 |
| B2 unrelated pairs, mean cosine | 0.4807 |
| B2 similarity gap | 0.3798 |
| B2 embedding ms per chunk (batched) | 126.94 |
| B2 embedding ms per call (single chunk, p50) | 364.96 |
| B2 determinism: max abs difference | 0.0 |
| B3 recall@3 | 0.9444 |
| B3 recall@5 | 0.9444 |
| B3 MRR | 0.8225 |
| B3 nDCG@5 | 0.8522 |
| B3 recall@5 with typos | 0.9444 |
| B3 MRR with typos | 0.7995 |
| B3 nDCG@5 with typos | 0.8362 |
