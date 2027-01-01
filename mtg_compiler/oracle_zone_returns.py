"""Manifest oracle, one part. Zone returns: cards put back from a graveyard or exile (manifest `v06.zoneReturns`)."""

from __future__ import annotations

from .oracle_json import _MISSING, _canon, _get, _has, _is_int32, _kind, _ordinal, _prop, _str


class ZoneReturnRules:
    """Zone returns: cards put back from a graveyard or exile (manifest `v06.zoneReturns`). A part of `ManifestOracle` (`oracle_v06.py`), never used alone."""

    # ------------------------------------------------------------ 0.3.49 (manifest v06.zoneReturns, D84): zone returns
    def _zr_on(self):
        zr = _prop(self.V, "zoneReturns")
        return zr if zr is not _MISSING and self._in_version(zr) else None

    @staticmethod
    def _zr_after_word(zr) -> str:
        return _str(_get(zr, "returnMoved"), "after").split(".")[1]

    @staticmethod
    def _zr_moved_word(zr) -> str:
        return _str(_get(zr, "returnMoved"), "shape").split(".")[1]

    @staticmethod
    def _zr_any_number(q, zr) -> bool:
        """"any number": a quantity of exactly {kind: k}, k listed in targetQuantity.kinds (no `n`)."""
        return (_kind(q) == "Object" and len(q) == 1 and _str(q, "kind") is not None
                and _has(_get(_get(zr, "targetQuantity"), "kinds"), _str(q, "kind")))

    def _zr_word(self, t, zr):
        """The target word of a selector, an "any number" quantity left out (the word a spell's list names)."""
        if _kind(t) != "Object":
            return None
        c = _canon(t)
        q = _prop(t, "quantity")
        if q is not _MISSING and self._zr_any_number(q, zr):
            c = _canon({k: x for k, x in t.items() if k != "quantity"})
        w = self.word_of.get("target", {}).get(c)
        if w is None:
            return None
        tws = _prop(_prop(self.V, "targetWordsSince"), w)
        return None if tws is not _MISSING and int(str(tws).split(".")[1]) > self._minor else w

    def _zr_graveyard_card(self, t, zr) -> bool:
        """A card in your graveyard (the entry graveyardCard.shape names), with an optional `anyOf` of at least two
        non-empty members over anyOfMemberFields."""
        gc = _get(zr, "graveyardCard")
        g = self.V
        for part in _str(gc, "shape").split("."):
            g = _get(g, part)
        if _kind(t) != "Object":
            return False
        for k in ("of", "mode", "controller", "zone"):
            if _str(t, k) != _str(g, k):
                return False
        for name, val in t.items():
            if _has(_get(g, "fields"), name):
                continue
            if name != "anyOf" or _kind(val) != "Array" or len(val) < 2:
                return False
            if not all(_kind(mm) == "Object" and len(mm) > 0 and all(_has(_get(gc, "anyOfMemberFields"), x) for x in mm)
                       for mm in val):
                return False
        return True

    def _zr_of_mode_fields(self, t, spec) -> bool:
        since = _prop(spec, "fieldsSince")
        return (_kind(t) == "Object" and _str(t, "of") == _str(spec, "of")
                and not (since is not _MISSING and any(
                    _prop(since, x) is not _MISSING and not self._since(_prop(since, x)) for x in t))
                and (_prop(spec, "mode") is _MISSING or _str(t, "mode") == _str(spec, "mode"))
                and (_prop(spec, "controller") is _MISSING or _str(t, "controller") == _str(spec, "controller"))
                and all(_has(_get(spec, "fields"), x) for x in t))

    def _zr_sacrifice_chosen(self, sel, zr) -> bool:
        return self._zr_of_mode_fields(sel, _get(zr, "sacrificeChosen"))

    @staticmethod
    def _zr_self_or_commander(v, zr) -> bool:
        want = _get(_get(zr, "triggerSourceAnyOf"), "members")
        ao = _prop(v, "anyOf")
        if _kind(v) != "Object" or len(v) != 1 or _kind(ao) != "Array" or len(ao) != len(want):
            return False
        return sorted((_canon(x) for x in ao), key=_ordinal) == sorted((_canon(x) for x in want), key=_ordinal)

    def _zr_target_kind(self, t, kind, effect, zr):
        """Which zone-return target this is: graveyardCard, self, word (the blink's two words) or exileUntil; None: none."""
        if _kind(t) != "Object":
            return None
        if self._zr_graveyard_card(t, zr):
            return "graveyardCard"
        sfg = _get(zr, "selfFromGraveyard")
        if kind == _str(sfg, "kind") and _canon(t) == _canon(_get(sfg, "target")):
            return "self"
        if kind == "spell":
            w = self._zr_word(t, zr)
            if w is not None and (w == self._zr_after_word(zr) or w == self._zr_moved_word(zr)):
                return "word"
        dc = _prop(zr, "diedCard")   # 0.3.55
        if dc is not _MISSING and self._in_version(dc) and kind == _str(dc, "kind") \
                and _canon(t) == _canon(_get(dc, "target")):
            return "diedCard"
        db = _prop(zr, "diedCardToBattlefield")   # E9b
        if db is not _MISSING and self._in_version(db) and kind == _str(db, "kind"):
            also, want = _str(db, "targetAlso"), _get(db, "target")
            st = _prop(t, also)
            if _kind(st) == "Array" and len(st) > 0 and all(isinstance(x, str) and x != "" for x in st) \
                    and len(t) == len(want) + 1 and all(n in t and _canon(t[n]) == _canon(x) for n, x in want.items()):
                return "diedCardToBattlefield"
        eh = _prop(zr, "exileHost")   # E9b
        if eh is not _MISSING and self._in_version(eh) and kind == _str(eh, "kind") \
                and _canon(t) == _canon(_get(_get(eh, "effect"), "target")):
            return "exileHost"
        eu = _get(zr, "exileUntil")
        if kind == _str(eu, "kind") and _prop(effect, "until") is not _MISSING \
                and self._zr_of_mode_fields(t, _get(eu, "target")):
            return "exileUntil"
        return None

    def _zr_shape(self, e, kind, is_list, owner, lst, zr):
        """A moveZone that is a zone return: True (implemented), False (a zone-return target with a fault: Unimplemented),
        None (not one)."""
        t = _prop(e, "target")
        if t is _MISSING:
            return None
        tk = self._zr_target_kind(t, kind, e, zr)
        if tk is None:
            return None
        dest, under, until, delay = _str(e, "destination"), _str(e, "under"), _str(e, "until"), _str(e, "delayUntil")
        flags = (_prop(e, "optional") is not _MISSING or _prop(e, "ifYouDid") is not _MISSING
                 or _prop(e, "ifYouDidNot") is not _MISSING)

        def no():
            self._bad("Unimplemented")
            return False

        w = self._zr_word(t, zr) if tk == "word" else tk
        if w == "graveyardCard":
            gc = _get(zr, "graveyardCard")
            gd = _prop(_get(_get(gc, "nodes"), "moveZone"), kind)
            if gd is _MISSING or dest is None or not _has(gd, dest):
                return no()
            if until is not None or delay is not None or under is not None or flags:
                return no()
            if kind == "activated" and _str(owner, "zone") == _str(gc, "notFromZone"):
                return no()
            return True
        if w == "self":
            sfg = _get(zr, "selfFromGraveyard")
            if _str(owner, "zone") != _str(sfg, "zone") or dest is None or not _has(_get(sfg, "destinations"), dest):
                return no()
            if until is not None or delay is not None or under is not None or flags:
                return no()
            return True
        if w == "exileHost":
            eh = _get(zr, "exileHost")
            ht = _prop(owner, "trigger")
            if not is_list and ht is not _MISSING and _canon(ht) == _canon(_get(eh, "trigger")) \
                    and _canon(e) == _canon(_get(eh, "effect")):
                return True
            return no()
        if w == "diedCardToBattlefield":
            db, like = _get(zr, "diedCardToBattlefield"), _get(zr, "diedCard")
            tr = _prop(owner, "trigger")
            ts = _prop(tr, "source")
            if (not is_list and tr is not _MISSING and _str(tr, "on") == _str(like, "event")
                    and _prop(tr, "orOn") is _MISSING and _prop(tr, "oneOrMore") is _MISSING
                    and ts is not _MISSING and _str(ts, "of") == _str(like, "sourceOf")
                    and dest == _str(db, "destination") and under == _str(db, "under")
                    and all(x in ("node", "destination", "target", "under") for x in e)):
                return True
            return no()
        if w == "diedCard":
            dc = _get(zr, "diedCard")
            tr = _prop(owner, "trigger")
            ts = _prop(tr, "source")
            if (not is_list and tr is not _MISSING and _str(tr, "on") == _str(dc, "event")
                    and _prop(tr, "orOn") is _MISSING and _prop(tr, "oneOrMore") is _MISSING
                    and ts is not _MISSING and _str(ts, "of") == _str(dc, "sourceOf")
                    and dest is not None and _has(_get(dc, "destinations"), dest)
                    and all(x in ("node", "destination", "target") for x in e)):
                return True
            return no()
        if w == "exileUntil":
            eu = _get(zr, "exileUntil")
            if kind != _str(eu, "kind") or dest != _str(eu, "destination") or until is None \
                    or not _has(_get(eu, "until"), until):
                return no()
            if delay is not None or under is not None or flags:
                return no()
            return True
        rm = _get(zr, "returnMoved")
        if kind != "spell" or not is_list or len(lst) < 2:
            return no()
        first, second = lst[0], lst[1]
        ft, st2 = _prop(first, "target"), _prop(second, "target")
        first_ok = (_str(first, "node") == "moveZone" and ft is not _MISSING
                    and self._zr_word(ft, zr) == self._zr_after_word(zr)
                    and _str(first, "destination") == _str(rm, "afterDestination"))
        second_ok = (_str(second, "node") == "moveZone" and st2 is not _MISSING
                     and self._zr_word(st2, zr) == self._zr_moved_word(zr))
        if not first_ok or not second_ok or _str(owner, "targets") != self._zr_after_word(zr) or flags:
            return no()
        if w == self._zr_after_word(zr):
            if under is not None or until is not None or delay is not None:
                return no()
            q = _prop(t, "quantity")
            if q is not _MISSING and not self._zr_any_number(q, zr):
                return no()
            return True
        if dest != _str(rm, "destination") or under is None or until is not None:
            return no()
        return True

    def _zr_activated(self, a) -> None:
        """An activated ability: a sacrifice-a-[selector] cost not with a mana effect (sacrificeChosen.notWithEffects);
        with `zone` graveyard, exactly selfFromGraveyard.effects effect(s), the moveZone of the self target, and none
        of the costs listed."""
        zr = self._zr_on()
        if zr is None:
            return
        cs, es = _prop(a, "costs"), _prop(a, "effects")
        costs = [c for c in cs if _kind(c) == "Object"] if _kind(cs) == "Array" else []
        effs = list(es) if _kind(es) == "Array" else []
        sc = _get(zr, "sacrificeChosen")
        if any(_str(c, "cost") == "sacrifice" and _prop(c, "selector") is not _MISSING
               and self._zr_sacrifice_chosen(_prop(c, "selector"), zr) for c in costs) \
                and any(_str(e, "node") is not None and _has(_get(sc, "notWithEffects"), _str(e, "node")) for e in effs):
            self._bad("Unimplemented")
        if _prop(sc, "countOnlyCost") is not _MISSING:   # 0.3.55
            for c in costs:
                ct = _prop(c, "count")
                if _str(c, "cost") != "sacrifice" or ct is _MISSING:
                    continue
                sl = _prop(c, "selector")
                if not (sl is not _MISSING and self._zr_sacrifice_chosen(sl, zr)) \
                        or (_is_int32(ct) and ct > 1 and len(costs) > 1):
                    self._bad("Unimplemented")
                    break
        sfg = _get(zr, "selfFromGraveyard")
        if _str(a, "zone") != _str(sfg, "zone"):
            return

        def self_sel(c) -> bool:
            sl = _prop(c, "selector")
            return sl is not _MISSING and _canon(sl) == '{"self":true}'

        t0 = _prop(effs[0], "target") if effs else _MISSING
        if (len(effs) != _get(sfg, "effects") or _str(effs[0], "node") != _str(sfg, "node") or t0 is _MISSING
                or _canon(t0) != _canon(_get(sfg, "target"))
                or any(_str(c, "cost") is not None and (_has(_get(sfg, "costsNot"), _str(c, "cost"))
                                                      or (_has(_get(sfg, "selfCostsNot"), _str(c, "cost")) and self_sel(c)))
                       for c in costs)):
            self._bad("Unimplemented")
