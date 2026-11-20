"""engine_check reads the engine 0.2.19 limit keys (C3).

For each key, the verdict follows the manifest value: the same card flips
between pass and unsupported when only that key changes. No hand-copied
literal decides these limits.
"""

import copy
import json
from pathlib import Path

from mtg_compiler.engine_check import check_card
from mtg_compiler.version import ENGINE_VERSION

ROOT = Path(__file__).resolve().parents[1]
LIVE = json.loads((ROOT / f"capabilities-{ENGINE_VERSION}.json").read_text(encoding="utf-8"))


def caps(**changes):
    c = copy.deepcopy(LIVE)
    c.update(changes)
    return c


def card(types=("Creature",), **kw):
    return {"id": "x", "oracleId": "o", "name": "X", "types": list(types), **kw}


def verdict(c, manifest=None):
    return check_card(c, manifest or LIVE, dsl="0.5")[0]


def reasons(c, manifest=None):
    return check_card(c, manifest or LIVE, dsl="0.5")[1]


def test_live_manifest_declares_the_limit_keys():
    for k in ("cardTypes", "supertypes", "spellTriples", "effectsPerAbility",
              "activatedShapes", "ward", "unsupportedCardKeys", "selfScopedTriggerEvents"):
        assert k in LIVE, k


# --- cardTypes / supertypes -------------------------------------------------

def test_card_types():
    # Artifact became a listed type in 0.3.5 (slice AE); Enchantment in 0.3.6; Planeswalker is still unlisted.
    assert verdict(card(("Artifact",))) == "pass"
    art = card(("Planeswalker",))
    assert verdict(art) == "unsupported"
    assert any("cardTypes" in r for r in reasons(art))
    assert verdict(art, caps(cardTypes=LIVE["cardTypes"] + ["Planeswalker"])) == "pass"
    assert verdict(card(("Artifact",)), caps(cardTypes=[t for t in LIVE["cardTypes"] if t != "Artifact"])) == "unsupported"
    assert verdict(card(("Creature",)), caps(cardTypes=["Land"])) == "unsupported"


def test_multi_type_set_is_unsupported_even_if_each_type_is_listed():
    artland = card(("Artifact", "Land"))
    both = caps(cardTypes=LIVE["cardTypes"] + ["Artifact"])  # already listed; kept explicit
    assert verdict(artland, both) == "unsupported"


def test_glorious_anthem_enchantment_is_caught_by_cardtypes():
    ench = card(("Planeswalker",), abilities=[
        {"kind": "static", "static": "pump", "power": 1, "toughness": 1,
         "target": "otherCreaturesYouControl", "duration": "indefinite"}])
    assert verdict(ench) == "unsupported"
    assert verdict(ench, caps(cardTypes=LIVE["cardTypes"] + ["Planeswalker"])) == "pass"


def test_supertypes():
    leg = card(supertypes=["Legendary"])
    assert verdict(leg) == "pass"
    assert verdict(leg, caps(supertypes=["Basic"])) == "unsupported"
    assert verdict(card(supertypes=["Snow"])) == "unsupported"
    assert verdict(card(supertypes=["Snow"]), caps(supertypes=["Snow"])) == "pass"


# --- spellTriples ------------------------------------------------------------

BOLT = card(("Instant",), spell={"targets": "targetAny", "effects": [
    {"node": "damage", "target": "targetAny", "amount": 3}]})


def test_spell_triples_remove_and_add():
    assert verdict(BOLT) == "pass"
    gone = [t for t in LIVE["spellTriples"]
            if (t["node"], t["target"]) != ("damage", "targetAny")]
    assert verdict(BOLT, caps(spellTriples=gone)) == "unsupported"
    drawer = card(("Instant",), spell={"targets": "targetPlayer", "effects": [
        {"node": "draw", "target": "targetPlayer", "count": 1}]})
    assert verdict(drawer) == "unsupported"
    added = LIVE["spellTriples"] + [{"node": "draw", "target": "targetPlayer",
                                     "targets": "targetPlayer"}]
    assert verdict(drawer, caps(spellTriples=added)) == "pass"


def test_spell_triple_needs_the_exact_triple_not_each_word():
    # damage and targetCreature are both listed, but not with targets=none.
    off = card(("Instant",), spell={"targets": "none", "effects": [
        {"node": "damage", "target": "targetCreature", "amount": 2}]})
    assert verdict(off) == "unsupported"
    assert any("spellTriples" in r for r in reasons(off))


def test_effect_targets_is_deprecated_under_the_live_pin():
    assert verdict(BOLT, caps(effectTargets=[])) == "pass"


# --- effectsPerAbility --------------------------------------------------------

TWO_SPELL = card(("Instant",), spell={"targets": "none", "effects": [
    {"node": "draw", "target": "you", "count": 1},
    {"node": "gainLife", "target": "you", "amount": 1}]})


def test_effects_per_ability_spell():
    assert verdict(TWO_SPELL) == "unsupported"
    assert verdict(TWO_SPELL, caps(effectsPerAbility={**LIVE["effectsPerAbility"], "spell": 2})) == "pass"


def test_effects_per_ability_trigger():
    two = card(abilities=[{"kind": "triggered", "trigger": {"on": "entersBattlefield", "scope": "self"},
                           "effects": [{"node": "draw", "target": "you", "count": 1},
                                       {"node": "gainLife", "target": "you", "amount": 1}]}])
    assert verdict(two) == "unsupported"
    assert verdict(two, caps(effectsPerAbility={**LIVE["effectsPerAbility"], "trigger": 2})) == "pass"


def test_effects_per_ability_activated():
    two = card(("Land",), abilities=[{"kind": "activated", "costs": [{"cost": "tap"}], "effects": [
        {"node": "addMana", "color": "W", "amount": 1, "target": "you"},
        {"node": "addMana", "color": "U", "amount": 1, "target": "you"}]}])
    # Engine 0.3.2 raised effectsPerAbility.activated to 2 (implementedEffectsMax);
    # the verdict follows the manifest both ways.
    assert LIVE["effectsPerAbility"]["activated"] == 2
    assert verdict(two) == "pass"
    assert verdict(two, caps(effectsPerAbility={**LIVE["effectsPerAbility"], "activated": 1})) == "unsupported"


# --- activatedShapes ------------------------------------------------------------

def _tap_draw():
    return card(abilities=[{"kind": "activated", "costs": [{"cost": "tap"}],
                            "effects": [{"node": "draw", "target": "you", "count": 1}]}])


def test_activated_shapes():
    plains = card(("Land",), abilities=[{"kind": "activated", "costs": [{"cost": "tap"}], "effects": [
        {"node": "addMana", "color": "W", "amount": 1, "target": "you"}]}])
    assert verdict(plains) == "pass"
    assert verdict(plains, caps(activatedShapes=[])) == "unsupported"
    assert verdict(_tap_draw()) == "unsupported"
    added = LIVE["activatedShapes"] + [{"cost": "tap", "node": "draw", "target": "you"}]
    assert verdict(_tap_draw(), caps(activatedShapes=added)) == "pass"


# --- ward --------------------------------------------------------------------------

WARD1 = {"kind": "ward", "costs": [{"cost": "mana", "amount": "{2}"}]}


def test_ward_cost_kinds_and_max_per_card():
    one = card(abilities=[WARD1])
    two = card(abilities=[WARD1, WARD1])
    assert verdict(one) == "pass"
    assert verdict(one, caps(ward={**LIVE["ward"], "costKinds": []})) == "unsupported"
    assert verdict(two) == "unsupported"
    assert verdict(two, caps(ward={**LIVE["ward"], "maxPerCard": 2})) == "pass"


# --- unsupportedCardKeys ---------------------------------------------------------------

def test_unsupported_card_keys():
    modal = card(("Instant",), modes={"choose": 1, "options": []})
    assert verdict(modal) == "unsupported"
    assert verdict(modal, caps(unsupportedCardKeys=["faces"])) == "pass"
    assert verdict(modal, caps(unsupportedCardKeys=["faces", "modes"])) == "unsupported"


# --- selfScopedTriggerEvents ----------------------------------------------------------------

def test_self_scoped_trigger_events():
    etb_you = card(abilities=[{"kind": "triggered", "trigger": {"on": "entersBattlefield", "scope": "you"},
                               "effects": [{"node": "draw", "target": "you", "count": 1}]}])
    assert verdict(etb_you) == "unsupported"
    rest = [e for e in LIVE["selfScopedTriggerEvents"] if e != "entersBattlefield"]
    assert verdict(etb_you, caps(selfScopedTriggerEvents=rest)) == "pass"


# --- an old manifest without the keys skips the dimension, never invents a literal ---

def test_manifest_without_the_keys_has_no_verdict_on_them():
    old = {k: v for k, v in LIVE.items() if k not in (
        "cardTypes", "supertypes", "spellTriples", "effectsPerAbility", "activatedShapes",
        "ward", "unsupportedCardKeys", "selfScopedTriggerEvents")}
    assert verdict(card(("Planeswalker",)), old) == "pass"
    assert verdict(TWO_SPELL, old) == "pass"
    assert verdict(card(("Instant",), modes={"choose": 1, "options": []}), old) == "pass"
