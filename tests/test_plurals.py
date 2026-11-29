"""Ruling 2026-11-25: subtype plurals are a data table built from the manifest's subtype list.

Regular "+s" where the ending is safe, an explicit list for irregular and invariant plurals, and nothing else: a
subtype the table cannot spell stays a named blocker and is never guessed.
"""

import copy
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

import perchance_batch as pb  # noqa: E402
import ranking_blockers as ur  # noqa: E402
from mtg_compiler import plurals  # noqa: E402
from mtg_compiler.roundtrip_v06 import Unrenderable, render_ability, render_selector  # noqa: E402
from mtg_compiler.version import ENGINE_VERSION  # noqa: E402

MANIFEST = json.loads((ROOT / f"capabilities-{ENGINE_VERSION}.json").read_text(encoding="utf-8"))
SUBTYPES = MANIFEST["v06"]["subtypes"]


@pytest.mark.parametrize("sub,plural", sorted(plurals.IRREGULAR.items()))
def test_every_explicit_entry_is_a_manifest_subtype_with_that_plural(sub, plural):
    assert sub in SUBTYPES, f"{sub} is not in the manifest subtype list"
    assert plurals.plural_of(sub) == plural


def test_the_named_irregulars():
    for sub, plural in (("Dwarf", "Dwarves"), ("Elf", "Elves"), ("Wolf", "Wolves"), ("Werewolf", "Werewolves"), ("Mouse", "Mice"),
                        ("Fungus", "Fungi"), ("Ox", "Oxen"), ("Fox", "Foxes"), ("Harpy", "Harpies"), ("Ally", "Allies"),
                        ("Fish", "Fish"), ("Merfolk", "Merfolk"), ("Elk", "Elk"), ("Sheep", "Sheep")):
        assert plurals.plural_of(sub) == plural, sub


def test_regular_plurals_add_s_only_after_a_safe_ending():
    for sub in ("Goblin", "Zombie", "Human", "Monkey", "Toy", "Giraffe", "Time Lord", "Ooze"):
        assert plurals.plural_of(sub) == sub + "s", sub


def test_an_unsafe_ending_not_in_the_explicit_list_has_no_plural_and_is_never_guessed():
    for sub in ("Nautilus", "Angrath", "Plains", "Sloth", "Gith", "Zorblax"):
        assert sub not in plurals.IRREGULAR
        assert plurals.plural_of(sub) is None, sub


def test_the_table_is_built_from_the_manifest_subtype_list():
    table = plurals.build_table(SUBTYPES)
    assert table["Dwarf"] == "Dwarves" and table["Goblin"] == "Goblins"
    assert "Nautilus" not in table and "Zorblax" not in table
    assert set(table) <= set(SUBTYPES)
    assert plurals.build_table(["Goblin", "Dwarf"]) == {"Goblin": "Goblins", "Dwarf": "Dwarves"}
    assert plurals.singular_of("dwarves", table) == "Dwarf" and plurals.singular_of("Fish", table) == "Fish"
    assert plurals.singular_of("dwarfs", table) is None and plurals.singular_of("nautiluses", table) is None


def test_the_selector_renders_a_subtype_plural():
    base = {"of": "permanent", "controller": "you"}
    assert render_selector({**base, "subtypes": ["Dwarf"]}, plural=True) == "Dwarves you control"
    assert render_selector({**base, "subtypes": ["Goblin", "Elf"]}, plural=True) == "Goblins or Elves you control"
    assert render_selector({**base, "types": ["Creature"], "subtypes": ["Dwarf"]}, plural=True) == "Dwarf creatures you control"
    assert render_selector({**base, "other": True, "subtypes": ["Dwarf"]}, plural=True) == "other Dwarves you control"
    assert render_selector({**base, "subtypes": ["Dwarf"]}) == "Dwarf permanent you control"          # singular unchanged
    with pytest.raises(Unrenderable):
        render_selector({**base, "subtypes": ["Nautilus"]}, plural=True)
    with pytest.raises(Unrenderable):
        render_selector({**base, "notSubtypes": ["Dwarf"]}, plural=True)
    ab = {"kind": "triggered", "trigger": {"on": "attacks", "oneOrMore": True, "source": {**base, "subtypes": ["Dwarf"]}}, "effects": []}
    assert render_ability(ab).startswith("whenever one or more Dwarves you control attack, ")


def covered(line, type_line="Creature — Dwarf"):
    c, n = pb.coverage(line, "Test Card", type_line, MANIFEST)
    return c == n and n > 0


def test_one_or_more_of_a_subtype_is_recognised_with_the_table_plural_only():
    assert pb._watcher("whenever one or more dwarves you control attack, draw a card", MANIFEST)["subtype"] == "Dwarf"
    assert pb._watcher("whenever one or more fish you control attack, draw a card", MANIFEST)["subtype"] == "Fish"
    assert pb._watcher("whenever one or more goblins you control attack, draw a card", MANIFEST)["subtype"] == "Goblin"
    assert pb._watcher("whenever one or more dwarfs you control attack, draw a card", MANIFEST) is None      # not the table's plural
    assert covered("Whenever one or more Dwarves you control attack, draw a card.")
    assert covered("Whenever one or more Fish you control attack, draw a card.")
    assert not covered("Whenever one or more Dwarfs you control attack, draw a card.")
    assert not covered("Whenever one or more Nautiluses you control attack, draw a card.")


def test_an_unresolved_subtype_plural_is_a_named_blocker():
    line = "Whenever one or more Nautiluses you control attack, draw a card."
    got = ur.blockers(line, "Test Card", "Creature — Dwarf", MANIFEST, ())
    assert got == {"trigger:watcher subtypes plural"}
    assert ur.blockers("Whenever one or more Dwarves you control attack, draw a card.", "Test Card", "Creature — Dwarf", MANIFEST, ()) == frozenset()
    assert ur.blockers("Whenever another Nautilus you control attacks, draw a card.", "Test Card", "Creature — Dwarf", MANIFEST, ()) == frozenset()


def test_removing_a_subtype_from_the_manifest_removes_its_plural():
    m = copy.deepcopy(MANIFEST)
    m["v06"]["subtypes"].remove("Dwarf")
    assert pb._watcher("whenever one or more dwarves you control attack, draw a card", m) is None


def test_equipment_is_its_own_plural():                      # finding 2 of 563b1c0
    assert plurals.plural_of("Equipment") == "Equipment"
    table = plurals.build_table(SUBTYPES)
    assert plurals.singular_of("Equipment", table) == "Equipment"
    assert plurals.singular_of("Equipments", table) is None
