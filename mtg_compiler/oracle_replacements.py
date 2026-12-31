"""Manifest oracle, one part. Replacements: entering, prevention and "unless"."""

from __future__ import annotations

from .version import dsl_at_least
from .oracle_json import _MISSING, _flag, _get, _has, _is_int32, _kind, _prop, _str


class ReplacementRules:
    """Replacements: entering, prevention and "unless". A part of `ManifestOracle` (`oracle_v06.py`), never used alone."""

    # 0.3.31 (manifest `prevention`; C# `Prevention`): a replacement body is the loader's own shape and passes through,
    # except what the manifest states: the amount word "all" and the `turn` gate exist from `since`, and the gate only
    # on `turnGateEvents`.
    def _prevention(self, a) -> None:
        pv = _prop(self.M, "prevention")
        if pv is _MISSING:
            return
        since = int(str(_get(pv, "since")).split(".")[1])
        w = _prop(a, "while")
        turn = w is not _MISSING and _str(w, "condition") == "turn"
        ins = _prop(a, "instead")
        am = _prop(ins, "amount") if ins is not _MISSING else _MISSING
        all_ = isinstance(am, str) and _has(_get(pv, "amountWords"), am)
        if (turn or all_) and self._minor < since:
            self._reject("Unimplemented", "replacement: 'all' and the turn gate need a 0.24 stamp (prevention.since)")
            return
        if turn:
            r = _prop(a, "replaces")
            ev = _str(r, "event") if r is not _MISSING else None
            if ev is None or not _has(_get(pv, "turnGateEvents"), ev):
                self._reject("Unimplemented", "replacement: the turn gate is declared for prevention.turnGateEvents only")

    def _replacement(self, a) -> None:
        replaces, instead = a.get("replaces"), a.get("instead")
        for name, val in (("replaces", replaces), ("instead", instead)):
            if _kind(val) != "Object":
                self._reject("Structure", f"replacement: {name} is missing or not an object")
                return
        event, node = _str(replaces, "event"), _str(instead, "node")
        if event not in _get(self.M, "replacesEvents"):
            self._reject("Vocabulary", f"replacement: event {event!r} is not in replacesEvents")
            return
        if node not in _get(self.M, "insteadNodes"):
            self._reject("Vocabulary", f"replacement: node {node!r} is not in insteadNodes")
            return
        modes = _get(self.M, "insteadPairings").get(node, {}).get(event)
        if modes is None:
            self._reject("Unimplemented", f"replacement: {node!r} on {event!r} is not in insteadPairings")
            return
        if "mode" in instead and instead["mode"] not in modes:
            self._reject("Unimplemented", f"replacement: mode {instead['mode']!r} is not listed for "
                                          f"{node!r} on {event!r}")
        if "target" in instead and instead["target"] not in _get(self.M, "insteadTargets"):
            self._reject("Unimplemented", f"replacement: target {instead['target']!r} is not in insteadTargets")
        if "damageScope" in replaces and replaces["damageScope"] not in _get(self.M, "damageScopes"):
            self._reject("Vocabulary", f"replacement: damageScope {replaces['damageScope']!r} is not in damageScopes")
        if a.get("duration") not in _get(self.M, "durations"):
            self._reject("Vocabulary", f"replacement: duration {a.get('duration')!r} is not in durations")
        entry = _prop(self.M, "entryReplacements")
        if entry is not _MISSING and event == _str(entry, "event"):
            self._entry_replacement(a, replaces, instead, node, entry)
        elif "unless" in a:
            self._reject("Unimplemented", "replacement: 'unless' is declared for entry replacements only")

    def _entry_replacement(self, a, replaces, instead, node, table) -> None:
        if not self._in_version(table):
            self._reject("Vocabulary", f"replacement: entry replacements need a {_str(table, 'since')} stamp")
        if node not in _get(table, "nodes"):
            self._reject("Unimplemented", f"replacement: node {node!r} is not in entryReplacements.nodes")
        if replaces.get("scope") not in _get(table, "scopes"):
            self._reject("Unimplemented", f"replacement: scope {replaces.get('scope')!r} is not in "
                                          "entryReplacements.scopes")
        scope = replaces.get("scope")
        for key in replaces:
            if key not in ("event", "scope") and not (key == "affected" and scope == "other"):
                self._reject("Unimplemented", f"replacement: entry replaces key {key!r} is not declared")
        # 0.3.38 (DSL 0.27): the other scope names the entering permanents in `affected` (affectedFields, position
        # entryAffected) and takes `otherScopeNodes` only.
        if scope == "other":
            self._entry_selector(replaces.get("affected"), _prop(table, "affectedFields"), "entryAffected", "affected")
            osn = _prop(table, "otherScopeNodes")
            if osn is not _MISSING and node not in osn:
                self._reject("Unimplemented", f"replacement: node {node!r} is not in entryReplacements.otherScopeNodes")
        only = _prop(table, "otherScopeOnlyNodes")     # D106
        if scope != "other" and only is not _MISSING and _has(only, node):
            self._reject("Unimplemented", f"replacement: node {node!r} takes only the other scope")
        if node == "enterAsCopy":
            for key in instead:
                if key not in ("node", "of", "optional"):
                    self._reject("Structure", f"replacement: enterAsCopy key {key!r} is not declared")
            if "optional" in instead and not isinstance(instead["optional"], bool):
                self._reject("Structure", "replacement: enterAsCopy optional must be a boolean")
            self._entry_selector(instead.get("of"), _prop(table, "copySourceFields"), "copySource", "enterAsCopy of")
        word = _prop(table, "chooseWord")          # D99: a word choice carries its `options`
        is_word = (word is not _MISSING and dsl_at_least(self.dsl, str(_get(word, "since"))) and instead.get("choose") == _get(word, "choose"))
        if node == "choose":
            for key in instead:
                if key not in ("node", "choose") and not (is_word and key == "options"):
                    self._reject("Structure", f"replacement: choose key {key!r} is not declared")
            if not is_word and instead.get("choose") not in _get(table, "chooseKinds"):
                self._reject("Vocabulary", f"replacement: choose {instead.get('choose')!r} is not in "
                                           "entryReplacements.chooseKinds")
        if "optionalCost" in a:
            self._entry_optional_cost(a["optionalCost"], _get(table, "optionalCost"))
        if a.get("duration") not in _get(table, "durations"):
            self._reject("Unimplemented", f"replacement: duration {a.get('duration')!r} is not in "
                                          "entryReplacements.durations")
        if "while" in a:
            self._reject("Unimplemented", "replacement: 'while' is not declared for entry replacements")
        if node == "enterWithCounters":
            counted = _prop(table, "counted")     # D103: a named counter and a counted amount
            counted = counted if counted is not _MISSING and self._in_version(counted) \
                and _str(counted, "node") == node else None
            ck = instead.get("kind")
            if ck not in _get(table, "counterKinds") and not (
                    counted is not None and _flag(counted, "namedCounters") and isinstance(ck, str)
                    and self._named_counter(ck) is True):
                self._reject("Vocabulary", f"replacement: counter kind {ck!r} is not in "
                                           "entryReplacements.counterKinds")
            amount = instead.get("amount")
            if isinstance(amount, dict) and counted is not None and _str(amount, "kind") == _str(counted, "amountKind") \
                    and len(amount) == 2 and "of" in amount and self._own_permanents(amount["of"]):
                pass
            elif not _is_int32(amount):
                self._reject("Unimplemented", "replacement: only a fixed integer amount is declared (amountKinds)")
            elif amount < 1:
                self._reject("Parameter", "replacement: amount must be at least 1")
        if "unless" in a:
            self._unless(a["unless"], _get(table, "unless"))

    def _entry_selector(self, sel, fields, position, where) -> None:
        """0.3.38: an entry replacement's selector (`affected`, `enterAsCopy.of`, `optionalCost.card`): an object whose
        fields are in the table's list, then judged by v06.selector at ``position``."""
        if _kind(sel) != "Object":
            self._reject("Structure", f"replacement: {where} needs a selector object")
            return
        extra = [k for k in sel if fields is _MISSING or k not in fields]
        for key in extra:
            self._reject("Unimplemented", f"replacement: {where} field {key!r} is not declared")
        if not extra:
            before = len(self.bad)
            self._selector(sel, position)
            if len(self.bad) != before:
                self.details.append(f"replacement: {where} rejected by v06.selector")

    def _entry_optional_cost(self, oc, spec) -> None:
        """0.3.38: `optionalCost` {"kind", "from", "card"} on an entry replacement (manifest entryReplacements.optionalCost;
        `_entry_rules` judges kind, since and node)."""
        if _kind(oc) != "Object":
            self._reject("Structure", "replacement: optionalCost must be an object")
            return
        for key in oc:
            if key not in ("kind", "from", "card", "amount"):
                self._reject("Structure", f"replacement: optionalCost key {key!r} is not declared")
        if oc.get("kind") == "reveal":
            if oc.get("from") not in _get(spec, "from"):
                self._reject("Vocabulary", f"replacement: optionalCost from {oc.get('from')!r} is not declared")
            card = oc.get("card")
            if _kind(card) != "Object":
                self._reject("Structure", "replacement: a reveal cost needs a card selector")
            else:
                for key in card:
                    if key not in _get(spec, "cardFields"):
                        self._reject("Unimplemented", f"replacement: optionalCost card field {key!r} is not declared")

    def _unless(self, cond, table) -> None:
        where = "replacement unless"
        if _kind(cond) != "Object":
            self._reject("Structure", f"{where}: a condition must be an object")
            return
        name = _str(cond, "condition")
        if name not in _get(table, "conditions"):
            self._reject("Vocabulary", f"{where}: condition {name!r} is not in entryReplacements.unless.conditions")
            return
        keys = {"controls": ("condition", "selector", "atLeast"),
                "opponents": ("condition", "atLeast")}.get(name, ("condition", "of"))
        for key in cond:
            if key not in keys:
                self._reject("Structure", f"{where}: key {key!r} does not belong to condition {name!r}")
        if name == "any":
            parts = cond.get("of")
            if _kind(parts) != "Array":
                self._reject("Structure", f"{where}: 'any' needs a list in 'of'")
            elif not parts:
                self._reject("Parameter", f"{where}: 'any' needs at least one condition")
            else:
                for part in parts:
                    self._unless(part, table)
        elif name == "not":
            self._unless(cond.get("of"), table)
        elif name == "opponents":
            # 0.3.38: "unless you have two or more opponents" (manifest unlessConditionsSince.opponents).
            if not _is_int32(cond.get("atLeast")):
                self._reject("Structure", f"{where}: 'opponents' needs an integer atLeast")
            elif cond["atLeast"] < 1:
                self._reject("Parameter", f"{where}: atLeast must be at least 1")
        else:
            if "atLeast" in cond:
                if not _is_int32(cond["atLeast"]):
                    self._reject("Structure", f"{where}: atLeast must be an integer")
                elif cond["atLeast"] < 1:
                    self._reject("Parameter", f"{where}: atLeast must be at least 1")
            self._unless_selector(cond.get("selector"), table)

    def _unless_selector(self, sel, table) -> None:
        where = "replacement unless"
        if _kind(sel) != "Object":
            self._reject("Structure", f"{where}: 'controls' needs a selector object")
            return
        extra = [k for k in sel if k not in _get(table, "selectorFields")]
        for key in extra:
            self._reject("Unimplemented", f"{where}: selector field {key!r} is not in "
                                          "entryReplacements.unless.selectorFields")
        if sel.get("of") not in _get(table, "selectorOf"):
            self._reject("Unimplemented", f"{where}: selector of {sel.get('of')!r} is not in "
                                          "entryReplacements.unless.selectorOf")
        elif not extra:
            before = len(self.bad)
            self._selector(sel, "conditionObject")      # field types and values, from v06.selector
            if len(self.bad) != before:
                self.details.append(f"{where}: selector rejected by v06.selector")

    def _replacement_fields(self, a) -> None:
        """Manifest `v06.replacementFields`: the fields a replacement ability takes, at each level."""
        for level, fields in (_prop(self.V, "replacementFields") or {}).items() \
                if _prop(self.V, "replacementFields") is not _MISSING else []:
            at = a if level == "ability" else _prop(a, level)
            if at is not _MISSING and _kind(at) == "Object" and any(not _has(fields, f) for f in at):
                self._bad("Structure")

    def _entry_rules(self, a) -> None:
        """0.3.38 (C# EntryRules; manifest `entryReplacements`): an entersBattlefield replacement before `since` is
        Unimplemented, and so is each batch 3 part before its own MINOR (nodesSince, scopesSince, unlessConditionsSince,
        optionalCost.since); the other scope takes `otherScopeNodes` only, and optionalCost takes its `kinds` (a `defined`
        kind is Unimplemented, any other Vocabulary)."""
        er = _prop(self.M, "entryReplacements")
        r = _prop(a, "replaces")
        if er is _MISSING or _kind(r) != "Object" or _str(r, "event") != _str(er, "event"):
            return

        def within(spec, key) -> bool:
            sv = _prop(spec, key)
            return sv is _MISSING or int(str(sv).split(".")[1]) <= self._minor

        if not within(er, "since"):
            self._bad("Unimplemented")
            return
        scope = _str(r, "scope") or "self"
        ins = _prop(a, "instead")
        node = (_str(ins, "node") or "") if _kind(ins) == "Object" else ""
        if not _has(_get(er, "scopes"), scope):
            self._bad("Vocabulary")
        elif _prop(er, "scopesSince") is not _MISSING and not within(er["scopesSince"], scope):
            self._bad("Unimplemented")
        if not _has(_get(er, "nodes"), node):
            self._bad("Vocabulary")
        elif _prop(er, "nodesSince") is not _MISSING and not within(er["nodesSince"], node):
            self._bad("Unimplemented")
        osn = _prop(er, "otherScopeNodes")
        if scope == "other" and osn is not _MISSING and not _has(osn, node):
            self._bad("Unimplemented")
        u = _prop(a, "unless")
        uc = _str(u, "condition") if _kind(u) == "Object" else None
        ucs = _prop(er, "unlessConditionsSince")
        if uc is not None and ucs is not _MISSING and not within(ucs, uc):
            self._bad("Unimplemented")
        oc, ocs = _prop(a, "optionalCost"), _prop(er, "optionalCost")
        if oc is not _MISSING and ocs is not _MISSING:
            k = _str(oc, "kind") if _kind(oc) == "Object" else None
            if not within(ocs, "since"):
                self._bad("Unimplemented")
            elif k is None or not _has(_get(ocs, "kinds"), k):
                self._bad("Unimplemented" if k is not None and _has(_get(ocs, "defined"), k) else "Vocabulary")
            elif not _has(_get(ocs, "nodes"), node):
                self._bad("Unimplemented")

    def _not_also_on_entry(self, c) -> None:
        """0.3.56 (607.2d; manifest resolutionChoice.notAlsoOnEntry): the kind chosen as the card enters is not chosen
        again in an effect list."""
        rc, abs_ = self._on("resolutionChoice"), _prop(c, "abilities")
        if rc is None or not _flag(rc, "notAlsoOnEntry") or _kind(abs_) != "Array":
            return
        on_entry = {_str(a["instead"], "choose") for a in abs_
                    if _kind(a) == "Object" and _str(a, "kind") == "replacement"
                    and _kind(_prop(a, "instead")) == "Object" and _str(a["instead"], "node") == "choose"}

        def again(x) -> bool:
            if _kind(x) == "Array":
                return any(again(y) for y in x)
            if _kind(x) != "Object":
                return False
            k = _str(x, _str(rc, "field"))
            return ((_str(x, "node") == _str(rc, "node") and k is not None and k in on_entry)
                    or any(n not in ("ability", "abilities") and again(y) for n, y in x.items()))

        if again(abs_) or again(c):
            self._bad("Unimplemented")
