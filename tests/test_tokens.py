"""Triggered tokens, a token's own ability and "sacrifice it" (ruling COMPILER-2026-12-03-28d0a7a item 2; engine 0.3.27,
DSL v0.20): the clause readers of `mtg_compiler/tokens.py`, used by P058 / P059 (and P054/P055 for "... for each").

Each form is checked three ways: the exact DSL it emits, the compiler's schema-first oracle verdict, and an ablation:
the same sentence with the manifest entry that gates it removed must stop compiling by a named refusal (C3, C4).
"""

import copy
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

from mtg_compiler import amounts, events, patterns, tokens  # noqa: E402
from mtg_compiler.oracle_v06 import ManifestOracle  # noqa: E402
from mtg_compiler.search import Refused  # noqa: E402
from mtg_compiler.version import ENGINE_VERSION  # noqa: E402
from deck_report import compile_card, judge_card  # noqa: E402

MANIFEST = json.loads((ROOT / f"capabilities-{ENGINE_VERSION}.json").read_text(encoding="utf-8"))
SCHEMA = json.loads((ROOT / "schema" / "card-dsl.v0.52.json").read_text(encoding="utf-8"))
DSL = MANIFEST["dsl"]
ORACLE = ManifestOracle(MANIFEST)
SELF = {"self": True}
YOU = {"controller": "you", "of": "player"}


def scry(text, type_line="Creature — Human", name="Zq"):     # a name that is not a substring of the sentences
    return {"oracle_id": "tok-" + name.lower(), "name": name, "mana_cost": "{2}{R}", "type_line": type_line,
            "oracle_text": text, "color_identity": ["R"], "layout": "normal", "set": "tst", "set_type": "expansion",
            "games": ["paper"], "power": "2", "toughness": "2", "legalities": {"commander": "legal"}}


def compiled(text, manifest=MANIFEST, **kw):
    return compile_card(scry(text, **kw), DSL, manifest)


def abilities(text, **kw):
    card, residue = compiled(text, **kw)
    assert residue == [], residue
    return card["abilities"]


def judge(text, type_line="Creature — Human"):
    return judge_card("Zq", scry(text, type_line), ORACLE, SCHEMA, DSL, False, MANIFEST)


def trig(on, effects, source=SELF, **extra):
    return {"kind": "triggered", "trigger": {"on": on, **extra, "source": source}, "effects": effects}


SOLDIER = {"node": "createToken", "name": "Soldier", "power": 1, "toughness": 1, "types": ["Creature"],
           "subtypes": ["Soldier"], "colors": ["W"], "target": YOU}
SAC = {"node": "sacrifice", "target": SELF}
DRAGON = {"node": "createToken", "name": "Dragon Spirit", "power": 5, "toughness": 4, "types": ["Creature"],
          "subtypes": ["Dragon", "Spirit"], "colors": ["R", "G"], "target": YOU,
          "abilities": [trig("dealsDamage", [SAC])]}
QUOTED = 'create a 5/4 red and green Dragon Spirit creature token with "When this token deals damage, sacrifice it."'


# ------------------------------------------------------------------------------------------------- create a token
def test_a_triggered_token_with_colours_and_a_subtype():
    text = "Whenever ~ attacks, create a 1/1 white Soldier creature token."
    assert abilities(text) == [trig("attacks", [SOLDIER])]
    assert judge(text)["compilerVerdict"] == "supported"


def test_a_counted_token_with_keywords():
    text = "Whenever ~ blocks or becomes blocked, create two 2/2 black Zombie creature tokens with flying and vigilance."
    eff = {"node": "createToken", "name": "Zombie", "power": 2, "toughness": 2, "types": ["Creature"],
           "subtypes": ["Zombie"], "colors": ["B"], "keywords": ["flying", "vigilance"], "count": 2, "target": YOU}
    assert abilities(text) == [trig("blocks", [eff], orOn=["becomesBlocked"])]
    assert judge(text)["compilerVerdict"] == "supported"


def test_a_token_per_creature_you_control_is_a_computed_count():
    text = "Whenever ~ attacks, create a 1/1 white Soldier creature token for each creature you control."
    count = {"kind": "count", "of": {"of": "permanent", "controller": "you", "types": ["Creature"]}}
    assert abilities(text) == [trig("attacks", [{**SOLDIER, "count": count}])]
    assert judge(text)["compilerVerdict"] == "supported"


def test_a_watcher_trigger_makes_the_token_too():
    text = "Whenever a creature you control blocks, create a 1/1 white Soldier creature token."
    src = {"of": "permanent", "controller": "you", "types": ["Creature"]}
    assert abilities(text) == [trig("blocks", [SOLDIER], source=src)]


@pytest.mark.parametrize("text", [
    "Whenever ~ attacks, create X 1/1 white Soldier creature tokens.",
    "Whenever ~ attacks, create a 1/1 white Soldier creature token with ward {2}.",
    "Whenever ~ attacks, create a tapped 1/1 white Soldier creature token with ward {2}.",
    "Whenever ~ attacks, create a 1/1 white Soldier creature token attached to ~.",
    "Whenever ~ attacks, create a 1/1 white Soldier creature token that's tapped and attacking.",
])
def test_the_clauses_that_are_not_read_stay_residue(text):
    card, residue = compiled(text)
    assert residue and not (card or {}).get("abilities")


# ------------------------------------------------------------------------------------------------- a token's own ability
def test_the_token_ability_is_read_by_the_card_ability_reader():
    # Vrondiss's clause without its ability word and "you may"
    for trigger in ("Whenever ~ is dealt damage", "Whenever ~ attacks"):
        on = "isDealtDamage" if "dealt" in trigger else "attacks"
        text = f"{trigger}, {QUOTED}"
        assert abilities(text) == [trig(on, [DRAGON])]
        assert judge(text)["compilerVerdict"] == "supported"


def test_a_token_ability_the_reader_cannot_read_leaves_the_sentence_unread():
    text = 'Whenever ~ attacks, create a 1/1 white Soldier creature token with "Whenever this token wanders, scry 9."'
    card, residue = compiled(text)
    assert residue and not (card or {}).get("abilities")


# ------------------------------------------------------------------------------------------------- sacrifice it
def test_sacrifice_it_after_a_self_trigger_is_a_sacrifice_on_self():
    for text in ("When ~ deals damage, sacrifice it.", "Whenever ~ is dealt damage, sacrifice ~.",
                 "Whenever ~ is dealt damage, sacrifice it."):
        on = "dealsDamage" if "deals" in text else "isDealtDamage"
        assert abilities(text) == [trig(on, [SAC])], text
        assert judge(text)["compilerVerdict"] == "supported"


def test_after_a_watcher_trigger_it_is_not_the_card_so_it_stays_residue():
    card, residue = compiled("Whenever a creature you control blocks, sacrifice it.")
    assert residue and not (card or {}).get("abilities")


def test_deals_damage_and_is_dealt_damage_cannot_share_a_trigger():
    card, residue = compiled("Whenever ~ deals damage or is dealt damage, sacrifice it.")
    assert not (card or {}).get("abilities")
    assert residue or (card or {}).get("missing")


# ------------------------------------------------------------------------------------------------- ablations (C3)
def _ablated(mutate):
    m = copy.deepcopy(MANIFEST)
    mutate(m)
    return m


def _built(sentence, manifest):
    pat, m = patterns.match_pattern(sentence, dsl=DSL)
    assert pat["id"] in ("P058_self_event_trigger", "P055_amount_triggered"), pat["id"]
    if pat["id"] == "P055_amount_triggered":
        return amounts.build(m, "triggered", manifest, DSL)
    return events.build_self(m, manifest, DSL)


def _tr(m):
    return m["v06"]["abilityKinds"]["triggered"]


def _slots(m):
    return m["v06"]["effects"]["createToken"]["slots"]


CREATE = "Whenever ~ attacks, create a 1/1 white Soldier creature token."
SACRIFICE = "Whenever ~ is dealt damage, sacrifice ~."
ABLATIONS = [
    (CREATE, "token_effect", lambda m: _tr(m)["effectsImplemented"].remove("createToken")),
    (CREATE, "token_effect", lambda m: m["v06"]["triggerShapes"]["createToken"].remove("you")),
    (CREATE, "token_effect", lambda m: _tr(m)["effectsImplementedSince"].__setitem__("createToken", "0.53")),
    (CREATE, "token_type", lambda m: _slots(m)["types"]["implemented"].remove("Creature")),
    (CREATE, "token_colors", lambda m: _slots(m)["colors"]["values"].remove("W")),
    (QUOTED_SENT := f"Whenever ~ attacks, {QUOTED}", "token_abilities", lambda m: _slots(m).pop("abilities")),
    (SACRIFICE, "trigger_sacrifice", lambda m: _tr(m)["effectsImplemented"].remove("sacrifice")),
    (SACRIFICE, "trigger_sacrifice", lambda m: m["v06"]["triggerShapes"]["sacrifice"].remove("self")),
    (SACRIFICE, "trigger_sacrifice", lambda m: _tr(m)["effectsImplementedSince"].__setitem__("sacrifice", "0.53")),
]


@pytest.mark.parametrize("sentence,construct,mutate", ABLATIONS)
def test_ablation_the_manifest_entry_that_gates_each_form_is_named_when_removed(sentence, construct, mutate):
    ok = _built(sentence, MANIFEST)
    assert ok is not None and not isinstance(ok, Refused)
    refused = _built(sentence, _ablated(mutate))
    assert isinstance(refused, Refused) and refused.construct == construct, refused


def test_ablation_the_count_slot_gates_a_computed_token_count():
    sentence = "Whenever ~ attacks, create a 1/1 white Soldier creature token for each creature you control."
    assert not isinstance(_built(sentence, MANIFEST), Refused)
    refused = _built(sentence, _ablated(lambda m: m["v06"]["amount"]["computedSlots"].pop("createToken")))
    assert isinstance(refused, Refused), refused


def test_ablation_the_trigger_patterns_removed_leave_the_sentences_as_residue(monkeypatch):
    monkeypatch.setattr(patterns.joined_parts, "read", lambda *a: None)       # it joins the parts by another way
    for sentence in (CREATE, SACRIFICE):
        _, residue = compiled(sentence)
        assert residue == []
        saved, fallback = list(patterns.PATTERNS), patterns.batch2.read
        try:
            patterns.PATTERNS[:] = [p for p in saved if p["id"] != "P058_self_event_trigger"]
            patterns.batch2.read = lambda s, dsl: None          # batch 2 reads what no pattern reads: off here
            _, residue = compiled(sentence)
        finally:
            patterns.PATTERNS[:] = saved
            patterns.batch2.read = fallback
        assert residue, sentence


# ------------------------------------------------------------------------------------------------- Magic scenarios
def test_scenario_a_soldier_for_each_creature_you_control_three_creatures_in_play():
    # Rule 603 / 111: one trigger, one createToken whose count is read when it resolves: three creatures in play
    # (the source included) -> three 1/1 white Soldiers. The compiled count is the permanent count of your creatures.
    eff = abilities("Whenever ~ attacks, create a 1/1 white Soldier creature token for each creature you control.")[0][
        "effects"][0]
    assert eff["count"]["of"] == {"of": "permanent", "controller": "you", "types": ["Creature"]}
    assert eff["power"] == eff["toughness"] == 1 and eff["colors"] == ["W"] and eff["subtypes"] == ["Soldier"]


def test_scenario_the_dragon_spirit_sacrifices_itself_when_it_deals_damage():
    # Rule 111.3: the token's ability is its own: "sacrifice it" is the token (self of the token's trigger), not Zq.
    eff = abilities(f"Whenever ~ is dealt damage, {QUOTED}")[0]["effects"][0]
    inner = eff["abilities"][0]
    assert inner["trigger"] == {"on": "dealsDamage", "source": SELF} and inner["effects"] == [SAC]
    assert tokens.mentions_token(QUOTED.replace("create", "create", 1))


# ------------------------------------------------------------------------------------------------- the spells gained
GAINED = [("Elven Ambush", "Create a 1/1 green Elf Warrior creature token for each Elf you control."),
          ("Howl of the Night Pack", "Create a 2/2 green Wolf creature token for each Forest you control.")]
SPELL_ABLATIONS = [
    ("token_effect", lambda m: m.__setitem__("spellTriples", [t for t in m["spellTriples"] if not (
        t.get("node") == "createToken" and t.get("target") == "you")])),
    ("amount", lambda m: m["v06"]["amount"]["computedSlots"].pop("createToken")),
    ("token_type", lambda m: _slots(m)["types"]["implemented"].remove("Creature")),
    ("token_colors", lambda m: _slots(m)["colors"]["values"].remove("G")),
]


@pytest.mark.parametrize("name,sentence", GAINED)
def test_the_two_spells_gained_compile_to_a_counted_token(name, sentence):
    card, residue = compiled(sentence, type_line="Instant", name=name)
    assert residue == []
    eff = card["spell"]["effects"][0]
    assert eff["node"] == "createToken" and eff["count"]["kind"] == "count" and eff["target"] == YOU
    assert judge_card(name, scry(sentence, "Instant", name), ORACLE, SCHEMA, DSL, False, MANIFEST)[
        "compilerVerdict"] == "supported"


@pytest.mark.parametrize("name,sentence", GAINED)
@pytest.mark.parametrize("construct,mutate", SPELL_ABLATIONS)
def test_ablation_each_gating_manifest_entry_refuses_the_gained_spells_by_name(name, sentence, construct, mutate):
    pat, m = patterns.match_pattern(sentence, dsl=DSL)
    ok = amounts.build(m, "spell", MANIFEST, DSL)
    assert ok is not None and not isinstance(ok, Refused)
    refused = amounts.build(m, "spell", _ablated(mutate), DSL)
    assert isinstance(refused, Refused) and refused.construct.startswith(construct), refused
