"""C4/C8 audit: every branch a pattern regex accepts must be consumed by its builder."""
from mtg_compiler.version import ENGINE_VERSION
import json
from pathlib import Path

import pytest

from mtg_compiler import patterns
from mtg_compiler.pipeline import compile_one
from mtg_compiler.patterns import match_pattern
from mtg_compiler.render import roundtrip_diff

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = json.loads((ROOT / "schema" / "card-dsl.v0.5.json").read_text(encoding="utf-8"))
CAPS = json.loads((ROOT / f"capabilities-{ENGINE_VERSION}.json").read_text(encoding="utf-8"))
MV = "Exile target creature with mana value 3 or less."


def _card(text, type_line="Instant", name="Audit Probe"):
    return {"oracle_id": "audit-" + name.lower().replace(" ", "-"), "name": name, "mana_cost": "{2}{W}",
            "type_line": type_line, "oracle_text": text, "color_identity": ["W"], "layout": "normal",
            "set": "tst", "set_type": "expansion", "games": ["paper"]}


def _status(text, **kw):
    return compile_one(_card(text, **kw), SCHEMA, CAPS)


@pytest.mark.parametrize("text", [MV, "Return target creature with mana value 3 or less.",
                                  "Exile target creature to its owner's hand."])
def test_p021_rejects_clauses_it_cannot_carry(text):
    assert _status(text)["status"] == "unparseable"


def test_p021_still_matches_bounce():
    assert _status("Return target creature to its owner's hand.")["card"]["spell"]["effects"][0]["destination"] == "hand"


@pytest.mark.parametrize("text", ["Create a 1/1 Goblin creature token with haste.",
                                  "Create a 1/1 Goblin creature token with flying and haste.",
                                  "Create a 1/1 Goblin creature token with vigilance."])
def test_p019_rejects_unconsumed_keywords(text):
    assert _status(text, type_line="Sorcery")["status"] == "unparseable"


def test_p019_flying_still_compiles():
    c = _status("Create a 1/1 Goblin creature token with flying.", type_line="Sorcery")["card"]
    assert c["spell"]["effects"][0]["keywords"] == ["flying"]


# C8 (owed test): every pattern in patterns.PATTERNS must have a dedicated
# negative (must-not-match) test above, or be named here. This allowlist may
# only SHRINK -- a pattern added to PATTERNS must ship with its own negative
# case, never be added to this set. Current size (reported in reports/): 26.
PATTERNS_WITHOUT_NEGATIVE_CASE = {
    "P001_land_mana", "P002_draw_spell", "P003_destroy", "P004_counter",
    "P005_gainlife_spell", "P006_etb_draw", "P007_dies_draw", "P008_leaves_draw",
    "P009_attacks_draw", "P010_dealsdamage_draw", "P011_upkeep_gain",
    "P012_endstep_draw", "P013_draw_gain", "P014_anthem", "P015_intervening_controls",
    "P016_delayed_endstep", "P017_lose_life_opponents", "P018_damage_spell",
    "P020_counters", "P022_modal", "P023_until_eot_team", "P024_anthem_yours",
    "P025_destroy_all", "P026_commander_trigger", "P027_replacement_dies_exile",
    "P028_exile_target_creature",
}

# Patterns covered by a dedicated negative-case test elsewhere in this file.
_PATTERNS_WITH_NEGATIVE_CASE = {"P021_movezone", "P019_token"}


def test_every_pattern_has_a_negative_case_or_is_allowlisted():
    """C8 (owed test): loops over every pattern in patterns.PATTERNS and
    checks each one has a negative (must-not-match) case -- either a
    dedicated test in this file, or an explicit entry in the allowlist
    above. The allowlist may only shrink, never grow: a new pattern must
    ship with its own negative case, not be added here."""
    all_ids = {p["id"] for p in patterns.PATTERNS}
    assert PATTERNS_WITHOUT_NEGATIVE_CASE | _PATTERNS_WITH_NEGATIVE_CASE == all_ids, (
        "pattern set changed: give the new/removed pattern a negative case, "
        "or update PATTERNS_WITHOUT_NEGATIVE_CASE (shrink only)"
    )
    assert PATTERNS_WITHOUT_NEGATIVE_CASE.isdisjoint(_PATTERNS_WITH_NEGATIVE_CASE)
    assert len(PATTERNS_WITHOUT_NEGATIVE_CASE) <= 26, (
        "allowlist grew -- a pattern without a negative case was added; "
        "it must ship with one instead of being allowlisted"
    )
