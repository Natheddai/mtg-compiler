#!/usr/bin/env python3
"""Quick all-card comparison (ruling COMPILER-2026-12-31-groundwork section 2): compile every card of the pool
**without** the engine checker and compare the card data, the unread phrases and the compiler's verdict with a saved
run or another checkout.

    python tools/compare_cards.py --save /tmp/before.jsonl     # save this checkout's result
    python tools/compare_cards.py /tmp/before.jsonl            # compare this checkout with the saved run
    python tools/compare_cards.py ../other-checkout            # compile the other checkout too, and compare

Prints the number of cards that differ and the first names, and exits 1 when any differ. It says nothing about the
checker: a card's support still comes from `tools/corpus_line.py`, minutes instead of seconds. The other checkout is
read with this file's code, so it needs no copy of this tool.
"""

from __future__ import annotations

import argparse
import json
import multiprocessing
import os
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
FIELDS = ("card", "residue", "compilerVerdict", "compilerReason", "strippedCostText")
_ctx: dict = {}


def _load(root: str) -> None:
    """Each process imports the compiler of the checkout `root` and holds its own oracle (it keeps findings)."""
    sys.path[:0] = [str(Path(root) / "tools"), root]
    import corpus_line
    _ctx.update(corpus_line.load_context(), line=corpus_line)


def _judge(card: dict) -> tuple[str, str]:
    line = _ctx["line"]
    rec = line.judge_card(card["name"], card, _ctx["oracle"], _ctx["schema"], line.ORACLE_STAMP, False, _ctx["manifest"])
    return line.nfc(card["name"]), json.dumps({k: rec.get(k) for k in FIELDS}, sort_keys=True, ensure_ascii=False)


def run(root: Path, jobs: int) -> dict[str, str]:
    """name -> the card's result as one JSON line, for every card in the pool of the checkout `root`."""
    _load(str(root))   # here first: a checkout that does not import stops the run, where a pool would start workers for ever
    line = _ctx["line"]
    cards = line.universe_of(line.read_oracle(line.ORACLE_FILE))
    with multiprocessing.get_context("spawn").Pool(jobs, _load, (str(root),)) as pool:
        out = dict(pool.imap_unordered(_judge, cards, chunksize=100))
    if len(out) != len(cards):
        raise SystemExit("compare_cards: two cards share a name")
    return out


def save(path: Path, rows: dict[str, str]) -> None:
    path.write_text("".join(f"{json.dumps(n, ensure_ascii=False)}\t{rows[n]}\n" for n in sorted(rows)), encoding="utf-8")


def read_saved(path: Path) -> dict[str, str]:
    with path.open(encoding="utf-8", newline="\n") as f:
        return {json.loads(n): r for n, r in (line.rstrip("\n").split("\t", 1) for line in f)}


def differences(before: dict[str, str], after: dict[str, str]) -> list[tuple[str, str]]:
    """(name, what differs) for every card whose result is not the same, sorted by name."""
    out = []
    for n in sorted(set(before) | set(after)):
        if before.get(n) == after.get(n):
            continue
        if n not in before or n not in after:
            out.append((n, "only after" if n in after else "only before"))
            continue
        b, a = json.loads(before[n]), json.loads(after[n])
        out.append((n, ", ".join(k for k in FIELDS if b[k] != a[k])))
    return out


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("before", nargs="?", help="a saved run, or the folder of another checkout")
    p.add_argument("--save", metavar="FILE", help="write this checkout's run")
    p.add_argument("--show", type=int, default=20, help="how many names to print")
    p.add_argument("--jobs", type=int, default=os.cpu_count() or 1)
    p.add_argument("--root", default=str(HERE), help=argparse.SUPPRESS)
    args = p.parse_args(argv)
    if not args.before and not args.save:
        p.error("name a saved run or a checkout to compare with, or use --save")
    if args.before and not Path(args.before).exists():
        p.error(f"no such file or folder: {args.before}")
    after = run(Path(args.root).resolve(), args.jobs)
    if args.save:
        save(Path(args.save), after)
    if not args.before:
        print(f"{len(after)} cards saved to {args.save}")
        return 0
    if Path(args.before).is_dir():
        with tempfile.TemporaryDirectory() as tmp:
            other = Path(tmp) / "other.jsonl"
            subprocess.run([sys.executable, __file__, "--root", args.before, "--save", str(other),
                            "--jobs", str(args.jobs)], check=True, stdout=subprocess.DEVNULL)
            before = read_saved(other)
    else:
        before = read_saved(Path(args.before))
    diff = differences(before, after)
    print(f"{len(diff)} of {len(set(before) | set(after))} cards differ")
    for name, what in diff[:args.show]:
        print(f"  {name}: {what}")
    if len(diff) > args.show:
        print(f"  ... and {len(diff) - args.show} more")
    return 1 if diff else 0


if __name__ == "__main__":
    sys.exit(main())
