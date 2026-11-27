"""Pipeline: normalise -> overrides -> keywords/patterns -> LLM -> validate ->
round-trip -> engine check. First stage that fully succeeds wins; anything
failing any stage is blocked from play. Deterministic, byte-stable output."""

from __future__ import annotations

import hashlib
import json
from collections import Counter
from pathlib import Path

from .version import schema_version_for


# Letters NFKD does not decompose; folded before NFKD ("Ætherize" -> "aetherize").
_LIGATURE_FOLD = {"Æ": "ae", "æ": "ae", "Œ": "oe", "œ": "oe"}


def slug_id(name: str) -> str:
    """ASCII id from a card name: NFKD, drop combining marks, lowercase, runs
    of non [a-z0-9] become "_". "Glóin" -> "gloin"; Æ/Œ ligatures fold to ae/oe."""
    import re
    import unicodedata
    for src, dst in _LIGATURE_FOLD.items():
        name = name.replace(src, dst)
    s = unicodedata.normalize("NFKD", name.strip())
    s = "".join(ch for ch in s if not unicodedata.combining(ch)).lower()
    s = re.sub(r"[^a-z0-9]+", "_", s).strip("_")
    return s or "card"


class IdCollisionError(ValueError):
    """Two different cards would be written to the same cards/<id>.json."""


def deterministic_dump(obj: dict | list) -> str:
    return json.dumps(obj, indent=2, sort_keys=True, ensure_ascii=False) + "\n"


class OverrideError(ValueError):
    """An override file that cannot be loaded. Never skipped silently (C4):
    a hand correction that quietly vanishes would ship the uncorrected card."""


def load_overrides(overrides_dir: str | Path | None) -> dict[str, dict]:
    """Load every `<oracleId>.json` in `overrides_dir`.

    None means "no overrides requested" and yields {}. Any path that was
    given must be an existing directory: a typo must not silently drop
    every hand correction (C4).
    """
    out: dict[str, dict] = {}
    if overrides_dir is None:
        return out
    if str(overrides_dir) == "":
        raise OverrideError("override path is empty")
    p = Path(overrides_dir)
    if not p.exists():
        raise OverrideError(f"override path {str(p)!r} does not exist")
    if not p.is_dir():
        raise OverrideError(f"override path {str(p)!r} is not a directory")
    for f in sorted(p.glob("*.json")):
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError, UnicodeDecodeError) as e:
            raise OverrideError(f"override {f.name}: cannot load: {e}") from e
        if not isinstance(data, dict):
            raise OverrideError(
                f"override {f.name}: expected a JSON object, got {type(data).__name__}")
        # Keyed by oracle ID: file stem or embedded oracleId.
        oid = data.get("oracleId") or f.stem
        out[oid] = data
    return out


def build_card_dsl(
    norm: dict,
    abilities: list[dict],
    spell: dict | None,
    modes: dict | None,
    keywords: list[str],
    layout: str = "normal",
    faces: list[dict] | None = None,
) -> dict:
    face0 = norm["faces"][0] if norm["faces"] else {}
    card: dict = {
        "id": slug_id(norm["name"]),
        "oracleId": norm["oracle_id"],
        "name": norm["name"],
    }
    if face0.get("mana_cost"):
        card["manaCost"] = face0["mana_cost"]
    if face0.get("supertypes"):
        card["supertypes"] = face0["supertypes"]
    card["types"] = face0.get("types", ["Creature"])
    if face0.get("subtypes"):
        card["subtypes"] = face0["subtypes"]
    if norm.get("color_identity"):
        card["colorIdentity"] = norm["color_identity"]
    for stat in ("power", "toughness", "loyalty"):
        v = norm.get(stat)
        if v is not None and str(v).lstrip("-").isdigit():
            card[stat] = int(v)
    if face0.get("oracle_text"):
        card["text"] = face0["oracle_text_raw"] or face0["oracle_text"]
    if keywords:
        card["keywords"] = keywords
    if abilities:
        card["abilities"] = abilities
    if spell is not None:
        card["spell"] = spell
    if modes is not None:
        card["modes"] = modes
    if layout != "normal" or (faces is not None and len(faces) > 1):
        card["layout"] = layout if layout != "normal" else "mdfc"
        if faces:
            card["faces"] = faces
    return card


LAYOUT_MAP = {
    "split": "split",
    "flip": "split",
    "transform": "dfc",
    "modal_dfc": "mdfc",
    "adventure": "adventure",
    "leveler": "normal",
    "saga": "normal",
    "class": "normal",
    "normal": "normal",
}


def compile_one(
    scry: dict,
    schema: dict,
    caps: dict | None,
    overrides: dict[str, dict] | None = None,
    cache_dir=None,
    llm_api_fn=None,
) -> dict:
    """Compile one Scryfall object. Returns a result record.

    Not guaranteed to never raise: run_compiler() turns any exception into a
    per-card `compiler-error` result so one bad card cannot abort the run.
    """
    from .normalize import normalize_card, is_playable
    from .keywords import extract_keywords
    from .patterns import parse_text
    from .llm import translate_with_llm
    from .validate import validate_against_schema, semantic_checks
    from .render import roundtrip_diff
    from .engine_check import check_card

    oid = scry.get("oracle_id", "")
    name = scry.get("name", "")
    # The loaded schema selects the target contract: 0.1 reproduces the
    # frozen legacy shapes; 0.2 emits the MINOR-bump vocabulary.
    dsl = schema_version_for(schema)

    # Human overrides outrank ALL pipeline stages (data, not code).
    if overrides and oid in overrides:
        ov = overrides[oid]
        reason = ov.get("_overrideReason", "")
        card = {k: v for k, v in ov.items() if not k.startswith("_")}
        file_wrap = {"schemaVersion": dsl, "cards": [card]}
        schema_errs = validate_against_schema(file_wrap, schema)
        if schema_errs:
            return {"oracleId": oid, "name": name, "status": "failed-validation",
                    "reasons": [f"override invalid: {e}" for e in schema_errs],
                    "missing": [], "card": None}
        sem = semantic_checks(card)
        if sem:
            return {"oracleId": oid, "name": name, "status": "failed-validation",
                    "reasons": sem, "missing": [], "card": card}
        if caps is not None:
            st, rs = check_card(card, caps, dsl=dsl)
            if st == "unsupported":
                return {"oracleId": oid, "name": name,
                        "status": "compiled-but-engine-unsupported",
                        "reasons": rs, "missing": [], "card": card,
                        "via": f"override: {reason}"}
        return {"oracleId": oid, "name": name, "status": "compiled",
                "reasons": [], "missing": [], "card": card,
                "via": f"override: {reason}"}

    norm = normalize_card(scry)
    playable, reason = is_playable(scry)
    if not playable:
        return {"oracleId": oid, "name": name, "status": "excluded",
                "reasons": [reason], "missing": [], "card": None}

    # Multi-face cards: schema HAS layout/faces but Phase 1-2 engines mark
    # them unsupported. Still compile the face data deterministically.
    raw_layout = str(scry.get("layout", "normal")).lower()
    if raw_layout not in LAYOUT_MAP:
        # C2/C4: a layout the compiler has never seen is named, never mapped
        # to "normal" and never guessed. The schema's layout enum has no such
        # value, so this is a missing construct.
        return {"oracleId": oid, "name": name, "status": "unparseable",
                "reasons": [f"unknown layout '{raw_layout}': not in the compiler's layout map"],
                "missing": [{
                    "construct": f"layout_{raw_layout}",
                    "oraclePhrase": f"layout '{raw_layout}' ({name})",
                    "proposedNodeShape": {
                        "note": f"schema layout enum has no '{raw_layout}'; needs a layout "
                                "value and a faces/abilities shape for it"}}],
                "card": None, "residue": []}
    layout = LAYOUT_MAP[raw_layout]
    if len(norm["faces"]) > 1 or layout in ("split", "dfc", "adventure", "mdfc"):
        faces_dsl = []
        for f in norm["faces"]:
            faces_dsl.append({
                "name": f["name"],
                **({"manaCost": f["mana_cost"]} if f.get("mana_cost") else {}),
                "types": f.get("types", ["Creature"]),
                **({"subtypes": f["subtypes"]} if f.get("subtypes") else {}),
            })
        card = build_card_dsl(norm, [], None, None, [], layout=layout, faces=faces_dsl)
        card["text"] = " // ".join(f.get("oracle_text_raw", "") for f in norm["faces"])
        status: str = "compiled-but-engine-unsupported"
        reasons = [f"layout '{layout}' not implemented"]
        if caps is not None:
            st, rs = check_card(card, caps, dsl=dsl)
            reasons = rs or reasons
            status = "compiled-but-engine-unsupported"
        return {"oracleId": oid, "name": name, "status": status,
                "reasons": reasons, "missing": [], "card": card, "via": "faces"}

    oracle_text = norm["faces"][0]["oracle_text"] if norm["faces"] else ""
    from .normalize import split_sentences
    abilities, spell, modes, residue, missing = parse_text(oracle_text, dsl)
    keywords, _ward_abs, _, _ = extract_keywords(split_sentences(oracle_text))

    if not residue and not missing:
        from .normalize import INTRINSIC_MANA_REASON, needs_intrinsic_mana
        if norm["faces"] and needs_intrinsic_mana(norm["faces"][0]):
            return {"oracleId": oid, "name": name, "status": "compiled-but-engine-unsupported",
                    "reasons": [INTRINSIC_MANA_REASON], "missing": [], "card": None, "via": "patterns"}
        card = build_card_dsl(norm, abilities, spell, modes, keywords)
        return _finalise(card, oid, name, norm, schema, caps, via="patterns", dsl=dsl)

    # LLM residue stage (offline: needs injected api_fn or warm cache).
    if residue or missing:
        llm_result, source = translate_with_llm(
            oracle_text, schema, card_name=name or "~",
            cache_dir=cache_dir, api_fn=llm_api_fn)
        if llm_result is not None and source in ("cache-hit", "api-success"):
            # LLM output must still pass schema + semantic + round-trip;
            # it is treated as a full-card proposal, not merged silently.
            try:
                card = _card_from_llm(norm, keywords, llm_result)
            except ValueError as exc:
                return {"oracleId": oid, "name": name, "status": "failed-validation",
                        "reasons": [f"llm shape rejected: {exc}"], "missing": missing,
                        "card": None, "via": f"llm-{source}"}
            return _finalise(card, oid, name, norm, schema, caps, via=f"llm-{source}", dsl=dsl)

    # No stage fully covered the text: unparseable, record missing constructs.
    if not missing:
        missing = [{
            "construct": "unmatched_text",
            "oraclePhrase": "; ".join(residue)[:300] or oracle_text[:300],
            "proposedNodeShape": {"note": "no pattern or LLM covered this sentence"},
        }]
    return {"oracleId": oid, "name": name, "status": "unparseable",
            "reasons": [f"no pattern covered: {r[:120]}" for r in residue] or ["unmatched text"],
            "missing": missing, "card": None, "residue": residue}


def _card_from_llm(norm: dict, keywords: list[str], llm_result: dict) -> dict:
    """Interpret a cached/successful LLM result as card fragments."""
    abilities: list[dict] = []
    spell = None
    modes = None
    if "ability" in llm_result and isinstance(llm_result["ability"], dict):
        abilities = [llm_result["ability"]]
    elif "abilities" in llm_result and isinstance(llm_result["abilities"], list):
        abilities = llm_result["abilities"]
    elif "spell" in llm_result and isinstance(llm_result["spell"], dict):
        spell = llm_result["spell"]
    elif "effects" in llm_result and isinstance(llm_result["effects"], list):
        # Bare effect list -> wrap as spell body (validation decides).
        spell = {"targets": llm_result.get("targets", "none"),
                 "effects": llm_result["effects"]}
    elif llm_result.get("kind") in ("triggered", "activated", "static", "ward"):
        abilities = [llm_result]
    elif llm_result.get("node"):
        spell = {"targets": "none", "effects": [llm_result]}
    else:
        raise ValueError(f"unrecognised LLM shape keys {sorted(llm_result)}")
    return build_card_dsl(norm, abilities, spell, modes, keywords)


def _finalise(card: dict, oid: str, name: str, norm: dict,
              schema: dict, caps: dict | None, via: str, dsl: str) -> dict:
    from .validate import validate_against_schema, semantic_checks
    from .render import roundtrip_diff
    from .engine_check import check_card

    from .patterns import stray_spell_sentences

    oracle_text = norm["faces"][0]["oracle_text"] if norm["faces"] else ""
    stray = stray_spell_sentences(card.get("types", []), card.get("spell"), oracle_text, dsl)
    if stray:
        return {"oracleId": oid, "name": name, "status": "unparseable",
                "reasons": [f"spell sentence on a permanent card: {s[:120]}" for s in stray],
                "missing": [{"construct": "spell_on_permanent", "oraclePhrase": s,
                             "proposedNodeShape": {"note": "a permanent's sentence read as a one-shot spell; "
                                                           "needs the ability it belongs to"}}
                            for s in stray],
                "card": None, "residue": stray}
    file_wrap = {"schemaVersion": dsl, "cards": [card]}
    schema_errs = validate_against_schema(file_wrap, schema)
    if schema_errs:
        return {"oracleId": oid, "name": name, "status": "failed-validation",
                "reasons": schema_errs, "missing": [], "card": None, "via": via}
    sem = semantic_checks(card)
    if sem:
        return {"oracleId": oid, "name": name, "status": "failed-validation",
                "reasons": sem, "missing": [], "card": None, "via": via}
    rt = roundtrip_diff(oracle_text, card)
    if rt["hard"]:
        return {"oracleId": oid, "name": name, "status": "failed-validation",
                "reasons": [f"round-trip: {rt['detail']}"], "missing": [], "card": None, "via": via}
    review_note = []
    if rt["divergence"]:
        review_note = [f"round-trip review: {rt['detail']}"]
    if caps is not None:
        st, rs = check_card(card, caps, dsl=dsl)
        if st == "unsupported":
            return {"oracleId": oid, "name": name,
                    "status": "compiled-but-engine-unsupported",
                    "reasons": rs + review_note, "missing": [], "card": card, "via": via}
    return {"oracleId": oid, "name": name, "status": "compiled",
            "reasons": review_note, "missing": [], "card": card, "via": via}


def bracket_fields(scry: dict) -> dict:
    """Commander-bracket inputs carried from bulk data into per-card metadata
    (output index), never into the DSL (C2: the schema is the engine's).
    A field missing from the bulk data is null, never guessed."""
    leg = scry.get("legalities")
    return {
        "cmc": scry.get("cmc"),
        "commanderLegality": leg.get("commander") if isinstance(leg, dict) else None,
        "edhrecRank": scry.get("edhrec_rank"),
        "gameChanger": scry.get("game_changer"),
    }


def run_compiler(
    bulk_cards: list[dict],
    schema: dict,
    caps: dict | None,
    overrides: dict[str, dict] | None = None,
    cache_dir=None,
    llm_api_fn=None,
    decklist_ids: set[str] | None = None,
    oracle_version: str = "unknown",
    engine_version: str | None = None,
) -> dict:
    """Compile a whole bulk list. Returns {results, coverage, missing_ranking}."""
    from .normalize import dedupe_by_oracle_id

    if engine_version is None and caps is not None:
        # C3: the engine version comes only from the manifest. No manifest
        # -> None ("engine support not checked"); never a default version.
        if "engine" not in caps:
            raise ValueError("capabilities manifest has no 'engine' field")
        engine_version = caps["engine"]

    deduped, dupe_count, warnings = dedupe_by_oracle_id(bulk_cards)
    results: list[dict] = []
    for scry in sorted(deduped, key=lambda c: (c.get("name", ""), c.get("oracle_id", ""))):
        try:
            results.append(compile_one(scry, schema, caps, overrides, cache_dir, llm_api_fn))
            results[-1]["bracket"] = bracket_fields(scry)
        except Exception as exc:  # noqa: BLE001 - any crash is a compiler bug
            # C4: a compiler bug is its own fact, counted apart from invalid
            # cards (failed-validation). The card is blocked, the run goes on,
            # and the CLI exits non-zero so CI stays red until it is fixed.
            results.append({
                "oracleId": scry.get("oracle_id", ""), "name": scry.get("name", ""),
                "status": "compiler-error",
                "reasons": [f"compiler error: {type(exc).__name__}: {exc}"],
                "missing": [], "card": None, "via": "compiler-error",
                "bracket": bracket_fields(scry)})

    # Coverage totals (overall; decklist subset computed by oracle id or name).
    def tally(rows: list[dict]) -> dict:
        c = Counter(r["status"] for r in rows)
        return {
            "total": len(rows),
            "compiled": c.get("compiled", 0),
            "compiled-but-engine-unsupported": c.get("compiled-but-engine-unsupported", 0),
            "compiler-error": c.get("compiler-error", 0),
            "failed-validation": c.get("failed-validation", 0),
            "unparseable": c.get("unparseable", 0),
            "excluded": c.get("excluded", 0),
        }

    coverage = {
        "schemaVersion": schema_version_for(schema),
        "oracleVersion": oracle_version,
        "engineVersion": engine_version,
        "duplicates": dupe_count,
        "warnings": warnings,
        "overall": tally(results),
        "perCard": [
            {"oracleId": r["oracleId"], "name": r.get("name", ""),
             "status": r["status"], "reasons": r.get("reasons", []),
             "via": r.get("via", "")}
            for r in results
        ],
    }
    if decklist_ids is not None:
        in_deck = [r for r in results
                   if r["oracleId"] in decklist_ids or r.get("name") in decklist_ids]
        coverage["decklist"] = {**tally(in_deck),
                                "requested": len(decklist_ids),
                                "matched": len(in_deck)}

    # Missing-nodes ranking: count cards affected per construct.
    aff: dict[str, dict] = {}
    for r in results:
        if r["status"] != "unparseable":
            continue
        seen_this_card: set[str] = set()
        for m in r.get("missing", []):
            key = m.get("construct", "unknown")
            if key in seen_this_card:
                continue
            seen_this_card.add(key)
            e = aff.setdefault(key, {"construct": key, "cardsAffected": 0,
                                     "cards": [], "phrases": [],
                                     "proposedNodeShape": m.get("proposedNodeShape", {})})
            e["cardsAffected"] += 1
            if len(e["cards"]) < 10:
                e["cards"].append(r.get("name", r["oracleId"]))
            if len(e["phrases"]) < 5 and m.get("oraclePhrase") not in e["phrases"]:
                e["phrases"].append(m.get("oraclePhrase", "")[:160])
    ranking = sorted(aff.values(), key=lambda e: -e["cardsAffected"])
    return {"results": results, "coverage": coverage, "missing_ranking": ranking}


def write_outputs(
    run: dict,
    out_dir: str | Path,
    schema_version: str | None = None,
) -> dict:
    """Write per-card DSL files + index + coverage + missing-nodes report.

    Byte-stable: sorted keys, indent 2, trailing newline, cards sorted by id.
    Only compiled and compiled-but-engine-unsupported cards get DSL files;
    everything else is blocked from play (recorded in index/coverage only).
    The stamp defaults to the run's own coverage schemaVersion so card
    files, index and coverage always agree. A run without one is an error,
    never the live-target constant (C4/C6).
    """
    if schema_version is None:
        if "schemaVersion" not in run.get("coverage", {}):
            raise ValueError("write_outputs: run coverage has no schemaVersion")
        schema_version = run["coverage"]["schemaVersion"]
    out = Path(out_dir)
    cards_dir = out / "cards"
    # Ids must be unique before anything is written: slug_id is still lossy
    # ("Gl in" and "Gl-in" both give "gl_in"), and a silent overwrite would
    # ship one card under the other's file.
    owners: dict[str, set[str]] = {}
    for r in run["results"]:
        if r["status"] in ("compiled", "compiled-but-engine-unsupported") and r.get("card"):
            owners.setdefault(r["card"]["id"], set()).add(r["oracleId"])
    clashes = {cid: sorted(o) for cid, o in owners.items() if len(o) > 1}
    if clashes:
        raise IdCollisionError("card id collision (nothing written): " + "; ".join(
            f"{cid} <- {', '.join(o)}" for cid, o in sorted(clashes.items())))
    cards_dir.mkdir(parents=True, exist_ok=True)
    # Cards no longer in this run's index must not linger from an earlier run.
    for stale in cards_dir.glob("*.json"):
        if stale.stem not in owners:
            stale.unlink()
    index: list[dict] = []
    for r in sorted(run["results"], key=lambda x: (x.get("name", ""), x["oracleId"])):
        entry: dict = {"oracleId": r["oracleId"], "name": r.get("name", ""),
                       "status": r["status"], "reasons": r.get("reasons", [])}
        if "bracket" in r:
            entry["bracket"] = r["bracket"]
        if r["status"] in ("compiled", "compiled-but-engine-unsupported") and r.get("card"):
            cid = r["card"]["id"]
            entry["id"] = cid
            entry["file"] = f"cards/{cid}.json"
            payload = {"schemaVersion": schema_version, **r["card"]}
            # schemaVersion first for readability; still byte-stable via manual order:
            ordered = {"schemaVersion": schema_version}
            for k in sorted(r["card"]):
                ordered[k] = r["card"][k]
            (cards_dir / f"{cid}.json").write_text(
                deterministic_dump(ordered), encoding="utf-8")
        index.append(entry)
    (out / "index.json").write_text(
        deterministic_dump({"schemaVersion": schema_version, "cards": index}),
        encoding="utf-8")
    (out / "coverage.json").write_text(
        deterministic_dump(run["coverage"]), encoding="utf-8")
    (out / "missing-nodes.json").write_text(
        deterministic_dump({"schemaVersion": schema_version,
                            "ranking": run["missing_ranking"]}),
        encoding="utf-8")
    (out / "report.md").write_text(
        render_report(run["coverage"], run["missing_ranking"]), encoding="utf-8")
    (out / "missing-nodes.md").write_text(
        render_missing_report(run["missing_ranking"]), encoding="utf-8")
    return {"cards": len([e for e in index if "file" in e]), "dir": str(out)}


def render_report(coverage: dict, ranking: list[dict]) -> str:
    engine = coverage.get("engineVersion") or \
        "none (no capabilities manifest; engine support not checked)"
    lines = [
        "# Coverage report",
        "",
        f"Schema: {coverage.get('schemaVersion')}  "
        f"Oracle: {coverage.get('oracleVersion')}  "
        f"Engine: {engine}",
        f"Duplicates dropped: {coverage.get('duplicates', 0)}",
        "",
        "## Overall",
        "",
        f"- total: {coverage['overall']['total']}",
        f"- compiled: {coverage['overall']['compiled']}",
        f"- compiled-but-engine-unsupported: {coverage['overall']['compiled-but-engine-unsupported']}",
        f"- failed-validation: {coverage['overall']['failed-validation']}",
        f"- unparseable: {coverage['overall']['unparseable']}",
        f"- excluded (non-playable): {coverage['overall']['excluded']}",
    ]
    # Listed only when non-zero: a compiler error fails the run anyway, and
    # keeping the line out otherwise leaves report.md unchanged.
    if coverage["overall"].get("compiler-error"):
        lines.append(f"- compiler-error: {coverage['overall']['compiler-error']}")
    lines.append("")
    if "decklist" in coverage:
        d = coverage["decklist"]
        lines += ["## Decklist subset", "",
                  f"- requested: {d['requested']}, matched: {d['matched']}",
                  f"- compiled: {d['compiled']}",
                  f"- compiled-but-engine-unsupported: {d['compiled-but-engine-unsupported']}",
                  f"- failed-validation: {d['failed-validation']}",
                  f"- unparseable: {d['unparseable']}",
                  f"- excluded: {d['excluded']}", ""]
    lines += ["## Per card", ""]
    for c in coverage["perCard"]:
        rs = (" — " + "; ".join(c["reasons"][:2])) if c["reasons"] else ""
        lines.append(f"- [{c['status']}] {c['name'] or c['oracleId']}{rs}")
    lines += ["", "## Missing constructs (top 10)", ""]
    for e in ranking[:10]:
        lines.append(f"- {e['construct']}: {e['cardsAffected']} cards "
                     f"(e.g. {', '.join(e['cards'][:3])})")
    if not ranking:
        lines.append("- none: every unparseable card already itemised above")
    lines.append("")
    for w in coverage.get("warnings", [])[:10]:
        lines.append(f"> {w}")
    lines.append("")
    return "\n".join(lines)


def render_missing_report(ranking: list[dict]) -> str:
    lines = ["# Missing-nodes report (ranked by cards affected)", ""]
    if not ranking:
        lines.append("No missing constructs: all residue mapped or engine-unsupported.")
        return "\n".join(lines) + "\n"
    for i, e in enumerate(ranking, 1):
        lines.append(f"## {i}. {e['construct']} — {e['cardsAffected']} cards")
        lines.append(f"Cards: {', '.join(e['cards'])}")
        for p in e["phrases"]:
            lines.append(f"Phrase: `{p}`")
        lines.append("Proposed shape:")
        lines.append("```json")
        lines.append(json.dumps(e["proposedNodeShape"], indent=2, sort_keys=True))
        lines.append("```")
        lines.append("")
    return "\n".join(lines)
