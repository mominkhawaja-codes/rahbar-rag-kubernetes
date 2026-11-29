"""Part B1: maintain eval/golden.jsonl by hand: write questions, review candidates, check pages.

    python eval/golden_tool.py validate            # which requirements are met or pending
    python eval/golden_tool.py add                 # write your own question (origin: human)
    python eval/golden_tool.py review              # review pending synthetic candidates
    python eval/golden_tool.py pages               # confirm or correct pages against the source
    python eval/golden_tool.py evidence "phrase"   # find the document, page and clause of a phrase

`evidence`, and passage display in `review`, need a Chroma server with an index
(--chroma-port, default 8000). Every human action records the name you type and today's
date; nothing is filled in on anyone's behalf.
"""

from __future__ import annotations

import argparse
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from suite import golden  # noqa: E402


def ask(prompt: str, default: str | None = None, allow_empty: bool = False) -> str:
    while True:
        value = input(f"{prompt}{f' [{default}]' if default is not None else ''}: ").strip()
        if not value and default is not None:
            return default
        if value or allow_empty:
            return value
        print("  (required)")


def chroma_collection(args: argparse.Namespace):
    import chromadb
    from chromadb.config import Settings

    client = chromadb.HttpClient(host=args.chroma_host, port=args.chroma_port,
                                 settings=Settings(anonymized_telemetry=False))
    return client.get_collection(args.collection)


def show_passages(args: argparse.Namespace, row: dict) -> None:
    if args.no_index:
        return
    try:
        col = chroma_collection(args)
    except Exception as exc:  # noqa: BLE001
        print(f"  (no index to show passages: {exc})")
        return
    source = row.get("source") or ""
    if source.startswith("candidate from chunk "):
        got = col.get(ids=[source.split()[-1]], include=["documents", "metadatas"])
        for d, m in zip(got["documents"], got["metadatas"], strict=True):
            print(f"\n  passage ({m['source']}, page {m.get('page')}, {m.get('section')}):\n  "
                  + " ".join(d.split())[:1500])


def cmd_validate(args: argparse.Namespace) -> int:
    text, ok = golden.report(golden.load(args.golden))
    print(text)
    return 0 if ok else 1


def cmd_add(args: argparse.Namespace) -> int:
    rows = golden.load(args.golden)
    author = ask("Your name (recorded as the author)")
    used = {r["id"] for r in rows}
    n = 1
    while f"h{n:02d}" in used:
        n += 1
    qid = f"h{n:02d}"
    question = ask("Question, as a student would ask it")
    answerable = ask("Answerable from the documents? (y/n)", "y").lower().startswith("y")
    evidence, expected = [], None
    if answerable:
        expected = ask("Expected answer (the key fact, e.g. '2.00' or 'Rs. 500')")
        while True:
            evidence.append({"document": ask("Document file name (as in _index.json)"),
                             "page": int(ask("Page number in that document")),
                             "section": ask("Clause or section (e.g. 5.4), empty if none", allow_empty=True) or None,
                             "page_verified": True, "page_note": f"read in the source by {author}"})
            if not ask("Another supporting passage? (y/n)", "n").lower().startswith("y"):
                break
    hard = ask("Hard? (paraphrased, several chunks, or Batch B) (y/n)", "n").lower().startswith("y")
    applies = ask("Applies to index A, B or AB", "AB").upper()
    row = {"id": qid, "question": question, "expected_answer": expected, "answerable": answerable,
           "evidence": evidence, "type": "abstain" if not answerable else "ordinary",
           "difficulty": "hard" if hard else "standard",
           "hard_reason": ask("Why hard", allow_empty=True) or None if hard else None,
           "origin": "human", "author": author,
           "review": {"status": "not_required", "reviewer": None, "date": None, "note": None},
           "applies_to": sorted(set(applies) & golden.INDEXES) or ["A", "B"],
           "source": f"written by hand by {author} on {date.today().isoformat()}"}
    errors = golden.structural_errors([*rows, row])
    if errors:
        print("not saved:", *errors, sep="\n  ")
        return 1
    golden.save([*rows, row], args.golden)
    print(f"saved {qid}")
    return 0


def cmd_review(args: argparse.Namespace) -> int:
    rows = golden.load(args.golden)
    reviewer = ask("Your name (recorded as the reviewer)")
    pending = [r for r in rows if r.get("origin") == "synthetic"
               and (r.get("review") or {}).get("status") == "pending"]
    print(f"{len(pending)} candidates pending. For each: a=approve, e=edit then approve, "
          "r=reject, s=skip, q=quit (decisions are saved as you go).")
    for row in pending:
        print(f"\n{row['id']}  ({row.get('hard_reason') or row.get('difficulty')})\n  Q: {row['question']}"
              f"\n  expected: {row['expected_answer']}   answerable: {row['answerable']}"
              f"\n  evidence: {row['evidence']}\n  applies to: {row['applies_to']}\n  source: {row['source']}")
        show_passages(args, row)
        choice = ask("\n  decision (a/e/r/s/q)", "s").lower()
        if choice == "q":
            break
        if choice == "s":
            continue
        note = ask("  note (what you checked, or why rejected)", allow_empty=True) or None
        if choice == "e":
            row["question"] = ask("  question", row["question"])
            if row["answerable"]:
                row["expected_answer"] = ask("  expected answer", row["expected_answer"])
                for ev in row["evidence"]:
                    ev["page"] = int(ask(f"  page in {ev['document']}", str(ev["page"])))
        status = {"a": "approved", "e": "edited", "r": "rejected"}.get(choice)
        if status is None:
            continue
        if status != "rejected" and row["answerable"] and ask(
                "  did you check the page in the source document? (y/n)", "n").lower().startswith("y"):
            for ev in row["evidence"]:
                ev["page_verified"] = True
                ev["page_note"] = f"checked in the source by {reviewer}"
        row["review"] = {"status": status, "reviewer": reviewer, "date": date.today().isoformat(),
                         "note": note}
        golden.save(rows, args.golden)
        print(f"  saved: {status}")
    return 0


def cmd_pages(args: argparse.Namespace) -> int:
    rows = golden.load(args.golden)
    who = ask("Your name (recorded as the person who checked)")
    for row in rows:
        for ev in row.get("evidence") or []:
            if ev.get("page_verified"):
                continue
            print(f"\n{row['id']}: {row['question']}\n  {ev['document']}  clause {ev.get('section')}  "
                  f"page {ev.get('page')}  candidates {ev.get('page_candidates')}  ({ev.get('page_note')})")
            answer = ask("  correct page? (Enter=keep, a number=set, s=skip, q=quit)", "", allow_empty=True)
            if answer.lower() == "q":
                golden.save(rows, args.golden)
                return 0
            if answer.lower() == "s" or (not answer and ev.get("page") is None):
                continue
            if answer:
                ev["page"] = int(answer)
            ev["page_verified"], ev["page_note"] = True, f"checked in the source by {who} on {date.today().isoformat()}"
            ev.pop("page_candidates", None)
            golden.save(rows, args.golden)
    return 0


def cmd_evidence(args: argparse.Namespace) -> int:
    got = chroma_collection(args).get(where_document={"$contains": args.phrase},
                                      include=["documents", "metadatas"], limit=args.limit)
    if not got["ids"]:
        print("not found (the search is case-sensitive and exact)")
        return 1
    for i, d, m in zip(got["ids"], got["documents"], got["metadatas"], strict=True):
        text = " ".join(d.split())
        at = text.find(args.phrase)
        print(f"\n{m['source']}  page {m.get('page')}  section {m.get('section')}  "
              f"{'(superseded)' if m.get('superseded') else ''}\n  chunk {i}\n  ...{text[max(0, at - 200):at + 300]}...")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--golden", type=Path, default=golden.GOLDEN)
    ap.add_argument("--chroma-host", default="localhost")
    ap.add_argument("--chroma-port", type=int, default=8000)
    ap.add_argument("--collection", default="rahbar")
    ap.add_argument("--no-index", action="store_true", help="review without showing passages")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("validate", "add", "review", "pages"):
        sub.add_parser(name)
    ev = sub.add_parser("evidence")
    ev.add_argument("phrase")
    ev.add_argument("--limit", type=int, default=5)
    args = ap.parse_args()
    return {"validate": cmd_validate, "add": cmd_add, "review": cmd_review,
            "pages": cmd_pages, "evidence": cmd_evidence}[args.cmd](args)


if __name__ == "__main__":
    sys.exit(main())
