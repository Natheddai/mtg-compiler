"""Card checker, one part: who and what: a selector as the wordings of a noun phrase, amounts and conditions.

Independent of the compiler like `render_check.py`: it imports nothing from it."""

import re

from render_words import COLOR, E, Unread, alt, kwtext, lst, need, num, perm, plural

# ------------------------------------------------------------------ selectors
SELF = "~"
def types_sub(sel, pl, card):
    """adjectives + noun"""
    adj, noun = [], None
    f = plural if pl else (lambda w: w.lower())
    st = sel.get("supertypes", [])
    noncolors = ["non" + COLOR[c] for c in sel.get("notColors", [])]   # 0.50; "nonblack attacking", "nonartifact, nonblack"
    if sel.get("state") or sel.get("attacking"): adj += noncolors
    if sel.get("attacking") or sel.get("state") == ["attacking"]: adj.append("attacking")
    if sel.get("state") == ["blocking"]: adj.append("blocking")
    if sel.get("state") in (["tapped"], ["untapped"]): adj.append(sel["state"][0])
    if sel.get("state") and sel["state"] not in (["attacking"], ["blocking"], ["tapped"], ["untapped"]): raise Unread(f"state {sel['state']}")
    if sel.get("token") is False: adj.append("nontoken")
    if sel.get("historic"): adj.append("historic")
    for s in sel.get("notSupertypes", []): adj.append("non" + s.lower())
    for s in st: adj.append(s.lower())
    if sel.get("colors"): adj.append(lst([COLOR[c] for c in sel["colors"]], "and"))
    if sel.get("anyColors"): adj.append(perm([COLOR[c] for c in sel["anyColors"]], "or"))
    for s in sel.get("notSubtypes", []): adj.append("non-" + E(s.lower()))
    for s in sel.get("notTypes", []): adj.append("non" + s.lower())
    if not (sel.get("state") or sel.get("attacking")): adj += noncolors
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
SELKEYS = "of notColors mode controller types subtypes supertypes notTypes notSubtypes notSupertypes anyTypes anySubtypes token other colors anyColors stats zone keywords anyKeywords notKeywords state attacking commander attachedBy quantity attackedThisTurn relation ref anyOf self historic sharesWithHost"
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
    every = ("Artifact", "Creature", "Enchantment", "Land", "Planeswalker")
    return sel.get("of") == "card" and (sel.get("anyOf") == [{"types": [t]} for t in every] or sel.get("anyTypes") == [*every])
def noun(sel, pl=False, lead=None):
    """noun phrase without determiner"""
    need(sel, SELKEYS, "selector")
    if sel.get("of") not in ("permanent", "card", "spell", "any"): raise Unread(f"selector of {sel.get('of')}")
    for k in ("other", "quantity", "ref", "relation", "self", "mode"):
        if sel.get(k): raise Unread(f"unrendered {k}")
    ab = None
    if of_card_permanent(sel):          # 110.4a: every permanent type a card can have
        return noun({k: v for k, v in sel.items() if k not in ("anyOf", "anyTypes")}, pl).replace("card", "permanent card")
    if sel.get("anyOf"):
        if [x for x in sel["anyOf"]] == [{"state": ["attacking"]}, {"state": ["blocking"]}]: ab = "attacking or blocking"; sel = {k: v for k, v in sel.items() if k != "anyOf"}
        else:
            base = {k: v for k, v in sel.items() if k not in ("anyOf", "zone", "controller")}
            tail = {k: v for k, v in sel.items() if k in ("controller",)}
            return perm([noun({**base, **x}, pl) for x in sel["anyOf"]], "or") + ctrl(sel, pl) + zone(sel)
    adj, n, ch = types_sub(sel, pl, None)
    if ab: adj = [ab] + adj
    suf = suffix(sel, pl); pre = ""
    mixed = sel.get("anyTypes", [])
    if "Creature" in mixed and len(mixed) > 1 and (any(sel.get(k) for k in ("keywords", "anyKeywords", "notKeywords"))
                                                   or any(s["stat"] != "manaValue" for s in sel.get("stats") or [])):
        suf = " that are each" + suf     # the text's "artifact or creature with flying" asks it of the creature alone
    if "\x00" in suf: suf, pre = suf.split("\x00"); adj = [pre] + adj
    if sel.get("commander"): 
        if set(sel) - set("of commander types controller mode other".split()): raise Unread("commander")
        n = alt(plural("commander") if pl else "commander", "commander creatures" if pl else "commander creature")
    if ch: suf = "(?: of the chosen type| of that type)" + suf
    a = re.sub(r"\b(non\w+) (?=non)", r"\1,? ", " ".join(adj)); body = (a + " " if a else "") + n
    c = ctrl(sel, pl)
    bodies = [body + c + suf + zone(sel)]
    if pre: bodies.append(re.sub("^" + re.escape(pre + " "), "", body) + c + (" that are " if pl else " that's ") + pre + suf)
    if adj and adj[0] == "attacking" and sel.get("colors") and not pre:     # "red attacking creatures"
        bodies.append(" ".join([*adj[1:], adj[0], n]) + c + suf + zone(sel))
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
        need(sel, "of relation types", "host"); return alt("equipped creature", "enchanted creature", "enchanted permanent", "enchanted land", "enchanted artifact") if not ctx.get("hostsrc") else alt("equipped creature", "enchanted creature", "enchanted land", "it", "that creature")
    r = sel.get("ref")
    if r == "triggerObject": return alt("it", "that creature", "that permanent", "that card", "that spell", "that artifact", "that enchantment", "that land", "that equipment", "that token")
    if r == "chosenTarget": return alt("it", "that creature", "that permanent", "that land")
    if r == "movedByPreviousEffect": return alt("it", "that card", "those cards")
    if r == "createdByPreviousEffect": return "it"
    if r: raise Unread(f"ref {r}")
    m = sel.get("mode"); other = sel.get("other")
    if sel.get("of") == "any" and m == "target":
        if [x.get("of") for x in sel.get("anyOf", [])] == ["player", "permanent"]:   # another word than "any target" (115.4)
            need(sel, "of mode anyOf", "player or planeswalker"); who, pw = sel["anyOf"]
            if pw != {"of": "permanent", "types": ["Planeswalker"]} or set(who) - {"of", "controller"}: raise Unread("player or planeswalker")
            return "target " + {None: "player", "opponent": "opponent"}[who.get("controller")] + " or planeswalker"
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
