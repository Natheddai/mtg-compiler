#!/usr/bin/env python3
"""Fetch oracle data for every card in data/decks/ from Scryfall, once.

Run by the user on their own machine (Windows, macOS or Linux; Python 3.10+,
standard library only), from the repository root:

    python tools/fetch_oracle.py

It reads every decklist with the compiler's own parser, collects the
distinct card names, and asks Scryfall's /cards/collection endpoint for
them in batches of 75 (3 requests for the current decks, 100 ms apart).
It writes data/oracle/corpus-oracle.json:

    {"source": ..., "fetchedAt": "YYYY-MM-DD", "fields": [...], "data": [...]}

with each card trimmed to the fields the compiler reads, cards sorted by
name, UTF-8, LF line endings, sorted keys. The "data" list makes the file
usable directly as `compile --bulk`.

It fails, writing nothing, if Scryfall can't be reached or answers with an
error. If any name is missed (reported not found, no card returned, or a card
returned whose name isn't exactly (NFC) one of the names asked for), it
prints every miss, exits 1, and writes data/oracle/corpus-oracle.partial.json
(the cards that were found, plus a "missing" list) and data/oracle/not-found.txt
(one missed name per line). It never writes corpus-oracle.json unless every
name was found; a complete run also removes stale partial/not-found files.

This is the only code in the repository that touches the network. Nothing
in mtg_compiler/ or tests/ imports it (tests/test_offline_guard.py).
"""

from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import sys
import time
import unicodedata
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))  # run as a script: make mtg_compiler importable

from mtg_compiler.decks import DeckError, load_decks  # noqa: E402
from mtg_compiler.oracle_fields import CARD_FIELDS, trim_card  # noqa: E402
from mtg_compiler.version import ENGINE_VERSION  # noqa: E402

API = "https://api.scryfall.com/cards/collection"
BATCH = 75          # Scryfall's limit per /cards/collection request
PAUSE_S = 0.1       # Scryfall asks for 50-100 ms between requests
USER_AGENT = f"mtg-compiler-fetch-oracle/{ENGINE_VERSION}"


def fail(msg: str) -> int:
    print(f"error: {msg}", file=sys.stderr)
    print("nothing was written.", file=sys.stderr)
    return 1


def post_batch(names: list[str]) -> dict:
    body = json.dumps({"identifiers": [{"name": n} for n in names]}).encode("utf-8")
    req = urllib.request.Request(API, data=body, method="POST", headers={
        "User-Agent": USER_AGENT,
        "Accept": "application/json",
        "Content-Type": "application/json",
    })
    with urllib.request.urlopen(req, timeout=60) as resp:
        return json.loads(resp.read().decode("utf-8"))


def main(argv: list[str] | None = None, post=None) -> int:
    post = post or post_batch  # `post` lets a test inject a stub transport
    for stream in (sys.stdout, sys.stderr):  # never crash printing a name
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="backslashreplace")
    ap = argparse.ArgumentParser(
        prog="fetch_oracle.py",
        description="Fetch Scryfall oracle data for every card in the decklists "
                    "(once; the result is committed as data).")
    ap.add_argument("--decks", default=str(ROOT / "data" / "decks"),
                    help="folder of Moxfield .txt decklists (default: data/decks)")
    ap.add_argument("--out", default=str(ROOT / "data" / "oracle" / "corpus-oracle.json"),
                    help="file to write (default: data/oracle/corpus-oracle.json)")
    ap.add_argument("--dry-run", action="store_true",
                    help="parse the decks and list the names; no network, writes nothing")
    args = ap.parse_args(argv)

    try:
        decks = load_decks(args.decks)
    except DeckError as e:
        return fail(str(e))
    wanted = sorted({line.name for deck in decks for line in deck.lines})
    if args.dry_run:
        for name in wanted:
            print(name)
        print(f"dry run: {len(wanted)} distinct names from {len(decks)} decks; "
              f"{-(-len(wanted) // BATCH)} requests would be made")
        return 0

    found: list[dict] = []
    not_found: list[str] = []
    for i in range(0, len(wanted), BATCH):
        if i:
            time.sleep(PAUSE_S)
        try:
            resp = post(wanted[i:i + BATCH])
        except urllib.error.HTTPError as e:
            detail = e.read().decode("utf-8", "replace")[:300]
            return fail(f"Scryfall answered HTTP {e.code}: {detail}")
        except urllib.error.URLError as e:
            hint = ""
            if "CERTIFICATE_VERIFY_FAILED" in str(e.reason):
                hint = (" (on macOS with a python.org install, run "
                        "'Install Certificates.command' from the Python folder)")
            return fail(f"cannot reach api.scryfall.com: {e.reason}{hint}")
        except (TimeoutError, OSError) as e:
            return fail(f"cannot reach api.scryfall.com: {e}")
        found.extend(resp.get("data", []))
        not_found.extend(json.dumps(x, ensure_ascii=False) for x in resp.get("not_found", []))

    wanted_set = set(wanted)
    by_name: dict[str, dict] = {}
    misses: list[str] = [f"not found by Scryfall: {nf}" for nf in not_found]
    for card in found:
        name = unicodedata.normalize("NFC", card.get("name", ""))
        if name not in wanted_set:
            misses.append(f"returned a card not asked for: {name!r}")
            continue
        by_name[name] = card
    missing = sorted(wanted_set - set(by_name))
    for name in missing:
        misses.append(f"no card for: {name}")

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    partial = out.with_name(out.stem + ".partial.json")
    notfound = out.parent / "not-found.txt"
    payload = {
        "source": API,
        "fetchedAt": datetime.datetime.now(datetime.timezone.utc).date().isoformat(),
        "fields": list(CARD_FIELDS),
        "data": [trim_card(by_name[n]) for n in wanted if n in by_name],
    }
    if misses:
        payload["missing"] = missing
        _write(partial, payload)
        notfound.write_bytes(("\n".join(missing) + "\n").encode("utf-8"))
        print(f"error: {len(missing)} of {len(wanted)} names missed:", file=sys.stderr)
        for m in misses:
            print(f"  {m}", file=sys.stderr)
        print(f"wrote {len(payload['data'])} cards -> {partial} and the misses -> {notfound}; "
              f"{out.name} was NOT written.", file=sys.stderr)
        return 1
    _write(out, payload)
    for stale in (partial, notfound):
        if stale.exists():
            stale.unlink()
    digest = hashlib.sha256(out.read_bytes()).hexdigest()
    print(f"wrote {len(wanted)} cards -> {out} sha256 {digest}")
    return 0


def _write(path: Path, payload: dict) -> None:
    text = json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_bytes(text.encode("utf-8"))  # bytes: LF on every OS
    tmp.replace(path)


if __name__ == "__main__":
    sys.exit(main())
