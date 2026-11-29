# Part B evaluation: b261128t1200-b-r1

- Data kind: **real**  (embeddings from Ollama and retrieval from Chroma; no generation)
- Index: B  collection `rahbar`  index_id `93481e3de295`
- Seed: 42   levels: component
- Golden set: eval\golden.jsonl, 31 questions for this index (human 0, synthetic 14 of which reviewed 0, origin not recorded 17)

| Metric | Value |
| --- | --- |
| B3 recall@3 | 0.9643 |
| B3 recall@5 | 0.9643 |
| B3 MRR | 0.8433 |
| B3 nDCG@5 | 0.872 |
| B3 recall@5 with typos | 1.0 |
| B3 MRR with typos | 0.8405 |
| B3 nDCG@5 with typos | 0.8812 |
