"""Engine 0.3.8 (slice E2): attacks and combat damage, schema v0.10, read by the oracle.

`trigger.combat` and `trigger.recipient` (selector at the new position `damageRecipient`; both `since` 0.10), the new
constraints, `attacks`/`dealsDamage` as watcher events, and the retired `selfScopedTriggerNeedsSelfSource`. C3: every
rule is read from the vendored manifest. Each positive has a negative.
"""

import copy
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from mtg_compiler.oracle_v06 import ManifestOracle  # noqa: E402
from mtg_compiler.version import ENGINE_VERSION, dsl_at_least  # noqa: E402

MANIFEST = json.loads((ROOT / f"capabilities-{ENGINE_VERSION}.json").read_text(encoding="utf-8"))
OLD = json.loads((ROOT / "capabilities-0.3.7.json").read_text(encoding="utf-8"))
V = MANIFEST["v06"]
HOST = {"of": "permanent", "relation": "host"}
YOURS = {"of": "permanent", "types": ["Creature"], "controller": "you"}


def verdict(card, manifest=MANIFEST, dsl="0.10"):
    r = ManifestOracle(manifest).check(card, dsl)
    return (r.supported, r.cause)


def card(on, source, effects=None, **trig):
    return {"id": "w", "oracleId": "o-w", "name": "W", "types": ["Creature"], "power": 1, "toughness": 1,
            "abilities": [{"kind": "triggered", "trigger": {"on": on, "source": source, **trig},
                           "effects": effects or [{"node": "draw", "target": {"controller": "you", "of": "player"}, "count": 1}]}]}


def hit(source=HOST, **extra):
    return card("dealsDamage", source, combat=True, recipient={"of": "player"}, **extra)


# ---------------------------------------------------------------- version arithmetic

def test_a_two_digit_minor_compares_numerically():
    assert dsl_at_least("0.10", "0.9") and not dsl_at_least("0.9", "0.10") and dsl_at_least("0.10", "0.10")
    assert MANIFEST["dsl"] == "0.23" and "0.10" in MANIFEST["dslAccepted"]


# ---------------------------------------------------------------- attacks

def test_attacks_takes_self_host_and_watcher_sources():
    for src in ({"self": True}, HOST, YOURS):
        assert verdict(card("attacks", src)) == (True, None), src
    assert verdict(card("attacks", YOURS, oneOrMore=True)) == (True, None)


def test_the_selfScoped_constraint_is_retired_so_the_manifest_decides():
    assert "selfScopedTriggerNeedsSelfSource" not in {c["id"] for c in V["constraints"]}
    assert verdict(card("attacks", YOURS), OLD, dsl="0.9") == (False, "Constraint")    # 0.3.7 refused it
    assert verdict(card("attacks", YOURS)) == (True, None)


def test_watcherEventSourceIsPermanent_now_covers_attacks_and_dealsDamage():
    for on in ("attacks", "dealsDamage"):
        for of in ("any", "card", "player", "spell"):
            kw = {"combat": True} if on == "dealsDamage" else {}
            assert verdict(card(on, {"of": of}, **kw)) == (False, "Constraint"), (on, of)


# ---------------------------------------------------------------- dealsDamage, combat, recipient

def test_equipped_creature_deals_combat_damage_to_a_player_is_supported():
    assert verdict(hit()) == (True, None)
    assert verdict(hit({"self": True})) == (True, None)
    assert verdict(hit(YOURS)) == (True, None)


def test_the_recipient_words_come_from_the_damageRecipient_shorthands():
    words = V["selector"]["shorthands"]["damageRecipient"]
    assert set(words) == {"player", "opponent", "you"}
    for w, j in words.items():
        c = card("dealsDamage", HOST, combat=True, recipient=json.loads(j))
        assert verdict(c) == (True, None), w
    m = copy.deepcopy(MANIFEST)
    del m["v06"]["selector"]["shorthands"]["damageRecipient"]["opponent"]
    c = card("dealsDamage", HOST, combat=True, recipient={"controller": "opponent", "of": "player"})
    assert verdict(c) == (True, None) and verdict(c, m) == (False, "Unimplemented")      # no word, no load


def test_a_recipient_that_is_not_a_word_is_unimplemented():
    for rec in ({"of": "permanent"}, {"of": "any"}, {"of": "player", "state": ["tapped"]},
                {"of": "permanent", "types": ["Creature"]}):
        assert verdict(card("dealsDamage", HOST, combat=True, recipient=rec)) == (False, "Unimplemented"), rec


def test_damageRecipient_is_in_the_unimplemented_position_tuple_only_through_the_manifest_positions():
    assert "damageRecipient" in V["positions"]
    assert "damageRecipient" in V["selector"]["fields"]["of"]["positions"]
    assert "damageRecipient" not in V["selector"]["fields"]["token"]["positions"]
    # token is a triggerSource-only field: at damageRecipient it is a Position error, not a pass
    c = card("dealsDamage", HOST, combat=True, recipient={"of": "player", "token": False})
    assert verdict(c)[0] is False


def test_damageWatcherNeedsCombat():
    no_combat = card("dealsDamage", HOST, recipient={"of": "player"})
    assert verdict(no_combat) == (False, "Constraint")
    assert verdict(card("dealsDamage", YOURS)) == (False, "Constraint")
    assert verdict(card("dealsDamage", {"self": True})) == (True, None)                 # negative: only a watcher needs it
    assert verdict(card("dealsDamage", HOST, combat=False)) == (False, "Constraint")


def test_combat_and_recipient_need_dealsDamage():
    assert verdict(card("attacks", HOST, combat=True)) == (False, "Constraint")
    assert verdict(card("dies", HOST, combat=True)) == (False, "Constraint")
    assert verdict(card("attacks", HOST, recipient={"of": "player"})) == (False, "Constraint")
    assert verdict(card("dies", HOST, recipient={"of": "player"})) == (False, "Constraint")
    assert verdict(card("dealsDamage", HOST, combat=True)) == (True, None)               # negative: the rule is the event


def test_the_new_constraints_are_manifest_data():
    ids = {c["id"] for c in V["constraints"]}
    assert {"damageWatcherNeedsCombat", "combatNeedsDealsDamage", "recipientNeedsDealsDamage"} <= ids
    m = copy.deepcopy(MANIFEST)
    m["v06"]["constraints"] = [c for c in m["v06"]["constraints"] if c["id"] != "combatNeedsDealsDamage"]
    assert verdict(card("attacks", HOST, combat=True), m) == (True, None)


# ---------------------------------------------------------------- since 0.10

def test_combat_and_recipient_exist_only_in_v010_files():
    assert verdict(hit(), dsl="0.9") == (False, "Structure")
    assert verdict(card("dealsDamage", HOST, combat=True), dsl="0.9") == (False, "Structure")
    assert verdict(card("attacks", HOST), dsl="0.9") == (True, None)           # the same event without them loads
    m = copy.deepcopy(MANIFEST)
    for f in ("combat", "recipient"):
        del m["v06"]["abilityKinds"]["triggered"]["fields"]["trigger"]["fields"][f]["since"]
    assert verdict(hit(), m, dsl="0.9") == (True, None)                         # the since is read, not literal


def test_recipient_must_be_an_object_selector_at_its_position():
    assert verdict(card("dealsDamage", HOST, combat=True, recipient="player"))[0] is False
    assert verdict(card("dealsDamage", HOST, combat=True, recipient={}))[0] is False
