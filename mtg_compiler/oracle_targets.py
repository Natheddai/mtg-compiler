"""Manifest oracle, one part. Selectors and targets."""

from __future__ import annotations

import json

from .oracle_json import (
    OracleManifestError, _MISSING, _also_slot, _canon, _get, _has, _is_int32, _is_white, _kind, _prop, _same, _str)


class TargetRules:
    """Selectors and targets. A part of `ManifestOracle` (`oracle_v06.py`), never used alone."""

    # ------------------------------------------------------------ selector
    def _mode_target(self, v, owner, kind) -> bool:
        """0.3.38 (C# ModeTarget; manifest `v06.eachTarget` / `randomTarget`): ``v`` is that spec's selector (of, mode,
        fields) on one of its nodes for this ability kind, from its `since`."""
        node = _str(owner, "node")
        for key in ("eachTarget", "randomTarget", "chosenObjects"):  # 0.3.48: chosenObjects (608.2c), its `destinations` too
            sp = _prop(self.V, key)
            if sp is _MISSING or not self._in_version(sp) or node is None:
                continue
            kinds = _prop(_get(sp, "nodes"), node)
            if kinds is _MISSING or not _has(kinds, kind):
                continue
            dests = _prop(sp, "destinations")
            if dests is not _MISSING and not (_str(owner, "destination") is not None and _has(dests, _str(owner, "destination"))):
                continue
            if _str(v, "of") == _str(sp, "of") and _str(v, "mode") == _str(sp, "mode") \
                    and all(_has(_get(sp, "fields"), x) for x in v):
                return True
        return False

    def _combat_target(self, v, owner, kind) -> bool:
        """0.3.42 (C# CombatTarget; manifest `v06.combatTarget`, 506.4): of, mode and types as given, fields among
        `fields`, and exactly one more field: `state` of `states` values, or `anyOf` of at least two members, each
        ``{state: [one of states]}``."""
        ct = _prop(self.V, "combatTarget")
        node = _str(owner, "node")
        if ct is _MISSING or not self._in_version(ct) or node is None or _kind(v) != "Object":
            return False
        kinds = _prop(_get(ct, "nodes"), node)
        if kinds is _MISSING or not _has(kinds, kind):
            return False
        if _str(v, "of") != _str(ct, "of") or _str(v, "mode") != _str(ct, "mode") \
                or not all(_has(_get(ct, "fields"), x) for x in v):
            return False
        if "types" not in v or _canon(v["types"]) != _canon(_get(ct, "types")):
            return False
        states = _get(ct, "states")
        st, an = "state" in v, "anyOf" in v
        if st == an:
            return False
        if st:
            sv = v["state"]
            return isinstance(sv, list) and len(sv) > 0 and all(isinstance(x, str) and _has(states, x) for x in sv)
        av = v["anyOf"]
        return isinstance(av, list) and len(av) >= 2 and all(
            isinstance(m, dict) and len(m) == 1 and isinstance(m.get("state"), list) and len(m["state"]) == 1
            and isinstance(m["state"][0], str) and _has(states, m["state"][0]) for m in av)

    def _player_or_planeswalker(self, v, pos) -> bool:
        """0.3.46 (manifest `v06.playerOrPlaneswalker`): a dealsDamage recipient "a player or planeswalker", exactly that
        selector."""
        pp = _prop(self.V, "playerOrPlaneswalker")
        return (pp is not _MISSING and self._in_version(pp) and _str(pp, "position") == pos
                and _same(v, _get(pp, "selector")))

    def _graveyard_card(self, v, owner) -> bool:
        """0.3.42 (C# GraveyardCard; manifest `v06.triggerTarget.graveyardCard`): of, mode, controller and zone as
        given, fields among `fields`, on a listed node, from `since`."""
        g = _prop(_prop(self.V, "triggerTarget"), "graveyardCard")
        node = _str(owner, "node")
        if g is _MISSING or not self._in_version(g) or node is None or not _has(_get(g, "nodes"), node) \
                or _kind(v) != "Object":
            return False
        if any(_str(v, k) != _str(g, k) for k in ("of", "mode", "controller", "zone")):
            return False
        return all(_has(_get(g, "fields"), x) for x in v)

    def _chosen_entry(self, e, field, position, sel) -> None:
        """0.3.38 (C# ChosenEntry; manifest `v06.selector.chosen`): a `{"chosen": kind}` list entry: Vocabulary before
        `since`, Structure when it isn't exactly that, Parameter for a kind the field doesn't hold, Unimplemented outside
        `positions`."""
        ch = _prop(_get(self.V, "selector"), "chosen")
        if ch is _MISSING or not self._in_version(ch):
            self._bad("Vocabulary")
            return
        if len(e) != 1 or not isinstance(_prop(e, "chosen"), str):
            self._bad("Structure")
            return
        want = _prop(_get(ch, "fields"), field)
        if want is _MISSING or want != e["chosen"]:
            self._bad("Parameter")
            return
        since = _prop(_prop(ch, "positionsSince"), position)   # batch 7b
        if since is not _MISSING and self._since(since) \
                and (position != "triggerSource" or _str(sel, "of") == _str(ch, "triggerSourceOf")):
            return
        if not _has(_get(ch, "positions"), position):
            self._bad("Unimplemented")

    def _chosen_words(self, c, spec) -> bool:
        """D99 (manifest entryReplacements.chooseWord): one word choice, `ifChosen` on the card's own abilities of
        `kinds` with an offered word, every word used."""
        if _kind(c) != "Object":
            return True
        field = _str(spec, "field")

        def deep(x) -> int:
            if _kind(x) == "Array":
                return sum(deep(e) for e in x)
            if _kind(x) == "Object":
                return sum((k == field) + deep(v) for k, v in x.items())
            return 0

        ab = _prop(c, "abilities")
        own = [a for a in ab if _kind(a) == "Object"] if ab is not _MISSING and _kind(ab) == "Array" else []
        offers = [a for a in own if _str(a, "kind") == "replacement" and _kind(_prop(a, "instead")) == "Object"
                  and _str(a["instead"], "node") == "choose" and _str(a["instead"], "choose") == _str(spec, "choose")]
        gated = [a for a in own if field in a]
        if len(offers) > _get(spec, "maxPerCard") or len(gated) != deep(c) \
                or any(not _has(_get(spec, "kinds"), _str(a, "kind") or "") for a in gated):
            return False
        if not offers:
            return not gated
        words = _prop(offers[0]["instead"], "options")
        if words is _MISSING or _kind(words) != "Array" or len(words) < 2 \
                or any(not isinstance(w, str) or _is_white(w) for w in words) or len(set(words)) != len(words):
            return False
        return all(_str(a, field) in words for a in gated) and all(any(_str(a, field) == w for a in gated) for w in words)

    def _group_target(self, v, owner) -> bool:
        """0.3.37 (C# GroupTarget; manifest v06.triggerGroups): ``v`` is a group target of ``owner``'s node (of, mode,
        fields, the node's MINOR)."""
        g = _prop(self.V, "triggerGroups")
        node = _str(owner, "node")
        if g is _MISSING or node is None or _kind(v) != "Object":
            return False
        since = _prop(_get(g, "nodes"), node)
        if since is _MISSING or int(str(since).split(".")[1]) > self._minor:
            return False
        return _str(v, "of") == _str(g, "of") and _str(v, "mode") == _str(g, "mode") \
            and all(_has(_get(g, "fields"), k) for k in v)

    def _also_target(self, v, name, kind, owner) -> bool:
        """0.3.35 (C# alsoTarget): in a kind ``v06.triggerTarget`` lists, slot ``name`` of effect ``owner`` is
        ``triggerTarget.implementsAlso[node].slot``, holds a selector of triggerTarget's shape, and every slot its
        ``with`` names holds exactly that value (``AlsoSlot``). A manifest without the key has none."""
        tt = _prop(self.V, "triggerTarget")
        if tt is _MISSING or kind is None or not _has(_get(tt, "kinds"), kind):
            return False
        return (int(str(_str(tt, "since")).split(".")[1]) <= self._minor and self._trigger_target_shape(v, tt)
                and _also_slot(owner, name, tt))

    def _selector(self, s, position):
        if _kind(s) != "Object":
            self._bad("Structure")
            return None, False
        before = len(self.bad)
        fields = _get(_get(self.V, "selector"), "fields")
        for name, val in s.items():
            f = _prop(fields, name)
            if f is _MISSING or not self._in_version(f):       # 0.3.7: a selector field with `since` (token, 0.9)
                self._bad("Vocabulary")
                continue
            # 0.3.28: selector.fields.<f>.positionsSince: a position the field joined at a later MINOR is Position before it.
            psv = _prop(_prop(f, "positionsSince"), position)
            if (not _has(_get(f, "positions"), position)
                    or (psv is not _MISSING and int(str(psv).split(".")[1]) > self._minor)):
                self._bad("Position")
                continue
            t = _str(f, "type")
            subs = _str(f, "valuesFrom") == "subtypes"
            if subs:
                vset = [str(x) for x in self._subtypes]
            else:
                vs = _prop(f, "values")
                vset = list(vs) if isinstance(vs, list) else None
            if t == "bool":
                if not isinstance(val, bool):
                    self._bad("Structure")
            elif t == "string":
                if not isinstance(val, str):
                    self._bad("Structure")
                elif _is_white(val):
                    self._bad("Parameter")
            elif t == "enum":
                if not isinstance(val, str):
                    self._bad("Structure")
                else:
                    if vset is None:
                        raise OracleManifestError(f"selector enum {name!r} has no values")
                    if val not in vset or self._value_later(f, val):  # 0.3.37: valuesSince
                        self._bad("Vocabulary")
            elif t == "selector":  # 0.3.37 (selector.fields.<f>.sub.position): a nested selector
                self._nested_sel(val, _get(_get(f, "sub"), "position")[0])
            elif t == "selectors":
                if _kind(val) != "Array" or len(val) < 2:
                    self._bad("Structure")
                    continue
                for e in val:
                    self._nested_sel(e, _get(_get(f, "sub"), "position")[0])
                if self._described_member_early(val):   # D127
                    self._bad("Unimplemented")
                for e in val:     # D110: `colorless`, over spells only
                    for m in (e if _kind(e) == "Object" else ()):
                        at = _prop(_prop(_prop(fields, m), "sub"), "inAnyOfAt")
                        if at is not _MISSING and not _has(at, position):
                            self._bad("Unimplemented")
                ist = _prop(_prop(_prop(fields, "stats"), "sub"), "inAnyOfStat")   # D113: no mana value of spells
                if ist is not _MISSING:
                    for e in val:
                        st = _prop(e, "stats") if _kind(e) == "Object" else _MISSING
                        if _kind(st) == "Array" and any(_str(x, "stat") == "manaValue" and not _has(ist, "manaValue")
                                                        for x in st):
                            self._bad("Unimplemented")
            elif t == "enumlist":
                if _kind(val) != "Array":
                    self._bad("Structure")
                    continue
                if len(val) == 0:
                    self._bad("Parameter")
                for e in val:
                    if _kind(e) == "Object" and _prop(e, "chosen") is not _MISSING:
                        self._chosen_entry(e, name, position, s)   # 0.3.38
                    elif not isinstance(e, str):
                        self._bad("Structure")
                    else:
                        if vset is None:
                            raise OracleManifestError(f"selector enumlist {name!r} has no values")
                        if (self._norm_sub(e) if subs else e) not in vset or self._value_later(f, e):  # 0.3.37
                            self._bad("Vocabulary")
            elif t == "stats":
                if _kind(val) != "Array":
                    self._bad("Structure")
                    continue
                if len(val) == 0:
                    self._bad("Parameter")
                sub = _get(f, "sub")
                for e in val:
                    if _kind(e) != "Object":
                        self._bad("Structure")
                        continue
                    for q in e:
                        if q not in ("stat", "op", "value"):
                            self._bad("Structure")
                    self._sub_enum(e, "stat", _get(sub, "stat"))
                    self._sub_enum(e, "op", _get(sub, "op"))
                    if not _is_int32(_prop(e, "value")):
                        self._bad("Structure")
            elif t == "quantity":
                if _kind(val) != "Object":
                    self._bad("Structure")
                    continue
                for q in val:
                    if q not in ("kind", "n"):
                        self._bad("Structure")
                self._sub_enum(val, "kind", _get(_get(f, "sub"), "kind"))
                nn = _prop(val, "n")
                if nn is not _MISSING:
                    if not _is_int32(nn):
                        self._bad("Structure")
                    elif nn < 1:
                        self._bad("Parameter")
        # 0.3.37 (selector.nestedPositions): a nested selector needs neither `of` nor `self`.
        nested = _has(_prop(_get(self.V, "selector"), "nestedPositions"), position)
        if not nested and _prop(s, "of") is _MISSING and _prop(s, "self") is _MISSING:
            self._bad("Structure")
        if len(self.bad) != before:
            return None, False
        self._constraints("selector", s)
        if len(self.bad) != before:
            return None, False
        w = self.word_of.get(position, {}).get(_canon(s))
        if w is None:
            return None, True
        # 0.3.47 (manifest v06.targetWordsSince): a word from a later MINOR is no word before it.
        tws = _prop(_prop(self.V, "targetWordsSince"), w)
        return (None if tws is not _MISSING and int(str(tws).split(".")[1]) > self._minor else w), True

    def _nested_sel(self, v, position) -> None:
        if _kind(v) != "Object" or len(v) == 0:
            self._bad("Structure")
            return
        self._selector(v, position)

    def _sub_enum(self, o, n, values) -> None:
        v = _str(o, n)
        if v is None:
            self._bad("Structure")
        elif not _has(values, v):
            self._bad("Vocabulary")

    # ------------------------------------------------------------ 0.3.53 (v0.36, E7a, D87)
    def _e7a_on(self) -> bool:
        tl = _prop(self.V, "triggerListTarget")
        return tl is not _MISSING and self._in_version(tl)

    def _chosen_target(self, e, node, slot: str = "target"):
        """manifest triggerListTarget: the selector (a word's own, too) of a triggered effect's chosen target, or None."""
        if not self._e7a_on() or _kind(e) != "Object":
            return None
        tl = self.V["triggerListTarget"]
        t = _prop(e, slot)
        if t is _MISSING or (slot == "target" and not _has(_get(tl, "listNodes"), node)):
            return None
        if isinstance(t, str):
            canon = next((c for c, w in self.word_of.get("target", {}).items() if w == t), None)
            if canon is None:
                return None
            t = json.loads(canon)
        if (_kind(t) == "Object" and _str(t, "mode") == _str(tl, "mode") and _has(_get(tl, "damageOf"), _str(t, "of"))
                and all(_has(_get(tl, "fields"), k) for k in t)):
            return t
        return None

    def _e7a_target(self, v, owner, name, pos, kind, w) -> bool:
        """A 0.36 target or group that needs no word at this slot; sets last_word where the shape tables still judge it."""
        node = _str(owner, "node")
        if node is None or not self._e7a_on():
            return False
        if kind == "triggered" and node == "attach" and name in ("attachment", "to"):
            slot = self._attach_trigger_object(owner, kind)
            return slot is not None and (slot == "attachment" or name == "to")
        if pos != "target" or name != "target":
            return False
        if kind == "triggered":
            t = self._chosen_target(owner, node)
            ws = _prop(_prop(self.V, "triggerShapes"), node)
            if t is not None and not (w is not None and _has(ws, w)):
                tl = self.V["triggerListTarget"]
                single = _has(_get(tl, "singleNodes"), node)
                if w is None and not single:
                    return False                        # the older triggerTargetAny judges it
                if (node != "damage" and not _has(_get(tl, "of"), _str(t, "of"))) \
                        or (single and not self._trigger_list_target_ok(owner, node, t, tl)):
                    self._bad("Unimplemented")
                return True
        if kind != "activated" or _kind(v) != "Object":
            return False
        g = _get(self.V, "activatedGroups")
        if _has(_get(g, "nodes"), node) and _str(v, "of") == _str(g, "of") and _str(v, "mode") == _str(g, "mode") \
                and all(_has(_get(g, "fields"), k) for k in v):
            return True
        q = _get(self.V, "qualifiedTarget")
        ty = _prop(v, "types")
        aws = _prop(_prop(self.V, "activatedTargets"), node)
        if (not _has(_get(q, "nodes"), node) or _str(v, "of") != _str(q, "of") or _str(v, "mode") != _str(q, "mode")
                or _kind(ty) != "Array" or _canon(ty) != _canon(_get(q, "types")) or len(v) <= 3
                or not all(_has(_get(q, "fields"), k) for k in v) or (w is not None and _has(aws, w))):
            return False
        self.last_word = "targetCreature"
        return True

    def _destroy_group(self, t, node, kind) -> bool:
        """E9b (manifest destroyGroup): a triggered `destroy` of a group: of, mode as given; only `fields`."""
        g = _prop(self.V, "destroyGroup")
        return (node == "destroy" and kind is not None and g is not _MISSING and self._in_version(g)
                and _has(_get(g, "kinds"), kind) and _kind(t) == "Object" and _str(t, "of") == "permanent"
                and _str(t, "mode") == "each" and all(_has(_get(g, "fields"), x) for x in t))
