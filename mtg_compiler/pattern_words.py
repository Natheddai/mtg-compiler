"""Pattern parser, one part: number words, permanent types and keyword words. See `patterns.py`."""

from __future__ import annotations

import re

from .keywords import KEYWORD_PHRASES

NUMBER_WORDS: dict[str, int] = {
    "a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4,
    "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
}
NUMBER = r"(?:\d+|a|an|one|two|three|four|five|six|seven|eight|nine|ten)"   # a count as printed


def parse_count(token: str) -> int | None:
    token = token.strip().lower()
    if token in NUMBER_WORDS:
        return NUMBER_WORDS[token]
    if token == "a card":
        return 1
    m = re.match(r"^(\d+)$", token)
    if m:
        return int(m.group(1))
    m = re.match(r"^(\d+)\s+cards?$", token)
    if m:
        return int(m.group(1))
    if token in ("a card", "two cards", "three cards"):
        return {"a card": 1, "two cards": 2, "three cards": 3}[token]
    return None


def subtype_to_perm_id(subtype_phrase: str) -> str:
    """Map 'a Bear' / 'an Elf' to a canonical permanent id ('bear')."""
    s = subtype_phrase.strip().lower()
    s = re.sub(r"^(a|an)\s+", "", s)
    s = re.sub(r"[^a-z0-9]+", "_", s).strip("_")
    return s or "unknown"


def grantable_keyword_tokens(text: str) -> list[str] | None:
    """Split a comma/and-joined keyword list ('trample', 'trample and lifelink', 'flying, first"
    strike, and double strike') into engine keyword tokens via keywords.KEYWORD_PHRASES -- the same
    table extract_keywords() uses for plain keyword lines, so "grantable" here means exactly what a
    bare keyword line would accept. Returns None if the list is empty or any phrase in it isn't in
    that table (manifest-ungrantable, like protection or landwalk, or just not a keyword at all): the
    caller then leaves the whole sentence as residue rather than emitting a partial grant (C4).
    """
    norm = text.strip().lower()
    norm = norm.replace(", and ", ", ").replace(" and ", ", ")
    phrases = [p.strip() for p in norm.split(",") if p.strip()]
    if not phrases:
        return None
    tokens: list[str] = []
    for p in phrases:
        if p not in KEYWORD_PHRASES:
            return None
        tokens.append(KEYWORD_PHRASES[p])
    return tokens


def word_number(token: str) -> int:
    token = token.strip().lower()
    if token in NUMBER_WORDS:
        return NUMBER_WORDS[token]
    m = re.match(r"^(\d+)$", token)
    if m:
        return int(m.group(1))
    raise ValueError(f"unknown number token: {token!r}")


def draw_count(token: str) -> int:
    token = token.strip().lower()
    if token in ("a card", "one card"):
        return 1
    if token in NUMBER_WORDS:
        return NUMBER_WORDS[token]
    m = re.match(r"^(\d+)\s+cards?$", token)
    if m:
        return int(m.group(1))
    if token in ("two cards", "three cards"):
        return {"two cards": 2, "three cards": 3}[token]
    c = parse_count(token)
    if c is not None:
        return c
    raise ValueError(f"unknown draw count: {token!r}")
