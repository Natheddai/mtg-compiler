"""A chosen target in a triggered ability: "attach target <Equipment> you control [with mana value N or M] to ~"
(ruling COMPILER-2026-12-03-1b350c1 item 3; engine 0.3.28, DSL v0.21).

Engine 0.3.28 lets a triggered ability choose a target with no shorthand word (`v06.triggerTarget`): a selector with `of`
permanent, `mode` target and `controller` you, and only the fields the manifest lists, in the slot named by
`triggerTarget.implements` (for `attach`: `attachment`). The triggered `attach` is `{"node":"attach","attachment":<target>,
"to":"self"}` (`to` is a word of `v06.triggerShapes.attach`, spelled out by `_expand_targets` like every target word).

  attach target <noun> you control [with mana value N | N or M | N or less | N or greater] to ~
      -> {"node":"attach", "attachment": {"of":"permanent","mode":"target","controller":"you", <noun fields>, ["stats"]},
          "to": "self"}
  "N or M" is the range [N, M] only for adjacent numbers ("2 or 3"); "2 or 4" has no `stats` form and is refused by name.

"it" is read as the card only after a self trigger (the caller passes `it_ok`). Refused by name, never emitted with a part
dropped: `trigger_attach` (the manifest has no triggered `attach` at this DSL, or no `self` word for it),
`trigger_attach_target` (a selector field the manifest's `triggerTarget.fields` does not list, or a missing "you control"),
`trigger_attach_stats` (a mana value the `stats` form cannot say). "attach ~ to it" (living weapon's form) stays unread.
Since engine 0.3.35 the other direction, the Equipment itself attached to a chosen target, is `build_attach_self` (P064).
"""

from __future__ import annotations

import re

from . import cost_modifiers
from .search import Refused
from .version import dsl_at_least

_ATTACH = re.compile(
    r"attach target (?P<np>.+?)(?: with mana value (?P<n>\d+)(?: or (?P<m>\d+|less|greater))?)? to (?P<to>~|it)\Z", re.I)


def _stat_ops(manifest: dict) -> list[str]:
    return manifest["v06"]["selector"]["fields"]["stats"].get("sub", {}).get("op", [])


def build_attach(body: str, manifest: dict, dsl: str, *, it_ok: bool) -> dict | Refused | None:
    """One "attach target ... to ~" clause of a triggered ability -> the effect, a `Refused`, or None (not this clause)."""
    m = _ATTACH.fullmatch(body.strip())
    if not m or (m.group("to").lower() == "it" and not it_ok):
        return None
    parsed = cost_modifiers.parse_permanents(m.group("np"), manifest, plural=False)
    if parsed is None or not parsed[1] or parsed[0].get("controller") != "you":
        return None                                          # a word is unread, or the clause does not say "you control"
    v06 = manifest["v06"]
    tt, tr = v06.get("triggerTarget"), v06["abilityKinds"]["triggered"]
    since = tr.get("effectsImplementedSince", {}).get("attach")
    if (not tt or "attach" not in tr.get("effectsImplemented", []) or "triggered" not in tt.get("kinds", [])
            or tt.get("implements", {}).get("attach") != "attachment" or "self" not in v06.get("triggerShapes", {}).get("attach", [])
            or not dsl_at_least(dsl, tt.get("since", "0.0")) or (since is not None and not dsl_at_least(dsl, since))):
        return Refused("trigger_attach", "the pinned manifest has no triggered `attach` with a chosen attachment at this DSL")
    sel = {**parsed[0], "mode": tt["mode"]}
    if sel.get("of") != tt["of"] or sel.get("controller") != tt["controller"]:
        return Refused("trigger_attach_target", "the target is not of the shape `v06.triggerTarget` allows")
    if m.group("n") is not None:
        n, tail = int(m.group("n")), (m.group("m") or "").lower()
        if tail == "":
            stats = [("=", n)]
        elif tail == "less":
            stats = [("<=", n)]
        elif tail == "greater":
            stats = [(">=", n)]
        elif abs(int(tail) - n) == 1:
            stats = [(">=", min(n, int(tail))), ("<=", max(n, int(tail)))]
        else:
            return Refused("trigger_attach_stats", f"\"mana value {n} or {tail}\" is not a range: `stats` has no \"either of two\" form")
        if any(op not in _stat_ops(manifest) for op, _ in stats):
            return Refused("trigger_attach_stats", "the pinned manifest's `stats` has no such comparison")
        sel["stats"] = [{"stat": "manaValue", "op": op, "value": v} for op, v in stats]
    stray = sorted(set(sel) - set(tt["fields"]))
    if stray:
        return Refused("trigger_attach_target", f"selector field(s) {stray} are not in `v06.triggerTarget.fields`")
    return {"node": "attach", "attachment": sel, "to": "self"}


# ------------------------------------------------------------------------------------------------- the Equipment itself
# Engine 0.3.35 (ruling COMPILER-2026-12-10-26360b0-repin-0.3.35 item 4): `v06.triggerTarget.implementsAlso.attach` makes
# the triggered `attach` implemented the other way round too: `attachment` `{"self": true}` and `to` a chosen target of
# `triggerTarget`'s shape. Two triggers read it (P064):
#   When ~|this Equipment enters [the battlefield], attach it|~|this Equipment to target <noun> you control.
#       -> trigger {on: entersBattlefield, scope: self}
#   Whenever equipped creature dies, attach ~|this Equipment to target <noun> you control.
#       -> trigger {on: dies, source: {of: permanent, relation: host}}   ("it" there would be the creature: unread)
# Refused by name: `trigger_attach_self` (the manifest has no triggered `attach`, or no `implementsAlso` row with that
# slot and `with`), `trigger_attach_target` (as above).
ATTACH_SELF_REGEX = (r"^(?:When (?P<etb>~|this Equipment) enters(?: the battlefield)?|Whenever (?P<dies>equipped creature) dies),"
                     r" attach (?P<what>it|~|this Equipment) to target (?P<np>[^.]+?)\.?$")

_SELF_WITH = {"attachment": {"self": True}}


def build_attach_self(m: re.Match, manifest: dict, dsl: str) -> dict | Refused | None:
    """P064: a triggered ability that attaches its own Equipment to a chosen creature."""
    if m.group("dies") and m.group("what").lower() == "it":
        return None
    parsed = cost_modifiers.parse_permanents(m.group("np"), manifest, plural=False)
    if parsed is None or not parsed[1] or parsed[0].get("controller") != "you":
        return None
    v06 = manifest["v06"]
    tt, tr = v06.get("triggerTarget"), v06["abilityKinds"]["triggered"]
    since = tr.get("effectsImplementedSince", {}).get("attach")
    also = (tt or {}).get("implementsAlso", {}).get("attach")
    if (not tt or not also or also.get("slot") != "to" or also.get("with") != _SELF_WITH
            or "attach" not in tr.get("effectsImplemented", []) or "triggered" not in tt.get("kinds", [])
            or not dsl_at_least(dsl, tt.get("since", "0.0")) or (since is not None and not dsl_at_least(dsl, since))):
        return Refused("trigger_attach_self", "the pinned manifest has no triggered `attach` of the Equipment itself to a chosen"
                                              " target (`v06.triggerTarget.implementsAlso`)")
    sel = {**parsed[0], "mode": tt["mode"]}
    if sel.get("of") != tt["of"] or sel.get("controller") != tt["controller"]:
        return Refused("trigger_attach_target", "the target is not of the shape `v06.triggerTarget` allows")
    stray = sorted(set(sel) - set(tt["fields"]))
    if stray:
        return Refused("trigger_attach_target", f"selector field(s) {stray} are not in `v06.triggerTarget.fields`")
    trigger = ({"on": "entersBattlefield", "scope": "self"} if m.group("etb")
               else {"on": "dies", "source": {"of": "permanent", "relation": "host"}})
    return {"kind": "triggered", "trigger": trigger,
            "effects": [{"node": "attach", "attachment": {"self": True}, "to": sel}]}
