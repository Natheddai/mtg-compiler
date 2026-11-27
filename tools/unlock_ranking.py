"""HEURISTIC, for picking what to build next -- not ground truth (R-5, ruling 2026-11-27-574f06c,
item 5). Which missing engine concepts block the most cards of the user's decks.

    python tools/unlock_ranking.py        # -> output/v06/unlock-ranking.md

This tool never calls the compiler: it matches oracle wording against the pinned manifest's own
vocabulary (``perchance_batch``'s template matching), so its "covered" count can disagree with what
the compiler actually does, in either direction. For the real deck numbers -- each card compiled
through the v0.6 path and judged by the compiler's own ``ManifestOracle`` plus the engine's own
vendored checker -- see ``tools/deck_report.py`` / ``output/v06/deck-report.md``. Use this tool only
to decide which missing concept to build next; don't spend effort teaching it new shapes.

For every non-basic card of the decks the tool derives its *blockers*: machine keys for
everything in the card that the pinned manifest (``capabilities-<engine>.json``, C3) cannot
express. A card with no blockers is fully covered, by the same rules as
``tools/perchance_batch.py`` (``test_blockers_agree_with_the_batch_coverage`` pins that).

Keys:
    type:<Word>          card type or supertype the manifest does not list
    subtype:<Word>       subtype the manifest does not list (or a combination it cannot split),
                         or one in v06.unimplementedSubtypes on an Enchantment (Aura, Saga, ...)
    type:multiple        more than one card type (the oracle allows exactly one)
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

The greedy curve repeatedly adds the blocker that fully unlocks the most still-blocked cards
(ties: more cards still needing it, then the key), so a step can unlock 0 cards when it only
brings the next one closer. Offline (C1).
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import perchance_batch as pb  # noqa: E402
from mtg_compiler.corpus import is_basic  # noqa: E402
from mtg_compiler.decks import load_decks  # noqa: E402
from mtg_compiler.roundtrip_v06 import Vocabulary  # noqa: E402
from mtg_compiler.version import ENGINE_VERSION  # noqa: E402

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
    if not out and len({w for w in words if w in manifest["cardTypes"]}) > 1:
        out.add("type:multiple")          # the oracle: a card's type set must have exactly one member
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


# ------------------------------------------------------------------ the curve

def greedy(cards: dict[str, frozenset], steps: int = 30) -> list[dict]:
    """``cards``: card -> blockers (only blocked cards). Each step adds the blocker that fully
    unlocks the most remaining cards; returns {blocker, unlocked: [cards], cumulative}."""
    remaining = {n: set(b) for n, b in cards.items() if b}
    chosen: set[str] = set()
    out: list[dict] = []
    total = 0
    for _ in range(steps):
        if not remaining:
            break
        counts: dict[str, int] = {}
        for b in remaining.values():
            for k in b:
                counts[k] = counts.get(k, 0) + 1

        def gain(k):
            return sum(1 for b in remaining.values() if b - chosen <= {k})

        best = min(counts, key=lambda k: (-gain(k), -counts[k], k))
        chosen.add(best)
        unlocked = sorted(n for n, b in remaining.items() if b <= chosen)
        for n in unlocked:
            del remaining[n]
        total += len(unlocked)
        out.append({"blocker": best, "unlocked": unlocked, "cumulative": total})
    return out


def raw_counts(cards: dict[str, frozenset]) -> list[tuple[str, list[str]]]:
    by: dict[str, list[str]] = {}
    for n, b in sorted(cards.items()):
        for k in b:
            by.setdefault(k, []).append(n)
    return sorted(by.items(), key=lambda kv: (-len(kv[1]), kv[0]))


def one_away(cards: dict[str, frozenset]) -> list[tuple[str, list[str]]]:
    """Cards with exactly one blocker, grouped by that blocker: [(blocker, sorted card names)], biggest group first,
    ties by blocker key. Covered cards and cards with two or more blockers are not listed."""
    by: dict[str, list[str]] = {}
    for n, b in cards.items():
        if len(b) == 1:
            by.setdefault(next(iter(b)), []).append(n)
    return sorted(((k, sorted(v)) for k, v in by.items()), key=lambda kv: (-len(kv[1]), kv[0]))


# ------------------------------------------------------------------ the decks

def deck_cards(decks_dir, oracle_paths, manifest: dict) -> tuple[dict[str, frozenset], dict[str, list[str]]]:
    """({card name: blockers} for every non-basic card, {deck slug: [card names]})."""
    by_name: dict[str, dict] = {}
    for p in oracle_paths:
        doc = json.loads(Path(p).read_text(encoding="utf-8"))
        for c in (doc.get("data", doc) if isinstance(doc, dict) else doc):
            by_name.setdefault(c.get("name", ""), c)
    cards: dict[str, frozenset] = {}
    decks: dict[str, list[str]] = {}
    for d in sorted(load_decks(decks_dir), key=lambda d: d.slug):
        names = sorted(n for n in d.names if not is_basic(n))
        decks[d.slug] = names
        for n in names:
            if n in cards:
                continue
            c = by_name.get(n)
            if c is None:
                cards[n] = frozenset({"oracle:missing"})
                continue
            faces = c.get("card_faces")
            text = c.get("oracle_text") if c.get("oracle_text") is not None else "\n".join(f.get("oracle_text", "") for f in faces or [])
            type_line = c.get("type_line") or " // ".join(f.get("type_line", "") for f in faces or [])
            if faces and " // " not in type_line:
                type_line += " // "
            cards[n] = blockers(text, n, type_line, manifest, c.get("keywords", []))
    return cards, decks


def render(cards, decks, manifest_name: str, top: int = 10, raw_top: int = 20) -> str:
    blocked = {n: b for n, b in cards.items() if b}
    curve = greedy(blocked, top)
    lines = [f"# Unlock ranking: which missing concepts block the most deck cards",
             "",
             "**Heuristic, for picking what to build next -- not ground truth (R-5).** This tool "
             "matches oracle wording against the manifest's vocabulary; it never calls the compiler, "
             "so its numbers can disagree with what the compiler actually does. For the real deck "
             "numbers (compiler + engine checker), see `output/v06/deck-report.md`.",
             "",
             f"Manifest `{manifest_name}` (engine {ENGINE_VERSION}). Generated by `tools/unlock_ranking.py`; "
             "do not edit. Basic lands are left out.",
             "",
             f"{len(cards) - len(blocked)} of {len(cards)} distinct cards are fully covered; {len(blocked)} are blocked.",
             "",
             "## Deck split (covered / total, basic lands excluded)",
             "",
             "| deck | covered | total |", "|---|---:|---:|"]
    for slug, names in decks.items():
        lines.append(f"| {slug} | {sum(not cards[n] for n in names)} | {len(names)} |")
    covered = sorted(n for n, b in cards.items() if not b)
    lines += ["", f"## Fully covered cards ({len(covered)})", "",
              ", ".join(covered) if covered else "none"]
    lines += ["", f"## Greedy unlock curve (top {top})", "",
              "Each step adds the blocker that fully unlocks the most still-blocked cards. A step that "
              "unlocks 0 only brings later cards closer.", "",
              "| rank | blocker | unlocked | cumulative | examples |", "|---:|---|---:|---:|---|"]
    for i, s in enumerate(curve, 1):
        lines.append(f"| {i} | `{s['blocker']}` | {len(s['unlocked'])} | {s['cumulative']} | "
                     f"{', '.join(s['unlocked'][:3])} |")
    left = len(blocked) - (curve[-1]["cumulative"] if curve else 0)
    lines += ["", f"After {len(curve)} steps {left} blocked cards are still blocked.", "",
              f"## Top {raw_top} blockers by raw count (cards needing each)", "",
              "| rank | blocker | cards | examples |", "|---:|---|---:|---|"]
    for i, (k, ns) in enumerate(raw_counts(blocked)[:raw_top], 1):
        lines.append(f"| {i} | `{k}` | {len(ns)} | {', '.join(ns[:3])} |")
    near = one_away(cards)
    lines += ["", f"## One blocker away ({sum(len(v) for _, v in near)} cards)", "",
              "Cards with exactly one blocker, grouped by it: fixing that one thing makes the card fully covered.", "",
              "| blocker | cards | names |", "|---|---:|---|"]
    for k, ns in near:
        lines.append(f"| `{k}` | {len(ns)} | {', '.join(ns)} |")
    return "\n".join(lines) + "\n"


def build_arg_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--decks", default="data/decks")
    ap.add_argument("--oracle", nargs="+", default=["data/oracle/corpus-oracle.json"])
    ap.add_argument("--capabilities", default=f"capabilities-{ENGINE_VERSION}.json")
    ap.add_argument("--top", type=int, default=10, help="steps of the greedy curve to show")
    ap.add_argument("--out", default="output/v06/unlock-ranking.md")
    return ap


def main(argv=None) -> int:
    args = build_arg_parser().parse_args(argv)
    manifest = json.loads(Path(args.capabilities).read_text(encoding="utf-8"))
    cards, decks = deck_cards(args.decks, args.oracle, manifest)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(render(cards, decks, Path(args.capabilities).name, args.top), encoding="utf-8")
    print(f"{len(cards)} cards, {sum(not b for b in cards.values())} covered -> {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
