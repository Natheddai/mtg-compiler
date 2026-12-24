#!/usr/bin/env python3
"""Text check (ruling COMPILER-2026-12-23-c9a section 4): every fully supported card, turned back into rules text by
`render_check.py` (which imports nothing from the compiler), against its official text. Fails on a `flag` or an
`unread` card that is not on the reviewed list `tools/text_check_reviewed.txt`.

Reads the records `tools/corpus_line.py` has just written (`output/v06/corpus-cards.jsonl`): no second compile.
`--hashes` prints the reviewed-list line of every card that fails, to be completed with a reason after reading it.
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import sys
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import render_check  # noqa: E402

RECORDS = ROOT / "output" / "v06" / "corpus-cards.jsonl"
ORACLE = ROOT / "data" / "oracle" / "oracle-cards-20261127.jsonl.gz"
REVIEWED = ROOT / "tools" / "text_check_reviewed.txt"


def oracle_entries(path: Path = ORACLE) -> dict[str, dict]:
    """name (NFC) -> oracle entry, the Commander-legal one where two share a name."""
    out: dict[str, dict] = {}
    with gzip.open(path, "rt", encoding="utf-8") as f:
        for line in f:
            c = json.loads(line)
            name = unicodedata.normalize("NFC", c["name"])
            if name not in out or c.get("legalities", {}).get("commander") == "legal":
                out[name] = c
    return out


def card_hash(card: dict, scry: dict) -> str:
    """Of the compiled card (its DSL stamp aside) and its official text: a reviewed entry lapses when either changes."""
    faces = scry.get("card_faces") or [scry]
    text = [f.get("oracle_text", "") for f in faces]
    body = json.dumps([card, text], sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(body.encode("utf-8")).hexdigest()[:16]


def judge(card: dict, scry: dict) -> tuple[str, list, list]:
    """("match" | "flag" | "unread", problems, unread)."""
    try:
        problems, unread = render_check.check({"name": scry["name"], "decks": [], "dsl": card, "scry": scry})
    except (render_check.Unread, KeyError, TypeError, IndexError, AttributeError) as ex:
        problems, unread = [], [f"{type(ex).__name__}: {ex}"]
    return ("unread" if unread else "flag" if problems else "match"), problems, unread


def read_reviewed(path: Path = REVIEWED) -> dict[str, tuple[str, str]]:
    """name -> (reason, hash)."""
    out: dict[str, tuple[str, str]] = {}
    for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip() or line.startswith("#"):
            continue
        parts = [p.strip() for p in line.split("|")]
        if len(parts) != 3 or not all(parts) or parts[0] in out:
            raise SystemExit(f"{path.name}:{n}: want one 'name | reason | hash' line per card")
        out[parts[0]] = (parts[1], parts[2])
    return out


def run(cards: dict[str, dict], scry: dict[str, dict], reviewed: dict[str, tuple[str, str]]) -> tuple[dict, list, list]:
    """(counts, failures [(name, result, details, hash)], stale reviewed names)."""
    counts = {"match": 0, "flag": 0, "unread": 0, "reviewed": 0}
    failures, used = [], set()
    for name in sorted(cards):
        result, problems, unread = judge(cards[name], scry[name])
        counts[result] += 1
        if result == "match":
            continue
        digest = card_hash(cards[name], scry[name])
        if name in reviewed and reviewed[name][1] == digest:
            used.add(name)
            counts["reviewed"] += 1
        else:
            failures.append((name, result, unread or problems, digest))
    return counts, failures, sorted(set(reviewed) - used)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--records", default=str(RECORDS))
    p.add_argument("--hashes", action="store_true")
    args = p.parse_args(argv)
    cards = {}
    with open(args.records, encoding="utf-8") as f:
        for line in f:
            r = json.loads(line)
            if r["fullySupported"]:
                cards[r["name"]] = r["card"]
    counts, failures, stale = run(cards, oracle_entries(), read_reviewed())
    print(f"text check: {len(cards)} fully supported cards: {counts['match']} match, {counts['flag']} flagged, "
          f"{counts['unread']} unread, {counts['reviewed']} on the reviewed list, {len(failures)} fail")
    for name, result, details, digest in failures:
        print(f"{name} | ? | {digest}" if args.hashes else
              f"FAIL {name} ({result}): {json.dumps(details, ensure_ascii=False)[:700]}")
    for name in stale:
        print(f"stale reviewed entry (remove it): {name}")
    return 1 if failures or stale or not cards else 0


if __name__ == "__main__":
    sys.exit(main())
