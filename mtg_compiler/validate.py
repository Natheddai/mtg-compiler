"""JSON Schema validation against a vendored schema (C2). Without `jsonschema` this raises, so a
missing dependency can never pass a card quietly."""

from __future__ import annotations

import json
from pathlib import Path


def load_schema(schema_path: str | Path) -> dict:
    return json.loads(Path(schema_path).read_text(encoding="utf-8"))


def validate_against_schema(card_file: dict, schema: dict) -> list[str]:
    """Validate a full file ({schemaVersion, cards:[...]}) against the schema (draft 2020-12).
    The returned list holds human-readable errors (empty = valid)."""
    try:
        from jsonschema import Draft202012Validator  # type: ignore
    except ImportError as e:
        raise RuntimeError("jsonschema is not installed; install it "
                           "(pip install -r requirements.txt)") from e
    errors = sorted(Draft202012Validator(schema).iter_errors(card_file), key=lambda e: list(e.path))
    return [f"{'/'.join(str(p) for p in e.path)}: {e.message}" for e in errors]
