"""Pay {X}, reveal the top X cards and take every card of the named kinds (DSL 0.45; shape `payXRevealTakeAll`).

P187  <trigger>, you may pay {X}. If you do, reveal the top X cards of your library, put all <A> [and <B>] cards from
      among them into your hand, then put the rest on the bottom of your library in a random order.
"""

from __future__ import annotations

import re

from . import batch2, cost_modifiers, mixed_mana
from .search import Refused
from .version import dsl_at_least

SINCE = "0.45"
_TEXT = re.compile(
    r"(?P<head>Whenever [^,]+), you may pay \{X\}\. If you do, reveal the top X cards of your library, put all "
    r"(?P<a>[A-Z][a-z]+)(?: and (?P<b>[A-Z][a-z]+))? cards from among them into your hand, then put the rest on the "
    r"bottom of your library in a random order\.")


def read(s: str, man: dict, dsl: str) -> dict | Refused | None:
    """The text of P187 as {"ability": ...}, a refusal, or None."""
    m = _TEXT.fullmatch(s) if dsl_at_least(dsl, SINCE) else None
    if m is None:
        return None
    subtypes = cost_modifiers._vocab(man)[2]
    words = [w for w in (m.group("a"), m.group("b")) if w]
    if len(set(words)) != len(words) or any(w not in subtypes for w in words):
        return Refused("look_top", f"{' and '.join(words)} are not different subtypes")
    head = batch2.parse_head(m.group("head"), man, dsl)
    if head is None or isinstance(head, Refused):
        return head
    effects = mixed_mana.shape("payXRevealTakeAll", man, dsl,
                               {"$cardFilters": [{"of": "card", "subtypes": [w]} for w in words]})
    if isinstance(effects, Refused):
        return effects
    return {"ability": {"kind": "triggered", "trigger": head[0], "effects": effects}}


def join(marked: list[tuple[str, bool]], dsl: str) -> list[tuple[str, bool]]:
    """The offer to pay and what paying does, as one text."""
    if not dsl_at_least(dsl, SINCE):
        return marked
    out: list[tuple[str, bool]] = []
    i = 0
    while i < len(marked):
        text = " ".join(" ".join(s.split()) for s, _ in marked[i:i + 2])
        if _TEXT.fullmatch(text):
            out.append((text, marked[i][1]))
            i += 2
        else:
            out.append(marked[i])
            i += 1
    return out
