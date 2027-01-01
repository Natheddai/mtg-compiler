"""`batch12.py`: the words before "card" in "look at the top five cards of your library. You may reveal an Elf, Swamp, or Forest
card ..." (ruling COMPILER-2027-01-01-described-groups section 2)."""

import pytest

from mtg_compiler import batch12, events
from mtg_compiler.search import Refused

DSL, MAN = "0.53", events._manifest()


def look(what: str, rest: str = "on the bottom of your library in a random order"):
    return batch12.trigger_effect(f"look at the top five cards of your library. You may reveal {what} card from among them and "
                                  f"put it into your hand. Put the rest {rest}.", {}, MAN, DSL)


@pytest.mark.parametrize("what,expected", [
    ("an Elf, Swamp, or Forest", {"anySubtypes": ["Elf", "Swamp", "Forest"]}),
    ("a Human or Wizard", {"anySubtypes": ["Human", "Wizard"]}),
    ("an artifact, creature, or land", {"anyTypes": ["Artifact", "Creature", "Land"]}),
    ("a permanent", {"anyTypes": ["Artifact", "Creature", "Enchantment", "Land", "Planeswalker"]}),   # 110.4a
    ("a legendary creature", {"types": ["Creature"], "supertypes": ["Legendary"]}),
])
def test_a_look_asks_for_a_list_of_types_or_of_subtypes(what, expected):
    assert look(what) == [{"node": "lookTop", "count": 5, "take": {"filter": {"of": "card", **expected}, "upTo": 1},
                           "rest": "bottomRandom"}]


@pytest.mark.parametrize("what", ["a Human or artifact", "a green", "a blue or artifact", "a noncreature, nonland",
                                  "a land or legendary Turtle", "an instant, sorcery, or Dragon",
                                  "a Mount creature card or a Plains"])
def test_a_look_the_manifest_cannot_ask_is_refused_by_name(what):
    """`looked` takes no `anyOf`, no color and no "non": each of these would take a wrong card."""
    got = look(what)
    assert isinstance(got, Refused) and got.construct == "look_top_filter"


@pytest.mark.parametrize("rest", ["on the bottom of your library in any order", "into your graveyard"])
def test_the_rest_goes_to_the_bottom_at_random_only(rest):
    got = look("an Elf, Swamp, or Forest", rest)
    assert isinstance(got, Refused) and got.construct == "look_top_rest"
