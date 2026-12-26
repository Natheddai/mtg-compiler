"""Card DSL assembly: the card object built from a normalised card and its parsed abilities, with the
card id and the byte-stable JSON dump. Deterministic; no network."""

from __future__ import annotations

import json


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


def deterministic_dump(obj: dict | list) -> str:
    return json.dumps(obj, indent=2, sort_keys=True, ensure_ascii=False) + "\n"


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
    # P053's self cost modifier ("This spell costs {2} less to cast") is a card field, not an ability.
    own = [a["_selfCostModifier"] for a in abilities if "_selfCostModifier" in a]
    abilities = [a for a in abilities if "_selfCostModifier" not in a]
    if len(own) > 1:
        raise ValueError("more than one self cost modifier: parse_sentences keeps at most one")
    if own:
        card["costModifier"] = own[0]
    # P219's marker is the card field `sneak` (0.47).
    sneak = [a["_sneak"] for a in abilities if "_sneak" in a]
    abilities = [a for a in abilities if "_sneak" not in a]
    if len(sneak) > 1:
        raise ValueError("more than one sneak cost")
    if sneak:
        card["sneak"] = sneak[0]
    # P141's marker is the card field `alternativeCost` (0.40).
    alt = [a["_alternativeCost"] for a in abilities if "_alternativeCost" in a]
    abilities = [a for a in abilities if "_alternativeCost" not in a]
    if len(alt) > 1:
        raise ValueError("more than one alternative cost")
    if alt:
        card["alternativeCost"] = alt[0]
    # P105's marker ("~ enters tapped.", card batch 7) is the card field `entersTapped`, not an ability.
    if any("_entersTapped" in a for a in abilities):
        abilities = [a for a in abilities if "_entersTapped" not in a]
        card["entersTapped"] = True
    # P185's marker is the card field `attachOnlyTo` (0.45).
    only = [a["_attachOnlyTo"] for a in abilities if "_attachOnlyTo" in a]
    abilities = [a for a in abilities if "_attachOnlyTo" not in a]
    if len(only) > 1:
        raise ValueError("more than one attach restriction")
    if only:
        card["attachOnlyTo"] = only[0]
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
