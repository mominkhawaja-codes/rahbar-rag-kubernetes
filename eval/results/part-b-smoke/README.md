# Implementation checks of the Part B suite (28 Nov 2026), not the assignment results

Real measurements on the preserved Batch B index (642 chunks, index_id 93481e3de295) with local Ollama nomic-embed-text; no generation.

- `suite-20261128T115732Z-B-seed42/`: `eval/run_suite.py --index B --levels module,component --seed 42 --repeat 2`. B2 and B3 identical in both runs (only timing differs): paraphrase mean cosine 0.8605, unrelated 0.4807, gap 0.3798, max determinism difference 0.0; recall@3 0.9643, recall@5 0.9643, MRR 0.8433, nDCG@5 0.872 (with typos: 1.0, 0.8405, 0.8812).
- `suite-20261128T120021Z-B-seed42/` and `servers-20261128T120020Z-B/`: the same component level through `scripts/run_part_b_native.py` (it starts and stops its own Chroma); identical B3 numbers.

Why these are not the Part B results: the golden set was not yet reviewed (14 synthetic candidates pending, 0 human questions, pages unverified). Rerun after the human steps; see docs/EVALUATION.md.
