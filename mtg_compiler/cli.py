"""CLI: judge externally translated cards (docs/V06_INTAKE.md). Offline: no network in any subcommand.
The deck report and the corpus line are tools/deck_report.py and tools/corpus_line.py."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


def build_parser() -> argparse.ArgumentParser:
    from .version import ENGINE_VERSION, manifest_dsl
    p = argparse.ArgumentParser(prog="mtg-compiler",
                                description="Offline MTG card compiler: intake of external translations")
    sub = p.add_subparsers(dest="cmd", required=True)
    pinned = f"capabilities-{ENGINE_VERSION}.json"
    n = sub.add_parser("intake", help="judge a batch of externally translated v0.6-style cards, stamped at the current v0.6-path schema (docs/V06_INTAKE.md)")
    n.add_argument("--in", dest="in_dir", required=True, help="directory of <oracleId>.json translation files")
    n.add_argument("--batch", required=True, help="batch id; ids must sort in batch order")
    n.add_argument("--out", default="output/v06")
    n.add_argument("--schema", default=f"schema/card-dsl.v{manifest_dsl()}.json")
    n.add_argument("--capabilities", default=pinned)
    n.add_argument("--oracle", nargs="+", default=None, help="oracle data files (default: the vendored ones)")
    n.add_argument("--overrides", default="overrides")
    n.add_argument("--reviews", default="reviews")
    n.set_defaults(func=cmd_intake)
    sp = sub.add_parser("intake-split", help="split pasted model output (FILE blocks) into one file per card")
    sp.add_argument("--text", required=True, help="the pasted model output")
    sp.add_argument("--out", required=True, help="batch directory to write <name>.json files into")
    sp.set_defaults(func=cmd_intake_split)
    q = sub.add_parser("intake-queue", help="list cards still needing a v0.6 translation")
    q.add_argument("--out", required=True)
    q.add_argument("--store", default="output/v06/store")
    q.add_argument("--oracle", nargs="+", default=None)
    q.add_argument("--overrides", default="overrides")
    q.add_argument("--limit", type=int, default=None)
    q.set_defaults(func=cmd_intake_queue)
    return p


def cmd_intake(args: argparse.Namespace) -> int:
    import re
    from .intake_v06 import DEFAULT_ORACLE, run_intake
    from .validate import load_schema
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", args.batch):
        print(f"fail: batch id {args.batch!r} must be [A-Za-z0-9._-]")
        return 1
    manifest = json.loads(Path(args.capabilities).read_text(encoding="utf-8"))
    res = run_intake(args.in_dir, args.batch, args.out, schema=load_schema(args.schema), manifest=manifest,
                     oracle_paths=args.oracle or DEFAULT_ORACLE, overrides_dir=args.overrides,
                     reviews_dir=args.reviews)
    print(f"batch {res['batch']}: {res['files']} files {res['counts']}")
    return 0


def cmd_intake_split(args: argparse.Namespace) -> int:
    from .intake_split import SplitError, split_blocks
    try:
        files = split_blocks(Path(args.text).read_text(encoding="utf-8"))
    except SplitError as e:
        for err in e.errors:
            print(f"fail: {err}")
        return 1
    out = Path(args.out)
    clash = [n for n, _ in files if (out / n).exists()]
    if clash:
        print(f"fail: exists, not overwriting: {', '.join(clash)}")
        return 1
    out.mkdir(parents=True, exist_ok=True)
    for name, body in files:
        (out / name).write_text(body, encoding="utf-8")
    print(f"split {len(files)} blocks -> {out}")
    return 0


def cmd_intake_queue(args: argparse.Namespace) -> int:
    from .intake_v06 import DEFAULT_ORACLE, build_queue
    rows = build_queue(args.oracle or DEFAULT_ORACLE, args.store, args.overrides)
    if args.limit is not None:
        rows = rows[:args.limit]
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text("".join(json.dumps(r, sort_keys=True, ensure_ascii=False) + "\n" for r in rows),
                              encoding="utf-8")
    print(f"queued {len(rows)} cards -> {args.out}")
    return 0


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
