"""Manifest oracle, one part. One ability: its kind, its body and its modes."""

from __future__ import annotations

import copy

from .version import dsl_at_least
from .oracle_json import _MISSING, _flag, _get, _has, _is_int32, _kind, _prop, _str


class AbilityRules:
    """One ability: its kind, its body and its modes. A part of `ManifestOracle` (`oracle_v06.py`), never used alone."""

    # ------------------------------------------------------------ abilities
    def _ability(self, a, depth: int) -> None:
        if _kind(a) != "Object":
            self._bad("Structure")
            return
        kind = _str(a, "kind")
        if kind is None:
            self._bad("Structure")
            return
        spec = _prop(_get(self.V, "abilityKinds"), kind)
        if spec is _MISSING or not self._in_version(spec):  # 0.3.21: a kind's `since`
            self._bad("Vocabulary")
            return
        if not _flag(spec, "supported"):
            self._bad("Unimplemented")
            return
        if kind == "replacement":
            self._replacement(a)
        if _flag(spec, "passthrough"):
            self._replacement_fields(a)
            self._prevention(a)
            self._entry_rules(a)     # 0.3.38 (C# EntryRules)
            return
        self._body(a, kind)
        if depth == 0 and self._written_out_equip(a):   # E9a (depth 1: the keyword's own expansion)
            self._bad("Unimplemented")
        if kind == "activated":
            self._zr_activated(a)   # 0.3.49 (manifest v06.zoneReturns)
        self._exile_self_cost(a)
        if kind == "triggered":
            self._delayed(a)
        tl = _prop(self.V, "triggerLimit")   # E9a (603.2d)
        if kind == "triggered" and _prop(a, "limit") is not _MISSING and tl is not _MISSING and self._in_version(tl):
            tr = _prop(a, "trigger")
            ts = _prop(tr, "source")
            also = _prop(tl, "also")
            also_ok = depth == 0 and also is not _MISSING and self._in_version(also) and tr is not _MISSING \
                and _str(tr, "on") == _str(also, "event") and _prop(tr, "orOn") is _MISSING \
                and ts is not _MISSING and _str(ts, "of") == _str(also, "sourceOf")
            if ((depth > 0 and not _flag(tl, "granted")) or tr is _MISSING or _str(tr, "on") != _str(tl, "event")
                    or _prop(tr, "orOn") is not _MISSING or ts is _MISSING or _str(ts, "of") != _str(tl, "sourceOf")) \
                    and not also_ok:
                self._bad("Unimplemented")
        if kind == "keyword":
            self._protection_from(a)
        if kind == "keyword" and depth == 0:
            self._expand(a)

    def _exile_self_cost(self, a) -> None:
        """D109 (manifest v06.exileSelfCost): the cost "exile this" is not with these fields or effects."""
        xc, cs = self._on("exileSelfCost"), _prop(a, "costs")
        if xc is None or cs is _MISSING or _kind(cs) != "Array" or not any(
                _kind(c) == "Object" and _str(c, "cost") == _str(xc, "cost") for c in cs):
            return
        es = _prop(a, "effects")
        if any(_prop(a, f) is not _MISSING for f in _get(xc, "notWithFields")) or (
                es is not _MISSING and _kind(es) == "Array" and any(
                    _kind(e) == "Object" and _str(e, "node") is not None and _has(_get(xc, "notWithEffects"), _str(e, "node"))
                    for e in es)):
            self._bad("Unimplemented")

    def _protection_from(self, a) -> None:
        """Review f4da175 F2: a protection keyword (its own or granted by a static) names `from`, with exactly one of
        colors/quality."""
        if _str(a, "keyword") != "protection":
            return
        frm = _prop(a, "from")
        if frm is _MISSING:
            self._bad("Slot")
        elif _kind(frm) == "Object" and (_prop(frm, "colors") is not _MISSING) == (_prop(frm, "quality") is not _MISSING):
            self._bad("Parameter")

    def _body(self, obj, kind: str) -> None:
        spec = _get(_get(self.V, "abilityKinds"), kind)
        self._fields(obj, _get(spec, "fields"), kind, None, obj, "kind")
        self._constraints("ability", obj)
        if kind == "static":
            self._static_rules(obj)
        if kind == "costModifier":
            self._cost_modifier_rules(obj)
        # 0.3.22 (manifest `v06.costModifier.abilitySelfSince`): an activated ability's own cost modifier
        # follows the same rules.
        own = _prop(obj, "costModifier")
        if kind == "activated" and _kind(own) == "Object":
            spec = _prop(self.V, "costModifier")
            since = _prop(spec, "abilitySelfSince") if spec is not _MISSING else _MISSING
            if since is not _MISSING and dsl_at_least(self.dsl, str(since)):
                self._cost_modifier_rules(own)
        if kind == "keyword" and _kind(own) == "Object":   # D112 (manifest `v06.costModifier.keywordSelfSince`)
            spec = _prop(self.V, "costModifier")
            since = _prop(spec, "keywordSelfSince") if spec is not _MISSING else _MISSING
            if since is not _MISSING and dsl_at_least(self.dsl, str(since)):
                self._cost_modifier_rules(own)

    def _modes(self, c) -> bool:
        """Manifest `v06.modes`: a card with `modes` on its spell or one activated ability, or a spell with `gift`, is
        judged as one ordinary card for each mode. False: neither, or an older file."""
        mm = _prop(self.V, "modes")
        if mm is _MISSING or not self._in_version(mm) or _kind(c) != "Object":
            return False
        sp = _prop(c, "spell")
        is_spell = sp is not _MISSING and _kind(sp) == "Object"
        has_gift = is_spell and "gift" in sp
        hosts = [("spell", -1, sp)] if is_spell and "modes" in sp else []
        abs_ = _prop(c, "abilities")
        if abs_ is not _MISSING and _kind(abs_) == "Array":
            hosts += [(_str(a, "kind") or "", i, a) for i, a in enumerate(abs_) if _kind(a) == "Object" and "modes" in a]

        def conditions(v):
            if _kind(v) == "Array":
                return [x for e in v for x in conditions(e)]
            if _kind(v) != "Object":
                return []
            return [x for k, e in v.items() for x in ([e] if k == "condition" and isinstance(e, str) else conditions(e))]

        promised = is_spell and _str(mm, "giftCondition") in conditions(sp)
        if not hosts and not has_gift and not promised:
            return False
        if not has_gift and promised:
            self._bad("Constraint")
            return True
        if has_gift and _str(sp, "gift") is None:
            self._bad("Structure")
            return True
        if has_gift and not _has(_get(mm, "gifts"), _str(sp, "gift")):
            self._bad("Unimplemented")
            return True
        if len(hosts) > _get(mm, "perCard"):
            self._bad("Unimplemented")
            return True

        def fresh():
            o = copy.deepcopy(c)
            if is_spell:
                o["spell"].pop("gift", None)
            return o

        cards = []
        if not hosts:
            cards.append(fresh())
        else:
            kind, at, host = hosts[0]
            if not _has(_get(mm, "kinds"), kind):
                self._bad("Unimplemented" if kind == "triggered" else "Structure")
                return True

            def known(o, fields) -> bool:
                for f in o:
                    if _prop(_get(mm, "refused"), f) is not _MISSING:
                        self._bad("Unimplemented")
                        return False
                    if not _has(fields, f):
                        self._bad("Structure")
                        return False
                return True

            if (any(not _has(_get(mm, "besideSpellModes"), f) for f in host) if kind == "spell" else "effects" in host):
                self._bad("Structure")
                return True
            ms = host["modes"]
            if _kind(ms) != "Object":
                self._bad("Structure")
                return True
            if not known(ms, _get(mm, "fields")):
                return True
            listed = _prop(ms, "list")
            if listed is _MISSING or _kind(listed) != "Array" or len(listed) < 2:
                self._bad("Structure")
                return True

            def n(o, f):
                v = _prop(o, f)
                return v if v is not _MISSING and _is_int32(v) else 0

            least, most, count = n(ms, "least"), n(ms, "most"), len(listed)
            if least < 1 or most < least or most > count:
                self._bad("Parameter")
                return True
            mi = _prop(ms, "mostIf")
            higher = mi is not _MISSING
            if higher:
                if _kind(mi) != "Object" or any(f not in ("most", "if") for f in mi) or n(mi, "most") <= most \
                        or n(mi, "most") > count:
                    self._bad("Parameter")
                    return True
                cond = _prop(mi, "if")
                if cond is _MISSING or _kind(cond) != "Object" or len(cond) != 1 or _str(cond, "condition") is None \
                        or not _has(_get(mm, "mostIfConditions"), _str(cond, "condition")):
                    self._bad("Unimplemented")
                    return True
            if kind == "activated" and (least != 1 or most != _get(mm, "activatedLeastMost") or higher):
                self._bad("Unimplemented")
                return True
            for m in listed:
                if _kind(m) != "Object":
                    self._bad("Structure")
                    return True
                if not known(m, _get(mm, kind + "ModeFields")):
                    return True
                if "name" in m and not isinstance(m["name"], str):
                    self._bad("Structure")
                    return True
                o = fresh()
                h = o["spell"] if kind == "spell" else o["abilities"][at]
                del h["modes"]
                for f in ("targets", "effects"):
                    if f in m:
                        h[f] = copy.deepcopy(m[f])
                cards.append(o)
        found: list[str] = []
        for card in cards:
            from .oracle_v06 import ManifestOracle   # imported late: it is built from this part
            one = ManifestOracle(self.M)
            one.dsl, one.details, one.as_mode = self.dsl, self.details, True
            if not one._dfc(card):
                one._card(card)
            one._x_amounts(card)
            found += one.bad
        self.bad += found
        return True

    # ------------------------------------------------------------ E10: whole effect lists and event references
    def _ability_shape(self, v, kind, owner) -> bool:
        sh = _prop(self.V, "abilityShapes")
        return sh is not _MISSING and any(
            self._in_version(s) and _str(s, "kind") == kind
            and (kind != "spell" or _str(s, "targets") == (_str(owner, "targets") or "none"))
            and (self.as_mode or not _flag(s, "modeOnly")) and self._fits(_get(s, "effects"), v, v)
            for s in _get(sh, "shapes"))

    def _written_out_equip(self, a) -> bool:
        """E9a (manifest writtenOutEquip, 702.6a)."""
        w = _prop(self.V, "writtenOutEquip")
        if _str(a, "kind") != "activated" or w is _MISSING or not self._in_version(w):
            return False
        es = _prop(a, "effects")
        if _str(a, "timing") != _str(w, "timing") or _kind(es) != "Array" or len(es) != 1 \
                or _str(es[0], "node") != _str(w, "node"):
            return False
        to, ts = _prop(es[0], "to"), _get(w, "to")
        types = _prop(to, "types")
        return (_flag(_prop(es[0], "attachment"), _str(w, "attachment")) and to is not _MISSING
                and all(_str(to, k) == _str(ts, k) for k in ("mode", "of", "controller"))
                and _has(types, _str(ts, "type")) and len(types) == 1)

    def _spell_group(self, t, node) -> bool:
        """manifest spellGroups: a spell's node in `nodes` on a group (of, mode as given; only `fields`), from `since`."""
        g = _prop(self.V, "spellGroups")
        return (g is not _MISSING and self._in_version(g) and node is not None and _has(_get(g, "nodes"), node)
                and _kind(t) == "Object" and _str(t, "of") == _str(g, "of") and _str(t, "mode") == _str(g, "mode")
                and all(_has(_get(g, "fields"), x) for x in t))

    def _after_table_forbids(self, flag) -> bool:
        dr = _prop(self.V, "diceResults")
        return dr is not _MISSING and self._in_version(dr) and _has(_prop(dr, "afterTableForbids"), flag)
