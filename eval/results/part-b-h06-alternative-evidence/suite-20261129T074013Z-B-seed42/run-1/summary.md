# Part B evaluation: b261129t0740-b-r1

- Data kind: **real**  (embeddings from Ollama and retrieval from Chroma; no generation)
- Index: B  collection `rahbar`  index_id `93481e3de295`
- Seed: 42   levels: component
- Golden set: eval\golden.jsonl, 39 questions for this index (human 8, synthetic 14 of which reviewed 8, origin not recorded 17)

| Metric | Value |
| --- | --- |
| B3 recall@3 | 0.9444 |
| B3 recall@5 | 0.9444 |
| B3 MRR | 0.8225 |
| B3 nDCG@5 | 0.8522 |
| B3 recall@5 with typos | 0.9444 |
| B3 MRR with typos | 0.7995 |
| B3 nDCG@5 with typos | 0.8362 |
