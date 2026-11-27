"""engine_check reads the engine 0.2.18 manifest keys (C3).

For each key: a card that passes and one that fails, against the live
manifest. Plus: the 30 contract examples all pass (the engine's
COMPILER_README states they pass check-card on 0.2.18), layout support is
driven by the manifest alone (the hard-coded branch is gone), and an older
manifest without a key never produces a false pass.
"""

import copy
import json
from pathlib import Path

import pytest

from mtg_compiler.engine_check import check_card
from mtg_compiler.version import ENGINE_VERSION

ROOT = Path(__file__).resolve().parents[1]


def _caps(version=ENGINE_VERSION):
    return json.loads((ROOT / f"capabilities-{version}.json").read_text(encoding="utf-8"))


def _example(name):
    data = json.loads((ROOT / "examples" / f"{name}.json").read_text(encoding="utf-8"))
    card = (data.get("cards") or [{k: v for k, v in data.items() if k != "schemaVersion"}])[0]
    return card, data["schemaVersion"]


def _check(card, dsl="0.5", caps=None):
    return check_card(card, caps or _caps(), dsl=dsl)


def _unsupported_with(result, text):
    status, reasons = result
    return status == "unsupported" and any(text in r for r in reasons), reasons


def test_live_pin_has_the_018_keys():
    caps = _caps()
    for key in ("layouts", "layoutsDefinedNotImplemented", "dslAccepted",
                "insteadPairings", "insteadTargets", "copyNewTargets", "damageScopes"):
        assert key in caps, key


EXAMPLES = sorted(p.stem for p in (ROOT / "examples").glob("*.json"))


@pytest.mark.parametrize("name", EXAMPLES)
def test_contract_examples_pass_on_live_pin(name):
    # Engine fact (COMPILER_README 0.2.18): all 30 examples pass check-card.
    card, stamp = _example(name)
    assert _check(card, dsl=stamp) == ("pass", [])


# --- layouts / layoutsDefinedNotImplemented -------------------------------

PLAIN = {"id": "plain", "oracleId": "o", "name": "Plain", "types": ["Instant"],
         "spell": {"targets": "none",
                   "effects": [{"node": "draw", "target": "you", "count": 1}]}}
FACE = {"name": "F", "types": ["Instant"]}
# No spell body: the 0.2 agreement rule (which parses the stamp itself) does
# not run, so the dslAccepted check is seen on its own.
LAND = {"id": "l", "oracleId": "o", "name": "L", "types": ["Land"]}


def test_layout_normal_passes():
    assert _check(PLAIN) == ("pass", [])
    assert _check({**PLAIN, "layout": "normal"}) == ("pass", [])


@pytest.mark.parametrize("layout", ["adventure", "dfc", "mdfc", "split"])
def test_layout_defined_not_implemented(layout):
    card = {**PLAIN, "layout": layout, "faces": [FACE, FACE]}
    status, reasons = _check(card)
    # One reason for the layout; faces on a multi-face layout are not a
    # second blocker.
    assert status == "unsupported" and reasons == [f"layout '{layout}' defined but not implemented"]


def test_layout_unknown_to_engine():
    assert _check({**PLAIN, "layout": "meld"}) == ("unsupported", ["layout 'meld' unknown to engine"])


def test_layout_support_comes_from_the_manifest_only():
    # The hard-coded "only normal" branch is deleted: a manifest that lists
    # adventure lets an adventure card through, faces and all.
    caps = _caps()
    caps["layouts"] = ["normal", "adventure"]
    card = {**PLAIN, "layout": "adventure", "faces": [FACE, FACE]}
    assert _check(card, caps=caps) == ("pass", [])


def test_faces_on_normal_and_modes_stay_unsupported():
    assert _unsupported_with(_check({**PLAIN, "faces": [FACE, FACE]}),
                             "faces not implemented (unsupportedCardKeys)")[0]
    assert _check({**PLAIN, "modes": {"choose": 1, "options": []}}) == \
        ("unsupported", ["modes not implemented (unsupportedCardKeys)"])


# --- dslAccepted --------------------------------------------------------------

@pytest.mark.parametrize("dsl", ["0.1", "0.2", "0.3", "0.4", "0.5", "0.5.9"])
def test_dsl_accepted(dsl):
    assert _check(LAND, dsl=dsl) == ("pass", [])
    assert _check(PLAIN, dsl=dsl) == ("pass", [])


# 0.6 left this list at engine 0.3.0 and 0.7 at engine 0.3.3 (dslAccepted gained
# them, up to 0.9): the verdict follows the manifest, not a literal. 0.6+ is not added
# to test_dsl_accepted because LAND/PLAIN are v0.5 shapes; how the engine treats them
# inside a 0.6+ file is not stated.
@pytest.mark.parametrize("dsl", ["0.0", "1.0", "1.1"])
def test_dsl_not_accepted(dsl):
    ok, reasons = _unsupported_with(_check(LAND, dsl=dsl),
                                    f"DSL version '{dsl}' not accepted by engine")
    assert ok, reasons


def test_dsl_malformed_is_not_accepted():
    # A malformed stamp is reported by the dslAccepted check, not crashed on.
    ok, reasons = _unsupported_with(_check(LAND, dsl="0.x"),
                                    "DSL version '0.x' not accepted by engine")
    assert ok, reasons
    # A spell no longer parses the stamp (spellTriples replaced the 0.2
    # agreement rule); the dslAccepted verdict is the only one.
    ok, reasons = _unsupported_with(_check(PLAIN, dsl="0.x"), "DSL version '0.x' not accepted")
    assert ok, reasons


# --- insteadPairings ------------------------------------------------------------

def _replacement(node, event, **instead):
    return {"id": "r", "oracleId": "o", "name": "R", "types": ["Creature"],
            "abilities": [{"kind": "replacement", "duration": "indefinite",
                           "replaces": {"event": event, "scope": "you"},
                           "instead": {"node": node, **instead}}]}


def test_instead_pairing_and_mode_pass():
    card, stamp = _example("faithmender_double")   # gainLife on lifeGain, mode double
    assert _check(card, dsl=stamp) == ("pass", [])
    assert _check(_replacement("moveZone", "dies", destination="exile")) == ("pass", [])


@pytest.mark.parametrize("node,event,extra,text", [
    ("gainLife", "damage", {"mode": "double"},
     "instead mode 'double' for 'gainLife' on 'damage' not implemented"),
    ("draw", "draw", {"mode": "double"},
     "instead mode 'double' for 'draw' on 'draw' not implemented"),   # draw doubling
    ("moveZone", "lifeGain", {"destination": "exile"},
     "instead 'moveZone' on 'lifeGain' not implemented (no insteadPairings entry)"),
    ("preventDamage", "draw", {"amount": 1, "target": "you"},
     "instead 'preventDamage' on 'draw' not implemented (no insteadPairings entry)"),
])
def test_instead_pairing_and_mode_fail(node, event, extra, text):
    ok, reasons = _unsupported_with(_check(_replacement(node, event, **extra)), text)
    assert ok, reasons


# --- insteadTargets ---------------------------------------------------------------

def test_instead_target_passes():
    card, stamp = _example("fog_shield")   # preventDamage, target you
    assert _check(card, dsl=stamp) == ("pass", [])


@pytest.mark.parametrize("target", ["targetPlayer", "targetCreature"])
def test_instead_target_fails(target):
    card = _replacement("preventDamage", "damage", amount=3, target=target)
    ok, reasons = _unsupported_with(_check(card), f"instead target '{target}' not implemented")
    assert ok, reasons


# --- copyNewTargets -----------------------------------------------------------------

@pytest.mark.parametrize("name", ["twincast_spell", "twincast_choose"])   # same, choose
def test_new_targets_pass(name):
    card, stamp = _example(name)
    assert _check(card, dsl=stamp) == ("pass", [])


def test_new_targets_fail():
    card, stamp = _example("twincast_choose")
    card = copy.deepcopy(card)
    card["spell"]["effects"][0]["newTargets"] = "random"
    ok, reasons = _unsupported_with(_check(card, dsl=stamp),
                                    "newTargets 'random' not implemented (spell effect)")
    assert ok, reasons


# --- damageScopes ---------------------------------------------------------------------

def test_damage_scope_passes():
    card, stamp = _example("tangle_fog")   # damageScope combat
    assert _check(card, dsl=stamp) == ("pass", [])


def test_damage_scope_fails():
    card, stamp = _example("tangle_fog")
    card = copy.deepcopy(card)
    card["abilities"][0]["replaces"]["damageScope"] = "noncombat"
    ok, reasons = _unsupported_with(_check(card, dsl=stamp), "damageScope 'noncombat' not implemented")
    assert ok, reasons


# --- older manifests: a missing key never gives a false pass ------------------------

def test_older_manifest_layout_not_declared():
    old = _caps("0.2.16")
    assert "layouts" not in old
    assert _check(PLAIN, caps=old) == ("pass", [])     # default layout
    card = {**PLAIN, "layout": "dfc", "faces": [FACE, FACE]}
    assert _check(card, caps=old) == \
        ("unsupported", ["layout 'dfc' not declared (manifest has no layouts key)"])


def test_older_manifest_mode_not_declared():
    old = _caps("0.2.16")
    assert "insteadPairings" not in old
    card, stamp = _example("faithmender_double")
    ok, reasons = _unsupported_with(_check(card, dsl=stamp, caps=old),
                                    "instead mode 'double' not declared (manifest has no insteadPairings)")
    assert ok, reasons
    flat, stamp = _example("faithmender_gain")
    assert _check(flat, dsl=stamp, caps=old) == ("pass", [])


def test_older_manifest_new_targets_not_declared():
    old = _caps("0.2.16")
    assert "copyNewTargets" not in old
    choose, stamp = _example("twincast_choose")
    ok, reasons = _unsupported_with(_check(choose, dsl=stamp, caps=old),
                                    "newTargets 'choose' not declared (manifest has no copyNewTargets)")
    assert ok, reasons
    same, stamp = _example("twincast_spell")
    assert _check(same, dsl=stamp, caps=old) == ("pass", [])


def test_older_manifest_damage_scope_not_declared():
    old = _caps("0.2.13")
    assert "damageScopes" not in old
    card, stamp = _example("tangle_fog")
    ok, reasons = _unsupported_with(_check(card, dsl=stamp, caps=old),
                                    "damageScope 'combat' not declared (manifest has no damageScopes)")
    assert ok, reasons


def test_older_manifest_skips_narrowing_keys():
    # dslAccepted / insteadTargets / pair check absent -> not applied.
    old = _caps("0.2.16")
    for key in ("dslAccepted", "insteadTargets", "insteadPairings"):
        assert key not in old
    assert _check(PLAIN, dsl="0.5", caps=old) == ("pass", [])
    fog, stamp = _example("fog_shield")
    assert _check(fog, dsl=stamp, caps=old) == ("pass", [])


def test_v06_object_target_does_not_crash_activated_shape_check():
    # 0.3.11 re-pin (D1): addManaIdentity's target is the first v06-selector object shape
    # ({"controller": ..., "of": ...}) ever produced by a pattern, not one of the legacy bare
    # strings activatedShapes enumerates. Building the exact-shape comparison must not raise
    # (it used to: TypeError, unhashable dict). R-5 (2026-11-27) stopped consulting
    # activatedShapes at all for 0.6+ stamps (O-6), so this ability now cleanly passes at 0.12
    # (test_... in test_oracle_v06.py covers that). The crash-prevention fix is still live code for
    # a pre-0.6 stamp, which this test exercises directly (0.3.11's activatedShapes has no
    # addManaIdentity entry regardless of stamp, so "unsupported" is still the correct verdict here).
    card = {"id": "g", "oracleId": "o-g", "name": "G", "types": ["Artifact"],
            "abilities": [{"kind": "activated", "costs": [{"cost": "tap"}],
                           "effects": [{"node": "addManaIdentity",
                                        "target": {"controller": "you", "of": "player"}}]}]}
    ok, reasons = _unsupported_with(_check(card, dsl="0.5"), "activated ability shape not implemented")
    assert ok, reasons


def test_v06_object_target_does_not_crash_spell_triples_check():
    # Same root cause as above (0.3.11, D2): createToken's predefined-token target is also a
    # v06-selector object, and spellTriples' exact-shape membership test must not raise either.
    # R-5 stopped consulting spellTriples for 0.6+ stamps too (O-6), so this exercises the
    # pre-0.6 path directly, same reasoning as the activated-shape test above.
    card = {"id": "g2", "oracleId": "o-g2", "name": "G2", "types": ["Sorcery"],
            "spell": {"targets": "none",
                      "effects": [{"node": "createToken", "predefined": "Treasure",
                                   "target": {"controller": "you", "of": "player"}, "count": 1}]}}
    ok, reasons = _unsupported_with(_check(card, dsl="0.5"), "not in spellTriples")
    assert ok, reasons


def test_v06_plus_stamp_skips_activated_shapes_and_spell_triples():
    # R-5 (ruling 2026-11-27, O-6): activatedShapes/spellTriples are pre-0.6 loader tables
    # (COMPILER_README 0.3.1 B1: activatedShapes covers only plain addMana). For a file stamped 0.6
    # or later, check_card must not consult either -- the same addManaIdentity/createToken-
    # predefined abilities that are "unsupported" via those tables at a pre-0.6 stamp (the two tests
    # above) must cleanly pass at 0.12, since effectNodes/schema already cover them and the real
    # engine checker (tools/engine-checkcard/) is the actual authority for 0.6+ files.
    mana_card = {"id": "g3", "oracleId": "o-g3", "name": "G3", "types": ["Artifact"],
                 "abilities": [{"kind": "activated", "costs": [{"cost": "tap"}],
                                "effects": [{"node": "addManaIdentity",
                                             "target": {"controller": "you", "of": "player"}}]}]}
    assert _check(mana_card, dsl="0.12") == ("pass", [])
    treasure_card = {"id": "g4", "oracleId": "o-g4", "name": "G4", "types": ["Sorcery"],
                     "spell": {"targets": "none",
                               "effects": [{"node": "createToken", "predefined": "Treasure",
                                            "target": {"controller": "you", "of": "player"},
                                            "count": 1}]}}
    assert _check(treasure_card, dsl="0.12") == ("pass", [])
