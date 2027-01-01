"""Manifest oracle, one part. Two or three effects that each work alone, together in one ability (0.51, D132; manifest
`v06.composedEffects`)."""

from __future__ import annotations

import json

from .oracle_json import _MISSING, _canon, _get, _has, _kind, _prop, _str

_PLAYERS = {'{"controller":"you","of":"player"}': "you", '{"mode":"each","of":"player"}': "eachPlayer",
            '{"controller":"opponent","mode":"each","of":"player"}': "eachOpponent"}


class ComposedRules:
    """"Destroy target artifact. You gain 3 life." A part of `ManifestOracle` (`oracle_v06.py`), never used alone."""

    def _about(self, t, ce) -> str | None:
        """C# About: whom an effect of a list acts on, in the table's words; None: nothing the table knows."""
        if _kind(t) != "Object" or _prop(t, "quantity") is not _MISSING:
            return None
        c, of, mode = _canon(t), _str(t, "of"), _str(t, "mode")
        if c == '{"self":true}':
            return "self"
        if _prop(t, "self") is not _MISSING:
            return None
        if mode == "target":
            return of if of is not None and _has(_get(ce, "chosen"), of) \
                and not (of == "permanent" and _prop(t, "zone") is not _MISSING) else None
        if of == "permanent":
            return "group" if mode == "each" else "triggerObject" if _str(t, "ref") == "triggerObject" and len(t) == 2 else None
        return _PLAYERS.get(c)

    def _composed(self, v, kind, owner) -> bool | None:
        """C# Composed. True: no older rule takes the list, the table takes each effect here and each is taken alone, about
        one target. False: all that, but two targets that differ. None: not a list for this rule."""
        ce = self._on("composedEffects")
        if self.older or self._not_in_mode("composedEffects", kind) or ce is None \
                or not _get(ce, "minEffectsInMode" if self.as_mode else "minEffects") <= len(v) <= _get(ce, "maxEffects"):
            return None
        if self.as_mode and len(v) == 1 and (self._described(v, kind, owner) or self._grouped(v, kind, owner)):
            return None             # one effect of a mode: D127's or D133's own
        trigger = _prop(owner, "trigger")
        if kind == "triggered" and any(_prop(owner, f) is not _MISSING or _prop(trigger, f) is not _MISSING
                                       for f in _get(ce, "triggerWithout")):
            return None
        said, chosen, nodes, groups, others, aimed = set(), [], [], [], False, False
        for e in v:
            node = _str(e, "node")
            row = _prop(_get(ce, "effects"), node) if node is not None else _MISSING
            if row is _MISSING or not self._in_version(row) or not _has(_get(row, "kinds"), kind):
                return None
            slot = _str(row, "targetSlot")
            if slot == "":      # the effect has no target and is yours
                on = "you" if _prop(e, "target") is _MISSING else None
            else:
                on = self._about(_prop(e, slot), ce)
            if on is None or not _has(_get(row, "on"), on) or not self._composed_fields(e, slot, row, ce):
                return None
            since = _prop(_get(row, "onSince"), on)
            if since is not _MISSING and not self._since(since):
                return None
            group = json.dumps(e[slot]) if on == "group" else ""    # the same group side by side, word for word
            if group and group in groups and groups[-1] != group and not _get(ce, "sameGroupApart"):
                return None
            groups.append(group)
            others = others or on == "group" and _prop(e[slot], "other") is not _MISSING
            aimed = aimed or on == "permanent"
            nodes.append(node)
            chosen.append(_has(_get(ce, "chosen"), on))
            if chosen[-1]:
                said.add(_canon(e[slot]))
        if others and aimed and not _get(ce, "otherBesideTarget"):
            return None
        # 605.1a: mana without a draw would be a mana ability, which keeps its older shapes
        if "addMana" in nodes and _str(ce, "activatedManaNeeds") not in nodes and kind == "activated" \
                or kind == "spell" and not said and _str(owner, "targets") not in (None, "none"):
            return None
        words = _get(_get(self.V, "describedTargets"), "since")
        was = self._version_before("composedEffects", words)          # older rules: the words before
        dg = self._on("describedGroups")
        now = str(words if dg is None else _get(dg, "since"))         # each effect alone: those, or the group rule's
        if self._trial(was, True, lambda: self._effects(v, kind, owner)):
            return None
        only = _prop(_get(ce, "onlyInList"), kind)
        for e, picks in zip(v, chosen):
            if only is not _MISSING and _has(only, _str(e, "node")):
                fields = _get(_get(_get(self.V, "effects"), _str(e, "node")), "slots")
                if not self._trial(now, False, lambda: self._fields(e, fields, kind, None, e, "node")):
                    return None
                continue
            alone = {**owner, "effects": [e], **({"targets": "none"} if kind == "spell" and not picks else {})}
            if not self._trial(now, False, lambda: self._effects(alone["effects"], kind, alone)):
                return None
        return len(said) <= 1

    def _composed_fields(self, e, slot, row, ce) -> bool:
        """The effect says nothing beside what its row lists, in the table's words."""
        slots, since = _get(row, "slots"), _prop(row, "slotsSince")
        later = {name for name in e if (v := _prop(since, name)) is not _MISSING and not self._since(v)}
        if later or any((name not in ("node", slot) and not _has(slots, name)) or _has(_get(ce, "notAmounts"), _str(x, "kind"))
               for name, x in e.items()):
            return False
        lasts = _prop(e, "duration")
        return (lasts is _MISSING or isinstance(lasts, str) and _has(_get(ce, "durations"), lasts)) \
            and _str(e, "keyword") != "protection" \
            and (not _has(slots, "destination") or _has(_get(ce, "destinations"), _str(e, "destination"))) \
            and (not _has(slots, "attachment") or self._about(_prop(e, "attachment"), ce) == "self")

    def _trial(self, dsl, older, judge) -> bool:
        """True when `judge` finds nothing wrong at that version; this oracle's own findings stay as they were. Only the
        older rules are asked about a mode as a mode: an effect alone is judged as the spell it would be."""
        kept = self.bad, self.details, self.last_word, self.dsl, self.older, self.as_mode
        self.as_mode = self.as_mode and older
        self.bad, self.details, self.last_word, self.dsl, self.older = [], [], None, dsl, older
        try:
            judge()
            return not self.bad
        finally:
            self.bad, self.details, self.last_word, self.dsl, self.older, self.as_mode = kept
