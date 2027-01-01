"""Engine 0.3.7 (slice E1): watcher triggers and schema v0.9, read by the oracle.

`v06.watcherSource` (of + fields + events), `selector.token` and `trigger.oneOrMore` (both `since` 0.9), the narrowed
`selfScopedTriggerNeedsSelfSource` and the new constraints. C3: every rule is read from the vendored manifest; the
tests flip the key in a copy and watch the verdict follow it. Each positive has a negative.
"""

import copy
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from mtg_compiler.oracle_v06 import ManifestOracle  # noqa: E402
from mtg_compiler.version import ENGINE_VERSION  # noqa: E402

MANIFEST = json.loads((ROOT / f"capabilities-{ENGINE_VERSION}.json").read_text(encoding="utf-8"))
OLD = json.loads((ROOT / "capabilities-0.3.6.json").read_text(encoding="utf-8"))
V = MANIFEST["v06"]
OLD = json.loads((ROOT / "capabilities-0.3.7.json").read_text(encoding="utf-8"))
WS = V["watcherSource"]
ANOTHER_YOURS = {"of": "permanent", "other": True, "controller": "you", "types": ["Creature"]}


def verdict(card, manifest=MANIFEST, dsl="0.9"):
    r = ManifestOracle(manifest).check(card, dsl)
    return (r.supported, r.cause)


def card(on, source, one_or_more=None, effects=None):
    trig = {"on": on, "source": source}
    if one_or_more is not None:
        trig["oneOrMore"] = one_or_more
    return {"id": "w", "oracleId": "o-w", "name": "W", "types": ["Creature"], "power": 1, "toughness": 1,
            "abilities": [{"kind": "triggered", "trigger": trig,
                           "effects": effects or [{"node": "draw", "target": {"controller": "you", "of": "player"}, "count": 1}]}]}


# ---------------------------------------------------------------- v06.watcherSource

def test_the_manifest_declares_the_watcher_events_and_fields():
    assert WS["of"] == "permanent"
    assert WS["events"] == ["attacks", "attacksUnblocked", "becomesBlocked", "becomesTapped", "becomesTarget", "blocks", "castSpell",
                            "dealsDamage", "dies", "entersBattlefield", "isDealtDamage",
                            "leavesBattlefield", "leavesGraveyard"]   # 0.3.76 and 0.3.57 one more each; 0.3.8 added two, 0.3.26 three more, 0.3.37 three more
    assert {"token", "other", "controller", "types", "relation"} <= set(WS["fields"])
    assert "self" not in WS["fields"] and "state" not in WS["fields"]


def test_a_watcher_source_is_supported_on_every_watcher_event():
    for on in WS["events"]:
        if on == "dealsDamage":      # a watcher of damage also needs combat (0.3.8, v0.10): see test_oracle_e2
            assert verdict(card(on, ANOTHER_YOURS), dsl="0.9") == (False, "Constraint")   # damageWatcherNeedsCombat
            c = card(on, ANOTHER_YOURS)
            c["abilities"][0]["trigger"]["combat"] = True
            assert verdict(c, dsl="0.10") == (True, None)
        elif on == "leavesGraveyard":   # 0.3.57: its source is a card in your graveyard (v06.leavesGraveyard)
            c = card(on, {"of": "card", "zone": "graveyard", "controller": "you"})
            c["abilities"][0]["trigger"]["oneOrMore"] = True
            assert verdict(c, dsl="0.40") == (True, None)
            assert verdict(card(on, ANOTHER_YOURS), dsl="0.40") == (False, "Constraint")
        elif on == "castSpell":      # 0.3.37 (v0.26): its source is a spell (castSpellSourceIsSpell, v06.castSource)
            assert verdict(card(on, ANOTHER_YOURS), dsl="0.26") == (False, "Constraint")
            assert verdict(card(on, {"of": "spell", "controller": "you"}), dsl="0.26") == (True, None)
            assert verdict(card(on, {"of": "spell", "controller": "you"}), dsl="0.25") == (False, "Vocabulary")
        elif on in ("becomesTapped", "becomesTarget"):   # 0.3.37: from DSL 0.26
            assert verdict(card(on, ANOTHER_YOURS), dsl="0.26") == (True, None), on
            assert verdict(card(on, ANOTHER_YOURS), dsl="0.25") == (False, "Vocabulary"), on
        elif on == "attacksUnblocked":   # 0.3.76: from DSL 0.46
            assert verdict(card(on, ANOTHER_YOURS), dsl="0.46") == (True, None)
            assert verdict(card(on, ANOTHER_YOURS), dsl="0.45") == (False, "Vocabulary")
        else:
            # 0.3.26: blocks / becomesBlocked / isDealtDamage exist from DSL 0.19 (before it they are Vocabulary)
            late = on in ("blocks", "becomesBlocked", "isDealtDamage")
            assert verdict(card(on, ANOTHER_YOURS), dsl="0.19" if late else "0.9") == (True, None), on
            if late:
                assert verdict(card(on, ANOTHER_YOURS), dsl="0.18") == (False, "Vocabulary"), on


def test_the_watcher_source_needs_no_shorthand_word():
    # no word of V.selector.shorthands.triggerSource spells this selector, and it still loads
    words = [json.loads(w) for w in V["selector"]["shorthands"].get("triggerSource", {}).values()]
    assert ANOTHER_YOURS not in words
    assert verdict(card("dies", ANOTHER_YOURS)) == (True, None)


def test_a_field_outside_watcherSource_fields_is_unimplemented_not_accepted():
    assert verdict(card("dies", {**ANOTHER_YOURS, "state": ["tapped"]})) == (False, "Unimplemented")
    assert verdict(card("dies", {"of": "permanent", "state": ["tapped"]})) == (False, "Unimplemented")


def test_watcher_fields_come_from_the_manifest_not_the_tool():
    m = copy.deepcopy(MANIFEST)
    m["v06"]["watcherSource"]["fields"].remove("other")
    assert verdict(card("dies", ANOTHER_YOURS), m) == (False, "Unimplemented")
    m2 = copy.deepcopy(MANIFEST)
    m2["v06"]["watcherSource"]["fields"].append("state")
    assert verdict(card("dies", {**ANOTHER_YOURS, "state": ["tapped"]}), m2) == (True, None)
    m3 = copy.deepcopy(MANIFEST)
    m3["v06"]["watcherSource"]["of"] = "card"                    # the watched kind is read, not literal "permanent"
    assert verdict(card("dies", ANOTHER_YOURS), m3)[0] is False


def test_a_manifest_without_watcherSource_leaves_a_watcher_unimplemented_and_does_not_crash():
    m = copy.deepcopy(MANIFEST)
    del m["v06"]["watcherSource"]
    assert verdict(card("dies", ANOTHER_YOURS), m) == (False, "Unimplemented")
    assert verdict(card("dies", {"self": True}), m) == (True, None)        # the self source is unaffected


def test_the_host_relation_is_a_watcher_source_for_equipped_creature_dies():
    assert verdict(card("dies", {"of": "permanent", "relation": "host"})) == (True, None)
    assert "triggerSource" in V["selector"]["fields"]["relation"]["positions"]


# ---------------------------------------------------------------- constraints

def test_selfScopedTriggerNeedsSelfSource_is_retired_in_0_3_8_and_its_old_text_is_manifest_data():
    assert "selfScopedTriggerNeedsSelfSource" not in {x["id"] for x in V["constraints"]}
    assert verdict(card("attacks", ANOTHER_YOURS)) == (True, None)
    old = next(x for x in OLD["v06"]["constraints"] if x["id"] == "selfScopedTriggerNeedsSelfSource")
    m = copy.deepcopy(MANIFEST)       # putting the 0.3.7 entry back refuses a watcher again: the oracle only reads data
    m["v06"]["constraints"].append(old)
    assert verdict(card("attacks", ANOTHER_YOURS), m) == (False, "Constraint")


def test_watcherEventSourceIsPermanent():
    for of in ("any", "card", "player", "spell"):
        assert verdict(card("dies", {"of": of})) == (False, "Constraint"), of
    assert verdict(card("dies", {"of": "permanent"})) == (True, None)


def test_watcherSourceNeedsWatcherEvent():
    for on in ("draw", "endStep", "upkeep"):
        assert verdict(card(on, {"of": "permanent"}))[0] is False, on
    assert verdict(card("upkeep", {"self": True}))[0] in (True, False)      # unchanged: not a watcher rule


def test_oneOrMoreNeedsWatcherSource():
    assert verdict(card("dies", ANOTHER_YOURS, one_or_more=True)) == (True, None)
    assert verdict(card("dies", {"self": True}, one_or_more=True)) == (False, "Constraint")
    assert verdict(card("dies", {"self": True}, one_or_more=False)) == (True, None)   # the rule is about `true` only


# ---------------------------------------------------------------- since 0.9

def test_selector_token_and_trigger_oneOrMore_exist_only_in_v09_files():
    nontoken = {**ANOTHER_YOURS, "token": False}
    assert verdict(card("dies", nontoken)) == (True, None)
    assert verdict(card("dies", {**ANOTHER_YOURS, "token": True})) == (True, None)
    assert verdict(card("dies", nontoken), dsl="0.8") == (False, "Vocabulary")      # selector field with since 0.9
    assert verdict(card("dies", ANOTHER_YOURS, one_or_more=True), dsl="0.8") == (False, "Structure")
    assert verdict(card("dies", ANOTHER_YOURS), dsl="0.8") == (True, None)           # the same card without them loads at 0.8


def test_the_since_of_a_selector_field_is_read_from_the_manifest():
    m = copy.deepcopy(MANIFEST)
    del m["v06"]["selector"]["fields"]["token"]["since"]
    assert verdict(card("dies", {**ANOTHER_YOURS, "token": False}), m, dsl="0.8") == (True, None)


def test_token_is_a_triggerSource_and_effectCount_field():
    assert V["selector"]["fields"]["token"]["positions"] == [
        "triggerSource", "effectCount", "staticAffected", "entryAffected", "target"]  # 0.3.55: staticAffected; 0.3.91: target
    target = {"of": "permanent", "token": False}
    c = {"id": "t", "oracleId": "o-t", "name": "T", "types": ["Sorcery"],
         "spell": {"effects": [{"node": "destroy", "target": target}]}}
    assert verdict(c) == (False, "Position")                          # no target field before 0.50
    assert verdict(c, dsl="0.50")[0] is False                         # nor after it, without a `mode`

    def hunter(**target):                                             # Dogged Hunter: destroy target creature token
        return {"id": "h", "oracleId": "o-h", "name": "H", "types": ["Creature"], "power": 1, "toughness": 1,
                "abilities": [{"kind": "activated", "costs": [{"cost": "tap"}], "effects": [{"node": "destroy", "target": {
                    "of": "permanent", "types": ["Creature"], "token": True, **target}}]}]}
    assert verdict(hunter(mode="target"), dsl="0.50") == (True, None)
    assert verdict(hunter(mode="target"), dsl="0.49") == (False, "Position")
    assert verdict(hunter(), dsl="0.50")[0] is False


def test_token_cannot_be_combined_with_self():
    assert verdict(card("dies", {"self": True, "token": False}))[0] is False       # selfExcludes_token
