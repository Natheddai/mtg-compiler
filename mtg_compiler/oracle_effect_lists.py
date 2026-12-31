"""Manifest oracle, one part. Whole effect lists: order, `if`, dice tables, one effect using another's result."""

from __future__ import annotations

import re

from .oracle_json import (
    _MISSING, _canon, _flag, _get, _has, _is_int32, _kind, _permanent_card_in_graveyard, _prop, _retarget_rows, _str)


class EffectListRules:
    """Whole effect lists: order, `if`, dice tables, one effect using another's result. A part of `ManifestOracle` (`oracle_v06.py`), never used alone."""

    def _fits(self, p, v, whole) -> bool:
        """C# Fits: exactly the same fields, arrays element by element, a "$..." string by the token's meaning."""
        if isinstance(p, str) and p.startswith("$"):
            five = ("W", "U", "B", "R", "G")

            def number(least):
                return _is_int32(v) and v >= least

            def strings():
                ok = _kind(v) == "Array" and len(v) > 0 and all(isinstance(x, str) for x in v)
                return list(v) if ok else None

            def is_x() -> bool:
                return _kind(v) == "Object" and _str(v, "kind") == "x" and all(
                    f == "kind" or (f in ("plus", "times") and _is_int32(x) and x >= 1) for f, x in v.items())

            def listed_in(x, key) -> bool:
                return all(_has(_get(self.M, key), e) for e in x)

            def str_list(x) -> bool:
                return _kind(x) == "Array" and len(x) > 0 and all(isinstance(e, str) for e in x)

            if p == "$x":
                return is_x()
            if p == "$amount":
                return number(1) or is_x()
            if p == "$cardFilters":
                return _kind(v) == "Array" and len(v) > 0 and all(
                    _str(f, "of") == "card" and len(f) >= 2 and all(
                        k == "of" or (str_list(x) and ((k == "types" and listed_in(x, "cardTypes"))
                                                       or (k == "subtypes" and all(e for e in x))))
                        for k, x in f.items()) for f in v)
            if p == "$damageEachAnyOf":
                any_ = _prop(v, "anyOf")
                return _str(v, "of") == "permanent" and _str(v, "mode") == "each" and len(v) == 3 \
                    and any_ is not _MISSING and _kind(any_) == "Array" and len(any_) >= 2 and all(
                        _kind(m) == "Object" and m and all(str_list(x) and (
                            (k == "types" and all(e == "Planeswalker" or _has(_get(self.M, "cardTypes"), e) for e in x))
                            or (k == "subtypes" and all(e for e in x))
                            or (k in ("keywords", "notKeywords") and listed_in(x, "keywords")))
                            for k, x in m.items()) for m in any_)
            if p == "$damageEach":
                return _kind(v) == "Object" and self._mode_target(v, {"node": "damage"}, "spell") \
                    and _str(v, "mode") == "each" and not any(_kind(x) == "Array" and not x for x in v.values())
            if p == "$graveyardCard":
                return _str(v, "of") == "card" and _str(v, "zone") == "graveyard" and _str(v, "mode") == "target" and all(
                    f in ("of", "zone", "mode") or (f == "controller" and x in ("you", "opponent"))
                    or (f == "types" and str_list(x) and listed_in(x, "cardTypes")) for f, x in v.items())
            def plain_keyword(k) -> bool:
                own = _prop(self.M, "ownKeywords")
                return _has(_get(self.M, "keywords"), k) and not (own is not _MISSING and _has(own, k)) \
                    and ":" not in k and k not in ("ward", "protection", "landwalk")

            if p == "$keyword":
                return isinstance(v, str) and plain_keyword(v)
            if p == "$keywords":
                ks = strings()
                return ks is not None and len(set(ks)) == len(ks) and all(plain_keyword(k) for k in ks)
            if p == "$creatureTypes":     # D106
                # DECLARED DEVIATION: the CR 205.3m creature-type table is inside the engine, not in the manifest, so any
                # subtype passes here; the pinned checker (the judge of support) refuses one that is no creature type.
                ts = strings()
                return ts is not None and len(set(ts)) == len(ts) and all(
                    _has(self._subtypes, self._norm_sub(t)) for t in ts)
            if p == "$cardTypes":     # D108
                ts = strings()
                return ts is not None and len(set(ts)) == len(ts) and all(
                    t not in ("Instant", "Sorcery") and (t == "Planeswalker" or _has(_get(self.M, "cardTypes"), t))
                    for t in ts)
            if p == "$name":
                return isinstance(v, str) and v.strip() != ""
            if p == "$copied":     # D104
                return _canon(v) == '{"self":true}' or (_str(v, "of") == "permanent" and len(v) == 2
                                                       and (_str(v, "relation") == "host"
                                                            or _str(v, "ref") == "triggerObject"))
            if p == "$mana":
                return isinstance(v, str) and re.search(
                    _get(_get(self.V, "resolutionPayment"), "pattern"), v) is not None
            if p == "$leaves":
                return v in ("sacrifice", "exile")
            if p == "$n":
                return number(1)
            if p == "$nat":
                return number(0)
            if p == "$die":
                return number(2)
            if p == "$generic":
                return number(1) or (_kind(v) == "Object" and len(v) == 3 and _str(v, "kind") == "statOf"
                                     and _str(v, "of") == "source"
                                     and _str(v, "stat") in ("power", "toughness", "manaValue"))
            if p == "$color":
                return isinstance(v, str) and v in five
            if p == "$colors":
                cs = strings()
                return cs is not None and all(c == "C" or c in five for c in cs)
            if p == "$otherColors":
                cs = strings()
                return cs is not None and all(c in five for c in cs) and len(set(cs)) == len(cs)
            if p == "$counter":
                return isinstance(v, str) and (v == "p1p1" or self._named_counter(v) is True)
            if p == "$yourPermanents":
                return self._own_permanents(v)
            if p == "$namedCounter":
                return isinstance(v, str) and self._named_counter(v) is True
            if p == "$mixColors":                                # D102
                cs = strings()
                return cs is not None and len(cs) >= 2 and all(c in five for c in cs) and len(set(cs)) == len(cs)
            if p == "$mixAmount":
                return number(1) or self._mix_amount(v)
            if p == "$spendOnly":
                if _kind(v) != "Object":
                    return False
                words = ("types", "anyTypes", "subtypes", "anySubtypes")
                cast = _prop(v, "cast")
                return cast is not _MISSING and self._only_of(cast, "spell", words) and all(
                    f == "cast" or (f == "activate" and self._only_of(x, "permanent", words)) for f, x in v.items())
            if p == "$counterRows":
                return self._counter_rows(v, whole[0])
            if p == "$retargetRows":     # D116
                return _retarget_rows(v)
            if p == "$permanentCardInGraveyard":     # D119
                return _permanent_card_in_graveyard(v)
            return False
        if _kind(p) != _kind(v):
            return False
        if _kind(p) == "Object":
            return len(p) == len(v) and all(f in v and self._fits(p[f], v[f], whole) for f in p)
        if _kind(p) == "Array":
            return len(p) == len(v) and all(self._fits(a, b, whole) for a, b in zip(p, v))
        return _canon(p) == _canon(v)

    def _only_of(self, v, of, fields) -> bool:
        """$spendOnly's selectors: only these words, each a non-empty array of names (card types: of the manifest's)."""
        return _str(v, "of") == of and all(
            f == "of" or (f in fields and _kind(x) == "Array" and x and all(
                isinstance(t, str) and (t != "" if f.endswith("ubtypes") else _has(_get(self.M, "cardTypes"), t))
                for t in x)) for f, x in v.items())

    def _own_permanents(self, v) -> bool:
        if _str(v, "of") != "permanent" or _str(v, "controller") != "you":
            return False
        for name, val in v.items():
            if name in ("of", "controller"):
                continue
            if name == "types":
                if not (_kind(val) == "Array" and val and all(isinstance(t, str) for t in val)
                        and all(_has(_get(self.M, "cardTypes"), t) for t in val)):
                    return False
            elif name == "subtypes":
                if not (_kind(val) == "Array" and val and all(
                        x != "" if isinstance(x, str) else
                        _kind(x) == "Object" and len(x) == 1 and _str(x, "chosen") == "creatureType" for x in val)):
                    return False
            else:
                return False
        return True

    def _counter_rows(self, v, roll) -> bool:
        sides = _prop(roll, "sides")
        if _kind(v) != "Array" or not v or sides is _MISSING or not (_is_int32(sides) and sides >= 2):
            return False
        nxt = 1
        for i, r in enumerate(v):
            if _kind(r) != "Object" or any(f not in ("min", "max", "effects") for f in r):
                return False
            mn = _prop(r, "min")
            if mn is _MISSING or not (_is_int32(mn) and nxt <= mn <= sides):
                return False
            to, mx = sides, _prop(r, "max")
            if mx is not _MISSING:
                if not (_is_int32(mx) and mn <= mx <= sides):
                    return False
                to = mx
            elif i != len(v) - 1:
                return False
            nxt = to + 1
            ef = _prop(r, "effects")
            if _kind(ef) != "Array" or len(ef) != 1 or _kind(ef[0]) != "Object" or len(ef[0]) != 4:
                return False
            e = ef[0]
            k, n, tg = _str(e, "kind"), _prop(e, "count"), _prop(e, "target")
            if _str(e, "node") != "addCounters" or k is None or not (k == "p1p1" or self._named_counter(k) is True) \
                    or n is _MISSING or not (_is_int32(n) and n >= 1) or tg is _MISSING or _canon(tg) != '{"self":true}':
                return False
        return True

    @staticmethod
    def _list_shape(el, shapes, node, w, spell_targets) -> bool:
        """0.3.46 (manifest v06.effectLists): a list effect's node.word is listed, and a targeted word needs the spell's
        `targets` the manifest names for it (`spellTargets`); an untargeted word needs none."""
        key = f"{node}.{w}"
        if not _has(shapes, key):
            return True                         # judged by the count rules after the loop
        if node == "search" or w == "target":
            return True                         # 0.3.53: judged above (effectLists.searchTargets, triggerListTarget)
        st = _prop(el, "spellTargets")
        need = _prop(st, key) if st is not _MISSING else _MISSING
        if need is not _MISSING:
            return spell_targets == need
        return not w.startswith("target")

    # ------------------------------------------------------------ 0.3.51 (v0.35, E6b): lists, `if`, results tables
    def _list_max_at(self, el) -> int:
        """manifest effectLists.lengthsSince: the longest list at this MINOR (maxEffects when the key is absent)."""
        ls = _prop(el, "lengthsSince")
        if ls is _MISSING:
            return _get(el, "maxEffects")
        return max([int(k) for k, x in ls.items() if int(str(x).split(".")[1]) <= self._minor] or [0])

    def _list_single(self, el, kind, e) -> bool:
        """manifest effectLists.singles: a one-effect list of a listed node.word, from singlesSince."""
        sg = _prop(el, "singles")
        sk = _prop(sg, kind)
        ssn = _prop(el, "singlesSince")
        if sg is _MISSING or sk is _MISSING or ssn is _MISSING or int(str(ssn).split(".")[1]) > self._minor:
            return False
        if _kind(e) != "Object" or _str(e, "node") is None or _prop(e, "target") is _MISSING:
            return False
        w = self._list_word(_str(e, "node"), _prop(e, "target"), kind)
        return w is not None and _has(sk, f"{_str(e, 'node')}.{w}")

    def _put_back(self, e, node, kind) -> bool:
        """0.3.56 (manifest v06.putBack): the one shape of putting cards from hand on the library, judged whole."""
        m = self._on("putBack")
        if m is None or node != _str(m, "node") or not _has(_get(m, "kinds"), kind) or len(e) != 4 \
                or _str(e, "destination") != _str(m, "destination"):
            return False
        n, t = _prop(e, "count"), _prop(e, "target")
        return (n is not _MISSING and _is_int32(n) and 1 <= int(n) <= _get(m, "maxCount")
                and t is not _MISSING and _kind(t) == "Object" and len(t) == 4
                and all(_str(t, k) == v for k, v in _get(m, "target").items()))

    def _resolution_choices(self, effects, kind) -> None:
        """0.3.56 (C# ResolutionChoiceO): every {"chosen": kind} has one earlier `choose` of its kind in the list;
        no kind twice."""
        lt, rc = _get(self.V, "lookTop"), _get(self.V, "resolutionChoice")
        seen: set = set()

        def nested(x, test) -> bool:
            if _kind(x) == "Array":
                return any(test(y) for y in x)
            return _kind(x) == "Object" and any(
                k not in ("ability", "abilities") and test(y) for k, y in x.items())

        def any_chosen(x) -> bool:
            return (_kind(x) == "Object" and "chosen" in x) or nested(x, any_chosen)

        def aimed(x) -> bool:
            if _kind(x) == "Object" and _str(x, "mode") == "target":
                return any_chosen(x)
            return nested(x, aimed)

        def unbound(x) -> bool:
            if _kind(x) == "Object" and len(x) == 1 and _str(x, "chosen") is not None:
                return x["chosen"] not in seen
            return nested(x, unbound)

        for e in effects:
            is_obj = _kind(e) == "Object"
            bad = aimed(e) or (unbound(e) and not (is_obj and _str(e, "node") == _str(lt, "node")
                                                   and _has(_get(lt, "entryChoiceKinds"), kind)))
            if not bad and is_obj and _str(e, "node") == _str(rc, "node"):
                c = _str(e, _str(rc, "field"))
                if c is not None:
                    bad = c in seen
                    seen.add(c)
            if bad:
                self._bad("Unimplemented")
                return

    def _list_word(self, node, t, kind):
        """A list effect's word: a spell's group (manifest spellGroups) is its `word`; a string is itself; a selector,
        its target word."""
        if kind == "spell" and self._spell_group(t, node):
            return _get(_get(self.V, "spellGroups"), "word")
        if self._destroy_group(t, node, kind):   # E9b
            return "group"
        if isinstance(t, str):
            return t
        if _kind(t) != "Object":
            return None
        zr = self._zr_on()
        if zr is not None:
            return self._zr_word(t, zr)
        w = self.word_of.get("target", {}).get(_canon(t))
        if w is None:
            return None
        tws = _prop(_prop(self.V, "targetWordsSince"), w)
        return None if tws is not _MISSING and int(str(tws).split(".")[1]) > self._minor else w

    def _effect_if(self, e, kind, true_list, spell_targets) -> None:
        """manifest effectIf: an effect's `if` in a list of these kinds only; each condition's required and forbidden
        fields; `is` with needsSpellTargets wants a spell with targets."""
        c = _prop(e, "if")
        if c is _MISSING or _kind(c) != "Object":
            return
        ei = _get(self.V, "effectIf")
        if not _has(_get(ei, "kinds"), kind) or (_flag(ei, "listOnly") and not true_list):
            self._bad("Unimplemented")
            return
        cs = _prop(_get(ei, "conditions"), _str(c, "condition") or "")
        if cs is _MISSING:
            self._bad("Structure")
            return
        if any(_prop(c, f) is _MISSING for f in _get(cs, "required")) or any(_prop(c, f) is not _MISSING for f in _get(cs, "forbidden")):
            self._bad("Structure")
            return
        if _flag(cs, "needsSpellTargets") and (kind != "spell" or spell_targets is None or spell_targets == "none"):
            self._bad("Constraint")

    def _dice_results(self, v, kind, owner) -> None:
        """manifest diceResults: a rollDice `results` table (the checker's order: the first failure decides)."""
        if _kind(v) != "Array" or len(v) == 0:
            self._bad("Structure")
            return
        dr = _get(self.V, "diceResults")
        if kind is None or not _has(_get(dr, "kinds"), kind):
            self._bad("Unimplemented")
            return
        sd = _prop(owner, "sides")
        sides = sd if _is_int32(sd) else 0
        cn = _prop(owner, "count")
        if _is_int32(cn) and cn > _get(dr, "maxDice"):
            self._bad("Unimplemented")
            return
        row_spec = _get(_get(_get(_get(_get(self.V, "effects"), "rollDice"), "slots"), "results"), "fields")
        ak = _get(_get(self.V, "abilityKinds"), kind)
        lsh = _get(_get(_get(self.V, "effectLists"), "shapes"), kind)
        ranges: list = []
        for row in v:
            if _kind(row) != "Object":
                self._bad("Structure")
                return
            if any(_prop(row_spec, k) is _MISSING for k in row):
                self._bad("Structure")
                return
            mn, ef = _prop(row, "min"), _prop(row, "effects")
            if not _is_int32(mn) or _kind(ef) != "Array":
                self._bad("Structure")
                return
            lo = mn
            mx = _prop(row, "max")
            hi_v = None if mx is _MISSING else (mx if _is_int32(mx) else -1)
            if lo < 1 or (hi_v is not None and hi_v < 1):
                self._bad("Parameter")
                return
            if hi_v is not None and hi_v < lo:
                self._bad("Constraint")
                return
            if lo > sides or (hi_v is not None and hi_v > sides):
                self._bad("Constraint")
                return
            hi = hi_v if hi_v is not None else 2**31 - 1
            if any(lo <= r1 and r0 <= hi for r0, r1 in ranges):
                self._bad("Constraint")
                return
            ranges.append((lo, hi))
            n = len(ef)
            if n == 0 or n > _get(dr, "maxRowEffects"):
                self._bad("Unimplemented")
                return
            for e in ef:
                node = _str(e, "node") if _kind(e) == "Object" else None
                if node is None:
                    self._bad("Structure")
                    return
                en = _prop(_get(self.V, "effects"), node)
                if en is _MISSING or not self._in_version(en):
                    self._bad("Vocabulary")
                    return
                if not _has(_get(ak, "effects"), node):
                    self._bad("Slot")
                    return
                b = len(self.bad)
                keep = self.last_word
                self._fields(e, _get(en, "slots"), kind, None, e, "node")
                self.last_word = keep
                if len(self.bad) != b:
                    return
                if node == "rollDice":
                    self._bad("Unimplemented")
                    return
                if any(k in ("ifYouDid", "ifYouDidNot", "if") and not _has(_get(dr, "rowFlags"), k) for k in e):
                    self._bad("Unimplemented")
                    return
                t = _prop(e, "target")
                w = self._list_word(node, t, kind) if t is not _MISSING else None
                lsince = _prop(_get(self.V, "effectLists"), "shapesSince")
                ls_since = _prop(lsince, f"{kind}:{node}.{w}")
                ls_since = _prop(lsince, f"{node}.{w}") if ls_since is _MISSING else ls_since
                listed = (w is not None and _has(lsh, f"{node}.{w}")
                          and not (ls_since is not _MISSING and int(str(ls_since).split(".")[1]) > self._minor))
                if w is None or (_str(dr, "rowTargets") == "none" and w.startswith("target")) or not listed:
                    self._bad("Unimplemented")
                    return
            self._computed_amounts(kind, ef, False)
            self._dice_result_amounts(ef, True)

    def _dice_result_amounts(self, effects, in_row) -> None:
        """manifest diceResults.amount (706.2): that amount kind needs a roll of one die before it in the same effects,
        or the table's row it is in."""
        dg = _prop(self.V, "destroyGroup")   # E9b: that amount kind needs an earlier destroy of a group
        if dg is not _MISSING and self._in_version(dg):
            did = False
            for e in effects:
                if _kind(e) != "Object":
                    continue
                if not did and any(_str(x, "kind") == _str(dg, "amount") for x in e.values()):
                    self._bad("Constraint")
                if _prop(e, "target") is not _MISSING and self._destroy_group(e["target"], _str(e, "node"), "triggered"):
                    did = True
        dr = _prop(self.V, "diceResults")
        if dr is _MISSING or not self._in_version(dr):
            return
        k = _get(dr, "amount")
        max_dice = _get(dr, "maxDice")

        def is_k(x) -> bool:
            return _kind(x) == "Object" and _str(x, "kind") == k

        rolled = in_row
        for e in effects:
            if _kind(e) != "Object":
                continue
            c = _prop(e, "if")
            uses = any(is_k(x) for x in e.values()) or (_kind(c) == "Object" and any(is_k(x) for x in c.values()))
            if uses and not rolled:
                self._bad("Constraint")
            if _str(e, "node") == "rollDice":
                cn = _prop(e, "count")
                rolled = not (_is_int32(cn) and cn > max_dice)
