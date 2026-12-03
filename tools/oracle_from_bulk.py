#!/usr/bin/env python3
"""Build a trimmed oracle file for ONE decklist from a Scryfall "Oracle Cards" bulk file already in the repo (C1: no
network). The offline twin of `fetch_oracle.py`: the same decklist parser, the same `trim_card`, the same output shape,
the same all-or-nothing rule (a missed name writes nothing and exits 1).

    python tools/oracle_from_bulk.py data/decks/slow_samurai.txt data/oracle/slow-samurai-oracle.json \\
        [--bulk data/oracle/oracle-cards-20261127.jsonl.gz]

A name matches a bulk row by its exact (NFC) `name`; the bulk file lists one row per oracle card, so a card printed in
several sets is one row.
"""

from __future__ import annotations

import argparse
import gzip
import json
import sys
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from mtg_compiler.decks import DeckError, load_deck  # noqa: E402
from mtg_compiler.oracle_fields import CARD_FIELDS, trim_card  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="oracle_from_bulk.py")
    ap.add_argument("deck")
    ap.add_argument("out")
    ap.add_argument("--bulk", default=str(next((ROOT / "data" / "oracle").glob("oracle-cards-*.jsonl.gz"))))
    args = ap.parse_args(argv)
    try:
        deck = load_deck(Path(args.deck))
    except DeckError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    wanted = sorted({line.name for line in deck.lines})
    by_name: dict[str, dict] = {}
    with gzip.open(args.bulk, "rt", encoding="utf-8") as fh:
        for row in map(json.loads, fh):
            name = unicodedata.normalize("NFC", row.get("name", ""))
            if name in wanted and name not in by_name:
                by_name[name] = row
    missing = [n for n in wanted if n not in by_name]
    if missing:
        print(f"error: {len(missing)} names not in the bulk file; nothing written:", *missing, sep="\n  ", file=sys.stderr)
        return 1
    payload = {"source": f"built offline from {Path(args.bulk).name} (Scryfall oracle_cards bulk, user-downloaded) "
                         f"by tools/oracle_from_bulk.py with fetch_oracle.py's trim_card",
               "fetchedAt": (lambda d: f"{d[:4]}-{d[4:6]}-{d[6:8]}")(Path(args.bulk).name.split("-")[-1].split(".")[0]),
               "fields": list(CARD_FIELDS), "data": [trim_card(by_name[n]) for n in wanted]}
    Path(args.out).write_bytes((json.dumps(payload, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode("utf-8"))
    print(f"wrote {len(payload['data'])} cards -> {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
