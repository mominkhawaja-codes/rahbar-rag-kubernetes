# Part B evaluation: b261128t1157-b-r1

- Data kind: **real**  (embeddings from Ollama and retrieval from Chroma; no generation)
- Index: B  collection `rahbar`  index_id `93481e3de295`
- Seed: 42   levels: module, component
- Golden set: {'file': 'eval\\golden.jsonl', 'questions_for_index': 31, 'origin': {'human': 0, 'synthetic': 14, 'None': 17}, 'synthetic_reviewed': 0}

| Metric | Value |
| --- | --- |
| B2 paraphrase pairs, mean cosine | 0.8605 |
| B2 unrelated pairs, mean cosine | 0.4807 |
| B2 similarity gap | 0.3798 |
| B2 embedding ms per chunk (batched) | 126.05 |
| B2 embedding ms per call (single chunk, p50) | 370.53 |
| B2 determinism: max abs difference | 0.0 |
| B3 recall@3 | 0.9643 |
| B3 recall@5 | 0.9643 |
| B3 MRR | 0.8433 |
| B3 nDCG@5 | 0.872 |
| B3 recall@5 with typos | 1.0 |
| B3 MRR with typos | 0.8405 |
| B3 nDCG@5 with typos | 0.8812 |
