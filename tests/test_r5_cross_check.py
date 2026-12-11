"""R-5 (ruling 2026-11-27-574f06c, item 4): the compiler's own belief about a card's support must
never disagree with the engine's own real checker. If the compiler (ManifestOracle, via
tools.deck_report.judge_card) says a deck card is supported and the engine checker says unsupported
or fail, that is exactly the bug class this ruling exists to catch -- fail loudly and name the card
and both verdicts. No silent allowlist: if one is ever needed, it is named here, in this test, and
listed in the slice report (ruling item 4).

Needs the .NET runtime; require_checker_or_skip() (tests/conftest.py) makes this fail in CI rather
than quietly skip there (R-5, ruling item 2).
"""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

from mtg_compiler.oracle_v06 import ManifestOracle  # noqa: E402
from mtg_compiler.version import ENGINE_VERSION  # noqa: E402
from deck_report import ORACLE_STAMP, build_report  # noqa: E402
from conftest import require_checker_or_skip  # noqa: E402

MANIFEST = json.loads((ROOT / f"capabilities-{ENGINE_VERSION}.json").read_text(encoding="utf-8"))
SCHEMA = json.loads((ROOT / "schema" / f"card-dsl.v{ORACLE_STAMP}.json").read_text(encoding="utf-8"))

# Named, temporary disagreements the compiler side believes are right and the engine disagrees with
# (ruling item 4: "if you believe the engine is wrong, list the card ... as a finding for the engine" --
# never allowlisted silently). Empty unless a specific card is added here with a comment explaining why.
KNOWN_ENGINE_DISAGREEMENTS: dict[str, str] = {
    # Ruling COMPILER-2026-12-11-batch1-r5 (option 1); remove each entry at the re-pin that fixes it (engine batch 2).
    "Brotherhood Regalia": "engine A1: check-card smoke activates the first equip with a probe that is not legendary",
    "Commander's Plate": "engine A1: check-card smoke activates the first equip with a probe that is not a commander",
    "Dúnedain Blade": "engine A1: check-card smoke activates the first equip with a probe that is not a Human",
    "Konda's Hatamoto": "engine A2: check-card smoke miscounts a self static with a controls condition and bushido",
}


def test_compiler_supported_cards_all_pass_the_real_engine_checker():
    require_checker_or_skip()
    report = build_report(ROOT / "data" / "decks",
                           [ROOT / "data" / "oracle" / "corpus-oracle.json"],
                           MANIFEST, SCHEMA, dsl=ORACLE_STAMP, use_checker=True)
    disagreements = []
    for name, rec in report["cards"].items():
        if rec["compilerVerdict"] != "supported":
            continue
        if rec["checkerVerdict"] == "pass":
            continue
        if name in KNOWN_ENGINE_DISAGREEMENTS:
            continue
        disagreements.append(f"{name}: compiler=supported, engine checker={rec['checkerVerdict']} "
                             f"({rec['checkerReport']!r})")
    assert not disagreements, (
        "R-5: the compiler believes these cards are supported but the engine's own checker "
        "disagrees -- fix the compiler side if it's wrong, or add the card to "
        "KNOWN_ENGINE_DISAGREEMENTS with a comment and list it in the slice report as a finding "
        "for the engine:\n" + "\n".join(disagreements))
