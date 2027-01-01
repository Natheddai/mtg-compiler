"""Manifest oracle, one part. One effect on every permanent a card describes, proliferate and scry in more places (0.52, D133;
manifest `v06.describedGroups`)."""

from __future__ import annotations

from .oracle_json import _MISSING, _canon, _get, _has, _kind, _prop, _str


class GroupedRules:
    """"Destroy all white creatures" as an ability's only effect. A part of `ManifestOracle` (`oracle_v06.py`), never used
    alone."""

    def _grouped(self, v, kind, owner) -> bool:
        """C# Grouped: the manifest has a row for this one effect in this kind of ability, and no older rule takes it."""
        dg = self._on("describedGroups")
        if self.older or self._not_in_mode("describedGroups", kind) or dg is None or len(v) > _get(dg, "maxEffects") or _kind(v[0]) != "Object":
            return False
        e = v[0]
        node, t = _str(e, "node"), _prop(e, "target")
        group = _kind(t) == "Object" and _str(t, "of") == _str(dg, "of") and _str(t, "mode") == _str(dg, "mode")
        row = _prop(_get(dg, "effects" if group else "places"), node) if node is not None else _MISSING
        if row is _MISSING or not _has(_get(row, "kinds"), kind):
            return False
        if group:
            who = _str(t, "controller")
            if any(not _has(_get(dg, "fields"), f) for f in t) or not self._plain(t, _get(dg, "states")) \
                    or who is not None and not _has(_get(dg, "controllers"), who) \
                    or _prop(t, "other") is not _MISSING and not _has(_get(dg, "otherIn"), kind):
                return False
        elif _prop(_get(_get(_get(self.V, "effects"), node), "slots"), "target") is _MISSING:
            if t is not _MISSING:
                return False
        elif t is _MISSING or _canon(t) != '{"controller":"you","of":"player"}':
            return False
        return self._grouped_fields(e, _get(row, "slots"), dg) and self._grouped_owner(kind, owner, dg) \
            and self._refused_before(
                v, kind, owner, self._version_before("describedGroups", _get(_get(self.V, "describedTargets"), "since")))

    def _grouped_fields(self, e, slots, dg) -> bool:
        """The effect says nothing beside what its row lists, in the table's words."""
        if any((name not in ("node", "target") and not _has(slots, name)) or _has(_get(dg, "notAmounts"), _str(x, "kind"))
               for name, x in e.items()):
            return False
        counter, lasts = _str(e, "kind"), _prop(e, "duration")
        return (not _has(slots, "kind") or counter is not None and _has(_get(dg, "counterKinds"), counter)) \
            and (lasts is _MISSING or isinstance(lasts, str) and _has(_get(dg, "durations"), lasts)) \
            and not _has(_get(dg, "notKeywords"), _str(e, "keyword"))

    def _grouped_owner(self, kind, owner, dg) -> bool:
        if kind == "activated" and _prop(owner, "zone") is not _MISSING and not _has(_get(dg, "zones"), _str(owner, "zone")):
            return False
        return kind != "triggered" or _prop(owner, "delayUntil") is _MISSING \
            and _prop(_prop(owner, "trigger"), "partner") is _MISSING

    def _grouped_effect(self, v, kind, owner) -> None:
        e, self.described = v[0], True
        try:
            self._fields(e, _get(_get(_get(self.V, "effects"), _str(e, "node")), "slots"), kind, None, e, "node")
        finally:
            self.described = False
        self._computed_amounts(kind, v, False)
        targets = _prop(owner, "targets")
        if kind == "spell" and targets is not _MISSING and targets != "none":
            self._bad("Constraint")
