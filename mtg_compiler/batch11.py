"""Card batch 11 (ruling COMPILER-2026-12-23-c8d): the shapes of engine 0.3.55 / DSL v0.38, read only at DSL 0.38 or
later (I13) and only where the pinned manifest declares them (C3). Each reader takes a whole sentence and returns None
when any word is unread.
"""

from __future__ import annotations

import re

from .search import Refused
from .version import dsl_at_least

SINCE = "0.38"
ID = "P108_batch11"
_LAND = re.compile(r"You may play an additional land this turn\.?", re.I)


def additional_land(man: dict, dsl: str) -> list[dict] | Refused:
    since = man["v06"]["abilityKinds"]["spell"].get("effectsSince", {}).get("additionalLand")
    if since is None or not dsl_at_least(dsl, since):
        return Refused("additional_land", "the pinned manifest has no additional land play in a spell")
    return [{"node": "additionalLand", "target": "you", "count": 1}]


def read(sentence: str, man: dict, dsl: str) -> tuple[str, dict] | None:
    if not dsl_at_least(dsl, SINCE):
        return None
    s = sentence.strip()
    if not _LAND.fullmatch(s):
        return None
    built = additional_land(man, dsl)
    if isinstance(built, Refused):
        return ID, {"missing_only": {"construct": built.construct, "oraclePhrase": s,
                                     "proposedNodeShape": {"note": built.reason}}}
    return ID, {"spell": {"targets": "none", "effects": built}}
