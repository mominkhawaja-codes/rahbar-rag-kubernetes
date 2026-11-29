"""Metrics shared by the levels: retrieval ranking (B3), the faithfulness proxy (B4) and
percentiles. Pure functions, no network."""

from __future__ import annotations

import math
import re
from typing import Any

from run_eval import _norm, section_matches  # noqa: F401 - reused clause matching
from trace_summary import percentile  # noqa: F401 - reused, re-exported


# ------------------------------------------------------------------ B3 retrieval
def is_relevant(evidence: dict, ref: dict) -> bool:
    """A retrieved chunk supports a golden evidence item when it matches the item itself or one
    of its explicitly listed `alternatives` (another passage that states the same answer)."""
    return _matches(evidence, ref) or any(_matches(alt, ref) for alt in evidence.get("alternatives") or [])


def _matches(evidence: dict, ref: dict) -> bool:
    """Same document and, most specific first, the same clause or section, else the same page;
    with neither given, the document is enough."""
    if _norm(ref.get("source") or "") != _norm(evidence.get("document") or ""):
        return False
    if evidence.get("section"):
        return section_matches(str(evidence["section"]), str(ref.get("section") or ""))
    if evidence.get("page") is not None:
        return ref.get("page") == evidence["page"]
    return True


def retrieval_scores(evidence: list[dict], retrieved: list[dict], k_values=(3, 5),
                     ndcg_k: int = 5) -> dict[str, float]:
    """recall@k (share of evidence items found in the top k), reciprocal rank of the first
    relevant chunk, and nDCG@k with binary gain: each evidence item earns gain once, at the
    first rank that matches it, so several chunks of one clause do not inflate the score."""
    first_rank: dict[int, int] = {}
    for rank, ref in enumerate(retrieved, start=1):
        for i, ev in enumerate(evidence):
            if i not in first_rank and is_relevant(ev, ref):
                first_rank[i] = rank
    out: dict[str, float] = {}
    for k in k_values:
        out[f"recall@{k}"] = sum(1 for r in first_rank.values() if r <= k) / len(evidence)
    out["reciprocal_rank"] = 1 / min(first_rank.values()) if first_rank else 0.0
    dcg = sum(1 / math.log2(r + 1) for r in first_rank.values() if r <= ndcg_k)
    ideal = sum(1 / math.log2(r + 1) for r in range(1, min(len(evidence), ndcg_k) + 1))
    out[f"ndcg@{ndcg_k}"] = dcg / ideal if ideal else 0.0
    return out


def mean(values: list[float]) -> float | None:
    return round(sum(values) / len(values), 4) if values else None


# ------------------------------------------------------------------ B4 faithfulness proxy
_PASSAGE = re.compile(r'<passage n="(\d+)" source="([^"]*)" section="([^"]*)" page="([^"]*)">\n'
                      r"(.*?)\n</passage>", re.S)
_NUMBER = re.compile(r"(?<![\w.])(?:rs\.?\s*)?\d[\d,]*(?:\.\d+)?%?", re.I)
_STOP = set("""a an the and or of to in on for by with at from as is are was were be been being
it its this that these those which who whom what when where why how do does did can could may
might must shall should will would not no yes if then than so such any all each every per only
also there their they them he she his her you your i we our us one two student students
university""".split())
NEGATIONS = {"not", "no", "never", "cannot", "can't", "isn't", "aren't", "won't", "without"}


def passages_from_prompt(messages: list[dict]) -> list[dict]:
    """The passages exactly as the model received them, from the trace's stored prompt."""
    user = next((m["content"] for m in messages if m.get("role") == "user"), "")
    return [{"n": int(n), "source": s, "section": sec, "page": p, "text": text}
            for n, s, sec, p, text in _PASSAGE.findall(user)]


def numbers(text: str) -> set[str]:
    """Numbers as written, normalised: 'Rs. 1,500' -> '1500', '80%' -> '80%', '2.00' -> '2'."""
    out = set()
    for m in _NUMBER.findall(text):
        v = re.sub(r"(?i)^rs\.?\s*", "", m).replace(",", "")
        pct = v.endswith("%")
        v = v.rstrip("%")
        if "." in v:
            v = v.rstrip("0").rstrip(".")
        out.add(v + ("%" if pct else ""))
    return out


def _stem(word: str) -> str:
    for suffix in ("ing", "ed", "es", "s"):
        if len(word) > len(suffix) + 3 and word.endswith(suffix):
            return word[: -len(suffix)]
    return word


def content_terms(text: str) -> set[str]:
    return {_stem(w) for w in re.findall(r"[a-z][a-z'-]+", text.lower()) if w not in _STOP}


def _without_markers(line: str, markers: list[str]) -> str:
    for marker in markers:
        line = line.replace(marker, " ")
    return " ".join(line.split())


def check_sentence(claim: str, cited: list[dict], offered: list[dict],
                   min_overlap: float = 0.5) -> dict[str, Any]:
    """Label one answer sentence against the passages it cites.

    unsupported: a number in the sentence occurs in no passage the model was given, or the
                 sentence cites nothing;
    uncertain:   a number occurs only in a passage it does not cite, the sentence negates
                 something the cited text does not, or fewer than `min_overlap` of its
                 content words occur in the cited text;
    supported:   otherwise (every number in a cited passage, enough wording shared).
    """
    if not cited:
        return {"label": "unsupported", "reason": "the sentence cites no passage given to the model"}
    cited_text = " ".join(p["text"] for p in cited)
    all_text = " ".join(p["text"] for p in offered)
    claim_numbers = numbers(claim)
    missing_everywhere = sorted(n for n in claim_numbers if n not in numbers(all_text))
    if missing_everywhere:
        return {"label": "unsupported",
                "reason": f"numbers in no passage given to the model: {missing_everywhere}"}
    elsewhere = sorted(n for n in claim_numbers if n not in numbers(cited_text))
    if elsewhere:
        return {"label": "uncertain", "reason": f"numbers only in passages it does not cite: {elsewhere}"}
    words = set(re.findall(r"[a-z'-]+", claim.lower()))
    if words & NEGATIONS and not set(re.findall(r"[a-z'-]+", cited_text.lower())) & NEGATIONS:
        return {"label": "uncertain", "reason": "negation not present in the cited text"}
    terms = content_terms(claim) - {_stem(w) for w in NEGATIONS}
    if terms:
        overlap = len(terms & content_terms(cited_text)) / len(terms)
        if overlap < min_overlap:
            return {"label": "uncertain",
                    "reason": f"only {overlap:.0%} of its content words occur in the cited text"}
    return {"label": "supported", "reason": "numbers and wording found in the cited passage"}


def faithfulness(answer: str, offered: list[dict]) -> dict[str, Any]:
    """Score an answered response against the passages its trace says the model saw.
    Answer-level label: faithful (every sentence supported), unfaithful (any unsupported),
    uncertain (otherwise)."""
    markers = {f"[{p['source']} / {p['section']}]": p for p in offered}
    sentences = []
    for line in (ln.strip() for ln in answer.splitlines()):
        if not line:
            continue
        cited = [p for m, p in markers.items() if m in line]
        claim = _without_markers(line, list(markers))
        if not claim:
            continue
        sentences.append({"sentence": claim, **check_sentence(claim, cited, offered)})
    labels = [s["label"] for s in sentences]
    if not labels:
        verdict = "uncertain"
    elif "unsupported" in labels:
        verdict = "unfaithful"
    elif all(label == "supported" for label in labels):
        verdict = "faithful"
    else:
        verdict = "uncertain"
    return {"verdict": verdict, "sentences": sentences}
