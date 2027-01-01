"""Card checker, one part: the word tables, and small helpers for a pattern of wordings.

Independent of the compiler like `render_check.py`: it imports nothing from it."""

import re
import itertools

NUM = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen".split()
COLOR = {"W": "white", "U": "blue", "B": "black", "R": "red", "G": "green", "C": "colorless"}
KW = "flying trample vigilance reach defender haste flash lifelink deathtouch menace hexproof indestructible storied shroud fear intimidate prowess wither infect skulk shadow horsemanship convoke improvise changeling".split()
KWN = {k: k for k in KW}; KWN.update(first_strike="first strike", double_strike="double strike", cant_be_blocked="can't be blocked", cant_block="can't block", cant_attack="can't attack")
IRREG = {"plains": "plains", "elf": "elves", "dwarf": "dwarves", "wolf": "wolves", "werewolf": "werewolves", "mercenary": "mercenaries", "ally": "allies", "faerie": "faeries",
         "equipment": "equipment", "sorcery": "sorceries", "enchantment": "enchantments", "merfolk": "merfolk", "samurai": "samurai", "treefolk": "treefolk", "phyrexian": "phyrexians",
         "kithkin": "kithkin", "eldrazi": "eldrazi", "fungus": "funguses", "octopus": "octopuses", "ninja": "ninjas", "shaman": "shamans", "kor": "kor", "myr": "myr", "human": "humans",
         "cyclops": "cyclopes", "homunculus": "homunculi", "pegasus": "pegasus", "locus": "loci", "fish": "fish", "hero": "heroes", "moonfolk": "moonfolk", "jellyfish": "jellyfish", "thrull":"thrulls",
         "fox": "foxes","sphinx":"sphinxes","harpy":"harpies","fractal":"fractals"}
TYPES = {"Creature", "Artifact", "Enchantment", "Land", "Planeswalker", "Instant", "Sorcery", "Battle"}

class Unread(Exception): pass
E = re.escape
def alt(*xs): 
    xs = list(dict.fromkeys(xs)); return xs[0] if len(xs) == 1 else "(?:" + "|".join(xs) + ")"
def opt(x): return f"(?:{x})?"
def plural(w):
    w = w.lower()
    if w in IRREG: return IRREG[w]
    if w.endswith("man") and w not in ("human", "shaman"): return w[:-3] + "men"
    if re.search(r"(s|x|ch|sh)$", w): return w + "es"
    if re.search(r"[^aeiou]y$", w): return w[:-1] + "ies"
    return w + "s"
def num(n):
    if not isinstance(n, int): raise Unread(f"number {n}")
    return alt(NUM[n], str(n)) if 0 <= n < len(NUM) else str(n)
def lst(xs, conj):
    xs = list(xs)
    if len(xs) == 1: return xs[0]
    if len(xs) == 2: return f"{xs[0]} {conj} {xs[1]}"
    return ", ".join(xs[:-1]) + f",? {conj} " + xs[-1]
def perm(xs, conj, limit=4):
    if len(xs) > limit: return lst(xs, conj)
    return alt(*[lst(p, conj) for p in itertools.permutations(xs)])
def need(o, allowed, what):
    x = set(o) - set(allowed.split())
    if x: raise Unread(f"{what}: {','.join(sorted(x))}")
def kwtext(k):
    if k not in KWN: raise Unread(f"keyword {k}")
    return KWN[k]
def signed(n): return ("+" if n >= 0 else "-") + str(abs(n))
def pt(p, t):
    # printed zero takes the sign of the other half
    s = lambda a, b: ("-0" if a == 0 and b < 0 else signed(a))
    return E(s(p, t) + "/" + s(t, p))
