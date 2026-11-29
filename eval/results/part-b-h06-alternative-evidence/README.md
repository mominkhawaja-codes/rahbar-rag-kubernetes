# h06 alternative-evidence check (2026-11-29)

Targeted B3 (component level) rerun, seed 42, one run, Batch B (index_id 93481e3de295), after adding
`grading-page.html` / "Letter Code Interpretation" as an alternative evidence item for h06.

The original baseline is `../part-b/suite-20261129T073256Z-B-seed42/` and is unchanged. Not a full
re-run: B2 was not repeated and there is no end-to-end level.

Result: identical to the baseline on every B3 metric and every question. The alternative applies, but
the chunk that defines W ("W | - | Withdrawn", grading-page-html-0002) is not among the top 10 retrieved
for h06, so h06 is still a miss.
