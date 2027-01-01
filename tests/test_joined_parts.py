"""`joined_parts.py` and `object_phrases.py`: known triggers, costs and effects joined (ruling COMPILER-2026-12-31-combine-known-parts).

The expected data is written from the comprehensive rules and the printed text, never copied from the compiler's output."""

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import render_check  # noqa: E402
from mtg_compiler import events, object_phrases  # noqa: E402
from mtg_compiler.patterns import _parse_text, parse_text  # noqa: E402

DSL = "0.51"
MAN = events._manifest()
YOU = {"controller": "you", "of": "player"}
CREATURE = {"mode": "target", "of": "permanent", "types": ["Creature"]}
EOT = {"duration": "untilEndOfTurn"}


def read(text: str):
    abilities, spell, modes, residue, missing = parse_text(text, DSL)
    return None if residue or missing else (abilities, spell, modes)


def ability(text: str) -> dict:
    got = read(text)
    assert got is not None and got[1] is None and len(got[0]) == 1, text
    return got[0][0]


def target_of(effect: dict) -> dict:
    words = {"targetPlayer": {"mode": "target", "of": "player"}, "you": YOU, "self": {"self": True},
             "targetOpponent": {"controller": "opponent", "mode": "target", "of": "player"},
             "eachOpponent": {"controller": "opponent", "mode": "each", "of": "player"},
             "targetAny": {"mode": "target", "of": "any"}, "targetCreature": CREATURE}
    return words.get(effect["target"], effect["target"]) if isinstance(effect["target"], str) else effect["target"]


# Each effect family in three places: (clause, node, fields, target).
FAMILIES = [
    ("target creature gets +3/+1 until end of turn", "pump", {"power": 3, "toughness": 1, **EOT}, CREATURE),
    ("target creature gains deathtouch until end of turn", "grantKeyword", {"keyword": "deathtouch", **EOT}, CREATURE),
    ("target creature can't block this turn", "grantKeyword", {"keyword": "cant_block", **EOT}, CREATURE),
    ("tap target creature", "tap", {}, CREATURE),
    ("you gain 4 life", "gainLife", {"amount": 4}, YOU),
    ("target player loses 2 life", "loseLife", {"amount": 2}, {"mode": "target", "of": "player"}),
    ("draw two cards", "draw", {"count": 2}, YOU),
    ("put two +1/+1 counters on target creature", "addCounters", {"kind": "p1p1", "count": 2}, CREATURE),
]
PLACES = {
    "attacks": ("Whenever this creature attacks, {}.", {"on": "attacks", "source": {"self": True}}),
    "tapped": ("Whenever this creature becomes tapped, {}.", {"on": "becomesTapped", "source": {"self": True}}),
}


@pytest.mark.parametrize("clause,node,fields,target", FAMILIES, ids=[f[0] for f in FAMILIES])
def test_each_effect_family_in_triggers_costs_and_spells(clause, node, fields, target):
    big = clause[0].upper() + clause[1:]
    found = [(p, ability(text.format(clause))) for p, (text, _) in PLACES.items()]
    for place, got in found:
        assert got["trigger"] == PLACES[place][1]
    activated = ability(f"{{3}}{{B}}, {{T}}: {big}.")
    assert activated["costs"] == [{"cost": "mana", "amount": "{3}{B}"}, {"cost": "tap"}]
    bodies = [got["effects"] for _, got in found] + [activated["effects"], read(big + ".")[1]["effects"]]
    for effects in bodies:
        assert len(effects) == 1 and effects[0]["node"] == node and target_of(effects[0]) == target
        said = {**effects[0], "keyword": effects[0].get("keyword") or "".join(effects[0].get("keywords", []))}
        assert {k: said[k] for k in fields} == fields


@pytest.mark.parametrize("head,on", [
    ("When this land enters", "entersBattlefield"), ("When this creature dies", "dies"),
    ("At the beginning of your end step", "endStep"), ("Whenever you gain life", "gainsLife"),
    ("Whenever another creature you control enters", "entersBattlefield"),
    ("Whenever this enchantment or another enchantment you control enters", "entersBattlefield"),
])
def test_known_triggers_take_an_effect_they_never_had(head, on):
    got = ability(f"{head}, target creature gets +1/+3 until end of turn.")
    assert got["trigger"]["on"] == on and got["effects"] == [
        {"node": "pump", "power": 1, "toughness": 3, "target": CREATURE, **EOT}]


@pytest.mark.parametrize("cost,costs", [
    ("Sacrifice this artifact", [{"cost": "sacrifice", "selector": {"self": True}}]),
    ("{T}, Pay 3 life", [{"cost": "tap"}, {"cost": "payLife", "amount": 3}]),
    ("Remove three spore counters from this creature", [{"cost": "removeCounters", "kind": "spore", "count": 3}]),
])
def test_known_costs_take_an_effect_they_never_had(cost, costs):
    got = ability(f"{cost}: Target creature gains trample until end of turn.")
    assert got["costs"] == costs and got["effects"] == [{"node": "grantKeyword", "keyword": "trample", "target": CREATURE, **EOT}]


def test_an_if_clause_is_kept_and_never_dropped():
    got = ability("At the beginning of your upkeep, if you control an artifact, target creature gets +2/+0 until end of turn.")
    known = ability("At the beginning of your upkeep, if you control an artifact, draw a card.")
    assert {k: v for k, v in got.items() if k != "effects"} == {k: v for k, v in known.items() if k != "effects"}
    assert got != {**ability("At the beginning of your upkeep, draw a card."), "effects": got["effects"]}       # 603.4
    assert read("When this creature enters, if the moon is full, target creature gets +2/+0 until end of turn.") is None


def test_effects_keep_the_printed_order():
    assert [e["node"] for e in read("Draw three cards, then discard a card.")[1]["effects"]] == ["draw", "discard"]
    assert [e["node"] for e in read("Discard a card, then draw two cards.")[1]["effects"]] == ["discard", "draw"]
    both = ability("Whenever this creature becomes tapped, you gain 1 life and scry 2.")["effects"]
    assert [(e["node"], e.get("amount", e.get("count"))) for e in both] == [("gainLife", 1), ("scry", 2)]
    assert [(e["node"], target_of(e)) for e in read("You draw two cards and lose 3 life.")[1]["effects"]] == [
        ("draw", YOU), ("loseLife", YOU)]


def test_abilities_keep_the_printed_order_among_lines_read_before():
    got = read("Flying\n{T}: Add {G}.\n{1}{G}: Tap target creature.\nWhen this creature dies, draw a card.")[0]
    assert [a["effects"][0]["node"] for a in got] == ["addMana", "tap", "draw"]


def test_activation_limits_are_kept_or_the_card_is_refused():
    assert ability("{2}: Target creature gets +1/+0 until end of turn. Activate only as a sorcery.")["timing"] == "sorcery"
    assert ability("{2}: Target creature gets +1/+0 until end of turn. Activate only once each turn.")["limit"] == "oncePerTurn"
    assert read("{2}: Target creature gets +1/+0 until end of turn. Activate only if the moon is full.") is None
    assert read("{2}: Target creature gets +1/+0 until end of turn. Any player may activate this ability.") is None


# ---------------------------------------------------------------- the words before a dash
def test_ability_and_flavor_words_are_dropped_and_keywords_are_not():
    plain = ability("{8}: Target creature can't be blocked this turn.")
    assert ability("Psychic Blades — {8}: Target creature can't be blocked this turn.") == plain            # 207.2d
    assert ability("Constellation — Whenever an enchantment you control enters, tap target creature.")       # 207.2c
    for word in ("Boast", "Exhaust", "Forecast", "Max speed", "Quickstep"):
        assert read(f"{word} — {{1}}: You gain 3 life.") is None, word


def test_channel_is_activated_from_the_hand():
    got = ability("Channel — {1}{B}, Discard this card: Target creature can't block this turn.")
    assert got["zone"] == "hand" and {"cost": "discard", "selector": {"self": True}} in got["costs"]
    assert read("Channel — {1}{B}: Target creature can't block this turn.") is None


def test_the_text_check_misses_a_keyword_that_was_dropped():
    """The printed side: "Boast — " is part of the ability, so a card compiled without it does not match."""
    card = {"types": ["Creature"], "abilities": [
        {"kind": "activated", "costs": [{"cost": "mana", "amount": "{1}"}], "effects": [
            {"node": "gainLife", "amount": 3, "target": YOU}]}]}
    assert render_check.check_face(card, "Sleight of Hand — {1}: You gain 3 life.", "X", "Creature")[0] == []
    assert render_check.check_face(card, "Boast — {1}: You gain 3 life.", "X", "Creature")[0]


# ---------------------------------------------------------------- pronouns, "another", second targets
def test_it_is_the_source_the_target_before_or_the_trigger_object():
    assert ability("When this creature enters, it deals 3 damage to target opponent.")["effects"][0]["amount"] == 3
    got = read("Put a +1/+1 counter on target creature. It gains reach until end of turn.")[1]["effects"]
    assert [target_of(e) for e in got] == [CREATURE, CREATURE]
    got = ability("Whenever a creature attacks, this enchantment deals 2 damage to it.")["effects"]
    assert got == [{"node": "damage", "amount": 2, "target": {"of": "permanent", "ref": "triggerObject"}}]


@pytest.mark.parametrize("text", [
    "Whenever this creature or another creature you control enters, put a +1/+1 counter on it.",
    "Sacrifice a creature: It deals 2 damage to any target.",
    "Whenever another creature you control enters, another target creature gains flying until end of turn.",
    "Tap target creature. It deals 2 damage to any target.",
])
def test_a_pronoun_or_another_that_could_mean_two_objects_is_refused(text):
    if _parse_text(text, DSL)[3]:
        assert read(text) is None


@pytest.mark.parametrize("text", [
    "Target creature gets +2/+0 until end of turn. Another target creature gets +0/+2 until end of turn.",
    "Target creature gets -3/-0 until end of turn.\nTarget creature gets -0/-3 until end of turn.",       # Agony Warp
    "{2}: Tap target creature. Target player loses 1 life.",
])
def test_a_second_target_is_refused(text):
    assert read(text) is None


@pytest.mark.parametrize("text", [
    "When this creature enters, you may tap target creature and draw a card.",
    "When this creature enters, you may draw a card, then discard a card and gain 1 life.",
    "Whenever this creature attacks, you may put a +1/+1 counter on target creature. If you do, you lose 1 life.",
])
def test_one_choice_over_two_effects_is_refused(text):
    assert read(text) is None


def test_you_may_covers_only_its_own_effect():
    got = ability("When this creature enters, you may tap target creature. You gain 1 life.")["effects"]
    assert [bool(e.get("optional")) for e in got] == [True, False]


# ---------------------------------------------------------------- who and what
def test_player_or_planeswalker_is_not_any_target():
    """115.4: "any target" also means creatures and battles."""
    got = ability("When this creature enters, it deals 4 damage to target player or planeswalker.")["effects"][0]["target"]
    assert got == {"mode": "target", "of": "any", "anyOf": [{"of": "player"}, {"of": "permanent", "types": ["Planeswalker"]}]}
    got = object_phrases.damage_recipient("target opponent or planeswalker", MAN)
    assert got["anyOf"][0] == {"of": "player", "controller": "opponent"}


@pytest.mark.parametrize("phrase,expected", [
    ("target creature an opponent controls", {**CREATURE, "controller": "opponent"}),
    ("creatures your opponents control", {"mode": "each", "of": "permanent", "types": ["Creature"], "controller": "opponent"}),
    ("another target Human you control",
     {"mode": "target", "of": "permanent", "other": True, "subtypes": ["Human"], "controller": "you"}),
    ("each creature without flying", {"mode": "each", "of": "permanent", "types": ["Creature"], "notKeywords": ["flying"]}),
    ("each nonartifact creature", {"mode": "each", "of": "permanent", "types": ["Creature"], "notTypes": ["Artifact"]}),
    ("target creature with power 4 or greater", {**CREATURE, "stats": [{"stat": "power", "op": ">=", "value": 4}]}),
    ("target artifact creature", {**CREATURE, "types": ["Artifact", "Creature"]}),
    ("target artifact or creature", {"mode": "target", "of": "permanent", "anyTypes": ["Artifact", "Creature"]}),
    ("target Elf or Soldier creature", {**CREATURE, "anySubtypes": ["Elf", "Soldier"]}),
    ("target creature or Vehicle", {"mode": "target", "of": "permanent", "anyOf": [{"types": ["Creature"]}, {"subtypes": ["Vehicle"]}]}),
    ("Vampire creatures you control",
     {"mode": "each", "of": "permanent", "types": ["Creature"], "subtypes": ["Vampire"], "controller": "you"}),
])
def test_object_phrases(phrase, expected):
    assert object_phrases.objects(phrase, MAN) == expected


@pytest.mark.parametrize("phrase", [
    "target modified creature", "target creature that attacked this turn", "target creature and land", "target creatures",
    "all creature", "target creature named Bear", "target creature with a counter on it", "up to one target creature",
    "target creature you control or a land"])
def test_an_unread_word_refuses_the_phrase(phrase):
    assert object_phrases.objects(phrase, MAN) is None


def test_a_card_in_your_graveyard():
    assert object_phrases.graveyard_card("target noncreature, nonland card", MAN) == {
        "mode": "target", "of": "card", "zone": "graveyard", "controller": "you", "notTypes": ["Creature", "Land"]}
    assert object_phrases.graveyard_card("target permanent card", MAN) is None


# ---------------------------------------------------------------- texts older tests listed as unread neighbours
def test_former_neighbours_are_read_in_full():
    effects = read("Draw cards equal to the greatest power among creatures you control, then discard a card.")[1]["effects"]
    assert [e["node"] for e in effects] == ["draw", "discard"] and isinstance(effects[0]["count"], dict)
    assert ability("Whenever ~ attacks, each attacking creature gains double strike until end of turn.")["effects"] == [
        {"node": "grantKeyword", "keyword": "double_strike", **EOT,
         "target": {"mode": "each", "of": "permanent", "types": ["Creature"], "state": ["attacking"]}}]
    got = ability("At the beginning of your upkeep, if you control a Dwarf, this creature becomes prepared.")
    assert got["interveningIf"]["selector"] == {"of": "permanent", "subtypes": ["Dwarf"]}
    assert got["effects"] == [{"node": "becomePrepared", "target": {"self": True}}]
    got = ability("Channel — {2}, Discard this card: Draw a card, then discard a card.")
    assert got["zone"] == "hand" and [e["node"] for e in got["effects"]] == ["draw", "discard"]
    assert [e["node"] for e in ability("{T}: Draw a card. You lose 2 life.")["effects"]] == ["draw", "loseLife"]
    got = ability("{T}: Add {C}. This land deals 1 damage to each opponent.")["effects"]
    assert [e["node"] for e in got] == ["addMana", "damage"]
    assert target_of(got[1]) == {"controller": "opponent", "mode": "each", "of": "player"}
    assert read("~ deals 1 damage to each creature you control.")[1]["effects"][0]["target"] == {
        "mode": "each", "of": "permanent", "types": ["Creature"], "controller": "you"}
    assert object_phrases.objects("target artifact, creature, or enchantment you control", MAN) == {
        "mode": "target", "of": "permanent", "anyTypes": ["Artifact", "Creature", "Enchantment"], "controller": "you"}


def test_a_keyword_twice_or_no_damage_is_refused():
    assert read("Tap target creature you control. It gains flying and flying until end of turn.") is None
    assert read("{T}: This creature deals 0 damage to each creature without flying.") is None


# ---------------------------------------------------------------- nothing the other readers read is touched
def test_a_text_read_before_keeps_its_reading():
    for text in ("Whenever this creature attacks, draw a card.", "{T}: Add {G}.", "~ deals 3 damage to any target.",
                 "Destroy target artifact or enchantment."):
        assert parse_text(text, DSL) == _parse_text(text, DSL) and not _parse_text(text, DSL)[3]


def test_one_unread_line_keeps_the_whole_card_out():
    assert read("{1}: Tap target creature.\nWhenever the moon is full, you win.") is None


@pytest.mark.parametrize("phrase, want", [
    ("target nonblack creature", {**CREATURE, "notColors": ["B"]}),
    ("target nonwhite attacking creature", {**CREATURE, "notColors": ["W"], "state": ["attacking"]}),
    ("target nonartifact, nonblack creature", {**CREATURE, "notTypes": ["Artifact"], "notColors": ["B"]}),
    ("target nonwhite, nonblack creature", {**CREATURE, "notColors": ["W", "B"]}),
    ("target nonblack or nonartifact creature", None),
    ("target nonpurple creature", None),
])
def test_a_colour_the_object_must_not_have(phrase, want):
    assert object_phrases.objects(phrase, MAN) == want


FLIER = {"of": "permanent", "types": ["Creature"], "anyKeywords": ["flying"]}


@pytest.mark.parametrize("phrase, want", [
    ("target artifact, enchantment, or creature with flying", {
        "mode": "target", "of": "permanent",
        "anyOf": [{"of": "permanent", "types": ["Artifact"]}, {"of": "permanent", "types": ["Enchantment"]}, FLIER]}),
    ("target artifact or creature without flying an opponent controls", {
        "mode": "target", "of": "permanent", "controller": "opponent",
        "anyOf": [{"of": "permanent", "types": ["Artifact"]},
                  {"of": "permanent", "types": ["Creature"], "notKeywords": ["flying"]}]}),
    ("target creature or planeswalker with mana value 3 or less", {
        "mode": "target", "of": "permanent", "anyTypes": ["Creature", "Planeswalker"],
        "stats": [{"stat": "manaValue", "op": "<=", "value": 3}]}),
    ("target Elf or Soldier creature with flying", {
        "mode": "target", "of": "permanent", "types": ["Creature"], "anySubtypes": ["Elf", "Soldier"],
        "anyKeywords": ["flying"]}),
    ("target creature or Vehicle with power 4 or greater", {
        "mode": "target", "of": "permanent", "anyOf": [{"types": ["Creature"]}, {"subtypes": ["Vehicle"]}],
        "stats": [{"stat": "power", "op": ">=", "value": 4}]}),
    # The engine takes no power inside a member (Make Your Move, Exorcise); the next two say it of no kind for certain.
    ("target artifact, enchantment, or creature with power 4 or greater", None),
    ("target creature or planeswalker with flying", None),
    ("target creature or Vehicle with flying", None),
])
def test_a_with_after_a_list_belongs_to_the_creature_at_its_end(phrase, want):
    assert object_phrases.objects(phrase, MAN) == want


# ------------------------------------------------ return, exile, Clue, Food, mana (ruling COMPILER-2027-01-01-return-exile-clue)
PERMANENT = {"mode": "target", "of": "permanent"}


@pytest.mark.parametrize("text, destination, target", [
    ("Return target nonland permanent to its owner's hand.", "hand", {**PERMANENT, "notTypes": ["Land"]}),
    ("Return target permanent you control to its owner's hand.", "hand", {**PERMANENT, "controller": "you"}),
    ("Exile target permanent with mana value 4 or greater.", "exile",
     {**PERMANENT, "stats": [{"stat": "manaValue", "op": ">=", "value": 4}]}),
    ("Exile target tapped creature.", "exile", {**CREATURE, "state": ["tapped"]}),
])
def test_a_described_permanent_is_returned_or_exiled(text, destination, target):
    (abilities, spell, _) = read(text)
    assert abilities == [] and [(e["node"], e["destination"], e["target"]) for e in spell["effects"]] == [
        ("moveZone", destination, target)] and "until" not in spell["effects"][0]


def test_exiled_until_the_source_leaves():
    got = ability("When this enchantment enters, exile target tapped creature an opponent controls until this enchantment leaves "
                  "the battlefield.")["effects"]
    assert got == [{"node": "moveZone", "destination": "exile", "until": "sourceLeaves",
                    "target": {**CREATURE, "state": ["tapped"], "controller": "opponent"}}]


def test_a_permanent_returns_itself():
    for text in ("{2}{U}: Return this creature to its owner's hand.", "{2}{U}: Return ~ to its owner's hand."):
        assert ability(text)["effects"] == [{"node": "moveZone", "destination": "hand", "target": {"self": True}}]


@pytest.mark.parametrize("text", [
    "Exile target card from a graveyard.", "Return up to two target creatures to their owners' hands.",
    "{1}: Exile this creature.", "Exile target white or black creature.",
    "Exile target nonland permanent and target creature.",
])
def test_what_stays_unread(text):
    assert read(text) is None


@pytest.mark.parametrize("words, name, count", [
    ("investigate", "Clue", 1), ("create a Clue token", "Clue", 1), ("create two Clue tokens", "Clue", 2),
    ("create a Food token", "Food", 1), ("create three Food tokens", "Food", 3)])
def test_a_clue_and_a_food_are_written_out(words, name, count):
    """111.10b (Food), 111.10f (Clue), 701.16a (investigate)."""
    (made,) = ability(f"When this creature dies, {words}.")["effects"]
    assert (made["node"], made["name"], made["types"], made["subtypes"], made.get("count", 1), made["target"]) == (
        "createToken", name, ["Artifact"], [name], count, YOU)
    (own,) = made["abilities"]
    costs = {"Clue": ["mana", "sacrifice"], "Food": ["mana", "tap", "sacrifice"]}[name]
    assert own["kind"] == "activated" and [c["cost"] for c in own["costs"]] == costs
    assert own["costs"][0]["amount"] == "{2}" and own["costs"][-1]["selector"] == {"self": True}
    assert own["effects"] == [{"Clue": {"node": "draw", "count": 1, "target": YOU},
                               "Food": {"node": "gainLife", "amount": 3, "target": YOU}}[name]]


@pytest.mark.parametrize("words", ["investigate twice", "create a tapped Clue token", "create X Food tokens", "create two Food token",
                                   "create a Blood token", "create a Map token"])
def test_another_token_or_number_is_not_guessed(words):
    assert read(f"When this creature dies, {words}.") is None


def test_mana_behind_any_cost():
    got = ability("{B}, {T}, Discard a card: Add {B}{B}{B}.")
    assert [c["cost"] for c in got["costs"]] == ["mana", "tap", "discard"]
    assert got["effects"] == [{"node": "addMana", "color": "B", "amount": 3, "target": YOU}]
    assert ability("{1}, {T}, Discard a card: Add {R}{R}{G}.")["effects"] == [
        {"node": "addMana", "color": "R", "amount": 2, "target": YOU}, {"node": "addMana", "color": "G", "target": YOU}]
    assert read("{1}, {T}, Discard a card: Add {W}{U}{B}.") is None                        # three colours
    assert read("When this creature dies, add {R}{R}{G}.") is None                         # two colours from a trigger


def test_the_enchanted_creature_gets_a_bonus_this_turn():
    got = ability("{1}{B}: Enchanted creature gets +2/+1 until end of turn.")["effects"]
    assert got == [{"node": "pump", "power": 2, "toughness": 1, "target": {"of": "permanent", "relation": "host"}, **EOT}]


def test_this_creature_opens_a_sentence():
    assert ability("{5}{U}: This creature can't be blocked this turn.")["effects"] == [
        {"node": "grantKeyword", "keyword": "cant_be_blocked", "target": {"self": True}, **EOT}]


def test_noncreature_artifact_or_noncreature_enchantment():
    assert object_phrases.objects("target noncreature artifact or noncreature enchantment", MAN) == {**PERMANENT, "anyOf": [
        {"types": ["Artifact"], "notTypes": ["Creature"]}, {"types": ["Enchantment"], "notTypes": ["Creature"]}]}
    assert object_phrases.objects("target white or black creature", MAN) is None


# ---------------------------------------------------------------- COMPILER-2027-01-01-effect-lists
SELF, ENTERED = {"self": True}, {"of": "permanent", "ref": "triggerObject"}
HOST = {"of": "permanent", "relation": "host"}


def targets(text: str) -> list:
    return [target_of(e) for e in ability(text)["effects"]]


def test_after_an_effect_on_the_source_it_is_the_source():
    """Fearless Fledgling: the land that entered doesn't fly."""
    lands = "Whenever a land you control enters, "
    assert targets(lands + "put a +1/+1 counter on this creature. It gains flying until end of turn.") == [SELF, SELF]
    assert targets(lands + "this creature gets +2/+0 until end of turn. Untap it.") == [SELF, SELF]
    creatures = "Whenever another creature you control enters, "
    assert targets(creatures + "put a +1/+1 counter on it. It gains haste until end of turn.") == [ENTERED, ENTERED]
    assert targets(creatures + "it gains haste until end of turn.") == [ENTERED]
    assert targets(creatures + "put a +1/+1 counter on this creature. That creature gains haste until end of turn.") == [SELF, ENTERED]
    assert read(creatures + "put a +1/+1 counter on it and put a +1/+1 counter on this creature. It gains haste until end of turn.") is None


def test_the_text_check_refuses_the_land_that_flies():
    text = "Whenever a land you control enters, put a +1/+1 counter on this creature. It gains flying until end of turn."
    card = {"id": "t", "name": "T", "types": ["Creature"], "text": text, "abilities": [ability(text)]}
    scry = {"name": "T", "type_line": "Creature", "oracle_text": text, "mana_cost": "", "color_identity": []}
    assert render_check.check({"name": "T", "decks": [], "dsl": card, "scry": scry}) == ([], [])
    card["abilities"][0]["effects"][1]["target"] = ENTERED
    assert render_check.check({"name": "T", "decks": [], "dsl": card, "scry": scry}) != ([], [])


@pytest.mark.parametrize("text", [
    "When this enchantment enters, create a 0/0 green Fractal creature token. Put three +1/+1 counters on it.",
    "When this creature enters, create a 1/1 green Saproling creature token. It gains haste until end of turn.",
])
def test_it_after_a_created_token_is_the_token_and_stays_unread(text):
    """Additive Evolution: the counters are not for the enchantment."""
    assert read(text) is None


@pytest.mark.parametrize("name, ok", [
    ("Leap of Faith", True), ("Web Support", True), ("Hunt for Heresy", True),
    ("Boast", False), ("Exhaust", False), ("Power-up", False), ("Forecast", False), ("Some New Name", False)])
def test_a_listed_name_before_an_ability_is_dropped_and_a_keyword_is_not(name, ok):
    """207.2c, 207.2d: no rules meaning. 702.142a, 702.177a, 702.57a: a rule."""
    line = "{3}: Target creature gains flying until end of turn."
    assert (read(f"{name} — {line}") == read(line)) is ok
    assert ok or read(f"{name} — {line}") is None


def test_a_listed_name_before_a_static_ability_too():
    assert read("Protector — Other artifact creatures you control have hexproof.") == read(
        "Other artifact creatures you control have hexproof.") != None  # noqa: E711
    assert read("Boast — Other artifact creatures you control have hexproof.") is None


@pytest.mark.parametrize("head, trigger", [
    ("Whenever enchanted creature attacks, ", {"on": "attacks", "source": HOST}),
    ("Whenever equipped creature becomes tapped, ", {"on": "becomesTapped", "source": HOST}),
    ("Whenever a creature you control enters, ", None)])
def test_the_creature_deals_the_damage_not_the_aura(head, trigger):
    got = ability(head + "it deals 2 damage to any target.")
    assert got["effects"] == [{"node": "damage", "amount": 2, "target": {"mode": "target", "of": "any"}, "source": ENTERED}]
    assert trigger is None or got["trigger"] == trigger
    own = ability("Whenever this creature attacks, it deals 2 damage to any target.")
    assert "source" not in own["effects"][0]


def test_mana_from_a_trigger_that_uses_the_stack():
    """605.1b: not from tapping for mana. One colour; "until end of turn, you don't lose this mana" adds a rule."""
    assert ability("When this creature dies, add {C}{C}{C}{C}.")["effects"] == [
        {"node": "addMana", "color": "C", "amount": 4, "target": YOU}]
    for text in ("Whenever you tap a land for mana, add {G}{G}.",
                 "When this creature enters, add {R}{R}{R}. Until end of turn, you don't lose this mana as steps and phases end."):
        assert read(text) is None


def test_an_equipment_attaches_itself_to_what_entered():
    rogue = ability("Whenever a Rogue creature enters, you may attach this Equipment to it.")
    assert rogue["trigger"]["source"] == {"of": "permanent", "types": ["Creature"], "subtypes": ["Rogue"]}
    assert rogue["effects"] == [{"node": "attach", "attachment": SELF, "to": ENTERED, "optional": True}]
    must = ability("Whenever a creature you control enters, attach this Equipment to that creature.")
    assert must["effects"] == [{"node": "attach", "attachment": SELF, "to": ENTERED}]


def test_an_aura_that_attaches_itself_stays_unread():
    """Shielded by Faith: engine 0.3.96 takes it and leaves the Aura where it is (played)."""
    assert read("Enchant creature\nWhenever a creature enters, you may attach this Aura to that creature.") is None


def test_a_hybrid_cycling_cost_and_no_phyrexian_one():
    assert read("Cycling {B/R}")[0][0]["costs"][0] == {"cost": "mana", "amount": "{B/R}"}
    assert read("Cycling {B/P}") is None


@pytest.mark.parametrize("phrase, want", [
    ("target Spirit or enchantment", {"anyOf": [{"subtypes": ["Spirit"]}, {"types": ["Enchantment"]}]}),
    ("target attacking Wolf or Werewolf", {"state": ["attacking"], "anySubtypes": ["Wolf", "Werewolf"]}),
    ("target creature you control with power 2 or less", {**{"types": ["Creature"], "controller": "you"}, "stats": [
        {"stat": "power", "op": "<=", "value": 2}]}),
    ("target creature you control without flying", {"types": ["Creature"], "controller": "you", "notKeywords": ["flying"]}),
    ("target Goblin or creature", None), ("target tapped Wolf or Werewolf", None), ("target attacking Wolf or artifact", None),
])
def test_two_kinds_and_an_owner_in_the_middle(phrase, want):
    got = object_phrases.objects(phrase, MAN)
    assert got == (want and {"mode": "target", "of": "permanent", **want})


def test_eldrazi_spawn_are_both():
    got = ability("Eldrazi Spawn creatures you control get +2/+1.")
    assert got["affected"]["subtypes"] == ["Eldrazi", "Spawn"] and (got["power"], got["toughness"]) == (2, 1)


def test_a_tapped_creature_token_and_a_nontoken_creature():
    got = ability("Whenever a nontoken creature an opponent controls dies, create a tapped 2/1 black Zombie creature token.")
    assert got["trigger"] == {"on": "dies", "source": {
        "of": "permanent", "types": ["Creature"], "token": False, "controller": "opponent"}}
    token = got["effects"][0]
    assert (token["tapped"], token["power"], token["toughness"], token["subtypes"]) == (True, 2, 1, ["Zombie"])
    assert read("When this creature enters, create a tapped and attacking 2/1 black Zombie creature token.") is None


def test_the_second_effect_does_not_ask_the_power_again():
    """608.2c, and the manifest's `sameTarget`: from 0.51 only."""
    text = "{G}: Target creature with power 2 or less gets +2/+2 and gains flying until end of turn."
    weak = {**CREATURE, "stats": [{"stat": "power", "op": "<=", "value": 2}]}
    assert targets(text) == [weak, weak]
    assert parse_text(text, "0.50")[3]


def test_two_guards_of_returned_exiled_and_host():
    """A card is no permanent; the host's bonus is taken behind a cost only (the engine has it nowhere else)."""
    assert read("When this creature enters, exile target creature card.") is None
    bonus = "nchanted creature gets +2/+1 until end of turn."
    assert read("Enchant creature\n{G}: E" + bonus) is not None
    assert read("Enchant creature\nWhenever you gain life, e" + bonus) is None


def test_you_may_then_if_you_do_and_then_a_second_target():
    did = ability("When this creature enters, you may draw a card. If you do, discard a card.")["effects"]
    assert (did[0].get("optional"), did[1].get("ifYouDid")) == (True, True)
    for text in ("When this creature enters, you may draw a card and you gain 2 life.",
                 "{1}: Tap target creature, then untap another target creature.",
                 "{1}: Target creature gets +1/+1 until end of turn, then destroy target artifact."):
        assert read(text) is None
