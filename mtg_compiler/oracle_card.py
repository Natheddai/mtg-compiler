"""Manifest oracle, one part. Card level: types, faces, casts and enchanting."""

from __future__ import annotations

import copy
import re

from .version import dsl_at_least
from .oracle_json import _MISSING, _fields_text, _flag, _get, _has, _is_int32, _kind, _prop, _str, _unchosen


class CardRules:
    """Card level: types, faces, casts and enchanting. A part of `ManifestOracle` (`oracle_v06.py`), never used alone."""

    # ------------------------------------------------------------ card
    def _attach_only_to(self, c) -> None:
        """D103 (manifest `v06.attachOnlyTo`): a selector of these word lists, on a card with the subtype."""
        aos = self._on("attachOnlyTo")
        if aos is None:
            return
        ao = _prop(c, _str(aos, "field"))
        if ao is _MISSING:
            return
        if _kind(ao) != "Object":
            self._bad("Structure")
            return
        sub = _prop(c, "subtypes")
        if not (_kind(sub) == "Array" and all(isinstance(x, str) for x in sub) and _has(sub, _str(aos, "cardSubtype"))):
            self._bad("Constraint")
            return

        def known(name, t) -> bool:
            if name == "types":
                return _has(_get(self.M, "cardTypes"), t)
            if name == "supertypes":
                return _has(_get(self.M, "supertypes"), t)
            return _has(self._subtypes, t)

        if _str(ao, "of") != _str(aos, "of") or len(ao) < 2 or not all(
                k == "of" or (_has(_get(aos, "lists"), k) and _kind(v) == "Array"
                              and all(isinstance(t, str) and known(k, t) for t in v)) for k, v in ao.items()):
            self._bad("Unimplemented")

    def _saga_card(self, c):
        """D118 (manifest v06.sagas): a Saga is judged as the card in which each chapter is `judgedAs` with its
        effects, and without the Saga subtype. None: refused here."""
        m = self._on("sagas")
        if m is None or _kind(c) != "Object":
            return c

        def chapter(a) -> bool:
            return _kind(a) == "Object" and _str(a, "kind") == _str(m, "kind")

        def is_saga(x) -> bool:
            return isinstance(x, str) and self._norm_sub(x) == _str(m, "subtype")

        st, ab = _prop(c, "subtypes"), _prop(c, "abilities")
        saga = st is not _MISSING and _kind(st) == "Array" and any(is_saga(x) for x in st)
        abs_ = ab if ab is not _MISSING and _kind(ab) == "Array" else []
        if not saga and not any(chapter(a) for a in abs_):
            return c

        def no(cause):
            self._bad(cause)
            return None

        if not saga:
            return no("Constraint")
        if not any(chapter(a) for a in abs_):
            return no("Unimplemented")
        flat, expected = [], _get(m, "firstChapter")
        for a in abs_:
            if not chapter(a):
                flat.append(a)
                continue
            if any(not _has(_get(m, "fields"), f) for f in a):
                return no("Structure")
            ns, ef = _prop(a, _str(m, "numbers")), _prop(a, "effects")
            if ns is _MISSING or _kind(ns) != "Array" or len(ns) == 0:
                return no("Structure")
            if ef is _MISSING or _kind(ef) != "Array":
                return no("Structure")
            for n in ns:
                if not _is_int32(n) or n != expected:
                    return no("Parameter")
                expected += 1
            judged = copy.deepcopy(_get(m, "judgedAs"))
            judged["effects"] = copy.deepcopy(ef)
            flat.append(judged)
        return {**c, "abilities": flat, "subtypes": [x for x in st if not is_saga(x)]}

    def _class_card(self, c):
        """D109 (manifest v06.classLevels): a Class is judged as the card with the abilities of every level, each level
        bar replaced by `judgedAs` with its cost, and without the Class subtype. None: refused here."""
        m = self._on("classLevels")
        if m is None or _kind(c) != "Object":
            return c

        def bar(a) -> bool:
            return _kind(a) == "Object" and _str(a, "kind") == _str(m, "kind")

        def is_class(x) -> bool:
            return isinstance(x, str) and self._norm_sub(x) == _str(m, "subtype")

        st, ab = _prop(c, "subtypes"), _prop(c, "abilities")
        cls = st is not _MISSING and _kind(st) == "Array" and any(is_class(x) for x in st)
        abs_ = ab if ab is not _MISSING and _kind(ab) == "Array" else []
        if not cls and not any(bar(a) for a in abs_):
            return c
        if not cls:
            self._bad("Constraint")
            return None
        if not any(bar(a) for a in abs_):
            self._bad("Unimplemented")
            return None

        def no(cause):
            self._bad(cause)
            return None

        flat, level, under = [], _get(m, "firstLevel"), False
        for a in abs_:
            if not bar(a):
                if under:
                    return no("Structure")
                flat.append(a)
                continue
            under = True
            if any(not _has(_get(m, "fields"), f) for f in a):
                return no("Structure")
            lv = _prop(a, "level")
            if lv is _MISSING or not _is_int32(lv) or lv != level:
                return no("Parameter")
            level += 1
            cost, lst = _str(a, "cost"), _prop(a, "abilities")
            if cost is None or lst is _MISSING or _kind(lst) != "Array" or len(lst) == 0:
                return no("Structure")
            judged = copy.deepcopy(_get(m, "judgedAs"))
            for co in judged["costs"]:
                if co.get("amount") == "$cost":
                    co["amount"] = cost
            flat.append(judged)
            for u in lst:
                uk = _str(u, "kind") if _kind(u) == "Object" else None
                if uk is None or not _has(_get(m, "kinds"), uk) \
                        or any(_prop(u, f) is not _MISSING for f in _get(m, "notUnder")) \
                        or (uk == "static" and _str(u, "duration") != _str(m, "staticDuration")):
                    return no("Unimplemented")
                flat.append(u)
        out = dict(c)
        out["abilities"] = flat
        out["subtypes"] = [x for x in st if not is_class(x)]
        return out

    def _card_needs(self, c) -> None:
        """D110 (manifest v06.cardNeeds): this ability only on a card with that one."""
        cn, abs_ = self._on("cardNeeds"), _prop(c, "abilities")
        if cn is None or abs_ is _MISSING or _kind(abs_) != "Array":
            return

        def has(what, name) -> bool:
            for a in abs_:
                if _kind(a) != "Object":
                    continue
                if what == "static":
                    if _str(a, "static") == name:
                        return True
                    continue
                ef = _prop(a, "effects")
                if ef is _MISSING:
                    continue
                sh = [x for x in _get(_get(self.V, "abilityShapes"), "shapes") if _str(x, "name") == name]
                if _str(a, "kind") == _str(sh[0], "kind") and self._fits(_get(sh[0], "effects"), ef, ef):
                    return True
            return False

        for n in _get(cn, "needs"):
            what = "static" if _str(n, "static") is not None else "shape"
            if has(what, _str(n, what)) and not has(what, _str(n, "withStatic" if what == "static" else "withShape")):
                self._bad("Unimplemented")

    def _planeswalker_ok(self, c, pw, types) -> bool:
        """D107: the type and its number go together; a loyalty cost is the one cost of an activated ability such a card
        has itself, without the fields named."""
        field, cost = _str(pw, "field"), _str(pw, "cost")
        one, n = types is not None and _str(pw, "type") in types, _prop(c, field)
        has = n is not _MISSING
        if one != has or (has and not (_is_int32(n) and n >= _get(pw, "loyaltyMin"))):
            return False

        def costs(a) -> bool:
            cs = _prop(a, "costs") if _kind(a) == "Object" else _MISSING
            return cs is not _MISSING and _kind(cs) == "Array" and any(
                _kind(k) == "Object" and _str(k, "cost") == cost for k in cs)

        abs_ = _prop(c, "abilities")
        if abs_ is _MISSING or _kind(abs_) != "Array":
            return True
        return all(not (_prop(a, "ability") is not _MISSING and costs(_prop(a, "ability")))
                   and (not costs(a) or (one and _str(a, "kind") == "activated" and len(a["costs"]) == 1
                                         and not any(_prop(a, f) is not _MISSING for f in _get(pw, "costNotWith"))))
                   for a in abs_ if _kind(a) == "Object")

    def _card(self, c) -> None:
        M = self.M
        c = self._class_card(c)
        if c is None:
            return
        c = self._saga_card(c)
        if c is None:
            return
        if _kind(c) == "Object":
            self._card_needs(c)
        if _kind(c) != "Object":
            self._bad("Structure")
            return
        card_types = _get(M, "cardTypes")
        types = self._strings(c, "types", True)
        if types is not None:
            if len(types) == 0:
                self._bad("Structure")
            pws = self._on("planeswalkers")     # D107: one more card type from its version on

            def known(t) -> bool:
                return _has(card_types, t) or (pws is not None and _str(pws, "type") == t)

            for t in types:
                if not known(t):
                    self._bad("Vocabulary")
                    self.details.append(f"type {t!r} is not in the manifest's cardTypes")
            if types and all(known(t) for t in types):
                self._type_set(types)
        # 0.3.6: a plain Enchantment is loadable; these subtypes (Aura, Saga, ...) are not. The key is
        # absent from older manifests, which list no Enchantment type either. The reference C# reads it
        # from the manifest root (`M.GetProperty`), but the 0.3.6 manifest carries it under `v06`; read
        # `v06` first and the root second (finding in reports/ for 0.3.6).
        unimpl = _prop(self.V, "unimplementedSubtypes")
        if unimpl is _MISSING:
            unimpl = _prop(M, "unimplementedSubtypes")
        if types is not None and "Enchantment" in types and unimpl is not _MISSING:
            for s in self._strings(c, "subtypes", False) or []:
                since = _prop(self.V, "subtypesImplementedSince")
                if _has(unimpl, self._norm_sub(s)) and not (since is not _MISSING
                                                            and _prop(since, self._norm_sub(s)) is not _MISSING
                                                            and self._since(_prop(since, self._norm_sub(s)))):
                    self._bad("Unimplemented")
        for s in self._strings(c, "supertypes", False) or []:
            since = _prop(_prop(self.V, "cardSupertypesSince"), s)
            if not _has(_get(M, "supertypes"), s) and (since is _MISSING or not self._since(since)):
                self._bad("Vocabulary")
        for s in self._strings(c, "subtypes", False) or []:
            if not _has(self._subtypes, self._norm_sub(s)):
                self._bad("Vocabulary")
        for k in self._strings(c, "keywords", False) or []:
            kn = k.lower().replace("-", "_")
            # 0.3.37 (H3; manifest keywordsSince): a keyword legal from a later MINOR is Vocabulary before it (from 0.6).
            ksv = _prop(_prop(M, "keywordsSince"), kn)
            if not _has(_get(M, "keywords"), kn) or (
                    self._minor >= 6 and ksv is not _MISSING and int(str(ksv).split(".")[1]) > self._minor):
                self._bad("Vocabulary")
        lay = _prop(c, "layout")
        if lay is not _MISSING:
            if not isinstance(lay, str):
                self._bad("Structure")
            elif not _has(_get(M, "layouts"), lay):
                self._bad("Unimplemented" if _has(_get(M, "layoutsDefinedNotImplemented"), lay) else "Vocabulary")
            else:
                # 0.3.13: the adventure layout is implemented from the adventure spec's `since`.
                adv = _prop(self.V, "adventure")
                pre = _prop(self.V, "prepare")
                if adv is not _MISSING and _str(adv, "layout") == lay and not self._in_version(adv):
                    self._bad("Unimplemented")
                elif pre is not _MISSING and _str(pre, "layout") == lay and not self._in_version(pre):
                    self._bad("Vocabulary")          # D119: unknown to the older schemas
                else:
                    # 0.3.38: the dfc layout is implemented from the dfc spec's `since`.
                    dfc = _prop(self.V, "dfc")
                    if dfc is not _MISSING and _str(dfc, "layout") == lay and not self._in_version(dfc):
                        self._bad("Unimplemented")
        # C# line 102: unknown card keys after layout. The C# requires cardFields;
        # here a manifest without it (before 0.3.3) skips the check.
        fields = _prop(self.V, "cardFields")
        if fields is not _MISSING:
            # 0.3.13: `cardFieldsSince` makes a field unknown in a file from before its MINOR.
            since = _prop(self.V, "cardFieldsSince")
            for k in c:
                newer = since is not _MISSING and k in since and not dsl_at_least(self.dsl, str(since[k]))
                if not _has(fields, k) or newer:
                    self._bad("Structure")
        self._attach_only_to(c)
        for k in _get(M, "unsupportedCardKeys"):
            if _prop(c, k) is not _MISSING:
                self._bad("Unimplemented")
        self._mana_cost_symbols(c)
        self._printed_colors(c)
        alts, alt = _prop(self.V, "alternativeCost"), _prop(c, "alternativeCost")   # E9a
        if alts is not _MISSING and self._in_version(alts) and alt is not _MISSING:
            if _kind(alt) != "Object":
                self._bad("Structure")
            elif len(alt) != 2 or _str(alt, "mana") != _str(alts, "mana") or _prop(alt, "if") is _MISSING \
                    or _fields_text(alt["if"]) != _fields_text(_get(alts, "if")):
                self._bad("Unimplemented")
        snk, sneak = _prop(self.V, "sneak"), _prop(c, "sneak")   # D114 (manifest v06.sneak)
        if snk is not _MISSING and self._in_version(snk) and sneak is not _MISSING:
            if _kind(sneak) != "String":
                self._bad("Structure")
            elif not re.search(_get(snk, "manaPattern"), sneak) \
                    or any(_prop(c, f) is not _MISSING for f in _get(snk, "notBeside")) \
                    or not (_kind(types) == "Array" and _has(types, _str(snk, "type"))):
                self._bad("Unimplemented")
        # 0.3.21: the card's self cost modifier (manifest `v06.selfCostModifier`), from its `since`.
        scs = _prop(self.V, "selfCostModifier")
        scm = _prop(c, "costModifier")
        if scs is not _MISSING and self._in_version(scs) and scm is not _MISSING:
            if _kind(scm) != "Object":
                self._bad("Structure")
            else:
                self._fields(scm, _get(scs, "fields"), "costModifier", None, scm, None)
                self._cost_modifier_rules(scm, True)
        self._constraints("card", c)
        pw = self._on("planeswalkers")     # D107
        if pw is not None and not self._planeswalker_ok(c, pw, types):
            self._bad("Unimplemented")
        wards = 0
        abs_ = _prop(c, "abilities")
        if abs_ is not _MISSING:
            if _kind(abs_) != "Array":
                self._bad("Structure")
            else:
                for a in abs_:
                    if _str(a, "kind") == "ward":
                        wards += 1
                    self._ability(a, 0)
        if wards > _get(_get(M, "ward"), "maxPerCard"):
            self._bad("Unimplemented")
        cw = _prop(_prop(M, "entryReplacements"), "chooseWord")     # D99
        if cw is not _MISSING and self._since(_get(cw, "since")) and not self._chosen_words(c, cw):
            self._bad("Unimplemented")
        self._not_also_on_entry(c)
        sp = _prop(c, "spell")
        if sp is not _MISSING:
            if _kind(sp) != "Object":
                self._bad("Structure")
            else:
                self._body(sp, "spell")
        self._mana_cost(c)
        self._adventure(c, types or [])
        self._prepare(c, types or [])
        self._enchant(c)
        chosen = _prop(_prop(_prop(self.V, "selector"), "chosen"), "needsChoice")   # E9a (607.2d)
        if not self.bad and chosen is True and _unchosen(c):
            self._bad("Constraint")

    def _printed_colors(self, c) -> None:
        """0.3.22 (C# Card, manifest `v06.printedColors.colorsSince`): the colour indicator `colors` is an array
        of strings (Structure), non-empty with no colour twice (Parameter), each a colour (Vocabulary)."""
        spec = _prop(self.V, "printedColors")
        if spec is _MISSING:
            return
        since = _prop(spec, "colorsSince")
        ci = _prop(c, "colors")
        if since is _MISSING or ci is _MISSING or not dsl_at_least(self.dsl, str(since)):
            return
        if _kind(ci) != "Array" or any(not isinstance(x, str) for x in ci):
            self._bad("Structure")
            return
        if len(ci) == 0:
            self._bad("Parameter")
        for x in ci:
            if x not in ("B", "G", "R", "U", "W"):
                self._bad("Vocabulary")
        if len(set(ci)) != len(ci):
            self._bad("Parameter")

    def _adventure(self, c, types) -> None:
        """0.3.13 (CR 716, C# Adventure): the card field and the layout go together; the card is a nonland
        permanent card; the object has only `fields`, all of `required`, types one of `types`, subtypes
        exactly `subtypes`, and a spell."""
        spec = _prop(self.V, "adventure")
        if spec is _MISSING or not self._in_version(spec):
            return
        layout_adventure = _str(c, "layout") == _str(spec, "layout")
        a = _prop(c, "adventure")
        if a is _MISSING:
            if layout_adventure:
                self._bad("Structure")
            return
        if not layout_adventure:
            self._bad("Structure")
        if any(_has(_get(spec, "types"), t) for t in types):
            self._bad("Structure")
        elif "Land" in types:
            self._bad("Unimplemented")
        if _kind(a) != "Object":
            self._bad("Structure")
            return
        self._mana_cost_symbols(a)
        for key in a:
            if not _has(_get(spec, "fields"), key):
                self._bad("Structure")
        for key in _get(spec, "required"):
            if key not in a:
                self._bad("Structure")
        for key in ("name", "manaCost", "text"):
            if key in a and not isinstance(a[key], str):
                self._bad("Structure")
        self._mana_cost(a)
        if "types" in a:
            own = self._strings(a, "types", True)
            if own is not None and not (len(own) == 1 and _has(_get(spec, "types"), own[0])):
                self._bad("Structure")
        if "subtypes" in a:
            subtypes = self._strings(a, "subtypes", True)
            if subtypes is not None and subtypes != _get(spec, "subtypes"):
                self._bad("Structure")
        if "spell" in a:
            if _kind(a["spell"]) != "Object":
                self._bad("Structure")
            else:
                self._body(a["spell"], "spell")

    def _prepare(self, c, types) -> None:
        """D119 (CR 723, manifest v06.prepare): the card field and the layout go together; the card has one of
        `cardTypes` and none of `notCardTypes`; the object has only `fields`, all of `required`, types one of
        `types`, no `notCostSymbol` in its cost, and a spell."""
        spec = _prop(self.V, "prepare")
        if spec is _MISSING or not self._in_version(spec):
            return
        layout = _str(c, "layout") == _str(spec, "layout")
        a = _prop(c, "prepare")
        if a is _MISSING:
            if layout:
                self._bad("Structure")
            return
        if not layout:
            self._bad("Structure")
        if not any(_has(_get(spec, "cardTypes"), t) for t in types) \
                or any(_has(_get(spec, "notCardTypes"), t) for t in types):
            self._bad("Unimplemented")
        if _kind(a) != "Object":
            self._bad("Structure")
            return
        self._mana_cost_symbols(a)
        for key in a:
            if not _has(_get(spec, "fields"), key):
                self._bad("Structure")
        for key in _get(spec, "required"):
            if key not in a:
                self._bad("Structure")
        for key in ("name", "manaCost", "text"):
            if key in a and not isinstance(a[key], str):
                self._bad("Structure")
        cost = _str(a, "manaCost")
        if cost is not None and _str(spec, "notCostSymbol") in cost:
            self._bad("Unimplemented")
        if "types" in a:
            own = self._strings(a, "types", True)
            if own is not None and not (len(own) == 1 and _has(_get(spec, "types"), own[0])):
                self._bad("Structure")
        if "spell" in a:
            if _kind(a["spell"]) != "Object":
                self._bad("Structure")
            else:
                self._body(a["spell"], "spell")

    def _strings(self, o, n, required):
        a = _prop(o, n)
        if a is _MISSING:
            if required:
                self._bad("Structure")
            return None if required else []
        if _kind(a) != "Array":
            self._bad("Structure")
            return None
        out = []
        for e in a:
            if not isinstance(e, str):
                self._bad("Structure")
            else:
                out.append(e)
        return out

    def _legend_group(self, owner, v) -> bool:
        """D104 (manifest v06.legendRuleAffected): the one form of these nodes' `affected`."""
        lg = self._on("legendRuleAffected")
        n = _str(owner, "static")
        return lg is not None and n is not None and _has(_get(lg, "nodes"), n) and _kind(v) == "Object" \
            and all(_str(v, f) == _str(lg, f) for f in ("of", "mode", "controller")) and all(
                f in ("of", "mode", "controller") or (_has(_get(lg, "optional"), f) and (
                    isinstance(x, bool) or (_kind(x) == "Array" and len(x) > 0 and all(isinstance(t, str) for t in x))))
                for f, x in v.items())

    # ------------------------------------------------------------ modes (C# Modes)
    def _cast_ways(self, c) -> bool:
        """D101 (manifest `v06.castWays`): a spell with `overload` or `flashback` is judged as the card without it, and an
        overloaded one once more with "each" for "target". False: neither, or an older file."""
        w = _prop(self.V, "castWays")
        if w is _MISSING or not self._in_version(w) or _kind(c) != "Object":
            return False
        sp = _prop(c, "spell")
        if sp is _MISSING or _kind(sp) != "Object":
            return False
        has = [f for f in _get(w, "fields") if f in sp]
        if not has:
            return False
        if len(has) > _get(w, "perCard") or any(f in sp for f in _get(w, "notBeside")) \
                or "{X}" in (_str(c, "manaCost") or ""):
            self._bad("Unimplemented")
            return True
        ty = _prop(c, "types")
        if not (ty is not _MISSING and _kind(ty) == "Array"
                and any(isinstance(t, str) and _has(_get(w, "types"), t) for t in ty)):
            self._bad("Structure")
            return True

        def mana(v):
            if not isinstance(v, str):
                return "Structure"
            return None if re.search(_str(w, "manaPattern"), v) else "Unimplemented"

        def copied():
            o = copy.deepcopy(c)
            del o["spell"][has[0]]
            return o

        judged = [(copied(), False)]
        cost = sp[has[0]]
        if has[0] == "overload":
            why = mana(cost)
            if why:
                self._bad(why)
                return True
            how, o, n = _get(w, "overloaded"), copied(), 0
            fx = o["spell"].get("effects")
            for e in fx if isinstance(fx, list) else []:
                t = e.get("target") if isinstance(e, dict) else None
                if isinstance(t, dict) and t.get(_str(how, "without")) is None and t.get("mode") == _str(how, "was"):
                    t["mode"] = _str(how, "mode")
                    n += 1
            if n == 0:
                self._bad("Unimplemented")
                return True
            o["spell"]["targets"] = _str(how, "targets")
            judged.append((o, True))
        else:
            rule = _get(w, "tap")
            if _kind(cost) != "Object" or len(cost) != 1:
                self._bad("Structure")
                return True
            (name, value), = cost.items()

            def words(v, ok) -> bool:
                return isinstance(v, list) and len(v) > 0 and all(isinstance(x, str) and ok(x) for x in v)

            def fits(f, v) -> bool:
                if f in ("of", "controller"):
                    return True
                if f == "types":
                    return words(v, lambda x: _has(_get(self.M, "cardTypes"), x))
                if f == "colors":
                    return words(v, lambda x: len(x) == 1 and x in "WUBRG")
                return words(v, lambda x: len(x) > 0)

            kw = _prop(c, "keywords")
            tap = name == "tap" and _kind(value) == "Object" and _str(value, "of") == _str(rule, "of") \
                and _str(value, "controller") == _str(rule, "controller") \
                and all(_has(_get(rule, "fields"), f) and fits(f, v) for f, v in value.items()) \
                and not (kw is not _MISSING and _kind(kw) == "Array"
                         and any(isinstance(k, str) and _has(_get(rule, "notKeywords"), k) for k in kw))
            if not (name == "mana" and mana(value) is None) and not tap:
                self._bad("Unimplemented")
                return True
        for card, mode in judged:
            from .oracle_v06 import ManifestOracle   # imported late: it is built from this part
            one = ManifestOracle(self.M)
            one.dsl, one.details, one.as_mode, one.bad = self.dsl, self.details, mode, []
            one.last_word = None
            if (mode or not one._modes(card)) and not one._dfc(card):
                one._card(card)
            one._x_amounts(card)
            self.bad += one.bad
        return True

    def _enchant(self, c) -> None:
        """D98 (manifest `v06.enchant`): an Aura and its one enchant ability."""
        spec = _prop(self.V, "enchant")
        if spec is _MISSING or not self._in_version(spec) or _kind(c) != "Object":
            return
        word, field, sub = _str(spec, "keyword"), _str(spec, "field"), _str(spec, "subtype")

        def has_in(o, key, x) -> bool:
            listed = _prop(o, key)
            return listed is not _MISSING and _kind(listed) == "Array" and x in [e for e in listed if isinstance(e, str)]

        everywhere = 0

        def walk(x) -> None:
            nonlocal everywhere
            if _kind(x) == "Array":
                for e in x:
                    walk(e)
            if _kind(x) != "Object":
                return
            if _str(x, "kind") == "keyword":
                it = _str(x, "keyword") == word
                everywhere += it
                if (field in x) != it:
                    self._bad("Slot")
                if it and any(f in x for f in _get(spec, "withoutFields")):
                    self._bad("Slot")
            for name, key in _get(spec, "notMadeBy").items():
                if (_str(x, "node") == name or _str(x, "static") == name) and has_in(x, key, sub):
                    self._bad("Unimplemented")
            for v in x.values():
                walk(v)

        walk(c)
        own = self._own_enchants(c, word)
        if _flag(spec, "ownAbilitiesOnly") and everywhere != len(own):
            self._bad("Unimplemented")
        aura = has_in(c, "types", _str(spec, "type")) and has_in(c, "subtypes", sub)
        if aura != bool(own):
            self._bad("Constraint")
        if len(own) > _get(spec, "maxPerCard"):
            self._bad("Unimplemented")
        if not aura:
            return
        if any(has_in(c, "types", x) for x in _get(spec, "notWithTypes")):
            self._bad("Unimplemented")
        if _str(c, "layout") is not None and _has(_get(spec, "notWithLayouts"), _str(c, "layout")):
            self._bad("Unimplemented")
        htc = _get(spec, "hostTypesChange")
        for e in own:
            sel = _prop(e, field)
            if sel is not _MISSING and _kind(sel) == "Object":
                if _str(sel, "of") != _str(spec, "of"):
                    self._bad("Unimplemented")
                if not has_in(sel, "types", _str(htc, "needsType")) and any(
                        _str(a, "static") == _str(htc, "static") and _str(_prop(a, "affected"), "relation") == "host"
                        for a in c["abilities"]):
                    self._bad("Unimplemented")

    @staticmethod
    def _own_enchants(c, word) -> list:
        abs_ = _prop(c, "abilities")
        if abs_ is _MISSING or _kind(abs_) != "Array":
            return []
        return [a for a in abs_ if _str(a, "kind") == "keyword" and _str(a, "keyword") == word]

    def _dfc(self, c) -> bool:
        """0.3.38 (C# Dfc; manifest `v06.dfc`, since 0.27): a dfc card's shape, then each face judged as a card. False:
        not a dfc card here."""
        spec = _prop(self.V, "dfc")
        if spec is _MISSING or not self._in_version(spec) or _kind(c) != "Object" or _str(c, "layout") != _str(spec, "layout"):
            return False
        if any(not _has(_get(spec, "cardFields"), k) for k in c) \
                or any(_prop(c, r) is _MISSING for r in _get(spec, "required")) \
                or _str(c, "id") is None or _str(c, "oracleId") is None:
            self._bad("Structure")
            return True
        faces = c["faces"]
        ens = _prop(self.V, "enchant")                               # D98
        if ens is not _MISSING and self._in_version(ens) and _has(_get(ens, "notWithLayouts"), _str(spec, "layout")) \
                and _kind(faces) == "Array" and any(self._own_enchants(f, _str(ens, "keyword")) for f in faces):
            self._bad("Unimplemented")
        sgs = self._on("sagas")                                      # D118
        if sgs is not None and not _flag(sgs, "dfcFace") and _kind(faces) == "Array" and any(
                _kind(_prop(f, "subtypes")) == "Array"
                and any(isinstance(s, str) and self._norm_sub(s) == _str(sgs, "subtype") for s in f["subtypes"])
                or _kind(_prop(f, "abilities")) == "Array"
                and any(_str(a, "kind") == _str(sgs, "kind") for a in f["abilities"])
                for f in faces if _kind(f) == "Object"):
            self._bad("Unimplemented")
        pws = self._on("planeswalkers")                              # D107
        if pws is not None and not _flag(pws, "dfcFace") and _kind(faces) == "Array" and any(
                _kind(_prop(f, "types")) == "Array" and _has(f["types"], _str(pws, "type")) for f in faces
                if _kind(f) == "Object" and _prop(f, "types") is not _MISSING):
            self._bad("Unimplemented")
        if _kind(faces) != "Array" or len(faces) != _get(spec, "faces") or any(_kind(f) != "Object" for f in faces):
            self._bad("Structure")
            return True
        if any(_prop(f, k) is not _MISSING for f in faces for k in _get(spec, "faceForbidden")):
            self._bad("Structure")
            return True
        if _get(spec, "backManaCost") is False and _prop(faces[1], "manaCost") is not _MISSING:
            self._bad("Structure")
            return True
        front, back = copy.deepcopy(faces[0]), copy.deepcopy(faces[1])
        front["id"], front["oracleId"] = c["id"], c["oracleId"]
        if _prop(c, "colorIdentity") is not _MISSING:
            front["colorIdentity"] = copy.deepcopy(c["colorIdentity"])
        sfx = str(_get(spec, "backIdSuffix"))
        back["id"], back["oracleId"], back["manaCost"] = c["id"] + sfx, c["oracleId"] + sfx, ""
        for face in (front, back):
            self._card(face)
        return True
