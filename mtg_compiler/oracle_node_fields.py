"""Manifest oracle, one part. Fields of any node: which are allowed, in which version, with which value."""

from __future__ import annotations

import json
import re

from .version import dsl_at_least, dsl_tuple
from .oracle_json import (
    OracleManifestError, _MISSING, _canon, _flag, _get, _has, _is_int32, _is_white, _kind, _ordinal, _prop, _raw,
    _str)


class FieldRules:
    """Fields of any node: which are allowed, in which version, with which value. A part of `ManifestOracle` (`oracle_v06.py`), never used alone."""

    def _expand(self, kw) -> None:
        k = _str(kw, "keyword")
        t = _prop(_get(self.V, "keywordExpansions"), k) if k is not None else _MISSING
        if t is _MISSING:
            return
        psk = _prop(_prop(_prop(self.V, "grantedKeywordAbility"), "printedSince"), k)   # E9b: a printed myriad
        if psk is not _MISSING and self._since(psk):
            return
        # 0.3.26: a keyword value from a later MINOR (keyword.fields.keyword.valuesSince) is not expanded in an older file.
        kvs = _prop(_prop(_prop(_get(_get(self.V, "abilityKinds"), "keyword"), "fields"), "keyword"), "valuesSince")
        kv = _prop(kvs, k)
        if kv is not _MISSING and int(str(kv).split(".")[1]) > self._minor:
            return
        c = _prop(kw, "costs")
        costs = _raw(c) if c is not _MISSING else "[]"
        # 0.3.26: $n is the keyword's number (bushido N; 0 when absent).
        nv = _prop(kw, "n")
        n = _raw(nv) if isinstance(nv, (int, float)) and not isinstance(nv, bool) else "0"
        for a in json.loads(t.replace('"$costs"', costs).replace('"$n"', n)):
            self._ability(a, 1)

    # ------------------------------------------------------------ fields
    def _fields(self, obj, specs, kind, cond_pos, owner, skip) -> None:
        # C# Fields (lines 181-186): a slot newer than the file is as if undefined.
        # A present one is flagged with the unknown keys (document order); an absent
        # one is skipped, even if it is required.
        for name in obj:
            if name != skip and (name not in specs or not self._in_version(specs[name])):
                self._bad("Structure")
        for name in sorted(specs, key=_ordinal):
            s = specs[name]
            if not self._in_version(s):
                continue
            # 0.3.55 (`creatureOnlySince`): neither needed nor allowed when the sibling `types` has no Creature.
            cos, types = _prop(s, "creatureOnlySince"), _prop(obj, "types")
            noncreature = (cos is not _MISSING and self._since(cos) and _kind(types) == "Array"
                           and "Creature" not in types)
            if name not in obj:
                # 0.3.11 (schema 0.12): "requiredUnless" excuses a required field when the
                # named sibling is present (and in version) -- e.g. a Treasure token's fixed
                # shape excuses the fields a predefined token doesn't need.
                ru = _str(s, "requiredUnless")
                # 0.3.38: the value may list several siblings with '|' (addMana color: couldProduce|combinations).
                excused = ru is not None and any(u in obj and u in specs and self._in_version(specs[u])
                                                 for u in ru.split("|"))
                if _flag(s, "required") and not excused and not noncreature:
                    self._bad("Structure")
                continue
            if noncreature:
                self._bad("Unimplemented")
            self._value(name, s, obj[name], kind, cond_pos, obj)

    @property
    def _minor(self) -> int:
        return dsl_tuple(self.dsl)[1]

    def _in_version(self, entry) -> bool:
        since = _prop(entry, "since")
        return since is _MISSING or dsl_at_least(self.dsl, str(since))

    def _since(self, v) -> bool:
        return int(str(v).split(".")[1]) <= self._minor

    def _named_counter(self, s: str) -> bool | None:
        """Batch 7b (C# NamedCounter; manifest `v06.namedCounters`): a counter name without a rule of its own; None:
        not a name at all; False: it has rules."""
        nc = _prop(self.V, "namedCounters")
        if nc is _MISSING:
            return None
        if _has(_get(nc, "ruled"), s):
            return False
        return True if re.search(str(_get(nc, "pattern")), s) else None

    def _named_counter_on(self) -> bool:
        nc = _prop(self.V, "namedCounters")
        return nc is not _MISSING and self._since(_get(nc, "since"))

    def _value_set(self, spec):
        if _str(spec, "valuesFrom") == "subtypes":
            return [str(x) for x in self._subtypes]
        v = _prop(spec, "values")
        if v is _MISSING:
            return None
        if not isinstance(v, list):
            raise OracleManifestError(f"spec values is not an array: {v!r}")
        return [x for x in v]

    def _value(self, name, spec, v, kind, cond_pos, owner) -> None:
        if v is None:
            self._bad("Structure")
            return
        typ = _str(spec, "type")
        impl = _prop(spec, "implemented")
        mn = _prop(spec, "min")
        mn = mn if mn is not _MISSING else None
        if typ == "enum":
            if not isinstance(v, str):
                self._bad("Structure")
                return
            values = self._value_set(spec)
            if values is None:
                raise OracleManifestError(f"enum spec for {name!r} has no values")
            nms = _prop(spec, "namedSince")   # batch 7b
            if nms is not _MISSING and self._since(nms) and v not in values:
                plain = self._named_counter(v)
                if plain is not None:
                    if not plain:
                        self._bad("Unimplemented")
                    return
            # 0.3.14: `valuesSince` gates one value of an enum to a later schema MINOR.
            first = _prop(spec, "valuesSince")
            newer = first is not _MISSING and v in first and not dsl_at_least(self.dsl, str(first[v]))
            if v not in values or newer:
                self._bad("Vocabulary")
            elif isinstance(impl, list) and not _has(impl, v) \
                    and not (_prop(_prop(spec, "implementedSince"), v) is not _MISSING
                             and int(str(_prop(_prop(spec, "implementedSince"), v)).split(".")[1]) <= self._minor):
                self._bad("Unimplemented")   # 0.3.46: implementedSince
        elif typ == "int":
            oxs = _prop(spec, "orXSince")    # D102
            if oxs is not _MISSING and self._since(oxs) and self._plain_x(v):
                return
            elif not _is_int32(v):
                self._bad("Structure")
                return
            if mn is not None and v < mn:
                self._bad("Parameter")
        elif typ == "bool":
            if not isinstance(v, bool):
                self._bad("Structure")
        elif typ == "string":
            if not isinstance(v, str):
                self._bad("Structure")
            elif _is_white(v):
                self._bad("Parameter")
        elif typ == "mana":
            if not isinstance(v, str):
                self._bad("Structure")
            else:
                # 0.3.42: `manaPatternPhyrexian.where` names a mana field by its static node, e.g. `attackCost.cost`.
                where = f"{_str(owner, 'static')}.{name}" if _str(owner, "static") is not None else None
                if name == "amount" and self._x_ok(v, "amount"):     # D96
                    pass
                elif not re.search(_get(self.V, "manaPattern"), v) and not self._name_symbols(v, where) \
                        and not self._hybrid_ok(v) and not self._phyrexian_ok(v, where):
                    self._bad("Parameter")
        elif typ == "chosenColors":
            # 0.3.56 (manifest field type "chosenColors"): exactly one {"chosen": "color"}.
            if _kind(v) != "Array" or len(v) == 0:
                self._bad("Structure")
                return
            for cc in v:
                if isinstance(cc, str):
                    if not _has(_get(spec, "values"), cc):
                        self._bad("Vocabulary")
                elif not (_kind(cc) == "Object" and len(cc) == 1 and _str(cc, "chosen") == "color"):
                    self._bad("Structure")
            if len(v) != 1 or isinstance(v[0], str):
                self._bad("Unimplemented")
        elif typ == "colorCombos":
            # 0.3.38 (manifest field type "colorCombos"): a non-empty array of equal-length, non-empty lists of `values`.
            if _kind(v) != "Array":
                self._bad("Structure")
                return
            allowed = self._value_set(spec)
            nc, width = 0, -1
            for combo in v:
                nc += 1
                if _kind(combo) != "Array":
                    self._bad("Structure")
                    continue
                w = 0
                for c in combo:
                    w += 1
                    if not isinstance(c, str):
                        self._bad("Structure")
                    elif allowed is not None and c not in allowed:
                        self._bad("Vocabulary")
                if w == 0 or (width >= 0 and w != width):
                    self._bad("Parameter")
                width = w
            if nc == 0:
                self._bad("Parameter")
        elif typ == "strlist":
            if _kind(v) != "Array":
                self._bad("Structure")
                return
            values = self._value_set(spec)
            subs = _str(spec, "valuesFrom") == "subtypes"
            n, every = 0, True
            for e in v:
                n += 1
                if not isinstance(e, str):
                    self._bad("Structure")
                    every = False
                    continue
                if values is not None and ((self._norm_sub(e) if subs else e) not in values
                                           or self._value_later(spec, e)):  # 0.3.37: valuesSince
                    self._bad("Vocabulary")
                elif isinstance(impl, list) and not _has(impl, e) and not self._implemented_since(spec, e):
                    self._bad("Unimplemented")
            if every and _flag(spec, "nonEmpty") and n == 0:
                self._bad("Parameter")
            il = _prop(spec, "implLen")
            if every and il is not _MISSING and n > 0 and n != il:
                self._bad("Unimplemented")
        elif typ == "object":
            if _kind(v) != "Object":
                self._bad("Structure")
                return
            nested = _prop(spec, "fields")
            if nested is not _MISSING:
                self._fields(v, nested, kind, cond_pos, v, None)
            if nested is not _MISSING and _prop(nested, "spentOn") is not _MISSING and "effects" in v \
                    and any(w in v for w in _get(_get(self.V, "riderEffects"), "without")):
                self._bad("Unimplemented")           # D97
        elif typ == "riderEffects":                  # D97 (manifest v06.riderEffects)
            if _kind(v) != "Array":
                self._bad("Structure")
                return
            spec_ = _get(self.V, "riderEffects")

            def one(x) -> bool:
                if _kind(x) != "Object" or _str(x, "node") is None or len(x) != 3:
                    return False
                num = _prop(_get(spec_, "effects"), _str(x, "node"))
                if num is _MISSING:
                    return False
                cnt, tg = _prop(x, num), _prop(x, "target")
                return (cnt is not _MISSING and _is_int32(cnt) and cnt >= 1 and tg is not _MISSING
                        and _kind(tg) == "Object" and len(tg) == 2 and _str(tg, "of") == "player"
                        and _str(tg, "controller") == _str(spec_, "target"))

            if len(v) < _get(spec_, "least") or len(v) > _get(spec_, "most") or not all(one(x) for x in v):
                self._bad("Unimplemented")
        elif typ == "selector":
            pos = _str(spec, "position")
            if self.described and pos == "target":   # D127
                self._selector(v, pos)
                return
            # 0.3.49 (manifest v06.zoneReturns): "this creature or a commander you control", and a zone return's target, ride whole.
            zr = self._zr_on()
            other = self._self_or_another(v, pos, owner)
            if other is not None:
                self._selector(other, pos)
                return
            lg = _prop(self.V, "leavesGraveyard")
            if pos == "triggerSource" and lg is not _MISSING and self._in_version(lg) and _str(owner, "on") == _str(lg, "event"):
                # E9a (manifest leavesGraveyard): judged whole, the zone taken out before the fields are checked
                if _kind(v) != "Object" or any(_str(v, f) != _str(lg, f) for f in ("of", "zone", "controller")) \
                        or not all(x in ("of", "zone", "controller") or _has(_get(lg, "optional"), x) for x in v) \
                        or not _flag(owner, "oneOrMore") or _prop(owner, "orOn") is not _MISSING:
                    self._bad("Unimplemented")
                else:
                    self._selector({x: y for x, y in v.items() if x != "zone"}, pos)
                return
            if pos == "triggerSource" and zr is not None and self._zr_self_or_commander(v, zr):
                return
            if pos == "target" and kind is not None and _str(owner, "node") == "moveZone" and zr is not None:
                zk = self._zr_target_kind(v, kind, owner, zr)
                if zk is not None:
                    self.last_word = self._zr_word(v, zr) if zk == "word" else None
                    return
            for key in ("perOpponentTarget", "playerSacrifice"):   # E9b: exactly that target object, whole
                whole = _prop(self.V, key)
                if pos == "target" and kind is not None and whole is not _MISSING and self._in_version(whole) \
                        and _has(_get(whole, "kinds"), kind) and _str(owner, "node") == _str(whole, "node") \
                        and _canon(v) == _canon(_get(whole, "target")):
                    self.last_word = None
                    return
            w, ok = self._selector(v, pos)
            # 0.3.21: a selector slot whose `implemented` list is empty is defined but not implemented
            # (cost modifier amounts, part 2).
            if ok and isinstance(impl, list) and len(impl) == 0:
                self._bad("Unimplemented")
                return
            # 0.3.53 (triggerListTarget, attachTriggerObject, qualifiedTarget, activatedGroups).
            if ok and self._e7a_target(v, owner, name, pos, kind, w):
                return
            # 0.3.35 (C# alsoTarget, triggerTarget.implementsAlso): the node's other slot holds the chosen target
            # when the named slot is {self: true}; it needs no word and sets none.
            if ok and self._also_target(v, name, kind, owner):
                return
            if ok and pos == "target" and kind is not None and self._destroy_group(v, _str(owner, "node"), kind):   # E9b
                self.last_word = "group"
                return
            # Batch 7b (manifest v06.removeKeywordGroup): "[group] lose [keywords]".
            rkg = _prop(self.V, "removeKeywordGroup")
            if ok and pos == "target" and kind is not None and rkg is not _MISSING and _str(owner, "node") == "removeKeyword" \
                    and self._since(_get(rkg, "since")) and _has(_get(rkg, "kinds"), kind) and _str(v, "of") == "permanent" \
                    and _str(v, "mode") == "each" and all(_has(_get(rkg, "fields"), k) for k in v):
                return
            # 0.3.37 (C# GroupTarget; manifest v06.triggerGroups, B1): a triggered effect's group target needs no word.
            if ok and pos == "target" and kind == "triggered" and self._group_target(v, owner):
                return
            # 0.3.51 (manifest v06.spellGroups): a spell's group target; its list word is spellGroups.word.
            if ok and pos == "target" and kind == "spell" and self._spell_group(v, _str(owner, "node")):
                self.last_word = _get(_get(self.V, "spellGroups"), "word")
                return
            # 0.3.37 (manifest v06.triggerTargetAny): a chosen target of any controller for the listed nodes.
            if ok and w is None and pos == "target" and kind == "triggered" and self._trigger_target_any(v, owner):
                return
            # 0.3.38 (manifest v06.eachTarget / randomTarget): damage to each [selector], a [selector] chosen at random.
            if ok and pos == "target" and kind is not None and self._mode_target(v, owner, kind):
                return
            # 0.3.42 (manifest v06.combatTarget): an attacking / blocking creature chosen as a target of these nodes.
            if ok and pos == "target" and kind is not None and self._combat_target(v, owner, kind):
                return
            # 0.3.42 (manifest v06.triggerTarget.graveyardCard): a triggered node's chosen card in your graveyard.
            if ok and pos == "target" and kind == "triggered" and self._graveyard_card(v, owner):
                return
            # 0.3.42 (manifest v06.grantAffected): a grantAbility static's affected subtype selector.
            if ok and w is None and pos == "staticAffected" and self._legend_group(owner, v):   # D104
                return
            if ok and w is None and pos == "staticAffected" and self._grant_affected(v, owner):
                return
            # 0.3.42 (manifest v06.playerAffected): a rule static's affected "you" for the listed nodes.
            if ok and w is None and pos == "staticAffected" and self._player_affected(v, owner):
                return
            # 0.3.45 (manifest v06.filteredAffected): a modifyPT / grantKeyword / grantAbility static's filtered group.
            if ok and w is None and pos == "staticAffected" and self._filtered_affected(v, owner):
                return
            # 0.3.46 (manifest v06.playerOrPlaneswalker): a dealsDamage recipient "a player or planeswalker".
            if ok and w is None and pos == "damageRecipient" and self._player_or_planeswalker(v, pos):
                return
            ams = _prop(self.V, "amountSource")   # E9b: dealsDamage's "a source [you / an opponent] control(s)"
            amount_source = (pos == "triggerSource" and ams is not _MISSING and self._in_version(ams)
                             and _str(owner, "on") == _str(ams, "event") and _prop(owner, "amountAtLeast") is not _MISSING
                             and _str(v, "of") == _str(ams, "of") and all(_has(_get(ams, "fields"), x) for x in v))
            if ok and w is None and not amount_source and not self._watcher(v, pos) and not self._trigger_target(v, pos, kind) \
                    and pos in ("target", "staticAffected", "triggerSource", "attachment", "damageRecipient",
                                "effectSource"):
                self._bad("Unimplemented")
            # 0.3.6 (C# T1): the chosen target is the slot at selector POSITION `target`, not the field
            # named `target` (`attach` names its chosen target `to`), so activatedTargets.attach is read.
            if ok and w is not None and pos == "target" and kind is not None:
                self.last_word = w
        elif typ == "amount":
            self._amount(v, spec, mn)
        elif typ == "condition":
            p = _str(spec, "position")
            self._condition(v, cond_pos if p == "nested" else p)
        elif typ == "conditions":
            if _kind(v) != "Array":
                self._bad("Structure")
            else:
                for e in v:
                    self._condition(e, cond_pos)
        elif typ == "costs":
            self._costs(v, kind)
        elif typ == "additionalCosts":
            self._additional_costs(v)   # 0.3.48 (manifest v06.spellAdditionalCosts)
        elif typ == "effects":
            self._effects(v, kind, owner)
        elif typ == "results":
            keep = self.last_word       # 0.3.51 (manifest v06.diceResults)
            self._dice_results(v, kind, owner)
            self.last_word = keep
        elif typ == "abilities":
            # 0.3.27 (manifest type "abilities"): a token's own abilities, judged as a card's.
            if _kind(v) != "Array":
                self._bad("Structure")
            else:
                keep = self.last_word
                for ab in v:
                    self._ability(ab, 0)
                self.last_word = keep
                self._constraints("card", owner)   # 0.3.55: the token loads like a card (equip needs Equipment)
        elif typ == "ability":
            # 0.3.36 (manifest type "ability", static grantAbility; COMPILER_README "Engine 0.3.36"): one whole activated
            # or triggered ability, judged as a card's (C# case "ability" since 0.3.37, C1). The compiler is stricter
            # than the reference: a mana ability or a hand ability inside it is Unimplemented (C4).
            if _kind(v) != "Object":
                self._bad("Structure")
            else:
                k = _str(v, "kind")
                effects = _prop(v, "effects")
                mana = _kind(effects) == "Array" and any(_str(e, "node") == "addMana" for e in effects
                                                         if _kind(e) == "Object")
                # 0.3.42 (manifest v06.grantedKeywordAbility): a keyword ability in `keywords` from `since`.
                gka = _prop(self.V, "grantedKeywordAbility")
                gkw = (k == "keyword" and gka is not _MISSING and self._in_version(gka)
                       and _has(_prop(gka, "keywords"), _str(v, "keyword")))
                if gkw:
                    gksv = _prop(_prop(gka, "keywordsSince"), _str(v, "keyword"))   # E9a
                    gkw = gksv is _MISSING or self._since(gksv)
                if gkw and _str(v, "keyword") == "equip":   # E9a: only for [Equipment] you control
                    gst = _prop(_prop(owner, "affected"), "subtypes")
                    if not (_kind(gst) == "Array" and _get(gka, "equipNeedsAffectedSubtype") in gst):
                        self._bad("Unimplemented")
                        return
                if gkw and _prop(v, "costModifier") is not _MISSING:   # D112: not on a granted equip
                    self._bad("Unimplemented")
                    return
                # 0.3.42 (manifest v06.grantedManaAbility): a granted activated ability whose every effect adds mana
                # (605.1a) from `since`. The compiler stays stricter than the reference otherwise: an activated ability
                # that mixes mana and other effects is still Unimplemented (C4).
                gma = _prop(self.V, "grantedManaAbility")
                all_mana = (k == "activated" and _kind(effects) == "Array" and len(effects) > 0
                            and all(_str(e, "node") == "addMana" for e in effects))
                mana_ok = all_mana and gma is not _MISSING and self._in_version(gma)
                if (not gkw and k not in ("activated", "triggered")) or (mana and not mana_ok) \
                        or _str(v, "zone") == "hand":
                    self._bad("Unimplemented")
                keep = self.last_word
                self._ability(v, 1)
                if self._written_out_equip(v):
                    self._bad("Unimplemented")
                self.last_word = keep
        else:
            self._bad("Structure")

    def _implemented_since(self, spec, value) -> bool:
        since = _prop(_prop(spec, "implementedSince"), value)
        return since is not _MISSING and self._since(since)
