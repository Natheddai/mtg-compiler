"""Hardening guards (audit #8, #9, #11, #14). Each test fails if its guard is removed."""

from mtg_compiler.version import ENGINE_VERSION
import json
import sys
from pathlib import Path

import pytest

from mtg_compiler.pipeline import slug_id

ROOT = Path(__file__).resolve().parents[1]


def test_slug_id_folds_accents_but_stays_lossy_elsewhere():
    assert slug_id("Glóin") == "gloin"
    assert slug_id("Lim-Dûl's Vault") == "lim_dul_s_vault"
    assert slug_id("Fi\ufb01") == "fifi"  # NFKD expands compatibility ligatures
    # NFKD leaves Æ/Œ alone, so an explicit fold table handles them.
    assert slug_id("Æther Vial") == "aether_vial"
    assert slug_id("Lim-Dûl's Æther") == "lim_dul_s_aether"
    assert slug_id("Cœur") == "coeur" and slug_id("Œ") == "oe" and slug_id("æ") == "ae"
    assert slug_id("Gl in") == slug_id("Gl-in") == "gl_in"  # still lossy: two cards can share an id


def test_ci_fails_on_untracked_or_modified_output():
    ci = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    assert ci.count("git diff --exit-code output/v06/") == 2  # corpus line, deck report
    assert ci.count('test -z "$(git status --porcelain output/v06/)"') == 2


# --- small code guards ----------------------------------------------------

def test_schema_version_for_raises_without_a_version():
    from mtg_compiler.version import schema_version_for
    for schema in ({}, {"$defs": {}}, {"title": "no version here"}):
        with pytest.raises(ValueError):
            schema_version_for(schema)
    assert schema_version_for({"$id": "https://x/card-dsl.v0.5.json"}) == "0.5"


def test_validator_fails_loudly_without_jsonschema(monkeypatch):
    from mtg_compiler.validate import validate_against_schema
    monkeypatch.setitem(sys.modules, "jsonschema", None)  # import raises ImportError
    file = {"schemaVersion": "0.26", "cards": []}
    with pytest.raises(RuntimeError, match="jsonschema"):
        validate_against_schema(file, {})


def test_requirements_pin_jsonschema_exactly():
    import re
    req = (ROOT / "requirements.txt").read_text(encoding="utf-8")
    assert re.search(r"^jsonschema==\d+\.\d+\.\d+$", req, re.M)
    assert not (ROOT / "VENDORED-engine-0.2.16.sha256").exists()


def test_requirements_pin_every_package_exactly():
    # Ruling COMPILER-2026-12-12-ci-hardening item 3: every package, the ones jsonschema and
    # pytest pull in included, at one exact version (an environment marker may follow).
    import re
    req = (ROOT / "requirements.txt").read_text(encoding="utf-8")
    lines = [ln.strip() for ln in req.splitlines() if ln.strip() and not ln.lstrip().startswith("#")]
    loose = [ln for ln in lines if not re.fullmatch(r"[A-Za-z0-9._-]+==[0-9][0-9A-Za-z.]*(\s*;\s*.+)?", ln)]
    assert lines and loose == [], "not pinned with ==:\n" + "\n".join(loose)
    names = {re.split(r"==", ln, 1)[0].lower() for ln in lines}
    assert {"jsonschema", "pytest"} <= names
