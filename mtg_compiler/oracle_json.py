"""Manifest oracle, one part. Reading JSON as the C# reference does: kinds, comparison, matchers and paths."""

from __future__ import annotations

import decimal
import json
import re
from dataclasses import dataclass, field


class OracleManifestError(Exception):
    """The manifest lacks something the reference algorithm dereferences."""


class OracleScopeError(Exception):
    """The input is not a v0.6+ file, so the oracle gives no verdict."""


@dataclass(frozen=True)
class Result:
    supported: bool
    cause: str | None
    causes: tuple[str, ...] = field(default_factory=tuple)
    # Named reasons, today only from the replacement check. Not part of as_dict: the C# comparison is on causes.
    details: tuple[str, ...] = field(default_factory=tuple)

    def as_dict(self) -> dict:
        return {"supported": self.supported, "cause": self.cause, "causes": list(self.causes)}


# ---------------------------------------------------------------- JSON kinds
# System.Text.Json's JsonValueKind, for parsed Python values.

def _kind(x) -> str:
    if x is _MISSING:
        return "Undefined"  # default(JsonElement): an absent property
    if x is None:
        return "Null"
    if x is True:
        return "True"
    if x is False:
        return "False"
    if isinstance(x, str):
        return "String"
    if isinstance(x, (int, float)):
        return "Number"
    if isinstance(x, list):
        return "Array"
    if isinstance(x, dict):
        return "Object"
    raise TypeError(f"not a JSON value: {type(x).__name__}")


def _is_int32(x) -> bool:
    """JsonElement.TryGetInt32: an integer literal that fits in int32."""
    return _kind(x) == "Number" and isinstance(x, int) and -2**31 <= x < 2**31


def _ordinal(s: str) -> bytes:
    """StringComparer.Ordinal sorts by UTF-16 code unit."""
    return s.encode("utf-16-be", "surrogatepass")


def _raw(x) -> str:
    return json.dumps(x, ensure_ascii=False, separators=(",", ":"))


def _permanent_card_in_graveyard(v) -> bool:
    """Manifest $permanentCardInGraveyard: a targeted card in a graveyard, artifact or creature (`types` with one of
    the two, or `anyTypes` with both), optionally yours or an opponent's."""
    if _str(v, "of") != "card" or _str(v, "zone") != "graveyard" or _str(v, "mode") != "target":
        return False
    if any(f not in ("of", "zone", "mode", "types", "anyTypes") and not (f == "controller" and v[f] in ("you", "opponent"))
           for f in v):
        return False
    one, both = _prop(v, "types"), _prop(v, "anyTypes")
    if (one is _MISSING) == (both is _MISSING):
        return False
    names = one if one is not _MISSING else both
    return (_kind(names) == "Array" and all(n in ("Artifact", "Creature") for n in names)
            and len(set(names)) == len(names) == (1 if one is not _MISSING else 2))


def _retarget_rows(v) -> bool:
    """Manifest $retargetRows: in order, without overlap, not bound by the die (a number is added to it)."""
    on = '"target":{"mode":"target","of":"spellOrAbility","withTargets":true}}'
    change = '{"node":"chooseNewTargets",' + on
    copy = '{"newTargets":"choose","node":"copySpell",' + on
    if _kind(v) != "Array" or not v:
        return False
    low = 1
    for i, r in enumerate(v):
        if _kind(r) != "Object" or any(f not in ("min", "max", "effects") for f in r):
            return False
        mn, mx, ef = _prop(r, "min"), _prop(r, "max"), _prop(r, "effects")
        if mn is _MISSING or not (_is_int32(mn) and mn >= low):
            return False
        if mx is not _MISSING:
            if not (_is_int32(mx) and mn <= mx < 2**31 - 1):
                return False
            low = mx + 1
        elif i != len(v) - 1:
            return False
        if ef is _MISSING or _canon(ef) not in (f"[{change}]", f"[{change},{copy}]"):
            return False
    return True


def _canon(e) -> str:
    k = _kind(e)
    if k == "Object":
        return "{" + ",".join(json.dumps(n) + ":" + _canon(e[n])
                              for n in sorted(e, key=_ordinal)) + "}"
    if k == "Array":
        items = [_canon(x) for x in e]
        if all(_kind(x) in ("String", "Number") for x in e):
            items.sort(key=_ordinal)
        return "[" + ",".join(items) + "]"
    return _scalar(e)


_DECIMAL_MAX = decimal.Decimal("79228162514264337593543950335")  # System.Decimal.MaxValue


def _scalar(e) -> str:
    """C# Scalar (0.3.3, F5): a scalar by its decoded value. A number is its
    decimal value (TryGetDecimal + "G29"), so 1, 1.0 and 1E0 are one value;
    past decimal range, its double. The text form differs from .NET's, but only
    equality and a consistent sort order are ever used, and both hold."""
    if _kind(e) != "Number":
        return _raw(e)
    try:
        d = decimal.Decimal(e) if isinstance(e, int) else decimal.Decimal(repr(e))
    except (decimal.InvalidOperation, ValueError):
        return repr(float(e))
    if abs(d) > _DECIMAL_MAX:
        try:
            return repr(float(e))
        except OverflowError:
            return "inf" if e > 0 else "-inf"
    return "0" if d == 0 else format(d.normalize(), "f")


def _same(a, b) -> bool:
    """C# Same (0.3.3): same JSON kind and same canonical form (object keys and
    scalar arrays sorted, scalars decoded)."""
    ka, kb = _kind(a), _kind(b)
    return ka == kb and (ka in ("True", "False") or _canon(a) == _canon(b))


def _is_white(s: str) -> bool:
    """string.IsNullOrWhiteSpace (Char.IsWhiteSpace; Python's isspace also
    counts U+001C..U+001F, which .NET does not)."""
    return all(ch.isspace() and ch not in "\x1c\x1d\x1e\x1f" for ch in s)


# ---------------------------------------------------------------- small readers

_MISSING = object()


def _has(arr, s) -> bool:
    return isinstance(arr, list) and any(isinstance(x, str) and x == s for x in arr)


def _prop(o, n):
    if isinstance(o, dict) and n in o:
        return o[n]
    return _MISSING


def _str(o, n):
    v = _prop(o, n)
    return v if isinstance(v, str) else None


def _flag(o, n) -> bool:
    return _prop(o, n) is True


def _get(o, n):
    """JsonElement.GetProperty: the reference throws when it is absent."""
    if not isinstance(o, dict) or n not in o:
        raise OracleManifestError(f"manifest has no {n!r}")
    return o[n]


def _json_same(x, y) -> bool:
    """C# JsonSame: objects by key set and value, anything else by its JSON text (so `true` is not `1`)."""
    if isinstance(x, dict) and isinstance(y, dict):
        return len(x) == len(y) and all(k in x and _json_same(x[k], v) for k, v in y.items())
    return json.dumps(x) == json.dumps(y)


def _also_slot(e, name, tt) -> bool:
    """0.3.35 (C# AlsoSlot): slot ``name`` of effect ``e`` is ``triggerTarget.implementsAlso[node].slot`` and every slot
    named in its ``with`` holds that value."""
    node = _prop(e, "node")
    if not isinstance(e, dict) or not isinstance(node, str):
        return False
    a = _prop(_prop(tt, "implementsAlso"), node)
    if a is _MISSING or _str(a, "slot") != name:
        return False
    return all(_prop(e, k) is not _MISSING and _json_same(_prop(e, k), v) for k, v in _get(a, "with").items())


def type_set_refusal(types, v06) -> str | None:
    """Why this set of card types (each already in `cardTypes`) does not load, or None when it does (CR 300.2).

    Read only from the manifest (C3). Engine 0.3.33 (`v06.cardTypeSets`): a set loads when every type in it
    is `combinable`, or when it is exactly one type; the list is a set (a type written twice counts once).
    An `alone` type with any other type, or a type outside `combinable`, is refused with that type named.
    Never looser than the engine's own oracle (which checks only the `alone` rule). A manifest without the
    key (before 0.3.33) keeps the single-type rule."""
    distinct = list(dict.fromkeys(types))
    if len(distinct) == 1:
        return None
    sets = _prop(v06, "cardTypeSets")
    if sets is _MISSING:
        return f"types {distinct}: this manifest loads one card type only"
    combinable, alone = _get(sets, "combinable"), _get(sets, "alone")
    for t in distinct:
        if _has(alone, t):
            return f"type {t!r} loads only alone (v06.cardTypeSets.alone), not with {distinct}"
    for t in distinct:
        if not _has(combinable, t):
            return f"type {t!r} is not in v06.cardTypeSets.combinable"
    return None

def _fields_text(e) -> str:
    """E9a (C# E9aO): a condition as text: its fields in name order, "k=v" joined by ","."""
    if _kind(e) != "Object":
        return "?"
    return ",".join(f"{n}={e[n] if isinstance(e[n], str) else _raw(e[n])}" for n in sorted(e, key=_ordinal))


def _unchosen(card) -> bool:
    """E9a (C# Unchosen): some {"chosen": kind} has no earlier `choose` in its list and no entry choice on its card."""
    abs_ = _prop(card, "abilities")
    entry = [_str(a["instead"], "choose") for a in abs_
             if _str(a, "kind") == "replacement" and _str(_prop(a, "instead"), "node") == "choose"] \
        if _kind(abs_) == "Array" else []

    def loose(x, known) -> bool:
        if _kind(x) == "Array":
            return any([loose(e, known + [_str(y, "choice") for y in x[:n] if _str(y, "node") == "choose"])
                        for n, e in enumerate(x)])
        if _kind(x) != "Object":
            return False
        k = _str(x, "chosen")
        if k is not None:
            return k not in known
        return any(_unchosen(x) if n == "abilities" else loose(v, known) for n, v in x.items())

    return any(loose(v, entry) for v in card.values())


def _holds(m, root) -> bool:
    vals = _walk(root, _str(m, "path"))
    want = _prop(m, "value")
    op = _str(m, "op")
    if op == "present":
        return len(vals) > 0
    if op == "absent":
        return len(vals) == 0
    if op == "eq":
        return any(_same(x, want) for x in vals)
    if op == "ne":
        return any(not _same(x, want) for x in vals)
    if op == "in":
        if not isinstance(want, list):
            raise OracleManifestError(f"'in' needs an array value: {m!r}")
        return any(_same(x, y) for x in vals for y in want)
    raise OracleManifestError(f"unknown op {op!r}")


_SEG = re.compile(r"^([^\[]*)(?:\[(.*)\])?$")


def _walk(root, path: str) -> list:
    if path is None:
        raise OracleManifestError("constraint match has no path")
    cur = [root]
    for seg in path.split("."):
        br = seg.find("[")
        name, idx = (seg, None) if br < 0 else (seg[:br], seg[br + 1:-1])
        nxt = []
        for e in cur:
            ch = _prop(e, name)
            if ch is _MISSING or ch is None:
                continue
            if idx is None:
                nxt.append(ch)
            elif isinstance(ch, list):
                if idx == "*":
                    nxt.extend(ch)
                elif re.fullmatch(r"[+-]?\d+", idx.strip()) and 0 <= int(idx) < len(ch):
                    nxt.append(ch[int(idx)])
        cur = nxt
    return cur
