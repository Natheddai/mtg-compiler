"""Generate the vocabulary section of docs/PERCHANCE_JOB.md from the manifest.

    python tools/perchance_vocab.py capabilities-<engine>.json            # print
    python tools/perchance_vocab.py capabilities-<engine>.json --write    # update the doc

Only what the engine *implements* is listed (``effectsImplemented``,
``costsImplemented``, ``implemented`` values, ``spellTriples``,
``triggerShapes``, ``activatedTargets``/``activatedShapes``, the selector
shorthands). A weak model given only this list can still be wrong, but it
cannot be pointed at a node the engine does not run. Offline; reads one file.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOC = ROOT / "docs" / "PERCHANCE_JOB.md"
BEGIN = "<!-- BEGIN GENERATED VOCABULARY: tools/perchance_vocab.py -->"
END = "<!-- END GENERATED VOCABULARY -->"


def _effect_limit(kind: dict) -> str:
    """How many effects one ability of this kind may carry, as the oracle reads it: up to
    ``implementedEffectsMax`` when the manifest gives one, else exactly ``implementedEffects``;
    plus ``maxTargetedEffects`` when present."""
    hi = kind.get("implementedEffectsMax")
    if hi is None or hi == 1:
        n = kind["implementedEffects"] if hi is None else 1
        text = f"Exactly {n} effect" + ("" if n == 1 else "s")
    else:
        text = "1 or 2 effects" if hi == 2 else f"1 to {hi} effects"
    t = kind.get("maxTargetedEffects")
    return text + (f"; at most {t} targeted" if t is not None else "")


def _cost_lines(V, implemented):
    """One line per implemented cost kind: the cost object with its required slots filled by an
    example of the right type, then the optional slots by name."""
    out = []
    for kind in implemented:
        params = V["costs"]["kinds"][kind]["params"]
        obj = {"cost": kind}
        for name, p in sorted(params.items()):
            if not p.get("required"):
                continue
            t = p["type"]
            obj[name] = ("{1}{R}" if t == "mana" else {"self": True} if t == "selector"
                         else p.get("min", 1) if t == "int" else p["values"][0] if t == "enum" else "x")
        opt = sorted(n for n, p in params.items() if not p.get("required"))
        out.append(f"- `{kind}`: `{json.dumps(obj)}`" + (f"; optional: {', '.join(f'`{n}`' for n in opt)}" if opt else ""))
    return out


def _slots(V, node):
    out = []
    for name, s in sorted(V["effects"][node]["slots"].items()):
        t = s["type"]
        if t == "selector":
            t = "a target word (see Target words)"
        elif t == "amount":
            t = f"whole number{' >= ' + str(s['min']) if 'min' in s else ''}"
        elif t == "enum":
            vals = s.get("implemented") or s.get("values")
            t = "one of " + ", ".join(f"`{v}`" for v in vals)
        elif t == "strlist":
            vals = s.get("implemented") or s.get("values")
            t = "list of " + (", ".join(f"`{v}`" for v in vals) if vals else "card subtypes")
        elif t == "int":
            t = "whole number"
        out.append(f"`{name}`{'' if s.get('required') else ' (optional)'}: {t}")
    return "; ".join(out)


def _since(entry: dict) -> str:
    return f" (files stamped {entry['since']} or later only)" if entry.get("since") else ""


def _watcher_lines(V: dict, trigger_fields: dict) -> list[str]:
    """Engine 0.3.7 (E1) `v06.watcherSource`: a trigger source that is a selector, not a word. Everything
    here is read from the manifest: the events, the allowed fields, which of them carry `since`, and
    `trigger.oneOrMore`. A manifest without the key has no watcher sources, so nothing is written."""
    ws = V.get("watcherSource")
    if not ws:
        return []
    fields = V["selector"]["fields"]
    L = ["", "**Watcher source** (\"whenever another creature you control dies\"): when `trigger.on` is "
         + ", ".join(f"`{e}`" for e in ws["events"]) + ", `trigger.source` may be a selector object written out, "
         f"not a word. It needs `of`: `\"{ws['of']}\"` and may use only these fields:", ""]
    meaning = {"other": "`true` = \"another\" / \"other\"", "controller": "`\"you\"` = \"you control\"",
               "token": "`false` = \"nontoken\", `true` = \"token\"",
               "relation": "`\"host\"` = the permanent it is attached to", "types": "the card types, e.g. `[\"Creature\"]`"}
    for f in ws["fields"]:
        note = f": {meaning[f]}" if f in meaning else ""
        L.append(f"- `{f}`{note}{_since(fields.get(f, {}))}")
    # "Equipped creature" is the host relation (engine 0.3.8 README: `{of: permanent, relation: host}`, no `types`).
    if "relation" in ws["fields"] and "host" in fields.get("relation", {}).get("values", []):
        L += ["", "\"Whenever equipped creature ...\": `trigger.source` is `{\"of\": \"permanent\", \"relation\": \"host\"}`, "
              "with no `types`."]
    one = trigger_fields.get("oneOrMore")
    if one:
        L += ["", "`trigger.oneOrMore`: `true` for \"whenever one or more ... die\" (one trigger per event, however many "
              "permanents)" + _since(one) + ". It needs a watcher source."]
    # Engine 0.3.8 (E2): combat damage. Both fields are read from the manifest, so an older one writes nothing.
    combat, recipient = trigger_fields.get("combat"), trigger_fields.get("recipient")
    if combat:
        L += ["", "`trigger.combat`: `true` for \"deals combat damage\"" + _since(combat) + ". It is required when a watcher "
              "source's `trigger.on` is `dealsDamage`, and only `dealsDamage` may use it."]
    if recipient:
        L += ["", "`trigger.recipient`: who is dealt the damage (\"to a player\", \"to an opponent\"), a recipient word "
              "(see Trigger `recipient`)" + _since(recipient) + ". Only `dealsDamage` may use it."]
    return L


def generate(manifest: dict, manifest_name: str) -> str:
    V = manifest["v06"]
    ak = V["abilityKinds"]
    sh = {p: {w: json.loads(s) for w, s in ws.items()} for p, ws in V["selector"]["shorthands"].items()}
    # Engine 0.3.5 key: words the v0.1-v0.5 rewrite does not apply (position -> words). Absent before 0.3.5.
    v06_only = {p: set(ws) for p, ws in V["selector"].get("v06OnlyShorthands", {}).items()}
    L = [BEGIN, f"Generated from `{manifest_name}` by `tools/perchance_vocab.py`. Do not edit by hand.", ""]
    L += ["**Card types** (`types`; more than one only as `v06.cardTypeSets` allows): " + ", ".join(f"`{t}`" for t in manifest["cardTypes"]) + ".",
          "**Supertypes**: " + ", ".join(f"`{t}`" for t in manifest["supertypes"]) + ".",
          "**Keywords** (`keywords`, lower case, `_` for spaces): " + ", ".join(f"`{k}`" for k in manifest["keywords"]) + ".",
          "**Subtypes**: the creature/land types from the card's type line, spelled as printed.", ""]
    L += ["### Target words", "", "Copy the object exactly where a slot says *target word*.", ""]
    for pos, title in (("target", "Effect `target`"), ("triggerSource", "Trigger `source`"),
                       ("staticAffected", "Static `affected`"), ("attachment", "Attach `attachment`"),
                       ("damageRecipient", "Trigger `recipient`"), ("effectSource", "Damage `source` (0.26)")):
        if pos not in sh:        # `attachment` exists from 0.3.5, `damageRecipient` from 0.3.8, `effectSource` 0.3.37
            continue
        L += [f"{title}:", ""]
        L += [f"- `{w}`: `{json.dumps(s, sort_keys=True, separators=(', ', ': '))}`"
              + (" (files stamped 0.6 or later only)" if w in v06_only.get(pos, ()) else "")
              for w, s in sorted(sh[pos].items())]
        L.append("")
    nodes = sorted(set(ak["spell"]["effectsImplemented"]) | set(ak["triggered"]["effectsImplemented"])
                   | set(ak["activated"]["effectsImplemented"]))
    L += ["### Effect nodes and their slots", ""]
    L += [f"- `{n}`: {_slots(V, n)}" for n in nodes]
    L += ["", "### Instants and sorceries (`spell`)", "",
          f"{_effect_limit(ak['spell'])}. Allowed (node, target word, `spell.targets`):", ""]
    L += [f"- `{t['node']}` + `{t['target']}` + `\"targets\": \"{t['targets']}\"`"
          for t in sorted(manifest["spellTriples"], key=lambda t: (t["node"], t["target"], t["targets"]))]
    trig = ak["triggered"]["fields"]["trigger"]["fields"]["on"]["values"]
    L += ["", "### Triggered abilities (`\"kind\": \"triggered\"`)", "",
          f"`trigger.on`: " + ", ".join(f"`{x}`" for x in trig) + ". `trigger.source`: a trigger source word.",
          f"{_effect_limit(ak['triggered'])}. Allowed (node, target word):", ""]
    L += [f"- `{n}`: " + ", ".join(f"`{w}`" for w in ws) for n, ws in sorted(V["triggerShapes"].items())]
    L += _watcher_lines(V, ak["triggered"]["fields"]["trigger"]["fields"])
    if {"entersBattlefield", "attacks"} <= set(manifest["triggerEvents"]):
        L += ["", "\"Whenever ~ enters or attacks\" is two abilities, never one: a triggered ability with `trigger.on` "
              "`entersBattlefield` and a second with `attacks`, both with `source` `{\"self\": true}` and the same `effects`."]
    L += ["", "### Activated abilities (`\"kind\": \"activated\"`)", "",
          "Costs (`costs`, 1 to " + str(ak["activated"].get("implementedCostsMax", 1)) + ", each kind once): "
          + ", ".join(f"`{c}`" for c in ak["activated"]["costsImplemented"]) + ".", "",
          "Cost objects: each entry of `costs` is one of these, copied exactly. `{T}` is never written inside a "
          "`mana` amount: a cost like `{1}{R}, {T}` is two cost objects, `mana` and `tap` together, in the `costs` "
          "list. A `mana` amount is only digits and the letters W, U, B, R, G, C, each in braces.", ""]
    L += _cost_lines(V, ak["activated"]["costsImplemented"])
    L += ["", f"{_effect_limit(ak['activated'])}. Allowed (node, target word):", ""]
    L += [f"- `{n}`: " + ", ".join(f"`{w}`" for w in ws) for n, ws in sorted(V["activatedTargets"].items())]
    L += [f"- `{s['node']}` (mana ability): only with the single cost `{s['cost']}`, target `{s['target']}`"
          for s in manifest["activatedShapes"]]
    sfields = ak["static"]["fields"]
    L += ["", "### Static abilities (`\"kind\": \"static\"`)", "",
          "`affected`: a static affected word. `duration`: " + ", ".join(f"`{d}`" for d in sfields["duration"]["implemented"]) + ".",
          ""]
    for n in sfields["static"]["implemented"]:
        rule = V["staticNodes"][n]
        need = ", ".join(f"`{f}`" for f in rule["required"]) or "nothing else"
        # staticNodes.<node>.hostAffected (0.3.5, written only when true): the node accepts a host
        # (`relation`) `affected`, i.e. the words whose object carries `relation`. Any other node: Unimplemented.
        host = sorted(w for w, o in sh["staticAffected"].items() if "relation" in o) if rule.get("hostAffected") else []
        L.append(f"- `{n}`: needs {need}" + (" (at least one of " + ", ".join(f"`{f}`" for f in rule["allowed"]) + ")"
                                              if rule["anyOf"] else "")
                 + ("; `affected` may also be " + ", ".join(f"`{w}`" for w in host) if host else ""))
    L += ["", END]
    return "\n".join(L)


def splice(doc: str, section: str) -> str:
    a, b = doc.index(BEGIN), doc.index(END) + len(END)
    return doc[:a] + section + doc[b:]


if __name__ == "__main__":
    mpath = Path(sys.argv[1])
    section = generate(json.loads(mpath.read_text(encoding="utf-8")), mpath.name)
    if "--write" in sys.argv:
        DOC.write_text(splice(DOC.read_text(encoding="utf-8"), section), encoding="utf-8")
    else:
        print(section)
