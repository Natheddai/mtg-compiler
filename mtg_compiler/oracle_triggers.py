"""Manifest oracle, one part. Triggers: watchers, delayed and reflexive ones, their targets and what "that" refers to."""

from __future__ import annotations

from .oracle_json import _MISSING, _canon, _flag, _get, _has, _is_int32, _kind, _prop, _str


class TriggerRules:
    """Triggers: watchers, delayed and reflexive ones, their targets and what "that" refers to. A part of `ManifestOracle` (`oracle_v06.py`), never used alone."""

    # 0.3.31 (manifest `delayedTriggers`; C# `Delayed`): a delayed trigger cannot carry these effects or flags yet.
    def _delayed(self, a) -> None:
        dt = _prop(self.M, "delayedTriggers")
        effs = _prop(a, "effects")
        if _prop(a, "delayUntil") is _MISSING or dt is _MISSING or not isinstance(effs, list):
            return
        for e in effs:
            n = _str(e, "node")
            if n is not None and _has(_get(dt, "effectsNotImplemented"), n):
                self._reject("Unimplemented", f"delayed trigger: effect {n!r} is not implemented there")
            for f in _get(dt, "flagsNotImplemented"):
                if isinstance(f, str) and _prop(e, f) is True:
                    self._reject("Unimplemented", f"delayed trigger: flag {f!r} is not implemented there")

    def _attach_then_reflexive(self, effects, kind) -> bool:
        """0.3.42 (C# AttachThenReflexive; manifest `v06.attachThenReflexive`, 603.12): the whole two-effect shape:
        attach target permanents (of, mode, controller as given, fields among `fields`, a quantity of a listed kind with
        n absent or at least 1) to a triggerTarget-shaped `to`, then a reflexive node whose `when` is a listed key with
        exactly `atLeast`, whose ability is one damage with the given source and amount and a target with of, mode,
        fields as given and exactly that quantity."""
        m = _prop(self.V, "attachThenReflexive")
        if m is _MISSING or not self._in_version(m) or not _has(_get(m, "kinds"), kind):
            return False
        if not isinstance(effects, list) or len(effects) != 2:
            return False

        def only(o, *ks):
            return isinstance(o, dict) and len(o) == len(ks) and all(k in o for k in ks)

        def str_list(o, k):
            a = o.get(k, _MISSING)
            return a is _MISSING or (isinstance(a, list) and len(a) > 0 and all(isinstance(x, str) for x in a))

        at, rf = effects
        if not only(at, "node", "attachment", "to") or _str(at, "node") != "attach":
            return False
        ms, am = _get(m, "attachment"), at["attachment"]
        if not isinstance(am, dict) or _str(am, "of") != _str(ms, "of") or _str(am, "mode") != _str(ms, "mode") \
                or _str(am, "controller") != _str(ms, "controller") \
                or not all(_has(_get(ms, "fields"), x) for x in am) or not str_list(am, "subtypes") \
                or not str_list(am, "types"):
            return False
        aq = am.get("quantity", _MISSING)
        if not isinstance(aq, dict) or not isinstance(aq.get("kind"), str) or not _has(_get(ms, "quantity"), aq["kind"]) \
                or any(x not in ("kind", "n") for x in aq):
            return False
        if "n" in aq and not (_is_int32(aq["n"]) and aq["n"] >= 1):
            return False
        if _str(m, "to") != "triggerTarget" or not self._trigger_target_shape(at["to"], _get(self.V, "triggerTarget")):
            return False
        if not only(rf, "node", "when", "ability") or _str(rf, "node") != "reflexive":
            return False
        wh = rf["when"]
        if not isinstance(wh, dict) or len(wh) != 1:
            return False
        (wk, wv), = wh.items()
        if not _has(_get(m, "when"), wk) or not only(wv, "atLeast") or _canon(wv["atLeast"]) != _canon(_get(m, "atLeast")):
            return False
        ab = rf["ability"]
        if not only(ab, "effects") or not isinstance(ab["effects"], list) or len(ab["effects"]) != 1:
            return False
        d, ds = ab["effects"][0], _get(m, "damage")
        if not only(d, "node", "source", "amount", "target") or _str(d, "node") != "damage":
            return False
        if _canon(d["source"]) != _canon(_get(ds, "source")) or _canon(d["amount"]) != _canon(_get(ds, "amount")):
            return False
        t, ts = d["target"], _get(ds, "target")
        return (isinstance(t, dict) and _str(t, "of") == _str(ts, "of") and _str(t, "mode") == _str(ts, "mode")
                and all(_has(_get(ts, "fields"), x) for x in t) and str_list(t, "subtypes") and str_list(t, "types")
                and "quantity" in t and _canon(t["quantity"]) == _canon(_get(ts, "quantity")))

    def _self_or_another(self, v, pos, owner):
        """0.3.55 (manifest `v06.selfOrAnother`): exactly {self: true} and a watcher source with other: true, on the
        listed events alone. Returns that other member, or None."""
        soa = _prop(self.V, "selfOrAnother")
        if (pos != "triggerSource" or soa is _MISSING or not self._in_version(soa)
                or not _has(_get(soa, "events"), _str(owner, "on") or "") or _prop(owner, "orOn") is not _MISSING
                or _kind(v) != "Object" or len(v) != 1):
            return None
        som = _prop(v, "anyOf")
        if _kind(som) != "Array" or len(som) != 2:
            return None
        if sum(1 for m in som if _kind(m) == "Object" and len(m) == 1 and _flag(m, "self")) != 1:
            return None
        if not any(_kind(m) == "Object" and _str(m, "of") == "permanent" and _flag(m, "other")
                   and all(_has(_get(soa, "fields"), x) for x in m) for m in som):
            return None
        return next(m for m in som if _flag(m, "other"))

    def _delayed_shape(self, e, spec) -> bool:
        """D99 (manifest delayedAfterExile): the delayed ability, exactly in its one shape."""
        def only(o, *names) -> bool:
            return _kind(o) == "Object" and sorted(o) == sorted(names)

        fx = _get(spec, "effect")
        ft = _get(fx, "target")
        if not only(e, "node", "at", "ability") or not only(e["ability"], "effects"):
            return False
        listed = e["ability"]["effects"]
        if _kind(listed) != "Array" or len(listed) != 1 or not only(listed[0], "node", "amount", "target") \
                or _str(listed[0], "node") != _str(fx, "node"):
            return False
        am, to = listed[0]["amount"], listed[0]["target"]
        return (only(am, "kind", "times") and _str(am, "kind") == _str(fx, "amountKind") and _is_int32(am["times"])
                and am["times"] >= 1 and only(to, *ft) and all(_str(to, k) == v for k, v in ft.items()))

    def _watcher(self, v, pos) -> bool:
        """0.3.7 (C# E1): at ``triggerSource`` a selector of the watched kind (``v06.watcherSource.of``) that uses
        only ``v06.watcherSource.fields`` needs no shorthand word. A manifest without the key has no watchers."""
        ws = _prop(self.V, "watcherSource")
        if pos != "triggerSource" or ws is _MISSING or _kind(v) != "Object":
            return False
        of = _prop(v, "of")
        fs = _prop(ws, "fieldsSince")
        watcher = isinstance(of, str) and of == _str(ws, "of") and all(
            _has(_get(ws, "fields"), k)
            or (_prop(fs, k) is not _MISSING and int(str(_prop(fs, k)).split(".")[1]) <= self._minor)  # 0.3.37
            for k in v)
        # 0.3.37 (manifest v06.castSource): castSpell's source, a selector over the spell (of, fields, since).
        cs = _prop(self.V, "castSource")
        if not watcher and cs is not _MISSING and int(str(_str(cs, "since")).split(".")[1]) <= self._minor:
            watcher = _str(v, "of") == _str(cs, "of") and all(_has(_get(cs, "fields"), k) for k in v)
        return watcher

    def _trigger_target_any(self, v, owner) -> bool:
        """0.3.37 (manifest v06.triggerTargetAny): a chosen target of any controller for the listed nodes."""
        tta = _prop(self.V, "triggerTargetAny")
        if tta is _MISSING or _kind(v) != "Object" or int(str(_str(tta, "since")).split(".")[1]) > self._minor:
            return False
        node, of = _str(owner, "node"), _str(v, "of")
        return (node is not None and _has(_get(tta, "nodes"), node) and of is not None and _has(_get(tta, "of"), of)
                and _str(v, "mode") == _str(tta, "mode") and all(_has(_get(tta, "fields"), k) for k in v))

    def _declared_sequence(self, effects) -> bool:
        """0.3.37 (C# DeclaredSequence; manifest v06.triggerEffectSequences): the effects' nodes, in order, are a
        declared sequence from this MINOR on."""
        seqs = _prop(self.V, "triggerEffectSequences")
        if seqs is _MISSING:
            return False
        nodes = [_str(e, "node") for e in effects]
        return any(int(str(_str(q, "since")).split(".")[1]) <= self._minor and list(_get(q, "effects")) == nodes
                   for q in seqs)

    def _trigger_target_shape(self, v, tt) -> bool:
        """0.3.28 (C# TriggerTargetShape): a selector of v06.triggerTarget's shape: ``of``, ``mode`` and ``controller``
        as given, and only the listed fields."""
        if _kind(v) != "Object":
            return False
        return all(isinstance(_prop(v, k), str) and _prop(v, k) == _str(tt, k) for k in ("of", "mode", "controller")) \
            and all(_has(_get(tt, "fields"), k) for k in v)

    def _trigger_target(self, v, pos, kind) -> bool:
        """0.3.28 (C#): a triggered ability's chosen target needs no word (``v06.triggerTarget``: positions, kinds,
        ``since``, shape). A manifest without the key has none."""
        tt = _prop(self.V, "triggerTarget")
        if tt is _MISSING or kind is None:
            return False
        return (_has(_get(tt, "positions"), pos) and _has(_get(tt, "kinds"), kind)
                and int(str(_str(tt, "since")).split(".")[1]) <= self._minor
                and self._trigger_target_shape(v, tt))

    def _event_references(self, effects, kind, owner) -> None:
        """"that much" and "it" (and "that player") only where the trigger's event supplies them, in every version."""
        er = _prop(self.V, "eventReferences")
        if er is _MISSING:
            return
        found = set()

        def walk(x):
            if _kind(x) == "Array":
                for y in x:
                    walk(y)
            if _kind(x) != "Object":
                return
            if _str(x, "kind") == "eventAmount":
                found.add("much")
            if _str(x, "player") == "triggerPlayer":
                found.add("payer")
            if _str(x, "ref") == "triggerObject" or (self._minor >= 30 and _str(x, "kind") == "statOf"
                                                     and _str(x, "of") == "triggerObject"):
                found.add("it")
            for name, val in x.items():
                if name != "ability":
                    walk(val)

        walk(effects)
        if not found:
            return
        if kind != "triggered":
            self._bad("Constraint")
            return
        tr = _prop(owner, "trigger")
        on = _str(tr, "on") if tr is not _MISSING else None
        if on is None:
            return
        events = [on]
        or_on = _prop(tr, "orOn")
        if _kind(or_on) == "Array":
            events += [x for x in or_on if isinstance(x, str)]
        src = _prop(tr, "source")
        other = _prop(tr, "partner") is not _MISSING or (_kind(src) == "Object" and _prop(src, "self") is _MISSING)
        pe = _prop(er, "playerEvents")
        if "payer" in found and any(pe is _MISSING or not _has(pe, x) for x in events):
            self._bad("Constraint")
            return
        if ("much" in found and any(not _has(_get(er, "amountEvents"), x) for x in events)) or (
                "it" in found and (not other or any(not _has(_get(er, "objectEvents"), x) for x in events))):
            self._bad("Constraint")

    @staticmethod
    def _trigger_list_target_ok(e, node, t, tl) -> bool:
        if node != "damage" and not _has(_get(tl, "of"), _str(t, "of")):
            return False
        if node == "damage" and (_prop(e, "source") is not _MISSING
                                 or _str(_prop(e, "amount"), "kind") == "eventAmount"):
            return False
        if node == "addCounters" and not _has(_get(tl, "listCounterKinds"), _str(e, "kind")):
            return False
        return (node not in ("pump", "grantKeyword") or _prop(e, "duration") is _MISSING
                or _has(_get(tl, "listDurations"), _str(e, "duration")))

    def _attach_trigger_object(self, e, kind):
        """manifest attachTriggerObject: the slot that names the trigger object ("to" or "attachment"), or None."""
        m = _prop(self.V, "attachTriggerObject")
        if m is _MISSING or not self._in_version(m) or not _has(_get(m, "kinds"), kind) or _kind(e) != "Object" \
                or _str(e, "node") != "attach" or _prop(e, "attachment") is _MISSING or _prop(e, "to") is _MISSING:
            return None
        a, to = e["attachment"], e["to"]

        def obj(s) -> bool:
            return s == "triggerObject" if isinstance(s, str) else (
                _kind(s) == "Object" and len(s) == 2 and _str(s, "of") == "permanent" and _str(s, "ref") == "triggerObject")

        is_self = a == "self" if isinstance(a, str) else (_kind(a) == "Object" and len(a) == 1 and _prop(a, "self") is True)
        if is_self and obj(to):
            return "to"
        t = self._chosen_target(e, "attach", "to")
        return "attachment" if obj(a) and t is not None and _str(t, "of") == "permanent" else None

    def _when_paid(self, e, m) -> bool:
        """0.3.56 (C# WhenPaidO; 603.12): exactly `when: {paid: true}` and an ability of one effect: attach this to
        the trigger object."""
        def exactly(o, *ks) -> bool:
            return _kind(o) == "Object" and sorted(o) == sorted(ks)

        if not exactly(e, "node", "when", "ability"):
            return False
        fx, flag = _get(m, "effect"), _str(m, "when")
        if not exactly(e["when"], flag) or not _flag(e["when"], flag) or not exactly(e["ability"], "effects"):
            return False
        lst, own = e["ability"]["effects"], _str(fx, "attachment")
        if _kind(lst) != "Array" or len(lst) != 1 or not exactly(lst[0], "node", "attachment", "to") \
                or _str(lst[0], "node") != _str(fx, "node"):
            return False
        a, t = lst[0]["attachment"], lst[0]["to"]
        return (exactly(a, own) and _flag(a, own) and exactly(t, "of", "ref")
                and _str(t, "of") == "permanent" and _str(t, "ref") == _str(fx, "to"))
