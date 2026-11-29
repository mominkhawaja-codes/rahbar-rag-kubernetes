# Part B evaluation: b261129t1014-b-r1

- Data kind: **real**  (embeddings from Ollama and retrieval from Chroma; no generation)
- Index: B  collection `rahbar`  index_id `93481e3de295`
- Seed: 42   levels: component
- Golden set: eval\golden.jsonl, 38 questions for this index (human 8, synthetic 13 of which reviewed 8, origin not recorded 17)

| Metric | Value |
| --- | --- |
| B3 recall@3 | 0.9429 |
| B3 recall@5 | 0.9429 |
| B3 MRR | 0.8143 |
| B3 nDCG@5 | 0.8479 |
| B3 recall@5 with typos | 0.9429 |
| B3 MRR with typos | 0.7938 |
| B3 nDCG@5 with typos | 0.8315 |
