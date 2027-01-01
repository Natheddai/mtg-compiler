"""Card checker, one part: one effect as the wordings of a sentence.

Independent of the compiler like `render_check.py`: it imports nothing from it."""

from render_objects import amount_x, amt_phrase, article, count_of, noun, obj, pl_target
from render_words import COLOR, E, Unread, alt, kwtext, lst, need, num, perm, pt, signed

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
    if es[0].get("duration") not in DUR: raise Unread("an effect without its end")
    d = DUR[es[0]["duration"]] if not {"cant_be_blocked", "cant_block", "cant_attack"} & set(kws) else alt("this turn", "until end of turn")
    def join(i):
        ps = [f"{x[i]} {x[2]}" if x[2] else x[i] for x in parts]
        return lst(ps, "and")
    subj = grp_subject(t, ctx, "\x01", "\x02")
    def fill(d1, d2): return d1 + subj.replace("\x01", join(0)).replace("\x02", join(1)) + d2
    return alt(fill("", " " + d + wherex), fill(d + ", ", wherex))

# 111.10b and 111.10f: what a Food and a Clue token are, written from the rules.
def _predefined(name, costs, effect):
    you = {"controller": "you", "of": "player"}
    return {"types": ["Artifact"], "subtypes": [name], "abilities": [{"kind": "activated", "costs": [
        {"cost": "mana", "amount": "{2}"}, *costs, {"cost": "sacrifice", "selector": {"self": True}}], "effects": [{**effect, "target": you}]}]}
PREDEFINED = {"Food": _predefined("Food", [{"cost": "tap"}], {"node": "gainLife", "amount": 3}),
              "Clue": _predefined("Clue", [], {"node": "draw", "count": 1})}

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
    told = PREDEFINED.get(e.get("name"))                  # printed as its name alone ("create a Food token")
    if told and told == {k: v for k, v in e.items() if k not in ("node", "target", "count", "name", "optional", "entersTapped")}:
        pre, post = (lambda pl: e["name"].lower() + (" tokens" if pl else " token")), ""
    if isinstance(n, int):
        t = f"(?:a|an) {tap}{pre(False)}{post}" if n == 1 else f"{num(n)} {tap}{pre(True)}{post}"
        ts = [t]
    else:
        x = amount_x(n, ctx); ts = [f"x {tap}{pre(True)}{post}, where x is {x}", f"a number of {tap}{pre(True)}{post} equal to {x}"]
        if n["kind"] == "count": ts.append((f"(?:a|an) {tap}{pre(False)}" if n.get("times", 1) == 1 else f"{num(n['times'])} {tap}{pre(True)}") + post + f" for each {count_of(n, ctx, singular=True)}")
        if n["kind"] == "eventAmount": ts.append(f"that many {tap}{pre(True)}{post}")
    made = player_verb(e["target"], ctx, "creates") + " " + alt(*ts)
    return alt(made, "investigate") if told and not post and e["name"] == "Clue" and n == 1 and not tap \
        and e["target"] == {"controller": "you", "of": "player"} else made       # 701.16a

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


# These modules import this one back, so they come after the definitions.
from render_abilities import ability, effects  # noqa: E402
from render_costs import mana, rider_text  # noqa: E402
