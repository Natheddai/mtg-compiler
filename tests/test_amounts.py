"""Computed amounts (ruling COMPILER-2026-11-29-4e19593 item 2; engine 0.3.25, DSL v0.18): P054 / P055 / P056,
the amount phrases of `mtg_compiler/amounts.py`, the pronoun / short-name rule of `substitute_tilde`, the 0.3.25
port in the compiler's own ManifestOracle, and the widened ability-word strip of P053 (item 3).

Every form is checked three ways: the exact DSL it emits, the compiler's schema-first oracle verdict, and (for the
two owners the engine's checker evaluates) the real engine checker. The ablation of each pattern is its own test: the
same sentence with the manifest entry that gates it removed must stop compiling (C3), never be guessed (C4).
"""

import copy
import gzip
import json
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

from mtg_compiler import amounts, patterns  # noqa: E402
from mtg_compiler.normalize import substitute_tilde  # noqa: E402
from mtg_compiler.oracle_v06 import ManifestOracle  # noqa: E402
from mtg_compiler.version import ENGINE_VERSION  # noqa: E402
from deck_report import compile_card, judge_card  # noqa: E402
from conftest import require_checker_or_skip  # noqa: E402

MANIFEST = json.loads((ROOT / f"capabilities-{ENGINE_VERSION}.json").read_text(encoding="utf-8"))
SCHEMA = json.loads((ROOT / "schema" / "card-dsl.v0.49.json").read_text(encoding="utf-8"))
DSL = MANIFEST["dsl"]
ORACLE = ManifestOracle(MANIFEST)

YOU_CREATURES = {"of": "permanent", "controller": "you", "types": ["Creature"]}
DWARVES = {"of": "permanent", "controller": "you", "subtypes": ["Dwarf"]}
OPPONENT = {"controller": "opponent", "mode": "each", "of": "player"}
YOU = {"controller": "you", "of": "player"}


def scry(text, type_line="Instant", name="Probe"):
    return {"oracle_id": "amt-" + name.lower().replace(" ", "-"), "name": name, "mana_cost": "{2}{R}",
            "type_line": type_line, "oracle_text": text, "color_identity": ["R"], "layout": "normal", "set": "tst",
            "set_type": "expansion", "games": ["paper"], "power": "2", "toughness": "2",
            "legalities": {"commander": "legal"}}


def compiled(text, type_line="Instant", dsl=DSL, manifest=MANIFEST):
    return compile_card(scry(text, type_line), dsl, manifest)


def effect_of(card):
    if "spell" in card:
        return card["spell"]["effects"][0]
    return card["abilities"][0]["effects"][0]


def judged(text, type_line, checker=False):
    return judge_card("Probe", scry(text, type_line), ORACLE, SCHEMA, DSL, checker, MANIFEST)


# ----------------------------------------------------------------------------- forms: (text, type, node, slot, amount)
COUNT = {"kind": "count", "of": YOU_CREATURES}
FORMS = [
    # P054, a spell
    ("~ deals damage equal to the number of creatures you control to any target.", "Instant", "damage", "amount",
     COUNT),
    ("~ deals damage to any target equal to the number of creatures you control.", "Instant", "damage", "amount",
     COUNT),
    ("~ deals X damage to any target, where X is the number of creatures you control.", "Instant", "damage",
     "amount", COUNT),
    ("~ deals 2 damage to any target for each creature you control.", "Instant", "damage", "amount",
     {**COUNT, "times": 2}),
    ("~ deals damage equal to the number of Dwarves you control to each opponent.", "Sorcery", "damage", "amount",
     {"kind": "count", "of": DWARVES}),
    ("You gain life equal to the number of creatures you control.", "Sorcery", "gainLife", "amount", COUNT),
    ("You gain 2 life for each creature you control.", "Sorcery", "gainLife", "amount", {**COUNT, "times": 2}),
    ("You gain X life, where X is the greatest power among creatures you control.", "Sorcery", "gainLife",
     "amount", {"kind": "greatest", "stat": "power", "of": YOU_CREATURES}),
    ("Each opponent loses life equal to the total toughness of creatures you control.", "Sorcery", "loseLife",
     "amount", {"kind": "total", "stat": "toughness", "of": YOU_CREATURES}),
    ("You lose 1 life for each creature you control.", "Sorcery", "loseLife", "amount", COUNT),
    ("Draw cards equal to the greatest power among creatures you control.", "Sorcery", "draw", "count",
     {"kind": "greatest", "stat": "power", "of": YOU_CREATURES}),
    ("Draw X cards, where X is the greatest mana value among permanents you control.", "Sorcery", "draw", "count",
     {"kind": "greatest", "stat": "manaValue", "of": {"of": "permanent", "controller": "you"}}),
    ("Draw a card for each creature you control.", "Sorcery", "draw", "count", COUNT),
    ("Draw two cards for each Dwarf you control.", "Sorcery", "draw", "count", {"kind": "count", "of": DWARVES,
                                                                                "times": 2}),
]
SPELL_FORMS = [f for f in FORMS if f[1] in ("Instant", "Sorcery")]


@pytest.mark.parametrize("text,type_line,node,slot,amount", FORMS, ids=lambda x: x if isinstance(x, str) and len(x) < 20 else None)
def test_p054_spell_forms_compile_and_the_oracle_supports_them(text, type_line, node, slot, amount):
    card, residue = compiled(text, type_line)
    assert residue == [] and card is not None
    e = effect_of(card)
    assert e["node"] == node and e[slot] == amount
    assert judged(text, type_line)["compilerVerdict"] == "supported"


def test_p054_the_card_is_stamped_at_the_manifest_dsl():
    card, _ = compiled("You gain life equal to the number of creatures you control.", "Sorcery")
    assert DSL == "0.49" and card["spell"]["effects"][0]["amount"]["kind"] == "count"


TRIGGER_FORMS = [
    ("Whenever ~ attacks, ~ deals damage equal to the number of Dwarves you control to each opponent.", "attacks",
     {"node": "damage", "target": OPPONENT, "amount": {"kind": "count", "of": DWARVES}}),
    ("When ~ enters the battlefield, you gain 2 life for each creature you control.", "entersBattlefield",
     {"node": "gainLife", "target": YOU, "amount": {**COUNT, "times": 2}}),
    ("When ~ enters, draw cards equal to the greatest power among creatures you control.", "entersBattlefield",
     {"node": "draw", "target": YOU, "count": {"kind": "greatest", "stat": "power", "of": YOU_CREATURES}}),
    ("When ~ dies, each opponent loses life equal to the number of creatures you control.", "dies",
     {"node": "loseLife", "target": OPPONENT, "amount": COUNT}),
    ("When ~ leaves the battlefield, ~ deals damage equal to its power to each opponent.", "leavesBattlefield",
     {"node": "damage", "target": OPPONENT, "amount": {"kind": "statOf", "stat": "power", "of": "source"}}),
]


@pytest.mark.parametrize("text,event,effect", TRIGGER_FORMS, ids=[t[1] for t in TRIGGER_FORMS])
def test_p055_triggered_forms(text, event, effect):
    card, residue = compiled(text, "Creature — Dwarf")
    assert residue == [] and card is not None
    ab = card["abilities"][0]
    assert ab["kind"] == "triggered" and ab["trigger"] == {"on": event, "source": {"self": True}}
    assert ab["effects"] == [effect]
    assert judged(text, "Creature — Dwarf")["compilerVerdict"] == "supported"


ACTIVATED_FORMS = [
    ("{2}{R}, {T}: ~ deals damage equal to its power to each opponent.", "{2}{R}",
     {"node": "damage", "target": OPPONENT, "amount": {"kind": "statOf", "stat": "power", "of": "source"}}),
    ("{3}: You gain life equal to the total power of creatures you control.", "{3}",
     {"node": "gainLife", "target": YOU, "amount": {"kind": "total", "stat": "power", "of": YOU_CREATURES}}),
    ("{1}, {T}: Draw a card for each Dwarf you control.", "{1}",
     {"node": "draw", "target": YOU, "count": {"kind": "count", "of": DWARVES}}),
]


@pytest.mark.parametrize("text,mana,effect", ACTIVATED_FORMS, ids=[a[1] for a in ACTIVATED_FORMS])
def test_p056_activated_forms(text, mana, effect):
    card, residue = compiled(text, "Creature — Dwarf")
    assert residue == [] and card is not None
    ab = card["abilities"][0]
    assert ab["kind"] == "activated" and ab["costs"][0] == {"cost": "mana", "amount": mana}
    assert ab["effects"] == [effect]
    assert judged(text, "Creature — Dwarf")["compilerVerdict"] == "supported"


# --------------------------------------------------------------------- the real engine checker (triggered, activated)
@pytest.mark.parametrize("text", [t[0] for t in TRIGGER_FORMS] + [a[0] for a in ACTIVATED_FORMS])
def test_the_engine_checker_passes_triggered_and_activated_amounts(text):
    require_checker_or_skip()
    rec = judged(text, "Creature — Dwarf", checker=True)
    assert rec["checkerVerdict"] == "pass", rec["checkerReport"]
    assert rec["fullySupported"] is True


def test_the_engine_checker_passes_a_computed_amount_in_a_spell():
    """0.3.27 fixed the checker's spell smoke stage (it failed every computed spell amount at 0.3.26 and earlier).
    This test pinned the failure; it now pins the fix, so a regression shows here."""
    require_checker_or_skip()
    rec = judged("~ deals damage equal to the number of creatures you control to any target.", "Instant", True)
    assert rec["compilerVerdict"] == "supported" and rec["checkerVerdict"] == "pass", rec["checkerReport"]
    assert rec["fullySupported"] is True


# ------------------------------------------------------------------------------------------------- Dáin, end to end
def _dain():
    for line in gzip.open(ROOT / "data" / "oracle" / "oracle-cards-20261127.jsonl.gz", "rt", encoding="utf-8"):
        row = json.loads(line)
        if row["name"] == "Dáin of the Ancient Halls":
            return row
    raise AssertionError("Dáin of the Ancient Halls is not in the vendored oracle data")


def test_dain_of_the_ancient_halls_compiles_to_its_attack_trigger():
    card, residue = compile_card(_dain(), DSL, MANIFEST)
    assert residue == [] and card is not None
    trigger = [a for a in card["abilities"] if a.get("kind") == "triggered"]
    assert len(trigger) == 1 and trigger[0]["trigger"] == {"on": "attacks", "source": {"self": True}}
    assert trigger[0]["effects"] == [{"node": "damage", "target": OPPONENT,
                                      "amount": {"kind": "count", "of": DWARVES}}]


def test_dain_of_the_ancient_halls_is_fully_supported_by_the_engine_checker():
    require_checker_or_skip()
    rec = judge_card("Dáin of the Ancient Halls", _dain(), ORACLE, SCHEMA, DSL, True, MANIFEST)
    assert rec["residue"] == [] and rec["fullySupported"] is True, rec


# ----------------------------------------------------------------------------- pronoun and short-name self-reference
@pytest.mark.parametrize("text,name,legendary,expected", [
    # the pronoun right after a trigger about the card itself
    ("Whenever ~ attacks, he deals 2 damage to each opponent.", "Dwalin, Dwarf", True,
     "Whenever ~ attacks, ~ deals 2 damage to each opponent."),
    ("When ~ enters the battlefield, it deals 2 damage to each opponent.", "Fire Elemental", False,
     "When ~ enters the battlefield, ~ deals 2 damage to each opponent."),
    ("Whenever ~ dies, she gains 1 life.", "Foo", False, "Whenever ~ dies, ~ gains 1 life."),
    # the short name of a legendary name with no comma
    ("Whenever Dáin attacks, he deals 1 damage to each opponent.", "Dáin of the Ancient Halls", True,
     "Whenever ~ attacks, ~ deals 1 damage to each opponent."),
    ("Whenever Gandalf attacks, draw a card.", "Gandalf the Grey", True, "Whenever ~ attacks, draw a card."),
    # CR 201.5c: the first name of a two-word legendary name, only as the subject of a trigger about the card
    ("Whenever Dáin attacks, draw a card.", "Dáin Ironfoot", True, "Whenever ~ attacks, draw a card."),
])
def test_self_reference_rule(text, name, legendary, expected):
    assert substitute_tilde(text, name, legendary) == expected


@pytest.mark.parametrize("text,name,legendary,expected", [
    # not a pronoun right after a trigger about the card: an object, or a different subject
    ("When ~ dies, return it to the battlefield.", "Foo", False, "When ~ dies, return it to the battlefield."),
    ("Whenever another creature dies, it deals 1 damage to you.", "Foo", False,
     "Whenever another creature dies, it deals 1 damage to you."),
    ("Whenever ~ deals damage to a creature, it gains haste.", "Foo", False,    # the trigger names another object
     "Whenever ~ deals damage to a creature, it gains haste."),
    # the short name is not read for a non-legendary card, inside quotes, or before a capitalised word
    ("Whenever Dáin attacks, draw a card.", "Dáin of the Ancient Halls", False, "Whenever Dáin attacks, draw a card."),
    ('Create a token with "Whenever Dáin attacks, draw a card."', "Dáin of the Ancient Halls", True,
     'Create a token with "Whenever Dáin attacks, draw a card."'),
    ("Whenever Dáin Ironfoot attacks, draw a card.", "Dáin of the Ancient Halls", True,
     "Whenever Dáin Ironfoot attacks, draw a card."),
    # a name with no comma that is not "<Word> of|the ...": outside such a trigger the short form is not guessed
    ("Dáin gets +1/+0.", "Dáin Ironfoot", True, "Dáin gets +1/+0."),
    ("Whenever another Dáin attacks, draw a card.", "Dáin Ironfoot", True, "Whenever another Dáin attacks, draw a card."),
    ("Whenever Dáin attacks, draw a card.", "Dáin Ironfoot", False, "Whenever Dáin attacks, draw a card."),
    ("Whenever Dáin attacks, draw a card.", "Old Dáin Ironfoot", True, "Whenever Dáin attacks, draw a card."),
])
def test_self_reference_rule_leaves_these_alone(text, name, legendary, expected):
    assert substitute_tilde(text, name, legendary) == expected


# --------------------------------------------------------------------------------- named refusals, unread words
def _missing(text, type_line="Instant", manifest=MANIFEST):
    from mtg_compiler.patterns import parse_text
    _a, _s, _m, residue, missing = parse_text(text.replace("Probe", "~"), manifest["dsl"])
    return residue, missing


@pytest.mark.parametrize("text,why", [
    ("~ deals damage equal to the number of creatures to any target.", "no controller"),
    ("You gain life equal to the number of historic permanents you control.", "historic"),
    ("You gain life equal to that creature's toughness.", "targeted effect"),
    ("~ deals damage equal to the number of creatures you control to each creature.", "triple"),
])
def test_a_sentence_read_in_full_is_refused_by_name(text, why):
    residue, missing = _missing(text)
    assert residue == [text] and [m["construct"] for m in missing] == [amounts.CONSTRUCT]
    assert why in missing[0]["proposedNodeShape"]["note"]


@pytest.mark.parametrize("text", [
    "You gain life equal to the number of creature cards in your graveyard.",    # a zone the count cannot name
    "You gain life equal to the number of opponents you have.",
    "~ deals damage equal to the number of artifacts you control and lands you control to each opponent.",
    "Draw cards equal to the greatest power among creatures you control, then discard a card.",
    "You gain life equal to the number of creatures you control. You may cast a spell.",
])
def test_an_unread_word_leaves_residue_and_names_nothing(text):
    card, residue = compiled(text, "Sorcery")
    assert card is None and residue


def test_a_bare_x_with_no_where_clause_stays_a_variable_x_blocker():
    residue, missing = _missing("~ deals X damage to any target.")
    assert [m["construct"] for m in missing] == ["variable_x"]
    residue, missing = _missing("Draw X cards, where X is the number of cards in your hand.")
    assert [m["construct"] for m in missing] == ["variable_x"]


def test_the_where_x_form_is_read_from_dsl_018_and_blocked_before_it():
    text = "You gain X life, where X is the number of creatures you control."
    assert [m["construct"] for m in _missing(text)[1]] == []
    from mtg_compiler.patterns import match_missing
    assert match_missing(text, "0.17")["construct"] == "variable_x"
    assert match_missing(text, "0.18") is None


def test_its_is_the_source_only_as_the_subject_of_a_damage_clause():
    """"its" names the sacrificed creature in "Sacrifice a creature: You gain life equal to its toughness", so it is
    read as the source's stat only where the effect's own subject is the card ("~ deals damage equal to its power")."""
    for text in ("{T}, Sacrifice another creature: You gain life equal to its toughness.",
                 "{T}: Draw cards equal to its power."):
        card, residue = compiled(text, "Creature — Dwarf")
        assert card is None and residue == [text]
    card, residue = compiled("{T}: You gain life equal to ~'s toughness.", "Creature — Dwarf")
    assert residue == [] and card["abilities"][0]["effects"][0]["amount"] == {"kind": "statOf", "stat": "toughness",
                                                                              "of": "source"}


def test_a_spell_has_no_power_to_read():
    residue, missing = _missing("~ deals damage equal to its power to any target.")
    assert residue and [m["construct"] for m in missing] == [amounts.CONSTRUCT]
    assert "no power or toughness" in missing[0]["proposedNodeShape"]["note"]


def test_pronoun_its_power_after_another_creature_trigger_is_read_only_from_dsl_030():
    """`its` after "Whenever a creature you control enters, it deals damage equal to its power": the object is the
    trigger's. `statOf triggerObject` is implemented from 0.30 (engine 0.3.46): read there (batch 5, P100), residue
    before it."""
    text = "Whenever a creature you control enters, it deals damage equal to its power to any target."
    card, residue = compiled(text, "Enchantment")
    assert card is not None and not residue
    assert card["abilities"][0]["effects"][0]["amount"] == {"kind": "statOf", "stat": "power", "of": "triggerObject"}
    card, residue = compiled(text, "Enchantment", dsl="0.29")
    assert card is None and residue


def test_patterns_below_dsl_018_do_not_match():
    for pid in ("P054_amount_spell", "P055_amount_triggered", "P056_amount_activated"):
        pat = next(p for p in patterns.PATTERNS if p["id"] == pid)
        assert pat["since"] == "0.18"
    card, residue = compiled("You gain life equal to the number of creatures you control.", "Sorcery", dsl="0.17")
    assert card is None and residue


# --------------------------------------------------------------- ablations: the manifest entry that gates each form
# The builder takes the manifest as an argument (as the cost-modifier and watcher builders do), so each ablation is the
# same clause built against a copy of the pinned manifest with one entry removed.
def _builds(body, owner, manifest):
    built = amounts.build_effect(body, owner, manifest, DSL)
    return built is not None and not isinstance(built, amounts.Refused)


def _ablated(mutate):
    m = copy.deepcopy(MANIFEST)
    mutate(m)
    return m


COUNT_BODY = "you gain life equal to the number of creatures you control"
GREATEST_BODY = "draw cards equal to the greatest power among creatures you control"
TOTAL_BODY = "each opponent loses life equal to the total power of creatures you control"
STATOF_BODY = "~ deals damage equal to its power to each opponent"


@pytest.mark.parametrize("body,owner,kind", [
    (COUNT_BODY, "spell", "count"), (GREATEST_BODY, "spell", "greatest"), (TOTAL_BODY, "spell", "total"),
    (STATOF_BODY, "activated", "statOf")])
def test_ablation_the_amount_kind_gates_its_phrase(body, owner, kind):
    assert _builds(body, owner, MANIFEST)
    assert not _builds(body, owner, _ablated(lambda m: m["v06"]["amount"]["kinds"].pop(kind)))
    # a kind not yet supported at this DSL is refused by name, not emitted
    assert not _builds(body, owner, _ablated(lambda m: m["v06"]["amount"]["kinds"][kind].update(supportedSince="0.50")))
    assert not _builds(body, owner, _ablated(
        lambda m: m["v06"]["amount"]["kinds"][kind].update(implementedPositions=[])))


@pytest.mark.parametrize("body,node", [
    (COUNT_BODY, "gainLife"), (GREATEST_BODY, "draw"), (TOTAL_BODY, "loseLife"),
    ("~ deals damage equal to the number of creatures you control to each opponent", "damage")])
def test_ablation_the_computed_slot_gates_its_effect(body, node):
    assert _builds(body, "spell", MANIFEST)
    assert not _builds(body, "spell", _ablated(lambda m: m["v06"]["amount"]["computedSlots"].pop(node)))


@pytest.mark.parametrize("owner", ["spell", "triggered", "activated"])
def test_ablation_the_computed_owner_gates_its_pattern(owner):
    assert _builds(COUNT_BODY, owner, MANIFEST)
    assert not _builds(COUNT_BODY, owner, _ablated(lambda m: m["v06"]["amount"]["computedOwners"].remove(owner)))


def test_ablation_the_count_fields_gate_the_permanent_words():
    body = "you gain life equal to the number of attacking creatures you control"
    assert _builds(body, "spell", MANIFEST)
    assert not _builds(body, "spell", _ablated(
        lambda m: m["v06"]["amount"]["kinds"]["count"]["countFields"].remove("attacking")))
    assert not _builds(body, "spell", _ablated(lambda m: m["v06"]["amount"]["kinds"]["count"].update(countOf="card")))


def test_ablation_the_trigger_and_activated_target_words_gate_the_player_word():
    body = "~ deals damage equal to the number of creatures you control to each opponent"
    assert _builds(body, "triggered", MANIFEST)
    assert not _builds(body, "triggered", _ablated(lambda m: m["triggerShapes"]["damage"].remove("eachOpponent")))
    assert _builds(body, "activated", MANIFEST)
    assert not _builds(body, "activated", _ablated(
        lambda m: m["v06"]["activatedTargets"]["damage"].remove("eachOpponent")))


def test_ablation_the_spell_triples_gate_the_spell_target():
    body = "~ deals damage equal to the number of creatures you control to any target"
    assert _builds(body, "spell", MANIFEST)
    assert not _builds(body, "spell", _ablated(lambda m: m.update(spellTriples=[
        t for t in m["spellTriples"] if not (t["node"] == "damage" and t["target"] == "targetAny")])))


# -------------------------------------------------- the 0.3.25 port in the compiler's own ManifestOracle (C# reference)
def _card_with(effect, ability_kind="spell", types=("Sorcery",)):
    base = {"id": "p", "oracleId": "o-p", "name": "P", "types": list(types)}
    if ability_kind == "spell":
        return {**base, "spell": {"targets": "none", "effects": [effect]}}
    return {**base, "types": ["Creature"], "power": 1, "toughness": 1,
            "abilities": [{"kind": ability_kind, "effects": [effect],
                           **({"trigger": {"on": "dies", "source": {"self": True}}} if ability_kind == "triggered"
                              else {"costs": [{"cost": "tap"}]})}]}


GAIN = lambda amount: {"node": "gainLife", "target": YOU, "amount": amount}  # noqa: E731


def _verdict(card, dsl=DSL):
    return ORACLE.check(card, dsl)


def test_oracle_supports_a_count_and_greatest_and_total_at_018():
    for amount in (COUNT, {"kind": "greatest", "stat": "power", "of": YOU_CREATURES},
                   {"kind": "total", "stat": "toughness", "of": YOU_CREATURES}):
        assert _verdict(_card_with(GAIN(amount))).supported, amount


def test_oracle_an_amount_object_is_structure_before_its_slot_takes_one():
    older = _verdict(_card_with(GAIN(COUNT)), "0.17")
    assert not older.supported
    # pump power/toughness take an amount object only from 0.18 (`amountObjectSince`)
    assert MANIFEST["v06"]["effects"]["pump"]["slots"]["power"]["amountObjectSince"] == "0.18"
    pump = {"node": "pump", "target": json.loads(MANIFEST["v06"]["selector"]["shorthands"]["target"]["self"]),
            "power": COUNT, "toughness": 0, "duration": "untilEndOfTurn"}
    card = _card_with(pump, "activated")
    assert _verdict(card).supported and _verdict(card, "0.17").cause == "Structure"


def test_oracle_greatest_and_total_are_vocabulary_before_dsl_018():
    for kind in ("greatest", "total"):
        r = _verdict(_card_with(GAIN({"kind": kind, "stat": "power", "of": YOU_CREATURES})), "0.17")
        assert not r.supported and r.cause == "Vocabulary"


def test_oracle_a_count_of_another_object_or_field_is_unimplemented():
    r = _verdict(_card_with(GAIN({"kind": "count", "of": {"of": "player"}})))
    assert not r.supported and "Unimplemented" in r.causes
    r = _verdict(_card_with(GAIN({"kind": "count", "of": {"of": "permanent", "colors": ["R"]}})))
    assert not r.supported and "Unimplemented" in r.causes


def test_oracle_statof_target_needs_a_targeted_effect():
    amount = {"kind": "statOf", "stat": "power", "of": "target"}
    r = _verdict(_card_with(GAIN(amount)))
    assert not r.supported and r.cause == "Constraint"
    targeted = {"node": "damage", "target": {"mode": "target", "of": "any"}, "amount": amount}
    card = {"id": "p", "oracleId": "o-p", "name": "P", "types": ["Instant"],
            "spell": {"targets": "targetAny", "effects": [targeted]}}
    assert _verdict(card).supported


def test_oracle_statof_triggerobject_is_implemented_from_030_only():
    amount = {"kind": "statOf", "stat": "power", "of": "triggerObject"}
    card = _card_with(GAIN(amount), "triggered")           # a watcher: "it" is another object than the source
    card["abilities"][0]["trigger"] = {"on": "dies", "source": {"of": "permanent", "types": ["Creature"]}}
    r = _verdict(card)
    assert r.supported, r.cause                              # 0.3.46: `implementedSince` of the enum value
    m = copy.deepcopy(MANIFEST)
    del m["v06"]["amount"]["kinds"]["statOf"]["params"]["of"]["implementedSince"]
    r = ManifestOracle(m).check(card, DSL)
    assert not r.supported and r.cause == "Unimplemented"


def test_oracle_statof_triggerobject_needs_an_event_that_supplies_it():
    """0.3.60 (manifest `v06.eventReferences`): a spell has no event, so "it" is refused."""
    r = _verdict(_card_with(GAIN({"kind": "statOf", "stat": "power", "of": "triggerObject"})))
    assert not r.supported and r.cause == "Constraint"


def test_oracle_a_computed_amount_in_a_slot_or_owner_the_manifest_does_not_list_is_unimplemented():
    m = copy.deepcopy(MANIFEST)
    m["v06"]["amount"]["computedSlots"].pop("gainLife")
    r = ManifestOracle(m).check(_card_with(GAIN(COUNT)), DSL)
    assert not r.supported and r.cause == "Unimplemented"
    m = copy.deepcopy(MANIFEST)
    m["v06"]["amount"]["computedOwners"].remove("triggered")
    r = ManifestOracle(m).check(_card_with(GAIN(COUNT), "triggered"), DSL)
    assert not r.supported and r.cause == "Unimplemented"


def test_oracle_the_fixed_amount_is_unchanged():
    assert _verdict(_card_with(GAIN(3))).supported
    assert _verdict(_card_with(GAIN({"kind": "fixed", "n": 3}))).supported


# ------------------------------------------------------------------------- item 3: ability words of any capitalisation
def test_an_ability_word_of_two_capitalised_words_is_stripped_when_the_rest_is_read():
    text = ("Unearthly Power — Instant and sorcery spells you cast cost {1} less to cast for each creature token "
            "you control.")
    card, residue = compiled(text, "Creature — Human")
    assert residue == [] and card["abilities"][0]["kind"] == "costModifier"
    assert card["abilities"][0]["amount"]["per"]["token"] is True


def test_an_ability_word_in_front_of_a_sentence_that_is_not_read_stays_residue():
    for text in ("Unearthly Power — Instant and sorcery spells you cast cost {1} less to cast for each foo you control.",
                 "Eminence — As long as ~ is in the command zone or on the battlefield, other Kavu spells you cast"
                 " cost {1} less to cast."):
        card, residue = compiled(text, "Creature — Human")
        assert card is None and residue


def test_a_saga_chapter_number_is_not_an_ability_word():
    for text in ("II — Artifact spells you cast this turn cost {1} less to cast.",
                 "I Denial — Until your next turn, noncreature spells cost {2} more to cast."):
        card, residue = compiled(text, "Enchantment — Saga")
        assert card is None and residue


# ------------------------------------------------------------------------------------------------ round-trip rendering
def test_the_round_trip_renders_every_amount_kind_the_manifest_has():
    from mtg_compiler.roundtrip_v06 import render_amount
    for kind, sample in {"count": COUNT, "greatest": {"kind": "greatest", "stat": "power", "of": YOU_CREATURES},
                         "total": {"kind": "total", "stat": "power", "of": YOU_CREATURES},
                         "statOf": {"kind": "statOf", "stat": "power", "of": "source"},
                         "fixed": {"kind": "fixed", "n": 2}, "eventAmount": {"kind": "eventAmount"},
                         "keywordValue": {"kind": "keywordValue", "keyword": "bushido", "of": "affected"},
                         "diceResult": {"kind": "diceResult"}, "destroyedThisWay": {"kind": "destroyedThisWay"},
                         "opponentsWhoControl": {"kind": "opponentsWhoControl", "of": YOU_CREATURES},
                         "countersOn": {"kind": "countersOn", "counter": "charge", "of": "source"},
                         "attachedTo": {"kind": "attachedTo", "of": {"anySubtypes": ["Aura", "Equipment"]}, "to": "affected"},
                         "sharesType": {"kind": "sharesType", "of": YOU_CREATURES, "with": "affected"}}.items():
        assert render_amount(sample)
    assert "the greatest power among creature" in render_amount(
        {"kind": "greatest", "stat": "power", "of": YOU_CREATURES})
    assert render_amount({**COUNT, "times": 2}).startswith("2 times ")
    assert set(MANIFEST["v06"]["amount"]["kinds"]) == {"fixed", "x", "count", "greatest", "statOf", "total", "eventAmount", "keywordValue", "diceResult", "countersOn", "attachedTo", "sharesType", "destroyedThisWay", "opponentsWhoControl"}


def test_the_x_form_regex_only_names_the_four_effect_shapes():
    rx = re.compile(amounts.X_FORM, re.IGNORECASE)
    assert rx.search("~ deals X damage to any target, where X is the number of creatures you control.")
    assert not rx.search("Exile the top X cards of your library, where X is the number of creatures you control.")
