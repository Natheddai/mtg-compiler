"""tools/blocker_triage.py (ruling 2026-11-27-a81c4fc item 1): every blocker of every deck card that is not
fully supported, split into compiler-only (the manifest already declares the shape) and engine gap.

The split is hand-classified data (data/blocker_triage.json), so these tests pin what keeps it honest: no
blocker goes unclassified, no stale entry stays, every compiler-only claim has a witness card the manifest
oracle accepts, and its manifest and readme citations exist.
"""

import copy
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

from blocker_triage import (TriageError, build_triage, check_capabilities, check_free_wins, load_inputs,  # noqa: E402
                            load_oracle,
                            normalize_phrase, render_md, triage_json)

REPORT, TRIAGE, MANIFEST, SCHEMA, README = load_inputs(ROOT)


def _report(cards: dict) -> dict:
    return {"cards": {n: {"fullySupported": False, "compilerVerdict": None, "compilerReason": None,
                          "checkerVerdict": None, **c} for n, c in cards.items()},
            "decks": {"d": {"names": sorted(cards)}}}


CAPS = {"only": {"class": "compiler-only"},
        "gapA": {"class": "engine-gap", "title": "A", "proposedNodeShape": {"node": "a"}},
        "gapB": {"class": "engine-gap", "title": "B", "proposedNodeShape": {"node": "b"}}}


@pytest.mark.parametrize("raw,want", [
    ("{T}: Add {R} or {W}.", "{T}: add {M} or {M}."),
    ("{T}: Add {R}{G}.", "{T}: add {M}."),
    ("{1}{R/W}, {Q}: Attacking creatures get +1/+0 until end of turn.",
     "{H}, {Q}: attacking creatures get +N/+N until end of turn."),
    ("{2}, {T}, Sacrifice this artifact: Draw two cards.", "{M}, {T}, sacrifice ~: draw N cards."),
    ("needs intrinsic mana, CR 305.6", "needs intrinsic mana, CR 305.6"),
])
def test_normalize_phrase(raw, want):
    assert normalize_phrase(raw) == want


def test_groups_count_cards_and_split_one_away_lists():
    triage = {"capabilities": CAPS,
              "phrases": {"draw N cards.": ["only"], "x.": ["gapA"], "y.": ["gapB"]}}
    report = _report({"One": {"residue": ["Draw two cards."]},
                      "Two": {"residue": ["Draw three cards.", "X."]},
                      "Three": {"residue": ["X.", "Y."]}})
    out = build_triage(report, triage)
    draw = next(g for g in out["groups"] if g["phrase"] == "draw N cards.")
    assert (draw["count"], draw["cards"], draw["class"]) == (2, ["One", "Two"], "compiler-only")
    assert out["oneCompilerOnlyGroupAway"] == [{"card": "One", "group": "draw N cards."}]
    # "Two" needs one engine gap plus compiler-only work; "Three" needs two gaps.
    assert out["oneEngineGapAway"] == [{"card": "Two", "gap": "gapA", "alsoNeedsCompilerWork": True}]
    gap_a = next(g for g in out["engineGaps"] if g["id"] == "gapA")
    assert (gap_a["cardsBlocked"], gap_a["cardsUnblocked"]) == (["Three", "Two"], ["Two"])


def test_a_card_with_no_residue_is_still_triaged():
    triage = {"capabilities": CAPS, "phrases": {"no residue: checker fail": ["gapA"]}}
    report = _report({"Halberd": {"residue": [], "compilerVerdict": "supported", "checkerVerdict": "fail"}})
    assert build_triage(report, triage)["oneEngineGapAway"][0]["card"] == "Halberd"


def test_an_unclassified_blocker_fails_loudly():
    with pytest.raises(TriageError, match="unclassified.*mystery"):
        build_triage(_report({"M": {"residue": ["Mystery."]}}), {"capabilities": CAPS, "phrases": {}})


def test_a_stale_entry_fails_loudly():
    triage = {"capabilities": CAPS, "phrases": {"x.": ["gapA"], "gone.": ["gapB"]}}
    with pytest.raises(TriageError, match="stale.*gone"):
        build_triage(_report({"M": {"residue": ["X."]}}), triage)


def test_an_engine_gap_without_a_proposed_shape_fails():
    bad = {"capabilities": {"g": {"class": "engine-gap", "title": "G"}}, "phrases": {}}
    with pytest.raises(TriageError, match="proposedNodeShape"):
        check_capabilities(bad, MANIFEST, SCHEMA, README)


def test_a_compiler_only_claim_the_manifest_rejects_fails():
    # A triggered poison-counter effect is not implemented (`addCounters.kind.implemented` lacks poison; p1p1 and hone
    # joined triggers at 0.3.37): claiming it compiler-only must not pass.
    witness = {"id": "w", "oracleId": "w", "name": "W", "types": ["Creature"], "power": 1, "toughness": 1,
               "abilities": [{"kind": "triggered", "trigger": {"on": "entersBattlefield", "source": {"self": True}},
                              "effects": [{"node": "addCounters", "kind": "poison", "count": 1,
                                           "target": {"self": True}}]}]}
    bad = {"capabilities": {"c": {"class": "compiler-only", "manifest": ["v06.effects.addCounters"],
                                  "readme": "Manifest keys added in 0.2.19", "witness": witness}},
           "phrases": {}}
    with pytest.raises(TriageError, match="rejected"):
        check_capabilities(bad, MANIFEST, SCHEMA, README)


def test_committed_classification_is_sound():
    check_capabilities(TRIAGE, MANIFEST, SCHEMA, README)
    used = {c for ids in TRIAGE["phrases"].values() for c in ids}
    compiler_only = {k for k, v in TRIAGE["capabilities"].items() if v["class"] == "compiler-only"}
    assert set(TRIAGE["capabilities"]) - compiler_only <= used, "unused engine-gap capability"


def test_committed_outputs_match_a_fresh_run():
    out = build_triage(REPORT, TRIAGE)
    assert (ROOT / "output/v06/blocker-triage.json").read_text(encoding="utf-8") == triage_json(out)
    assert (ROOT / "output/v06/blocker-triage.md").read_text(encoding="utf-8") == render_md(out, TRIAGE)


def test_committed_scope_is_all_four_decks():
    # Ruling 2026-12-04-cb453d1: Slow Samurai is triaged with the other three (O-23).
    assert sorted(TRIAGE["decks"]) == sorted(REPORT["decks"]) == ["dain", "frodo", "slow_samurai", "vrondiss"]
    out = build_triage(REPORT, TRIAGE)
    unsupported = {n for d in REPORT["decks"].values() for n in d["names"] if not REPORT["cards"][n]["fullySupported"]}
    assert out["cardsNotFullySupported"] == len(unsupported)


def test_committed_classification_still_bites_on_four_decks():
    phrases = dict(TRIAGE["phrases"])
    dropped = "no more than one creature can attack ~ each combat."  # a Slow Samurai-only blocker (The Eternal Wanderer)
    del phrases[dropped]
    with pytest.raises(TriageError, match="unclassified.*no more than one creature can attack"):
        build_triage(REPORT, {**TRIAGE, "phrases": phrases})
    stale = {**TRIAGE["phrases"], "a phrase no deck card has.": ["planeswalker"]}
    with pytest.raises(TriageError, match="stale.*a phrase no deck card has"):
        build_triage(REPORT, {**TRIAGE, "phrases": stale})
    three = {**TRIAGE, "decks": ["dain", "frodo", "vrondiss"]}
    with pytest.raises(TriageError, match="stale.*no more than one creature can attack"):
        build_triage(REPORT, three)


def test_an_unimplemented_entry_condition_is_not_accepted_as_compiler_only():
    # The manifest's entryReplacements.unless.selectorFields does not list `colors` (`opponents`, the witness here
    # until engine 0.3.38, is listed since).
    # The triage tool has no check of its own: the reason is ManifestOracle's (O-11).
    witness = {"id": "w", "oracleId": "w", "name": "W", "types": ["Land"], "abilities": [
        {"kind": "replacement", "replaces": {"event": "entersBattlefield", "scope": "self"},
         "instead": {"node": "enterTapped"}, "duration": "indefinite",
         "unless": {"condition": "controls", "selector": {"of": "permanent", "colors": ["W"]}}}]}
    bad = {"capabilities": {"c": {"class": "compiler-only", "manifest": ["entryReplacements.unless"],
                                  "readme": "Engine 0.3.10 slice C1", "witness": witness}},
           "phrases": {}}
    with pytest.raises(TriageError, match="rejected.*selector field 'colors' is not in entryReplacements"):
        check_capabilities(bad, MANIFEST, SCHEMA, README)


# Ruling 2026-12-05-b9fede7 item 3: a free win ("would unblock card X") is checked on the whole card, not only
# its witness phrase. The miss it guarded: Sky-Blessed and Sunblade Samurai are Enchantment Creatures, which the
# 0.3.32 manifest could not load; since 0.3.33 they load, so the check is pinned with a type set that still fails
# (an `alone` type with another) and with the old manifest.
def _free_win(name: str) -> dict:
    return {"allBlockersCompilerOnly": [{"card": name, "groups": ["x"], "capabilities": ["only"]}]}


def test_a_free_win_whose_type_line_does_not_load_fails_loudly():
    oracle = {"Kindred Bolt": {"name": "Kindred Bolt", "type_line": "Kindred Instant — Samurai"}}
    with pytest.raises(TriageError, match="Kindred Bolt: free win claimed, but its type line"):
        check_free_wins(_free_win("Kindred Bolt"), oracle, MANIFEST, SCHEMA)
    oracle = {"Artifact Bolt": {"name": "Artifact Bolt", "type_line": "Artifact Instant"}}
    with pytest.raises(TriageError, match="Artifact Bolt: free win claimed.*'Instant' loads only alone"):
        check_free_wins(_free_win("Artifact Bolt"), oracle, MANIFEST, SCHEMA)


def test_a_free_win_with_one_loadable_type_passes():
    oracle = {"One-Type Samurai": {"name": "One-Type Samurai", "type_line": "Creature — Human Samurai"}}
    check_free_wins(_free_win("One-Type Samurai"), oracle, MANIFEST, SCHEMA)


def test_a_free_win_with_no_oracle_entry_fails_loudly():
    with pytest.raises(TriageError, match="no oracle entry"):
        check_free_wins(_free_win("Nowhere"), {}, MANIFEST, SCHEMA)


def test_the_two_samurai_from_the_deck_oracle_would_have_been_caught_by_a_one_type_manifest():
    oracle = load_oracle(ROOT)
    old = copy.deepcopy(MANIFEST)
    del old["v06"]["cardTypeSets"]                 # as before 0.3.33
    for name in ("Sky-Blessed Samurai", "Sunblade Samurai"):
        with pytest.raises(TriageError, match="does not load"):
            check_free_wins(_free_win(name), oracle, old, SCHEMA)
        check_free_wins(_free_win(name), oracle, MANIFEST, SCHEMA)   # and since 0.3.33 they load


def test_committed_free_wins_pass_the_whole_card_check():
    check_free_wins(build_triage(REPORT, TRIAGE), load_oracle(ROOT), MANIFEST, SCHEMA)
