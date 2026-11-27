"""A permanent card never carries a one-shot top-level `spell` body (ruling 2026-11-27-1ae8518 item 5), on
both the live path (pipeline.compile_one) and the v0.6 path (deck_report.compile_card). An adventurer's
`spell` lives inside `adventure`, so the guard does not catch it."""

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

from mtg_compiler.patterns import parse_text  # noqa: E402
from mtg_compiler.pipeline import compile_one  # noqa: E402
from mtg_compiler.version import ENGINE_VERSION  # noqa: E402
from deck_report import ORACLE_STAMP, compile_card  # noqa: E402

CAPS = json.loads((ROOT / f"capabilities-{ENGINE_VERSION}.json").read_text(encoding="utf-8"))
LIVE_SCHEMA = json.loads((ROOT / "schema" / "card-dsl.v0.5.json").read_text(encoding="utf-8"))
_DOC = json.loads((ROOT / "data" / "oracle" / "corpus-oracle.json").read_text(encoding="utf-8"))
BY_NAME = {c["name"]: c for c in (_DOC.get("data", _DOC) if isinstance(_DOC, dict) else _DOC)}
STRAY = "You gain 1 life."
# Pristine Talisman's two sentences on separate lines: on one line the O-12 activated-sentence guard
# already rejects them, so only this shape shows what the permanent guard itself does.
SHAPE = "{T}: Add {C}.\n" + STRAY


def _card(type_line, text=SHAPE):
    return {"oracle_id": "guard-probe", "name": "Guard Probe", "mana_cost": "{3}", "type_line": type_line,
            "oracle_text": text, "color_identity": [], "layout": "normal", "set": "tst", "set_type": "expansion",
            "games": ["paper"], "power": "1", "toughness": "1"}


PERMANENTS = ["Artifact", "Creature — Dwarf", "Enchantment", "Land", "Legendary Planeswalker — Probe",
              "Battle — Siege", "Artifact Creature — Golem"]


def test_the_shape_alone_parses_with_a_spell_and_no_residue():
    # Without this the guard tests below would pass vacuously.
    for dsl in ("0.5", ORACLE_STAMP):
        _abilities, spell, _modes, residue, missing = parse_text(SHAPE, dsl)
        assert spell is not None and residue == [] and missing == []


@pytest.mark.parametrize("type_line", PERMANENTS)
def test_live_path_rejects_a_spell_on_a_permanent(type_line):
    result = compile_one(_card(type_line), LIVE_SCHEMA, CAPS)
    assert (result["status"], result["card"], result["residue"]) == ("unparseable", None, [STRAY])
    assert any(STRAY in r for r in result["reasons"])
    assert [m["oraclePhrase"] for m in result["missing"]] == [STRAY]


@pytest.mark.parametrize("type_line", PERMANENTS)
def test_v06_path_rejects_a_spell_on_a_permanent(type_line):
    assert compile_card(_card(type_line), ORACLE_STAMP, CAPS) == (None, [STRAY])


@pytest.mark.parametrize("type_line", ["Instant", "Sorcery"])
def test_a_spell_card_keeps_its_spell(type_line):
    scry = _card(type_line, STRAY)
    assert compile_one(scry, LIVE_SCHEMA, CAPS)["card"]["spell"]["effects"][0]["node"] == "gainLife"
    assert compile_card(scry, ORACLE_STAMP, CAPS)[0]["spell"]["effects"][0]["node"] == "gainLife"


def test_a_real_adventurer_passes_the_guard():
    card, residue = compile_card(BY_NAME["Bofur, Reliable Guardian // Concerted Care"], ORACLE_STAMP, CAPS)
    assert residue == [] and "spell" not in card and card["adventure"]["spell"]


def test_adventurer_with_a_stray_spell_on_the_permanent_half_names_the_sentence():
    scry = json.loads(json.dumps(BY_NAME["Bofur, Reliable Guardian // Concerted Care"]))
    scry["card_faces"][0]["oracle_text"] = "Lifelink\n" + STRAY
    assert compile_card(scry, ORACLE_STAMP, CAPS) == (None, [STRAY])
