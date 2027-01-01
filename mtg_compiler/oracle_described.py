"""Manifest oracle, one part. One effect on any permanent a card describes (0.50, D127; manifest `v06.describedTargets`)."""

from __future__ import annotations

import json

from .oracle_json import _MISSING, _canon, _flag, _get, _has, _kind, _prop, _str


class DescribedRules:
    """"Destroy target nonblack creature" as an ability's only effect. A part of `ManifestOracle` (`oracle_v06.py`),
    never used alone."""

    older = False        # C#: judging by the older rules alone
    described = False    # C#: inside such an effect

    def _mode_since(self, name):
        """C# ModeSince: the version from which the table `name` is asked in a mode (manifest `v06.modes.effectsSince`)."""
        return _prop(_prop(_prop(self.V, "modes"), "effectsSince"), name)

    def _not_in_mode(self, name, kind) -> bool:
        """C# NotInMode (D134): this spell is one mode of another, and the table isn't asked there."""
        if not self.as_mode:
            return False
        since = self._mode_since(name)
        return since is _MISSING or not self._since(since) or not _has(_get(_get(self.V, "modes"), "effectsKinds"), kind)

    def _version_before(self, name, since) -> str:
        """C# Older: the words of the older rules, `since`; in a mode the version before it took the table `name`."""
        return f"0.{int(str(self._mode_since(name)).split('.')[1]) - 1}" if self.as_mode else str(since)

    def _described_member_early(self, members) -> bool:
        """C# `selectors`: a keyword inside an `anyOf` member is read by a described effect only."""
        dt = self._on("describedTargets")
        return dt is not None and not self.described and any(
            _kind(e) == "Object" and any(_has(_get(dt, "anyOfMemberFields"), m) for m in e) for e in members)

    def _described_only(self, e, kind, node) -> bool:
        """C# `onlyHere`: a slot this kind of ability takes in a described effect only (several keywords at once)."""
        dt = self._on("describedTargets")
        slots = _prop(_get(dt, "onlyHere"), f"{kind}.{node}") if dt is not None else _MISSING
        return slots is not _MISSING and any(_has(slots, f) for f in e)

    def _described(self, v, kind, owner) -> bool:
        """C# Described: the manifest has a row for this one effect, and no older rule takes it."""
        dt = self._on("describedTargets")
        if self.older or self._not_in_mode("describedTargets", kind) or dt is None or len(v) > _get(dt, "maxEffects") or _kind(v[0]) != "Object":
            return False
        e = v[0]
        row, t = _prop(_get(dt, "effects"), _str(e, "node")), _prop(e, "target")
        if row is _MISSING or _kind(t) != "Object":
            return False
        own = len(t) == 1 and _flag(t, "self")
        slots = _get(row, "slots")
        if not _has(_get(row, "self" if own else "target"), kind):
            return False
        if not own and (_str(t, "of") != _str(dt, "of") or _str(t, "mode") != _str(dt, "mode")
                        or any(not _has(_get(dt, "fields"), f) for f in t) or not self._plain(t, _get(dt, "states"))):
            return False
        for name, x in e.items():
            if name not in ("node", "target") and not _has(slots, name) \
                    and not (name == "optional" and _has(_get(dt, "optional"), kind)):
                return False
            if _has(_get(dt, "notAmounts"), _str(x, "kind")):
                return False

        def listed(slot, words, must) -> bool:
            x = _prop(e, slot)
            return not must if x is _MISSING else isinstance(x, str) and _has(_get(dt, words), x)

        if _has(slots, "kind") and not listed("kind", "counterKinds", True) \
                or _has(slots, "duration") and not listed("duration", "durations", False) \
                or _has(slots, "destination") and not listed("destination", "destinations", True) \
                or _has(_get(dt, "notKeywords"), _str(e, "keyword")):
            return False
        until = _get(dt, "until")
        if "until" in e and not (_has(_get(until, "values"), _str(e, "until")) and _has(_get(until, "kinds"), kind)
                                 and _str(e, "destination") == _str(until, "destination")):
            return False
        if kind == "activated" and _prop(owner, "zone") is not _MISSING \
                and not _has(_get(_get(dt, "zones"), "self" if own else "target"), _str(owner, "zone")):
            return False
        if kind == "triggered" and (_prop(owner, "delayUntil") is not _MISSING
                                    or _prop(_prop(owner, "trigger"), "partner") is not _MISSING):
            return False
        return self._refused_before(v, kind, owner, self._version_before("describedTargets", _get(dt, "since")))

    def _plain(self, s, states) -> bool:
        """Every list holds words alone, `anyOf` plain members, `state` the states the table names."""
        for name, val in s.items():
            if name == "stats" or _kind(val) != "Array":
                continue
            for x in val:
                if name == "anyOf":
                    if _kind(x) != "Object" or not self._plain(x, states):
                        return False
                elif not isinstance(x, str) or (name == "state" and not _has(states, x)):
                    return False
        return True

    def _refused_before(self, v, kind, owner, since) -> bool:
        return not self._trial(str(since), True, lambda: self._effects(v, kind, owner))

    def _described_effect(self, e, kind, owner) -> None:
        self.described = True
        try:
            self._fields(e, _get(_get(_get(self.V, "effects"), _str(e, "node")), "slots"), kind, None, e, "node")
        finally:
            self.described = False
        t = e["target"]
        self._computed_amounts(kind, [e], not _flag(t, "self"))
        if kind != "spell":
            return
        # a spell's `targets` word says no more than the description
        words = _prop(_get(_get(_get(self.V, "selector"), "shorthands"), "target"), _str(owner, "targets"))
        word = json.loads(words) if words is not _MISSING else {}
        if _str(word, "mode") != "target" or _str(word, "of") != "permanent" \
                or any(_prop(t, f) is _MISSING or _canon(t[f]) != _canon(x) for f, x in word.items()):
            self._bad("Constraint")
