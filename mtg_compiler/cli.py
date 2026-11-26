"""CLI: compile bulk -> per-card DSL + index + coverage + missing-nodes.

Offline: no network calls in any subcommand. LLM use requires an explicit
--llm-stub flag (deterministic test double) or warms the file cache;
`compile` otherwise leaves residue unparseable.

Exit codes mirror the engine check-card command:
  check-card: 0 pass / 2 unsupported (+reason) / 1 fail.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


def cmd_compile(args: argparse.Namespace) -> int:
    from .pipeline import (run_compiler, write_outputs, load_overrides, OverrideError,
                           IdCollisionError)
    from .validate import load_schema
    from .engine_check import load_capabilities

    bulk = json.loads(Path(args.bulk).read_text(encoding="utf-8"))
    # Accept Scryfall bulk shapes: {"data": [...]} / {"object":"list","data":[...]} / [...]
    if isinstance(bulk, dict) and isinstance(bulk.get("data"), list):
        cards = bulk["data"]
        oracle_version = str(bulk.get("updated_at", bulk.get("version", "unknown")))
    elif isinstance(bulk, list):
        cards = bulk
        oracle_version = "unknown"
    else:
        print("error: bulk JSON must be a list or {'data': [...]}", file=sys.stderr)
        return 2
    schema = load_schema(args.schema)
    caps = load_capabilities(args.capabilities) if args.capabilities else None
    try:
        overrides = load_overrides(args.overrides)  # None (no flag) -> {}
    except OverrideError as e:
        # Fail before writing anything: no partial output/ from a bad override.
        print(f"error: {e}", file=sys.stderr)
        return 1
    deck_ids: set[str] | None = None
    if args.decklist:
        deck_ids = set()
        for line in Path(args.decklist).read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#"):
                deck_ids.add(line)
    llm_api_fn = None
    if args.llm_stub:
        from .llm import FEW_SHOTS  # noqa: F401  (documents stub shape)

        def _stub(prompt: str, temperature: int = 0):  # deterministic, offline
            return {"unparseable": True, "reason": "stub has no proposal"}

        llm_api_fn = _stub
    run = run_compiler(cards, schema, caps, overrides,
                       cache_dir=args.cache_dir, llm_api_fn=llm_api_fn,
                       decklist_ids=deck_ids, oracle_version=oracle_version)
    # Coverage stamp records oracle + schema versions for reprint tracking.
    run["coverage"]["bulkFile"] = str(args.bulk)
    try:
        summary = write_outputs(run, args.out)
    except IdCollisionError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    cov = run["coverage"]["overall"]
    print(f"wrote {summary['cards']} card files -> {summary['dir']}")
    print(f"overall: {cov}")
    if run["missing_ranking"]:
        top = run["missing_ranking"][0]
        print(f"top missing: {top['construct']} ({top['cardsAffected']} cards)")
    errored = [r for r in run["results"] if r["status"] == "compiler-error"]
    if errored:
        # Outputs are written (the report shows them); the run still fails.
        for r in errored:
            print(f"error: {r['name'] or r['oracleId']}: {r['reasons'][0]}", file=sys.stderr)
        return 1
    return 0


def cmd_check_card(args: argparse.Namespace) -> int:
    """Headless single-card check mirroring the engine CLI."""
    from .validate import load_schema, validate_against_schema, semantic_checks
    from .engine_check import (load_capabilities, check_card,
                               EXIT_PASS, EXIT_FAIL, EXIT_UNSUPPORTED)

    schema = load_schema(args.schema)
    data = json.loads(Path(args.card).read_text(encoding="utf-8"))
    if "schemaVersion" not in data:
        # C4: a missing stamp is its own error, never an implied version.
        print("fail: missing schemaVersion")
        return EXIT_FAIL
    cards = data.get("cards")
    if cards is None:
        if "id" not in data:
            print("fail: no cards in file")
            return EXIT_FAIL
        # Single-card shape (see examples/*.json): top-level schemaVersion
        # plus bare card fields. Strip the envelope key before validating
        # the card itself against the schema's card definition.
        cards = [{k: v for k, v in data.items() if k != "schemaVersion"}]
    if not cards:
        print("fail: no cards in file")
        return EXIT_FAIL
    card = cards[0]
    wrap = {"schemaVersion": data["schemaVersion"], "cards": [card]}
    errs = validate_against_schema(wrap, schema) + semantic_checks(card)
    if errs:
        print("fail:")
        for e in errs:
            print(f"  - {e}")
        return EXIT_FAIL
    if args.capabilities:
        caps = load_capabilities(args.capabilities)
        status, reasons = check_card(card, caps, dsl=wrap["schemaVersion"])
        if status == "unsupported":
            print("unsupported:")
            for r in reasons:
                print(f"  - {r}")
            return EXIT_UNSUPPORTED
    print("pass")
    return EXIT_PASS


def _compile_corpus(args, name: str):
    """Compile one named corpus. Returns (run, decks, oracle, sha, oracle_path) or an error int."""
    import hashlib
    from .corpus import CORPORA
    from .decks import load_decks, DeckError
    from .pipeline import run_compiler, load_overrides, OverrideError
    from .validate import load_schema
    from .engine_check import load_capabilities

    root = Path(__file__).resolve().parents[1]
    oracle_path = Path(getattr(args, "oracle", None) or root / CORPORA[name]["oracle"])
    decks_dir = getattr(args, "decks", None) or root / CORPORA[name]["decks"]
    raw = oracle_path.read_bytes()
    oracle = json.loads(raw.decode("utf-8"))
    sha = hashlib.sha256(raw).hexdigest()
    try:
        decks = load_decks(decks_dir)
        overrides = load_overrides(args.overrides)
    except (DeckError, OverrideError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    schema = load_schema(args.schema)
    caps = load_capabilities(args.capabilities)
    run = run_compiler(oracle["data"], schema, caps, overrides,
                       oracle_version=oracle["fetchedAt"])
    run["coverage"]["oracle"] = {"file": oracle_path.name, "sha256": sha,
                                 "source": oracle["source"], "fetchedAt": oracle["fetchedAt"]}
    missing = sorted({n for d in decks for n in d.names} - {c["name"] for c in oracle["data"]})
    if missing:
        print(f"error: deck cards missing from the oracle file: {missing}", file=sys.stderr)
        return 1
    return run, decks, oracle, sha, oracle_path


def cmd_corpus(args: argparse.Namespace) -> int:
    from .corpus import build_summary, write_summary, build_templates, write_templates, load_classes
    from .pipeline import write_outputs, IdCollisionError

    res = _compile_corpus(args, args.name)
    if isinstance(res, int):
        return res
    run, decks, oracle, sha, oracle_path = res
    try:
        write_outputs(run, args.out)  # per-card files: output/corpus/<name>/cards/ is gitignored
    except IdCollisionError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    summary = build_summary(run, decks, oracle, sha, oracle_path.name)
    write_summary(summary, args.out)
    write_templates(build_templates(run, decks, load_classes(args.classes)), args.out)
    print(f"overall: {summary['overall']}")
    errored = [r for r in run["results"] if r["status"] == "compiler-error"]
    if errored:
        print(f"error: {len(errored)} compiler-error card(s)", file=sys.stderr)
        return 1
    return 0


def cmd_corpus_combined(args: argparse.Namespace) -> int:
    """One template ranking across all named corpora (own / precon / total distinct cards)."""
    from .corpus import CORPORA, build_combined_templates, load_classes, write_combined_templates

    parts = {}
    for name in CORPORA:
        res = _compile_corpus(args, name)
        if isinstance(res, int):
            return res
        parts[name] = (res[0], res[1])
    t = build_combined_templates(parts, load_classes(args.classes))
    write_combined_templates(t, args.out)
    print(f"combined: {t['distinctCards']} unparseable cards, {t['distinctTemplates']} templates")
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="mtg-compiler",
                                description="Offline MTG oracle-text to DSL v0.1 compiler")
    sub = p.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("compile", help="compile a Scryfall bulk file")
    c.add_argument("--bulk", required=True)
    c.add_argument("--schema", required=True)
    c.add_argument("--capabilities", default=None)
    c.add_argument("--out", required=True)
    c.add_argument("--overrides", default=None)
    c.add_argument("--cache-dir", default=None)
    c.add_argument("--decklist", default=None)
    c.add_argument("--llm-stub", action="store_true",
                   help="use deterministic offline stub (never network)")
    c.set_defaults(func=cmd_compile)
    o = sub.add_parser("corpus", help="compile a named deck corpus and write its summary")
    o.add_argument("--name", required=True, choices=("own", "precon"),
                   help="own = data/decks + corpus-oracle; precon = data/decks-precon + precon-oracle")
    o.add_argument("--oracle", default=None, help="override the oracle file of --name")
    o.add_argument("--decks", default=None, help="override the deck folder of --name")
    o.add_argument("--schema", required=True)
    o.add_argument("--capabilities", required=True)
    o.add_argument("--out", required=True, help="output folder, e.g. output/corpus/own")
    o.add_argument("--overrides", default=None)
    o.add_argument("--classes", default="data/blocker_classes.json",
                   help="hand classification of templates (default class is ?)")
    o.set_defaults(func=cmd_corpus)
    m = sub.add_parser("corpus-combined", help="one template ranking across all corpora")
    m.add_argument("--schema", required=True)
    m.add_argument("--capabilities", required=True)
    m.add_argument("--out", required=True, help="e.g. output/corpus")
    m.add_argument("--overrides", default=None)
    m.add_argument("--classes", default="data/blocker_classes.json")
    m.set_defaults(func=cmd_corpus_combined, oracle=None, decks=None)
    k = sub.add_parser("check-card", help="validate + engine-check one card file")
    k.add_argument("card")
    k.add_argument("--schema", required=True)
    k.add_argument("--capabilities", default=None)
    k.set_defaults(func=cmd_check_card)
    from .version import ENGINE_VERSION
    pinned = f"capabilities-{ENGINE_VERSION}.json"
    n = sub.add_parser("intake", help="judge a batch of externally translated v0.6-style cards, stamped at the current v0.6-path schema (docs/V06_INTAKE.md)")
    n.add_argument("--in", dest="in_dir", required=True, help="directory of <oracleId>.json translation files")
    n.add_argument("--batch", required=True, help="batch id; ids must sort in batch order")
    n.add_argument("--out", default="output/v06")
    n.add_argument("--schema", default="schema/card-dsl.v0.12.json")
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
