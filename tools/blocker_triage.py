"""Blocker triage (ruling 2026-11-27-a81c4fc item 1): sort every blocker of every deck card that is not
fully supported into "compiler-only" (the vendored manifest already declares a shape for it) or
"engine gap" (it needs something the manifest does not declare).

Reads the committed ``output/v06/deck-report.json`` and the hand-classified
``data/blocker_triage.json``. The classification is judgement, so this tool refuses to guess (C4): an
unclassified blocker or a stale entry is an error. Every compiler-only capability must carry a witness
card that is schema-valid and accepted by the compiler's ``ManifestOracle``, plus manifest paths and a
``COMPILER_README.md`` section that exist. A card the triage calls a free win (every blocker compiler-only) is
checked on the whole card, not only its witness phrases: its type line must load on its own (ruling
2026-12-05-b9fede7 item 3; the miss was two Enchantment Creatures). A proposed node shape is a note for the engine, never a
schema change (C2). An "engine gap" label is not machine-proved.

    python tools/blocker_triage.py      # -> output/v06/blocker-triage.md + .json
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from mtg_compiler.normalize import parse_type_line  # noqa: E402
from mtg_compiler.oracle_v06 import ManifestOracle, schema_first_verdicts  # noqa: E402
from mtg_compiler.version import ENGINE_VERSION, manifest_dsl  # noqa: E402

STAMP = manifest_dsl()
COMPILER_ONLY, ENGINE_GAP = "compiler-only", "engine-gap"

_SELF_RE = re.compile(r"\bthis (?:creature|land|artifact|enchantment|equipment|aura)\b", re.IGNORECASE)
_HYBRID_RUN_RE = re.compile(r"(?:\{[^{}TQ]+\})*\{[^{}]*/[^{}]*\}(?:\{[^{}TQ]+\})*")
_MANA_RUN_RE = re.compile(r"(?:\{(?:[0-9]+|[WUBRGCX])\})+")
_NUMBER_RE = re.compile(r"(?<![\w{])(?:\d+|two|three|four|five|six|seven|eight|nine|ten)(?![\w}])")
# Reasons the compiler writes itself, kept verbatim (they are not oracle text).
_VERBATIM = ("needs intrinsic mana", "stripped reminder text ", "layout '", "no residue:", "oracle:")


class TriageError(ValueError):
    """The classification does not fit the deck report, or one of its claims does not check out."""


def normalize_phrase(phrase: str) -> str:
    """Group key: self-references become ~, mana-symbol runs {M} (a run with a hybrid symbol {H}),
    numbers N, and the words are lower-cased."""
    if phrase.startswith(_VERBATIM):
        return phrase
    out = _SELF_RE.sub("~", phrase.strip())
    out = _HYBRID_RUN_RE.sub("{H}", out)
    out = _MANA_RUN_RE.sub("{M}", out)
    parts = re.split(r"(\{[^}]*\})", out)
    return "".join(p if p.startswith("{") else _NUMBER_RE.sub("N", p.lower()) for p in parts)


def blockers(rec: dict) -> list[str]:
    """A card's blockers: its residue sentences, or, with none, why it still is not supported."""
    if rec["residue"]:
        return list(rec["residue"])
    if rec["compilerVerdict"] == "unsupported":
        return [f"no residue: compiler unsupported ({rec['compilerReason']})"]
    return [f"no residue: checker {rec['checkerVerdict']}"]


def build_triage(report: dict, triage: dict) -> dict:
    caps, classified = triage["capabilities"], triage["phrases"]
    # `decks` (optional): the decks this classification was written for; a later deck is triaged by its own ruling
    scope = None if "decks" not in triage else {n for d in triage["decks"] for n in report["decks"][d]["names"]}
    cards = {n: list(dict.fromkeys(normalize_phrase(p) for p in blockers(r)))
             for n, r in sorted(report["cards"].items()) if not r["fullySupported"] and (scope is None or n in scope)}
    seen = {p for phrases in cards.values() for p in phrases}
    missing = sorted(seen - set(classified))
    if missing:
        raise TriageError(f"unclassified blockers ({len(missing)}): " + " | ".join(missing))
    stale = sorted(set(classified) - seen)
    if stale:
        raise TriageError(f"stale entries ({len(stale)}): " + " | ".join(stale))
    for phrase, ids in classified.items():
        unknown = [i for i in ids if i not in caps]
        if unknown or not ids:
            raise TriageError(f"{phrase!r} names unknown or no capability: {unknown}")

    def klass(ids):
        return COMPILER_ONLY if all(caps[i]["class"] == COMPILER_ONLY for i in ids) else ENGINE_GAP

    groups = []
    for phrase in sorted(seen):
        hit = [n for n, ps in cards.items() if phrase in ps]
        groups.append({"phrase": phrase, "count": len(hit), "cards": hit,
                       "class": klass(classified[phrase]), "capabilities": classified[phrase]})
    needs = {n: {i for p in ps for i in classified[p]} for n, ps in cards.items()}
    gaps_of = {n: {i for i in ids if caps[i]["class"] == ENGINE_GAP} for n, ids in needs.items()}
    one_group = [{"card": n, "group": ps[0]} for n, ps in cards.items()
                 if len(ps) == 1 and not gaps_of[n]]
    all_compiler_only = [{"card": n, "groups": ps, "capabilities": sorted(needs[n])}
                         for n, ps in cards.items() if not gaps_of[n]]
    one_gap = [{"card": n, "gap": next(iter(g)),
                "alsoNeedsCompilerWork": any(caps[i]["class"] == COMPILER_ONLY for i in needs[n])}
               for n, g in gaps_of.items() if len(g) == 1]
    engine_gaps = []
    for gid, cap in caps.items():
        blocked = [n for n, g in gaps_of.items() if gid in g]
        if cap["class"] == ENGINE_GAP and blocked:
            engine_gaps.append({"id": gid, "title": cap["title"], "cardsBlocked": blocked,
                                "cardsUnblocked": [n for n in blocked if gaps_of[n] == {gid}],
                                "proposedNodeShape": cap["proposedNodeShape"]})
    engine_gaps.sort(key=lambda g: (-len(g["cardsUnblocked"]), -len(g["cardsBlocked"]), g["id"]))
    return {"engineVersion": ENGINE_VERSION, "cardsNotFullySupported": len(cards), "groups": groups,
            "oneCompilerOnlyGroupAway": one_group, "allBlockersCompilerOnly": all_compiler_only,
            "oneEngineGapAway": one_gap, "engineGaps": engine_gaps}


def _has_path(doc, dotted: str) -> bool:
    for part in dotted.split("."):
        if not isinstance(doc, dict) or part not in doc:
            return False
        doc = doc[part]
    return True


def check_capabilities(triage: dict, manifest: dict, schema: dict, readme: str) -> None:
    """Verify what can be verified about each capability; raise TriageError on the first failure."""
    oracle = ManifestOracle(manifest)
    headings = [line.lstrip("# ") for line in readme.splitlines() if line.startswith("## ")]
    for cid, cap in triage["capabilities"].items():
        if cap.get("class") == ENGINE_GAP:
            if not cap.get("title") or not cap.get("proposedNodeShape"):
                raise TriageError(f"{cid}: an engine gap needs a title and a proposedNodeShape (C2)")
            continue
        if cap.get("class") != COMPILER_ONLY:
            raise TriageError(f"{cid}: unknown class {cap.get('class')!r}")
        for path in cap.get("manifest") or [""]:
            if not _has_path(manifest, path):
                raise TriageError(f"{cid}: manifest has no {path!r}")
        if not any(h.startswith(cap.get("readme") or "\0") for h in headings):
            raise TriageError(f"{cid}: COMPILER_README.md has no section {cap.get('readme')!r}")
        schema_valid, verdicts = schema_first_verdicts(
            oracle, {"schemaVersion": STAMP, "cards": [cap["witness"]]}, schema)
        if not (schema_valid and verdicts[0].supported):
            why = "; ".join((verdicts[0].cause or "schema", *verdicts[0].details))
            raise TriageError(f"{cid}: witness card rejected ({why})")


def triage_json(out: dict) -> str:
    return json.dumps(out, indent=2, sort_keys=True, ensure_ascii=False) + "\n"


def _cell(text: str) -> str:
    return text.replace("|", "\\|")


def type_line_probe(name: str, type_line: str) -> dict:
    """A card with nothing but the given type line (and a 1/1 body if it is a creature)."""
    supertypes, types, subtypes = parse_type_line(type_line)
    card = {"id": "probe", "name": name, "oracleId": "probe", "manaCost": "{0}", "types": types}
    if supertypes:
        card["supertypes"] = supertypes
    if subtypes:
        card["subtypes"] = subtypes
    if "Creature" in types:
        card["power"], card["toughness"] = 1, 1
    return card


def check_free_wins(out: dict, oracle_by_name: dict, manifest: dict, schema: dict) -> None:
    """Every claimed free win (a card whose blockers are all compiler-only) is checked on the whole card:
    its blocker sentences are all classified already (build_triage), and its type line must load on its own
    (ruling 2026-12-05-b9fede7 item 3). A card with no oracle entry is refused, never assumed (C4). A
    multi-face card's type line is its front face's (the only face compiled on its own; Adventure halves
    are judged with the whole card by the deck report)."""
    oracle = ManifestOracle(manifest)
    for row in out["allBlockersCompilerOnly"]:
        scry = oracle_by_name.get(row["card"])
        if scry is None:
            raise TriageError(f"{row['card']}: free win claimed, but the card has no oracle entry to check")
        faces = scry.get("card_faces") or [scry]
        type_line = faces[0].get("type_line") or scry.get("type_line", "")
        schema_valid, verdicts = schema_first_verdicts(
            oracle, {"schemaVersion": STAMP, "cards": [type_line_probe(row["card"], type_line)]}, schema)
        if not (schema_valid and verdicts[0].supported):
            why = "; ".join((verdicts[0].cause or "schema", *verdicts[0].details))
            raise TriageError(f"{row['card']}: free win claimed, but its type line {type_line!r} "
                              f"does not load ({why})")


def render_md(out: dict, triage: dict) -> str:
    caps = triage["capabilities"]
    lines = ["# Blocker triage", "",
             f"Manifest `capabilities-{out['engineVersion']}.json`. Generated by `tools/blocker_triage.py` "
             "from `deck-report.json` and `data/blocker_triage.json`; do not edit. "
             f"{out['cardsNotFullySupported']} deck cards are not fully supported. Compiler-only claims are "
             "checked against a witness card; engine-gap labels are hand judgement.", "",
             "## Cards one compiler-only group away", "", "| card | group |", "|---|---|"]
    lines += [f"| {r['card']} | {_cell(r['group'])} |" for r in out["oneCompilerOnlyGroupAway"]]
    lines += ["", "## Cards whose blockers are all compiler-only", "",
              "| card | groups | capabilities |", "|---|---:|---|"]
    lines += [f"| {r['card']} | {len(r['groups'])} | {', '.join(r['capabilities'])} |"
              for r in out["allBlockersCompilerOnly"]]
    lines += ["", "## Cards one engine gap away", "", "| card | gap | also needs compiler work |", "|---|---|---|"]
    lines += [f"| {r['card']} | {r['gap']} | {'yes' if r['alsoNeedsCompilerWork'] else 'no'} |"
              for r in out["oneEngineGapAway"]]
    lines += ["", "## Engine gaps, by cards unblocked", "",
              "Unblocked = the card's only engine gap (it may still need compiler work).", "",
              "| gap | what | unblocked | blocked | proposed shape |", "|---|---|---:|---:|---|"]
    lines += [f"| {g['id']} | {_cell(g['title'])} | {len(g['cardsUnblocked'])} | {len(g['cardsBlocked'])} | "
              f"`{_cell(json.dumps(g['proposedNodeShape'], sort_keys=True))}` |" for g in out["engineGaps"]]
    lines += ["", "## Compiler-only capabilities", "", "| id | manifest | COMPILER_README.md section |",
              "|---|---|---|"]
    used = sorted({i for g in out["groups"] for i in g["capabilities"] if caps[i]["class"] == COMPILER_ONLY})
    lines += [f"| {i} | {', '.join(f'`{p}`' for p in caps[i]['manifest'])} | {caps[i]['readme']} |"
              for i in used]
    lines += ["", "## Phrase groups", "", "| count | class | needs | phrase | cards |", "|---:|---|---|---|---|"]
    lines += [f"| {g['count']} | {g['class']} | {', '.join(g['capabilities'])} | {_cell(g['phrase'])} | "
              f"{_cell('; '.join(g['cards']))} |"
              for g in sorted(out["groups"], key=lambda g: (-g["count"], g["class"], g["phrase"]))]
    return "\n".join(lines) + "\n"


ORACLE_FILES = ("data/oracle/corpus-oracle.json", "data/oracle/slow-samurai-oracle.json")  # deck_report's default


def load_oracle(root: Path = ROOT) -> dict:
    by_name: dict = {}
    for rel in ORACLE_FILES:
        doc = json.loads((root / rel).read_text(encoding="utf-8"))
        for c in (doc.get("data", doc) if isinstance(doc, dict) else doc):
            by_name.setdefault(c.get("name", ""), c)
    return by_name


def load_inputs(root: Path = ROOT):
    def read(p):
        return json.loads((root / p).read_text(encoding="utf-8"))
    return (read("output/v06/deck-report.json"), read("data/blocker_triage.json"),
            read(f"capabilities-{ENGINE_VERSION}.json"), read(f"schema/card-dsl.v{STAMP}.json"),
            (root / "schema/COMPILER_README.md").read_text(encoding="utf-8"))


def main() -> int:
    report, triage, manifest, schema, readme = load_inputs()
    check_capabilities(triage, manifest, schema, readme)
    out = build_triage(report, triage)
    check_free_wins(out, load_oracle(), manifest, schema)
    (ROOT / "output/v06/blocker-triage.json").write_text(triage_json(out), encoding="utf-8")
    (ROOT / "output/v06/blocker-triage.md").write_text(render_md(out, triage), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
