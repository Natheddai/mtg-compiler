"""Normalisation: tilde substitution, reminder stripping, face splitting,
playability filtering. Deterministic; no network."""

from __future__ import annotations

import re

from .card_pool import unset_ban_reason

REMINDER_RE = re.compile(r"\([^()]*\)")

EXCLUDED_LAYOUTS = {
    "token",
    "double_faced_token",
    "emblem",
    "art_series",
    "planar",
    "scheme",
    "vanguard",
    "augment",
    "host",
    "token_creature",
}

EXCLUDED_SET_TYPES = {"memorabilia"}  # "funny" is the Un-set ban, `card_pool.unset_ban_reason`

SUPERTYPES = {"Basic", "Legendary", "Snow", "World"}
KNOWN_TYPES = {
    "Creature", "Land", "Instant", "Sorcery", "Artifact",
    "Enchantment", "Planeswalker", "Battle", "Kindred",
}


_SELF_EVENT = (r"(?:attacks|enters(?: the battlefield)?|dies|leaves the battlefield|blocks|becomes blocked|"
               r"is dealt damage)")
_SELF_TRIGGER = re.compile(rf"(?m)^((?:When|Whenever) ~ {_SELF_EVENT}(?: or {_SELF_EVENT})*, )(?:he|she|it)\b")
_OF_NAME = re.compile(r"^(\S+) (?:of|the) \S")


def substitute_tilde(text: str, name: str, legendary: bool = False) -> str:
    """Replace occurrences of the card name with ~ for canonical matching.

    For a legendary card whose name has a comma, Oracle text refers to the card by the part before the comma
    ("Whenever Dwalin attacks"), so that short form is a self-reference too (ruling 2026-11-25). The same holds for a
    legendary name with no comma that reads "<Name> of ..." or "<Name> the ..." ("Dáin of the Ancient Halls" ->
    "Dáin"; ruling 2026-11-29-4e19593 item 2). It is never substituted for a non-legendary card, inside double
    quotes (a named card), as part of a longer word, or when a capitalised word follows it (another card's name,
    "Dwalin Ironfist").

    A pronoun standing for the card itself is read as ~ where it is the subject right after a trigger about ~:
    "Whenever ~ attacks, he deals ..." -> "Whenever ~ attacks, ~ deals ..." (the trigger names only the card, so the
    pronoun can only mean it)."""
    if not text or not name:
        return text
    out = re.compile(re.escape(name), re.IGNORECASE).sub("~", text)
    short = ""
    if legendary:
        if "," in name:
            short = name.split(",")[0].strip()
        elif _OF_NAME.match(name):
            short = _OF_NAME.match(name).group(1)
    if short:
        rx = re.compile(rf"(?<![\w\"]){re.escape(short)}(?!\w)(?! [A-Z])")
        out = rx.sub(lambda m: m.group(0) if out.count('"', 0, m.start()) % 2 else "~", out)
    elif legendary and len(name.split()) == 2:
        # "Whenever Dáin attacks" on Dáin Ironfoot: the first name alone, only where a self event follows it
        first = re.escape(name.split()[0])
        out = re.sub(rf"(?m)^((?:When|Whenever) ){first}(?= {_SELF_EVENT}\b)", r"\1~", out)
    return _SELF_TRIGGER.sub(r"\1~", out)


def strip_reminder_text(text: str) -> str:
    """Remove parenthesised reminder text, retaining keyword identity.

    Example: 'Flying (This creature can't be blocked...)' -> 'Flying.'
    Collapses leftover double spaces and fixes ' .' -> '.'.
    """
    if not text:
        return text
    out = REMINDER_RE.sub("", text)
    out = re.sub(r"[ \t]{2,}", " ", out)
    out = re.sub(r"\s+\.", ".", out)
    out = re.sub(r"\s+,", ",", out)
    return out.strip()


BASIC_LAND_TYPES = {"Plains", "Island", "Swamp", "Mountain", "Forest"}

# A land with a basic land type gets its mana from the type (CR 305.6), printed only as reminder text.
# Such a land is supported only where the manifest declares `v06.intrinsicLandMana` for its types
# (C3; ruling 2026-11-27-2b10b4d item 2). Never emit the reminder text as an explicit ability: CR 305.7
# would make that wrong under type changes.
INTRINSIC_MANA_REASON = "needs intrinsic mana, CR 305.6"
# A land with no basic land type has nothing to derive a stripped "{T}:" ability from.
LOST_REMINDER_MANA_REASON = "stripped reminder text has a {T}: ability and no basic land type gives it"

_QUOTED_RE = re.compile(r'"[^"]*"')
_ADD_ABILITY_RE = re.compile(r":\s*Add\b")
_COST_TEXT_RE = re.compile(
    r"\{T\}:|(?:\{[^}]+\}|\b(?:Sacrifice|Pay|Discard|Remove|Exile|Tap)\b)[^:()]*:\s*[A-Z]")


def needs_intrinsic_mana(face: dict) -> bool:
    """True for a normalised face that is a basic-typed land with no explicit mana ability of its own
    (a quoted ability is one the card grants, not one it has)."""
    if "Land" not in face.get("types", []) or not BASIC_LAND_TYPES & set(face.get("subtypes", [])):
        return False
    return not _ADD_ABILITY_RE.search(_QUOTED_RE.sub("", face.get("oracle_text", "")))


def land_mana_blocker(face: dict, manifest: dict | None) -> str | None:
    """Why a normalised face's land mana would be lost by compiling it, or None."""
    if "Land" not in face.get("types", []):
        return None
    basics = BASIC_LAND_TYPES & set(face.get("subtypes", []))
    if basics:
        declared = (manifest or {}).get("v06", {}).get("intrinsicLandMana", {}).get("basicLandTypes", {})
        return INTRINSIC_MANA_REASON if needs_intrinsic_mana(face) and not basics <= set(declared) else None
    lost = any("{T}:" in _QUOTED_RE.sub("", chunk)
               for chunk in stripped_cost_text(face.get("oracle_text_raw", "")))
    return LOST_REMINDER_MANA_REASON if lost else None


def stripped_cost_text(raw_text: str) -> list[str]:
    """Parenthesised chunks that strip_reminder_text() removes although they contain "{T}:" or a whole
    "cost: effect" sentence -- worth a look, because removing them can lose an ability."""
    return [chunk for chunk in REMINDER_RE.findall(raw_text or "") if _COST_TEXT_RE.search(chunk)]


def split_sentences(text: str) -> list[str]:
    """Split oracle text into sentences on newlines and period boundaries.

    Keeps Mana-ability colons intact. Handles '—' modal separators by
    keeping them inside sentences; bullet '•' items are split separately.
    """
    if not text:
        return []
    # Normalise whitespace/newlines (Scryfall uses \n between paragraphs).
    t = text.replace("\r\n", "\n").replace("\r", "\n")
    # Bulleted modal options: split on • first.
    if "•" in t:
        parts: list[str] = []
        for chunk in t.split("•"):
            chunk = chunk.strip(" \n")
            if chunk:
                parts.extend(split_sentences(chunk))
        return [p for p in parts if p]
    # Every newline is a paragraph boundary (Scryfall never wraps within one),
    # so split on lines first: "Flying\nWhenever ..." is two sentences. Then
    # split each line on '. ', keeping the period.
    out: list[str] = []
    for line in t.strip().split("\n"):
        for r in re.split(r"\.\s+", line.strip()):
            r = r.strip()
            if not r:
                continue
            if not r.endswith("."):
                r += "."
            out.append(r)
    return out


def mark_after_activated(text: str) -> list[tuple[str, bool]]:
    """``split_sentences``, each sentence paired with True when an earlier sentence on the same oracle
    line (or bullet) is an activated ability, i.e. has a colon outside double quotes (O-12, ruling
    2026-11-27-9665132 item 2). Such a sentence belongs to that ability; it is never parsed on its own."""
    out: list[tuple[str, bool]] = []
    for chunk in (text or "").replace("\r\n", "\n").replace("\r", "\n").split("•"):
        for line in chunk.split("\n"):
            bound = False
            for sentence in split_sentences(line):
                out.append((sentence, bound))
                bound = bound or ":" in re.sub(r'"[^"]*"', "", sentence)
    return out


def parse_type_line(type_line: str) -> tuple[list[str], list[str], list[str]]:
    """Parse 'Legendary Creature — Bear' into (supertypes, types, subtypes)."""
    if not type_line:
        return [], [], []
    # Split on em-dash / en-dash / '--' / ' - '.
    main, _, sub = type_line.partition("—")
    if not sub:
        main, _, sub = type_line.partition("--")
    left = main.strip().split()
    supertypes = [w for w in left if w in SUPERTYPES]
    types = [w for w in left if w in KNOWN_TYPES]
    # Unknown leftovers that are capitalised are treated as types (future-proof,
    # validation will flag truly unknown ones via engine check, not here).
    for w in left:
        if w not in supertypes and w not in types and w not in ("—", "-", "//"):
            # e.g. 'Tribal', 'Host' — keep as type so downstream can mark unsupported.
            types.append(w)
    subtypes: list[str] = []
    if sub:
        # '//' separates faces; caller handles faces, but be tolerant.
        sub = sub.split("//")[0]
        subtypes = [w for w in sub.strip().split() if w]
    return supertypes, types, subtypes


def is_playable(scry: dict) -> tuple[bool, str]:
    """Decide whether a Scryfall object is a playable card.

    Returns (playable, reason). Non-playable objects are excluded from the
    run and counted in the report (un-sets, tokens, art cards, etc.).
    """
    layout = str(scry.get("layout", "normal")).lower()
    if layout in EXCLUDED_LAYOUTS:
        return False, f"excluded layout '{layout}'"
    if "Token" in str(scry.get("type_line", "")):
        return False, "excluded Token type_line"
    set_type = str(scry.get("set_type", "")).lower()
    if set_type in EXCLUDED_SET_TYPES:
        return False, f"excluded set_type '{set_type}'"
    unset = unset_ban_reason(scry)  # ruling COMPILER-2026-12-10-unset-ban: one filter, 33 named exceptions
    if unset:
        return False, unset
    if scry.get("object") == "token":
        return False, "excluded token object"
    if scry.get("card_faces") and layout in EXCLUDED_LAYOUTS:
        return False, f"excluded face layout '{layout}'"
    games = scry.get("games")
    if games is not None and not games:
        return False, "excluded non-playable (no games)"
    return True, ""


def normalize_faces(scry: dict) -> list[dict]:
    """Return one face-dict per face: {name, mana_cost, type_line, oracle_text}."""
    faces = scry.get("card_faces")
    if isinstance(faces, list) and faces:
        out = []
        for f in faces:
            out.append(
                {
                    "name": f.get("name", scry.get("name", "")),
                    "mana_cost": f.get("mana_cost", ""),
                    "type_line": f.get("type_line", ""),
                    "oracle_text": f.get("oracle_text", ""),
                }
            )
        return out
    return [
        {
            "name": scry.get("name", ""),
            "mana_cost": scry.get("mana_cost", ""),
            "type_line": scry.get("type_line", ""),
            "oracle_text": scry.get("oracle_text", ""),
        }
    ]


def normalize_card(scry: dict) -> dict:
    """Normalise one Scryfall object into compiler-internal form."""
    faces_raw = normalize_faces(scry)
    faces = []
    for f in faces_raw:
        raw_text = f.get("oracle_text", "") or ""
        sup, typ, sub = parse_type_line(f.get("type_line", ""))
        tilde = substitute_tilde(raw_text, f.get("name", ""), "Legendary" in sup)
        tilde = substitute_tilde(tilde, scry.get("name", ""), "Legendary" in sup)
        stripped = strip_reminder_text(tilde)
        faces.append(
            {
                "name": f.get("name", ""),
                "mana_cost": f.get("mana_cost", ""),
                "supertypes": sup,
                "types": typ,
                "subtypes": sub,
                "oracle_text_raw": raw_text,
                "oracle_text": stripped,
                "sentences": split_sentences(stripped),
            }
        )
    playable, reason = is_playable(scry)
    return {
        "oracle_id": scry.get("oracle_id", ""),
        "name": scry.get("name", ""),
        "mana_cost": scry.get("mana_cost", ""),
        "color_identity": scry.get("color_identity", []),
        "power": scry.get("power"),
        "toughness": scry.get("toughness"),
        "loyalty": scry.get("loyalty"),
        "layout": scry.get("layout", "normal"),
        "set": scry.get("set", ""),
        "set_type": scry.get("set_type", ""),
        "playable": playable,
        "exclude_reason": reason,
        "faces": faces,
    }
