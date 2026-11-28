"""Bracket fields: the fetch script's trim keeps the Commander-bracket inputs from bulk data."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from mtg_compiler.oracle_fields import trim_card  # noqa: E402

FULL = {"object": "card", "oracle_id": "bolt-x", "name": "Lightning Bolt", "type_line": "Instant",
        "mana_cost": "{R}", "oracle_text": "Lightning Bolt deals 3 damage to any target.", "layout": "normal",
        "games": ["paper"], "set_type": "expansion", "color_identity": ["R"], "cmc": 1.0, "edhrec_rank": 4,
        "game_changer": False, "legalities": {"commander": "legal", "standard": "not_legal"}}


def test_trim_keeps_the_bracket_inputs():
    t = trim_card({**FULL, "prices": {"usd": "1"}})
    assert {k: t[k] for k in ("cmc", "edhrec_rank", "game_changer", "legalities")} == \
        {k: FULL[k] for k in ("cmc", "edhrec_rank", "game_changer", "legalities")}
    assert "prices" not in t
