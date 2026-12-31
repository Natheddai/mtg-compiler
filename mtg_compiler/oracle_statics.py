"""Manifest oracle, one part. Statics: groups they change, cost modifiers."""

from __future__ import annotations

import re

from .oracle_json import _MISSING, _fields_text, _flag, _get, _has, _kind, _prop, _str


class StaticRules:
    """Statics: groups they change, cost modifiers. A part of `ManifestOracle` (`oracle_v06.py`), never used alone."""

    def _cost_modifier_rules(self, a, of_card: bool = False) -> None:
        """0.3.21 (C# CostModifierRules, manifest `v06.costModifier.reductionGenericOnly`): a reduction whose
        mana amount has a coloured or colorless symbol is Unimplemented. Only for a well-formed amount
        (the pattern `v06.manaPattern`)."""
        spec = _prop(self.V, "costModifier")
        if spec is _MISSING:
            return
        am = _prop(a, "amount")
        self._counted_amount_rules(am, spec, of_card)
        if not _flag(spec, "reductionGenericOnly"):
            return
        if _str(a, "direction") != "reduce" or _kind(am) != "Object":
            return
        m = _str(am, "mana")
        if m is None or not re.search(_get(self.V, "manaPattern"), m):
            return
        if re.search(r"\{[WUBRGC]\}", m):
            self._bad("Unimplemented")

    def _static_rules(self, a) -> None:
        node = _str(a, "static")
        rule = _prop(_get(self.V, "staticNodes"), node) if node is not None else _MISSING
        if rule is _MISSING:
            return
        per = _prop(a, "per")   # E10: the token $yourPermanents (abilityShapes.tokens)
        if node == "attackCost" and per is not _MISSING and not self._own_permanents(per):
            self._bad("Unimplemented")
        # 0.3.45 (manifest v06.staticAmountNodes): an amount object in power/toughness only on these nodes.
        san = _prop(self.V, "staticAmountNodes")
        if san is not _MISSING and not _has(_get(san, "nodes"), node):
            for pf in ("power", "toughness"):
                if _kind(_prop(a, pf)) == "Object":
                    self._bad("Unimplemented")
        # 0.3.55 (manifest v06.ruleStaticWhile): these nodes' `while` is one of the listed conditions, from `since`.
        rsw = _prop(self.V, "ruleStaticWhile")
        if rsw is not _MISSING and _has(_get(rsw, "nodes"), node):
            rsc = _prop(a, "while")
            if rsc is not _MISSING:
                rcc = _str(rsc, "condition")
                if not (self._in_version(rsw) and rcc is not None and _has(_get(rsw, "conditions"), rcc)):
                    self._bad("Unimplemented")
        eqs = _prop(self.V, "equipStatics")   # E9a
        eqw = _prop(_prop(eqs, "whiles"), node)
        if eqs is not _MISSING and self._in_version(eqs) and eqw is not _MISSING:
            wv = _prop(a, "while")
            w = "" if wv is _MISSING else _fields_text(wv)
            if _str(a, "players") != _str(eqs, "players") or not _has(eqw, w) \
                    or _str(a, "duration") != _get(eqs, "durations")[0 if w == "" else 1] \
                    or _prop(a, "zone") is not _MISSING or _prop(a, "affected") is not _MISSING:
                self._bad("Unimplemented")
        # 0.3.55 (manifest v06.ruleStaticPlayers): a rule static's players, durations, and the fields it does not take.
        rsp = _prop(self.V, "ruleStaticPlayers")
        if rsp is not _MISSING and self._in_version(rsp):
            players = _prop(_get(rsp, "players"), node)
            rpv = _str(a, "players")
            if players is not _MISSING and rpv is not None and not _has(players, rpv):
                self._bad("Unimplemented")
            spells = _prop(a, "spells")
            if players is not _MISSING and _kind(spells) == "Object" and _str(spells, "of") != _str(rsp, "spellsOf"):
                self._bad("Unimplemented")
            durations = _prop(_get(rsp, "durations"), node)
            rdv = _str(a, "duration")
            if durations is not _MISSING and rdv is not None and not _has(durations, rdv):
                self._bad("Unimplemented")
            without = _prop(_get(rsp, "without"), node)
            if without is not _MISSING and any(_prop(a, f) is not _MISSING for f in without):
                self._bad("Unimplemented")
        whs = self._on("wholeStatics")     # D108
        whf = _prop(_get(whs, "forms"), node) if whs is not None else _MISSING
        later = _prop(_get(whs, "laterSince"), node) if whs is not None and _prop(whs, "laterSince") is not _MISSING else _MISSING
        if whf is not _MISSING and not (later is not _MISSING and not self._since(later)) and not self._fits(whf, a, a):
            self._bad("Unimplemented")
        lra = self._on("legendRuleAffected")     # D104
        if lra is not None and _has(_get(lra, "nodes"), node):
            laf = _prop(a, "affected")
            if laf is _MISSING or not self._legend_group(a, laf):
                self._bad("Unimplemented")
        if node == "grantKeyword" and _str(a, "keyword") == "ward" and _prop(a, "cost") is _MISSING:
            self._bad("Slot")   # 0.3.36: a granted ward names its cost
        if node == "grantKeyword":
            self._protection_from(a)
        allowed, required = _get(rule, "allowed"), _get(rule, "required")
        for f in _get(_get(_get(self.V, "abilityKinds"), "static"), "fields"):
            if f == "static":
                continue
            # 0.3.37 (manifest v06.staticCommonFields, B1): fields every node takes (`zone` among them) are not node
            # parameters.
            common = _prop(self.V, "staticCommonFields")
            if (_has(common, f) if common is not _MISSING else f in ("affected", "duration", "while")):
                continue
            if _prop(a, f) is not _MISSING and not _has(allowed, f):
                self._bad("Slot")
        for r in required:
            v = _prop(a, r)
            if v is _MISSING:
                self._bad("Slot")
            elif _kind(v) == "Array" and len(v) == 0:
                self._bad("Parameter")
        if _flag(rule, "anyOf") and not any(
                _kind(_prop(a, f)) == "Array" and len(a[f]) > 0
                for f in allowed if _prop(a, f) is not _MISSING):
            self._bad("Slot")
        # 0.3.15 slice H1 (COMPILER_README): removing a basic land type is CR 305.7's "set" form, not
        # implemented. Only where the manifest declares intrinsic land mana (C3).
        removed = _prop(a, "removeSubtypes")
        intrinsic = _prop(self.V, "intrinsicLandMana")
        if node == "changeTypes" and intrinsic is not _MISSING and _kind(removed) == "Array":
            basics = _get(intrinsic, "basicLandTypes")
            if any(isinstance(t, str) and t in basics for t in removed):
                self._bad("Unimplemented")
        # AE (manifest staticNodes.<node>.hostAffected, written only when true): a `relation` in
        # `affected` is implemented only where the node says so.
        aff = _prop(a, "affected")
        has = _prop(rule, "hostAffectedSince")  # 0.3.36: the host relation on this node from a later MINOR
        if _kind(aff) == "Object" and "relation" in aff and (
                not _flag(rule, "hostAffected")
                or (has is not _MISSING and int(str(has).split(".")[1]) > self._minor)):
            self._bad("Unimplemented")

    def _grant_affected(self, v, owner) -> bool:
        """0.3.42 (C# GrantAffected; manifest `v06.grantAffected`): a grantAbility static's `affected` selector: of, mode
        and controller as given, fields among `fields`, every `required` field present (subtypes: a non-empty array of
        strings)."""
        ga = _prop(self.V, "grantAffected")
        st = _str(owner, "static")
        if ga is _MISSING or not self._in_version(ga) or st is None or not _has(_get(ga, "nodes"), st) \
                or _kind(v) != "Object":
            return False
        if _str(v, "of") != _str(ga, "of") or _str(v, "mode") != _str(ga, "mode") \
                or _str(v, "controller") != _str(ga, "controller"):
            return False
        if not all(_has(_get(ga, "fields"), x) for x in v) or not all(r in v for r in _get(ga, "required")):
            return False
        su = v.get("subtypes")
        return isinstance(su, list) and len(su) > 0 and all(isinstance(x, str) for x in su)

    def _player_affected(self, v, owner) -> bool:
        """0.3.42 (manifest `v06.playerAffected`): a rule static's affected "you": exactly of + controller as given, for
        the listed nodes."""
        pa = _prop(self.V, "playerAffected")
        st = _str(owner, "static")
        return (pa is not _MISSING and self._in_version(pa) and st is not None and _has(_get(pa, "nodes"), st)
                and _kind(v) == "Object" and _str(v, "of") == _str(pa, "of")
                and _str(v, "controller") == _str(pa, "controller") and all(_has(_get(pa, "fields"), x) for x in v))

    def _filtered_affected(self, v, owner) -> bool:
        """0.3.45 (manifest `v06.filteredAffected`): a modifyPT / grantKeyword / grantAbility static's group "other Samurai
        creatures you control": of and mode as given, only `fields`, at least one of `requiredOneOf` non-empty; no word."""
        fa = _prop(self.V, "filteredAffected")
        st = _str(owner, "static")
        return (fa is not _MISSING and self._in_version(fa) and st is not None and _has(_get(fa, "nodes"), st)
                and _kind(v) == "Object" and _str(v, "of") == _str(fa, "of") and _str(v, "mode") == _str(fa, "mode")
                and all(_has(_get(fa, "fields"), x)
                        or (_prop(_prop(fa, "fieldsSince"), x) is not _MISSING
                            and self._since(_prop(_prop(fa, "fieldsSince"), x))) for x in v)
                and any(_kind(_prop(v, r)) == "Array" and len(_prop(v, r)) > 0 for r in _get(fa, "requiredOneOf"))
                and ("sharesWithHost" not in v or _has(_get(fa, "hostNodes"), st))     # D103
                and ("state" not in v or (_has(_get(fa, "stateNodes"), st) and _kind(v["state"]) == "Array"
                                          and len(v["state"]) == 1 and isinstance(v["state"][0], str)
                                          and _has(_get(fa, "states"), v["state"][0]))))     # D97
