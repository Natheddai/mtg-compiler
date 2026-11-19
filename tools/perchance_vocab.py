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


def generate(manifest: dict, manifest_name: str) -> str:
    V = manifest["v06"]
    ak = V["abilityKinds"]
    sh = {p: {w: json.loads(s) for w, s in ws.items()} for p, ws in V["selector"]["shorthands"].items()}
    L = [BEGIN, f"Generated from `{manifest_name}` by `tools/perchance_vocab.py`. Do not edit by hand.", ""]
    L += ["**Card types** (`types`, exactly one): " + ", ".join(f"`{t}`" for t in manifest["cardTypes"]) + ".",
          "**Supertypes**: " + ", ".join(f"`{t}`" for t in manifest["supertypes"]) + ".",
          "**Keywords** (`keywords`, lower case, `_` for spaces): " + ", ".join(f"`{k}`" for k in manifest["keywords"]) + ".",
          "**Subtypes**: the creature/land types from the card's type line, spelled as printed.", ""]
    L += ["### Target words", "", "Copy the object exactly where a slot says *target word*.", ""]
    for pos, title in (("target", "Effect `target`"), ("triggerSource", "Trigger `source`"),
                       ("staticAffected", "Static `affected`")):
        L += [f"{title}:", ""]
        L += [f"- `{w}`: `{json.dumps(s, sort_keys=True, separators=(', ', ': '))}`" for w, s in sorted(sh[pos].items())]
        L.append("")
    nodes = sorted(set(ak["spell"]["effectsImplemented"]) | set(ak["triggered"]["effectsImplemented"])
                   | set(ak["activated"]["effectsImplemented"]))
    L += ["### Effect nodes and their slots", ""]
    L += [f"- `{n}`: {_slots(V, n)}" for n in nodes]
    L += ["", "### Instants and sorceries (`spell`)", "",
          f"Exactly {ak['spell']['implementedEffects']} effect. Allowed (node, target word, `spell.targets`):", ""]
    L += [f"- `{t['node']}` + `{t['target']}` + `\"targets\": \"{t['targets']}\"`"
          for t in sorted(manifest["spellTriples"], key=lambda t: (t["node"], t["target"], t["targets"]))]
    trig = ak["triggered"]["fields"]["trigger"]["fields"]["on"]["values"]
    L += ["", "### Triggered abilities (`\"kind\": \"triggered\"`)", "",
          f"`trigger.on`: " + ", ".join(f"`{x}`" for x in trig) + ". `trigger.source`: a trigger source word.",
          f"Exactly {ak['triggered']['implementedEffects']} effect. Allowed (node, target word):", ""]
    L += [f"- `{n}`: " + ", ".join(f"`{w}`" for w in ws) for n, ws in sorted(V["triggerShapes"].items())]
    L += ["", "### Activated abilities (`\"kind\": \"activated\"`)", "",
          "Costs (`costs`, 1 to " + str(ak["activated"].get("implementedCostsMax", 1)) + ", each kind once): "
          + ", ".join(f"`{c}`" for c in ak["activated"]["costsImplemented"]) + ".",
          f"Exactly {ak['activated']['implementedEffects']} effect. Allowed (node, target word):", ""]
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
        L.append(f"- `{n}`: needs {need}" + (" (at least one of " + ", ".join(f"`{f}`" for f in rule["allowed"]) + ")"
                                              if rule["anyOf"] else ""))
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
