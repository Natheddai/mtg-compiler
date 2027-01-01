"""Compiler-only side job (ruling COMPILER-2026-12-12-87975a7-compiler-only; engine 0.3.37, DSL v0.26;
`mtg_compiler/mana_timing.py`, P075 in `batch2.py`): "Add one mana of any color" (P076), two mana symbols (P077),
"enters tapped unless you control a|an <noun>" (P075, atLeast 1), and "Activate only as a sorcery" / "Activate only once
each turn" bound to the activated ability on their line. Each shape has a test, each named refusal a test (with an
ablation of its manifest gate), one witness per shape passes the 0.3.37 checker (R-5), an older stamp keeps its verdict
(I13), and a mana line is never read without the restriction that follows it (C4)."""

import copy
import json
import re
import sys
from pathlib import Path

import pytest

from conftest import require_checker_or_skip
from mtg_compiler import batch2, mana_timing, patterns
from mtg_compiler.oracle_v06 import ManifestOracle, schema_first_verdicts
from mtg_compiler.patterns import match_pattern, parse_activation_costs, parse_text
from mtg_compiler.search import Refused
from mtg_compiler.version import ENGINE_VERSION, manifest_dsl

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from deck_report import compile_card, judge_card  # noqa: E402

MANIFEST = json.loads((ROOT / f"capabilities-{ENGINE_VERSION}.json").read_text(encoding="utf-8"))
DSL = manifest_dsl()
SCHEMA = json.loads((ROOT / "schema" / f"card-dsl.v{DSL}.json").read_text(encoding="utf-8"))
ORACLE = ManifestOracle(MANIFEST)
YOU = {"controller": "you", "of": "player"}
TAP = [{"cost": "tap"}]
DRAW = {"node": "draw", "target": YOU, "count": 1}


def _scry(text, type_line="Artifact", name="Side Probe", cost="{2}"):
    card = {"oracle_id": "probe-" + name.lower().replace(" ", "-"), "name": name, "mana_cost": cost,
            "type_line": type_line, "oracle_text": text, "color_identity": ["R"], "layout": "normal",
            "set": "tst", "set_type": "expansion", "games": ["paper"]}
    if "Creature" in type_line:
        card.update(power="1", toughness="1")
    return card


def _read(text, dsl=DSL):
    abilities, _spell, _modes, residue, missing = parse_text(text, dsl)
    assert not residue and not missing, (residue, missing)
    assert len(abilities) == 1, abilities
    return abilities[0]


def _out(text, dsl=DSL):
    abilities, _spell, _modes, residue, missing = parse_text(text, dsl)
    return abilities, residue, [m["construct"] for m in missing]


def _pid(text, dsl=DSL):
    pat, _m = match_pattern(text, dsl)
    return pat["id"] if pat else None


def _supported(text, type_line="Artifact"):
    """The compiled card the pipeline writes, judged by the manifest oracle (``supported``, never the truthy tuple)."""
    card, residue = compile_card(_scry(text, type_line), DSL, MANIFEST)
    assert card is not None, residue
    return schema_first_verdicts(ORACLE, {"schemaVersion": DSL, "cards": [card]}, SCHEMA)[1][0].supported


def test_the_cost_grammar_is_the_patterns_one():
    """`mana_timing` keeps its own copy of the cost regex (an import would be circular); it must stay equal."""
    assert mana_timing._COSTS == patterns._COSTS


# ------------------------------------------------------------------------------------------------- P076
@pytest.mark.parametrize("text,costs", [
    ("{T}: Add one mana of any color.", TAP),
    ("{1}, {T}: Add one mana of any color.", [{"cost": "mana", "amount": "{1}"}, {"cost": "tap"}]),
    ("{T}, Pay 1 life: Add one mana of any color.", [{"cost": "tap"}, {"cost": "payLife", "amount": 1}]),
])
def test_one_mana_of_any_color_is_five_colours_never_colorless(text, costs):
    ability = _read(text)
    assert ability == {"kind": "activated", "costs": costs,
                       "effects": [{"node": "addMana", "color": "W", "orColors": ["U", "B", "R", "G"], "target": YOU}]}
    colours = [ability["effects"][0]["color"]] + ability["effects"][0]["orColors"]
    assert colours == ["W", "U", "B", "R", "G"] and "C" not in colours          # 105.1, 106.1b; one order (C5)
    assert _pid(text) in (mana_timing.ANY_COLOR_ID, None) or patterns.batch2.read(text, DSL) is None


def test_any_color_is_supported_on_a_creature_and_an_artifact():
    assert _supported("Flying\n{T}: Add one mana of any color.", "Creature — Bird")
    assert _supported("{1}, {T}: Add one mana of any color.")


def test_the_commander_identity_wording_keeps_its_own_pattern():
    """"... in your commander's color identity" is `addManaIdentity` (unchanged); P076 never claims it."""
    ability = _read("{T}: Add one mana of any color in your commander's color identity.")
    assert ability["effects"][0]["node"] == "addManaIdentity"


# ------------------------------------------------------------------------------------------------- P077
@pytest.mark.parametrize("colour", ["W", "U", "B", "R", "G", "C"])
def test_two_of_one_symbol_is_one_effect_with_amount_two(colour):
    assert _read(f"{{T}}: Add {{{colour}}}{{{colour}}}.") == {
        "kind": "activated", "costs": TAP, "effects": [{"node": "addMana", "color": colour, "amount": 2, "target": YOU}]}


@pytest.mark.parametrize("text,costs", [
    ("{T}: Add {R}{G}.", TAP),
    ("{T}, Sacrifice this artifact: Add {W}{U}.", [{"cost": "tap"}, {"cost": "sacrifice", "selector": {"self": True}}]),
])
def test_two_different_symbols_are_two_effects(text, costs):
    first, second = re.findall(r"\{([WUBRG])\}", text.split(": Add ")[1])
    assert _read(text) == {"kind": "activated", "costs": costs,
                           "effects": [{"node": "addMana", "color": first, "target": YOU},
                                       {"node": "addMana", "color": second, "target": YOU}]}


@pytest.mark.parametrize("text,pid", [
    ("{T}: Add {C}{C}.", "P040_sol_ring_two_colorless"),
    ("{1}, {T}: Add {B}{R}.", "P045_mana_pair"),
])
def test_the_older_mana_patterns_keep_their_sentences(text, pid):
    """P077 is a fallback: Sol Ring and the Signets stay with P040 / P045, byte for byte."""
    assert _pid(text) == pid
    frag = patterns.build_from_match(pid, re.match(next(p["regex"] for p in patterns.PATTERNS if p["id"] == pid), text),
                                     text, DSL)
    assert _read(text) == frag["ability"]


@pytest.mark.parametrize("text", ["{T}: Add {R}{R}{R}.", "{T}: Add {W}{U}{B}.", "{T}: Add {C}{C}{C}{C}."])
def test_three_or_more_symbols_are_refused_by_name(text):
    """By this reader. One colour, however often, is then read by `joined_parts.py`; three colours stay refused."""
    abilities, _, _, residue, missing = patterns._parse_text(text, DSL)
    assert not abilities and residue == [text] and [m["construct"] for m in missing] == ["mana_symbols"]
    symbols = re.findall(r"[WUBRGC](?=})", text.split("Add")[1])
    if len(set(symbols)) == 1:
        (got,) = _out(text)[0]
        assert [(e["color"], e["amount"]) for e in got["effects"]] == [(symbols[0], len(symbols))]
    else:
        assert _out(text) == ([], [text], ["mana_symbols"])


# ------------------------------------------------------------------------------------------------- gates (C3)
def _build(builder, regex, text, man):
    return builder(re.match(regex, text, re.IGNORECASE), man, DSL, parse_activation_costs)


@pytest.mark.parametrize("ablate,builder,regex,text,name", [
    (lambda m: m["v06"]["effects"]["addMana"]["slots"].pop("orColors"),
     mana_timing.build_any_color, mana_timing.ANY_COLOR_REGEX, "{T}: Add one mana of any color.", "mana_any_color"),
    (lambda m: m["v06"]["effects"]["addMana"]["slots"]["orColors"]["values"].remove("G"),
     mana_timing.build_any_color, mana_timing.ANY_COLOR_REGEX, "{T}: Add one mana of any color.", "mana_any_color"),
    (lambda m: m["v06"]["activatedTargets"].update(addMana=[]),
     mana_timing.build_any_color, mana_timing.ANY_COLOR_REGEX, "{T}: Add one mana of any color.", "mana_any_color"),
    (lambda m: m["v06"]["effects"]["addMana"]["slots"]["amount"].update(since="0.53"),
     mana_timing.build_symbols, mana_timing.SYMBOLS_REGEX, "{T}: Add {R}{R}.", "mana_symbols"),
    (lambda m: m["v06"]["abilityKinds"]["activated"].update(implementedEffectsMax=1),
     mana_timing.build_symbols, mana_timing.SYMBOLS_REGEX, "{T}: Add {R}{G}.", "mana_symbols"),
    (lambda m: m["v06"]["abilityKinds"]["activated"]["effectsImplemented"].remove("addMana"),
     mana_timing.build_symbols, mana_timing.SYMBOLS_REGEX, "{T}: Add {R}{G}.", "mana_symbols"),
])
def test_ablation_each_mana_gate_is_named(ablate, builder, regex, text, name):
    m = copy.deepcopy(MANIFEST)
    ablate(m)
    built = _build(builder, regex, text, m)
    assert isinstance(built, Refused) and built.construct == name
    assert not isinstance(_build(builder, regex, text, MANIFEST), Refused)


# ------------------------------------------------------------------------------------------------- P075, a|an
@pytest.mark.parametrize("text,selector", [
    ("This land enters tapped unless you control a basic land.",
     {"of": "permanent", "supertypes": ["Basic"], "types": ["Land"]}),
    ("This land enters tapped unless you control a Mountain.", {"of": "permanent", "subtypes": ["Mountain"]}),
    ("~ enters tapped unless you control an Equipment.", {"of": "permanent", "subtypes": ["Equipment"]}),
    ("This land enters tapped unless you control a legendary creature.",
     {"of": "permanent", "supertypes": ["Legendary"], "types": ["Creature"]}),
])
def test_enters_tapped_unless_you_control_a_noun_is_at_least_one(text, selector):
    assert _pid(text) == batch2.ENTERS_UNLESS_ID
    assert _read(text) == {"kind": "replacement", "replaces": {"event": "entersBattlefield", "scope": "self"},
                           "instead": {"node": "enterTapped"}, "duration": "indefinite",
                           "unless": {"condition": "controls", "selector": selector, "atLeast": 1}}


def test_a_noun_the_unless_table_cannot_say_is_refused_by_name():
    text = "This land enters tapped unless you control a creature token."       # `token` is not an unless field
    assert _out(text)[2] == ["entry_unless"]


def test_ablation_the_singular_unless_gate_is_named():
    m = copy.deepcopy(MANIFEST)
    m["entryReplacements"]["unless"]["selectorFields"].remove("supertypes")
    text = "This land enters tapped unless you control a basic land."
    built = batch2.build_enters_unless(re.match(batch2.ENTERS_UNLESS_REGEX, text, re.IGNORECASE), m, DSL)
    assert isinstance(built, Refused) and built.construct == "entry_unless"


@pytest.mark.parametrize("text", [
    "This land enters tapped unless you control a battle.",      # not a card type in the manifest
    "This land enters tapped unless you control a Mount or Vehicle.",
])
def test_an_unread_noun_stays_residue(text):
    abilities, residue, missing = _out(text)
    assert not abilities and residue == [text] and not missing


def test_the_checkland_keeps_its_own_pattern():
    assert _pid("This land enters tapped unless you control a Mountain or a Forest.") == "P031_checkland"


# ------------------------------------------------------------------------------------------------- restrictions
@pytest.mark.parametrize("sentence,fields", [
    ("Activate only as a sorcery.", {"timing": "sorcery"}),
    ("Activate only once each turn.", {"limit": "oncePerTurn"}),
    ("Activate only as a sorcery and only once each turn.", {"timing": "sorcery", "limit": "oncePerTurn"}),
])
def test_a_restriction_joins_the_activated_ability_on_its_line(sentence, fields):
    assert _read(f"{{1}}, {{T}}: Draw a card. {sentence}") == {
        "kind": "activated", "costs": [{"cost": "mana", "amount": "{1}"}, {"cost": "tap"}], "effects": [DRAW], **fields}


def test_a_restriction_on_a_mana_ability_and_after_a_second_effect():
    assert _read("{T}: Add one mana of any color. Activate only once each turn.")["limit"] == "oncePerTurn"
    ability = _read("{1}, {T}: Draw a card. You gain 2 life. Activate only as a sorcery.")
    assert ability["timing"] == "sorcery" and [e["node"] for e in ability["effects"]] == ["draw", "gainLife"]


def test_a_restriction_whose_host_is_residue_stays_residue_with_it():
    host = "{4}{R}, {T}: Frobnicate the Dwarf."
    abilities, residue, _missing = _out(f"{host} Activate only as a sorcery.")
    assert not abilities and residue == [host, "Activate only as a sorcery."]


@pytest.mark.parametrize("text,dsl", [
    ("Activate only as a sorcery.", DSL),                                # no activated ability on its line
    ("{1}, {T}: Draw a card. Activate only if you control five or more lands.", "0.26"),   # read from 0.27 (batch 3)
    ("{1}, {T}: Draw a card. Activate only during your turn.", DSL),
    ("{1}, {T}: Draw a card. Activate only as an instant.", DSL),
])
def test_any_other_restriction_stays_residue(text, dsl):
    _abilities, residue, _missing = _out(text, dsl)
    assert residue and residue[-1] == re.split(r"(?<=\.) ", text)[-1]


def test_sorcery_timing_from_the_hand_is_refused_by_name():
    """`sorceryTimingNotFromHand` (v06.constraints): an ability activated from the hand cannot also be sorcery-timed."""
    abilities, residue, missing = _out("{2}, Discard this card: Draw a card. Activate only as a sorcery.")
    assert residue == ["Activate only as a sorcery."] and missing == ["activation_restriction"]


@pytest.mark.parametrize("ablate", [
    lambda m: m["v06"]["abilityKinds"]["activated"]["fields"]["timing"]["implemented"].remove("sorcery"),
    lambda m: m["v06"]["abilityKinds"]["activated"]["fields"].pop("timing"),
])
def test_ablation_the_restriction_gate_is_named(ablate):
    m = copy.deepcopy(MANIFEST)
    ablate(m)
    host = {"kind": "activated", "costs": TAP, "effects": [DRAW]}
    built = mana_timing.restriction_refusal(host, {"timing": "sorcery"}, m, DSL)
    assert isinstance(built, Refused) and built.construct == "activation_restriction"
    assert mana_timing.restriction_refusal(host, {"timing": "sorcery"}, MANIFEST, DSL) is None
    assert mana_timing.restriction_refusal({**host, "timing": "sorcery"}, {"timing": "sorcery"}, MANIFEST, DSL)


# ------------------------------------------------------------------------------------------------- C4: what follows a mana line
@pytest.mark.parametrize("name,text,type_line,restriction,dsl", [
    ("Haven of the Spirit Dragon",
     "{T}: Add {C}.\n{T}: Add one mana of any color. Spend this mana only to cast a Dragon creature spell.\n"
     "{2}, {T}, Sacrifice this land: Return target Dragon creature card or Ugin planeswalker card from your graveyard to"
     " your hand.", "Land", "Spend this mana only to cast a Dragon creature spell.", "0.26"),   # spendOnly from 0.27
    ("Fíli and Kíli, Joyous",
     "Haste\n{T}: Add {R}{R}. Spend this mana only to cast Dwarf, Equipment, and Saga spells.",
     "Legendary Creature — Dwarf Bard", "Spend this mana only to cast Dwarf, Equipment, and Saga spells.", "0.26"),
    ("Unread rider probe", "{T}: Add {R}{R}. If any of that mana is spent on an artifact spell, it gains haste until"
     " end of turn.", "Land", "If any of that mana is spent on an artifact spell, it gains haste until end of turn.", DSL),
])
def test_a_mana_line_is_never_read_without_what_follows_it(name, text, type_line, restriction, dsl):
    _abilities, residue, _missing = _out(text, dsl)
    assert restriction in residue
    card, card_residue = compile_card(_scry(text, type_line, name=name), dsl, MANIFEST)
    assert card is None and restriction in card_residue


# ------------------------------------------------------------------------------------------------- triage, I13
def test_the_wandering_emperors_life_line_is_no_longer_a_blocker():
    triage = json.loads((ROOT / "data" / "blocker_triage.json").read_text(encoding="utf-8"))
    # loyalty abilities compile, so the planeswalker label is gone with the card's last missing line
    assert "you gain N life." not in triage["phrases"]
    status = (ROOT / "output" / "v06" / "card-status.tsv").read_text(encoding="utf-8")
    assert "\nThe Wandering Emperor\tfully-supported\t" in status
    # the same line on an activated ability compiles
    assert [e["node"] for e in _read("{1}, {T}: Draw a card. You gain 2 life.")["effects"]] == ["draw", "gainLife"]


@pytest.mark.parametrize("text", [
    "{T}: Add one mana of any color.",
    "{T}: Add {R}{R}.",
    "{T}: Add {R}{G}.",
    "This land enters tapped unless you control a Mountain.",
    "{1}, {T}: Draw a card. Activate only as a sorcery.",
])
def test_an_older_stamp_keeps_its_verdict(text):
    _abilities, residue, _missing = _out(text, "0.25")
    assert residue
    assert mana_timing.read(text, "0.25", parse_activation_costs) is None


# ------------------------------------------------------------------------------------------------- the engine checker
@pytest.mark.parametrize("text,type_line", [
    ("{T}: Add one mana of any color.", "Artifact"),
    ("{T}: Add {R}{R}.", "Artifact"),
    ("{T}: Add {R}{G}.", "Land"),
    ("This land enters tapped unless you control a Mountain.\n{T}: Add {R}.", "Land"),
    ("{1}, {T}: Draw a card. Activate only as a sorcery.", "Artifact"),
    ("{1}, {T}: Draw a card. Activate only once each turn.", "Artifact"),
])
def test_the_engine_checker_accepts_each_shape(text, type_line):
    assert _supported(text, type_line)
    require_checker_or_skip()
    rec = judge_card("Side Probe", _scry(text, type_line), ORACLE, SCHEMA, DSL, True, MANIFEST)
    assert rec["fullySupported"], rec
