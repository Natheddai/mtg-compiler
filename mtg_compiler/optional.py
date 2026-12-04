"""Ability words, "you may" and "If you do" (ruling COMPILER-2026-12-03-1b350c1 items 2 and 4; engine 0.3.29, DSL v0.22).

Three small readers, used by `patterns.parse_sentences` / `patterns.parse_text`; none is a pattern of its own, so the
sentence underneath is always read by the patterns that already exist (C8) and the manifest decides what is emitted (C3).

  ability word:  "Enrage — Whenever ~ is dealt damage, ..."  -> the rest of the line. An ability word has no rules
                 meaning (CR 207.2c), so it is dropped, but only in front of a trigger (When / Whenever / At) and only
                 when the rest is then read in full by a pattern: a label in front of a sentence nothing reads leaves
                 the original sentence as it was (residue). Not in front of an activated ability: "Boast — {1}{W}: ..."
                 carries "activate only if this creature attacked this turn and only once each turn" in reminder text
                 the normaliser has removed, so the stripped ability would lose it.
  "you may":     "<trigger>, you may <effect>" and "<cost>: you may <effect>" -> the same sentence without "you may",
                 and `"optional": true` on its one effect (603.5), only in the ability kinds `v06.optionalEffects.kinds`
                 lists for `optional` and only where the effect node has the slot. A spell ("You may draw a card.") is
                 refused by name (`optional_effect`): the manifest implements `optional` in no spell.
  "If you do":   the sentence after "{cost}: You may <A>." -> `"ifYouDid": true` on every effect of that sentence, which
                 is read as the same activated ability with the same cost (so every activated builder reads it), and its
                 effects join the host ability. Only in the kinds `optionalEffects.kinds.ifYouDid` lists (activated, not
                 triggered, until the engine's O-31), and only after an `optional` effect (the constraint
                 `ifYouDidNeedsEarlierOptional` holds by construction). "If you don't" is not read.

  "you may have": "<trigger>, you may have ~ deal N damage to itself" -> "<trigger>, ~ deals N damage to itself" with
                 `optional` (ruling ee377f7 item 4); the only "have <X> <verb>" form read.

"you may" anywhere else (a spell clause, "you may cast ...", "you may pay {1}. When you do ...", any other "you may have
X do Y") is not stripped: the sentence stays unread unless a pattern reads the original wording.
"""

from __future__ import annotations

import re

from .search import Refused
from .version import dsl_at_least

# "Enrage — ", "Unearthly Power — ": one to three words, a capital first letter. Not a modal head ("Choose one — ") and
# not a saga chapter ("II — ").
ABILITY_WORD = re.compile(r"^(?!Choose\b)(?![IVX]+\b)(?P<word>[A-Z][A-Za-z'-]*(?: [A-Za-z][A-Za-z'-]*){0,2}) — (?P<rest>\S.*)\Z", re.S)
# "<trigger>, you may <rest>" (the first ", you may" outside quotes) and "<costs>: you may <rest>".
_TRIGGER_MAY = re.compile(r'^(?P<head>(?:When|Whenever|At) [^"]*?), you may (?P<rest>.+)\Z', re.I | re.S)
_ACTIVATED_MAY = re.compile(r'^(?P<head>[^":]+): you may (?P<rest>.+)\Z', re.I | re.S)
# Only a label in front of a trigger is dropped. A label in front of an activated ability can carry rules that live only in
# the reminder text the normaliser has already removed ("Boast — {1}{W}: ..." is "activate only if this creature attacked
# this turn and only once each turn"), so dropping it would emit an ability with its restriction missing (C4).
_TRIGGER_START = re.compile(r"(?:When|Whenever|At) ")
IF_YOU_DO = re.compile(r"^If you do, (?P<rest>.+)\Z", re.I | re.S)
# "you may have ~ deal N damage to itself" (ruling ee377f7 item 4, Vrondiss): the one "have <X> <verb>" form read, and
# only in a trigger, behind "you may". It reads as "~ deals N damage to itself", a triggered `damage` on `self` (DSL 0.23).
# Every other "you may have X do Y" is left as it is (residue).
_HAVE_SELF_DAMAGE = re.compile(r"^have ~ deal (?P<n>\d+|one|two|three|four|five|six|seven|eight|nine|ten) damage to itself"
                               r"(?P<end>\.?)\Z", re.I)


def strip(sentence: str) -> list[tuple[str, bool]]:
    """-> the readings of the sentence without a leading ability word and without "you may", each with whether "you may"
    was dropped, in the order they are tried: "<head>, <Verb> ..." and then "<head>, you <verb> ..." (the patterns of
    some triggers are written with the subject, "you gain 1 life"). Empty when there is nothing to drop."""
    s = sentence.strip()
    m = ABILITY_WORD.match(s)
    word = m is not None and _TRIGGER_START.match(m.group("rest")) is not None
    if word:
        s = m.group("rest").strip()
    for rx, sep in ((_TRIGGER_MAY, ", "), (_ACTIVATED_MAY, ": ")):
        m = rx.match(s)
        if m:
            rest = m.group("rest").strip()
            head = m.group("head")
            if sep == ": ":
                return [(f"{head}: {rest[0].upper() + rest[1:]}", True)]
            have = _HAVE_SELF_DAMAGE.match(rest)
            if have:
                return [(f"{head}, ~ deals {have.group('n')} damage to itself{have.group('end')}", True)]
            return [(f"{head}, {rest}", True), (f"{head}, you {rest}", True)]
    return [(s, False)] if word else []


def _gate(manifest: dict, kind: str, flag: str, dsl: str) -> Refused | None:
    spec = manifest["v06"].get("optionalEffects")
    if not spec:
        return Refused("optional_effect", "the pinned manifest declares no v06.optionalEffects")
    if kind not in spec.get("kinds", {}).get(flag, []) or not dsl_at_least(dsl, spec.get("since", "0.0")):
        return Refused("optional_effect", f"`{flag}` is not implemented for a {kind} ability in the pinned manifest at DSL {dsl}")
    return None


def _slot_ok(manifest: dict, node: str, flag: str) -> bool:
    return flag in manifest["v06"]["effects"].get(node, {}).get("slots", {})


def make_optional(fragment: dict, manifest: dict, dsl: str) -> dict | Refused:
    """The fragment of the sentence read WITHOUT "you may" -> the same with `optional` on its one effect, or the refusal."""
    ability = fragment.get("ability")
    if ability is None or "effects" not in ability:
        return Refused("optional_effect", "`optional` is read only on the effect of a triggered or activated ability, not a spell")
    if len(ability["effects"]) != 1:
        return Refused("optional_effect", "\"you may\" over more than one effect is not read")
    refusal = _gate(manifest, ability.get("kind", ""), "optional", dsl)
    if refusal is not None:
        return refusal
    if not _slot_ok(manifest, ability["effects"][0].get("node", ""), "optional"):
        return Refused("optional_effect", f"the effect `{ability['effects'][0].get('node')}` has no `optional` slot in the pinned manifest")
    effect = dict(ability["effects"][0], optional=True)
    return {**fragment, "ability": {**ability, "effects": [effect]}}


def if_you_do_effects(effects: list[dict], host: dict, manifest: dict, dsl: str) -> list[dict] | Refused:
    """The effects of an "If you do, ..." sentence, read as an activated ability of the host's own cost -> those effects
    with `ifYouDid`, or the refusal. `host` is the host ability (activated, one effect, which is `optional`)."""
    if host.get("kind") != "activated" or len(host.get("effects", [])) != 1 or not host["effects"][0].get("optional"):
        return Refused("optional_effect", "\"If you do\" follows only an activated ability whose one effect is \"you may\"")
    refusal = _gate(manifest, "activated", "ifYouDid", dsl)
    if refusal is not None:
        return Refused("optional_effect", refusal.reason.replace("`optional`", "`ifYouDid`"))
    out = []
    for e in effects:
        if not _slot_ok(manifest, e.get("node", ""), "ifYouDid"):
            return Refused("optional_effect", f"the effect `{e.get('node')}` has no `ifYouDid` slot in the pinned manifest")
        out.append(dict(e, ifYouDid=True))
    return out
