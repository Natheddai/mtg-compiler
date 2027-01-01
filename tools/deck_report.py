"""Deck report: real compiler + engine-checker numbers for the user's decks (R-5, ruling
2026-11-27-574f06c, item 3).

It compiles for real; it is not a wording heuristic. For each deck's distinct
non-basic cards (``data/decks/*.txt``, basic lands excluded), it takes the local
oracle text, compiles it through the v0.6 path (``patterns.parse_text`` + ``build_card_dsl``) at the stamp the manifest declares (``ORACLE_STAMP``), judges the emitted card
with the compiler's own schema-first ``ManifestOracle`` check, and -- only once the compiler itself
believes the card is supported -- runs the engine's own vendored checker (``tools/engine-checkcard/``)
on it.

A card counts as **fully supported** only if it compiles with zero residue/missing AND the compiler
check passes AND the engine checker exits 0 (pass). Any other outcome (residue, a compiler
"unsupported" verdict, or a checker "unsupported"/"fail"/unavailable result) leaves it not fully
supported; the per-card record says why.

Needs the .NET runtime for the checker half (``mtg_compiler.engine_checkcard.checker_available()``).
Without it, this tool still compiles and judges every card (so residue/compiler-verdict numbers are
real), but never guesses a checker verdict (C4): the checker column reads "skipped (dotnet
unavailable)" and no card is counted fully supported, since the ruling's own definition requires a
real checker pass. CI installs the runtime (``.github/workflows/ci.yml``), so the report regenerated
there reflects a real run; the "Byte-stable deck report (R-5)" CI step fails loudly if the committed
file does not match that real run, rather than silently accepting an offline placeholder.

    python tools/deck_report.py        # -> output/v06/deck-report.md + .json
"""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from mtg_compiler import finished_card, sagas  # noqa: E402
from mtg_compiler import x_costs  # noqa: E402
from mtg_compiler import batch5, batch12  # noqa: E402
from mtg_compiler.corpus import is_basic  # noqa: E402
from mtg_compiler.decks import load_decks  # noqa: E402
from mtg_compiler.engine_checkcard import EXIT_PASS, CheckerResult, checker_available, run_checker  # noqa: E402
from mtg_compiler.keywords import extract_keywords  # noqa: E402
from mtg_compiler.normalize import (  # noqa: E402
    land_mana_blocker, normalize_card, split_sentences, stripped_cost_text)
from mtg_compiler.oracle_v06 import ManifestOracle, schema_first_verdicts  # noqa: E402
from mtg_compiler.patterns import parse_text, stray_spell_sentences  # noqa: E402
from mtg_compiler.pipeline import build_card_dsl  # noqa: E402
from mtg_compiler.version import ENGINE_VERSION, dsl_at_least, manifest_dsl  # noqa: E402

# The stamp every card is compiled and judged at: the one the pinned manifest declares. Not
# ManifestOracle.ORACLE_DSL ("0.6", the oracle's own floor).
ORACLE_STAMP = manifest_dsl()
# The first DSL version with the adventurer card shape (engine 0.3.13).
ADVENTURE_SINCE = "0.13"


def _oracle_by_name(oracle_paths: list[Path]) -> dict[str, dict]:
    by_name: dict[str, dict] = {}
    for p in oracle_paths:
        doc = json.loads(Path(p).read_text(encoding="utf-8"))
        for c in (doc.get("data", doc) if isinstance(doc, dict) else doc):
            by_name.setdefault(c.get("name", ""), c)
    return by_name


def _v06ify_targets(obj, target_shorthands: dict[str, dict]):
    """Rewrite bare legacy string `target` values (build_card_dsl's bare-word shape) into the v0.6
    selector-object shorthand expansion, in place, recursively.

    build_card_dsl (mtg_compiler.pipeline) writes some targets as a plain word like "you". At DSL
    v0.6+ there is no shorthand resolution at check time -- found by running this tool, not assumed:
    `{"...,"target":"you"}` schema-fails (Structure) at dsl=0.12, while the manifest's own
    `v06.selector.shorthands.target["you"]` expansion, `{"controller":"you","of":"player"}`, passes.
    Every word in that table is a plain human-readable alias for the one object it names (confirmed
    by the engine's own test helper, tests/test_oracle_ae.py's `sel()`, doing exactly this expansion
    before building a card) -- so this walks every ability's/spell's `target` (and `to`, the renamed
    slot for `attach`) and expands any value that is still a bare string naming a table entry. A
    string naming no table entry (not a legacy target word at all) is left alone; schema validation
    then reports it accurately instead of this function guessing at it.
    """
    if isinstance(obj, dict):
        if obj.get("kind") == "replacement":
            # A replacement body keeps the pre-0.6 shape (COMPILER_README "Engine 0.3.31": Frodo's static has
            # `"target":"self"`, the engine's fog_shield has `"target":"you"`): its words are not selector shorthands.
            return
        for key in ("target", "to"):
            v = obj.get(key)
            if isinstance(v, str) and v in target_shorthands:
                obj[key] = target_shorthands[v]
        for v in obj.values():
            _v06ify_targets(v, target_shorthands)
    elif isinstance(obj, list):
        for v in obj:
            _v06ify_targets(v, target_shorthands)


def compile_card(scry: dict, dsl: str, manifest: dict | None = None) -> tuple[dict | None, list[str]]:
    """-> (card dict, residue phrases). card is None unless the card compiled with zero
    residue/missing (parse_text's own "caller decides compiled vs unparseable" rule)."""
    norm = normalize_card(scry)
    if norm.get("layout") == "adventure" and len(norm["faces"]) == 2 and dsl_at_least(dsl, ADVENTURE_SINCE):
        return _compile_adventure(scry, norm, dsl, manifest)
    prepare = (manifest or {}).get("v06", {}).get("prepare")
    if prepare and norm.get("layout") == prepare["layout"] and len(norm["faces"]) == 2 \
            and dsl_at_least(dsl, str(prepare["since"])):
        return _compile_prepare(scry, norm, dsl, manifest, prepare)
    dfc = (manifest or {}).get("v06", {}).get("dfc")
    if norm.get("layout") in DFC_LAYOUTS and dfc and len(norm["faces"]) == dfc.get("faces", 2) \
            and "since" in dfc and dsl_at_least(dsl, str(dfc["since"])):
        return _compile_dfc(scry, norm, dsl, manifest, dfc)
    # Multi-face cards (split/dfc/adventure/mdfc): compiling face 0 alone would
    # silently drop every other face's text (and any ability that spans faces) and wrongly call the
    # card compiled. Name the layout rather than guessing a one-face answer (C4).
    if len(norm["faces"]) > 1:
        return None, [f"layout '{norm.get('layout', '?')}' not implemented (multi-face card)"]
    oracle_text = norm["faces"][0]["oracle_text"] if norm["faces"] else ""
    abilities, spell, modes, residue, missing = parse_text(oracle_text, dsl)
    phrases = list(residue) + [m.get("oraclePhrase", "") for m in missing if m.get("oraclePhrase")]
    abilities, own_noun_phrases = batch5.resolve_self_or_another(abilities, norm["faces"][0].get("types", []),
                                                                 norm["faces"][0].get("subtypes", []),
                                                                 norm["faces"][0].get("supertypes", []))
    phrases += own_noun_phrases
    phrases += batch12.chosen_type_without_choice(abilities, spell, split_sentences(oracle_text))   # C8e (C4)
    blocker = land_mana_blocker(norm["faces"][0], manifest)
    if blocker:
        phrases.append(blocker)
    if phrases or residue or missing:
        return None, list(dict.fromkeys(phrases))
    layout = str(norm.get("layout") or "normal")
    if layout not in SINGLE_FACE_LAYOUTS:
        # C2/C4: a layout with rules the parsed text does not carry (or one never seen) is named,
        # never compiled as "normal". Asked only of a card that would otherwise compile, so a
        # blocked card still reports its own sentences.
        return None, [f"layout '{layout}' not implemented"]
    stray = stray_spell_sentences(norm["faces"][0].get("types", []) if norm["faces"] else [], spell,
                                  oracle_text, dsl)
    if stray:
        return None, stray
    keyword_text = sagas.other_lines(oracle_text) if any(a.get("kind") == "chapter" for a in abilities) \
        else oracle_text
    fault = sagas.reminder_fault(norm["faces"][0].get("oracle_text_raw", "") if norm["faces"] else "", abilities)
    if fault:
        return None, [fault]
    keywords, _ward_abilities, _remaining, _kw_missing = extract_keywords(split_sentences(keyword_text), dsl)
    card = build_card_dsl(norm, abilities, spell, modes, keywords)
    if "sneak" in card and "Creature" not in card["types"]:          # manifest v06.sneak.type (C4)
        return None, ["sneak on a card that is not a creature"]
    _printed_colors(card, scry, dsl, manifest)
    _expand_targets(card, manifest)
    if x_costs.amounts_without_cost(card):
        return None, ["an amount is X but the mana cost has no {X}"]
    return card, []


def _printed_colors(card: dict, scry: dict, dsl: str, manifest: dict | None) -> None:
    """The card field `colors` is Scryfall's colour indicator (CR 204) and nothing else, never `colors` or
    `color_identity`; only where the manifest declares `v06.printedColors`. Single-face cards only: the
    caller has refused every multi-face one."""
    since = (manifest or {}).get("v06", {}).get("printedColors", {}).get("colorsSince")
    indicator = scry.get("color_indicator")
    if since and indicator and dsl_at_least(dsl, since):
        card["colors"] = list(indicator)


def _expand_targets(card: dict, manifest: dict | None) -> None:
    if manifest is not None:
        table = manifest.get("v06", {}).get("selector", {}).get("shorthands", {})
        shorthands = {word: json.loads(expansion) for word, expansion in table.get("target", {}).items()}
        # Shapes first: a static's `target` word is a staticAffected word, not an effect-target word.
        _v06ify_shapes(card, {pos: {w: json.loads(x) for w, x in words.items()} for pos, words in table.items()})
        _v06ify_targets(card, shorthands)


# The pre-0.6 static `pump` rewrite applies only to these keys (COMPILER_README, "pre-0.6 rewrite", rule 4).
_PUMP_KEYS = frozenset({"kind", "static", "target", "power", "toughness", "duration"})


def _v06ify_shapes(obj, tables: dict[str, dict[str, dict]]) -> None:
    """The v0.6+ spelling of the two pre-0.6 shapes the pattern builders still write (O-18), in place.

    The engine's own rewrite of a pre-0.6 file (COMPILER_README, rules 1 and 4) is what a v0.6+ writer must emit:
      * a static `target` WORD becomes `affected`, expanded from `v06.selector.shorthands.staticAffected`;
      * a trigger `scope` WORD becomes `trigger.source`, expanded from `...shorthands.triggerSource`;
      * a static `pump` becomes `modifyPT`, only when it carries nothing but power/toughness/duration.
    Both tables come from the pinned manifest (C3). A word the table lacks is left unchanged, so the card stays
    unsupported with a named reason rather than guessed at (C4)."""
    if isinstance(obj, dict):
        if obj.get("kind") == "static" and isinstance(obj.get("target"), str) \
                and obj["target"] in tables.get("staticAffected", {}):
            obj["affected"] = tables["staticAffected"][obj.pop("target")]
            if obj.get("static") == "pump" and set(obj) <= (_PUMP_KEYS - {"target"}) | {"affected"}:
                obj["static"] = "modifyPT"
        trig = obj.get("trigger")
        if obj.get("kind") == "triggered" and isinstance(trig, dict) and isinstance(trig.get("scope"), str) \
                and "source" not in trig and trig["scope"] in tables.get("triggerSource", {}):
            trig["source"] = tables["triggerSource"][trig.pop("scope")]
        for v in obj.values():
            _v06ify_shapes(v, tables)
    elif isinstance(obj, list):
        for v in obj:
            _v06ify_shapes(v, tables)


# One-face layouts whose whole behaviour is in the face's text.
SINGLE_FACE_LAYOUTS = frozenset({"normal", "leveler", "saga", "class"})
NONPERMANENT_OR_LAND = {"Instant", "Sorcery", "Land"}


def _parse_half(face: dict, dsl: str):
    """One face through the usual patterns -> (abilities, spell, modes, keywords, residue phrases)."""
    text = face["oracle_text"]
    abilities, spell, modes, residue, missing = parse_text(text, dsl)
    phrases = list(residue) + [m.get("oraclePhrase", "") for m in missing if m.get("oraclePhrase")]
    abilities, own_noun_phrases = batch5.resolve_self_or_another(abilities, face.get("types", []), face.get("subtypes", []),
                                                                 face.get("supertypes", []))
    phrases += own_noun_phrases
    if missing and not phrases:
        phrases = [text]
    keywords, _ward_abilities, _remaining, _kw_missing = extract_keywords(split_sentences(text), dsl)
    return abilities, spell, modes, keywords, phrases


def _compile_adventure(scry: dict, norm: dict, dsl: str, manifest: dict | None) -> tuple[dict | None, list[str]]:
    """An adventurer card (engine 0.3.13 slice F): the card's own fields are the normal half, plus the
    `adventure` object. Either half short of fully parsed, or of the wrong kind, rejects the whole card
    (C4: never half a card). The Adventure reminder sentence is parenthesised, so normalisation has
    already stripped it."""
    main, adventure = norm["faces"]
    abilities, spell, modes, keywords, phrases = _parse_half(main, dsl)
    a_abilities, a_spell, a_modes, a_keywords, a_phrases = _parse_half(adventure, dsl)
    phrases += a_phrases
    if not main["types"] or NONPERMANENT_OR_LAND & set(main["types"]):
        phrases.append(f"adventure: the normal half is not a nonland permanent ({' '.join(main['types'])})")
    phrases += stray_spell_sentences(main["types"], spell, main["oracle_text"], dsl)
    if modes is not None:
        phrases.append("adventure: the normal half has a modes body")
    if adventure["types"] not in (["Instant"], ["Sorcery"]) or adventure["subtypes"] != ["Adventure"]:
        phrases.append("adventure: the second half is not an Instant or Sorcery with subtype Adventure")
    if not a_phrases and (a_spell is None or a_abilities or a_modes is not None or a_keywords):
        phrases.append(f"adventure: not exactly one spell body: {adventure['oracle_text']}")
    if phrases:
        return None, list(dict.fromkeys(phrases))
    face0 = scry["card_faces"][0]
    own = {**norm, "name": main["name"], "faces": [main],
           "power": face0.get("power", norm.get("power")),
           "toughness": face0.get("toughness", norm.get("toughness"))}
    card = build_card_dsl(own, abilities, None, None, keywords)
    card["layout"] = "adventure"
    card["adventure"] = {
        "name": adventure["name"], "manaCost": adventure["mana_cost"], "types": adventure["types"],
        "subtypes": adventure["subtypes"], "text": adventure["oracle_text_raw"], "spell": a_spell,
    }
    _expand_targets(card, manifest)
    if x_costs.amounts_without_cost(card):
        return None, ["an amount is X but the mana cost has no {X}"]
    return card, []


# Scryfall layouts the engine's double-faced card is (712.1: a transforming double-faced card); a modal double-faced card
# (712.1, "modal_dfc") is cast from either face, which the engine's `dfc` does not say, so it stays a named layout.
DFC_LAYOUTS = frozenset({"transform"})


def _compile_prepare(scry: dict, norm: dict, dsl: str, manifest: dict | None, spec: dict) \
        -> tuple[dict | None, list[str]]:
    """A card with a prepare spell (engine 0.3.82, manifest `v06.prepare`): the card's own fields are the creature,
    plus the `prepare` object. Either half short of fully parsed rejects the whole card (C4: never half a card), and
    so does a creature that nothing on it prepares."""
    main, half = norm["faces"]
    abilities, spell, modes, keywords, phrases = _parse_half(main, dsl)
    h_abilities, h_spell, h_modes, h_keywords, h_phrases = _parse_half(half, dsl)
    phrases += h_phrases
    if not set(main["types"]) & set(spec["cardTypes"]) or set(main["types"]) & set(spec["notCardTypes"]):
        phrases.append(f"prepare: the first half is not a creature ({' '.join(main['types'])})")
    phrases += stray_spell_sentences(main["types"], spell, main["oracle_text"], dsl)
    if modes is not None:
        phrases.append("prepare: the creature has a modes body")
    if len(half["types"]) != 1 or half["types"][0] not in spec["types"] or half["subtypes"]:
        phrases.append("prepare: the second half is not a plain Instant or Sorcery")
    if spec["notCostSymbol"] in half["mana_cost"]:
        phrases.append("prepare: a spell with {X} in its cost")
    if not h_phrases and (h_spell is None or h_abilities or h_modes is not None or h_keywords):
        phrases.append(f"prepare: not exactly one spell body: {half['oracle_text']}")
    if not phrases and not any(e.get("node") == "becomePrepared" for a in abilities for e in a.get("effects", [])):
        phrases.append("prepare: nothing on the card makes it prepared")
    if phrases:
        return None, list(dict.fromkeys(phrases))
    face0 = scry["card_faces"][0]
    own = {**norm, "name": main["name"], "faces": [main],
           "power": face0.get("power", norm.get("power")),
           "toughness": face0.get("toughness", norm.get("toughness"))}
    card = build_card_dsl(own, abilities, None, None, keywords)
    card["layout"] = spec["layout"]
    card["prepare"] = {"name": half["name"], "manaCost": half["mana_cost"], "types": half["types"],
                       "text": half["oracle_text_raw"], "spell": h_spell}
    _expand_targets(card, manifest)
    if x_costs.amounts_without_cost(card):
        return None, ["an amount is X but the mana cost has no {X}"]
    return card, []


def _compile_dfc(scry: dict, norm: dict, dsl: str, manifest: dict | None, spec: dict) -> tuple[dict | None, list[str]]:
    """A transforming double-faced card (engine 0.3.38, manifest `v06.dfc`): the card's own fields are `id`, `oracleId`,
    `name`, `layout` "dfc", `colorIdentity` and `faces`; each face is a card body built from its own text, without the
    fields `faceForbidden` names. Either face short of fully parsed rejects the whole card (C4: never half a card)."""
    phrases: list[str] = []
    faces: list[dict] = []
    for i, face in enumerate(norm["faces"]):
        abilities, spell, modes, keywords, face_phrases = _parse_half(face, dsl)
        phrases += face_phrases
        phrases += stray_spell_sentences(face["types"], spell, face["oracle_text"], dsl)
        if any(a.get("kind") == "chapter" for a in abilities):
            phrases.append(f"saga: a Saga with another face ({face['name']})")
        if modes is not None:
            phrases.append(f"dfc: face {face['name']} has a modes body")
        sface = (scry.get("card_faces") or [{}] * len(norm["faces"]))[i]
        own = {**norm, "name": face["name"], "faces": [face],
               "power": sface.get("power"), "toughness": sface.get("toughness"), "loyalty": sface.get("loyalty")}
        body = build_card_dsl(own, abilities, spell, None, keywords)
        for k in [*spec.get("faceForbidden", []), "text"]:  # the schema's `face` carries no oracle text
            body.pop(k, None)
        if i > 0 and not spec.get("backManaCost", True) and body.get("manaCost"):
            phrases.append(f"dfc: back face {face['name']} has a mana cost")
        since = (manifest or {}).get("v06", {}).get("printedColors", {}).get("colorsSince")
        if since and sface.get("color_indicator") and dsl_at_least(dsl, since):
            body["colors"] = list(sface["color_indicator"])
        faces.append(body)
    if phrases:
        return None, list(dict.fromkeys(phrases))
    # The card is named and identified by its front face (712.8a: outside the battlefield it has only the front face's
    # characteristics), like an Adventure card under its main half; the decklist line keeps "A // B" whole.
    card = build_card_dsl({**norm, "name": norm["faces"][0]["name"], "faces": norm["faces"][:1]}, [], None, None, [])
    card = {k: card[k] for k in ("id", "oracleId", "name", "colorIdentity") if k in card}
    card["layout"] = spec.get("layout", "dfc")
    card["faces"] = faces
    _expand_targets(card, manifest)
    if x_costs.amounts_without_cost(card):
        return None, ["an amount is X but the mana cost has no {X}"]
    return card, []


def judge_card(name: str, scry: dict | None, oracle: ManifestOracle, schema: dict, dsl: str,
               use_checker: bool, manifest: dict | None = None) -> dict:
    """One card's full record for the report (also the unit R-5's cross-check test reads)."""
    rec: dict = {"name": name, "residue": [], "compilerVerdict": None, "compilerReason": None,
                 "checkerVerdict": None, "checkerReport": None, "fullySupported": False,
                 "strippedCostText": []}
    if scry is None:
        rec["residue"] = ["oracle:missing"]
        return rec
    rec["strippedCostText"] = [t for f in normalize_card(scry)["faces"]
                               for t in stripped_cost_text(f["oracle_text_raw"])]
    card, phrases = compile_card(scry, dsl, manifest)
    if card is None:
        rec["residue"] = phrases
        return rec
    rec["card"] = card   # read by `text_check.py`; dropped from the deck report
    doc = {"schemaVersion": dsl, "cards": [card]}
    schema_valid, verdicts = schema_first_verdicts(oracle, doc, schema)
    v = verdicts[0]
    ok = schema_valid and v.supported
    rec["compilerVerdict"] = "supported" if ok else "unsupported"
    rec["compilerReason"] = None if ok else v.cause
    refused = finished_card.refusal(card) if ok else None
    if refused is not None:
        rec["compilerVerdict"], rec["compilerReason"] = "unsupported", f"{refused.construct}: {refused.reason}"
        return rec
    if not ok:
        return rec
    if not use_checker:
        rec["checkerVerdict"] = "skipped (dotnet unavailable)"
        return rec
    result = check_cards([card], dsl)
    rec["checkerVerdict"] = result.status
    rec["checkerReport"] = result.report if result.report is not None else result.stdout.strip()
    rec["fullySupported"] = (result.exit_code == EXIT_PASS)
    return rec


def check_cards(cards: list[dict], dsl: str, timeout: float = 30.0) -> CheckerResult:
    """One run of the engine checker on one file that holds `cards`."""
    fd, path = tempfile.mkstemp(suffix=".json")
    try:
        with open(fd, "w", encoding="utf-8") as f:
            json.dump({"schemaVersion": dsl, "cards": cards}, f)
        return run_checker(path, timeout=timeout)
    finally:
        Path(path).unlink(missing_ok=True)


def build_report(decks_dir: Path, oracle_paths: list[Path], manifest: dict, schema: dict,
                  dsl: str = ORACLE_STAMP, use_checker: bool | None = None) -> dict:
    if use_checker is None:
        use_checker = checker_available()
    oracle = ManifestOracle(manifest)
    by_name = _oracle_by_name(oracle_paths)
    cards: dict[str, dict] = {}
    decks: dict[str, list[str]] = {}
    for d in sorted(load_decks(decks_dir), key=lambda d: d.slug):
        names = sorted(n for n in d.names if not is_basic(n))
        decks[d.slug] = names
        for n in names:
            if n in cards:
                continue
            cards[n] = judge_card(n, by_name.get(n), oracle, schema, dsl, use_checker, manifest)
            cards[n].pop("card", None)
    return {
        "engineVersion": ENGINE_VERSION,
        "dsl": dsl,
        "checkerAvailable": use_checker,
        "cards": cards,
        "decks": {slug: {"names": names, "fullySupported": sum(cards[n]["fullySupported"] for n in names),
                          "total": len(names)}
                  for slug, names in decks.items()},
    }


def render_md(report: dict) -> str:
    lines = ["# Deck report: compiler + engine checker (R-5)", "",
             f"Manifest `capabilities-{report['engineVersion']}.json`, engine {report['engineVersion']}, "
             f"dsl {report['dsl']}. Generated by `tools/deck_report.py`; do not edit. Every card here "
             "is compiled through the real v0.6 path and judged by the compiler's own `ManifestOracle`; a card counts as fully "
             "supported only once the engine's own vendored checker also passes it.", ""]
    if not report["checkerAvailable"]:
        lines += ["**The engine checker was not available when this was generated** "
                   "(no .NET runtime): every checker verdict below reads \"skipped\", and no card is "
                   "counted fully supported. Regenerate in CI, where the runtime is installed.", ""]
    lines += ["## Deck split (fully supported / total, basic lands excluded)", "",
              "| deck | fully supported | total |", "|---|---:|---:|"]
    for slug, d in report["decks"].items():
        lines.append(f"| {slug} | {d['fullySupported']} | {d['total']} |")
    flagged = {n: r["strippedCostText"] for n, r in sorted(report["cards"].items()) if r["strippedCostText"]}
    lines += ["", "## Reminder stripping removed cost text", "",
              "Check these: the removed parentheses contain `{T}:` or a whole cost sentence.", "",
              "| card | removed text | fully supported |", "|---|---|---|"]
    for n, texts in flagged.items():
        removed = "; ".join(t.replace("\n", " ") for t in texts)
        lines.append(f"| {n} | {removed} | {'yes' if report['cards'][n]['fullySupported'] else 'no'} |")
    for slug, d in report["decks"].items():
        lines += ["", f"## {slug}", "", "| card | residue | compiler | checker |", "|---|---|---|---|"]
        for n in d["names"]:
            r = report["cards"][n]
            residue = "; ".join(r["residue"]) if r["residue"] else ""
            compiler = r["compilerVerdict"] or ""
            if r["compilerReason"]:
                compiler += f" ({r['compilerReason']})"
            checker = r["checkerVerdict"] or ""
            lines.append(f"| {n} | {residue} | {compiler} | {checker} |")
    return "\n".join(lines) + "\n"


def build_arg_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--decks", default="data/decks")
    p.add_argument("--oracle", nargs="+", default=["data/oracle/corpus-oracle.json", "data/oracle/slow-samurai-oracle.json"])
    p.add_argument("--capabilities", default=f"capabilities-{ENGINE_VERSION}.json")
    p.add_argument("--schema", default=f"schema/card-dsl.v{ORACLE_STAMP}.json")
    p.add_argument("--out", default="output/v06/deck-report.md")
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_arg_parser().parse_args(argv)
    manifest = json.loads(Path(args.capabilities).read_text(encoding="utf-8"))
    schema = json.loads(Path(args.schema).read_text(encoding="utf-8"))
    report = build_report(Path(args.decks), [Path(p) for p in args.oracle], manifest, schema)
    out_md = Path(args.out)
    out_md.parent.mkdir(parents=True, exist_ok=True)
    out_md.write_text(render_md(report), encoding="utf-8")
    out_json = out_md.with_suffix(".json")
    out_json.write_text(json.dumps(report, indent=2, sort_keys=True, ensure_ascii=False) + "\n",
                         encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
