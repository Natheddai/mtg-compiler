"""Per-pattern tests: every pattern ID has at least one test + sample cards."""

import sys
import pytest

from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from mtg_compiler.normalize import strip_reminder_text, substitute_tilde, split_sentences
from mtg_compiler.patterns import match_pattern, build_from_match, parse_text


def test_tilde_substitution():
    assert substitute_tilde("When Rune Mare enters the battlefield, draw a card.",
                            "Rune Mare") == "When ~ enters the battlefield, draw a card."


def test_reminder_strip_keeps_keyword():
    # Reminder text is removed; split_sentences() re-adds the terminator.
    assert strip_reminder_text("Flying (This creature can't be blocked except by creatures with flying or reach.)") == "Flying"
    assert split_sentences(strip_reminder_text("Flying (reminder.)")) == ["Flying."]


def test_sentence_split():
    s = split_sentences("Draw a card. Draw a card.")
    assert s == ["Draw a card.", "Draw a card."]


def check(sentence, pid, fragment_key):
    pat, m = match_pattern(sentence)
    assert pat is not None, f"no pattern for {sentence!r}"
    assert pat["id"] == pid, f"{sentence!r} matched {pat['id']}, want {pid}"
    frag = build_from_match(pid, m, sentence)
    assert fragment_key in frag


def test_P001(): check("{T}: Add {W}.", "P001_land_mana", "ability")
def test_P002a(): check("Draw two cards.", "P002_draw_spell", "spell")
def test_P002b(): check("Draw a card.", "P002_draw_spell", "spell")
def test_P003(): check("Destroy target creature.", "P003_destroy", "spell")
def test_P004(): check("Counter target spell.", "P004_counter", "spell")
def test_P005(): check("You gain 3 life.", "P005_gainlife_spell", "spell")
def test_P006(): check("When ~ enters the battlefield, draw a card.", "P006_etb_draw", "ability")
def test_P007(): check("When ~ dies, draw a card.", "P007_dies_draw", "ability")
def test_P008(): check("When ~ leaves the battlefield, draw a card.", "P008_leaves_draw", "ability")
def test_P009(): check("Whenever ~ attacks, draw a card.", "P009_attacks_draw", "ability")
def test_P010(): check("Whenever ~ deals damage, draw a card.", "P010_dealsdamage_draw", "ability")
def test_P011(): check("At the beginning of each upkeep, you gain 1 life.", "P011_upkeep_gain", "ability")
def test_P012(): check("At the beginning of each end step, draw a card.", "P012_endstep_draw", "ability")
def test_P013(): check("Whenever you draw a card, you gain 1 life.", "P013_draw_gain", "ability")
def test_P014(): check("Other creatures you control get +1/+1.", "P014_anthem", "ability")
def test_P015():
    check("When ~ enters the battlefield, if you control a Bear, draw a card.",
          "P015_intervening_controls", "ability")
def test_P016():
    check("Whenever ~ attacks, draw a card at end of turn.", "P016_delayed_endstep", "ability")
def test_P017(): check("Each opponent loses 2 life.", "P017_lose_life_opponents", "spell")
def test_P018(): check("~ deals 3 damage to any target.", "P018_damage_spell", "spell")
def test_P019(): check("Create a 1/1 Goblin creature token.", "P019_token", "spell")
def test_P020(): check("Put a +1/+1 counter on target creature.", "P020_counters", "spell")
def test_P021(): check("Return target creature to its owner's hand.", "P021_movezone", "spell")
def test_P023(): check("Creatures you control get +1/+1 until end of turn.", "P023_until_eot_team", "ability")
def test_P024(): check("Creatures you control get +1/+1.", "P024_anthem_yours", "ability")


def test_modal_detected():
    pat, _ = match_pattern("Choose one —")
    assert pat and pat["id"] == "P022_modal"


def test_multi_sentence_parse():
    abs_, spell, modes, residue, missing = parse_text(
        "At the beginning of each end step, draw a card. Whenever you draw a card, you gain 1 life.")
    assert not residue and len(abs_) == 2


def test_P018_02_never_aliases_any_target():
    # v0.2 review rule: "any target" is its own targeting class and the
    # spell envelope must equal the effect's target.
    cases = [
        ("~ deals 3 damage to any target.", "targetAny"),
        ("~ deals 3 damage to target creature.", "targetCreature"),
        ("~ deals 3 damage to target player.", "targetPlayer"),
        ("~ deals 3 damage to target opponent.", "targetOpponent"),
    ]
    for text, want in cases:
        pat, m = match_pattern(text, dsl="0.2")
        assert pat and pat["id"] == "P018_damage_spell", text
        frag = build_from_match("P018_damage_spell", m, text, dsl="0.2")
        assert frag == {"spell": {"targets": want, "effects": [
            {"node": "damage", "target": want, "amount": 3}]}}, text


def test_P018_01_keeps_legacy_alias():
    # Frozen legacy contract: "any target" aliases to targetCreature and
    # targeted-player damage ships with targets "none".
    pat, m = match_pattern("~ deals 3 damage to any target.")
    assert pat and pat["id"] == "P018_damage_spell"
    frag = build_from_match("P018_damage_spell", m, "~ deals 3 damage to any target.")
    assert frag == {"spell": {"targets": "targetCreature", "effects": [
        {"node": "damage", "target": "targetCreature", "amount": 3}]}}


def test_P025_destroy_all():
    pat, m = match_pattern("Destroy all creatures.", dsl="0.2")
    assert pat and pat["id"] == "P025_destroy_all"
    frag = build_from_match("P025_destroy_all", m, "Destroy all creatures.", dsl="0.2")
    assert frag == {"spell": {"targets": "none", "effects": [
        {"node": "destroyAll", "target": "eachCreature"}]}}
    # Not reachable on the frozen 0.1 contract: still a missing construct.
    assert match_pattern("Destroy all creatures.")[0] is None
    from mtg_compiler.patterns import match_missing as _mm
    assert _mm("Destroy all creatures.")["construct"] == "effect_destroy_all"
    assert _mm("Destroy all creatures.", dsl="0.2") is None


def test_P026_commander_trigger():
    s = "When ~ enters the battlefield, if you control your commander, draw a card."
    pat, m = match_pattern(s, dsl="0.2")
    assert pat and pat["id"] == "P026_commander_trigger", pat
    frag = build_from_match("P026_commander_trigger", m, s, dsl="0.2")
    assert frag == {"ability": {
        "kind": "triggered",
        "trigger": {"on": "entersBattlefield", "scope": "self"},
        "interveningIf": {"condition": "controlsCommander"},
        "effects": [{"node": "draw", "target": "you", "count": 1}]}}
    # The 0.1 contract keeps commander gating missing (M05 preempts P015's
    # over-broad permanent match inside the pipeline).
    from mtg_compiler.patterns import match_missing as _mm
    assert _mm(s)["construct"] == "condition_commander"
    assert _mm(s, dsl="0.2") is None
    # "a commander" means any commander you control, which controlsCommander
    # ("their designated commander") cannot say: no pattern claims it (C8).
    for loose in ("a commander", "an commander"):
        text = f"When ~ enters the battlefield, if you control {loose}, draw a card."
        for v in ("0.2", "0.5"):
            assert match_pattern(text, dsl=v)[0] is None, (loose, v)
        pa, _, _, residue, _ = parse_text(text, "0.5")
        assert pa == [] and residue == [text]
    # Commander-gated SPELLS have no v0.2 shape: claimed by no pattern.
    assert match_pattern(
        "If you control a commander, counter target spell.", dsl="0.2")[0] is None


def test_missing_x_flagged():
    from mtg_compiler.patterns import match_missing
    assert match_missing("Fireball deals X damage to any target.")["construct"] == "variable_x"
    assert match_missing("Kicker {1}{R}.")["construct"] == "additional_cost_kicker"
    assert match_missing("If ~ would die, exile it instead.")["construct"] == "replacement_effect"
    assert match_missing("Protection from red.")["construct"] == "keyword_protection"


def test_P027_replacement_dies_exile():
    s = "If ~ would die, exile it instead."
    pat, m = match_pattern(s, dsl="0.2")
    assert pat and pat["id"] == "P027_replacement_dies_exile", pat
    frag = build_from_match("P027_replacement_dies_exile", m, s, dsl="0.2")
    assert frag == {"ability": {
        "kind": "replacement",
        "replaces": {"event": "dies", "scope": "self"},
        "instead": {"node": "moveZone", "destination": "exile"},
        "duration": "indefinite"}}
    # The 0.1 contract keeps the sentence missing (M04 preempts it there).
    from mtg_compiler.patterns import match_missing as _mm
    assert _mm(s)["construct"] == "replacement_effect"
    assert _mm(s, dsl="0.2") is None
    # Not reachable on the frozen 0.1 contract.
    assert match_pattern(s)[0] is None


# ------------------------------------------------------------------ entry replacements (0.11, ruling ed6c0e2)

def test_P029_enters_tapped_plain():
    # "This land enters tapped." (Cinder Glade, Clifftop Retreat's own corpus wording) and the
    # longer "enters the battlefield tapped" (older template, still attested) both match.
    for s in ("This land enters tapped.", "~ enters tapped.", "~ enters the battlefield tapped."):
        pat, m = match_pattern(s, dsl="0.11")
        assert pat and pat["id"] == "P029_enters_tapped", (s, pat)
        frag = build_from_match("P029_enters_tapped", m, s, dsl="0.11")
        assert frag == {"ability": {
            "kind": "replacement",
            "replaces": {"event": "entersBattlefield", "scope": "self"},
            "instead": {"node": "enterTapped"},
            "duration": "indefinite"}}
    # Not reachable before 0.11 (no entersBattlefield replacement vocabulary).
    assert match_pattern("This land enters tapped.", dsl="0.10")[0] is None


def test_P030_battleland():
    s = "This land enters tapped unless you control two or more basic lands."  # Cinder Glade
    pat, m = match_pattern(s, dsl="0.11")
    assert pat and pat["id"] == "P030_battleland", pat
    frag = build_from_match("P030_battleland", m, s, dsl="0.11")
    assert frag == {"ability": {
        "kind": "replacement",
        "replaces": {"event": "entersBattlefield", "scope": "self"},
        "instead": {"node": "enterTapped"},
        "duration": "indefinite",
        "unless": {"condition": "controls",
                   "selector": {"of": "permanent", "types": ["Land"], "supertypes": ["Basic"]},
                   "atLeast": 2}}}
    assert match_pattern("This land enters the battlefield tapped unless you control two or more basic lands.",
                          dsl="0.11")[0]["id"] == "P030_battleland"
    # Narrowest match: "basic" is required -- "two or more lands" is a different, unsupported shape.
    assert match_pattern("This land enters tapped unless you control two or more lands.", dsl="0.11")[0] is None
    assert match_pattern(s, dsl="0.10")[0] is None


def test_P031_checkland():
    s = "This land enters tapped unless you control a Mountain or a Forest."
    pat, m = match_pattern(s, dsl="0.11")
    assert pat and pat["id"] == "P031_checkland", pat
    frag = build_from_match("P031_checkland", m, s, dsl="0.11")
    assert frag == {"ability": {
        "kind": "replacement",
        "replaces": {"event": "entersBattlefield", "scope": "self"},
        "instead": {"node": "enterTapped"},
        "duration": "indefinite",
        "unless": {"condition": "any", "of": [
            {"condition": "controls", "selector": {"of": "permanent", "types": ["Land"], "subtypes": ["Mountain"]},
             "atLeast": 1},
            {"condition": "controls", "selector": {"of": "permanent", "types": ["Land"], "subtypes": ["Forest"]},
             "atLeast": 1},
        ]}}}
    assert match_pattern(s, dsl="0.10")[0] is None


def test_P032_fastland():
    s = "This land enters tapped unless you control two or fewer other lands."
    pat, m = match_pattern(s, dsl="0.11")
    assert pat and pat["id"] == "P032_fastland", pat
    frag = build_from_match("P032_fastland", m, s, dsl="0.11")
    assert frag == {"ability": {
        "kind": "replacement",
        "replaces": {"event": "entersBattlefield", "scope": "self"},
        "instead": {"node": "enterTapped"},
        "duration": "indefinite",
        "unless": {"condition": "not", "of": {
            "condition": "controls", "selector": {"of": "permanent", "types": ["Land"], "other": True},
            "atLeast": 3}}}}
    assert match_pattern(s, dsl="0.10")[0] is None


def test_P033_enters_with_counters():
    s = "~ enters with two +1/+1 counters on it."
    pat, m = match_pattern(s, dsl="0.11")
    assert pat and pat["id"] == "P033_enters_with_counters", pat
    frag = build_from_match("P033_enters_with_counters", m, s, dsl="0.11")
    assert frag == {"ability": {
        "kind": "replacement",
        "replaces": {"event": "entersBattlefield", "scope": "self"},
        "instead": {"node": "enterWithCounters", "kind": "p1p1", "amount": 2},
        "duration": "indefinite"}}
    assert match_pattern("~ enters the battlefield with two +1/+1 counters on it.",
                          dsl="0.11")[0]["id"] == "P033_enters_with_counters"
    # Fixed counts only: an X-based count has no DSL slot (C4) and stays unmatched, not guessed.
    assert match_pattern("~ enters with X +1/+1 counters on it.", dsl="0.11")[0] is None
    assert match_pattern(s, dsl="0.10")[0] is None


# ------------------------------------------------------------------ commander mana / Treasure (0.12, ruling ed6c0e2)

def test_P034_commander_mana():
    s = "{T}: Add one mana of any color in your commander's color identity."
    pat, m = match_pattern(s, dsl="0.12")
    assert pat and pat["id"] == "P034_commander_mana", pat
    frag = build_from_match("P034_commander_mana", m, s, dsl="0.12")
    assert frag == {"ability": {
        "kind": "activated",
        "costs": [{"cost": "tap"}],
        "effects": [{"node": "addManaIdentity", "target": {"controller": "you", "of": "player"}}]}}
    # Not reachable before 0.12 (addManaIdentity has no slot in earlier contracts).
    assert match_pattern(s, dsl="0.11")[0] is None


def test_P035_treasure_token():
    s = "Create a Treasure token."
    pat, m = match_pattern(s, dsl="0.12")
    assert pat and pat["id"] == "P035_treasure_token", pat
    frag = build_from_match("P035_treasure_token", m, s, dsl="0.12")
    assert frag == {"spell": {"targets": "none", "effects": [
        {"node": "createToken", "predefined": "Treasure",
         "target": {"controller": "you", "of": "player"}, "count": 1}]}}
    s2 = "Create two Treasure tokens."
    pat2, m2 = match_pattern(s2, dsl="0.12")
    frag2 = build_from_match("P035_treasure_token", m2, s2, dsl="0.12")
    assert frag2["spell"]["effects"][0]["count"] == 2
    assert match_pattern(s, dsl="0.11")[0] is None


# ------------------------------------------------------------- Equipment / Sol Ring (0.6-0.7, ruling 2026-11-27-4f99abb)

def test_P036_equip():
    s = "Equip {2}."
    pat, m = match_pattern(s, dsl="0.6")
    assert pat and pat["id"] == "P036_equip", pat
    frag = build_from_match("P036_equip", m, s, dsl="0.6")
    assert frag == {"ability": {"kind": "keyword", "keyword": "equip",
                                 "costs": [{"cost": "mana", "amount": "{2}"}]}}
    # A compound cost is carried through verbatim, same as the simple case.
    s2 = "Equip {1}{R}."
    pat2, m2 = match_pattern(s2, dsl="0.6")
    frag2 = build_from_match("P036_equip", m2, s2, dsl="0.6")
    assert frag2["ability"]["costs"] == [{"cost": "mana", "amount": "{1}{R}"}]
    # Not reachable before 0.6 (equip/"equipped creature" statics load only from v0.6+ files).
    assert match_pattern(s, dsl="0.5")[0] is None


def test_P037_equipped_pt():
    s = "Equipped creature gets +2/+2."
    pat, m = match_pattern(s, dsl="0.6")
    assert pat and pat["id"] == "P037_equipped_pt", pat
    frag = build_from_match("P037_equipped_pt", m, s, dsl="0.6")
    assert frag == {"ability": {
        "kind": "static", "static": "modifyPT",
        "affected": {"of": "permanent", "relation": "host"},
        "duration": "indefinite", "power": 2, "toughness": 2}}
    assert match_pattern(s, dsl="0.5")[0] is None


def test_P038_equipped_keyword():
    s = "Equipped creature has trample and lifelink."
    pat, m = match_pattern(s, dsl="0.6")
    assert pat and pat["id"] == "P038_equipped_keyword", pat
    frag = build_from_match("P038_equipped_keyword", m, s, dsl="0.6")
    assert frag == {"abilities": [
        {"kind": "static", "static": "grantKeyword",
         "affected": {"of": "permanent", "relation": "host"},
         "duration": "indefinite", "keyword": "trample"},
        {"kind": "static", "static": "grantKeyword",
         "affected": {"of": "permanent", "relation": "host"},
         "duration": "indefinite", "keyword": "lifelink"},
    ]}


def test_P038_equipped_keyword_single():
    s = "Equipped creature has indestructible."
    pat, m = match_pattern(s, dsl="0.6")
    frag = build_from_match("P038_equipped_keyword", m, s, dsl="0.6")
    assert frag == {"abilities": [
        {"kind": "static", "static": "grantKeyword",
         "affected": {"of": "permanent", "relation": "host"},
         "duration": "indefinite", "keyword": "indestructible"}]}


def test_P038_equipped_keyword_ungrantable_keyword_builds_nothing():
    # Trailblazer's Boots: landwalk isn't in keywords.KEYWORD_PHRASES / the manifest's grantable
    # keyword list. The sentence still matches P038's regex (it's a real "Equipped creature has
    # ...." line) -- this is a build-time rejection, not a regex-level one, so it belongs here
    # rather than in test_pattern_audit.py's NEGATIVE_CASES (which is strictly regex-overmatch).
    # C4: never emit a partial/guessed grant -- build_from_match returns {}, and parse_sentences'
    # existing residue fallback (neither "ability"/"abilities"/"spell" in frag) takes it from there.
    s = "Equipped creature has nonbasic landwalk."
    pat, m = match_pattern(s, dsl="0.6")
    assert pat and pat["id"] == "P038_equipped_keyword", pat
    assert build_from_match("P038_equipped_keyword", m, s, dsl="0.6") == {}


def test_P039_equipped_pt_and_keyword():
    s = "Equipped creature gets +2/+2 and has trample."
    pat, m = match_pattern(s, dsl="0.6")
    assert pat and pat["id"] == "P039_equipped_pt_and_keyword", pat
    frag = build_from_match("P039_equipped_pt_and_keyword", m, s, dsl="0.6")
    assert frag == {"abilities": [
        {"kind": "static", "static": "modifyPT",
         "affected": {"of": "permanent", "relation": "host"},
         "duration": "indefinite", "power": 2, "toughness": 2},
        {"kind": "static", "static": "grantKeyword",
         "affected": {"of": "permanent", "relation": "host"},
         "duration": "indefinite", "keyword": "trample"},
    ]}


def test_P039_two_keywords():
    # Shadowspear's real text: both a PT bonus and two keywords in one sentence.
    s = "Equipped creature gets +1/+1 and has trample and lifelink."
    pat, m = match_pattern(s, dsl="0.6")
    frag = build_from_match("P039_equipped_pt_and_keyword", m, s, dsl="0.6")
    assert [a["keyword"] for a in frag["abilities"] if a["static"] == "grantKeyword"] == \
        ["trample", "lifelink"]
    assert frag["abilities"][0] == {
        "kind": "static", "static": "modifyPT",
        "affected": {"of": "permanent", "relation": "host"},
        "duration": "indefinite", "power": 1, "toughness": 1}


def test_P039_ungrantable_keyword_emits_neither_pt_nor_keyword():
    # Commander's Plate's real text: matches P039's regex (a real "+N/+M and has ..." line), but
    # "protection from ..." isn't grantable. C4 (never emit a partial ability set): the PT bonus
    # must NOT be emitted on its own either -- build_from_match returns {} for the whole sentence,
    # same build-time-vs-regex-level distinction as test_P038_equipped_keyword_ungrantable_keyword_builds_nothing.
    s = ("Equipped creature gets +3/+3 and has protection from each color that's not in "
         "your commander's color identity.")
    pat, m = match_pattern(s, dsl="0.6")
    assert pat and pat["id"] == "P039_equipped_pt_and_keyword", pat
    assert build_from_match("P039_equipped_pt_and_keyword", m, s, dsl="0.6") == {}


def test_P040_sol_ring_two_colorless():
    s = "{T}: Add {C}{C}."
    pat, m = match_pattern(s, dsl="0.7")
    assert pat and pat["id"] == "P040_sol_ring_two_colorless", pat
    frag = build_from_match("P040_sol_ring_two_colorless", m, s, dsl="0.7")
    assert frag == {"ability": {
        "kind": "activated", "costs": [{"cost": "tap"}],
        "effects": [{"node": "addMana", "color": "C", "amount": 2,
                     "target": {"controller": "you", "of": "player"}}]}}
    # addMana amount/orColors has no manifest slot before 0.7.
    assert match_pattern(s, dsl="0.6")[0] is None




def _activated(sentence, pid, dsl="0.12"):
    pat, m = match_pattern(sentence, dsl=dsl)
    assert pat and pat["id"] == pid, pat
    return build_from_match(pid, m, sentence, dsl=dsl)


@pytest.mark.parametrize("sentence,costs,count", [
    ("{3}, {T}: Draw a card.", [{"cost": "mana", "amount": "{3}"}, {"cost": "tap"}], 1),
    ("Sacrifice this artifact: Draw a card.", [{"cost": "sacrifice", "selector": {"self": True}}], 1),
    ("{2}, {T}, Sacrifice this artifact: Draw two cards.",
     [{"cost": "mana", "amount": "{2}"}, {"cost": "tap"},
      {"cost": "sacrifice", "selector": {"self": True}}], 2),
    ("{1}{R}, {T}, Sacrifice this land: Draw a card.",
     [{"cost": "mana", "amount": "{1}{R}"}, {"cost": "tap"},
      {"cost": "sacrifice", "selector": {"self": True}}], 1),
])
def test_P041_activated_draw(sentence, costs, count):
    assert _activated(sentence, "P041_activated_draw") == {"ability": {
        "kind": "activated", "costs": costs,
        "effects": [{"node": "draw", "target": {"controller": "you", "of": "player"}, "count": count}]}}
    # gated: live and earlier stamps are unchanged.
    assert match_pattern(sentence, dsl="0.11")[0] is None


@pytest.mark.parametrize("sentence", [
    "{T}, Sacrifice a creature: Draw a card.",       # sacrifices something else
    "{T}, Discard a card: Draw a card.",             # cost kind with no handling here
    "{T}, {T}: Draw a card.",                        # repeated cost
    "{1}, {2}: Draw a card.",                        # two mana costs
])
def test_P041_unrepresentable_cost_list_builds_nothing(sentence):
    pat, m = match_pattern(sentence, dsl="0.12")
    assert pat is None or build_from_match(pat["id"], m, sentence, dsl="0.12") == {}


TEAM = {"controller": "you", "mode": "each", "of": "permanent", "types": ["Creature"]}


@pytest.mark.parametrize("sentence,cost,target,power,toughness", [
    ("{3}{W}: Creatures you control get +1/+1 until end of turn.", "{3}{W}", TEAM, 1, 1),
    ("{R}: This creature gets +1/+0 until end of turn.", "{R}", {"self": True}, 1, 0),
    ("{B}: ~ gets +0/+2 until end of turn.", "{B}", {"self": True}, 0, 2),
])
def test_P042_activated_pump(sentence, cost, target, power, toughness):
    assert _activated(sentence, "P042_activated_pump") == {"ability": {
        "kind": "activated", "costs": [{"cost": "mana", "amount": cost}],
        "effects": [{"node": "pump", "target": target, "power": power, "toughness": toughness,
                     "duration": "untilEndOfTurn"}]}}
    assert match_pattern(sentence, dsl="0.11")[0] is None


@pytest.mark.parametrize("sentence,cost,target,keyword", [
    ("{R}: This creature gains first strike until end of turn.", "{R}", {"self": True}, "first_strike"),
    ("{10}: Creatures you control gain double strike until end of turn.", "{10}", TEAM, "double_strike"),
    ("{R}: ~ gains haste until end of turn.", "{R}", {"self": True}, "haste"),
])
def test_P043_activated_keyword(sentence, cost, target, keyword):
    assert _activated(sentence, "P043_activated_keyword") == {"ability": {
        "kind": "activated", "costs": [{"cost": "mana", "amount": cost}],
        "effects": [{"node": "grantKeyword", "target": target, "keyword": keyword,
                     "duration": "untilEndOfTurn"}]}}
    assert match_pattern(sentence, dsl="0.11")[0] is None


@pytest.mark.parametrize("sentence", [
    "{R}: This creature gains protection from white until end of turn.",   # not a grantable keyword
    "{R}: This creature gains flying and haste until end of turn.",        # two keywords: no handling here
    "{1}, Sacrifice a creature: This creature gets +2/+2 until end of turn.",
])
def test_P042_P043_unrepresentable_builds_nothing(sentence):
    pat, m = match_pattern(sentence, dsl="0.12")
    assert pat is None or build_from_match(pat["id"], m, sentence, dsl="0.12") == {}


def test_P044_mana_either():
    s = "{T}: Add {R} or {W}."
    assert _activated(s, "P044_mana_either") == {"ability": {
        "kind": "activated", "costs": [{"cost": "tap"}],
        "effects": [{"node": "addMana", "color": "R", "orColors": ["W"],
                     "target": {"controller": "you", "of": "player"}}]}}
    assert match_pattern(s, dsl="0.11")[0] is None
    assert build_from_match("P044_mana_either", match_pattern("{T}: Add {R} or {R}.", dsl="0.12")[1],
                            "{T}: Add {R} or {R}.", dsl="0.12") == {}


def test_P045_mana_pair():
    s = "{1}, {T}: Add {R}{G}."
    you = {"controller": "you", "of": "player"}
    assert _activated(s, "P045_mana_pair") == {"ability": {
        "kind": "activated", "costs": [{"cost": "mana", "amount": "{1}"}, {"cost": "tap"}],
        "effects": [{"node": "addMana", "color": "R", "target": you},
                    {"node": "addMana", "color": "G", "target": you}]}}
    assert match_pattern(s, dsl="0.11")[0] is None
    # two of one colour is an amount, not two colours: no handling here.
    same = "{1}, {T}: Add {R}{R}."
    assert build_from_match("P045_mana_pair", match_pattern(same, dsl="0.12")[1], same, dsl="0.12") == {}
    # no {T} in the cost list: outside the witnessed shape.
    free = "{1}: Add {R}{G}."
    assert build_from_match("P045_mana_pair", match_pattern(free, dsl="0.12")[1], free, dsl="0.12") == {}


# ------------------------------------------------------------------ O-13: "Sacrifice this Equipment" (ruling 1ae8518 item 6)

def test_sacrifice_this_equipment_is_a_self_sacrifice_cost():
    sentence = "{2}, Sacrifice this Equipment: Draw a card."   # Wrench
    pat, m = match_pattern(sentence, dsl="0.14")
    assert pat["id"] == "P041_activated_draw"
    assert build_from_match(pat["id"], m, sentence, dsl="0.14")["ability"]["costs"] == [
        {"cost": "mana", "amount": "{2}"}, {"cost": "sacrifice", "selector": {"self": True}}]


@pytest.mark.parametrize("cost", ["Sacrifice an Equipment", "Sacrifice another Equipment",
                                  "Sacrifice this Equipment or a creature", "Sacrifice equipped creature"])
def test_other_equipment_sacrifices_are_not_self_sacrifice(cost):
    sentence = f"{{2}}, {cost}: Draw a card."
    pat, m = match_pattern(sentence, dsl="0.14")
    assert pat is None or build_from_match(pat["id"], m, sentence, dsl="0.14") == {}
