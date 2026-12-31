"""Manifest oracle, one part. Amounts, X and conditions."""

from __future__ import annotations

import re

from .oracle_json import _MISSING, _flag, _get, _has, _is_int32, _kind, _prop, _str


class AmountRules:
    """Amounts, X and conditions. A part of `ManifestOracle` (`oracle_v06.py`), never used alone."""

    def _condition_shape(self, cn, v) -> bool:
        """D119 (manifest v06.conditionShapes): the listed members exactly and at most one of `oneOf` (different
        card types), or an `of` that is refused."""
        spec = _prop(_prop(self.V, "conditionShapes"), cn)
        sel = _prop(v, "selector")
        if spec is _MISSING or sel is _MISSING or _kind(sel) != "Object":
            return True
        not_of = _prop(spec, "notOf")
        if not_of is not _MISSING:
            of = _str(sel, "of")
            return of is None or not _has(not_of, of)
        fixed, one_of = _get(spec, "selector"), _get(spec, "oneOf")
        lists = [sel[f] for f in sel if _has(one_of, f)]
        return (all(_str(sel, k) == x for k, x in fixed.items())
                and all(f in fixed or _has(one_of, f) for f in sel)
                and len(lists) <= 1
                and all(_kind(x) == "Array" and x and all(isinstance(s, str) for s in x) and len(set(x)) == len(x)
                        and all(_has(_get(self.M, "cardTypes"), s) for s in x) for x in lists))

    def _counted_amount_rules(self, amount, spec, of_card: bool = False) -> None:
        """0.3.22 (C# CostModifierRules, manifest `countFields`, `countOf`): a counted amount is {mana, per} or
        {totalManaValue} (else Parameter); its selector's `of` must be `countOf` and its fields among
        `countFields` (any other known selector field is Unimplemented)."""
        count_fields = _prop(spec, "countFields")
        if _kind(amount) != "Object" or count_fields is _MISSING:
            return
        per, total = _prop(amount, "per"), _prop(amount, "totalManaValue")
        if total is not _MISSING and (per is not _MISSING or _prop(amount, "mana") is not _MISSING):
            self._bad("Parameter")
        known = _get(_get(self.V, "selector"), "fields")
        gc = _prop(spec, "graveyardCount")
        for sel, is_per in ((per, True), (total, False)):
            if _kind(sel) != "Object":
                continue
            if gc is not _MISSING and self._in_version(gc):   # E9a (manifest graveyardCount, historic)
                hs, opt = _get(spec, "historic"), _get(gc, "optional")
                if _str(sel, "of") == _str(gc, "of") and is_per and of_card and _str(sel, "zone") == _str(gc, "zone") \
                        and _str(sel, "controller") == _str(gc, "controller") \
                        and all(x in ("of", "zone", "controller") or _has(opt, x) for x in sel):
                    continue
                if _prop(sel, _str(hs, "field")) is not _MISSING and (is_per or not _flag(sel, "historic")):
                    self._bad("Unimplemented")
            if _str(sel, "of") != _str(spec, "countOf"):
                self._bad("Unimplemented")
            for name in sel:
                if not _has(count_fields, name) and name in known:
                    self._bad("Unimplemented")

    @staticmethod
    def _plain_x(v) -> bool:
        return isinstance(v, dict) and len(v) == 1 and v.get("kind") == "x"

    def _x_amounts(self, card) -> None:
        """D96 (manifest `xAmounts`, 107.3i-m): the amount kind x stands only in the spell of a card, or in an activated
        ability, whose own cost has {X}; what `ownCosts` names never shares it."""
        xa = _prop(self.V, "xAmounts")
        if xa is _MISSING or not self._in_version(xa):
            return
        sym = _str(xa, "symbol")

        def has_x(v, chosen) -> bool:
            if _kind(v) == "Array":
                return any(has_x(e, chosen) for e in v)
            if _kind(v) != "Object":
                return False
            if not chosen and _str(v, "kind") == _str(xa, "kind"):
                return True
            return any(has_x(x, chosen and not _has(_get(xa, "ownCosts"), k)) for k, x in v.items())

        cc = _prop(xa, "countersCost")     # D102: "remove X counters" chooses X too
        cc = cc if cc is not _MISSING and self._in_version(cc) else None

        def counters(k) -> bool:
            if cc is None or _str(k, "cost") != _str(cc, "cost"):
                return False
            n = _prop(k, _str(cc, "field"))
            return n is not _MISSING and self._plain_x(n)

        def pays(costs) -> bool:
            return costs is not _MISSING and _kind(costs) == "Array" \
                and any(sym in (_str(k, "amount") or "") or counters(k) for k in costs)

        pm = _prop(xa, "payment")          # D103 (107.3f): "you may pay {X}" as a triggered ability resolves

        def payment(a) -> bool:
            if pm is _MISSING or not self._in_version(pm) or _str(a, "kind") != _str(pm, "kind"):
                return False
            fx = _prop(a, "effects")
            return _kind(fx) == "Array" and any(
                _str(e, "node") == _str(pm, "node") and sym in (_str(e, _str(pm, "field")) or "") for e in fx)

        def face(c) -> bool:
            if _kind(c) == "Array":
                return any(face(e) for e in c)
            if _kind(c) != "Object":
                return False
            for k, v in c.items():
                if k == "spell":
                    hit = has_x(v, sym in (_str(c, "manaCost") or ""))
                elif k == "abilities" and _kind(v) == "Array":
                    hit = any(has_x(a, (_str(a, "kind") == "activated" and pays(_prop(a, "costs"))) or payment(a)) for a in v)
                elif _has(_get(xa, "faces"), k):
                    hit = face(v)
                else:
                    hit = has_x(v, False)
                if hit:
                    return True
            return False

        def elsewhere(v) -> bool:
            if _kind(v) == "Array":
                return any(elsewhere(e) for e in v)
            return _kind(v) == "Object" and (
                (pays(_prop(v, "costs")) and _str(v, "kind") != _str(xa, "symbolInCostsOf"))
                or any(elsewhere(x) for x in v.values()))

        if elsewhere(card) or face(card):
            self._bad("Unimplemented")

    def _x_ok(self, text: str, where: str) -> bool:
        """D96 (manifest `manaPatternX`): {X} is read here (`where`), from its `since`."""
        x = _prop(self.V, "manaPatternX")
        return x is not _MISSING and self._in_version(x) and _has(_get(x, "where"), where) \
            and re.search(_get(x, "pattern"), text) is not None

    def _x_read(self) -> bool:
        x = _prop(self.V, "manaPatternX")
        return x is not _MISSING and self._in_version(x)

    def _value_later(self, spec, value) -> bool:
        """0.3.37: ``valuesSince[value]`` names a later MINOR than this file's."""
        vs = _prop(_prop(spec, "valuesSince"), value) if isinstance(value, str) else _MISSING
        return vs is not _MISSING and int(str(vs).split(".")[1]) > self._minor

    # ------------------------------------------------------------ amount / costs / conditions
    def _amount(self, v, spec, mn) -> None:
        if _kind(v) == "Number":
            if not _is_int32(v):
                self._bad("Structure")
            elif mn is not None and v < mn:
                self._bad("Parameter")
            return
        if _kind(v) != "Object":
            self._bad("Structure")
            return
        aos = _prop(spec, "amountObjectSince")            # 0.3.25: a slot that takes an amount object from a MINOR
        if aos is not _MISSING and int(str(aos).split(".")[1]) > self._minor:
            self._bad("Structure")
            return
        k = _str(v, "kind")
        if k is None:
            self._bad("Structure")
            return
        kind = _prop(_get(_get(self.V, "amount"), "kinds"), k)
        if kind is _MISSING or not self._in_version(kind):
            self._bad("Vocabulary")
            return
        if not _has(_get(kind, "positions"), _str(spec, "position")):
            self._bad("Position")
            return
        ps = _prop(kind, "params")
        self._fields(v, ps if ps is not _MISSING else {}, "amount", None, v, "kind")
        nv = _prop(v, "n")
        if k == "fixed" and _is_int32(nv) and mn is not None and nv < mn:
            self._bad("Parameter")
        # 0.3.25 (manifest kinds[k].countFields/countOf): a counted kind's selector `of` and fields (others Unimplemented).
        cf = _prop(kind, "countFields")
        sel = _prop(v, "of")
        if cf is not _MISSING and sel is not _MISSING and _kind(sel) == "Object":
            if _str(sel, "of") != _str(kind, "countOf"):
                self._bad("Unimplemented")
            known = _get(_get(self.V, "selector"), "fields")
            more = _prop(_get(self.V, "amount"), "effectCountFieldsSince")   # D99: only as an effect is applied
            for pname in sel:
                mfs = _MISSING if more is _MISSING else _prop(more, pname)
                if not _has(cf, pname) and not (_str(spec, "position") == "effect" and mfs is not _MISSING
                                                and self._since(mfs)) and _prop(known, pname) is not _MISSING:
                    self._bad("Unimplemented")
        # 0.3.25: `supportedSince` turns a defined kind on from that MINOR; `implementedPositions` limits where.
        ss = _prop(kind, "supportedSince")
        supported = _flag(kind, "supported") or (ss is not _MISSING and int(str(ss).split(".")[1]) <= self._minor)
        if not supported:
            self._bad("Unimplemented")
        else:
            ip = _prop(kind, "implementedPositions")
            ips = _prop(_prop(kind, "implementedPositionsSince"), _str(spec, "position"))   # 0.3.45
            if ip is not _MISSING and not _has(ip, _str(spec, "position")) \
                    and not (ips is not _MISSING and int(str(ips).split(".")[1]) <= self._minor):
                self._bad("Unimplemented")

    def _computed_amounts(self, kind, effects, has_target) -> None:
        """0.3.25 (manifest `v06.amount.computedSlots`, `computedOwners`): a computed amount (kind not `fixed`) only
        in those slots of those owners (else Unimplemented); `statOf` `of: target` needs a targeted effect or spell
        targets (else Constraint)."""
        am = _get(self.V, "amount")
        slots_by_node = _prop(am, "computedSlots")
        if slots_by_node is _MISSING:
            return
        for e in effects:
            node = _str(e, "node")
            en = _prop(_get(self.V, "effects"), node) if node is not None else _MISSING
            if en is _MISSING:
                continue
            slots = _get(en, "slots")
            for sname in sorted(slots, key=lambda s: s.encode("utf-16-be")):
                sl = slots[sname]
                if _str(sl, "type") != "amount":
                    continue
                v = _prop(e, sname)
                if v is _MISSING or _kind(v) != "Object":
                    continue
                k = _str(v, "kind")
                if k is None or k == "fixed":
                    continue
                kd = _prop(_get(am, "kinds"), k)
                if kd is _MISSING or not self._in_version(kd):
                    continue
                kss = _prop(kd, "supportedSince")
                if not (_flag(kd, "supported") or (kss is not _MISSING and int(str(kss).split(".")[1]) <= self._minor)):
                    continue            # only a kind this file's MINOR implements (an earlier file keeps its verdict)
                sls = _prop(slots_by_node, node)
                if not _has(_get(am, "computedOwners"), kind) or sls is _MISSING or not _has(sls, sname):
                    self._bad("Unimplemented")
                elif k == "statOf" and _str(v, "of") == "target" and not has_target:
                    self._bad("Constraint")

    def _condition(self, v, pos) -> None:
        if _kind(v) != "Object":
            self._bad("Structure")
            return
        cn = _str(v, "condition")
        if cn is None:
            self._bad("Structure")
            return
        kind = _prop(_get(_get(self.V, "conditions"), "kinds"), cn)
        if kind is _MISSING or not self._in_version(kind):  # 0.3.36: a kind's `since`
            self._bad("Vocabulary")
            return

        # 0.3.36: positionsSince / supportedSince / anySelectorSince are per-position MINORs.
        def at_pos(key):
            m = _prop(kind, key)
            if pos is None or _kind(m) != "Object":
                return False
            mv = _prop(m, pos)
            return mv is not _MISSING and int(str(mv).split(".")[1]) <= self._minor

        ps = _prop(kind, "positionsSince")
        pos_later = (pos is not None and _kind(ps) == "Object" and _prop(ps, pos) is not _MISSING
                     and not at_pos("positionsSince"))
        if pos is not None and (not _has(_get(kind, "positions"), pos) or pos_later):
            self._bad("Position")
            return
        before = len(self.bad)
        self._fields(v, _get(kind, "params"), "condition", pos, v, "condition")
        if not _flag(kind, "supported") and not at_pos("supportedSince"):
            self._bad("Unimplemented")
            return
        if len(self.bad) == before and not self._condition_shape(cn, v):   # D119
            self._bad("Unimplemented")
            return
        if cn == "controls" and len(self.bad) == before:
            al = _prop(v, "atLeast")
            at_least = al is _MISSING or (_is_int32(al) and al == 1) or at_pos("atLeastSince")  # 0.3.37
            sel = _prop(v, "selector")
            shape = _kind(sel) == "Object" and len(sel) == 2 \
                and _str(sel, "of") == "permanent" and _str(sel, "definition") is not None
            shape = shape or (_kind(sel) == "Object" and at_pos("anySelectorSince"))
            if not at_least or not shape:
                self._bad("Unimplemented")

    def _mix_amount(self, v) -> bool:
        kind = _str(v, "kind")
        if kind == "x":
            return all(f == "kind" or (f in ("plus", "times") and _is_int32(x) and x >= 1) for f, x in v.items())
        of = _prop(v, "of")
        if kind == "count":
            return len(v) == 2 and of is not _MISSING and self._own_permanents(of)
        if kind != "total" or len(v) != 3 or _str(v, "stat") not in ("power", "toughness", "manaValue") \
                or of is _MISSING or _str(of, "of") != "permanent":
            return False
        for f, x in of.items():
            strs = _kind(x) == "Array" and all(isinstance(t, str) for t in x)
            ok = f == "of" or (f == "types" and strs and all(_has(_get(self.M, "cardTypes"), t) for t in x)) \
                or (f == "subtypes" and strs and all(x)) or (f == "controller" and x in ("you", "opponent")) \
                or (f == "attacking" and x is True)
            if not ok:
                return False
        return True
