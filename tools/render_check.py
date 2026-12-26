#!/usr/bin/env python3
"""Card checker, part 1: turn each compiled card back into rules text and compare it with the official text.

Extends the user's script of 2026-12-23 (ruling COMPILER-2026-12-23-c9a section 4). New wordings are written from what
the JSON means (schema/COMPILER_README.md), never from the pattern that produced it.

Independent of the compiler: it imports nothing from it and reads only the compiled JSON and the printed card.
Every ability is rendered to a pattern of wordings that mean exactly what the ability does. A card is
  match    every printed line is accounted for by exactly one group of abilities, and every ability by a line
  flag     something printed is not in the card, or the card has something that is not printed
  unread   the card uses a field this checker has no wording for (never silently passed)
"""
import json, re, sys, unicodedata, itertools, collections

NUM = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen".split()
COLOR = {"W": "white", "U": "blue", "B": "black", "R": "red", "G": "green", "C": "colorless"}
KW = "flying trample vigilance reach defender haste flash lifelink deathtouch menace hexproof indestructible storied shroud fear intimidate prowess wither infect skulk shadow horsemanship convoke improvise changeling".split()
KWN = {k: k for k in KW}; KWN.update(first_strike="first strike", double_strike="double strike", cant_be_blocked="can't be blocked", cant_block="can't block")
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

# ------------------------------------------------------------------ selectors
SELF = "~"
def types_sub(sel, pl, card):
    """adjectives + noun"""
    adj, noun = [], None
    f = plural if pl else (lambda w: w.lower())
    st = sel.get("supertypes", [])
    if sel.get("attacking") or sel.get("state") == ["attacking"]: adj.append("attacking")
    if sel.get("state") == ["blocking"]: adj.append("blocking")
    if sel.get("state") == ["tapped"]: adj.append("tapped")
    if sel.get("state") and sel["state"] not in (["attacking"], ["blocking"], ["tapped"]): raise Unread(f"state {sel['state']}")
    if sel.get("token") is False: adj.append("nontoken")
    if sel.get("historic"): adj.append("historic")
    for s in sel.get("notSupertypes", []): adj.append("non" + s.lower())
    for s in st: adj.append(s.lower())
    if sel.get("colors"): adj.append(lst([COLOR[c] for c in sel["colors"]], "and"))
    if sel.get("anyColors"): adj.append(perm([COLOR[c] for c in sel["anyColors"]], "or"))
    for s in sel.get("notSubtypes", []): adj.append("non-" + E(s.lower()))
    for s in sel.get("notTypes", []): adj.append("non" + s.lower())
    subs, ch = [], False
    for s in sel.get("subtypes", []):
        if isinstance(s, dict):
            if s != {"chosen": "creatureType"}: raise Unread(f"subtype {s}")
            ch = True
        else: subs.append(s)
    of = sel.get("of")
    ty = list(sel.get("types", []))
    base = {"permanent": "permanent", "spell": "spell", "card": "card", "any": "source", None: "permanent"}.get(of)
    if of == "card" and card is False: base = "permanent"
    tail_noun = base if of in ("spell", "card") else None
    any_ = [x.lower() for x in sel.get("anyTypes", [])] or [E(x.lower()) for x in sel.get("anySubtypes", [])]
    words = []
    if any_:
        any_ = [x for x in any_]
        if ty and sel.get("anySubtypes") and not subs: pass
        if tail_noun: 
            words.append(alt(perm(any_, "or"), perm(any_, "and"), "(?:and/or)"))
            nounp = [w for w in ty] 
            n = " ".join([x.lower() for x in ty] + [f(tail_noun)])
            return adj, words[0] + " " + n, ch
        n2 = [f(x.replace("\\", "")) for x in (sel.get("anyTypes") or sel.get("anySubtypes"))]
        opts = [perm([E(x) for x in n2], c) for c in ("or", "and", "and/or")]
        if ty == ["Land"] and sel.get("anySubtypes"): return adj, alt(*opts), ch
        if ty: opts = [perm(any_, c) + " " + f(ty[-1]) for c in ("or", "and")] + (opts if ty == ["Creature"] else [])
        elif sel.get("anySubtypes"): opts += [perm(any_, "or") + " " + f("permanent")]
        return adj, alt(*opts), ch
    subw = [E(s.lower()) for s in subs]
    land_sub = {"Forest", "Island", "Swamp", "Mountain", "Plains", "Desert", "Cave", "Gate"}
    forms = []
    if tail_noun:
        core = subw + [t.lower() for t in ty] + [f(tail_noun)]
        forms.append(" ".join(core))
        if subs and ty == ["Land"]: forms.append(" ".join(subw + [f(tail_noun)]))
    else:
        if ty:
            forms.append(" ".join(subw + [t.lower() for t in ty[:-1]] + [f(ty[-1])]))
            if len(ty) == 2: forms.append(" ".join(subw + [ty[1].lower(), f(ty[0])]))
            if subs and ty == ["Land"] and set(subs) <= land_sub: forms.append(" ".join(subw[:-1] + [E(f(subs[-1]))]))
        elif subs:
            forms.append(" ".join(subw[:-1] + [E(f(subs[-1]))]))
            forms.append(" ".join(subw + [f("permanent")]))
        else: forms.append(f(base))
    if sel.get("token") is True:
        forms = [" ".join(subw + [t.lower() for t in ty] + [f("token")])]
    return adj, alt(*forms), ch

SELF_FIELDS = "self"
SELKEYS = "of mode controller types subtypes supertypes notTypes notSubtypes notSupertypes anyTypes anySubtypes token other colors anyColors stats zone keywords anyKeywords notKeywords state attacking commander attachedBy quantity attackedThisTurn relation ref anyOf self historic sharesWithHost"
def suffix(sel, pl):
    out = ""
    ks = []
    if sel.get("attackedThisTurn"): out += " that attacked this turn"
    if sel.get("sharesWithHost"):   # 0.45
        what = {"color": "color", "creatureType": "creature type"}[sel["sharesWithHost"]]
        out += f" that share{'' if pl else 's'} a {what} with equipped creature"
    if sel.get("keywords"): out += " with " + lst([kwtext(k) for k in sel["keywords"]], "and")
    if sel.get("anyKeywords"): out += " with " + lst([kwtext(k) for k in sel["anyKeywords"]], alt("or", "and/or"))
    if sel.get("notKeywords") and len(sel["notKeywords"]) > 1: out += " that doesn't have " + lst([kwtext(k) for k in sel["notKeywords"]], "or")
    elif sel.get("notKeywords"): out += " without " + lst([kwtext(k) for k in sel["notKeywords"]], alt("or", "and"))
    st = sel.get("stats") or []
    if st == [{"stat": "power", "op": "<", "value": {"kind": "statOf", "stat": "power", "of": "source"}}]:
        return out + " with power less than ~'s power"
    def one(s):
        need(s, "stat op value", "stat")
        nm = {"power": "power", "toughness": "toughness", "manaValue": "mana value"}[s["stat"]]
        return nm, s["op"], s["value"]
    st = [one(s) for s in st]
    if len(st) == 2 and st[0][0] == st[1][0] and {st[0][1], st[1][1]} == {">=", "<="}:
        lo = [v for _, o, v in st if o == ">="][0]; hi = [v for _, o, v in st if o == "<="][0]
        if hi != lo + 1: raise Unread("range")
        out += f" with {st[0][0]} {lo} or {hi}"
    else:
        for nm, op, v in st:
            w = {">=": "greater", "<=": "less", "==": None, "=": None}[op]
            out += f" with {nm} {v}" + (f" or {w}" if w else "")
    if sel.get("attachedBy"):
        a = sel["attachedBy"]; need(a, "of anySubtypes subtypes types", "attachedBy")
        x = a.get("anySubtypes") or a.get("subtypes")
        m = {"Aura": "enchanted", "Equipment": "equipped"}
        if set(x) <= set(m): return out + "\x00" + alt(perm([m[y] for y in x], "or"))
        raise Unread("attachedBy")
    return out
def ctrl(sel, pl):
    # 'an opponent controls' and 'you don't control' are the same set where nobody is on your team
    c = sel.get("controller")
    if c is None: return ""
    if c == "defendingPlayer": return " defending player controls"
    if sel.get("of") == "spell":
        return {"you": " you cast", "opponent": alt(" your opponents cast", " an opponent casts")}[c]
    if sel.get("of") == "card": 
        if sel.get("zone") == "graveyard": return ""
        return {"you": " you own"}[c]
    return {"you": " you control", "opponent": alt(" your opponents control", " an opponent controls", " you don't control")}[c]
def zone(sel):
    z = sel.get("zone")
    if z is None: return ""
    if z != "graveyard": raise Unread(f"zone {z}")
    return {"you": " (?:from|in) your graveyard", "opponent": " (?:from|in) an opponent's graveyard", None: " (?:from|in) a graveyard"}[sel.get("controller")]
def of_card_permanent(sel):
    return sel.get("of") == "card" and sel.get("anyOf") == [{"types": [t]} for t in ("Artifact", "Creature", "Enchantment", "Land", "Planeswalker")]
def noun(sel, pl=False, lead=None):
    """noun phrase without determiner"""
    need(sel, SELKEYS, "selector")
    if sel.get("of") not in ("permanent", "card", "spell", "any"): raise Unread(f"selector of {sel.get('of')}")
    for k in ("other", "quantity", "ref", "relation", "self", "mode"):
        if sel.get(k): raise Unread(f"unrendered {k}")
    ab = None
    if sel.get("anyOf"):
        if of_card_permanent(sel):      # 110.4a: every permanent type a card can have
            return noun({k: v for k, v in sel.items() if k != "anyOf"}, pl).replace("card", "permanent card")
        if [x for x in sel["anyOf"]] == [{"state": ["attacking"]}, {"state": ["blocking"]}]: ab = "attacking or blocking"; sel = {k: v for k, v in sel.items() if k != "anyOf"}
        else:
            base = {k: v for k, v in sel.items() if k not in ("anyOf", "zone", "controller")}
            tail = {k: v for k, v in sel.items() if k in ("controller",)}
            return perm([noun({**base, **x}, pl) for x in sel["anyOf"]], "or") + ctrl(sel, pl) + zone(sel)
    adj, n, ch = types_sub(sel, pl, None)
    if ab: adj = [ab] + adj
    suf = suffix(sel, pl); pre = ""
    if "\x00" in suf: suf, pre = suf.split("\x00"); adj = [pre] + adj
    if sel.get("commander"): 
        if set(sel) - set("of commander types controller mode other".split()): raise Unread("commander")
        n = alt(plural("commander") if pl else "commander", "commander creatures" if pl else "commander creature")
    if ch: suf = "(?: of the chosen type| of that type)" + suf
    a = " ".join(adj); body = (a + " " if a else "") + n
    c = ctrl(sel, pl)
    bodies = [body + c + suf + zone(sel)]
    if pre: bodies.append(re.sub("^" + re.escape(pre + " "), "", body) + c + (" that are " if pl else " that's ") + pre + suf)
    if suf and c: bodies.append(body + suf + c + zone(sel))
    return alt(*bodies)
def article(np): return "(?:a|an) " + np

def pl_target(sel, ctx, subj=False):
    """a player selector"""
    need(sel, "of controller mode ref", "player selector")
    if sel.get("of") != "player": raise Unread(f"player selector of {sel.get('of')}")
    r = sel.get("ref")
    if r == "triggerPlayer": return alt("that player", "them", "they", "that creature's controller", "its controller", "that permanent's controller")
    if r == "targetController": return alt("its controller", "that creature's controller", "that player")
    if r: raise Unread(f"player ref {r}")
    m, c = sel.get("mode"), sel.get("controller")
    if m == "target": return {"opponent": "target opponent", None: "target player"}[c]
    if c == "you" and m in (None, "each"): return "you"
    if m == "each": return {"opponent": alt("each opponent", "each of your opponents"), None: "each player"}[c]
    if m is None and c is None: return "a player"
    if m is None and c == "opponent": return "an opponent"
    raise Unread(f"player {sel}")

def obj(sel, ctx, plural_ok=True):
    """An effect's object: 'target creature you control', 'each ...', '~', 'it'."""
    if sel == "self" or sel.get("self"):
        if isinstance(sel, dict): need(sel, "self", "self selector")
        return SELF if not ctx.get("selfsrc") else alt(SELF, "it")
    if sel.get("of") == "player": return pl_target(sel, ctx)
    if sel.get("relation") == "host":
        need(sel, "of relation types", "host"); return alt("equipped creature", "enchanted creature", "enchanted permanent", "enchanted land") if not ctx.get("hostsrc") else alt("equipped creature", "enchanted creature", "enchanted land", "it", "that creature")
    r = sel.get("ref")
    if r == "triggerObject": return alt("it", "that creature", "that permanent", "that card", "that spell", "that artifact", "that enchantment", "that land", "that equipment", "that token")
    if r == "chosenTarget": return alt("it", "that creature", "that permanent", "that land")
    if r == "movedByPreviousEffect": return alt("it", "that card", "those cards")
    if r == "createdByPreviousEffect": return "it"
    if r: raise Unread(f"ref {r}")
    m = sel.get("mode"); other = sel.get("other")
    if sel.get("of") == "any" and m == "target":
        need(sel, "of mode other notSubtypes", "any target")
        if sel.get("notSubtypes"): return "any target that isn't " + article(sel["notSubtypes"][0].lower())
        return "any other target" if other else "any target"
    if sel.get("of") == "player": return pl_target(sel, ctx)
    q = sel.get("quantity")
    s2 = {k: v for k, v in sel.items() if k not in ("mode", "other", "quantity")}
    if m == "target":
        o = "another " if other else ""
        if q:
            if q.get("kind") != "upTo": raise Unread("quantity")
            n = q.get("n")
            if n is None: return f"any number of (?:other )?target {noun(s2, True)}" if not other else f"any number of other target {noun(s2, True)}"
            if n == {"kind": "x"}: return f"up to x {'other ' if other else ''}target {noun(s2, True)}"
            return f"up to {num(n)} {'other ' if other else ''}target {noun(s2, n > 1)}"
        return f"{o}target {noun(s2)}"
    if m == "each":
        o = "other " if other else ""
        return alt(f"each {o}{noun(s2)}", f"all {o}{noun(s2, True)}", f"{o}{noun(s2, True)}")
    if m == "chosen" or m is None:
        return (f"another {noun(s2)}" if other else article(noun(s2)))
    if m == "random": return f"(?:a|an) {noun(s2)}"
    raise Unread(f"mode {m}")

# ------------------------------------------------------------------ amounts
def count_of(a, ctx, plural_noun=True, singular=False):
    """noun phrase counted by a count amount"""
    k = a.get("kind")
    if k == "count":
        need(a, "kind of times", "count"); s = a["of"]
        s2 = {x: y for x, y in s.items() if x not in ("mode", "other")}
        o = "other " if s.get("other") else ""
        if s.get("of") == "player":
            return {"opponent": alt("opponents you have", "opponent you have", "opponent"), None: "player"}[s.get("controller")]
        n = noun(s2, not singular)
        bf = "(?: on the battlefield)?" if s.get("attacking") or s.get("state") else "" if s.get("controller") or s.get("zone") or s.get("of") == "card" else " on the battlefield"
        return o + n + bf
    if k == "attachedTo":
        need(a, "kind of to times", "attachedTo"); s = a["of"]
        if a["to"] != "affected": raise Unread("attachedTo")
        return noun({"of": "permanent", **s}, not singular) + " attached to (?:it|~|equipped creature|that creature)"
    if k == "countersOn":
        need(a, "kind counter of", "countersOn")
        if a["of"] != "source": raise Unread("countersOn")
        return ("counters" if not singular else "counter").join([a["counter"] + " ", " on ~"])
    if k == "sharesType":
        need(a, "kind of with", "sharesType"); return "other " + noun(a["of"], not singular) + " that shares a creature type with it"
    if k == "keywordValue": return f"point of {a['keyword']} it has"
    raise Unread(f"amount {k}")
def amount_x(a, ctx):
    """'the number of ...' style text for X"""
    k = a["kind"]
    if k == "x": need(a, "kind", "x"); return "x"
    if k in ("count", "attachedTo", "countersOn"):
        t = a.get("times", 1); c = f"the number of {count_of(a, ctx)}"
        return {1: c, 2: f"twice {c}", 3: f"three times {c}", 4: f"four times {c}"}[t]
    if k == "greatest":
        need(a, "kind stat of", "greatest"); s = a["of"]; st = {"power": "power", "toughness": "toughness", "manaValue": "mana value"}[a["stat"]]
        s2 = {x: y for x, y in s.items() if x not in ("mode", "other")}
        return f"the greatest {st} among {'other ' if s.get('other') else ''}{noun(s2, True)}"
    if k == "eventAmount": return alt("that much", "that many")
    if k == "statOf":
        need(a, "kind stat of", "statOf"); st = {"power": "power", "toughness": "toughness", "manaValue": "mana value"}[a["stat"]]
        if a["of"] == "triggerObject": return alt(f"its {st}", f"that creature's {st}", f"that spell's {st}")
        if a["of"] == "target": return alt(f"its {st}", f"that creature's {st}", f"that artifact's {st}")
        raise Unread("statOf")
    if k == "diceResult": return "the result"
    if k == "opponentsWhoControl":   # 0.49
        need(a, "kind of", k); return "the number of opponents who control " + article(noun(a["of"]))
    raise Unread(f"amount {k}")

def amt_phrase(before, after, n, ctx, one=None, unit=None):
    """'gain 3 life' / 'gain X life, where X is ...' / 'gain life equal to ...' / 'gain 1 life for each ...'"""
    if isinstance(n, int): return before + (one if n == 1 and one else num(n)) + after
    if n["kind"] == "destroyedThisWay": return before + "1" + after + " for each permanent destroyed this way"
    x = amount_x(n, ctx); outs = [f"{before}x{after}, where x is {x}"]
    unitw = after.strip()
    if n["kind"] == "eventAmount": outs.append(before + x + after)
    outs.append(f"{before.rstrip()} {unitw} equal to {x}")
    if n["kind"] in ("count", "attachedTo", "countersOn"):
        t = n.get("times", 1)
        outs.append(before + (alt(one, "1") if one and t == 1 else num(t)) + (after if t == 1 or one is None or unit is None else unit) + " for each " + count_of(n, ctx, singular=True))
    return alt(*outs)

# ------------------------------------------------------------------ conditions
def cond(c, ctx, neg=False):
    k = c["condition"]
    if k == "noMonarch" and not neg:   # 0.47
        need(c, "condition", k); return "there is no monarch"
    if k == "graveyardCount" and not neg:   # 0.49
        need(c, "condition selector atLeast", k); s = c["selector"]; need(s, "of zone controller types anyTypes", k)
        if (s.get("of"), s.get("zone"), s.get("controller")) != ("card", "graveyard", "you"): raise Unread("whose graveyard")
        kinds = s.get("anyTypes") or s.get("types") or []
        words = perm([x.lower() for x in kinds], alt("and/or", "or")) + " " if kinds else ""
        return f"there are {num(c['atLeast'])} or more {words}cards in your graveyard"
    if k == "controls":
        need(c, "condition selector atLeast", "controls"); s = c["selector"]; n = c.get("atLeast", 1)
        if s.get("controller") not in (None, "you", "opponent"): raise Unread("controls")
        if s.get("anySubtypes") and set(s) <= {"of", "anySubtypes", "types", "controller"} and n == 1 and s.get("controller") != "opponent": return "you control " + perm([article(x.lower()) for x in s["anySubtypes"]], "or")
        who = "an opponent controls" if s.get("controller") == "opponent" else "you control"
        s2 = {x: y for x, y in s.items() if x not in ("other", "controller", "mode")}
        if n == 1: return who + (" another " + noun(s2) if s.get("other") else " " + alt(article(noun(s2)), "one or more " + noun(s2, True)))
        return who + f" {num(n)} or more {'other ' if s.get('other') else ''}{noun(s2, True)}"
    if k == "not":
        i = c["of"]
        if i["condition"] == "controls":
            s = i["selector"]; s2 = {x: y for x, y in s.items() if x not in ("other", "controller")}; n = i.get("atLeast", 1); o = "other " if s.get("other") else ""
            if n > 1: return f"you control {num(n-1)} or fewer {o}{noun(s2, True)}"
            return f"you (?:control no|don't control any) {o}{noun(s2, True)}"
        if i["condition"] == "turn": return "it's not your turn"
        raise Unread("not " + i["condition"])
    if k == "any": return perm([cond(x, ctx) for x in c["of"]], "or") if not all(x["condition"] == "controls" and x.get("atLeast", 1) == 1 for x in c["of"]) else \
        "you control " + perm([article(noun({a: b for a, b in x["selector"].items() if a != "controller"})) for x in c["of"]], "or")
    if k == "opponents": return f"you have {num(c['atLeast'])} or more opponents"
    if k == "turn":
        need(c, "condition whose", "turn")
        return alt("it's your turn") if c["whose"] == "you" else "it's not your turn"
    if k == "enduringStory": return "you have an enduring story"
    if k == "resultBeats":
        need(c, "condition amount orAtLeast", k)
        if c["amount"] != {"kind": "eventAmount"}: raise Unread("result beats")
        return f"the result is greater than the damage dealt or the result is {c['orAtLeast']}"
    if k == "host":
        s = c["selector"]; s2 = {x: y for x, y in s.items()}
        if len(s) < 2: raise Unread("host condition")
        if set(s) == {"of", "supertypes"}: return "(?:equipped|enchanted) creature is legendary"
        if set(s) == {"of", "colors"}: return "(?:equipped|enchanted) creature is " + COLOR[s["colors"][0]]
        return "(?:equipped|enchanted) creature is " + article(noun(s2))
    if k == "is":
        s = c["selector"]
        if c.get("of") == "target": return "it's " + article(noun(s))
        if s.get("attachedBy") and set(s) == {"of", "attachedBy"}: return "(?:~ is|it's) " + perm([{"Aura": "enchanted", "Equipment": "equipped"}[z] for z in s["attachedBy"].get("anySubtypes") or s["attachedBy"]["subtypes"]], "or")
        raise Unread("is")
    if k == "step" and c.get("step") == "endOfCombat": return "it's the end of combat"
    if k == "firstCombatPhase": return "it's the first combat phase of the turn"
    if k == "controlsEach":
        need(c, "condition types", k)
        return "you control " + perm([article(x.lower()) for x in c["types"]], "and")
    raise Unread(f"condition {k}")

# ------------------------------------------------------------------ costs
def cost(c, ctx, verb=True):
    k = c["cost"]
    if k == "tap": return E("{t}")
    if k == "untap": need(c, "cost", "untap"); return E("{q}")
    if k == "exert": need(c, "cost", "exert"); return "exert ~"
    if k == "mana": need(c, "cost amount", "mana cost"); return E(c["amount"].lower())
    if k == "payLife": need(c, "cost amount", "life"); return f"pay {num(c['amount'])} life"
    if k == "sacrifice":
        need(c, "cost selector count", "sacrifice"); s = c["selector"]
        if s.get("self"): return "sacrifice ~"
        n = c.get("count", 1); s2 = {x: y for x, y in s.items() if x not in ("controller", "other")}
        if s.get("controller") not in (None, "you"): raise Unread("sacrifice whose")
        if n > 1: return f"sacrifice {num(n)} {'other ' if s.get('other') else ''}{noun(s2, True)}"
        return "sacrifice " + ("another " + noun(s2) if s.get("other") else article(noun(s2)))
    if k == "discard":
        need(c, "cost count selector", "discard"); s = c.get("selector"); n = c.get("count", 1)
        if s and s.get("self"): return "discard ~"
        if s: return "discard " + article(noun({**s, "of": "card"}))
        return "discard " + ("a card" if n == 1 else f"{num(n)} cards")
    if k == "removeCounters":
        need(c, "cost kind count", "removeCounters"); n = c["count"]; kd = {"p1p1": E("+1/+1")}.get(c["kind"], c["kind"])
        if n == {"kind": "x"}: return f"remove x {kd} counters from ~"
        return f"remove {'(?:a|an) ' + kd + ' counter' if n == 1 else num(n) + ' ' + kd + ' counters'} from ~"
    if k == "loyalty":
        need(c, "cost amount", k); n = c["amount"]
        return E(("+" if n > 0 else "-" if n < 0 else "") + str(abs(n)))
    if k == "exile":
        need(c, "cost selector", "exile cost")
        if c["selector"] != {"self": True}: raise Unread("exile cost")
        return "exile ~"
    raise Unread(f"cost {k}")

# ------------------------------------------------------------------ effects
DUR = {"untilEndOfTurn": "until end of turn"}
def subj_verb(s, plain, third):
    """'target creature gets' v 'creatures you control get'"""
    return s, plain, third
def grp_subject(sel, ctx, verb_s, verb_p):
    """subject + agreeing verb"""
    if sel.get("mode") == "each" and not sel.get("of") == "player":
        s2 = {k: v for k, v in sel.items() if k not in ("mode", "other")}; o = "other " if sel.get("other") else ""
        return alt(f"each {o}{noun(s2)} {verb_s}", f"(?:all )?{o}{noun(s2, True)} {verb_p}")
    if sel.get("quantity") and sel["quantity"].get("n", 2) != 1: return obj(sel, ctx) + f" (?:each )?{verb_p}"
    return obj(sel, ctx) + " " + verb_s
def player_verb(sel, ctx, third):
    """'you gain'/'target player gains'; also imperative when it is you"""
    p = pl_target(sel, ctx); plain = {"draws": "draw", "discards": "discard", "gains": "gain", "loses": "lose", "creates": "create", "scries": "scry", "sacrifices": "sacrifice", "rolls": "roll", "searches": "search"}[third]
    return (alt(plain, f"you {plain}") if p == "you" else p + " " + third if "they" not in p else alt(p + " " + third, "they " + plain))

def pump_group(es, ctx):
    """pump and grantKeyword effects on one target with one duration, as one sentence"""
    t = es[0]["target"]; parts = []; kws = []; pump = None
    for e in es:
        if e["node"] == "pump":
            if pump: raise Unread("two pumps on one target")
            pump = e
        elif e.get("keyword") == "protection" and e.get("from") == {"colors": [{"chosen": "color"}]}:
            kws.append("chosen_protection")
        else: kws += e.get("keywords") or [e["keyword"]]
    wherex = ""
    if pump:
        p, q = pump["power"], pump["toughness"]
        if isinstance(p, int) and isinstance(q, int): g = pt(p, q)
        else:
            dyn = p if not isinstance(p, int) else q
            if not isinstance(p, int) and not isinstance(q, int) and p != q: raise Unread("pump amounts")
            g = E(("+x" if not isinstance(p, int) else signed(p)) + "/" + ("+x" if not isinstance(q, int) else signed(q)))
            wherex = "" if dyn == {"kind": "x"} else ", where x is " + amount_x(dyn, ctx)
        parts.append(("gets", "get", g))
    if kws:
        kk = ["protection from " + ctx["chosen"] if k == "chosen_protection" else kwtext(k) for k in kws]
        block = [k for k in kk if k.startswith("can't")]; plain = [k for k in kk if not k.startswith("can't")]
        if plain: parts.append(("gains", "gain", perm(plain, "and")))
        for b in block: parts.append((b, b, None))
    d = DUR[es[0]["duration"]] if "cant_be_blocked" not in kws else alt("this turn", "until end of turn")
    def join(i):
        ps = [f"{x[i]} {x[2]}" if x[2] else x[i] for x in parts]
        return lst(ps, "and")
    subj = grp_subject(t, ctx, "\x01", "\x02")
    def fill(d1, d2): return d1 + subj.replace("\x01", join(0)).replace("\x02", join(1)) + d2
    return alt(fill("", " " + d + wherex), fill(d + ", ", wherex))

def tokens(e, ctx):
    need(e, "node name power toughness types subtypes colors keywords target count predefined abilities optional entersTapped attacking supertypes", "token")
    n = e.get("count", 1)
    if e.get("predefined"):
        pre = lambda pl: e["predefined"].lower() + (" tokens" if pl else " token")
        post = ""; ptx = ""
    else:
        cols = [COLOR[c] for c in e.get("colors", [])] or ["colorless"]
        sup = "".join(x.lower() + " " for x in e.get("supertypes", []))
        ty = [t.lower() for t in e["types"]]
        ty = (["artifact"] if "artifact" in ty else []) + [t for t in ty if t != "artifact"]
        base = f"{sup}{e['power']}/{e['toughness']} " if "power" in e else sup
        base += lst(cols, "and") + " " + " ".join(E(s.lower()) for s in e.get("subtypes", [])) + " " + " ".join(ty)
        pre = lambda pl: base + (" tokens" if pl else " token")
        nm = e["name"]; std = " ".join(e.get("subtypes", []))
        kw = [kwtext(k) for k in e.get("keywords", [])]; ab = []
        for a in e.get("abilities", []):
            q = alt(*ability(a, {"intoken": True})); ab.append(q if a["kind"] == "keyword" else '"' + q + '"')
        post = (" with " + perm(kw + ab, "and")) if kw or ab else ""
        if nm != std: post = " named " + E(nm.lower()) + post
    tap = "tapped " if e.get("entersTapped") else ""
    if isinstance(n, int):
        t = f"(?:a|an) {tap}{pre(False)}{post}" if n == 1 else f"{num(n)} {tap}{pre(True)}{post}"
        ts = [t]
    else:
        x = amount_x(n, ctx); ts = [f"x {tap}{pre(True)}{post}, where x is {x}", f"a number of {tap}{pre(True)}{post} equal to {x}"]
        if n["kind"] == "count": ts.append((f"(?:a|an) {tap}{pre(False)}" if n.get("times", 1) == 1 else f"{num(n['times'])} {tap}{pre(True)}") + post + f" for each {count_of(n, ctx, singular=True)}")
        if n["kind"] == "eventAmount": ts.append(f"that many {tap}{pre(True)}{post}")
    return player_verb(e["target"], ctx, "creates") + " " + alt(*ts)

def search(e, ctx):
    need(e, "node filter shuffle destination count upTo reveal optional destinations anyNumber library", "search")
    f = {k: v for k, v in e["filter"].items()}
    f.setdefault("of", "card")
    n = e.get("count", 1)
    if "anyOf" in f:
        if set(f) - {"of", "anyOf"}: raise Unread("search anyOf")
        c1 = perm([article(noun({**x, "of": "card"})) for x in f["anyOf"]], "or")
        c1 = alt(c1, article(perm([noun({**x, "of": "permanent"}) for x in f["anyOf"]], "or") + " card"))
    else: c1 = article(noun(f))
    if set(f) == {"of"}: c1 = "a card"
    pls = noun(f, True) if "anyOf" not in f else None
    if e.get("anyNumber"): what = f"any number of {pls}"
    elif e.get("upTo"): what = f"up to {num(n)} {pls}"
    elif n == 1: what = c1
    else: what = f"{num(n)} {pls}"
    many = e.get("anyNumber") or n > 1
    it = alt("it", "that card") if not many else alt("them", "those cards")
    D = {"hand": f"put {it} into your hand", "battlefieldTapped": f"put {it} onto the battlefield tapped", "battlefield": f"put {it} onto the battlefield",
         "graveyard": f"put {it} into your graveyard", "exile": f"exile {it}", "libraryTop": f"put {it} on top" + ("(?: in any order)?" if many else "") }
    if e.get("library"):
        if e["library"] != "targetController": raise Unread("library")
        who = "its controller"; 
        return f"{who} may search their library for {what}, {D[e['destination']]}, then shuffle"
    rv = f", reveal {it}" if e.get("reveal") else ""
    if e.get("destinations"):
        if e["destinations"] != ["battlefieldTapped", "hand"]: raise Unread("destinations")
        d = "put one onto the battlefield tapped and the other into your hand"
    else: d = D[e["destination"]]
    s = "search your library for " + what + rv
    if e["shuffle"] == "beforePlacing": s += f"(?:,|, and)? then shuffle and {d}"
    else: s += f"(?:,|, and| and) {d},? then shuffle"
    return s if not e.get("optional") else s

def damage(e, ctx):
    need(e, "node target amount source optional", "damage")
    src = "~" if not (ctx.get("selfsrc") or ctx.get("sacself")) else alt("~", "it", "he", "she", "they")
    if e.get("source"):
        s = e["source"]
        src = obj(s, ctx) if s.get("ref") or s.get("mode") else (alt("equipped creature", "it", "that creature") if s.get("relation") == "host" else None)
        if src is None: raise Unread("damage source")
        if s.get("ref") == "triggerObject": src = alt(src, "it")
    tg = e["target"]
    if tg.get("mode") == "each" and tg.get("anyOf") and set(tg) == {"of", "mode", "anyOf"}:   # "each A and each B"
        t = " and ".join("each " + noun({"of": tg["of"], **x}) for x in tg["anyOf"])
    else: t = obj(tg, ctx)
    if tg.get("self"): t = alt(t, "itself")
    if e["amount"] == {"kind": "x"}: return f"{src} deals x damage to {t}"
    if ctx.get("dmg2") and isinstance(e["amount"], int): return alt(f"{src} deals {num(e['amount'])} damage to {t}", f"{num(e['amount'])} damage to {t}")
    if isinstance(e["amount"], int): return f"{src} deals {num(e['amount'])} damage to {t}"
    if e["amount"] == {"kind": "discardedThisWay"}: return f"{src} deals x damage to {t}"
    if e["amount"] == {"kind": "statOf", "of": "source", "stat": "power"}:   # the dealer's own power
        return f"{src} deals damage equal to its power to {t}"
    x = amount_x(e["amount"], ctx)
    r = [f"{src} deals x damage to {t}, where x is {x}", f"{src} deals damage to {t} equal to {x}", f"{src} deals damage equal to {x} to {t}"]
    if e["amount"]["kind"] == "eventAmount": r.append(f"{src} deals that much damage to {t}")
    if e["amount"]["kind"] in ("count", "attachedTo"): r.append(f"{src} deals {num(e['amount'].get('times', 1))} damage to {t} for each {count_of(e['amount'], ctx, singular=True)}")
    return alt(*r)

def mana(e, ctx):
    need(e, "node color orColors combinations amount target spendOnly rider couldProduce keep mix", "addMana")
    if e.get("target", {"controller": "you", "of": "player"}) != {"controller": "you", "of": "player"}: raise Unread("mana player")
    n = e.get("amount", 1)
    if e.get("mix"):   # 0.45: an amount of mana in any combination of the five colors
        if e["mix"] != list("WUBRG") or set(e) - set("node amount mix target spendOnly keep".split()): raise Unread("mix")
        r = "add x mana in any combination of colors"
        if n == {"kind": "total", "stat": "power", "of": {"of": "permanent", "types": ["Creature"], "attacking": True}}:
            r += ", where x is the total power of attacking creatures"
        elif n != {"kind": "x"}: raise Unread("mixed mana amount")
        if e.get("spendOnly"):
            r += spend_text(e["spendOnly"])
        if e.get("keep"):
            if e["keep"] != "untilEndOfTurn": raise Unread("keep")
            r += r"\. until end of turn, you don't lose this mana as steps and phases end"
        return r
    if isinstance(n, dict):
        need(n, "kind of", "mana amount")
        if n["kind"] != "count" or set([e.get("color")] + e.get("orColors", [])) != set("WUBRG") or set(e) - set("node color orColors amount target".split()): raise Unread("counted mana")
        return r"choose a color\. add an amount of mana of that color equal to the number of " + count_of(n, ctx)
    two = e.get("combinations") and sorted(sorted(c) for c in e["combinations"]) == sorted(sorted(c) for c in itertools.combinations("WUBRG", 2))
    if two:
        r = "add two mana of different colors"
    elif e.get("couldProduce"):
        s = e["couldProduce"]
        r = f"add one mana of any (?:color|type) that {article(noun(s))} could produce"
    elif e.get("combinations"):
        cs = ["".join("{" + x.lower() + "}" for x in c) for c in e["combinations"]]
        r = "add " + perm([E(c) for c in cs], "or", 3)
    else:
        cols = [e["color"]] + e.get("orColors", [])
        if set(cols) == set("WUBRG"):
            r = f"add (?:one|1) mana of any color" if n == 1 else f"add {num(n)} mana of any one color"
        elif len(cols) == 1:
            r = "add " + E(("{" + cols[0].lower() + "}") * n)
        else: r = "add " + perm([E(("{" + c.lower() + "}") * n) for c in cols], "or", 3)
    if e.get("keep"):
        if e["keep"] != "untilEndOfTurn": raise Unread("keep")
        r += r"\. until end of turn, you don't lose this mana as steps and phases end"
    if e.get("spendOnly"):
        r += spend_text(e["spendOnly"])
    if e.get("rider"):
        r += rider_text(e["rider"])
    return r

def spend_text(so):
    need(so, "cast activate", "spendOnly"); xs = []
    if so.get("cast"):
        s = so["cast"]; ss = s.get("anyOf") or [s]
        s2 = [{k: v for k, v in x.items() if k != "controller"} | {"of": "spell"} for x in ss]
        xs.append("cast " + alt(perm([article(noun(x)) for x in s2], "or"), perm([noun(x, True) for x in s2], alt("or", "and"))))
    if so.get("activate"):
        s = so["activate"]
        xs.append("activate abilities" + ("" if not s or s is True else " of " + alt(noun({**s, "of": "permanent"}, True), article(noun({**s, "of": "permanent"})), noun({**s, "of": "any"}, True))))
    return r"\. spend this mana only to " + " or ".join(xs)

def rider_text(q):
    if "effects" in q:      # 106.6: a delayed trigger on the mana being spent
        need(q, "spentOn effects", "rider"); s = dict(q["spentOn"])
        if s.pop("sharesTypeWith", None) != "commander": raise Unread("rider spell")
        return rf"\. when that mana is spent to cast {article(noun(s))} that shares a creature type with your commander, " + effects(q["effects"], {})
    need(q, "spentOn grantKeyword duration", "rider")
    return rf"\. if (?:any of )?that mana is spent on {article(noun(q['spentOn']))}, it gains {kwtext(q['grantKeyword'])} until end of turn"

def look_top(e, ctx):
    if "destination" in e:     # reveal X plus N, one card of each kind, and an "instead" destination
        need(e, "node count reveal take destination alternative rest", "lookTop"); c = e["count"]; take = e["take"]; alt_ = e["alternative"]
        need(c, "kind plus", "count"); need(take, "each atLeast", "take"); need(alt_, "destination if", "alternative")
        need(alt_["if"], "condition left op right", "compare")
        if (c["kind"], e["reveal"], e["destination"], alt_["destination"], e["rest"], take["atLeast"]) != ("x", True, "hand", "battlefield", "bottomRandom", 1): raise Unread("lookTop shape")
        if (alt_["if"]["condition"], alt_["if"]["left"], alt_["if"]["op"]) != ("compare", {"kind": "x"}, "atLeast"): raise Unread("alternative if")
        kinds = " and/or ".join(article(noun(x)) for x in take["each"])
        rest = "the rest on the bottom of your library in a random order"
        return (f"reveal the top x plus {num(c['plus'])} cards of your library\\. choose {kinds} from among them\\. put those cards into your hand and {rest}\\. "
                f"if x is {alt_['if']['right']} or more, instead put the chosen cards onto the battlefield or into your hand and {rest}")
    need(e, "node count take rest", "lookTop"); take = e["take"]; need(take, "filter upTo", "lookTop take")
    if take["upTo"] != 1: raise Unread("lookTop upTo")
    what = noun(take["filter"]); c = e["count"]; reveal = "you may reveal it and put it into your hand"
    if e["rest"] == "bottomRandom" and c > 1:
        return (f"look at the top {num(c)} cards of your library\\. you may reveal {article(what)} from among them and put it into "
                "your hand\\. put the rest on the bottom of your library in a random order")
    if c != 1 or e["rest"] not in ("top", "topOrGraveyard"): raise Unread("lookTop rest")
    r = f"look at the top card of your library\\. if it's {article(what)}, {reveal}"
    if e["rest"] == "topOrGraveyard": r += r"\. if you don't put the card into your hand, you may put it into your graveyard"
    return r

def move(e, ctx):
    need(e, "node destination target until under delayUntil optional count beneath", "moveZone")
    t = e["target"]; d = e["destination"]
    if "beneath" in e:
        need(e, "node destination target beneath", "put beneath")
        if d != "library" or e["beneath"] != {"kind": "diceResult"}: raise Unread("put beneath")
        return f"put {obj(t, ctx)} into its owner's library just beneath the top x cards of that library, where x is the result"
    if "count" in e:
        if d != "libraryTop" or t != {"of": "card", "zone": "hand", "mode": "chosen", "controller": "you"}: raise Unread("counted move")
        return f"put {num(e['count'])} cards from your hand on top of your library in any order"
    if t.get("of") == "card" and t.get("ref") == "triggerObject" and t.get("subtypes"):
        need(t, "of ref subtypes", "died card")
        if d != "battlefield" or e.get("under") != "you": raise Unread("died card")
        return ("return that card to the battlefield under your control if it's "
                + article(perm([x.lower() for x in t["subtypes"]], "or")) + " card")
    o = obj(t, ctx)
    late = {None: "", "endStep": " at the beginning of the next end step",
            "ownersNextEndStep": " at the beginning of (?:that player's|its owner's) next end step"}.get(e.get("delayUntil"))
    if late is None: raise Unread("delay")
    own = "(?:its|their|that card's|that player's)"
    if d == "hand":
        if t.get("self") and ctx.get("zone") == "graveyard" or t.get("self") and ctx.get("dies"): return f"return {o} (?:from your graveyard )?to (?:your|its owner's) hand"
        if t.get("zone") == "graveyard": return f"return {o} to your hand"
        r = f"return {o} to {own} owners?'?s? hands?"
        if t.get("mode") == "chosen" and t.get("controller") == "you": r = alt(r, f"return {o} to its owner's hand")
        return r
    if d == "exile":
        r = f"exile {o}"
        if e.get("until"):
            if e["until"] != "sourceLeaves": raise Unread("until")
            r += " until ~ leaves the battlefield"
        return r + late
    if d == "battlefield":
        u = {"you": "under your control", "owner": "under (?:its|their) owner's control", None: None}[e.get("under")]
        f = "(?:return|put) " + o + " (?:to|onto) the battlefield"
        return f + (f" {u}" if u else "") + late
    raise Unread(f"destination {d}")

def effect(e, ctx):
    n = e["node"]; you = {"controller": "you", "of": "player"}
    if n == "becomePrepared":   # 0.49
        need(e, "node target", n)
        if e["target"] != {"self": True}: raise Unread("what becomes prepared")
        return "~ becomes prepared"
    if n == "attackCost":   # 0.49: the tax a resolved effect lays, for a time
        need(e, "node cost target duration", n)
        if e["target"] != {"controller": "you", "of": "player"} or e["duration"] != "untilYourNextTurn": raise Unread(n)
        return f"until your next turn, creatures can't attack you unless their controller pays {E(e['cost'].lower())} for each of those creatures"
    if n == "copyPermanent":   # 0.45: a token that is a copy of a permanent, and what happens to that token
        need(e, "node target except gains atNextEndStep", n)
        moved = e["target"] == {"of": "card", "ref": "movedByPreviousEffect"}   # 0.49: the card just exiled
        r = "create a token that's a copy of " + ("it" if moved else obj(e["target"], ctx))
        if e.get("except"):
            if e["except"] != {"supertypes": ["Legendary"]}: raise Unread("copy exception")
            r += ", except the token isn't legendary"
        if e.get("gains"): r += r"\. that token gains " + lst([kwtext(k) for k in e["gains"]], "and")
        if e.get("atNextEndStep"):
            if e["atNextEndStep"] != "sacrifice": raise Unread("end step")
            r += r"\. sacrifice it at the beginning of the next end step"
        return r
    if n == "goad": need(e, "node target", n); return "goad " + obj(e["target"], ctx)
    if n == "assignNoCombatDamage":
        need(e, "node target duration", n)
        if e["duration"] != "untilEndOfTurn": raise Unread(n)
        return obj(e["target"], ctx) + " assigns no combat damage this turn"
    if n == "grantAbility":   # an ability given by an effect that lasts indefinitely
        need(e, "node ability duration target", n)
        if e["duration"] != "indefinite" or e["ability"]["kind"] != "keyword": raise Unread("granted ability")
        return obj(e["target"], ctx) + " gains " + alt(*ability(e["ability"], {"granted": True}))
    if n == "changeTypes":
        need(e, "node addSubtypes duration target", n)
        if e["duration"] != "indefinite": raise Unread(n)
        r = "becomes " + article(" ".join(E(x.lower()) for x in e["addSubtypes"])) + " in addition to its other creature types"
        # "... gains bushido 1 and becomes a Samurai": one subject for both, only right after the gain on the same object
        return (f"(?:{obj(e['target'], ctx)} )?" if ctx.get("aftergrant") == e["target"] else obj(e["target"], ctx) + " ") + r
    if n == "discardHand":
        need(e, "node target", n)
        if e["target"] != you: raise Unread("whose hand")
        return "discard your hand"
    if n == "castFree":   # 0.44 ("you may" is added from `optional`)
        need(e, "node from target manaValue compare filter", n)
        if e["from"] != "hand" or e["target"] not in ("you", you): raise Unread("free cast from where, or whose")
        what = "a spell"
        if e.get("filter"):
            f = e["filter"]; need(f, "of types anyTypes subtypes", "spell filter")
            words = [t.lower() for t in f.get("types", []) + f.get("anyTypes", []) + f.get("subtypes", [])]
            what = article(lst(words, "or") + " spell")
        v = e.get("manaValue"); mv = None
        if v is not None:
            x = "that damage" if v == {"kind": "eventAmount"} else num(v)
            if e.get("compare") == "<=":
                mv = "with mana value " + (f"less than or equal to {x}" if v == {"kind": "eventAmount"}
                                           else alt(f"{x} or less", f"less than or equal to {x}"))
            elif e.get("compare") == "=" and v != {"kind": "eventAmount"}: mv = f"with mana value equal to {x}"
            else: raise Unread("free cast mana value")
        where = "from your hand" if mv is None else alt(f"{mv} from your hand", f"from your hand {mv}")
        return f"cast {what} {where} without paying its mana cost"
    if n == "doubleCounters":
        need(e, "node kind target", n)
        if e["kind"] != "p1p1": raise Unread("double counters")
        return "double the number of " + E("+1/+1") + " counters on " + obj(e["target"], ctx)
    if n == "proliferate": need(e, "node", n); return "proliferate"
    if n == "pay": need(e, "node mana", n); return "pay " + E(e["mana"].lower())
    if n == "choose":
        need(e, "node choice", n); return "choose a " + {"creatureType": "creature type", "color": "color"}[e["choice"]]
    if n == "lookTop": return look_top(e, ctx)
    if n == "playExiled": need(e, "node", n); return "play the exiled card without paying its mana cost"
    if n == "destroy" and "chosenBy" in e:
        need(e, "node target chosenBy", n); t = e["target"]
        if e["chosenBy"] != "eachPlayer" or t.get("mode") != "chosen" or t.get("controller") != "opponent": raise Unread("chosen by each player")
        what = article(noun({k: v for k, v in t.items() if k not in ("mode", "controller")}))
        return f"starting with you, each player may choose {what} you don't control\\. destroy each permanent chosen this way"
    if n == "sacrifice" and "except" in e:
        need(e, "node target except", n)
        if e["target"] != {"mode": "each", "of": "permanent", "types": ["Creature"]} or e["except"] != {"chosenForEachPlayer": 1}: raise Unread("sacrifice except")
        return r"for each player, choose a creature that player controls\. each player sacrifices all creatures they control not chosen this way"
    if n == "tap" and e["target"].get("controller") == "eachOpponent":
        need(e, "node target", n); t = e["target"]
        if t.get("mode") != "target" or t.get("quantity") != {"kind": "upTo", "n": 1}: raise Unread("per-opponent quantity")
        s = {k: v for k, v in t.items() if k not in ("mode", "quantity", "controller")}
        return f"for each opponent, tap up to one target {noun(s)} that player controls"
    if n == "sacrifice" and e["target"].get("controller") == "triggerPlayer":
        need(e, "node target", n); t = e["target"]
        if t.get("mode") != "chosen": raise Unread("sacrifice mode")
        return "that player sacrifices " + article(noun({k: v for k, v in t.items() if k not in ("mode", "controller")})) + " of their choice"
    if n in ("pump", "grantKeyword"):
        need(e, "node target power toughness duration keyword keywords optional ifYouDid if", n); return pump_group([e], ctx)
    if n == "becomeMonarch":   # 0.47
        need(e, "node target", n)
        if e["target"] != {"of": "player", "controller": "you"}: raise Unread("monarch whose")
        return "you become the monarch"
    if n == "draw":
        need(e, "node target count ifYouDid optional if unless", n); v = player_verb(e["target"], ctx, "draws")
        c = e["count"]
        if e.get("unless"):
            q = e["unless"]; need(q, "player pays", "unless"); need(q["pays"], "generic", "unless pays")
            if q["player"] != "triggerPlayer" or c != 1: raise Unread("unless")
            g = q["pays"]["generic"]
            if isinstance(g, int): return v + " a card unless that player pays " + E("{%d}" % g)
            if g.get("kind") != "statOf" or g.get("of") != "source": raise Unread("unless amount")
            return v + " a card unless that player pays " + E("{x}") + ", where x is ~'s " + {"power": "power", "toughness": "toughness", "manaValue": "mana value"}[g["stat"]]
        if isinstance(c, int): return v + " " + ("(?:a|one) card" if c == 1 else f"{num(c)} cards")
        if c == {"kind": "discardedThisWay"}: return f"{v} x cards, where x is the number of cards discarded this way"
        x = amount_x(c, ctx) if c["kind"] != "count" or c["of"].get("attacking") is None else amount_x(c, ctx); r = [f"{v} x cards, where x is {x}", f"{v} cards equal to {x}"]
        if c["kind"] == "eventAmount": r.append(f"{v} that many cards")
        if c["kind"] in ("count", "attachedTo"): r.append(f"{v} a card for each {count_of(c, ctx, singular=True)}" if c.get("times", 1) == 1 else f"{v} {num(c['times'])} cards for each {count_of(c, ctx, singular=True)}")
        return alt(*r)
    if n == "discard":
        need(e, "node target count ifYouDid optional", n); return player_verb(e["target"], ctx, "discards") + " " + ("a card" if e["count"] == 1 else f"{num(e['count'])} cards")
    if n == "gainLife": need(e, "node target amount optional ifYouDid", n); return amt_phrase(player_verb(e["target"], ctx, "gains") + " ", " life", e["amount"], ctx)
    if n == "loseLife": need(e, "node target amount optional ifYouDid", n); return amt_phrase(player_verb(e["target"], ctx, "loses") + " ", " life", e["amount"], ctx)
    if n == "damage": return damage(e, ctx)
    if n == "addMana": return mana(e, ctx)
    if n == "addManaIdentity":
        need(e, "node target rider", n)
        if e["target"] != you: raise Unread("mana player")
        return "add one mana of any color in your commander's color identity" + (rider_text(e["rider"]) if e.get("rider") else "")
    if n == "createToken": return tokens(e, ctx)
    if n == "search": return search(e, ctx)
    if n == "moveZone": return move(e, ctx)
    if n == "scry": need(e, "node target count", n); return player_verb(e["target"], ctx, "scries") + " " + str(e["count"])
    if n == "destroy" and e["target"].get("mode") == "random": return "choose " + article(noun({k: v for k, v in e["target"].items() if k not in ("mode", "attackedThisTurn")})) + r" at random that attacked this turn\. destroy that creature"
    if n == "destroy": need(e, "node target optional ifYouDid", n); return "destroy " + obj(e["target"], ctx)
    if n == "destroyAll": need(e, "node target", n); s = {**e["target"], "mode": "each"}; return "destroy " + obj(s, ctx)
    if n in ("tap", "untap"): need(e, "node target optional", n); return f"{n} " + obj(e["target"], ctx)
    if n == "counter": need(e, "node target", n); return "counter " + obj(e["target"], ctx)
    if n == "addCounters":
        need(e, "node kind count target optional ifYouDid", n); k = E("+1/+1") if e["kind"] == "p1p1" else e["kind"]; c = e["count"]
        if isinstance(c, dict):
            if c != {"kind": "eventAmount"}: raise Unread("counter amount")
            if ctx.get("rolls"): return f"put a number of {k} counters on {obj(e['target'], ctx)} equal to the result"
            return f"put that many {k} counters on {obj(e['target'], ctx)}"
        return "put " + (f"(?:a|an) {k} counter" if c == 1 else f"{num(c)} {k} counters") + " on " + obj(e["target"], ctx)
    if n == "attach":
        need(e, "node attachment to optional", n); return f"attach {obj(e['attachment'], ctx)} to {obj(e['to'], ctx)}"
    if n == "sacrifice":
        need(e, "node target optional", n); t = e["target"]
        if t.get("self"): return "sacrifice " + alt("~", "it")
        if t.get("of") == "player": raise Unread("sacrifice player")
        return "sacrifice " + obj({k: v for k, v in t.items() if k != "controller"} if t.get("controller") == "you" else t, ctx)
    if n == "transform": return "transform " + obj(e["target"], ctx)
    if n == "additionalLand": need(e, "node target count", n); return "you may play an additional land this turn"
    if n == "preventDamage" and e["amount"] != "all":
        need(e, "node amount target", n)
        if e["amount"] == 1: return f"prevent the next 1 damage that would be dealt to {obj(e['target'], ctx)} this turn"
        raise Unread("prevent")
    if n == "removeKeyword":
        need(e, "node keywords duration target", n); return grp_subject(e["target"], ctx, "loses", "lose") + " " + perm([kwtext(k) for k in e["keywords"]], "and") + " until end of turn"
    if n == "exileTop":
        need(e, "node count play target", n)
        if e["target"] != you: raise Unread("whose library")
        c = e["count"]; wherex = ""
        if isinstance(c, int): what = "the top card" if c == 1 else f"the top {num(c)} cards"
        else: what = "the top x cards"; wherex = ", where x is " + amount_x(c, ctx)
        it = alt("that card", "it") if c == 1 else alt("those cards", "them")
        if "play" not in e: return f"exile {what} of your library{wherex}"
        may = {"untilEndOfTurn": rf"\. until end of turn, you may play {it}",
               "untilEndOfYourNextTurn": rf"\. until the end of your next turn, you may play {it}",
               "untilYourNextEndStep": rf"\. you may play {it} until your next end step"}
        return f"exile {what} of your library{wherex}{may[e['play']]}"
    if n == "delayed" and e.get("at") == "yourNextEndStep":
        need(e, "node at ability", n); need(e["ability"], "effects", "delayed ability"); d = e["ability"]["effects"]
        if len(d) != 1 or d[0]["node"] != "damage": raise Unread("delayed ability")
        a = d[0]["amount"]; need(a, "kind times", "stillExiled")
        if a["kind"] != "stillExiled": raise Unread("delayed amount")
        need(d[0], "node amount target", "delayed damage")
        return (f"at the beginning of your next end step, ~ deals {num(a.get('times', 1))} damage to {obj(d[0]['target'], ctx)} "
                "for each of those cards that are still exiled")
    if n == "preventDamage" and e["amount"] == "all":
        need(e, "node amount damageScope duration target also", n)
        if e["damageScope"] != "combat" or e["duration"] != "untilEndOfTurn" or e["target"] != you: raise Unread("prevention")
        also = {**e["also"]}
        if also.pop("mode", None) != "each": raise Unread("also")
        return f"prevent all combat damage that would be dealt to you and {noun(also, True)} this turn"
    if n == "mustBlock" and "by" in e:
        need(e, "node duration by target", n); b = dict(e["by"])
        if b.pop("mode", None) != "each" or b.pop("controller", None) != "opponent" or e["duration"] != "untilEndOfTurn": raise Unread("by")
        return f"all {noun(b, True)} your opponents control able to block {obj(e['target'], ctx)} this turn do so"
    if n == "cantCast": return {"opponents": "your opponents can't cast spells this turn"}[e["players"]]
    if n in ("copySpell", "chooseNewTargets"):   # 0.48: only the two sentences on their own
        a = {"mode": "target", "of": "ability", "kind": "triggered", "controller": "you"}
        if e == {"node": "copySpell", "target": a, "newTargets": "choose"}:
            return r"copy target triggered ability you control\. you may choose new targets for the copy"
        if e == {"node": "chooseNewTargets", "target": {"mode": "target", "of": "spellOrAbility"}}:
            return "you may choose new targets for target spell or ability"
        raise Unread(f"effect {n}")
    if n == "rollDice" and "plus" in e:   # 0.48: "Choose target spell or ability ... Roll a d20 and add ..." and its two rows
        need(e, "node sides target plus results", n)
        if e["plus"] != {"kind": "greatest", "stat": "power", "of": {"of": "permanent", "controller": "you", "types": ["Creature"]}}: raise Unread("plus")
        hit = {"mode": "target", "of": "spellOrAbility", "withTargets": True}
        aim = {"node": "chooseNewTargets", "target": hit}; dup = {"node": "copySpell", "target": hit, "newTargets": "choose"}
        said = "you may choose new targets for that spell or ability"
        r = rf"choose target spell or ability with one or more targets\. roll a d{e['sides']} and add the greatest power among creatures you control"
        for i, row in enumerate(e["results"]):
            need(row, "min max effects", "die row")
            if row["effects"] == [aim]: text = said
            elif row["effects"] == [aim, dup]: text = said + r"\. then copy it\. you may choose new targets for the copy"
            else: raise Unread("die row effect")
            span = f"{row['min']}—{row['max']}" if "max" in row else rf"{row['min']}\+"
            r += (r"\. " if i else " ") + span + r" \| " + text
        return r
    if n == "rollDice" and e.get("target") == {"mode": "each", "of": "player"}:   # 0.49: Chaos Dragon's roll
        need(e, "node sides target", n)
        return f"each player rolls a d{e['sides']}"
    if n == "cantAttack":
        need(e, "node players target duration", n)
        if (e["players"], e["target"], e["duration"]) != ("highestRollingOpponents", {"self": True}, "thisCombat"): raise Unread(n)
        return "if one or more opponents had the highest result, ~ can't attack those players or planeswalkers they control this combat"
    if n == "rollDice":
        r = "roll a six-sided die" if e["sides"] == 6 else f"roll a d{e['sides']}"
        for row in e.get("results", []):
            need(row, "min max effects", "die row")
            if len(row["effects"]) != 1 or row["effects"][0]["node"] != "addCounters": raise Unread("die row effect")
            r += rf" {row['min']}—{row['max']} \| " + effect(row["effects"][0], ctx)
        return r
    if n == "additionalCombatPhase": return alt("there is an additional combat phase after this phase", "after this phase, there is an additional combat phase")
    if n == "chooseSource": need(e, "node target", n); return f"the next time a source of your choice would deal damage this turn, that damage is dealt to {obj(e['target'], ctx)} instead"
    if n == "castFromGraveyard": need(e, "node target duration", n); return f"you may cast {obj(e['target'], ctx)} this turn"
    if n == "reflexive":
        if e["when"] in ({"paid": True}, {"countersPut": True}, {"created": True}):
            return "when you do, " + effects(e["ability"]["effects"], dict(ctx))
        if e["when"] != {"attachedThisWay": {"atLeast": 1}}: raise Unread("reflexive")
        return "when one or more equipment become attached to that creature this way, " + effects(e["ability"]["effects"], {**ctx, "selfsrc": False})
    if n == "mustBlock": return f"have {obj(e['target'], ctx)} block {obj(e['attacker'], ctx)} this turn if able"
    raise Unread(f"effect {n}")

def group_key(e):
    return e["node"] in ("pump", "grantKeyword") and not isinstance(e.get("if"), dict)
_BASIC = {"of": "card", "supertypes": ["Basic"], "types": ["Land"]}
SPELL_SHAPES = [
    ([{"node": "moveZone", "destination": "exile",
       "target": {"of": "permanent", "mode": "target", "controller": "opponent", "types": ["Creature"]}},
      {"node": "search", "library": "exiledControllers", "filter": _BASIC, "destination": "battlefieldTapped",
       "shuffle": "after"}],
     r"exile target creature you don't control\. for each creature exiled this way, its controller searches their "
     r"library for a basic land card\. those players put those cards onto the battlefield tapped, then shuffle"),
    ([{"node": "choose", "choice": "color"},
      {"node": "preventDamage", "amount": "all", "duration": "untilEndOfTurn",
       "source": {"of": "any", "colors": [{"chosen": "color"}]}}],
     "prevent all damage that sources of the color of your choice would deal this turn"),
]


def effects(es, ctx):
    """All effects in order. Sentence joins may be '. ', ', then ', ' and ', ', '."""
    for shape, text in SPELL_SHAPES:   # 0.44: two spells the engine takes whole
        if es == shape: return text
    if [e["node"] for e in es] == ["pay", "lookTop"] and "all" in es[1].get("take", {}):   # 0.45
        return pay_reveal(*es)
    es = [dict(e) for e in es]; out = []; i = 0; seen_target = None; ctx = dict(ctx)
    colour = {"node": "choose", "choice": "color"}
    if colour in es and any(e.get("from") == {"colors": [{"chosen": "color"}]} for e in es):
        rest = [e for e in es if e != colour]
        if len(rest) != len(es) - 1: raise Unread("two colour choices")
        return alt(r"choose a color\. " + effects(rest, {**ctx, "chosen": "the chosen color"}),
                   effects(rest, {**ctx, "chosen": "the color of your choice"}))
    yours = {"controller": "you", "mode": "each", "of": "permanent"}
    # hexproof for a player is not in a permanent group: "you and permanents you control gain ..." is one sentence
    if len(es) >= 2 and es[0]["node"] == es[1]["node"] == "grantKeyword" and es[0]["target"] == {"controller": "you", "of": "player"} \
            and es[1]["target"] == yours and {k: v for k, v in es[0].items() if k != "target"} == {k: v for k, v in es[1].items() if k != "target"}:
        out = f"you and permanents you control gain {kwtext(es[0]['keyword'])} {DUR[es[0]['duration']]}"
        for x in es[2:]:
            need(x, "node keyword duration target if", "gift rider")
            if x["node"] != "grantKeyword" or x["target"] != yours or x.get("if") != {"condition": "giftPromised"}: raise Unread("after a player grant")
            out += rf"\. if the gift was promised, permanents you control also gain {kwtext(x['keyword'])} {DUR[x['duration']]}"
        return out
    units = []
    while i < len(es):
        e = es[i]; j = i + 1
        if group_key(e):
            while j < len(es) and group_key(es[j]) and es[j].get("duration") == e.get("duration") and (es[j]["target"] == e["target"] and not (es[j]["node"] == "pump" and any(z["node"] == "pump" for z in es[i:j])) or es[j]["target"].get("ref") == "chosenTarget") and not es[j].get("optional"): j += 1
        elif e["node"] == "addMana" and "color" in e and "orColors" not in e:
            while j < len(es) and es[j]["node"] == "addMana" and "color" in es[j] and "orColors" not in es[j]: j += 1
        units.append(es[i:j]); i = j
    texts = []; prev = []; lastnode = None
    for u in units:
        e = u[0]; o = e.pop("optional", None); iy = e.pop("ifYouDid", None); iff = e.pop("if", None)
        if len(u) > 1 and e["node"] == "addMana":
            t = "add " + "".join(E(("{" + x["color"].lower() + "}") * x.get("amount", 1)) for x in u)
            if any(set(x) - set("node color amount target".split()) for x in u): raise Unread("mana run")
        elif group_key(e): t = pump_group(u, ctx)
        else:
            ctx["dmg2"] = bool(texts) and lastnode == "damage"; ctx["aftergrant"] = prev[-1] if lastnode == "grantAbility" and prev else None
            t = effect(e, ctx)
        lastnode = e["node"]; tg = e.get("target")
        # same object as an earlier unit: printed as a pronoun
        if isinstance(tg, dict) and tg in prev and tg.get("mode") in ("target", "each", None) and not tg.get("self") and tg.get("of") != "player":
            t = alt(t, effect_with(u, {"of": "permanent", "ref": "chosenTarget"}, ctx))
        if isinstance(tg, dict): prev.append(tg)
        if o and e["node"] == "search" and e.get("library"): o = None
        elif e["node"] == "search" and e.get("library"): raise Unread("mandatory search of another library")
        if o: t = alt("you may " + re.sub(r"^\(\?:(\w+)\|you \1\)", r"\1", t), "you may have " + t.replace(" deals ", " deal "))
        if iy: t = "if you do, " + t
        if iff:
            if iff["condition"] == "compare" and iff["left"].get("kind") == "total":
                if iff["op"] != "atLeast" or iff["left"] != {"kind": "total", "stat": "power", "of": {"of": "permanent", "controller": "you", "types": ["Creature"]}}: raise Unread("compare total")
                t = f"{t} if creatures you control have total power {num(iff['right'])} or greater"
            elif iff["condition"] == "compare":
                L, R_ = iff["left"], iff["right"]
                if (iff["op"], L, R_) != ("atLeast", {"kind": "statOf", "stat": "power", "of": "triggerObject"}, {"kind": "greatest", "stat": "power", "of": {"of": "permanent", "types": ["Creature"]}}): raise Unread("compare")
                t = "if it has the greatest power or is tied for greatest power among creatures on the battlefield, " + t
            else: t = "if " + cond(iff, ctx) + ", " + t
        texts.append(t)
    out = texts[0]
    for t in texts[1:]:
        out += (r"\. " if t.startswith(("if you do", "when you do")) else alt(r"\. ", r"\. then ", ",? then ", ",? and ", ", ")) + t
    return out
def pay_reveal(pay, look):
    need(pay, "node mana optional", "pay"); need(look, "node count reveal take destination rest ifYouDid", "lookTop")
    need(look["take"], "all", "take")
    if (pay["mana"], pay["optional"], look["count"], look["reveal"], look["destination"], look["rest"], look["ifYouDid"]) \
            != ("{X}", True, {"kind": "x"}, True, "hand", "bottomRandom", True): raise Unread("pay and reveal")
    for f in look["take"]["all"]:
        need(f, "of subtypes", "take.all")
        if f["of"] != "card" or len(f["subtypes"]) != 1: raise Unread("take.all filter")
    kinds = " and ".join(f["subtypes"][0].lower() for f in look["take"]["all"])
    return (r"you may pay \{x\}\. if you do, reveal the top x cards of your library, put all " + E(kinds)
            + " cards from among them into your hand, then put the rest on the bottom of your library in a random order")

def effect_with(u, tgt, ctx):
    u = [{**x, "target": tgt} for x in u]
    return pump_group(u, ctx) if group_key(u[0]) else effect(u[0], ctx)

# ------------------------------------------------------------------ triggers
def trig(t, ctx):
    need(t, "on source orOn by alone atLeast combat recipient amountAtLeast entered oneOrMore orCopied partner nth", "trigger")
    on = t["on"]; s = t["source"]; ons = [on] + t.get("orOn", [])
    if on == "gainsLife":
        need(t, "on source", on)
        if s != {"controller": "you", "of": "any"}: raise Unread("who gains life")
        return "whenever you gain life"
    if on == "leavesGraveyard":
        need(t, "on source oneOrMore", on); need(s, "of zone controller types", on)
        if (s.get("of"), s.get("zone"), s.get("controller"), t.get("oneOrMore")) != ("card", "graveyard", "you", True): raise Unread(on)
        kinds = "".join(x.lower() + " " for x in s.get("types", []))
        return f"whenever one or more {kinds}cards leave your graveyard"
    selfsrc = bool(s.get("self")); host = s.get("relation") == "host"
    ctx["selfsrc"] = selfsrc; ctx["hostsrc"] = host; ctx["dies"] = "dies" in ons
    if on == "beginningOfCombat":
        need(t, "on source", on)
        if s != {"controller": "you", "of": "any"}: raise Unread("whose combat")
        return "at the beginning of combat on your turn"
    if s.get("of") == "player" or on in ("upkeep", "endStep", "firstMainPhase", "draw", "rollsDice"):
        need(t, "on source", f"trigger {on}"); c = s.get("controller")
        whose = {"you": "your", "opponent": "each opponent's", None: "each player's"}.get(c)
        if on == "upkeep": return "at the beginning of " + (whose if c else alt("each player's", "each")) + " upkeep"
        if on == "endStep": return "at the beginning of " + (whose if c else alt("each player's", "each")) + " end step"
        if on == "firstMainPhase": return "at the beginning of " + whose + " first main phase"
        if on == "draw": return {"you": "whenever you draw a card", "opponent": "whenever an opponent draws a card"}[c]
        if on == "rollsDice": ctx["rolls"] = True; return "whenever you roll one or more dice"
        raise Unread(f"trigger {on}")
    if on == "castSpell":
        need(t, "on source orCopied nth", "cast"); c = s.get("controller"); s2 = {k: v for k, v in s.items() if k not in ("controller", "other")}
        if s.get("self"): return "when you cast ~"
        v = {"you": "you cast", "opponent": "an opponent casts", None: "a player casts"}[c]
        if t.get("orCopied"): v += " or copy"
        if t.get("nth"):
            if t["nth"] != 1 or c != "opponent": raise Unread("nth")
            return f"whenever {v} their first {noun(s2)} each turn"
        return f"whenever {v} " + article(noun(s2))
    pl = False
    if s.get("of") == "any" and on == "dealsDamage":
        need(s, "of controller", "damage source")
        sub = "a source " + {"opponent": "an opponent controls", "you": "you control"}[s["controller"]]
    elif selfsrc: sub = "~"
    elif host: sub = alt("equipped creature", "enchanted creature", "enchanted land", "enchanted permanent")
    elif s.get("anyOf"):
        need(s, "anyOf", "source anyOf")
        if s["anyOf"][0] != {"self": True} or len(s["anyOf"]) != 2 or not (s["anyOf"][1].get("other") or s["anyOf"][1].get("commander")): raise Unread("source anyOf")
        x = s["anyOf"][1]; sub = "~ or " + ("another " + noun({k: v for k, v in x.items() if k != "other"}) if x.get("other") else article(noun(x)))
    else:
        s2 = {k: v for k, v in s.items() if k not in ("other", "mode")}
        sub = ("another " if s.get("other") else None); sub = sub + noun(s2) if sub else article(noun(s2))
        if t.get("oneOrMore"): sub = f"one or more {'other ' if s.get('other') else ''}{noun(s2, True)}"; pl = True
        if t.get("atLeast"): sub = f"you attack with {num(t['atLeast'])} or more {noun({k: v for k, v in s2.items() if k != 'controller'}, True)}"; return "whenever " + alt(sub, f"you attack with at least {num(t['atLeast'])} {noun({k: v for k, v in s2.items() if k != 'controller'}, True)}".replace(" with first strike", " that have first strike"), f"{num(t['atLeast'])} or more {noun(s2, True)} attack")
        if not s.get("other") and s.get("controller") == "you" or not s.get("other"):
            # 'this creature or another X' is the same set when this card is itself an X
            s3 = alt(sub, f"~ or another {noun(s2)}"); 
            if ctx.get("selfin", lambda z: False)(s): sub = s3
            if len(s.get("anySubtypes", [])) == 2 and on == "entersBattlefield" and ons == [on]:
                x, y = s["anySubtypes"]; w = lambda z: noun({**{k: v for k, v in s2.items() if k != "anySubtypes"}, "subtypes": [z]})
                sub = alt(sub, f"~ or another {w(x)} enters and whenever {article(w(y))}")
    byt = ""
    if t.get("by"):
        b = t["by"]; need(b, "of controller", "by")
        w = {"spell": "a spell", "any": "a spell or ability", None: "a spell or ability"}.get(b.get("of"))
        if w is None: raise Unread("by")
        byt = " of " + w + ({"opponent": " an opponent controls", None: "", "you": " you control"}[b.get("controller")])
    V = {"entersBattlefield": "enters?", "dies": alt("dies", "die", "is put into a graveyard from the battlefield"), "attacks": "attacks?", "blocks": "blocks?", "becomesBlocked": "becomes blocked",
         "attacksUnblocked": "attacks and isn't blocked", "becomesTapped": "becomes tapped", "becomesUntapped": "becomes untapped", "leavesBattlefield": "leaves the battlefield", "becomesTarget": "becomes the target" + (byt or " of a spell or ability"), "isDealtDamage": "is dealt damage"}
    if on == "dealsDamage":
        need(t, "on source combat recipient amountAtLeast", "dealsDamage")
        v = "deals " + ("combat damage" if t.get("combat") else "damage" if t.get("amountAtLeast", 1) == 1 else f"{num(t['amountAtLeast'])} or more damage")
        r = t.get("recipient")
        if r and r.get("anyOf"):
            if r != {"anyOf": [{"of": "player"}, {"of": "permanent", "types": ["Planeswalker"]}], "of": "any"}: raise Unread("recipient")
            v += " to a player or planeswalker"
        elif r: v += " to " + (pl_target(r, ctx) if r.get("of") == "player" else obj(r, ctx))
        return "when(?:ever)? " + sub + " " + v
    vs = []
    for o in ons:
        if o not in V: raise Unread(f"trigger {o}")
        vs.append(V[o])
    v = lst(vs, "or")
    if t.get("alone"): v += " alone"
    if t.get("entered"): v += " " + t["entered"]
    if t.get("partner"): 
        pn = article(noun({"types": ["Creature"], **t["partner"]})); return alt(f"when(?:ever)? {sub} {v} by {pn}", f"whenever {pn} blocks or becomes blocked by {alt(sub, 'this creature')}")
    if on == "dealsDamage" : raise Unread("x")
    return "when(?:ever)? " + sub + " " + v

# ------------------------------------------------------------------ abilities
def static(a, ctx):
    """returns (subject selector, predicate(sing, plural) list, duration/while text) or a full sentence"""
    k = a["static"]
    if k in ("freeFirstEquip", "equipAtInstantSpeed"): raise Unread("equip static in a group")
    if k == "modifyPT":
        need(a, "kind static affected duration power toughness while", k); p, t = a["power"], a["toughness"]
        if isinstance(p, int) and isinstance(t, int): return ("gets " + pt(p, t), "get " + pt(p, t))
        dyn = p if not isinstance(p, int) else t
        if not isinstance(p, int) and not isinstance(t, int) and p != t: raise Unread("static pt")
        tm = dyn.get("times", 1); one = E((f"+{tm}" if not isinstance(p, int) else signed(p)) + "/" + (f"+{tm}" if not isinstance(t, int) else signed(t)))
        out = []
        if dyn["kind"] != "greatest" and dyn["kind"] != "statOf": out.append(one + " for each " + count_of(dyn, ctx, singular=True))
        if dyn["kind"] in ("count", "attachedTo", "greatest"):
            out.append(E(("+x" if not isinstance(p, int) else signed(p)) + "/" + ("+x" if not isinstance(t, int) else signed(t))) + ", where x is " + amount_x(dyn, ctx))
        return ("gets " + alt(*out), "get " + alt(*out))
    if k == "grantKeyword":
        need(a, "kind static affected duration keyword while from zone cost walk", k); kw = a["keyword"]
        if kw in ("cant_be_blocked", "cant_block"): return (kwtext(kw),) * 2
        if kw == "ward": w = "ward " + E(a["cost"].lower())
        elif kw == "protection": w = prot(a["from"], ctx)
        elif kw == "landwalk": w = walk(a["walk"])
        else:
            if a.get("cost") or a.get("from") or a.get("walk"): raise Unread(f"{kw} with extra fields")
            w = kwtext(kw)
        return ("has " + w, "have " + w)
    if k == "grantAbility":
        need(a, "kind static affected duration ability while", k)
        q = alt(*ability(a["ability"], {"granted": True})); q = q if a["ability"]["kind"] == "keyword" else '"' + q + '"'
        return ("has " + q, "have " + q)
    if k == "changeTypes":
        need(a, "kind static affected duration addSubtypes", k)
        w = article(" ".join(E(x.lower()) for x in a["addSubtypes"])); return (f"is {w} in addition to its other types",) * 2
    raise Unread(f"static {k}")
def prot(f, ctx):
    need(f, "colors types quality of subtypes supertypes everything anyColors controller", "protection")
    if f.get("quality") == "colorsOutsideCommanderIdentity": return "protection from each color that's not in your commander's color identity"
    if f.get("colors") or f.get("anyColors"):
        c = [COLOR[x] for x in f.get("colors") or f["anyColors"]]
        if len(c) == 5: return alt("protection from all colors", "protection from each color")
        return "protection from " + (perm(c, "and from") if len(c) < 3 else ", from ".join(c[:-1]) + ", and from " + c[-1])
    if f.get("subtypes"): return "protection from " + E(plural(f["subtypes"][0]))
    if f.get("types"): return "protection from " + lst([plural(t) for t in f["types"]], "and from")
    raise Unread(f"protection {f}")
def walk(w):
    if w.get("of") != "permanent": raise Unread("walk of")
    need(w, "of subtypes supertypes types notSupertypes", "landwalk")
    pre = "".join(s.lower() + " " for s in w.get("supertypes", [])) + "".join("non" + s.lower() + " " for s in w.get("notSupertypes", []))
    return pre + (E(w["subtypes"][0].lower()) + "walk" if w.get("subtypes") else "landwalk")

def static_group(as_, ctx):
    """several statics on one subject under one condition, one sentence"""
    a0 = as_[0]
    if any(a["affected"] != a0["affected"] or a.get("while") != a0.get("while") or a.get("zone") != a0.get("zone") for a in as_): raise Unread("not one sentence")
    aff = a0["affected"]; kws = [a for a in as_ if a["static"] == "grantKeyword" and a["keyword"] not in ("cant_be_blocked", "cant_block")]
    preds = [static(a, ctx) for a in as_]
    def body(i):
        ps = []; run = []
        have = ("has ", "have ")[i]
        for p in preds: 
            w = p[i]
            if w.startswith(have) and ps and ps[-1][0]: ps[-1][1].append(w[len(have):])
            elif w.startswith(have): ps.append([True, [w[len(have):]]])
            else: ps.append([False, [w]])
        flat = [(have + perm(x[1], "and")) if x[0] else x[1][0] for x in ps]
        # also allow one flat list: 'has ward, is a Bird, and can't be blocked'
        v = [lst(flat, "and")]
        if len(ps) > 1:
            fl = []
            for x in ps: fl += [have + x[1][0]] + x[1][1:] if x[0] else x[1]
            v.append(lst(fl, "and"))
        return alt(*v)
    subj = grp_subject(aff, ctx, "\x01", "\x02").replace("\x01", body(0)).replace("\x02", body(1))
    if aff.get("types") == ["Creature"] and aff.get("subtypes") == ["Vehicle"]:   # a Vehicle is a creature only sometimes
        bare = {k: v for k, v in aff.items() if k != "types"}
        vehicles = grp_subject(bare, ctx, "\x01", "\x02").replace("\x01", body(0)).replace("\x02", body(1))
        subj = alt(subj, vehicles + " as long as it's a creature")
    if a0.get("while"):
        w = a0["while"]
        if aff.get("self") or aff.get("relation"): subj = alt(subj, "it " + body(0))
        if a0["duration"] != "asLongAs": raise Unread("while duration")
        if a0.get("zone") == "graveyard":
            return f"as long as ~ is in your graveyard and {cond(w, ctx)}, {subj}"
        cs = [f"as long as {cond(w, ctx)}, {subj}", f"{subj} as long as {cond(w, ctx)}"]
        if w["condition"] == "turn" and w.get("whose") == "you": cs += [f"during your turn, {subj}", f"{subj} during your turn"]
        if w["condition"] == "controls" and w["selector"].get("controller") != "opponent": pass
        return alt(*cs)
    if a0.get("zone"): raise Unread("zone")
    if a0["duration"] not in ("indefinite", "whileSourceRemains"): raise Unread("duration")
    return subj

def cmod(m, ctx, own):
    need(m, "kind appliesTo direction amount affected keywordAbility turn targeting costModifier self while if", "costModifier")
    a = m["amount"]; need(a, "mana per totalManaValue", "modifier amount")
    dirw = {"reduce": "less", "increase": "more"}[m["direction"]]; act = "cast"
    if m.get("appliesTo", "spell") not in ("spell", "activated") or (m.get("appliesTo", "spell") == "spell" and not own and m["affected"].get("of") != "spell"): raise Unread("appliesTo")
    affinity = None
    if m.get("appliesTo") == "activated":
        act = "activate"; aff = m["affected"]
        if m.get("keywordAbility") == "equip":
            if m.get("targeting") == {"self": True}: sub = "equip abilities you activate that target ~ cost"
            else: 
                sub = alt("equip abilities you activate cost", "equip costs you pay cost")
                if aff != {"of": "permanent", "controller": "you"}: raise Unread("equip affected")
        else: raise Unread("activated modifier")
    elif own: sub = "~ costs"
    else:
        s = {k: v for k, v in m["affected"].items() if k != "mode"}
        sub = alt(noun(s, True) + " cost", "each " + noun(s) + " costs")
        if set(s) <= {"of", "controller", "anySubtypes", "anyColors"} and (s.get("anySubtypes") or s.get("anyColors")):
            ws = [x.lower() for x in s.get("anySubtypes", [])] or [COLOR[c] for c in s["anyColors"]]
            sub = alt(sub, perm([w + " spells" for w in ws], "and") + ctrl(s, True) + " cost", "each spell" + ctrl(s, True) + " that's " + perm(ws, "or") + " costs")
    amt = E(a["mana"].lower()) if "mana" in a else E("{x}")
    r = f"{sub} {amt} {dirw} to {act}"
    if a.get("per"):
        p = a["per"]; r += " for each " + (count_of(p, ctx, singular=True) if "kind" in p else count_of({"kind": "count", "of": p}, ctx, singular=True))
        cnt = p["of"] if "kind" in p else p
        try: 
            if own and m["direction"] == "reduce" and a["mana"] == "{1}" and cnt.get("controller") == "you": affinity = "affinity for " + noun({k: v for k, v in cnt.items() if k not in ("controller", "mode")}, True)
        except Unread: pass
        try: r = alt(r, f"{sub} {E('{x}')} {dirw} to {act}, where x is the number of " + count_of({"kind": "count", "of": cnt}, ctx))
        except Unread: pass
    if a.get("totalManaValue"): r = f"{sub} {E('{x}')} {dirw} to {act}, where x is the total mana value of {noun(a['totalManaValue'], True)}"
    if m.get("turn"):
        if m["turn"] != "notCasterTurn": raise Unread("turn")
        r = alt("during turns other than yours, " + r, r + " except during its controller's turn")
    if m.get("while") or m.get("if"): r += " if " + cond(m.get("while") or m.get("if"), ctx)
    return alt(r, affinity) if affinity else r

def bullets(m, ctx, render):
    """"choose one" with its bulleted modes, a named mode after its name"""
    need(m, "least most list mostIf", "modes")
    if (m["least"], m["most"]) != (1, 1): raise Unread("how many modes")
    head = "choose one —"
    if m.get("mostIf"):
        if m["mostIf"] != {"most": 2, "if": {"condition": "controlsCommander"}}: raise Unread("mostIf")
        head = r"choose one\. if you control a commander as you cast ~, you may choose both instead"
    out = head
    for x in m["list"]:
        need(x, "name targets effects", "mode")
        out += " • " + (E(x["name"].lower() + " — ") if x.get("name") else "") + render(x, ctx)
    return out

def ability(a, ctx0):
    """list of alternative full-ability patterns"""
    ctx = dict(ctx0); k = a.get("kind")
    if k == "chapter":   # 0.49: a Saga's chapters, numbered as printed
        need(a, "kind chapters effects", k)
        return [", ".join("i ii iii iv v vi vii viii ix x".split()[n - 1] for n in a["chapters"]) + " — " + effects(a["effects"], dict(ctx))]
    if k == "activated":
        need(a, "kind costs effects modes limit zone timing activateIf costModifier", k)

        ctx["zone"] = a.get("zone")
        ctx["sacself"] = any(c["cost"] in ("sacrifice", "discard") and (c.get("selector") or {}).get("self") for c in a["costs"])
        cs = ", ".join(cost(c, ctx) for c in a["costs"])
        e = bullets(a["modes"], ctx, lambda x, c: effects(x["effects"], dict(c))) if "modes" in a else effects(a["effects"], ctx)
        r = f"{cs}: {e}"
        riders = []
        if a.get("timing") == "sorcery": riders.append("only as a sorcery")
        elif a.get("timing"): raise Unread("timing")
        if a.get("activateIf"):
            c = a["activateIf"]; riders.append("only during the end of combat step" if c.get("step") == "endOfCombat" else "only during your turn" if c == {"condition": "turn", "whose": "you"} else "only if " + cond(c, ctx))
        if a.get("limit") == "oncePerTurn": riders.append("only once each turn")
        elif a.get("limit"): raise Unread("limit")
        if a.get("costModifier"):
            m = a["costModifier"]; need(m, "direction amount", "own discount"); need(m["amount"], "mana per", "own discount")
            r += rf"\. this ability costs {E(m['amount']['mana'].lower())} {dict(reduce='less', increase='more')[m['direction']]} to activate for each {count_of({'kind': 'count', 'of': m['amount']['per']}, ctx, singular=True)}"
        if riders: r += r"\.? activate " + perm(riders, "and")
        z = a.get("zone")
        if z == "graveyard" and not any(e["node"] == "moveZone" and e["target"].get("self") for e in a.get("effects", [])): raise Unread("graveyard ability")
        if z == "hand" and not any(c["cost"] == "discard" and (c.get("selector") or {}).get("self") for c in a["costs"]): raise Unread("hand ability")
        return [r]
    if k == "triggered":
        need(a, "kind trigger effects interveningIf limit ifChosen", k)
        if a.get("ifChosen"):   # a line of its own after "choose Khans or Dragons"
            return [E("• " + a["ifChosen"].lower() + " — ") + o for o in ability({x: y for x, y in a.items() if x != "ifChosen"}, ctx0)]
        first = a["effects"][0] if a["effects"] else {}
        if first.get("faceDown"):   # 702.75a: hideaway N is this trigger, printed as the keyword
            need(first, "node count take destination faceDown rest", "hideaway")
            if a["trigger"] != {"on": "entersBattlefield", "source": {"self": True}} or len(a["effects"]) != 1 or set(a) != {"kind", "trigger", "effects"} \
                    or (first["node"], first["take"], first["destination"], first["faceDown"], first["rest"]) != ("lookTop", {"exactly": 1}, "exile", True, "bottomRandom"): raise Unread("hideaway")
            return [f"hideaway {first['count']}"]
        h = trig(a["trigger"], ctx)
        if a.get("interveningIf"): h += ", if " + cond(a["interveningIf"], ctx)
        e = effects(a["effects"], ctx); out = [h + ", " + e]
        src = a["trigger"]["source"]
        if src.get("attachedBy") and a["trigger"]["on"] == "dies":     # "if it was enchanted or equipped" says the same
            bare = trig({**a["trigger"], "source": {k: v for k, v in src.items() if k != "attachedBy"}}, dict(ctx))
            by = perm([{"Aura": "enchanted", "Equipment": "equipped"}[z] for z in src["attachedBy"]["anySubtypes"]], "or")
            out.append(f"{bare}, if it was {by}, {e}")
        if a.get("limit"):
            if a["limit"] != "oncePerTurn": raise Unread("limit")
            out = [o + r"\. this ability triggers only once each turn" for o in out]
        return out
    if k == "static":
        s = a["static"]
        if s in ("modifyPT", "grantKeyword", "grantAbility", "changeTypes"): return [static_group([a], ctx)]
        if s == "castFromGraveyard":   # 0.47
            need(a, "kind static players spells during withCounter duration", s)
            if a["players"] != "you" or a["during"] != "yourTurn" or a["duration"] != "whileSourceRemains": raise Unread("castFromGraveyard whose or when")
            sp = a["spells"]; need(sp, "of anyOf", s)
            stats = []
            for alt_ in sp["anyOf"]:
                need(alt_, "types stats", s)
                if alt_["types"] != ["Creature"] or len(alt_["stats"]) != 1: raise Unread("castFromGraveyard spells")
                stats.append(alt_["stats"][0])
            if sp["of"] != "spell" or [(x["stat"], x["op"]) for x in stats] != [("power", "<="), ("toughness", "<=")] \
                    or stats[0]["value"] != stats[1]["value"]: raise Unread("castFromGraveyard spells")
            return [f"during your turn, you may cast creature spells with power or toughness {stats[0]['value']} or less "
                    rf"from your graveyard\. if you cast a spell this way, that creature enters with a {E(a['withCounter'])} counter on it"]
        if s == "noLegendRule":   # 0.45
            need(a, "kind static affected duration", s)
            if a["duration"] != "whileSourceRemains" or a["affected"].get("mode") != "each": raise Unread(s)
            return ['the "legend rule" doesn\'t apply to ' + noun({k: v for k, v in a["affected"].items() if k != "mode"}, True)]
        if s == "cantBeCountered":   # 0.46
            need(a, "kind static players spells duration", s); f = a["spells"]; need(f, "of types", "spells")
            if a["players"] != "you" or a["duration"] != "whileSourceRemains" or f["of"] != "spell": raise Unread(s)
            return [lst([w.lower() for w in f["types"]], "and") + " spells you control can't be countered"]
        if s == "castForManaValue":   # 0.44
            need(a, "kind static players spells duration", s); f = a["spells"]; need(f, "of types subtypes", "spells")
            if a["players"] != "you" or a["duration"] != "whileSourceRemains" or f["of"] != "spell": raise Unread(s)
            words = [w.lower() for w in f.get("types", []) + f.get("subtypes", [])]
            if len(words) != 1: raise Unread("castForManaValue spells")
            return ["you may pay " + E("{x}") + f" rather than pay the mana cost for {words[0]} spells you cast, "
                    "where x is that spell's mana value"]
        if s in ("freeFirstEquip", "equipAtInstantSpeed"):
            need(a, "kind static players duration while", s); w = a.get("while")
            if a["players"] != "you": raise Unread("equip players")
            if a["duration"] != ("asLongAs" if w else "whileSourceRemains"): raise Unread("equip duration")
            yours = w == {"condition": "turn", "whose": "you"}
            if s == "equipAtInstantSpeed":
                if not yours: raise Unread("instant equip while")
                return ["during your turn, you may activate equip abilities any time you could cast an instant"]
            r = f"you may pay {E('{0}')} rather than pay the equip cost of the first equip ability you activate "
            if yours: return [r + "during each of your turns"]
            return [(f"as long as {cond(w, ctx)}, " if w else "") + r + "each turn"]
        if s == "noMaximumHandSize":
            if a["affected"] != {"of": "player", "controller": "you"}: raise Unread("whose hand")
            return ["you have no maximum hand size"]
        if s == "cantCast": need(a, "kind static players moreThan duration", s); return [f"each player can't cast more than {num(a['moreThan'])} spell each turn"]
        if s == "extraTrigger":
            sel = {x: y for x, y in a["affected"].items() if x != "mode"}
            r = f"if a triggered ability of {article(noun(sel))} triggers, (?:that ability|it) triggers an additional time"
            return [(f"as long as {cond(a['while'], ctx)}, " if a.get("while") else "") + r]
        if s == "castAsThoughFlash": return [f"you may cast {noun({k: v for k, v in a['spells'].items()}, True)} as though they had flash"]
        if s == "attackCost":
            need(a, "kind static cost defender affected duration while per", s)
            if a["affected"] != {"of": "permanent", "mode": "each", "types": ["Creature"]}: raise Unread("attackCost")
            who = {"you": "you", "youOrPlaneswalkers": "you or planeswalkers you control"}.get(a["defender"])
            if who is None: raise Unread("attackCost defender")
            if a.get("per"):
                if a["cost"] != "{1}" or a.get("while"): raise Unread("attack cost per")
                return [f"creatures can't attack {who} unless their controller pays " + E("{x}") + " for each of those creatures, where x is the number of " + count_of({"kind": "count", "of": a["per"]}, ctx)]
            return [(f"as long as {cond(a['while'], ctx)}, " if a.get("while") else "") + f"creatures can't attack {who} unless their controller pays {E(a['cost'].lower())} for each (?:of those creatures|creature they control that's attacking you)"]
        if s == "attacksIfAble":
            need(a, "kind static affected duration", s)
            if a["affected"] != {"self": True} or a["duration"] != "whileSourceRemains": raise Unread(s)
            return ["~ attacks each combat if able"]
        if s == "seeTopCard":
            need(a, "kind static players duration", s)
            if a["players"] != "you" or a["duration"] != "whileSourceRemains": raise Unread(s)
            return ["you may look at the top card of your library any time"]
        if s == "castFromTop":
            need(a, "kind static players spells duration", s); f = a["spells"]; need(f, "of anyOf types", "spells")
            if a["players"] != "you" or a["duration"] != "whileSourceRemains" or f["of"] != "spell": raise Unread(s)
            if "anyOf" in f and "types" in f: raise Unread("castFromTop spells")
            words = []
            for x in f.get("anyOf") or [{"types": f["types"]}]:
                if x == {"colorless": True}: words.append("colorless spells")
                else:
                    need(x, "types", "castFromTop spells")
                    words.append(" ".join(w.lower() for w in x["types"]) + " spells")
            return ["you may cast " + perm(words, "and") + " from the top of your library"]
        if s == "extraDice":
            need(a, "kind static players extra duration", s)
            if a["players"] != "you" or a["duration"] != "whileSourceRemains" or a["extra"] != 1: raise Unread(s)
            return ["if you would roll one or more dice, instead roll that many dice plus one and ignore the lowest roll"]
        if s == "attackLimit":
            need(a, "kind static affected moreThan duration", s)
            if a["affected"] != {"self": True} or a["duration"] != "whileSourceRemains": raise Unread(s)
            return [f"no more than {num(a['moreThan'])} creature can attack ~ each combat"]
        if s == "loyaltyAtInstantSpeed":
            need(a, "kind static affected duration while", s)
            if a["affected"] != {"self": True} or a["duration"] != "asLongAs" or a["while"] != {"condition": "enteredThisTurn"}: raise Unread(s)
            return ["as long as ~ entered this turn, you may activate (?:her|his|its|their) loyalty abilities any time you could cast an instant"]
        raise Unread(f"static {s}")
    if k == "keyword":
        w = a["keyword"]
        if w == "enchant":
            need(a, "kind keyword selector", w); s = a["selector"]
            return ["enchant " + noun({x: y for x, y in s.items()})]
        if w == "equip":
            need(a, "kind keyword costs target costModifier", w)
            if len(a["costs"]) != 1: raise Unread("equip cost")
            c = a["costs"][0]; c = cost(c, ctx)
            if a.get("target"):
                if a.get("costModifier"): raise Unread("discount on a targeted equip")
                tq = {k: v for k, v in a["target"].items() if k not in ("controller", "mode")}
                return [f"equip {alt(noun(tq), noun({**tq, 'types': ['Creature']}))}(?: |—){c}"]
            off = a.get("costModifier")   # 0.47: a discount while you are the monarch
            if off:
                need(off, "direction amount ifMonarch", "equip discount"); need(off["amount"], "mana", "equip discount")
                if off["direction"] != "reduce" or off["ifMonarch"] is not True: raise Unread("equip discount")
                c += rf"\. this ability costs {E(off['amount']['mana'].lower())} less to activate if you're the monarch"
            return [f"equip(?: |—){c}"]
        if w == "bushido": return [f"bushido {a['n']}"]
        if w == "protection": return [prot(a["from"], ctx)]
        if w == "landwalk": return [walk(a["walk"])]
        if w == "myriad": return ["myriad"]
        raise Unread(f"keyword {w}")
    if k == "ward": return ["ward(?: |—)" + ", ".join(cost(c, ctx) for c in a["costs"])]
    if k == "costModifier": return [cmod(a, ctx, False)]
    if k == "replacement": return [replacement(a, ctx)]
    raise Unread(f"ability {k}")

def replacement(a, ctx):
    need(a, "kind replaces instead duration unless optionalCost while", "replacement"); r = a["replaces"]; i = a["instead"]
    ev = r["event"]
    if a.get("duration") != ("asLongAs" if a.get("while") else "indefinite"): raise Unread("replacement duration")
    if ev == "damage":
        need(r, "event scope source", "damage"); need(i, "node amount target", "instead"); n = i["node"]
        if n == "preventDamage" and i["amount"] == "all" and r["scope"] == "self" and i["target"] == "self":
            x = "prevent all damage that would be dealt to ~"; w = a.get("while")
            return x if not w else alt("during your turn, " + x, "as long as " + cond(w, ctx) + ", " + x) if w == {"condition": "turn", "whose": "you"} else f"as long as {cond(w, ctx)}, {x}"
        if n == "addDamage" and r["scope"] == "each" and i["target"] == "eachOpponent": return (f"if {article(noun(r['source']))} would deal damage to an opponent(?: or a permanent an opponent controls)?, "
                                                                                f"it deals that much damage plus {i['amount']} instead")
        if n == "lifeFloor" and r["scope"] == "you" and a.get("while"): return f"if {cond(a['while'], ctx)}, damage that would reduce your life total to less than {i['amount']} reduces it to {i['amount']} instead"
        if n == "lifeFloor" and r["scope"] == "you": return (f"as long as {cond(a['while'], ctx)}, " if a.get("while") else "") + f"if damage that would be dealt to you would reduce your life total to less than {i['amount']}, it reduces your life total to {i['amount']} instead"
        raise Unread("damage replacement")
    if ev == "entersBattlefield":
        if i["node"] == "enterTapped":
            need(i, "node", "enterTapped")
            if r["scope"] == "other":
                if a.get("unless") or a.get("optionalCost"): raise Unread("other enters")
                return noun(r["affected"], True) + " enter tapped"
            if a.get("optionalCost"):
                o = a["optionalCost"]
                if o.get("kind") == "reveal":
                    if o.get("from") != "hand": raise Unread("reveal from")
                    c = o["card"]; return f"as ~ enters, you may reveal {article(noun({**c, 'of': 'card'}))} from your hand" + r"\. if you don't, (?:~|it) enters tapped"
                raise Unread("optionalCost")
            return "~ enters tapped" + (f" unless {cond(a['unless'], ctx)}" if a.get("unless") else "")
        if i["node"] == "riot":
            need(i, "node", "riot")
            if r["scope"] != "other" or a.get("unless") or a.get("optionalCost"): raise Unread("riot grant")
            return noun(r["affected"], True) + " have riot"
        if i["node"] == "enterWithCounters":   # 0.45: a named counter for each creature of the chosen type
            need(i, "node kind amount", "enterWithCounters")
            if i["amount"] != {"kind": "count", "of": {"of": "permanent", "controller": "you", "types": ["Creature"],
                                                       "subtypes": [{"chosen": "creatureType"}]}}: raise Unread("counted entry")
            return f"~ enters with {article(i['kind'])} counter on it for each creature you control of the chosen type"
        if i["node"] == "choose" and i.get("choose") == "word":
            need(i, "node choose options", "choose"); return "as ~ enters, choose " + " or ".join(E(o.lower()) for o in i["options"])
        if i["node"] == "choose": return "as ~ enters, choose a creature type"
        if i["node"] == "enterAsCopy": return ("you may have ~ enter" if i.get("optional") else "~ enters") + f" as a copy of (?:a|an|any) {noun(i['of'])} on the battlefield"
        raise Unread(f"instead {i['node']}")
    raise Unread(f"replaces {ev}")

# ------------------------------------------------------------------ the printed side
def norm(text, name, types):
    t = unicodedata.normalize("NFC", text or "")
    t = t.replace("−", "-").replace("’", "'").replace("“", '"').replace("”", '"')
    t = re.sub(r"\([^()]*\)", "", t)
    names = {name}
    if "," in name: names.add(name.split(",")[0])
    else: 
        m = re.match(r"(.+?) (?:of|the) ", name)
        if m: names.add(m.group(1))
    if "Legendary" in types and " " in name and name.split(" ")[0] not in types.split() and name.split(" ")[0] not in ("The", "A", "An"): names.add(name.split(" ")[0])
    names = {n for n in names if n == name or n not in types.split()}
    out = []
    for l in t.split("\n"):
        l = l.replace("named " + name, "named \x03")
        for n in sorted(names, key=len, reverse=True):
            l = re.sub(r"(?<![\w-])" + re.escape(n) + r"(?![\w-])", "~", l) if n == name or "Legendary" in types else l
        l = re.sub(r"\b[Tt]his (creature|artifact|enchantment|land|Aura|Equipment|Vehicle|spell|card|permanent|token|Saga|Class|Siege|Room)\b", "~", l)
        l = re.sub(r"\s+", " ", l).strip().lower().rstrip(".").strip()
        l = l.replace('."', '"').replace(" ~'s ", " ~'s ")
        if l: out.append(l)
    return out
KWLINE = re.compile(r"^(flying|trample|vigilance|reach|defender|haste|flash|lifelink|deathtouch|menace|hexproof|indestructible|storied|shroud|fear|intimidate|prowess|wither|infect|skulk|shadow|horsemanship|first strike|double strike|myriad|bushido \d+|ward (?:\{.*?\})+|ward—.*|protection from .*|\S*(?: \S+)?walk|affinity for .*)$")
def split_kw(line):
    ps = [p.strip() for p in re.split(r"[,;] ", line)]
    ps2 = []
    if all(KWLINE.match(p) for p in ps): return ps
    return None
AW = re.compile(r"^[a-z0-9 .'!\-]+ — ")

def check_face(d, printed, name, typeline):
    """returns list of problems"""
    lines = norm(printed, name, typeline)
    bars = [a for a in d.get("abilities", []) if a.get("kind") == "classLevel"]
    if bars:
        at = [i for i, l in enumerate(lines) if re.fullmatch(r"(?:\{[^}]*\})+: level \d+", l)]
        if "Class" not in d.get("subtypes", []) or len(at) != len(bars): return [("extra", "class level bars")], []
        probs, unread = check_face({**d, "abilities": [a for a in d["abilities"] if a.get("kind") != "classLevel"]}, "\n".join(lines[:at[0]]), name, typeline)
        for a, i, j in zip(bars, at, at[1:] + [len(lines)]):
            if set(a) != {"kind", "level", "cost", "abilities"} or lines[i] != f"{a['cost'].lower()}: level {a['level']}": probs.append(("extra", f"level bar {a.get('level')} v {lines[i]}"))
            p, u = check_face({"abilities": a["abilities"], "types": d.get("types", []), "subtypes": d.get("subtypes", [])}, "\n".join(lines[i + 1:j]), name, typeline)
            probs += p; unread += u
        return probs, unread
    items = []
    rows = []
    for l in lines:   # a die's results table is one ability with the line that rolls
        if re.match(r"\d+(?:—\d+)? \| ", l) and rows: rows[-1] += " " + l
        elif l.startswith("• ") and rows and re.search(r"\bchoose one\b", rows[-1]): rows[-1] += " " + l   # its modes
        else: rows.append(l)
    for l in rows:
        k = split_kw(l)
        if k: items += [("kw", x) for x in k]
        else: items.append(("ab", l))
    kws = list(d.get("keywords", [])); abil = list(d.get("abilities", []))
    probs = []; pool = [x for t, x in items if t == "kw"]; rest = [x for t, x in items if t == "ab"]
    # intrinsic: Ward listed as both keyword and ability
    if "ward" in kws and any(a.get("kind") == "ward" for a in abil): kws.remove("ward")
    if d.get("cast") : pass
    for k in kws:
        w = kwtext(k)
        if w == "can't block" and "~ can't block" in rest: rest.remove("~ can't block"); continue
        if w in pool: pool.remove(w)
        elif w in rest: rest.remove(w)
        else: probs.append(("extra", f"keyword {w}"))
    ctx = {}
    subs = d.get("subtypes", []); tys = d.get("types", [])
    def selfin(s):
        ok = set(s) <= {"of", "controller", "types", "subtypes", "anySubtypes", "anyTypes", "token"} and s.get("token") is not True
        return ok and set(s.get("types", [])) <= set(tys) and all(not isinstance(x, dict) and x in subs for x in s.get("subtypes", [])) and (not s.get("anySubtypes") or set(s["anySubtypes"]) & set(subs)) and (not s.get("anyTypes") or set(s["anyTypes"]) & set(tys))
    ctx["selfin"] = selfin
    rs = []  # (list of alternatives, source ability)
    unread = []
    ownmods = (d.get("cast") or {}).get("costModifiers") or ([d["cast"]["costModifier"]] if (d.get("cast") or {}).get("costModifier") else [])
    if d.get("cast") and set(d["cast"]) - {"costModifier", "costModifiers", "self"}: unread.append(f"cast {sorted(d['cast'])}")
    mods = []
    for m in ownmods + ([d["costModifier"]] if d.get("costModifier") else []):
        try: mods.append([cmod(m, ctx, True)])
        except (Unread, KeyError) as ex: unread.append(repr(ex))
    if d.get("alternativeCost"):
        if d["alternativeCost"] != {"mana": "{0}", "if": {"condition": "controlsCommander"}}: unread.append("alternativeCost")
        x = [l for l in rest if l == "if you control a commander, you may cast ~ without paying its mana cost"]
        if x: rest.remove(x[0])
        else: probs.append(("extra", "alternativeCost"))
    if d.get("attachOnlyTo"):   # 0.45
        only = "~ can be attached only to " + article(noun(d["attachOnlyTo"]))
        x = [l for l in rest if re.fullmatch(only, l)]
        if x: rest.remove(x[0])
        else: probs.append(("extra", "attachOnlyTo " + only))
    if d.get("sneak"):   # 0.47
        x = [l for l in rest if l == "sneak " + d["sneak"].lower()]
        if x: rest.remove(x[0])
        else: probs.append(("extra", "sneak " + d["sneak"]))
    if d.get("entersTapped"):
        x = [l for l in rest if l == "~ enters tapped"]
        if x: rest.remove(x[0])
        else: probs.append(("extra", "entersTapped"))
    # try to consume printed lines in order
    def full(p, l):
        if re.fullmatch(p, l): return True
        m = AW.match(l)
        return bool(m and re.fullmatch(p, l[m.end():]))
    cons = [False] * len(abil); left = []
    def pats(i, j):
        g = abil[i:j]
        if len(g) == 1: return ability(g[0], ctx)
        if len(g) == 2 and all(a.get("kind") == "triggered" and set(a) == {"kind", "trigger", "effects"} for a in g) \
                and g[0]["effects"] == g[1]["effects"] and g[0]["trigger"] == {"on": "entersBattlefield", "source": {"self": True}} \
                and g[1]["trigger"] == {"on": "upkeep", "source": {"controller": "you", "of": "any"}}:
            return ["when ~ enters and at the beginning of your upkeep, " + effects(g[0]["effects"], dict(ctx))]
        if len(g) == 2 and [x.get("instead", {}).get("node") for x in g] == ["choose", "enterWithCounters"]:
            first, second = ability(g[0], ctx), ability(g[1], ctx)   # one paragraph about one entry
            return [alt(*first) + r"\. " + alt(*second)]
        if all(a.get("kind") == "keyword" and a.get("keyword") == "protection" and set(a["from"]) == {"colors"} for a in g):
            return [prot({"colors": [c for a in g for c in a["from"]["colors"]]}, ctx)]
        if all(a.get("kind") == "static" and a["static"] in ("modifyPT", "grantKeyword", "grantAbility", "changeTypes") for a in g): return [static_group(g, ctx)]
        return []
    cache = {}
    def tryspan(i, j, l):
        if (i, j) not in cache:
            try: cache[i, j] = pats(i, j)
            except (Unread, KeyError, TypeError, IndexError, AttributeError) as ex:
                cache[i, j] = []
                if j == i + 1: unread.append(f"{type(ex).__name__}: {ex}")
        return any(full(p, l) for p in cache[i, j])
    for l in pool + rest:
        hit = None
        for m in mods:
            if full(m[0], l): hit = m; break
        if hit: mods.remove(hit); continue
        for w in (6, 5, 4, 3, 2, 1):
            for i in range(len(abil) - w + 1):
                if any(cons[i:i + w]): continue
                if tryspan(i, i + w, l): hit = (i, i + w); break
            if hit: break
        if hit:
            for x in range(*hit): cons[x] = True
        else: left.append(l)
    for i, c in enumerate(cons):
        if not c: probs.append(("extra", f"ability {i}: " + json.dumps(abil[i], ensure_ascii=False)[:600] + "  => " + "".join(cache.get((i, i + 1)) or ["?"])[:900]))
    for m in mods: probs.append(("extra", "cost modifier => " + m[0]))
    if d.get("spell") is not None:
        sp = d["spell"]; 
        try:
            need(sp, "targets effects additionalCosts modes gift overload flashback", "spell")
            def body(x, c):
                if (x.get("targets") == "none") != (not any('"mode": "target"' in json.dumps(e) for e in x["effects"])): raise Unread(f"targets word {x.get('targets')}")
                if any("plus" in e for e in x["effects"]) != (x.get("targets") == "targetSpellOrAbilityWithTargets"): raise Unread(f"targets word {x.get('targets')}")
                return effects(x["effects"], dict(c))
            ac = [("as an additional cost to cast ~, " + cost(c, {})) for c in sp.get("additionalCosts", [])]
            if sp.get("modes"):
                if "effects" in sp or "targets" in sp: raise Unread("modes beside effects")
                p = bullets(sp["modes"], {}, body)
            else: p = body(sp, {})
            if sp.get("gift"):
                if sp["gift"] != "card": raise Unread("gift")
                p = r"gift a card\. " + p
            if sp.get("overload"): p += r"\. overload " + E(sp["overload"].lower())
            if sp.get("flashback"): p += r"\. " + flashback(sp["flashback"])
            txt = ". ".join(left)
            for x in ac: p = x + r"\. " + p
            if re.fullmatch(p, txt): left = []
            else: probs.append(("extra", "spell " + json.dumps(sp, ensure_ascii=False)[:600] + " => " + p[:900]))
        except (Unread, KeyError, TypeError, AttributeError) as ex: unread.append(f"spell {type(ex).__name__}: {ex}")
    known = set("id oracleId name text manaCost supertypes types subtypes colorIdentity power toughness colors loyalty keywords abilities spell cast layout adventure faces costModifier entersTapped alternativeCost attachOnlyTo sneak prepare".split())
    if set(d) - known: unread.append(f"card fields {sorted(set(d)-known)}")
    for l in left: probs.append(("missing", l))
    return probs, unread

def flashback(f):
    need(f, "mana tap", "flashback")
    if len(f) != 1: raise Unread("flashback cost")
    if "mana" in f: return "flashback " + E(f["mana"].lower())
    t = f["tap"]; need(t, "of controller types subtypes colors", "flashback tap")
    if t["of"] != "permanent" or t["controller"] != "you": raise Unread("flashback tap whose")
    colours = {"W": "white", "U": "blue", "B": "black", "R": "red", "G": "green"}
    words = [colours[c] for c in t.get("colors", [])] + [w.lower() for w in t.get("types", []) + t.get("subtypes", [])]
    return "flashback—tap an untapped " + " ".join(words) + " you control"

def facts(d, name, mc, tl, p, t, ci=None, loy=None):
    out = []
    if d["name"] != name: out.append(("fact", f"name {d['name']} v {name}"))
    if (d.get("manaCost") or "") != (mc or ""): out.append(("fact", f"cost {d.get('manaCost')} v {mc}"))
    left, _, right = tl.partition("—"); w = left.split()
    sup = [x for x in w if x in ("Legendary", "Basic", "Snow", "World", "Kindred")]; ty = [x for x in w if x not in sup]
    if d.get("supertypes", []) != sup: out.append(("fact", f"supertypes {d.get('supertypes')} v {sup}"))
    if d.get("types", []) != ty: out.append(("fact", f"types {d.get('types')} v {ty}"))
    if " ".join(d.get("subtypes", [])) != right.strip(): out.append(("fact", f"subtypes {d.get('subtypes')} v {right.strip()}"))
    for k, v in (("power", p), ("toughness", t)):
        if str(d.get(k)) != str(v): out.append(("fact", f"{k} {d.get(k)} v {v}"))
    if ci is not None and sorted(d.get("colorIdentity", [])) != sorted(ci): out.append(("fact", f"identity {d.get('colorIdentity')} v {ci}"))
    return out

def check(rec):
    d, s = rec["dsl"], rec["scry"]; pr, un = [], []
    def face(body, f, ci):
        pr.extend(facts(body, f["name"], f["mana_cost"], f["type_line"], f.get("power"), f.get("toughness"), ci))
        if s.get("color_indicator") or f.get("color_indicator"):
            if sorted(body.get("colors", [])) != sorted(f.get("color_indicator") or s["color_indicator"]): pr.append(("fact", "colour indicator"))
        elif body.get("colors"): pr.append(("fact", "colors without indicator"))
        a, b = check_face(body, f.get("oracle_text"), f["name"], f["type_line"]); pr.extend(a); un.extend(b)
    if d.get("faces"):
        for b, f in zip(d["faces"], s["card_faces"]): face(b, f, None)
    elif d.get("prepare"):   # 0.49: the creature is the card; the spell is a face of its own
        f = s["card_faces"]; face(d, f[0], s["color_identity"])
        a = d["prepare"]; face(a, f[1], None)
    elif d.get("adventure"):
        f = s["card_faces"]; face(d, f[0], s["color_identity"])
        a = d["adventure"]; face({**a}, f[1], None)
    else: face(d, s, s["color_identity"])
    return pr, un

if __name__ == "__main__":
    recs = [json.loads(l) for l in open(sys.argv[1])]
    out = open(sys.argv[2], "w"); st = collections.Counter()
    for r in recs:
        try: pr, un = check(r)
        except (Unread, KeyError, TypeError, IndexError, AttributeError) as ex: pr, un = [], [f"{type(ex).__name__}: {ex}"]
        res = "unread" if un else "flag" if pr else "match"; st[res] += 1
        if r["decks"]: st["deck-" + res] += 1
        out.write(json.dumps({"name": r["name"], "decks": r["decks"], "result": res, "problems": pr, "unread": un}, ensure_ascii=False) + "\n")
    print(dict(st))
