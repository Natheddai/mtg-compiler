"""Shared version constants for the MTG card compiler."""

from __future__ import annotations

import re

SCHEMA_VERSION = "0.2"
PROMPT_VERSION = "v1"
LLM_MODEL = "offline-stub-v0"
ENGINE_VERSION = "0.2.13"
SCHEMA_ID = "https://perchance.org/mtg-engine/schema/card-dsl.v0.2.json"


def schema_version_for(schema: dict) -> str:
    """Derive the DSL stamp ("0.1" / "0.2") from a loaded schema dict.

    The schema files constrain their own `schemaVersion` property
    (v0.1 accepts only 0.1.x, v0.2 only 0.2.x), so emitted files must be
    stamped per the schema they were validated against — not per a global.
    Unknown shapes fall back to the live contract version.
    """
    sid = str((schema or {}).get("$id", ""))
    m = re.search(r"card-dsl\.v(0\.\d+)\.json", sid)
    if m:
        return m.group(1)
    title = str((schema or {}).get("title", ""))
    if "v0.2" in title:
        return "0.2"
    if "v0.1" in title:
        return "0.1"
    return SCHEMA_VERSION
