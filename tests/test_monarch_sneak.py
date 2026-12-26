"""The monarch, casting creature spells from your graveyard, and sneak (ruling COMPILER-2026-12-26-crown-leonardo;
engine 0.3.78, DSL 0.47): `mtg_compiler/monarch_sneak.py`, P216-P219.

Each form is checked for the exact DSL it emits, its refusal by name without the manifest entry that gates it, and no
reading before DSL 0.47. Crown of Gondor, Leonardo, Sewer Samurai are judged by the real engine checker.
"""

import copy
import gzip
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

from mtg_compiler import monarch_sneak, patterns  # noqa: E402
from mtg_compiler.oracle_v06 import ManifestOracle  # noqa: E402
from mtg_compiler.search import Refused  # noqa: E402
from mtg_compiler.version import ENGINE_VERSION  # noqa: E402
from deck_report import compile_card, judge_card  # noqa: E402
from conftest import require_checker_or_skip  # noqa: E402

ORACLE_FILE = ROOT / "data" / "oracle" / "oracle-cards-20261127.jsonl.gz"

MANIFEST = json.loads((ROOT / f"capabilities-{ENGINE_VERSION}.json").read_text(encoding="utf-8"))
DSL = MANIFEST["dsl"]
SCHEMA = json.loads((ROOT / "schema" / f"card-dsl.v{DSL}.json").read_text(encoding="utf-8"))


def parsed(text, dsl=DSL):
    a, _, _, residue, missing = patterns.parse_text(text, dsl)
    return a, residue, [m["construct"] for m in missing]


def only(text):
    a, residue, missing = parsed(text)
    assert residue == [] and missing == [], (residue, missing)
    return a


GRAVE = ("During your turn, you may cast creature spells with power or toughness {n} or less from your graveyard. If "
         "you cast a spell this way, that creature enters with a finality counter on it.")


def test_a_trigger_makes_you_the_monarch_with_and_without_the_condition():
    head = "Whenever a legendary creature you control enters, "
    plain, = only(head + "you become the monarch.")
    cond, = only(head + "if there is no monarch, you become the monarch.")
    assert plain["effects"] == [{"node": "becomeMonarch", "target": {"controller": "you", "of": "player"}}]
    assert "interveningIf" not in plain
    assert cond == {**plain, "interveningIf": {"condition": "noMonarch"}}
    assert plain["trigger"] == {"on": "entersBattlefield", "source": {
        "of": "permanent", "controller": "you", "supertypes": ["Legendary"], "types": ["Creature"]}}


def test_an_equip_cost_and_its_monarch_discount_are_both_read_from_the_text():
    a, = only("Equip {5}. This ability costs {2} less to activate if you're the monarch.")
    assert a == {"kind": "keyword", "keyword": "equip", "costs": [{"cost": "mana", "amount": "{5}"}],
                 "costModifier": {"direction": "reduce", "amount": {"mana": "{2}"}, "ifMonarch": True}}


def test_casting_from_the_graveyard_takes_its_number_from_the_text():
    a, = only(GRAVE.format(n=3))
    assert [r["stats"] for r in a["spells"]["anyOf"]] == [[{"stat": s, "op": "<=", "value": 3}]
                                                          for s in ("power", "toughness")]
    assert (a["during"], a["players"], a["withCounter"]) == ("yourTurn", "you", "finality")


def test_sneak_is_a_card_field_and_only_on_a_creature():
    card = {"oracle_id": "testbench-nightblade", "name": "Testbench Nightblade", "mana_cost": "{4}{B}", "type_line": "Creature — Ninja",
            "oracle_text": "Sneak {1}{B}{B}", "color_identity": ["B"], "layout": "normal", "set": "tst",
            "set_type": "expansion", "games": ["paper"], "power": "2", "toughness": "3",
            "legalities": {"commander": "legal"}}
    built, residue = compile_card(card, DSL, MANIFEST)
    assert residue == [] and built["sneak"] == "{1}{B}{B}" and built.get("abilities", []) == []
    built, residue = compile_card({**card, "type_line": "Artifact"}, DSL, MANIFEST)
    assert built is None and residue == ["sneak on a card that is not a creature"]


def _without(*path):
    man = copy.deepcopy(MANIFEST)
    at = man["v06"]
    for key in path[:-1]:
        at = at[key]
    del at[path[-1]]
    return man


@pytest.mark.parametrize("text,path,construct", [
    ("Equip {5}. This ability costs {2} less to activate if you're the monarch.",
     ("costModifier", "keywordSelfSince"), "equip_discount"),
    (GRAVE.format(n=3), ("abilityKinds", "static", "fields", "withCounter"), "cast_from_graveyard"),
    ("Sneak {1}{B}{B}", ("sneak",), "sneak"),
    ("Whenever ~ enters, if there is no monarch, you become the monarch.",
     ("conditions", "kinds", "noMonarch"), "monarch"),
])
def test_without_its_manifest_entry_a_form_is_refused_by_name(text, path, construct):
    def read(man):
        return monarch_sneak.read(text, man, DSL, lambda t: patterns._read_sentence(t, DSL)[1])

    assert "ability" in read(MANIFEST)
    refused = read(_without(*path))
    assert isinstance(refused, Refused) and refused.construct == construct, refused


@pytest.mark.parametrize("text", [
    "Equip {5}. This ability costs {2} less to activate if you're the monarch.", GRAVE.format(n=3),
    "Sneak {1}{B}{B}", "Whenever ~ enters, you become the monarch."])
def test_nothing_is_read_before_the_version(text):
    a, residue, _ = parsed(text, dsl="0.46")
    assert not any("_sneak" in x or "castFromGraveyard" in json.dumps(x) or "Monarch" in json.dumps(x) for x in a)
    assert residue


@pytest.mark.parametrize("name", ["Crown of Gondor", "Leonardo, Sewer Samurai"])
def test_the_real_cards_pass_the_engine_checker(name):
    require_checker_or_skip()
    with gzip.open(ORACLE_FILE, "rt", encoding="utf-8") as lines:
        card = next(c for c in map(json.loads, lines) if c["name"] == name)
    rec = judge_card(name, card, ManifestOracle(MANIFEST), SCHEMA, DSL, True, MANIFEST)
    assert rec["fullySupported"], rec
