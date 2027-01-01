"""English plurals of subtypes (ruling 2026-11-25).

A data table, never a guess: "+s" where the ending is safe, the explicit lists below for irregular, invariant and
unsafe-ending-but-regular plurals, and nothing else. A subtype that neither covers has no plural, which the compiler
reports as a named blocker (`trigger:watcher subtypes plural`) instead of writing or reading a made-up word.
Every key in `IRREGULAR` must be in the manifest's subtype list (tests/test_plurals.py checks each).
"""

from __future__ import annotations

import re

IRREGULAR: dict[str, str] = {
    # irregular
    "Dwarf": "Dwarves", "Elf": "Elves", "Wolf": "Wolves", "Werewolf": "Werewolves", "Mouse": "Mice",
    "Fungus": "Fungi", "Cyclops": "Cyclopes", "Ox": "Oxen", "Homunculus": "Homunculi", "Pegasus": "Pegasi",
    "Locus": "Loci", "Octopus": "Octopuses", "Platypus": "Platypuses", "Walrus": "Walruses",
    "Phoenix": "Phoenixes", "Sphinx": "Sphinxes", "Fox": "Foxes", "Leech": "Leeches", "Hero": "Heroes",
    "Harpy": "Harpies", "Ally": "Allies", "Army": "Armies", "Spy": "Spies", "Mercenary": "Mercenaries",
    # the same word in the plural
    "Fish": "Fish", "Jellyfish": "Jellyfish", "Starfish": "Starfish", "Aurochs": "Aurochs", "Elk": "Elk",
    "Sheep": "Sheep", "Merfolk": "Merfolk", "Treefolk": "Treefolk", "Moonfolk": "Moonfolk", "Kithkin": "Kithkin",
    "Eldrazi": "Eldrazi", "Thalakos": "Thalakos", "Astartes": "Astartes", "Custodes": "Custodes",
    "Caribou": "Caribou", "Bison": "Bison", "Equipment": "Equipment",
    # regular, but the ending is one the "+s" rule does not trust
    "Nymph": "Nymphs", "Wraith": "Wraiths", "Slith": "Sliths", "Serf": "Serfs",
    "Lhurgoyf": "Lhurgoyfs", "Hippo": "Hippos", "Rhino": "Rhinos", "Armadillo": "Armadillos", "Kangaroo": "Kangaroos",
    "Hippogriff": "Hippogriffs",
}

# Endings after which "+s" is not the whole story (-es, -ves, -ies, -oes, invariants): no plural unless listed.
_UNSAFE = re.compile(r"(?:s|x|z|h|f|o)$|[^aeiou]y$", re.IGNORECASE)


def plural_of(subtype: str) -> str | None:
    """The plural of a subtype, or None when the table cannot spell it."""
    if subtype in IRREGULAR:
        return IRREGULAR[subtype]
    if not subtype or _UNSAFE.search(subtype):
        return None
    return subtype + "s"


def build_table(subtypes) -> dict[str, str]:
    """{subtype: plural} for the manifest's subtype list; a subtype with no plural is absent."""
    return {s: p for s in subtypes if (p := plural_of(s)) is not None}


def singular_of(word: str, table: dict[str, str]) -> str | None:
    """The subtype whose table plural is `word` (case-insensitive), else None. Exactly the table's spelling."""
    low = word.lower()
    for sub in sorted(table):
        if table[sub].lower() == low:
            return sub
    return None
