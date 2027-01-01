"""Manifest oracle, one part. Effects: each one's own fields and where it may stand."""

from __future__ import annotations

import re

from .oracle_json import _MISSING, _also_slot, _canon, _flag, _get, _has, _kind, _prop, _str


class EffectRules:
    """Effects: each one's own fields and where it may stand. A part of `ManifestOracle` (`oracle_v06.py`), never used alone."""

    # ------------------------------------------------------------ effects
    def _effects(self, v, kind, owner) -> None:
        self._event_references(v, kind, owner)
        if _kind(v) != "Array":
            self._bad("Structure")
            return
        M, V = self.M, self.V
        ak = _get(_get(V, "abilityKinds"), kind)
        count = len(v)
        if count == 0:
            self._bad("Structure")
            return
        together = self._composed(v, kind, owner)   # D132 (manifest composedEffects)
        if together is not None:
            if not together:                      # two different targets
                self._bad("Unimplemented")
            return
        if self._grouped(v, kind, owner):         # D133 (manifest describedGroups)
            self._grouped_effect(v, kind, owner)
            return
        if self._described(v, kind, owner):       # D127 (manifest describedTargets)
            self._described_effect(v[0], kind, owner)
            return
        if self._ability_shape(v, kind, owner):   # E10 (manifest abilityShapes): judged whole
            return
        tam = _prop(V, "triggerAddManaNot")
        if kind == "triggered" and tam is not _MISSING \
                and any(_str(e, "node") == "addMana" and any(_has(tam, f) for f in e) for e in v):
            self._bad("Unimplemented")   # E10
        cte = _prop(V, "counterThenExile")   # E9b: whole, of exactly that trigger
        if cte is not _MISSING and self._in_version(cte) and _has(_get(cte, "kinds"), kind) \
                and _canon(v) == _canon(_get(cte, "effects")):
            tr = _prop(owner, "trigger")
            if tr is _MISSING or _canon(tr) != _canon(_get(cte, "trigger")):
                self._bad("Unimplemented")
            return
        if self._attach_then_reflexive(v, kind):  # 0.3.42 (manifest v06.attachThenReflexive): the pair is checked whole
            return
        imax = _prop(ak, "implementedEffectsMax")
        # 0.3.46 (manifest v06.effectLists): a spell's or triggered ability's list, each effect a listed node.word (checked per
        # effect below, with the spell targets its word needs); the count rules give way to the list's.
        el = _prop(V, "effectLists")
        lshapes = _prop(_prop(el, "shapes"), kind) if el is not _MISSING and self._in_version(el) else _MISSING
        # 0.3.51 (v0.35, E6b): lengths by MINOR (lengthsSince), and a one-effect spell of a `singles` shape is a list of one.
        is_list = lshapes is not _MISSING and (2 <= count <= self._list_max_at(el)
                                               or (count == 1 and ((self.as_mode and kind == "spell")
                                                                   or self._list_single(el, kind, v[0]))))
        lss = _prop(el, "shapesSince") if el is not _MISSING else _MISSING

        def l_shape(key) -> bool:
            if lshapes is _MISSING or not _has(lshapes, key):
                return False
            sv = _prop(lss, f"{kind}:{key}")   # 0.3.56: a per-kind entry wins
            sv = _prop(lss, key) if sv is _MISSING else sv
            return not (sv is not _MISSING and int(str(sv).split(".")[1]) > self._minor)

        true_list = is_list and all(
            _kind(x) == "Object" and _str(x, "node") is not None
            and self._effect_word(_str(x, "node"), x, kind) is not None
            and l_shape(f"{_str(x, 'node')}.{self._effect_word(_str(x, 'node'), x, kind)}") for x in v)
        if self.as_mode and kind == "spell" and not true_list:
            self._bad("Unimplemented")
            return
        tlm = self._on("triggerListTarget")     # one chosen target in a list (maxPerList)
        if true_list and kind == "triggered" and tlm is not None and sum(
                1 for x in v if self._effect_word(_str(x, "node"), x, kind) == _str(tlm, "word")) > _get(tlm, "maxPerList"):
            self._bad("Unimplemented")
        index = 0
        shared_seen: set = set()
        after_table = False
        list_words: list = []
        if is_list:
            pass
        elif count > _get(ak, "maxEffects"):
            self._bad("Constraint")
        elif (count > imax if imax is not _MISSING else count != _get(ak, "implementedEffects")) \
                and not (kind == "triggered" and self._declared_sequence(v)):  # 0.3.37: v06.triggerEffectSequences
            self._bad("Unimplemented")
        targeted = 0
        has_target = False
        saw_optional = False
        spell_targets = _str(owner, "targets")
        for e in v:
            if _kind(e) != "Object":
                self._bad("Structure")
                continue
            node = _str(e, "node")
            if node is None:
                self._bad("Structure")
                continue
            en = _prop(_get(V, "effects"), node)
            if en is _MISSING or not self._in_version(en):
                self._bad("Vocabulary")
                continue
            # 0.3.26 (manifest abilityKinds.<kind>.effectsSince): a node legal in this kind from a later MINOR is Slot before it.
            esv = _prop(_prop(ak, "effectsSince"), node)
            if (not _has(_get(ak, "effects"), node)
                    or (esv is not _MISSING and int(str(esv).split(".")[1]) > self._minor)):
                self._bad("Slot")
                continue
            if self._put_back(e, node, kind):   # 0.3.56 (E8b)
                continue
            if self._described_only(e, kind, node):   # D127
                self._bad("Unimplemented")
                continue
            before = len(self.bad)
            self.last_word = None
            self._fields(e, _get(en, "slots"), kind, None, e, "node")
            # 0.3.53 (manifest v06.triggerListTarget): the ability's one chosen target; in a list its word is `word`.
            ce = self._chosen_target(e, node) if kind == "triggered" and len(self.bad) == before else None
            if ce is not None:
                tl = _get(V, "triggerListTarget")
                if is_list:
                    self.last_word = _str(tl, "word") if self._trigger_list_target_ok(e, node, ce, tl) else None
                if is_list or _has(_get(tl, "singleNodes"), node):
                    has_target = True
            if kind == "spell" and is_list and node == "search" and self._e7a_on():
                self.last_word = _str(e, "library")                  # 0.3.53 (effectLists.searchTargets)
            # Review f4da175 F2: a search looks for cards and says once where they go (destination or destinations).
            if node == "search":
                sfo = _str(_prop(e, "filter"), "of")
                if (sfo is not None and sfo != "card") \
                        or (_prop(e, "destination") is not _MISSING) == (_prop(e, "destinations") is not _MISSING):
                    self._bad("Unimplemented")
            if node == "search" and _str(e, "library") == "targetController" and len(self.bad) == before \
                    and not (is_list and index > 0 and spell_targets is not None
                             and _has(_prop(el, "searchTargets"), spell_targets)):
                self._bad("Unimplemented")
            index += 1
            # 0.3.29 (manifest v06.optionalEffects): kinds implementing each flag; an `ifYouDid` needs an earlier `optional`.
            oe = _prop(V, "optionalEffects")
            if oe is not _MISSING:
                opt = _prop(e, "optional") is True
                iyd = _prop(e, "ifYouDid") is True
                iydn = _prop(e, "ifYouDidNot") is True
                oek = _get(oe, "kinds")

                def flag_ok(f, oek=oek, oe=oe) -> bool:
                    # 0.3.46 (kindsSince): more kinds from a later MINOR; a spell's flags only inside an effect list.
                    fk = _prop(oek, f)
                    if fk is not _MISSING and _has(fk, kind):
                        return True
                    ks = _prop(oe, "kindsSince")
                    return ks is not _MISSING and any(
                        int(x.split(".")[1]) <= self._minor and _prop(xv, f) is not _MISSING
                        and _has(_prop(xv, f), kind) and (kind != "spell" or is_list) for x, xv in ks.items())

                if opt and not flag_ok("optional"):
                    self._bad("Unimplemented")
                if iyd and not saw_optional:
                    self._bad("Constraint")
                elif iyd and not flag_ok("ifYouDid"):
                    self._bad("Unimplemented")
                if iydn and not saw_optional:
                    self._bad("Constraint")
                elif iydn and iyd:
                    self._bad("Constraint")
                elif iydn and not flag_ok("ifYouDidNot"):
                    self._bad("Unimplemented")
                if opt:
                    saw_optional = True
            # 0.3.37 (manifest v06.counterKindsImplemented, v06.effectSlotKinds): kinds a counter kind or an effect slot
            # is implemented in.
            ckv = _prop(_prop(V, "counterKindsImplemented"), _str(e, "kind")) if node == "addCounters" and \
                isinstance(_prop(e, "kind"), str) else _MISSING
            if ckv is not _MISSING and not _has(_get(ckv, "kinds"), kind or ""):
                self._bad("Unimplemented")
                continue
            if node == "addCounters" and isinstance(_prop(e, "kind"), str) and self._named_counter_on() \
                    and self._named_counter(_str(e, "kind")) is True \
                    and not _has(_get(_get(V, "namedCounters"), "kinds"), kind or ""):
                self._bad("Unimplemented")   # batch 7b
                continue
            eskn = _prop(_prop(V, "effectSlotKinds"), node)
            if eskn is not _MISSING and any(_prop(e, x) is not _MISSING and not _has(xv, kind or "")
                                            for x, xv in eskn.items()):
                self._bad("Unimplemented")
                continue
            # 0.3.56 (E8b): resolutionPayment, whenPaid, lookTop and resolutionChoice.grant.
            rp = self._on("resolutionPayment")
            if len(self.bad) == before and rp is not None and node == _str(rp, "node") \
                    and not (_flag(e, _str(rp, "needs"))
                             and re.search(_str(rp, "pattern"), _str(e, _str(rp, "field")) or "")):
                self._bad("Unimplemented")
                continue
            cf = self._on("castFree")            # D100
            if len(self.bad) == before and cf is not None and node == _str(cf, "node") and not (
                    _flag(e, _str(cf, "needs"))
                    and len({_prop(e, f) is not _MISSING for f in _get(cf, "together")}) == 1):
                self._bad("Unimplemented")
                continue
            wp = self._on("whenPaid")
            if is_list and len(self.bad) == before and wp is not None and node == _str(wp, "node") \
                    and not self._when_paid(e, wp) and not (
                        self._on("whenCreated") is not None
                        and _canon(e) == _canon(_get(self._on("whenCreated"), "whole"))):
                self._bad("Unimplemented")
                continue
            dax = self._on("delayedAfterExile")     # D99
            if len(self.bad) == before and dax is not None and node == _str(dax, "node") \
                    and not self._delayed_shape(e, dax):
                self._bad("Unimplemented")
                continue
            lt = self._on("lookTop")
            if len(self.bad) == before and lt is not None and node == _str(lt, "node"):
                tk = e["take"]
                if tk["upTo"] > _get(lt, "maxTake") or _str(tk["filter"], "of") != _str(lt, "of") \
                        or (_has(_get(lt, "restsOneCard"), _str(e, "rest")) and e["count"] > 1):
                    self._bad("Unimplemented")
                    continue
            rc = self._on("resolutionChoice")
            if len(self.bad) == before and rc is not None and node == _str(_get(rc, "grant"), "node"):
                g = _get(rc, "grant")
                chosen = _str(e, "keyword") == _str(g, "keyword")
                if chosen != (_prop(e, _str(g, "param")) is not _MISSING):
                    self._bad("Slot")
                    continue
                if chosen and (not is_list or _prop(e, "keywords") is not _MISSING):
                    self._bad("Unimplemented")
                    continue
            # 0.3.49 (manifest v06.zoneReturns): a zone return is judged whole; its later slots exist only there.
            zre = self._zr_on()
            if node == "moveZone" and len(self.bad) == before and zre is not None:
                zrv = self._zr_shape(e, kind, is_list, owner, v, zre)
                if zrv is not None:
                    if is_list:
                        list_words.append(self.last_word if zrv else None)
                    zt = _prop(e, "target")
                    if zrv and zt is not _MISSING and (self._zr_target_kind(zt, kind, e, zre) in ("graveyardCard", "exileUntil")
                                                       or self._zr_word(zt, zre) == self._zr_after_word(zre)):
                        has_target = True
                        zmt = _prop(ak, "maxTargetedEffects")
                        targeted += 1
                        if zmt is not _MISSING and targeted > zmt:
                            self._bad("Unimplemented")
                    continue
            if node == "moveZone" and len(self.bad) == before and zre is not None and (
                    _prop(e, "under") is not _MISSING or _prop(e, "until") is not _MISSING
                    or _prop(e, "delayUntil") is not _MISSING):
                self._bad("Unimplemented")
                continue
            # 0.3.27 (abilityKinds.<kind>.effectsImplementedSince): implemented only from a later MINOR is Unimplemented before it.
            eis = _prop(_prop(ak, "effectsImplementedSince"), node)
            if ((not is_list and not _has(_get(ak, "effectsImplemented"), node))   # 0.3.48: a list effect is judged by its listed shape
                    or (eis is not _MISSING and int(str(eis).split(".")[1]) > self._minor)):
                self._bad("Unimplemented")
                continue
            # 0.3.28 (manifest triggerTarget.implements): in those kinds, the node needs a chosen target
            # (triggerTarget's shape) in the named slot.
            tt = _prop(V, "triggerTarget")
            if tt is not _MISSING and kind is not None and _has(_get(tt, "kinds"), kind):
                tslot = _prop(_get(tt, "implements"), node)
                # 0.3.35 (C# alsoOk): or the implementsAlso slot holds the chosen target, the `with` slots their values.
                iaa = _prop(_prop(tt, "implementsAlso"), node)
                also_ok = (iaa is not _MISSING and _prop(e, str(_str(iaa, "slot"))) is not _MISSING
                           and self._trigger_target_shape(_prop(e, str(_str(iaa, "slot"))), tt)
                           and _also_slot(e, str(_str(iaa, "slot")), tt))
                also_ok = also_ok or self._attach_trigger_object(e, kind) is not None
                if tslot is not _MISSING and not (_prop(e, str(tslot)) is not _MISSING
                                                  and self._trigger_target_shape(_prop(e, str(tslot)), tt)) and not also_ok:
                    self._bad("Unimplemented")
                    continue
            if is_list:
                w = self._wordless(node)   # 0.3.56: `choose` and the like have no target
                list_words.append(None if len(self.bad) != before else (self.last_word if w is None else w))
            if len(self.bad) == before:
                self._effect_if(e, kind, true_list, spell_targets)   # 0.3.51 (manifest v06.effectIf)
            iyd2 = _prop(e, "ifYouDid") is True
            iydn2 = _prop(e, "ifYouDidNot") is True
            if len(self.bad) == before and after_table and ((iyd2 and self._after_table_forbids("ifYouDid"))
                                                            or (iydn2 and self._after_table_forbids("ifYouDidNot"))):
                self._bad("Constraint")                              # 0.3.51 (diceResults.afterTableForbids)
            after_table = node == "rollDice" and _prop(e, "results") is not _MISSING
            if len(self.bad) != before or self.last_word is None:
                continue
            w = self.last_word
            # C# line 430: an effect whose target word starts with "target" (targetCreature,
            # targetPlayer, ...) counts, once it has passed every check above; each one past
            # maxTargetedEffects is Unimplemented.
            tmax = _prop(ak, "maxTargetedEffects")
            # 0.3.51 (manifest effectLists.sameTargetSince): list effects naming the spell's `targets` word share its one target.
            sts = _prop(el, "sameTargetSince") if el is not _MISSING else _MISSING
            shares_target = False
            if true_list and kind == "spell" and sts is not _MISSING and int(str(sts).split(".")[1]) <= self._minor \
                    and w == spell_targets:
                shares_target = w in shared_seen
                shared_seen.add(w)
            if w.startswith("target") and not shares_target and tmax is not _MISSING:
                targeted += 1
                if targeted > tmax:
                    self._bad("Unimplemented")
            if is_list:
                shape = self._list_shape(el, lshapes, node, w, spell_targets)
            elif kind == "spell":
                want = spell_targets if spell_targets is not None else "none"
                shape = any(_str(t, "node") == node and _str(t, "target") == w and _str(t, "targets") == want
                            for t in _get(M, "spellTriples"))
            elif kind == "triggered":
                ws = _prop(_get(V, "triggerShapes"), node)
                # 0.3.30: triggerShapesSince["<node>.<word>"]: a word that joined a node's list at a later MINOR is
                # Constraint before it (C# line 623).
                tsv = _prop(_prop(V, "triggerShapesSince"), f"{node}.{w}")
                shape = (ws is not _MISSING and _has(ws, w)
                         and not (tsv is not _MISSING and int(str(tsv).split(".")[1]) > self._minor))
            elif kind == "activated":
                aws = _prop(_get(V, "activatedTargets"), node)
                shape = aws is not _MISSING and _has(aws, w)
            else:
                shape = True
            if not shape:
                self._bad("Constraint")
            if w.startswith("target"):
                has_target = True
        # 0.3.46: not every effect a listed shape: the ordinary count rules apply after all.
        if is_list and (len(list_words) != count or any(x is None for x in list_words)
                        or any(not l_shape(f"{_str(e, 'node')}.{lw}") for e, lw in zip(v, list_words))):
            if count > _get(ak, "maxEffects"):
                self._bad("Constraint")
            elif (count > imax if imax is not _MISSING else count != _get(ak, "implementedEffects")) \
                    and not (kind == "triggered" and self._declared_sequence(v)):
                # DECLARED DEVIATION from the relayed C# (O-31): its 0.3.46 fallback lacks the DeclaredSequence exemption its
                # first count rule has, which would refuse Celestial Armor / Genji Glove / Silver Shroud Costume that the real
                # 0.3.46 checker passes. Drop this exemption and test_declared_sequence_triggers_survive_the_effect_list_fallback fails.
                self._bad("Unimplemented")
        self._computed_amounts(kind, v, has_target or (spell_targets is not None and spell_targets != "none"))
        self._dice_result_amounts(v, False)   # 0.3.51 (manifest v06.diceResults.amount)
        rp = self._on("resolutionPayment")    # 0.3.56 (E8b)
        if rp is not None and sum(1 for x in v if _kind(x) == "Object"
                                  and _str(x, "node") == _str(rp, "node")) > _get(rp, "maxPerList"):
            self._bad("Unimplemented")
        cf = self._on("castFree")             # D100
        if cf is not None and sum(1 for x in v if _kind(x) == "Object"
                                  and _str(x, "node") == _str(cf, "node")) > _get(cf, "maxPerList"):
            self._bad("Unimplemented")
        if self._on("resolutionChoice") is not None:
            self._resolution_choices(v, kind)
        dal = self._on("delayedAfterExile")
        if dal is not None:                          # D99: an exile earlier in the list
            took = lone = False
            for e in v:
                took |= _str(e, "node") == _str(dal, "after")
                lone |= _str(e, "node") == _str(dal, "node") and not took
            if lone:
                self._bad("Unimplemented")
        wp = self._on("whenPaid")
        if is_list and wp is not None:        # a payment earlier in the list
            made = self._on("whenCreated")     # D105: right after the making of one such token

            def created(x) -> bool:
                if made is None or _kind(x) != "Object" or _str(x, "node") != _str(made, "node"):
                    return False
                cw = _prop(x, "when")
                return cw is not _MISSING and _prop(cw, _str(made, "when")) is not _MISSING

            for k, x in enumerate(v):
                if not created(x):
                    continue
                before = v[k - 1] if k else None
                ok = before is not None and _kind(before) == "Object" and _str(before, "node") == _str(made, "after") \
                    and _prop(before, "optional") is _MISSING
                if ok:
                    tc, ts = _prop(before, "count"), _prop(before, "subtypes")
                    ok = (tc is _MISSING or _canon(tc) == _canon(_get(made, "count"))) and ts is not _MISSING \
                        and _kind(ts) == "Array" and _str(made, "subtype") in ts
                if not ok:
                    self._bad("Unimplemented")
            nodes = [_str(x, "node") if _kind(x) == "Object" and not created(x) else None for x in v]
            after = _str(wp, "after")
            if _str(wp, "node") in nodes and (after not in nodes or nodes.index(after) > nodes.index(_str(wp, "node"))):
                self._bad("Unimplemented")

    def _effect_word(self, node, e, kind):
        """A whole effect's list word: a triggered chosen target's, a search's `library`, else its target's."""
        w = self._wordless(node)                              # 0.3.56 (E8b)
        if w is not None:
            return w
        if self._e7a_on():
            if kind == "spell" and node == "search":
                return _str(e, "library")
            if kind == "triggered":
                t = self._chosen_target(e, node)
                if t is not None:
                    tl = self.V["triggerListTarget"]
                    return _str(tl, "word") if self._trigger_list_target_ok(e, node, t, tl) else None
        x = _prop(e, "target")
        return None if x is _MISSING else self._list_word(node, x, kind)

    def _on(self, key):
        """The v06.<key> entry when the file's version has it, else None."""
        e = _prop(self.V, key)
        return e if e is not _MISSING and self._in_version(e) else None

    def _wordless(self, node):
        """0.3.56 (C# Wordless): the list word of a node without a target (resolutionChoice, lookTop, ...), or None."""
        for k in ("resolutionChoice", "lookTop", "resolutionPayment", "whenPaid", "delayedAfterExile"):
            m = self._on(k)
            if m is not None and node == _str(m, "node"):
                return _str(m, "word")
        return None
