"""Card checker, one part: effect lists, triggers, statics and abilities.

Independent of the compiler like `render_check.py`: it imports nothing from it."""

import re

from render_objects import amount_x, article, cond, count_of, noun, obj, pl_target
from render_words import COLOR, E, Unread, alt, kwtext, lst, need, num, perm, plural, pt, signed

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
        if e == {"node": "sacrifice", "target": {"self": True}}: ctx["sacself"] = True   # "sacrifice ~ and it deals ..."
        # same object as an earlier unit: printed as a pronoun
        if isinstance(tg, dict) and tg in prev and tg.get("mode") in ("target", "each", None) and not tg.get("self") and tg.get("of") != "player":
            t = alt(t, effect_with(u, {"of": "permanent", "ref": "chosenTarget"}, ctx))
        # After an effect on the source "it" is the source ("put a counter on ~. it gains flying"), and nothing else.
        if tg == {"self": True} and tg in prev: t = alt(t, effect_with(u, {"of": "permanent", "ref": "createdByPreviousEffect"}, ctx))
        if isinstance(tg, dict) and tg.get("ref") == "triggerObject" and {"self": True} in prev: raise Unread("the trigger's object after the source")
        if e["node"] == "attach" and isinstance(e.get("to"), dict) and e["to"].get("mode") == "target": prev.append(e["to"])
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
        if on == "endStep": return "at the beginning of " + (whose if c else alt("each player's", "each", "the")) + " end step"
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
    elif host: sub = alt("equipped creature", "enchanted creature", "enchanted land", "enchanted permanent", "enchanted artifact")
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
        if kw in ("cant_be_blocked", "cant_block", "cant_attack"): return (kwtext(kw),) * 2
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
    bare = [({f: v for f, v in a.items() if f != "affected"}, {f: v for f, v in a["affected"].items() if f != "subtypes"}) for a in as_]
    if len(as_) == 2 and a0.get("keyword") == "indestructible" and bare[0] == bare[1] and as_[1]["affected"] != a0["affected"] \
            and all(len(a["affected"].get("subtypes", [])) == 1 for a in as_):   # one static for each subtype, printed as one
        return static_group([{**a0, "affected": {**bare[0][1], "anySubtypes": [a["affected"]["subtypes"][0] for a in as_]}}], ctx)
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
        for z in range(len(flat) - 1):   # both restrictions are printed as one
            if flat[z:z + 2] == ["can't attack", "can't block"]: flat[z:z + 2] = ["can't attack or block"]; break
        # also allow one flat list: 'has ward, is a Bird, and can't be blocked'
        v = [lst(flat, "and")]
        if len(ps) > 1 and len(flat) == len(ps):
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

def bullets(m, ctx, render):
    """"choose one" with its bulleted modes, a named mode after its name"""
    need(m, "least most list mostIf", "modes")
    either = (m["least"], m["most"]) == (1, 2)
    if (m["least"], m["most"]) != (1, 1) and not either or either and (len(m["list"]) != 2 or m.get("mostIf")): raise Unread("how many modes")
    head = "choose one or both —" if either else "choose one —"
    if m.get("mostIf"):
        if m["mostIf"] != {"most": 2, "if": {"condition": "controlsCommander"}}: raise Unread("mostIf")
        head = r"choose one\. if you control a commander as you cast ~, you may choose both instead"
    out = head
    for x in m["list"]:
        need(x, "name targets effects", "mode")
        out += " • " + (E(x["name"].lower() + " — ") if x.get("name") else "") + render(x, ctx)
    return out

_ONE_ONE = {"node": "pump", "power": 1, "toughness": 1, "duration": "untilEndOfTurn"}
WRITTEN_OUT = {   # keywords compiled as the ability they stand for
    "prowess": {"kind": "triggered", "trigger": {"on": "castSpell", "source": {"of": "spell", "controller": "you", "notTypes": ["Creature"]}},   # 702.108a
                "effects": [{**_ONE_ONE, "target": {"self": True}}]},
    "exalted": {"kind": "triggered", "trigger": {"on": "attacks", "alone": True, "source": {"of": "permanent", "controller": "you", "types": ["Creature"]}},   # 702.83a
                "effects": [{**_ONE_ONE, "target": {"of": "permanent", "ref": "triggerObject"}}]},
}

def cycling(a):
    """702.29a, 702.29e: the keyword this ability from the hand is printed as, or None"""
    c, e = a["costs"], a.get("effects", [])
    if set(a) != {"kind", "zone", "costs", "effects"} or a["zone"] != "hand" or len(c) != 2 or len(e) != 1 or c[0]["cost"] != "mana" \
            or c[1] != {"cost": "discard", "selector": {"self": True}}: return None
    cost_ = E(c[0]["amount"].lower())
    if e[0] == {"node": "draw", "count": 1, "target": {"controller": "you", "of": "player"}}: return "cycling " + cost_
    f = e[0].get("filter", {})
    if e[0] != {"node": "search", "filter": f, "reveal": True, "shuffle": "after", "destination": "hand"}: return None
    if f == {"of": "card", "types": ["Land"], "supertypes": ["Basic"]}: return "basic landcycling " + cost_
    if set(f) == {"of", "subtypes"} and len(f["subtypes"]) == 1: return E(f["subtypes"][0].lower()) + "cycling " + cost_
    return None

def ability(a, ctx0):
    """list of alternative full-ability patterns"""
    short = next((w for w, x in WRITTEN_OUT.items() if a == x), None) or (cycling(a) if a.get("kind") == "activated" else None)
    return ([short] if short else []) + written_ability(a, ctx0)

def written_ability(a, ctx0):
    ctx = dict(ctx0); k = a.get("kind")
    if k == "chapter":   # 0.49: a Saga's chapters, numbered as printed
        need(a, "kind chapters effects", k)
        return [", ".join("i ii iii iv v vi vii viii ix x".split()[n - 1] for n in a["chapters"]) + " — " + effects(a["effects"], dict(ctx))]
    if k == "activated":
        need(a, "kind costs effects modes limit zone timing activateIf costModifier", k)

        ctx["zone"] = a.get("zone")
        ctx["sacself"] = any(c["cost"] == "removeCounters" or c["cost"] in ("sacrifice", "discard") and (c.get("selector") or {}).get("self") for c in a["costs"])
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
        if (z == "hand") != any(c["cost"] == "discard" and (c.get("selector") or {}).get("self") for c in a["costs"]): raise Unread("hand ability")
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


# These modules import this one back, so they come after the definitions.
from render_costs import cmod, cost  # noqa: E402
from render_effect import DUR, effect, grp_subject, pump_group  # noqa: E402
