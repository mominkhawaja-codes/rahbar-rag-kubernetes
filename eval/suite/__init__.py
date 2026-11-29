"""Part B offline evaluation: golden set, module, component and end-to-end levels.

`eval/run_suite.py` is the entry point. The package reuses the existing code rather than
copying it: `run_eval.py` (clause matching, citation validity, the HTTP call), the API's
`ChromaRetriever` and query prefix (retrieval with the same superseded filter the API uses),
the indexer's chunk text and document prefix (what was embedded), and `trace_summary.py`
(percentiles and per-stage latency).
"""

from __future__ import annotations

import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
for _p in (REPO / "eval", REPO / "eval" / "tools", REPO / "api", REPO / "indexer"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))
