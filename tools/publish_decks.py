"""Publish the four decks as engine-loadable files (ruling COMPILER-2026-12-04-d3a955c, slice 6, compiler half).

One file per deck, ``output/decks/<deck>.json``, plus ``output/decks/SHA256SUMS`` over those files.
The compiler only *states* what is supported; it never substitutes one card for another (the engine's
stand-in rule is the engine's job). A commander that is not supported is listed like any other card.

Every number here is the deck report's own: non-basic cards are judged by ``deck_report.build_report``
(compile + the compiler's ManifestOracle check + the engine's vendored checker), and each basic land by
the same ``judge_card``. A card is in ``cards`` only if it is fully supported, i.e. the real checker
passed it (C4: nothing is guessed). Without the .NET runtime this tool refuses to write anything, rather
than publish an unchecked deck.

File layout (key order fixed, indent 2, UTF-8, trailing newline; C5):

    engine, dsl            the pin and the stamp (the manifest's ``dsl``)
    deck                   the decklist file stem
    commander              the ``[Commander...]`` line's card name
    colorIdentity          the commander's, from Oracle (WUBRG order)
    list                   every decklist line, decklist order:
                             name, count, status; for a card that is not supported also
                             ``blocker`` (first blocker phrase) and ``refusal`` (the deck report's
                             compiler reason, or null)
    cards                  the compiled card of every supported distinct name, decklist order, the very
                           object ``check-card`` receives as ``{"schemaVersion": dsl, "cards": [card]}``

``status`` is ``supported`` or the deck report's own outcome for the card: ``residue`` (the compiler left
text unread), ``compiler_unsupported`` (the manifest check refused it), ``checker_<verdict>`` (the engine
checker said unsupported/fail) or ``oracle_missing``.

    python tools/publish_decks.py        # -> output/decks/
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

from mtg_compiler.corpus import is_basic  # noqa: E402
from mtg_compiler.decks import load_decks  # noqa: E402
from mtg_compiler.engine_checkcard import checker_available  # noqa: E402
from mtg_compiler.oracle_v06 import ManifestOracle  # noqa: E402
from mtg_compiler.version import ENGINE_VERSION  # noqa: E402
from deck_report import ORACLE_STAMP, _oracle_by_name, build_report, compile_card, judge_card  # noqa: E402

WUBRG = "WUBRG"


def _status(rec: dict) -> str:
    if rec["fullySupported"]:
        return "supported"
    if rec["residue"] == ["oracle:missing"]:
        return "oracle_missing"
    if rec["residue"]:
        return "residue"
    if rec["compilerVerdict"] == "unsupported":
        return "compiler_unsupported"
    return f"checker_{str(rec['checkerVerdict']).replace(' ', '_')}"


def _blocker(rec: dict) -> str | None:
    if rec["residue"]:
        return rec["residue"][0]
    return rec["compilerReason"] or (None if rec["checkerVerdict"] in (None, "pass") else
                                      f"engine checker: {rec['checkerVerdict']}")


def build_decks(decks_dir: Path, oracle_paths: list[Path], manifest: dict, schema: dict,
                dsl: str = ORACLE_STAMP) -> dict[str, dict]:
    """-> {deck slug: file content}. Raises RuntimeError without the engine checker (C4)."""
    if not checker_available():
        raise RuntimeError("publish_decks: the engine checker is unavailable (no .NET 8 runtime), so no "
                           "card can be called supported; refusing to publish")
    by_name = _oracle_by_name(oracle_paths)
    decks = sorted(load_decks(decks_dir), key=lambda d: d.slug)
    report = build_report(decks_dir, oracle_paths, manifest, schema, dsl=dsl, use_checker=True)
    oracle = ManifestOracle(manifest)
    records: dict[str, dict] = dict(report["cards"])
    for d in decks:  # basic lands: the same judge_card the non-basic cards went through
        for line in d.lines:
            if is_basic(line.name) and line.name not in records:
                records[line.name] = judge_card(line.name, by_name.get(line.name), oracle, schema, dsl,
                                                True, manifest)
    compiled: dict[str, dict] = {}
    for name, rec in records.items():
        if rec["fullySupported"]:
            card, phrases = compile_card(by_name[name], dsl, manifest)
            assert card is not None and not phrases, f"{name}: judged supported but does not compile"
            compiled[name] = card
    out: dict[str, dict] = {}
    for d in decks:
        cmdr = d.commander.name
        scry = by_name.get(cmdr)
        if scry is None:
            raise RuntimeError(f"publish_decks: {d.slug}: commander {cmdr!r} is not in the oracle files")
        identity = [c for c in WUBRG if c in scry.get("color_identity", [])]
        entries, cards, seen = [], [], set()
        for line in d.lines:
            rec = records[line.name]
            entry = {"name": line.name, "count": line.qty, "status": _status(rec)}
            if not rec["fullySupported"]:
                entry["blocker"] = _blocker(rec)
                entry["refusal"] = rec["compilerReason"]
            entries.append(entry)
            if rec["fullySupported"] and line.name not in seen:
                seen.add(line.name)
                cards.append(compiled[line.name])
        out[d.slug] = {"engine": ENGINE_VERSION, "dsl": dsl, "deck": d.slug, "commander": cmdr,
                       "colorIdentity": identity, "list": entries, "cards": cards}
    return out


def render(doc: dict) -> bytes:
    return (json.dumps(doc, indent=2, ensure_ascii=False) + "\n").encode("utf-8")


def sha256sums(files: dict[str, bytes]) -> bytes:
    return "".join(f"{hashlib.sha256(files[n]).hexdigest()}  {n}\n" for n in sorted(files)).encode("ascii")


def build_arg_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--decks", default="data/decks")
    p.add_argument("--oracle", nargs="+",
                   default=["data/oracle/corpus-oracle.json", "data/oracle/slow-samurai-oracle.json"])
    p.add_argument("--capabilities", default=f"capabilities-{ENGINE_VERSION}.json")
    p.add_argument("--schema", default=f"schema/card-dsl.v{ORACLE_STAMP}.json")
    p.add_argument("--out", default="output/decks")
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_arg_parser().parse_args(argv)
    manifest = json.loads(Path(args.capabilities).read_text(encoding="utf-8"))
    schema = json.loads(Path(args.schema).read_text(encoding="utf-8"))
    docs = build_decks(Path(args.decks), [Path(p) for p in args.oracle], manifest, schema)
    files = {f"{slug}.json": render(doc) for slug, doc in docs.items()}
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    for stale in out.glob("*.json"):  # a deck removed from data/decks must not linger
        if stale.name not in files:
            stale.unlink()
    for name, data in files.items():
        (out / name).write_bytes(data)
    (out / "SHA256SUMS").write_bytes(sha256sums(files))
    return 0


if __name__ == "__main__":
    sys.exit(main())
