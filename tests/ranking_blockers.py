"""Test helper: names what the wording recognisers of ``tools/perchance_batch.py`` cannot say about one card.

This was ``tools/unlock_ranking.py``. Its report was retired (ruling 563b1c0 item 4): it never called the
compiler, so it could disagree with ``output/v06/deck-report.md``; ``output/v06/blocker-triage.md`` is built from
that report and replaces it. ``blockers`` stays here only because it pins the ``perchance_batch`` recognisers
(``test_blockers_agree_with_the_batch_coverage``). No tool or committed output reads it.

Keys:
    type:<Word>          card type or supertype the manifest does not list
    subtype:<Word>       subtype the manifest does not list (or a combination it cannot split),
                         or one in v06.unimplementedSubtypes on an Enchantment (Aura, Saga, ...)
    type:multiple        a set of card types the oracle does not load (``type_set_refusal``: since 0.3.33,
                         any ``v06.cardTypeSets.combinable`` set loads; an ``alone`` type only by itself)
    layout:multi-face    a card with faces
    keyword:<name>       keyword (named by Scryfall's own ``keywords`` list) the manifest lacks
    trigger:<event>      trigger event not in ``triggerEvents``, or the template of a condition
                         no pattern recognises
    trigger:watcherSource / trigger:oneOrMore / trigger:watcher <field>
                         what a "whenever another <type> you control dies" line lacks in the manifest
    effect:<node>        effect node the ability kind does not list as implemented
    target:<kind>:<node>/<target>   target the manifest does not allow for that node and kind
    limit:<kind>:<N>     N effects in one ability of a kind that allows fewer
    cost:<kind>          cost kind the manifest does not list ("tap", "mana") or the template of one
    unparsed:<template>  a sentence no pattern recognises: card name -> ~, numbers -> N,
                         mana symbols -> {M}, lower-cased
"""

from __future__ import annotations

import re

import perchance_batch as pb  # the importing test puts tools/ on sys.path
from mtg_compiler.oracle_v06 import type_set_refusal
from mtg_compiler.roundtrip_v06 import Vocabulary

_NUMBER_WORDS = "two|three|four|five|six|seven|eight|nine|ten"


def template(text: str, name: str = "") -> str:
    """A sentence with the card name -> ~, numbers -> N and mana symbols -> {M}; lower-cased,
    no final period."""
    t = text.strip()
    for n in sorted({name, name.split(",")[0].strip()} - {""}, key=len, reverse=True):
        t = re.sub(re.escape(n), "~", t, flags=re.I)
    t = t.lower().rstrip(".").strip()
    t = re.sub(r"\{[0-9wubrgcxsp/]+\}", "{M}", t)
    t = re.sub(rf"\b(?:\d+|{_NUMBER_WORDS})\b", "N", t)
    return t


# ------------------------------------------------------------------ types

def _type_blockers(type_line: str, manifest: dict) -> set[str]:
    if " // " in type_line:
        return {"layout:multi-face"}
    out: set[str] = set()
    left, dash, right = type_line.partition(" — ")
    known = set(manifest["cardTypes"]) | set(manifest["supertypes"])
    words = left.split()
    out |= {f"type:{w}" for w in words if w not in known}
    if not any(w in manifest["cardTypes"] for w in words) and not out:
        out.add("type:none")
    if not out and type_set_refusal([w for w in words if w in manifest["cardTypes"]], manifest["v06"]):
        out.add("type:multiple")          # the oracle's type-set rule
    if dash:
        for a, b in manifest["v06"].get("subtypeNormalize", {}).items():
            right = right.replace(a, b)
        subs = set(manifest["v06"]["subtypes"])
        sub = right.split()
        if not _splits(sub, subs):
            parts = {w for s in subs for w in s.split()}
            unknown = [w for w in sub if w not in parts]
            out |= {f"subtype:{w}" for w in unknown} or {f"subtype:{' '.join(sub)}"}
        elif "Enchantment" in words:      # 0.3.6: listed subtypes the engine cannot load on an Enchantment
            unimpl = set(manifest["v06"].get("unimplementedSubtypes", manifest.get("unimplementedSubtypes", [])))
            out |= {f"subtype:{w}" for w in sub if w in unimpl}
    return out


def _splits(sub: list[str], known: set[str]) -> bool:
    reach = [True] + [False] * len(sub)
    for i in range(1, len(sub) + 1):
        reach[i] = any(reach[j] and " ".join(sub[j:i]) in known for j in range(max(0, i - 4), i))
    return bool(sub) and reach[-1]


# ------------------------------------------------------------------ effects

def _effect_blockers(sentences: list[str], kind: str, manifest: dict, name: str) -> set[str]:
    v06 = manifest["v06"]
    ak = v06["abilityKinds"][kind]
    allowed = {
        "spell": {(t["node"], t["target"]) for t in manifest["spellTriples"]},
        "triggered": {(n, t) for n, ts in v06["triggerShapes"].items() for t in ts},
        "activated": {(n, t) for n, ts in v06["activatedTargets"].items() for t in ts},
    }[kind]
    out: set[str] = set()
    effs = []
    for s in sentences:
        e = pb._effect(s.strip().rstrip(".").lower(), manifest)
        if e is None:
            out.add("unparsed:" + template(s, name))
            continue
        effs.append(e)
        node, target = e
        if node not in ak["effectsImplemented"]:
            out.add(f"effect:{node}")
        elif (node, target) not in allowed:
            out.add(f"target:{kind}:{node}/{target}")
    if not out and effs:
        if len(effs) > pb._max_effects(ak):
            out.add(f"limit:{kind}:{len(effs)}")
        if kind == "activated" and sum(t.startswith("target") for _, t in effs) > ak.get("maxTargetedEffects", len(effs)):
            out.add("limit:activated:targeted")
    return out


def _sentences(rest: str) -> list[str]:
    return [s for s in re.split(r"\.\s+", rest.strip().rstrip(".")) if s.strip()]


def _keyword_blockers(line: str, vocab: Vocabulary, keywords: set[str],
                      abilities: frozenset[str] = frozenset()) -> set[str] | None:
    """Keys for a line made only of keywords (named by the card's own Scryfall keyword list),
    or None when the line is not such a line. ``abilities``: keywords the manifest implements as
    the keyword *ability* (`v06.abilityKinds.keyword.fields.keyword.implemented`, e.g. equip). Such
    a keyword is not missing; a line of it that the recogniser did not cover (a form it has no
    shape for) is reported as an unparsed sentence, not as `keyword:<name>`."""
    parts = [p.strip().lower() for p in line.rstrip(".").split(",") if p.strip()]
    if not parts or any("—" in p or ":" in p or len(p.split()) > 5 for p in parts):
        return None
    mine = {k.replace("cant_", "can't ").replace("_", " ") for k in vocab.keywords}
    out: set[str] = set()
    for p in parts:
        if any(p == w or p.startswith(w + " ") for w in mine):
            continue
        k = next((k for k in sorted(keywords, key=len, reverse=True) if p == k or p.startswith(k + " ")), None)
        if k is None or k in abilities:
            return None
        out.add(f"keyword:{k}")
    return out


def blockers(text: str, name: str, type_line: str, manifest: dict, keywords=()) -> frozenset[str]:
    """Every blocker of one card; empty when the manifest expresses the whole card. ``keywords``:
    the card's own keyword names (Scryfall ``keywords``), used only to name keyword blockers."""
    vocab = Vocabulary(manifest)
    kws = {k.lower() for k in keywords}
    spell = any(t in type_line.lower() for t in ("instant", "sorcery"))
    out = set(_type_blockers(type_line, manifest))
    if "layout:multi-face" in out:
        return frozenset(out)
    kinds = manifest["v06"]["abilityKinds"]
    kw_abilities = frozenset(kinds.get("keyword", {}).get("fields", {}).get("keyword", {}).get("implemented", []))
    spell_sentences: list[str] = []
    for line in pb._lines(text, name, manifest, vocab, type_line):
        if pb._line_kind(line, spell, manifest, vocab):
            continue
        low = line.strip().rstrip(".").lower()
        kb = _keyword_blockers(line, vocab, kws, kw_abilities)
        if kb is not None:
            out |= kb
            continue
        w = pb._watcher(low, manifest)
        if w:            # engine 0.3.7 (E1): name what the manifest lacks for the watcher selector, then the effects
            out |= {f"trigger:{k}" for k in pb.watcher_ok(w, manifest)}
            out |= _effect_blockers(_sentences(w["rest"]), "triggered", manifest, name)
            continue
        st_ = pb.self_trigger(low)       # engine 0.3.8 (E2): "~ enters or attacks" is two abilities, "~ deals combat damage"
        if st_:
            out |= {f"trigger:{k}" for k in pb.trigger_missing(st_["conds"], manifest)}
            out |= _effect_blockers(_sentences(st_["rest"]), "triggered", manifest, name)
            continue
        m = pb._UPKEEP.fullmatch(low)
        if m:
            event = pb._EVENT.get(m.group(1), "endStep")
            if event not in manifest["triggerEvents"]:
                out.add(f"trigger:{event}")
            out |= _effect_blockers(_sentences(m.group(2)), "triggered", manifest, name)
            continue
        t = re.fullmatch(r"(when|whenever|at the beginning of) ([^,]+), (.+)", low)
        if t:
            out.add("trigger:" + template(f"{t.group(1)} {t.group(2)}", name))
            out |= _effect_blockers(_sentences(t.group(3)), "triggered", manifest, name)
            continue
        if ":" in low:
            cost, eff = low.split(":", 1)
            ak = kinds["activated"]
            implemented = set(ak["costsImplemented"])
            for c in (c.strip() for c in cost.split(",")):
                if pb.cost_ok(c, ak, manifest):
                    continue
                if c == "{t}":
                    if "tap" not in implemented:
                        out.add("cost:tap")
                elif re.fullmatch(r"(?:\{[0-9wubrgcx]\})+", c):
                    if "mana" not in implemented:
                        out.add("cost:mana")
                else:
                    out.add("cost:" + template(c, name))
            out |= _effect_blockers(_sentences(eff), "activated", manifest, name)
            continue
        if spell:
            spell_sentences += _sentences(low)
        else:
            out.add("unparsed:" + template(line, name))
    if spell_sentences:
        if pb._spell_ok(spell_sentences, manifest):
            pass
        else:
            out |= _effect_blockers(spell_sentences, "spell", manifest, name) or {"unparsed:" + template(" ".join(spell_sentences), name)}
    return frozenset(out)
