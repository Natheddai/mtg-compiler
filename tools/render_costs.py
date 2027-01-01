"""Card checker, one part: costs and cost modifiers.

Independent of the compiler like `render_check.py`: it imports nothing from it."""

import itertools

from render_objects import article, cond, count_of, ctrl, noun
from render_words import COLOR, E, Unread, alt, kwtext, need, num, perm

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
        if s.get("controller") != "you": raise Unread("sacrifice whose")   # 701.21a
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
        if m["turn"] not in ("casterTurn", "notCasterTurn"): raise Unread("turn")
        r = r + " during your turn" if m["turn"] == "casterTurn" else alt("during turns other than yours, " + r, r + " except during its controller's turn")
    if m.get("while") or m.get("if"): r += " if " + cond(m.get("while") or m.get("if"), ctx)
    return alt(r, affinity) if affinity else r


# These modules import this one back, so they come after the definitions.
from render_abilities import effects  # noqa: E402
