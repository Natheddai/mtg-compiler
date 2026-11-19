"""Bracket fields (ruling intake-build, commit 3): game_changer,
legalities.commander, cmc and edhrec_rank are carried from bulk data into the
per-card index metadata, never into the DSL (C2); missing means null."""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from mtg_compiler.oracle_fields import trim_card  # noqa: E402
from mtg_compiler.pipeline import bracket_fields, run_compiler, write_outputs  # noqa: E402
from mtg_compiler.version import ENGINE_VERSION  # noqa: E402

SCHEMA = json.loads((ROOT / "schema" / "card-dsl.v0.5.json").read_text(encoding="utf-8"))
CAPS = json.loads((ROOT / f"capabilities-{ENGINE_VERSION}.json").read_text(encoding="utf-8"))
BOLT = {"object": "card", "oracle_id": "bolt-x", "name": "Lightning Bolt", "type_line": "Instant",
        "mana_cost": "{R}", "oracle_text": "Lightning Bolt deals 3 damage to any target.", "layout": "normal",
        "games": ["paper"], "set_type": "expansion", "color_identity": ["R"]}
FULL = {**BOLT, "cmc": 1.0, "edhrec_rank": 4, "game_changer": False,
        "legalities": {"commander": "legal", "standard": "not_legal"}}


def test_values_are_carried_as_given():
    assert bracket_fields(FULL) == {"cmc": 1.0, "commanderLegality": "legal", "edhrecRank": 4, "gameChanger": False}


def test_missing_is_null_never_guessed():
    assert bracket_fields(BOLT) == {"cmc": None, "commanderLegality": None, "edhrecRank": None, "gameChanger": None}
    assert bracket_fields({**BOLT, "legalities": {"vintage": "legal"}})["commanderLegality"] is None
    assert bracket_fields({**BOLT, "legalities": "legal"})["commanderLegality"] is None


def test_index_carries_bracket_and_the_dsl_does_not(tmp_path):
    run = run_compiler([FULL], SCHEMA, CAPS)
    write_outputs(run, tmp_path)
    entry = json.loads((tmp_path / "index.json").read_text(encoding="utf-8"))["cards"][0]
    assert entry["bracket"] == bracket_fields(FULL)
    if "file" in entry:
        card = (tmp_path / entry["file"]).read_text(encoding="utf-8")
        for k in ("cmc", "edhrec", "game_changer", "gameChanger", "legalit", "bracket"):
            assert k not in card


def test_bracket_does_not_change_compilation():
    a = run_compiler([BOLT], SCHEMA, CAPS)["results"][0]
    b = run_compiler([FULL], SCHEMA, CAPS)["results"][0]
    assert {k: v for k, v in a.items() if k != "bracket"} == {k: v for k, v in b.items() if k != "bracket"}


def test_trim_keeps_the_bracket_inputs():
    t = trim_card({**FULL, "prices": {"usd": "1"}})
    assert {k: t[k] for k in ("cmc", "edhrec_rank", "game_changer", "legalities")} == \
        {k: FULL[k] for k in ("cmc", "edhrec_rank", "game_changer", "legalities")}
    assert "prices" not in t
