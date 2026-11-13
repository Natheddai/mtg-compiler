"""Draft-pattern tests (v0.2 staging). These cover proposed shapes only;
the frozen v0.1 pipeline must not import draft_patterns (see test below)."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from mtg_compiler.draft_patterns import (
    DRAFTS, get_draft, match_draft, build_draft, declared_x_variables)


def check(sentence, draft_id):
    draft, m = match_draft(sentence)
    assert draft is not None, f"no draft matched {sentence!r}"
    assert draft["id"] == draft_id, f"{sentence!r} -> {draft['id']}, want {draft_id}"
    assert draft["missingConstruct"], "draft must link its missing-node construct"
    assert draft["proposedNodeShape"], "draft must propose a node shape"
    return m


def test_D01a_variable_damage():
    # Fireball regression: "any target" is creature-or-player-or-planeswalker
    # and must never alias to the narrower targetCreature. On every branch
    # the spell envelope must equal the effect's target, or the engine will
    # not prompt for a target at all.
    cases = [
        ("~ deals X damage to any target.", "targetAny"),
        ("~ deals X damage to target creature.", "targetCreature"),
        ("~ deals X damage to target player.", "targetPlayer"),
        ("~ deals X damage to target opponent.", "targetOpponent"),
    ]
    for sentence, want in cases:
        m = check(sentence, "D01a_variable_damage")
        frag = build_draft("D01a_variable_damage", m)
        assert frag["spell"]["targets"] == want, sentence
        assert frag["spell"]["effects"][0] == {
            "node": "damage", "target": want, "amount": {"x": "X"}}
    m = check("~ deals X damage to any target.", "D01a_variable_damage")
    assert build_draft("D01a_variable_damage", m)["spell"]["effects"][0][
        "target"] != "targetCreature"


def test_D01b_variable_draw():
    # Stroke of Genius regression: the envelope must name the drawing
    # player — targets "none" would never prompt for one.
    m = check("Target player draws X cards.", "D01b_variable_draw")
    frag = build_draft("D01b_variable_draw", m)
    assert frag["spell"]["targets"] == "targetPlayer"
    assert frag["spell"]["targets"] != "none"
    assert frag == {
        "spell": {
            "targets": "targetPlayer",
            "effects": [{"node": "draw", "target": "targetPlayer",
                         "count": {"x": "X"}}],
        }
    }


def test_declared_x_variables():
    assert declared_x_variables("{X}{R}") == ["X"]
    assert declared_x_variables("{2}{U}") == []
    assert declared_x_variables("") == []
    assert declared_x_variables("{X}{X}") == ["X"]


def test_D02_kicker_cost():
    m = check("Kicker {1}{R}.", "D02_kicker_cost")
    assert build_draft("D02_kicker_cost", m) == {
        "additionalCost": {"cost": "additionalCost", "kind": "kicker",
                           "amount": "{1}{R}"}
    }
    m2 = check("Kicker {2}{G}.", "D02_kicker_cost")
    assert build_draft("D02_kicker_cost", m2)["additionalCost"]["amount"] == "{2}{G}"


def test_D02b_was_kicked():
    m = check("If ~ was kicked, draw a card.", "D02b_was_kicked")
    assert build_draft("D02b_was_kicked", m) == {
        "spell": {
            "targets": "none",
            "effects": [{"node": "draw", "target": "you", "count": 1,
                         "if": {"condition": "wasKicked"}}],
        }
    }
    m2 = check("If ~ was kicked, you gain 2 life.", "D02b_was_kicked")
    assert build_draft("D02b_was_kicked", m2)["spell"]["effects"] == [
        {"node": "gainLife", "target": "you", "amount": 2,
         "if": {"condition": "wasKicked"}}]
    # Envelope/target matching propagates from the inner v0.1 builder.
    m3 = check("If ~ was kicked, destroy target creature.", "D02b_was_kicked")
    assert build_draft("D02b_was_kicked", m3)["spell"] == {
        "targets": "targetCreature",
        "effects": [{"node": "destroy", "target": "targetCreature",
                     "if": {"condition": "wasKicked"}}]}
    # Inner text outside the v0.1 library is rejected, not guessed.
    m4 = check("If ~ was kicked, search your library.", "D02b_was_kicked")
    try:
        build_draft("D02b_was_kicked", m4)
    except ValueError:
        pass
    else:
        raise AssertionError("expected ValueError for unparseable inner")


def test_D03_protection():
    m = check("Protection from black.", "D03_protection")
    assert build_draft("D03_protection", m) == {
        "keyword": "protection",
        "ability": {"kind": "protection", "from": ["black"]},
    }
    m2 = check("Protection from red and from green.", "D03_protection")
    assert build_draft("D03_protection", m2)["ability"] == {
        "kind": "protection", "from": ["red", "green"]}


def test_D04a_fight_controlled():
    m = check("Target creature you control fights target creature you don't control.",
              "D04a_fight_controlled")
    frag = build_draft("D04a_fight_controlled", m)
    # Two-subject spell: the envelope carries the ordered target pair so
    # the engine prompts for both, in first/second order.
    assert frag["spell"]["targets"] == ["targetCreature", "targetCreature"]
    assert frag["spell"]["effects"] == [{"node": "fight",
                         "first": {"target": "targetCreature",
                                   "controller": "you"},
                         "second": {"target": "targetCreature",
                                    "controller": "notYou"}}]


def test_D04b_fight_self():
    m = check("~ fights target creature.", "D04b_fight_self")
    assert build_draft("D04b_fight_self", m)["spell"]["effects"] == [
        {"node": "fight", "first": {"target": "self"},
         "second": {"target": "targetCreature"}}]
    m2 = check("~ fights up to one target creature.", "D04b_fight_self")
    assert build_draft("D04b_fight_self", m2)["spell"]["effects"] == [
        {"node": "fight", "first": {"target": "self"},
         "second": {"target": "targetCreature"}, "upToOne": True}]


def test_D05_tap():
    m = check("Tap up to two target creatures.", "D05_tap")
    frag = build_draft("D05_tap", m)
    # Envelope always names the effect target — even multi/up-to-N — or
    # the engine would not prompt at all; count/upTo govern how many.
    assert frag["spell"]["targets"] == "targetCreature"
    assert frag["spell"]["effects"] == [
        {"node": "tap", "target": "targetCreature",
         "count": 2, "upTo": True}]
    m2 = check("Tap target creature.", "D05_tap")
    frag2 = build_draft("D05_tap", m2)
    assert frag2["spell"]["targets"] == "targetCreature"
    assert frag2["spell"]["effects"] == [
        {"node": "tap", "target": "targetCreature", "count": 1, "upTo": False}]
    m3 = check("Tap target permanent.", "D05_tap")
    frag3 = build_draft("D05_tap", m3)
    assert frag3["spell"]["targets"] == "targetPermanent"
    assert frag3["spell"]["effects"][0]["target"] == "targetPermanent"


def test_draft_library_covers_five_constructs():
    assert {d["id"] for d in DRAFTS} == {
        "D01a_variable_damage", "D01b_variable_draw", "D02_kicker_cost",
        "D02b_was_kicked", "D03_protection", "D04a_fight_controlled",
        "D04b_fight_self", "D05_tap"}
    assert {d["missingConstruct"] for d in DRAFTS} == {
        "variable_x", "additional_cost_kicker", "keyword_protection",
        "effect_fight", "effect_tap"}
    for d in DRAFTS:
        assert d["samples"] and d["openQuestions"] is not None
        get_draft(d["id"])


def test_tap_cost_vs_effect_disjoint():
    """Cost-tap and effect-tap can never be conflated.

    The v0.1 tap cost dispatches on the `cost` field, the drafted tap
    effect on the `node` field — disjoint discriminators. Each shape is
    rejected by the other's validator, and the draft shape is still
    rejected by v0.1 effect validation (isolation holds at shape level).
    """
    from mtg_compiler.validate import _validate_cost, _validate_effect
    cost_tap = {"cost": "tap"}
    m = check("Tap target creature.", "D05_tap")
    effect_tap = build_draft("D05_tap", m)["spell"]["effects"][0]
    assert set(cost_tap) == {"cost"} and set(effect_tap) >= {"node"}
    assert "node" not in cost_tap and "cost" not in effect_tap
    assert _validate_cost(cost_tap, "c") == []
    assert _validate_cost(effect_tap, "c") != []
    assert _validate_effect(cost_tap, "e") != []
    assert _validate_effect(effect_tap, "e") != []  # unknown node in v0.1


def test_pipeline_does_not_import_drafts():
    """The frozen v0.1 pipeline must stay independent of v0.2 drafts."""
    import mtg_compiler.pipeline as p
    import mtg_compiler.validate as v
    import mtg_compiler.engine_check as e
    src = (
        Path(p.__file__).read_text(encoding="utf-8")
        + Path(v.__file__).read_text(encoding="utf-8")
        + Path(e.__file__).read_text(encoding="utf-8")
    )
    assert "draft_patterns" not in src
