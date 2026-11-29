"""Shared version constants for the MTG card compiler."""

from __future__ import annotations

import json
import re
from pathlib import Path

ENGINE_VERSION = "0.3.24"


_DSL_RE = re.compile(r"^(\d+)\.(\d+)(?:\.\d+)?$")


def manifest_dsl() -> str:
    """The DSL stamp the pinned manifest declares (C3): the one stamp every card is compiled and judged at."""
    path = Path(__file__).resolve().parents[1] / f"capabilities-{ENGINE_VERSION}.json"
    return json.loads(path.read_text(encoding="utf-8"))["dsl"]


def dsl_tuple(version: str) -> tuple[int, int]:
    """Parse a DSL version ("0.2", "0.5", "0.2.1") to (major, minor).

    Raises ValueError on anything else: a malformed stamp is a hard
    failure, never a silent fallback to some default contract.
    """
    m = _DSL_RE.match(str(version))
    if not m:
        raise ValueError(f"not a DSL version: {version!r}")
    return int(m.group(1)), int(m.group(2))


def dsl_at_least(version: str, floor: str) -> bool:
    """True when `version` is `floor` or a later MINOR of the same major.

    Every gate on DSL vocabulary goes through here — never `== "0.2"`.
    Each MINOR bump only adds vocabulary (the schema-diff gate rejects
    breaking changes without a new name), so a shape valid at 0.2 stays
    valid at every later 0.N and gates are monotone in the minor.
    A different MAJOR raises: across a breaking bump there is no safe
    answer, so the caller must be updated rather than guess.
    """
    v, f = dsl_tuple(version), dsl_tuple(floor)
    if v[0] != f[0]:
        raise ValueError(f"DSL major mismatch: {version!r} vs floor {floor!r}")
    return v[1] >= f[1]


def schema_version_for(schema: dict) -> str:
    """Derive the DSL stamp ("0.1", "0.2", ... "0.5") from a loaded schema.

    The schema files constrain their own `schemaVersion` property
    (v0.1 accepts only 0.1.x, v0.2 only 0.2.x, and so on), so emitted files
    must be stamped per the schema they were validated against — not per a
    global. A schema that names no version raises: there is no fallback to
    the live version (C4/C6).
    """
    sid = str((schema or {}).get("$id", ""))
    m = re.search(r"card-dsl\.v(0\.\d+)\.json", sid)
    if m:
        return m.group(1)
    title = str((schema or {}).get("title", ""))
    m = re.search(r"\bv(0\.\d+)\b", title)
    if m:
        return m.group(1)
    raise ValueError("schema names no DSL version: no $id card-dsl.v0.N.json "
                     "and no 'vN.N' in its title")
