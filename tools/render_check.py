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

import json
import re
import sys
import unicodedata
import collections

from render_abilities import ability, bullets, effects, prot, static_group
from render_costs import cmod, cost
from render_objects import article, noun
from render_words import E, Unread, alt, kwtext, need

# Read elsewhere under this module's name.
from render_abilities import SPELL_SHAPES, effect_with, group_key, pay_reveal, replacement, static, trig, walk  # noqa: F401
from render_costs import mana, rider_text, spend_text  # noqa: F401
from render_effect import (  # noqa: F401
    DUR, damage, effect, grp_subject, look_top, move, player_verb, pump_group, search, subj_verb, tokens)
from render_objects import (  # noqa: F401
    SELF, SELF_FIELDS, SELKEYS, amount_x, amt_phrase, cond, count_of, ctrl, obj, of_card_permanent, pl_target,
    suffix, types_sub, zone)
from render_words import COLOR, IRREG, KW, KWN, NUM, TYPES, lst, num, opt, perm, plural, pt, signed  # noqa: F401

# ------------------------------------------------------------------ the printed side
def norm(text, name, types):
    t = unicodedata.normalize("NFC", text or "")
    t = t.replace("−", "-").replace("’", "'").replace("“", '"').replace("”", '"')
    t = re.sub(r"\([^()]*\)", "", t)
    t = re.sub(r"\b(?:he|she) (?=gains? |gets? )", "it ", t)   # a person's card speaks of itself so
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
KWLINE = re.compile(r"^(flying|trample|vigilance|reach|defender|haste|flash|lifelink|deathtouch|menace|hexproof|indestructible|storied|shroud|fear|intimidate|prowess|wither|infect|skulk|shadow|horsemanship|first strike|double strike|myriad|exalted|(?:basic land|[a-z]+)?cycling (?:\{[^}]*\})+|bushido \d+|ward (?:\{.*?\})+|ward—.*|protection from .*|\S*(?: \S+)?walk|affinity for .*)$")
def split_kw(line):
    ps = [p.strip() for p in re.split(r"[,;] ", line)]
    ps2 = []
    if all(KWLINE.match(p) for p in ps): return ps
    return None
# An ability word or flavor word is dropped (207.2c, 207.2d); a keyword before a dash adds a rule, so it stays and is missed.
AW = re.compile(r"^(?!(?:boast|exhaust|forecast|max speed|power-up|solved|visit|companion|cumulative upkeep) — )[a-z0-9 .'!~\-]+ — ")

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
