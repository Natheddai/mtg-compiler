"""What a continuous bonus says after its subject: "gets +1/+2 and has flying and vigilance", "can't attack or block".
Used for an Aura's host (`auras.py`) and a named group (`group_bonus.py`)."""

from __future__ import annotations

import re

from . import grants
from .search import Refused

_PT = re.compile(r"gets? (?P<p>[+-]\d+)/(?P<t>[+-]\d+)")
_NEXT = re.compile(r"(?:, and |, | and )(?=(?:gets?|has|have|can't|is|are|loses?|doesn't|attacks?) )")
_CANT = {"can't attack": ["cant_attack"], "can't block": ["cant_block"], "can't attack or block": ["cant_attack", "cant_block"],
         "can't be blocked": ["cant_be_blocked"]}


def read(body: str, affected: dict, man: dict, dsl: str, *, cant: bool, quoted: bool) -> list[dict] | Refused | None:
    """`body` without its period -> one static per part, in printed order; None when any word is unread (C4). `cant`: the
    "can't" phrases are read; `quoted`: an ability granted in quotes is read, unless it names the granting card."""
    quotes = re.findall(r'"([^"]*)"', body)
    if quotes and (not quoted or any("~" in q for q in quotes)):
        return None
    held = iter(range(len(quotes)))
    parts, seen = [], set()
    for text in _NEXT.split(re.sub(r'"[^"]*"', lambda _m: f"Q{next(held)}", body)):
        m = _PT.fullmatch(text)
        if m:
            p, t = int(m["p"]), int(m["t"])
            got = [{"static": "modifyPT", "power": p, "toughness": t}] if p or t else None
        elif cant and text in _CANT:
            got = [{"static": "grantKeyword", "keyword": k} for k in _CANT[text]]
        elif re.match(r"ha(?:s|ve) ", text):
            got = []
            for phrase in grants._split_list(text.split(" ", 1)[1]):
                item = None if phrase.startswith("can't") else grants.grant_item(phrase, man, dsl, quotes)
                if item is None or isinstance(item, Refused):
                    return item
                got.append(item)
        else:
            got = None
        if not got:
            return None
        for item in got:
            key = repr(sorted(item.items(), key=lambda kv: kv[0]))
            if key in seen or (item["static"] == "modifyPT" and any("modifyPT" in k for k in seen)):
                return None
            seen.add(key)
        parts += got
    return [{"kind": "static", **p, "affected": dict(affected), "duration": "indefinite"} for p in parts]
