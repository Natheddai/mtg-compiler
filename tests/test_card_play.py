"""Every newly supported deck card is played by script on the pinned engine (ruling COMPILER-2026-12-24-c10 goal 2)."""

import json
import sys
from pathlib import Path

from conftest import require_checker_or_skip

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import play_cards  # noqa: E402

NOT_PLAYED_YET = ROOT / "tools" / "card-play" / "not_played_yet.txt"


def _scripted() -> dict:
    return json.loads(play_cards.SCRIPTS.read_text(encoding="utf-8"))["cards"]


def test_every_newly_supported_deck_card_has_a_script():
    report = json.loads((ROOT / "output" / "v06" / "deck-report.json").read_text(encoding="utf-8"))["cards"]
    old = {line for line in NOT_PLAYED_YET.read_text(encoding="utf-8").splitlines() if line and line[0] != "#"}
    missing = sorted(n for n, card in report.items() if card["fullySupported"] and n not in old and n not in _scripted())
    assert missing == [], f"add a script to tools/card-play/scripts.json for: {missing}"


def test_every_script_passes_on_the_pinned_engine():
    require_checker_or_skip()
    done = play_cards.play([])
    failures = [line for line in done.stdout.splitlines() if not line.startswith("PASS ")]
    assert done.returncode == 0, "\n".join(failures) + done.stderr
    assert done.stdout.count("PASS ") == sum(len(s) for s in _scripted().values())


def test_every_check_can_fail():
    """Ruling COMPILER-2026-12-24-c11 goal 3: without one of its abilities or modes, a card's scripts fail."""
    require_checker_or_skip()
    rows = play_cards.play_mutants([])
    assert {name for name, _, _ in rows} == set(json.loads(play_cards.SCRIPTS.read_text(encoding="utf-8"))["mutate"])
    assert [row for row in rows if row[2] not in ("fails", "does not load")] == []
