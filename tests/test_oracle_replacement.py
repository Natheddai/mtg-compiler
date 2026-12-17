"""ManifestOracle checks replacement bodies against the manifest's tables (O-11, ruling
2026-11-27-9665132 item 1): entryReplacements, replacesEvents, insteadNodes, insteadPairings,
insteadTargets, damageScopes, durations. Before this it passed every replacement body through."""
import copy
import json
from pathlib import Path

import pytest

from mtg_compiler.oracle_v06 import ManifestOracle

ROOT = Path(__file__).resolve().parent.parent
MANIFEST = json.loads((ROOT / "capabilities-0.3.11.json").read_text(encoding="utf-8"))


def _check(ability, dsl="0.12"):
    card = {"id": "w", "oracleId": "w", "name": "W", "types": ["Land"], "abilities": [ability]}
    return ManifestOracle(MANIFEST).check(card, dsl)


def _entry(**over):
    body = {"kind": "replacement", "replaces": {"event": "entersBattlefield", "scope": "self"},
            "instead": {"node": "enterTapped"}, "duration": "indefinite"}
    body.update(over)
    return body


MOUNTAIN = {"condition": "controls", "selector": {"of": "permanent", "subtypes": ["Mountain"],
                                                  "types": ["Land"]}, "atLeast": 1}


def test_opponents_entry_condition_is_rejected_with_a_named_reason():
    # The shape the engine checker rejected during the a81c4fc slice.
    r = _check(_entry(unless={"condition": "opponents", "atLeast": 2}))
    assert (r.supported, r.cause) == (False, "Vocabulary")
    assert r.details == ("replacement unless: condition 'opponents' is not in entryReplacements.unless.conditions",)


@pytest.mark.parametrize("ability", [
    _entry(),
    _entry(unless=MOUNTAIN),
    _entry(unless={"condition": "any", "of": [MOUNTAIN, MOUNTAIN]}),
    _entry(unless={"condition": "not", "of": MOUNTAIN}),
    _entry(instead={"node": "enterWithCounters", "kind": "p1p1", "amount": 2}),
])
def test_declared_entry_replacements_stay_supported(ability):
    assert _check(ability).supported, _check(ability).details


@pytest.mark.parametrize("ability,cause,needle", [
    (_entry(unless={"condition": "not", "of": {"condition": "reveal"}}), "Vocabulary", "condition 'reveal'"),
    (_entry(unless={"condition": "any", "of": [MOUNTAIN, {"condition": "opponents"}]}), "Vocabulary",
     "condition 'opponents'"),
    (_entry(unless={"condition": "any", "of": []}), "Parameter", "at least one"),
    (_entry(unless={"condition": "controls", "selector": {"of": "permanent", "controller": "opponent"}}),
     "Unimplemented", "selector field 'controller'"),
    (_entry(unless={"condition": "controls", "selector": {"of": "card"}}), "Unimplemented", "selector of 'card'"),
    (_entry(unless={"condition": "controls", "selector": {"of": "permanent", "subtypes": ["Nonsense"]}}),
     "Vocabulary", "selector"),
    (_entry(unless=dict(MOUNTAIN, atLeast=0)), "Parameter", "atLeast"),
    (_entry(unless=dict(MOUNTAIN, player="you")), "Structure", "key 'player'"),
    (_entry(replaces={"event": "entersBattlefield", "scope": "each"}), "Vocabulary", "scope 'each'"),  # 0.3.38 EntryRules: a scope outside scopes
    (_entry(replaces={"event": "entersBattlefield", "scope": "self", "affected": {}}), "Unimplemented",
     "replaces key 'affected'"),
    (_entry(duration="untilEndOfTurn"), "Unimplemented", "duration 'untilEndOfTurn'"),
    (_entry(**{"while": {"condition": "controlsCommander"}}), "Unimplemented", "'while'"),
    (_entry(instead={"node": "enterWithCounters", "kind": "charge", "amount": 1}), "Vocabulary", "counter kind"),
    (_entry(instead={"node": "enterWithCounters", "kind": "p1p1", "amount": 0}), "Parameter", "amount"),
    (_entry(instead={"node": "skip"}), "Vocabulary", "'skip' on 'entersBattlefield'"),  # 0.3.38 EntryRules: a node outside nodes
    ({"kind": "replacement", "replaces": {"event": "draw", "scope": "you"}, "instead": {"node": "teleport"},
      "duration": "indefinite"}, "Vocabulary", "node 'teleport'"),
    ({"kind": "replacement", "replaces": {"event": "sneeze", "scope": "you"}, "instead": {"node": "skip"},
      "duration": "indefinite"}, "Vocabulary", "event 'sneeze'"),
    ({"kind": "replacement", "replaces": {"event": "lifeGain", "scope": "you"},
      "instead": {"node": "draw", "amount": 1}, "duration": "indefinite"}, "Unimplemented", "'draw' on 'lifeGain'"),
    ({"kind": "replacement", "replaces": {"event": "draw", "scope": "you"},
      "instead": {"node": "gainLife", "mode": "double"}, "duration": "indefinite"}, "Unimplemented",
     "'gainLife' on 'draw'"),
    ({"kind": "replacement", "replaces": {"event": "damage", "scope": "you"},
      "instead": {"node": "gainLife", "mode": "double"}, "duration": "indefinite"}, "Unimplemented",
     "mode 'double'"),
    ({"kind": "replacement", "replaces": {"event": "damage", "scope": "you"},
      "instead": {"node": "preventDamage", "amount": 1, "target": "targetPlayer"}, "duration": "indefinite"},
     "Unimplemented", "target 'targetPlayer'"),
    ({"kind": "replacement", "replaces": {"event": "damage", "scope": "you", "damageScope": "noncombat"},
      "instead": {"node": "skip"}, "duration": "indefinite"}, "Vocabulary", "damageScope"),
    ({"kind": "replacement", "replaces": {"event": "draw", "scope": "you"}, "instead": {"node": "skip"},
      "duration": "indefinite", "unless": MOUNTAIN}, "Unimplemented", "'unless'"),
    ({"kind": "replacement", "instead": {"node": "skip"}, "duration": "indefinite"}, "Structure", "replaces"),
])
def test_undeclared_replacement_bodies_are_rejected(ability, cause, needle):
    r = _check(ability)
    assert (r.supported, r.cause) == (False, cause), r
    assert any(needle in d for d in r.details), r.details


def test_entry_replacements_need_the_manifest_since_stamp():
    r = _check(_entry(), dsl="0.10")
    assert (r.supported, r.cause) == (False, "Vocabulary")
    assert "0.11" in r.details[0]


def test_the_tables_are_read_from_the_manifest_not_hard_coded():  # C3
    m = copy.deepcopy(MANIFEST)
    m["entryReplacements"]["unless"]["conditions"].remove("controls")
    card = {"id": "w", "oracleId": "w", "name": "W", "types": ["Land"], "abilities": [_entry(unless=MOUNTAIN)]}
    assert not ManifestOracle(m).check(card, "0.12").supported
