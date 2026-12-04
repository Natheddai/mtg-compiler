"""Turn-gated damage prevention on itself (ruling COMPILER-2026-12-04-6d18ab9 item 2; engine 0.3.31, DSL v0.24; CR 615):
`mtg_compiler/prevention.py`, P062 and M17, and the oracle mirror's port of the manifest's `prevention` and
`delayedTriggers` loader checks.

What is pinned: the exact compiled form (its key set is the one `schema/COMPILER_README.md` prints for Frodo's static),
the engine checker's verdict on Frodo's whole commander card, a named refusal per neighbour the slice does not read, one
ablation per manifest gate (the same sentence with the gating entry removed is refused by name, C3/C4), and the gate word
dropped from the emitted form (the form test and the checker's own account of the turn gate both see it).
"""

import copy
import json
import re
import sys
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

from mtg_compiler import patterns, prevention  # noqa: E402
from mtg_compiler.oracle_v06 import ManifestOracle  # noqa: E402
from mtg_compiler.search import Refused  # noqa: E402
from mtg_compiler.version import ENGINE_VERSION  # noqa: E402
from deck_report import _oracle_by_name, compile_card, judge_card  # noqa: E402
from conftest import require_checker_or_skip  # noqa: E402

MANIFEST = json.loads((ROOT / f"capabilities-{ENGINE_VERSION}.json").read_text(encoding="utf-8"))
SCHEMA = json.loads((ROOT / "schema" / "card-dsl.v0.24.json").read_text(encoding="utf-8"))
DSL = MANIFEST["dsl"]
ORACLE = ManifestOracle(MANIFEST)

YOURS = "During your turn, prevent all damage that would be dealt to ~."
THEIRS = "During each opponent's turn, prevent all damage that would be dealt to ~."


def form(whose):
    return {"kind": "replacement", "replaces": {"event": "damage", "scope": "self"},
            "instead": {"node": "preventDamage", "amount": "all", "target": "self"},
            "duration": "asLongAs", "while": {"condition": "turn", "whose": whose}}


def parsed(text, dsl=DSL):
    a, spell, modes, residue, missing = patterns.parse_text(text, dsl)
    return a, residue, [m["construct"] for m in missing]


def scry(text, name="Probe"):
    return {"oracle_id": "prev-" + name.lower(), "name": name, "mana_cost": "{1}{W}", "type_line": "Creature — Halfling",
            "oracle_text": text, "color_identity": ["W"], "layout": "normal", "set": "tst", "set_type": "expansion",
            "games": ["paper"], "power": "2", "toughness": "2", "legalities": {"commander": "legal"}}


# ------------------------------------------------------------------------------------------------- the form
@pytest.mark.parametrize("text,whose", [(YOURS, "you"), (THEIRS, "opponent")])
def test_the_sentence_is_one_replacement_with_the_turn_gate(text, whose):
    a, residue, missing = parsed(text)
    assert residue == [] and missing == []
    assert a == [form(whose)]


def test_the_key_set_is_the_one_the_readme_prints_for_frodos_static():
    readme = (ROOT / "schema" / "COMPILER_README.md").read_text(encoding="utf-8")
    seg = re.search(r"static: `(\{.*?\})`\.", readme, re.DOTALL).group(1)
    printed = json.loads(re.sub(r"\s+", "", seg))
    # the README prints the target as the bare word `self`: the compiled card keeps it a word (a replacement body keeps
    # the pre-0.6 shape), so it is not expanded to a selector object
    assert printed == form("you")
    card, residue = compile_card(scry("During your turn, prevent all damage that would be dealt to Probe."), DSL, MANIFEST)
    assert residue == [] and card["abilities"] == [printed]


def test_the_pattern_is_stamped_at_the_prevention_table_and_reads_the_whole_sentence_only():
    pat = next(p for p in patterns.PATTERNS if p["id"] == "P062_turn_prevention")
    assert pat["since"] == MANIFEST["prevention"]["since"] and pat["samples"]
    for text in ("During your turn, prevent all damage that would be dealt to ~ and to you.",
                 "During your turn, prevent all damage that would be dealt to ~ by sources you don't control."):
        a, residue, missing = parsed(text)
        assert a == [] and missing == ["damage_prevention"], (text, a)


# ------------------------------------------------------------------------------------------------- Frodo, the real card
def _frodo():
    by = _oracle_by_name([ROOT / "data" / "oracle" / "corpus-oracle.json"])
    return by["Frodo, Determined Hero"]


def test_frodos_commander_compiles_with_nothing_left_over():
    card, residue = compile_card(_frodo(), DSL, MANIFEST)
    assert residue == []
    assert [a["kind"] for a in card["abilities"]] == ["triggered", "replacement"]
    assert card["abilities"][1] == form("you")


def test_the_engine_checker_passes_the_whole_card():
    require_checker_or_skip()
    rec = judge_card("Frodo, Determined Hero", _frodo(), ORACLE, SCHEMA, DSL, True, MANIFEST)
    assert rec["compilerVerdict"] == "supported" and rec["checkerVerdict"] == "pass" and rec["fullySupported"], rec
    # the checker's own account names the gate it saw: the opponent's turn is not prevented
    assert "(gate)" in rec["checkerReport"]["results"][0]["reason"]


def _check(card):
    from mtg_compiler.engine_checkcard import run_checker
    with tempfile.NamedTemporaryFile("w", suffix=".json", encoding="utf-8", delete=False) as f:
        json.dump({"schemaVersion": DSL, "cards": [card]}, f)
    try:
        return run_checker(f.name)
    finally:
        Path(f.name).unlink(missing_ok=True)


def test_ablation_the_gate_word_dropped_fails_the_form_test_and_the_checker_sees_it():
    require_checker_or_skip()
    card, _ = compile_card(_frodo(), DSL, MANIFEST)
    ablated = copy.deepcopy(card)
    del ablated["abilities"][1]["while"]
    assert ablated["abilities"][1] != form("you")                               # the form test fails
    whole, gateless = _check(card), _check(ablated)
    assert "(gate)" in json.dumps(whole.report) and "(gate)" not in json.dumps(gateless.report)


# ------------------------------------------------------------------------------------------------- neighbours, refused
@pytest.mark.parametrize("text", [
    "During your turn, prevent all damage that would be dealt to you.",
    "During your turn, prevent all damage that would be dealt to target creature.",
    "During your turn, prevent all damage that would be dealt to creatures you control.",
    "During your turn, prevent all combat damage that would be dealt to ~.",
    "Prevent all damage that would be dealt to ~ during your turn.",
    "Prevent all damage that would be dealt this turn.",
    "Prevent all combat damage that would be dealt this turn.",
    "Prevent all damage that sources of the color of your choice would deal this turn.",
    "During an opponent's turn, prevent all damage that would be dealt to ~.",
    "During each player's turn, prevent all damage that would be dealt to ~.",
])
def test_every_neighbour_is_refused_by_name_never_read(text):
    a, residue, missing = parsed(text)
    assert a == [] and missing == ["damage_prevention"], (a, residue, missing)


def test_below_the_stamp_the_sentence_is_the_named_refusal_too():
    a, residue, missing = parsed(YOURS, "0.23")
    assert a == [] and missing == ["damage_prevention"]


def test_the_detector_leaves_other_damage_text_alone():
    for text in ("~ deals 2 damage to any target.", "Prevent the next 3 damage that would be dealt to any target this turn."):
        assert patterns.match_missing(text, DSL) is None


# ------------------------------------------------------------------------------------------------- gates (C3)
def _build(man, whose="your"):
    return prevention.build(re.match(prevention.SENTENCE_REGEX, f"During {whose} turn, prevent all damage that would be dealt "
                                                                 "to ~.", re.IGNORECASE), man, DSL)


ABLATIONS = [
    ("prevention table", "your", lambda m: m.pop("prevention")),
    ("prevention.since after the stamp", "your", lambda m: m["prevention"].update(since="0.25")),
    ("prevention.amountWords all", "your", lambda m: m["prevention"]["amountWords"].remove("all")),
    ("prevention.gateConditions turn", "your", lambda m: m["prevention"]["gateConditions"].remove("turn")),
    ("prevention.turnWhose you", "your", lambda m: m["prevention"]["turnWhose"].remove("you")),
    ("prevention.turnWhose opponent", "each opponent's", lambda m: m["prevention"]["turnWhose"].remove("opponent")),
    ("prevention.turnGateEvents damage", "your", lambda m: m["prevention"]["turnGateEvents"].remove("damage")),
    ("replacesEvents damage", "your", lambda m: m["replacesEvents"].remove("damage")),
    ("insteadNodes preventDamage", "your", lambda m: m["insteadNodes"].remove("preventDamage")),
    ("insteadPairings preventDamage/damage", "your", lambda m: m["insteadPairings"]["preventDamage"].pop("damage")),
    ("insteadTargets self", "your", lambda m: m["insteadTargets"].remove("self")),
    ("durations asLongAs", "your", lambda m: m["durations"].remove("asLongAs")),
]


@pytest.mark.parametrize("label,whose,mutate", ABLATIONS, ids=[a[0] for a in ABLATIONS])
def test_ablation_each_manifest_gate_is_named_when_removed(label, whose, mutate):
    ok = _build(MANIFEST, whose)
    assert isinstance(ok, dict) and ok["kind"] == "replacement", ok
    m = copy.deepcopy(MANIFEST)
    mutate(m)
    refused = _build(m, whose)
    assert isinstance(refused, Refused) and refused.construct == "damage_prevention", refused


def test_ablation_the_pattern_removed_leaves_the_sentence_as_residue_or_refusal():
    saved = list(patterns.PATTERNS)
    try:
        patterns.PATTERNS[:] = [p for p in saved if p["id"] != "P062_turn_prevention"]
        a, residue, missing = parsed(YOURS)
    finally:
        patterns.PATTERNS[:] = saved
    assert a == [] and (residue or missing)


# ------------------------------------------------------------------------------------------------- the oracle mirror
def _card(ability):
    return {"id": "p", "oracleId": "o-p", "name": "P", "types": ["Creature"], "power": 1, "toughness": 1,
            "abilities": [ability]}


def test_the_oracle_accepts_the_form_at_the_new_stamp_and_refuses_it_below():
    assert ORACLE.check(_card(form("you")), DSL).supported
    assert ORACLE.check(_card(form("opponent")), DSL).supported
    old = ORACLE.check(_card(form("you")), "0.23")
    assert not old.supported and old.cause == "Unimplemented"


def test_the_oracle_names_all_below_the_stamp_and_the_turn_gate_off_a_damage_replacement():
    allonly = form("you")
    del allonly["while"]
    allonly["duration"] = "indefinite"
    assert ORACLE.check(_card(allonly), DSL).supported
    assert ORACLE.check(_card(allonly), "0.23").cause == "Unimplemented"
    off = {"kind": "replacement", "replaces": {"event": "dies", "scope": "self"},
           "instead": {"node": "moveZone", "destination": "exile"}, "duration": "asLongAs",
           "while": {"condition": "turn", "whose": "you"}}
    assert ORACLE.check(_card(off), DSL).cause == "Unimplemented"


YOU = {"controller": "you", "of": "player"}


def _trigger_card(effect, delayed):
    ability = {"kind": "triggered", "trigger": {"on": "entersBattlefield", "source": {"self": True}}, "effects": [effect]}
    if delayed:
        ability["delayUntil"] = "endStep"
    return _card(ability)


@pytest.mark.parametrize("effect", [{"node": "draw", "target": YOU, "count": 1, "optional": True},
                                    {"node": "sacrifice", "target": {"self": True}}])
def test_the_oracle_refuses_what_a_delayed_trigger_cannot_carry(effect):
    # the same effect in an ordinary trigger is supported; only `delayUntil` makes it Unimplemented (`delayedTriggers`)
    assert ORACLE.check(_trigger_card(effect, False), DSL).supported
    verdict = ORACLE.check(_trigger_card(effect, True), DSL)
    assert not verdict.supported and verdict.cause == "Unimplemented"
    m = copy.deepcopy(MANIFEST)
    m["delayedTriggers"] = {"effectsNotImplemented": [], "flagsNotImplemented": []}
    assert ManifestOracle(m).check(_trigger_card(effect, True), DSL).supported


def test_a_plain_delayed_trigger_is_still_supported():
    assert ORACLE.check(_trigger_card({"node": "draw", "target": YOU, "count": 1}, True), DSL).supported
