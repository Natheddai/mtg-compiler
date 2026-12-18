"""P028: 'Exile target creature.' (bare sentence only). Narrowest target kind."""
from mtg_compiler.version import ENGINE_VERSION
import json
import sys
from pathlib import Path

from mtg_compiler.patterns import build_from_match, match_pattern

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

from deck_report import ORACLE_STAMP, compile_card  # noqa: E402

CAPS = json.loads((ROOT / f"capabilities-{ENGINE_VERSION}.json").read_text(encoding="utf-8"))
GOLDEN = ROOT / "tests" / "golden" / "golden_p028.json"


def _card(text, name="Exile Probe", type_line="Instant"):
    return {"oracle_id": "p028-" + name.lower().replace(" ", "-"), "name": name, "mana_cost": "{2}{W}",
            "type_line": type_line, "oracle_text": text, "color_identity": ["W"], "layout": "normal",
            "set": "tst", "set_type": "expansion", "games": ["paper"]}


def test_matches_and_builds_the_narrow_shape():
    pat, m = match_pattern("Exile target creature.", ORACLE_STAMP)
    assert pat["id"] == "P028_exile_target_creature"
    assert build_from_match(pat["id"], m, "Exile target creature.", ORACLE_STAMP) == {"spell": {
        "targets": "targetCreature",
        "effects": [{"node": "moveZone", "target": "targetCreature", "destination": "exile"}]}}


def test_does_not_over_match():
    for s in ("Exile target creature you control.", "Exile target creature with power 4 or greater.",
              "Exile target permanent.", "Exile target creature an opponent controls.",
              "Exile target card from a graveyard.", "Exile all creatures.", "Exile target creature or planeswalker."):
        pat, _ = match_pattern(s, ORACLE_STAMP)
        assert pat is None or pat["id"] != "P028_exile_target_creature", s


def test_card_with_other_sentences_stays_unparseable_c4():
    # (The first sentence plus "Its controller gains life equal to its power." is Swords to Plowshares: read since 0.30 as
    # an effect list, P099, `tests/test_batch5.py`.)
    for text in ("Exile target creature. Its controller may search their library for a basic land card, "
                 "put that card onto the battlefield tapped, then shuffle.",):
        card, residue = compile_card(_card(text), ORACLE_STAMP, CAPS)
        assert card is None and residue


def test_golden_card():
    card, residue = compile_card(_card("Exile target creature."), ORACLE_STAMP, CAPS)
    assert {"card": card, "residue": residue} == json.loads(GOLDEN.read_text(encoding="utf-8"))
