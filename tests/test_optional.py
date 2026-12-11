"""Ability words, "you may", "If you do" and a chosen target in a triggered attach (ruling COMPILER-2026-12-03-1b350c1
items 2, 3 and 4; engine 0.3.28 / 0.3.29, DSL v0.21 / v0.22): `mtg_compiler/optional.py`, `trigger_targets.py` and the
two readers in `patterns.parse_sentences` / `parse_text`.

Each form is checked three ways: the exact DSL it emits, the compiler's schema-first oracle verdict (and the real engine
checker where it is installed), and an ablation: the same input with the manifest entry that gates it removed must stop
by a named refusal (C3, C4), never be guessed.
"""

import copy
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

from mtg_compiler import optional, patterns, trigger_targets  # noqa: E402
from mtg_compiler.oracle_v06 import ManifestOracle  # noqa: E402
from mtg_compiler.search import Refused  # noqa: E402
from mtg_compiler.version import ENGINE_VERSION  # noqa: E402
from deck_report import compile_card, judge_card  # noqa: E402
from conftest import require_checker_or_skip  # noqa: E402

MANIFEST = json.loads((ROOT / f"capabilities-{ENGINE_VERSION}.json").read_text(encoding="utf-8"))
SCHEMA = json.loads((ROOT / "schema" / "card-dsl.v0.26.json").read_text(encoding="utf-8"))
DSL = MANIFEST["dsl"]
ORACLE = ManifestOracle(MANIFEST)
SELF = {"self": True}
YOU = {"controller": "you", "of": "player"}

FRODO = "Whenever ~ enters or attacks, you may attach target Equipment you control with mana value 2 or 3 to ~."
TOKEN = ('create a 5/4 red and green Dragon Spirit creature token with "When this token deals damage, sacrifice it."')
VRONDISS = f"Enrage — Whenever ~ is dealt damage, you may {TOKEN}"


def scry(text, type_line="Creature — Human", name="Zq"):
    return {"oracle_id": "opt-" + name.lower(), "name": name, "mana_cost": "{2}{R}", "type_line": type_line,
            "oracle_text": text, "color_identity": ["R"], "layout": "normal", "set": "tst", "set_type": "expansion",
            "games": ["paper"], "power": "2", "toughness": "2", "legalities": {"commander": "legal"}}


def compiled(text, type_line="Creature — Human", manifest=MANIFEST):
    return compile_card(scry(text, type_line), DSL, manifest)


def abilities(text, **kw):
    card, residue = compiled(text, **kw)
    assert residue == [], residue
    return card["abilities"]


def judge(text, type_line="Creature — Human"):
    return judge_card("Zq", scry(text, type_line), ORACLE, SCHEMA, DSL, False, MANIFEST)


def _ablated(mutate):
    m = copy.deepcopy(MANIFEST)
    mutate(m)
    return m


# ---------------------------------------------------------------------------------------------- the two commanders' lines
def test_frodos_attach_line_is_a_triggered_attach_with_a_chosen_target_and_optional():
    target = {"of": "permanent", "controller": "you", "subtypes": ["Equipment"], "mode": "target",
              "stats": [{"stat": "manaValue", "op": ">=", "value": 2}, {"stat": "manaValue", "op": "<=", "value": 3}]}
    assert abilities(FRODO) == [{"kind": "triggered", "trigger": {"on": "entersBattlefield", "orOn": ["attacks"],
                                                                    "source": SELF},
                                 "effects": [{"node": "attach", "attachment": target, "to": SELF, "optional": True}]}]
    assert judge(FRODO)["compilerVerdict"] == "supported"


def test_vrondiss_enrage_line_is_an_optional_token_behind_an_ability_word():
    (ab,) = abilities(VRONDISS)
    assert ab["trigger"] == {"on": "isDealtDamage", "source": SELF}
    (eff,) = ab["effects"]
    assert eff["node"] == "createToken" and eff["optional"] is True and eff["colors"] == ["R", "G"]
    assert eff["abilities"][0]["effects"] == [{"node": "sacrifice", "target": SELF}]     # the token's own trigger
    assert judge(VRONDISS)["compilerVerdict"] == "supported"


def test_the_two_lines_pass_the_real_engine_checker():
    require_checker_or_skip()
    for text in (FRODO, VRONDISS):
        rec = judge_card("Zq", scry(text), ORACLE, SCHEMA, DSL, True, MANIFEST)
        assert rec["fullySupported"], rec


# ---------------------------------------------------------------------------------------------- "you may"
@pytest.mark.parametrize("text,kind", [
    ("Whenever ~ attacks, you may draw a card.", "triggered"),
    ("At the beginning of your upkeep, you may gain 1 life.", "triggered"),
    ("{T}: You may draw a card.", "activated"),
])
def test_you_may_is_optional_on_the_one_effect_in_a_triggered_or_activated_ability(text, kind):
    card, residue = compiled(text)
    assert residue == []
    (ab,) = card["abilities"]
    assert ab["kind"] == kind and [e.get("optional") for e in ab["effects"]] == [True]
    assert judge(text)["compilerVerdict"] == "supported"


@pytest.mark.parametrize("text", [
    "You may draw a card.",                              # a spell clause: the manifest has no optional spell
    "Whenever ~ attacks, you may pay {1}. When you do, draw a card.",
    "You may cast spells as though they had flash.",
])
def test_you_may_anywhere_else_stays_unread(text):
    card, residue = compiled(text, type_line="Instant" if text.startswith("You may draw") else "Creature — Human")
    assert residue and not (card or {}).get("abilities")


def test_you_may_have_the_card_deal_damage_to_itself_is_read_from_dsl_0_26():
    """`optional.strip` turns "you may have ~ deal" into "~ deals"; batch 2 (DSL 0.26) reads "to itself" as `self`."""
    text = "Whenever ~ attacks, you may have ~ deal 1 damage to itself."
    card, residue = compiled(text, type_line="Creature — Human")
    assert residue == [] and card["abilities"][0]["effects"] == [
        {"node": "damage", "amount": 1, "target": SELF, "optional": True}]
    assert judge(text)["compilerVerdict"] == "supported"
    old, residue = compile_card(scry(text, "Creature — Human"), "0.25", MANIFEST)
    assert residue and not (old or {}).get("abilities")


def test_strip_drops_you_may_only_after_a_trigger_comma_or_a_colon():
    assert optional.strip("Whenever ~ attacks, you may draw a card.") == [
        ("Whenever ~ attacks, draw a card.", True), ("Whenever ~ attacks, you draw a card.", True)]
    assert optional.strip("{T}: You may draw a card.") == [("{T}: Draw a card.", True)]
    assert optional.strip("You may draw a card.") == []
    assert optional.strip('Whenever ~ attacks, create a token with "you may pay {1}".') == []
    assert optional.strip("Enrage — Whenever ~ attacks, draw a card.") == [("Whenever ~ attacks, draw a card.", False)]
    assert optional.strip("Boast — {1}{W}: Draw a card.") == []


def test_you_may_over_two_effects_is_refused_by_name():
    frag = {"ability": {"kind": "triggered", "trigger": {"on": "attacks", "scope": "self"},
                        "effects": [{"node": "draw", "count": 1}, {"node": "gainLife", "amount": 1}]}}
    refused = optional.make_optional(frag, MANIFEST, DSL)
    assert isinstance(refused, Refused) and refused.construct == "optional_effect"


@pytest.mark.parametrize("mutate", [
    lambda m: m["v06"]["optionalEffects"]["kinds"]["optional"].remove("triggered"),
    lambda m: m["v06"]["effects"]["draw"]["slots"].pop("optional"),
    lambda m: m["v06"]["optionalEffects"].__setitem__("since", "0.27"),
    lambda m: m["v06"].pop("optionalEffects"),
])
def test_ablation_the_manifest_entry_that_gates_optional_is_named_when_removed(mutate):
    frag = {"ability": {"kind": "triggered", "trigger": {"on": "attacks", "scope": "self"},
                        "effects": [{"node": "draw", "count": 1, "target": "you"}]}}
    assert not isinstance(optional.make_optional(frag, MANIFEST, DSL), Refused)
    refused = optional.make_optional(frag, _ablated(mutate), DSL)
    assert isinstance(refused, Refused) and refused.construct == "optional_effect", refused


def test_optional_is_not_emitted_at_the_dsl_before_it_exists():
    frag = {"ability": {"kind": "triggered", "trigger": {"on": "attacks", "scope": "self"},
                        "effects": [{"node": "draw", "count": 1, "target": "you"}]}}
    assert isinstance(optional.make_optional(frag, MANIFEST, "0.21"), Refused)


# ---------------------------------------------------------------------------------------------- "If you do"
def test_if_you_do_after_an_activated_you_may_is_if_you_did_on_every_effect_of_that_sentence():
    text = "{1}{G}: You may draw a card. If you do, draw a card."
    (ab,) = abilities(text)
    assert ab["kind"] == "activated"
    assert [(e["node"], e.get("optional"), e.get("ifYouDid")) for e in ab["effects"]] == [
        ("draw", True, None), ("draw", None, True)]
    assert judge(text)["compilerVerdict"] == "supported"


@pytest.mark.parametrize("text", [
    "{T}: Draw a card. If you do, draw a card.",                       # no earlier "you may": ifYouDid has no host
    "{T}: You may draw a card. If you don't, draw a card.",             # "If you don't" stays residue
    "{T}: You may draw a card. If you do, you frobnicate.",             # the sentence is not read: nothing is bound
    "Whenever ~ attacks, you may draw a card. If you do, draw a card.",  # no ifYouDid in triggers yet (the engine's O-31)
])
def test_if_you_do_that_cannot_be_bound_stays_residue(text):
    card, residue = compiled(text)
    assert residue and not (card or {}).get("abilities")


@pytest.mark.parametrize("mutate", [
    lambda m: m["v06"]["optionalEffects"]["kinds"]["ifYouDid"].remove("activated"),
    lambda m: m["v06"]["effects"]["draw"]["slots"].pop("ifYouDid"),
])
def test_ablation_the_manifest_entry_that_gates_if_you_did_is_named_when_removed(mutate):
    host = {"kind": "activated", "costs": [{"cost": "tap"}], "effects": [{"node": "draw", "count": 1, "optional": True}]}
    effects = [{"node": "draw", "count": 1}]
    ok = optional.if_you_do_effects(effects, host, MANIFEST, DSL)
    assert ok == [{"node": "draw", "count": 1, "ifYouDid": True}]
    refused = optional.if_you_do_effects(effects, host, _ablated(mutate), DSL)
    assert isinstance(refused, Refused) and refused.construct == "optional_effect", refused


# ---------------------------------------------------------------------------------------------- ability words
@pytest.mark.parametrize("text", [
    "Enrage — Whenever ~ is dealt damage, you gain 1 life.",
    "Landfall — Whenever ~ attacks, draw a card.",
    "Unearthly Power — Whenever ~ dies, draw a card.",
])
def test_an_ability_word_in_front_of_a_trigger_is_dropped_when_the_rest_is_read_in_full(text):
    card, residue = compiled(text)
    assert residue == [] and len(card["abilities"]) == 1 and card["abilities"][0]["kind"] == "triggered"
    assert judge(text)["compilerVerdict"] == "supported"


@pytest.mark.parametrize("text", [
    "Enrage — Whenever ~ is dealt damage, frobnicate.",                 # the rest is not read: the label is not dropped
    "Choose one — destroy target creature.",
    "II — Draw a card.",                                                 # a saga chapter is not an ability word
    "Boast — {1}{W}: Draw a card.",                                      # its restriction is reminder text, already removed
    "Sleight of Hand — {8}: Draw two cards.",                            # any label in front of an activated ability
])
def test_an_ability_word_is_never_dropped_in_front_of_a_sentence_nothing_reads(text):
    card, residue = compiled(text)
    assert residue and not (card or {}).get("abilities")


def test_a_sentence_read_without_the_label_is_read_identically_with_it():
    plain, _ = compiled("Whenever ~ is dealt damage, you gain 1 life.")
    labelled, _ = compiled("Enrage — Whenever ~ is dealt damage, you gain 1 life.")
    assert plain["abilities"] == labelled["abilities"]


# ---------------------------------------------------------------------------------------------- triggered attach
def _attach(body, manifest=MANIFEST, dsl=DSL, it_ok=True):
    return trigger_targets.build_attach(body, manifest, dsl, it_ok=it_ok)


def test_mana_value_forms_of_the_stats_field():
    stats = lambda body: _attach(body)["attachment"]["stats"]  # noqa: E731
    assert stats("attach target Equipment you control with mana value 2 to ~") == [
        {"stat": "manaValue", "op": "=", "value": 2}]
    assert stats("attach target Equipment you control with mana value 3 or less to ~") == [
        {"stat": "manaValue", "op": "<=", "value": 3}]
    assert stats("attach target Equipment you control with mana value 3 or greater to ~") == [
        {"stat": "manaValue", "op": ">=", "value": 3}]
    assert "stats" not in _attach("attach target Aura you control to ~")["attachment"]


def test_two_numbers_that_are_not_adjacent_have_no_stats_form_and_are_refused_by_name():
    refused = _attach("attach target Equipment you control with mana value 2 or 4 to ~")
    assert isinstance(refused, Refused) and refused.construct == "trigger_attach_stats"


@pytest.mark.parametrize("body", [
    "attach target Equipment to ~",                           # "you control" is not said
    "attach target Equipment you control to target creature",  # a chosen `to`
    "attach ~ to it",                                          # living weapon's form
    "attach target Frobnicator you control to ~",
])
def test_attach_clauses_the_reader_does_not_cover_are_unread(body):
    assert _attach(body) is None


def test_it_is_the_card_only_after_a_self_trigger():
    assert _attach("attach target Equipment you control to it", it_ok=False) is None
    assert _attach("attach target Equipment you control to it")["to"] == "self"


@pytest.mark.parametrize("mutate", [
    lambda m: m["v06"]["abilityKinds"]["triggered"]["effectsImplemented"].remove("attach"),
    lambda m: m["v06"]["triggerShapes"]["attach"].remove("self"),
    lambda m: m["v06"]["abilityKinds"]["triggered"]["effectsImplementedSince"].__setitem__("attach", "0.27"),
    lambda m: m["v06"]["triggerTarget"].__setitem__("implements", {}),
    lambda m: m["v06"]["triggerTarget"].__setitem__("since", "0.27"),
    lambda m: m["v06"].pop("triggerTarget"),
])
def test_ablation_the_manifest_entry_that_gates_a_triggered_attach_is_named_when_removed(mutate):
    body = "attach target Equipment you control to ~"
    assert not isinstance(_attach(body), Refused)
    refused = _attach(body, _ablated(mutate))
    assert isinstance(refused, Refused) and refused.construct == "trigger_attach", refused


def test_ablation_a_selector_field_outside_the_trigger_target_fields_is_refused():
    refused = _attach("attach target Equipment you control with mana value 2 to ~",
                      _ablated(lambda m: m["v06"]["triggerTarget"]["fields"].remove("stats")))
    assert isinstance(refused, Refused) and refused.construct == "trigger_attach_target"


def test_a_triggered_attach_is_not_emitted_at_the_dsl_before_it_exists():
    assert isinstance(_attach("attach target Equipment you control to ~", dsl="0.20"), Refused)


# ---------------------------------------------------------------------------------------------- one pattern fits all
def test_the_readers_add_no_pattern():
    assert not any("optional" in p["id"] or "ability_word" in p["id"] for p in patterns.PATTERNS)


def test_a_wrong_effect_node_is_never_marked_optional_by_the_stripping_alone():
    # "you may" is read only through a built ability: a sentence no pattern reads without it is still residue.
    card, residue = compiled("Whenever ~ attacks, you may frobnicate.")
    assert residue


# ---------------------------------------------------------------------------------------------- the round-trip says it
def test_the_round_trip_text_keeps_you_may_and_if_you_do():
    from mtg_compiler.roundtrip_v06 import render_ability
    draw = {"node": "draw", "count": 1, "target": YOU}
    ab = {"kind": "activated", "costs": [{"cost": "tap"}],
          "effects": [{**draw, "optional": True}, {**draw, "ifYouDid": True}]}
    text = render_ability(ab)
    assert text.startswith("{T}: you may ") and ", then if you do, " in text
    assert "you may" not in render_ability({**ab, "effects": [draw]})
