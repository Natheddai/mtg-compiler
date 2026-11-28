"""Deck-corpus helpers: basic-land names, NFC names, and the sentence template the corpus line groups
residue by. Offline (C1)."""

from __future__ import annotations

import re
import unicodedata

BASIC_NAMES = {"Plains", "Island", "Swamp", "Mountain", "Forest", "Wastes"}


def nfc(s: str) -> str:
    return unicodedata.normalize("NFC", s)


def is_basic(name: str) -> bool:
    return name in BASIC_NAMES or name.startswith("Snow-Covered ")


_REMINDER = re.compile(r"\([^)]*\)")
_BRACE = re.compile(r"\{[^}]*\}")
# Kept literal: {T}/{Q} (a tap cost is its own blocker) and {X} (variable_x).
_KEEP_SYMBOLS = {"{T}", "{Q}", "{X}"}


def self_names(name: str) -> list[str]:
    """Ways a card refers to itself: full name, a comma-short name, and "~"."""
    names = {nfc(name)}
    for face in nfc(name).split(" // "):
        names.add(face)
        if ", " in face:
            names.add(face.split(", ")[0])
    return sorted(names, key=lambda n: (-len(n), n))


def template_of(sentence: str, name: str) -> str:
    """Card name -> CARDNAME, digits -> N, mana/cost symbols -> {M}, lower-cased,
    reminder text dropped, whitespace collapsed."""
    t = _REMINDER.sub("", nfc(sentence))
    for n in self_names(name):
        t = t.replace(n, "\x00")
    t = t.replace("~", "\x00").lower().replace("\x00", "CARDNAME")
    t = _BRACE.sub(lambda m: m.group(0).upper() if m.group(0).upper() in _KEEP_SYMBOLS else "{M}", t)
    t = re.sub(r"\d+", "N", t)
    t = re.sub(r"\s+", " ", t).strip(" .")
    return t
