"""The card pool: which cards the compiler counts and builds at all (ruling COMPILER-2026-12-10-unset-ban).

Every card whose Oracle Cards entry has ``set_type == "funny"`` (the Un-sets, Unknown Event, joke promos) is
out of the pool, except the exact Oracle names in ``data/card-pool/unset-exceptions.json``. This is applied on
top of Commander legality, never instead of it. Every pool filter calls ``unset_ban_reason``; nothing else
names the list.
"""

from __future__ import annotations

import json
import unicodedata
from functools import lru_cache
from pathlib import Path

BANNED_SET_TYPES = frozenset({"funny"})
EXCEPTIONS_FILE = Path(__file__).resolve().parents[1] / "data" / "card-pool" / "unset-exceptions.json"


def _nfc(s: str) -> str:
    return unicodedata.normalize("NFC", s)


@lru_cache(maxsize=1)
def unset_exceptions() -> frozenset[str]:
    data = json.loads(EXCEPTIONS_FILE.read_text(encoding="utf-8"))
    return frozenset(_nfc(n) for n in data["allowed"])


def unset_ban_reason(entry: dict) -> str | None:
    """None when the card may be in the pool; otherwise why the Un-set ban removes it."""
    set_type = str(entry.get("set_type", "")).lower()
    if set_type not in BANNED_SET_TYPES:
        return None
    if _nfc(str(entry.get("name", ""))) in unset_exceptions():
        return None
    return f"un-set ban: set_type '{set_type}' ({entry.get('set', '')})"


def in_card_pool(entry: dict) -> bool:
    return unset_ban_reason(entry) is None
