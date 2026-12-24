"""Guard (user, 2026-12-23; ruling COMPILER-2026-12-23-c9a section 4): a test card with a real card's name is a
faithful copy of it (name, cost, types, power/toughness, rules text). A card simplified on purpose gets a made-up name.

Reads every card written as data in the tests: each dict literal in a test module and each object in a fixture. Both
spellings are compared: the oracle file's (mana_cost, type_line, oracle_text) and the DSL's (manaCost, types, text).
"""

import ast
import json
import re
import sys
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

from text_check import oracle_entries  # noqa: E402


def _dicts(value):
    if isinstance(value, dict):
        yield value
        for v in value.values():
            yield from _dicts(v)
    elif isinstance(value, list):
        for v in value:
            yield from _dicts(v)


def _written_cards():
    for path in sorted((ROOT / "tests").rglob("*.py")):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Dict):
                try:
                    yield path.name, ast.literal_eval(node)
                except ValueError:
                    continue
    for path in sorted((ROOT / "tests" / "fixtures").rglob("*.json")):
        for d in _dicts(json.loads(path.read_text(encoding="utf-8"))):
            yield path.name, d


def _types(line: str) -> list[str]:
    return [w for w in line.partition("—")[0].split() if w not in ("Legendary", "Basic", "Snow", "World", "Kindred")]


def _no_reminders(text) -> str:
    """Rules text without reminder text (CR 207.2a), but a text that is only reminder text keeps its words."""
    bare = re.sub(r" ?\([^()]*\)", "", text or "").strip()
    return bare or (text or "").strip("()")


def differences(card: dict, real: dict) -> list[str]:
    face = (real.get("card_faces") or [real])[0]
    out = []
    pairs = [("mana_cost", "mana_cost"), ("manaCost", "mana_cost"), ("oracle_text", "oracle_text"), ("text", "oracle_text"),
             ("type_line", "type_line"), ("power", "power"), ("toughness", "toughness")]
    for mine, theirs in pairs:
        if mine not in card:
            continue
        got, want = card[mine], face.get(theirs, real.get(theirs))
        if mine in ("power", "toughness"):
            got, want = str(got), str(want)
        elif mine in ("mana_cost", "manaCost"):
            got, want = got or "", want or ""
        if mine in ("oracle_text", "text"):
            got, want = _no_reminders(got), _no_reminders(want)
        if got != want:
            out.append(f"{mine}: {got!r}, the card has {want!r}")
    if "types" in card and card["types"] != _types(face.get("type_line", "")):
        out.append(f"types: {card['types']!r}, the card has {face.get('type_line')!r}")
    return out


def test_every_test_copy_of_a_real_card_is_faithful():
    real = {n: c for n, c in oracle_entries().items() if not c.get("type_line", "").startswith("Token")}
    bad = []
    for where, card in _written_cards():
        name = card.get("name")
        if isinstance(name, str) and unicodedata.normalize("NFC", name) in real:
            found = differences(card, real[unicodedata.normalize("NFC", name)])
            bad += [f"{where}: {name}: {d}" for d in found]
    assert sorted(set(bad)) == []


def test_a_changed_copy_is_found():
    real = {"mana_cost": "{1}", "type_line": "Artifact", "oracle_text": "{T}: Add {C}{C}."}
    assert differences({"manaCost": "{1}", "types": ["Artifact"], "text": "{T}: Add {C}{C}."}, real) == []
    assert differences({"manaCost": "{2}", "types": ["Creature"], "text": "{T}: Add {C}."}, real)
