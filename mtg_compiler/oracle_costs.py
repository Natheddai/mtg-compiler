"""Manifest oracle, one part. Costs: mana symbols, activation and additional costs."""

from __future__ import annotations

import re

from .oracle_json import _MISSING, _canon, _get, _has, _kind, _prop, _str


class CostRules:
    """Costs: mana symbols, activation and additional costs. A part of `ManifestOracle` (`oracle_v06.py`), never used alone."""

    def _mana_cost(self, obj) -> None:
        """Divergence from the C# reference, ruling COMPILER-2026-11-27-b0e43da item 3b (O-14): the reference
        applies `manaPattern` only to mana-typed slots, but the engine's loader applies it to a card's own
        `manaCost` ("Unknown mana symbol": hybrid and Phyrexian symbols). The manifest declares the pattern
        (`v06.manaPattern`, "the regex a mana cost string must match"), so the oracle reads it here too (C3).
        An absent or empty cost (a land) is not a cost string and is left alone."""
        pattern = _prop(self.V, "manaPattern")
        cost = _prop(obj, "manaCost")
        if pattern is _MISSING or not isinstance(cost, str) or cost == "":
            return
        # 0.3.38: a hybrid cost reads from `manaPatternHybrid`'s `since`; a symbol `_name_symbols` named is already its cause.
        if self._x_ok(cost, "manaCost"):          # D96
            return
        if not re.search(pattern, cost) and not self._hybrid_ok(cost) and not self._phyrexian_ok(cost, "manaCost") \
                and not self._unknown_symbols(cost, "manaCost"):
            self._bad("Parameter")

    def _mana_cost_symbols(self, o) -> None:
        """0.3.21 (C# ManaCostSymbols, manifest `v06.manaCostUnimplementedSymbols`, 107.3a): a mana cost
        holding one of these symbols is Unimplemented."""
        syms = _prop(self.V, "manaCostUnimplementedSymbols")
        mc = _str(o, "manaCost")
        if syms is _MISSING or mc is None:
            return
        if self._x_ok(mc, "manaCost"):             # D96 (manifest manaPatternX)
            return
        if not self._x_read():
            for sym in syms:
                if "{" + str(sym) + "}" in mc:
                    self._bad("Unimplemented")
        self._name_symbols(mc, "manaCost", x_ok=self._x_read())

    def _hybrid_in_version(self) -> bool:
        h = _prop(self.V, "manaPatternHybrid")
        return h is not _MISSING and self._in_version(h)

    def _hybrid_ok(self, text: str) -> bool:
        return self._hybrid_in_version() and isinstance(text, str) and re.search(_get(_get(self.V, "manaPatternHybrid"), "pattern"), text) is not None

    def _phyrexian_where(self, where) -> dict | None:
        """0.3.42 (manifest `v06.manaPatternPhyrexian`, 107.4f): its spec when ``where`` is one of its `where` places and
        the stamp is at its `since`. Divergence from the C# reference, which does not read the key (O-14's reasoning:
        the manifest declares where the loader accepts the symbol, C3)."""
        ph = _prop(self.V, "manaPatternPhyrexian")
        if ph is _MISSING or where is None or not self._in_version(ph) or not _has(_get(ph, "where"), where):
            return None
        return ph

    def _phyrexian_ok(self, text, where) -> bool:
        ph = self._phyrexian_where(where)
        return ph is not None and isinstance(text, str) and re.search(_get(ph, "pattern"), text) is not None

    def _unknown_symbols(self, text: str, where: str | None = None, x_ok: bool = False) -> list[str]:
        """0.3.38 (C# NameSymbols, manifest `v06.manaSymbolUnknown`, F1): the symbols of ``text`` that neither
        `manaPattern` nor (from its `since`) `manaPatternHybrid` reads, and that `manaCostUnimplementedSymbols` doesn't
        already name."""
        if _prop(self.V, "manaSymbolUnknown") is _MISSING or _prop(self.V, "manaPattern") is _MISSING:
            return []
        us = _prop(self.V, "manaCostUnimplementedSymbols")
        known = {str(x) for x in us} if us is not _MISSING else set()
        if not x_ok and self._x_read():
            known = set()                          # D96: {X} anywhere else is named too
        out = []
        for m in re.finditer(r"\{([^}]*)\}", text):
            tok = m.group(1).strip().upper()
            sym = "{" + tok + "}"
            if not tok or tok in known or re.search(_get(self.V, "manaPattern"), sym):
                continue
            if self._hybrid_in_version() and re.search(_get(_get(self.V, "manaPatternHybrid"), "pattern"), sym):
                continue
            if self._phyrexian_ok(sym, where):  # 0.3.42: Phyrexian symbols, only where the manifest lists
                continue
            out.append(sym)
        return out

    def _name_symbols(self, text: str, where: str | None = None, x_ok: bool = False) -> bool:
        """Each unknown symbol is the cause `manaSymbolUnknown` names. True when one was named."""
        named = self._unknown_symbols(text, where, x_ok)
        for _ in named:
            self._bad(str(_get(self.V, "manaSymbolUnknown")))
        return bool(named)

    def _costs(self, v, kind) -> None:
        if _kind(v) != "Array":
            self._bad("Structure")
            return
        spec = _get(_get(self.V, "abilityKinds"), kind)
        cost_kinds = _get(_get(self.V, "costs"), "kinds")
        n, all_impl, seen = 0, True, set()
        for c in v:
            n += 1
            if _kind(c) != "Object":
                self._bad("Structure")
                all_impl = False
                continue
            cn = _str(c, "cost")
            if cn is None:
                self._bad("Structure")
                all_impl = False
                continue
            ck = _prop(cost_kinds, cn)
            if ck is _MISSING or not self._in_version(ck):
                self._bad("Vocabulary")
                all_impl = False
                continue
            cpos = "activated" if kind == "keyword" else kind
            slot_costs = _get(spec, "costs")
            if not _has(_get(ck, "positions"), cpos) or (len(slot_costs) > 0 and not _has(slot_costs, cn)):
                self._bad("Slot")
                all_impl = False
                continue
            before = len(self.bad)
            self._fields(c, _get(ck, "params"), "cost", None, c, "cost")
            cs = _prop(c, "selector")
            zrc = self._zr_on()
            if len(_get(ck, "objectScope")) > 0 and _kind(cs) == "Object" \
                    and len(self.bad) == before and _canon(cs) != '{"self":true}' \
                    and not (cn == "sacrifice" and kind == "activated" and zrc is not None
                             and self._zr_sacrifice_chosen(cs, zrc)):   # 0.3.49: "Sacrifice a land"
                self._bad("Constraint")
            if not _has(_get(spec, "costsImplemented"), cn):
                all_impl = False
            first = cn not in seen
            seen.add(cn)
            if not first and _prop(spec, "implementedCostsMax") is not _MISSING:
                all_impl = False
        if n == 0:
            self._bad("Structure")
        else:
            mx = _prop(spec, "implementedCostsMax")
            too_many = n > mx if mx is not _MISSING else n != _get(spec, "implementedCosts")
            if not all_impl or too_many:
                self._bad("Unimplemented")

    def _additional_costs(self, v) -> None:
        """0.3.48 (manifest v06.spellAdditionalCosts): a spell's additional costs, each a known cost with its params;
        implemented when its kind is in `costs`, its fields are among `fields` (plus `cost`), and there are at most `max`."""
        if _kind(v) != "Array" or len(v) == 0:
            self._bad("Structure")
            return
        sac = _get(self.V, "spellAdditionalCosts")
        for c in v:
            cn = _str(c, "cost") if _kind(c) == "Object" else None
            if cn is None:
                self._bad("Structure")
                return
            ck = _prop(_get(_get(self.V, "costs"), "kinds"), cn)
            if ck is not _MISSING and not self._in_version(ck):
                ck = _MISSING
            if ck is _MISSING:
                self._bad("Vocabulary")
                return
            before = len(self.bad)
            self._fields(c, _get(ck, "params"), "cost", None, c, "cost")
            if len(self.bad) != before:
                return
            if not _has(_get(sac, "costs"), cn) or any(x != "cost" and not _has(_get(sac, "fields"), x) for x in c):
                self._bad("Unimplemented")
                return
        if len(v) > _get(sac, "max"):
            self._bad("Unimplemented")
