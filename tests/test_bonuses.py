"""Bonuses of an Aura's host (P231), of a described group (P232), "Enchant ..." lines, and modes read by the joined reader
(ruling COMPILER-2026-12-31-auras-cycling-groups). The expected data is written from the comprehensive rules and the printed
text, never copied from the compiler's output."""

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import corpus_line as cl  # noqa: E402
import text_check  # noqa: E402
from deck_report import judge_card  # noqa: E402
from mtg_compiler.auras import wrong_host  # noqa: E402
from mtg_compiler.patterns import parse_text  # noqa: E402

DSL = "0.50"
HOST = {"of": "permanent", "relation": "host"}


def read(text: str):
    abilities, spell, modes, residue, missing = parse_text(text, DSL)
    return None if residue or missing or modes else (abilities, spell)


def pt(p: int, t: int, who: dict) -> dict:
    return {"kind": "static", "static": "modifyPT", "power": p, "toughness": t, "affected": who, "duration": "indefinite"}


def kw(word: str, who: dict, **more) -> dict:
    return {"kind": "static", "static": "grantKeyword", "keyword": word, "affected": who, "duration": "indefinite", **more}


@pytest.mark.parametrize("text,want", [
    ("Enchanted creature gets +1/+2.", [pt(1, 2, HOST)]),
    ("Enchanted creature gets -2/-0.", [pt(-2, 0, HOST)]),
    ("Enchanted creature has flying.", [kw("flying", HOST)]),
    ("Enchanted creature has flying, first strike, and vigilance.", [kw(k, HOST) for k in ("flying", "first_strike", "vigilance")]),
    ("Enchanted creature gets +3/+1 and has trample and lifelink.", [pt(3, 1, HOST), kw("trample", HOST), kw("lifelink", HOST)]),
    ("Enchanted creature can't attack or block.", [kw("cant_attack", HOST), kw("cant_block", HOST)]),
    ("Enchanted creature gets +2/+1 and can't block.", [pt(2, 1, HOST), kw("cant_block", HOST)]),
    ("Enchanted creature can't be blocked and has shroud.", [kw("cant_be_blocked", HOST), kw("shroud", HOST)]),
    ("Enchanted creature has ward {2}.", [kw("ward", HOST, cost="{2}")]),
    ("Enchanted permanent has indestructible.", [kw("indestructible", HOST)]),
])
def test_what_an_aura_gives_its_host(text, want):
    assert read(text) == (want, None)


def test_a_quoted_ability_is_the_hosts_own():
    (got,), _ = read('Enchanted land has "{T}: Target player loses 3 life."')
    assert (got["static"], got["affected"]) == ("grantAbility", HOST)
    assert got["ability"]["costs"] == [{"cost": "tap"}] and got["ability"]["effects"][0]["amount"] == 3


@pytest.mark.parametrize("text", [
    "Enchanted creature gets +2/+2 and attacks each combat if able.", "Enchanted creature gets +X/+X.",
    "Enchanted creature can't attack or block, and its activated abilities can't be activated.",
    "Enchanted creature can't be blocked by creatures with flying.", "Enchanted creature doesn't untap during its controller's untap step.",
    "Enchanted creature gets +1/+1 and loses flying.", "Enchanted creature has base power and toughness 1/1.",
    "Enchanted creature has fear.", "Enchanted creature gets +1/+1 and +2/+0.", "You control enchanted creature.",
    'Enchanted creature has "{T}, Sacrifice ~: Draw a card."'])
def test_a_host_wording_beyond_the_form_is_refused(text):
    assert read(text) is None


@pytest.mark.parametrize("line,want", [
    ("Enchant creature", {"types": ["Creature"]}), ("Enchant permanent", {}),
    ("Enchant creature you control", {"types": ["Creature"], "controller": "you"}),
    ("Enchant creature an opponent controls", {"types": ["Creature"], "controller": "opponent"}),
    ("Enchant artifact or creature", {"anyTypes": ["Artifact", "Creature"]}), ("Enchant nonland permanent", {"notTypes": ["Land"]}),
    ("Enchant Mountain you control", {"subtypes": ["Mountain"], "controller": "you"})])
def test_what_an_enchant_line_allows(line, want):
    assert read(line) == ([{"kind": "keyword", "keyword": "enchant", "selector": {"of": "permanent", **want}}], None)


@pytest.mark.parametrize("line", ["Enchant player", "Enchant creature with flying", "Enchant tapped creature", "Enchant nonblack creature",
                                  "Enchant creature card in a graveyard", "Enchant non-Wall creature", "Enchant red or green creature"])
def test_an_enchant_line_the_engine_cannot_say_is_refused(line):
    assert read(line) is None


@pytest.mark.parametrize("enchant,bonus,right", [
    ("Enchant creature", "Enchanted creature", True), ("Enchant creature you control", "Enchanted creature", True),
    ("Enchant permanent", "Enchanted permanent", True), ("Enchant Forest", "Enchanted land", True),
    ("Enchant creature or Vehicle", "Enchanted creature", False), ("Enchant artifact", "Enchanted creature", False),
    ("Enchant land", "Enchanted creature", False), ("Enchant permanent", "Enchanted creature", False), ("", "Enchanted creature", False)])
def test_the_bonus_speaks_of_what_the_aura_enchants(enchant, bonus, right):
    text = f"{enchant}\n{bonus} has flying.".strip()
    card = {"name": "Test Aura", "text": text, "abilities": read(text)[0]}
    got = wrong_host(card)
    assert got is None if right else got.construct == "enchanted_noun"


def group(**more) -> dict:
    return {"of": "permanent", "mode": "each", **more}


SLIVER, SOLDIER = {"types": ["Creature"], "subtypes": ["Sliver"]}, {"types": ["Creature"], "subtypes": ["Soldier"]}


@pytest.mark.parametrize("text,want", [
    ("All Sliver creatures get +2/+1.", [pt(2, 1, group(**SLIVER))]),
    ("All Slivers have shroud.", [kw("shroud", group(subtypes=["Sliver"]))]),
    ("Other Soldier creatures get +1/+2 and have first strike.", [pt(1, 2, group(other=True, **SOLDIER)),
                                                                kw("first_strike", group(other=True, **SOLDIER))]),
    ("Creatures you control get +1/-1.", [pt(1, -1, group(controller="you", types=["Creature"]))]),
    ("Creatures your opponents control get -2/-1.", [pt(-2, -1, group(controller="opponent", types=["Creature"]))]),
    ("Creature tokens you control get +1/+0 and have vigilance.",
     [pt(1, 0, group(controller="you", types=["Creature"], token=True)), kw("vigilance", group(controller="you", types=["Creature"], token=True))]),
    ("Nontoken creatures you control have vigilance.", [kw("vigilance", group(controller="you", types=["Creature"], token=False))]),
    ("Untapped creatures you control get +0/+2.", [pt(0, 2, group(controller="you", types=["Creature"], state=["untapped"]))]),
    ("Artifacts you control have hexproof.", [kw("hexproof", group(controller="you", types=["Artifact"]))]),
    ("Artifacts and enchantments you control have shroud.", [kw("shroud", group(controller="you", anyTypes=["Artifact", "Enchantment"]))]),
    ("Each other Human you control gets +1/+0.", [pt(1, 0, group(controller="you", other=True, subtypes=["Human"]))]),
    ("All lands have indestructible.", [kw("indestructible", group(types=["Land"]))]),
])
def test_a_bonus_for_a_group(text, want):
    assert read(text) == (want, None)


@pytest.mark.parametrize("text", [
    "White creatures get +1/+1.", "Creatures you control with flying get +1/+1.", "Attacking creatures you control have double strike.",
    "Legendary creatures you control have vigilance.", "Other permanents you control have indestructible.",
    "Other Treefolk and Forests you control have indestructible.", "All Slivers have \"{T}: Add one mana of any color.\"",
    "Each Sliver get +1/+1.", "All Slivers gets +1/+1.",
    "Creatures you control get +1/+1 and have prowess.", "Creatures of the chosen type get +1/+1."])
def test_a_group_or_a_bonus_beyond_the_form_is_refused(text):
    assert read(text) is None


def test_a_group_the_manifest_cannot_describe_is_refused_by_name():
    assert [m["construct"] for m in parse_text("Creatures with flying get +1/+1.", DSL)[4]] == ["filtered_affected"]


# ------------------------------------------------------------------------------------------------- triggers on the host
def test_when_enchanted_creature_dies():
    (got,), _ = read("When enchanted creature dies, draw two cards.")
    assert got["trigger"] == {"on": "dies", "source": HOST}


# ------------------------------------------------------------------------------------------------- modes
def test_a_mode_is_read_by_the_joined_reader():
    _, spell = read("Choose one —\n• Destroy target artifact.\n• Target creature gets +3/+1 and gains trample until end of turn.")
    modes = spell["modes"]
    assert (modes["least"], modes["most"], [len(m["effects"]) for m in modes["list"]]) == (1, 1, [1, 2])


def test_one_or_both_is_one_to_two():
    _, spell = read("Choose one or both —\n• Target creature gets -2/-1 until end of turn.\n• Put a +1/+1 counter on target creature.")
    assert (spell["modes"]["least"], spell["modes"]["most"], len(spell["modes"]["list"])) == (1, 2, 2)


@pytest.mark.parametrize("text", [
    "Choose one —\n• Draw two cards.\n• Target creature fights another target creature.",
    "Choose one or both —\n• Draw two cards.\n• You gain 2 life.\n• Destroy target artifact.",
    "Choose two —\n• Draw two cards.\n• You gain 2 life.", "Choose one or more —\n• Draw two cards.\n• You gain 2 life.",
    "{2}: Choose one or both —\n• Draw two cards.\n• You gain 2 life.",
    "When this creature enters, choose one —\n• Draw two cards.\n• You gain 2 life."])
def test_a_modal_text_beyond_the_form_is_refused(text):
    assert read(text) is None


# ------------------------------------------------------------------------------------------------- the text check
@pytest.fixture(scope="module")
def judged():
    ctx, pool = cl.load_context(), {c["name"]: c for c in cl.read_oracle(cl.ORACLE_FILE)}
    return lambda name: (judge_card(name, pool[name], ctx["oracle"], ctx["schema"], cl.ORACLE_STAMP, False, ctx["manifest"])["card"], pool[name])


@pytest.mark.parametrize("name,key,value", [
    ("Muscle Sliver", "controller", "you"), ("Field Marshal", "other", None), ("Intangible Virtue", "token", None),
    ("Castle", "state", None), ("Castle", "state", ["tapped"]), ("Cumber Stone", "controller", "you"), ("Hanna's Custody", "types", ["Creature"])])
def test_the_text_check_sees_a_wrong_group(judged, name, key, value):
    card, scry = judged(name)
    assert text_check.judge(card, scry)[0] == "match"
    ability = card["abilities"][0]
    who = {k: v for k, v in {**ability["affected"], key: value}.items() if v is not None}
    wrong = {**card, "abilities": [{**ability, "affected": who}, *card["abilities"][1:]]}
    assert text_check.judge(wrong, scry)[0] != "match"


@pytest.mark.parametrize("name", ["Recumbent Bliss", "Maniacal Rage", "Squirrel Nest", "Subtle Strike", "Engineered Might"])
def test_the_text_check_reads_the_new_wordings(judged, name):
    card, scry = judged(name)
    assert text_check.judge(card, scry)[0] == "match"


def test_the_text_check_counts_the_modes(judged):
    card, scry = judged("Subtle Strike")
    one = {**card, "spell": {"modes": {**card["spell"]["modes"], "most": 1}}}
    assert text_check.judge(one, scry)[0] == "flag"


def test_a_restriction_without_an_end_is_never_passed(judged):
    card, scry = judged("War Squeak")
    (i, trigger), = [(i, a) for i, a in enumerate(card["abilities"]) if a["kind"] == "triggered"]
    assert text_check.judge(card, scry)[0] == "match"
    endless = {**trigger, "effects": [{k: v for k, v in e.items() if k != "duration"} for e in trigger["effects"]]}
    assert text_check.judge({**card, "abilities": [*card["abilities"][:i], endless, *card["abilities"][i + 1:]]}, scry)[0] == "unread"
