"""tools/deck_report.py: real compiler + engine-checker numbers (R-5, ruling 2026-11-27-574f06c).

Unlike a wording heuristic, this tool actually compiles each deck card
(patterns.parse_text) and judges it with the compiler's own ManifestOracle, then -- only once the
compiler itself believes the card is supported -- runs the real engine checker. These tests cover the
parts that need no .NET runtime (compile/judge logic) unconditionally; the checker-dependent parts use
require_checker_or_skip() (tests/conftest.py) so they fail loudly in CI (where the runtime is
installed) instead of silently skipping there.
"""

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

from mtg_compiler.corpus import is_basic  # noqa: E402
from mtg_compiler.decks import load_decks  # noqa: E402
from mtg_compiler.oracle_v06 import ManifestOracle  # noqa: E402
from mtg_compiler.version import ENGINE_VERSION  # noqa: E402
from deck_report import build_report, compile_card, judge_card  # noqa: E402
from mtg_compiler.normalize import stripped_cost_text  # noqa: E402
from conftest import require_checker_or_skip  # noqa: E402

MANIFEST = json.loads((ROOT / f"capabilities-{ENGINE_VERSION}.json").read_text(encoding="utf-8"))
SCHEMA = json.loads((ROOT / "schema" / "card-dsl.v0.36.json").read_text(encoding="utf-8"))
PRE_INTRINSIC = {**MANIFEST, "v06": {k: v for k, v in MANIFEST["v06"].items() if k != "intrinsicLandMana"}}
ORACLE_DOC = json.loads((ROOT / "data" / "oracle" / "corpus-oracle.json").read_text(encoding="utf-8"))
BY_NAME = {c["name"]: c
           for c in (ORACLE_DOC.get("data", ORACLE_DOC) if isinstance(ORACLE_DOC, dict) else ORACLE_DOC)}


def test_legacy_string_target_is_rewritten_to_the_v06_object_shorthand():
    # Regression: build_card_dsl (mtg_compiler.pipeline) emits a
    # plain string target ("you") -- correct for v0.1-v0.5, but at dsl=0.6+ there is no shorthand
    # resolution at check time (found by running judge_card against Ancient Den's real P001-matched
    # "{T}: Add {W}." and seeing a false "Structure" rejection, not assumed): the object form,
    # {"controller":"you","of":"player"} -- the exact expansion the manifest's own
    # v06.selector.shorthands.target["you"] names -- is required. Without the fix this card reports
    # "Structure"; with it, the card is judged on its real content (since 0.3.33 an Artifact Land loads).
    oracle = ManifestOracle(MANIFEST)
    rec = judge_card("Ancient Den", BY_NAME["Ancient Den"], oracle, SCHEMA, "0.36", False, MANIFEST)
    assert rec["residue"] == []
    assert rec["compilerVerdict"] == "supported"  # 0.3.33: Artifact Land is a v06.cardTypeSets combinable set


def test_a_vanilla_mana_land_compiles_with_zero_residue():
    # Command Tower: no residue regardless of whether the compiler/engine call it supported.
    card, residue = compile_card(BY_NAME["Command Tower"], "0.36")
    assert residue == []
    assert card is not None and card["name"] == "Command Tower"


def test_sol_ring_two_colorless_mana_now_compiles():
    # Was the documented gap before P040_sol_ring_two_colorless (ruling 2026-11-27-4f99abb item 2/
    # O-8): "{T}: Add {C}{C}." now compiles with zero residue (confirmed by running compile_card).
    card, residue = compile_card(BY_NAME["Sol Ring"], "0.36")
    assert residue == []
    assert card is not None
    assert card["abilities"] == [
        {
            "kind": "activated",
            "costs": [{"cost": "tap"}],
            "effects": [
                {"node": "addMana", "color": "C", "amount": 2,
                 "target": {"controller": "you", "of": "player"}},
            ],
        }
    ]


def test_unrecognised_wording_leaves_real_residue():
    # Trailblazer's Boots' "Equipped creature has nonbasic landwalk." is not grantable (landwalk isn't
    # in keywords.KEYWORD_PHRASES / the manifest's keyword list) -- a real compiler gap, not a tool bug
    # (confirmed by running compile_card, not assumed). The card's "Equip {2}." sentence compiles fine
    # on its own; it's the keyword grant that stays unrepresentable, so the whole card stays residue.
    # Engine 0.3.36 (DSL 0.25) declares landwalk: from that stamp P066 reads it (card batch 1); below it, still residue.
    card, residue = compile_card(BY_NAME["Trailblazer's Boots"], "0.24")
    assert card is None
    assert residue and "Equipped creature has nonbasic landwalk." in residue
    card, residue = compile_card(BY_NAME["Trailblazer's Boots"], "0.36")
    assert residue == [] and card is not None


def test_multi_face_card_is_not_silently_compiled_from_one_face():
    # Regression: compile_card must not compile a multi-face card from face 0 alone -- that would
    # silently drop every other face (found by running this tool against the real decks). Adventure
    # cards compile both halves since engine 0.3.13 (tests/test_adventure.py); other layouts do not.
    scry = BY_NAME["Path of Mettle // Metzali, Tower of Triumph"]
    card, residue = compile_card(scry, "0.36")
    assert card is None
    assert any("multi-face" in r for r in residue)


def test_judge_card_without_checker_never_counts_fully_supported():
    oracle = ManifestOracle(MANIFEST)
    rec = judge_card("Command Tower", BY_NAME["Command Tower"], oracle, SCHEMA, "0.36", use_checker=False)
    assert rec["compilerVerdict"] == "supported"
    assert rec["checkerVerdict"] == "skipped (dotnet unavailable)"
    assert rec["fullySupported"] is False  # C4: no checker run means no guessed verdict


def test_judge_card_reports_a_missing_oracle_entry_without_crashing():
    oracle = ManifestOracle(MANIFEST)
    rec = judge_card("Not A Real Card", None, oracle, SCHEMA, "0.36", use_checker=False)
    assert rec["residue"] == ["oracle:missing"]
    assert rec["fullySupported"] is False


def test_build_report_denominators_are_the_distinct_non_basic_names(tmp_path):
    # The deck denominators: distinct non-basic names per deck.
    decks = list(load_decks(ROOT / "data" / "decks"))
    for d in decks:
        want = sorted(n for n in d.names if not is_basic(n))
        report = build_report(ROOT / "data" / "decks",
                               [ROOT / "data" / "oracle" / "corpus-oracle.json"],
                               MANIFEST, SCHEMA, use_checker=False)
        assert report["decks"][d.slug]["names"] == want
        break  # one deck is enough to pin the shape; full set is exercised by the committed report


def test_a_card_the_compiler_believes_supported_gets_a_real_checker_verdict():
    require_checker_or_skip()
    oracle = ManifestOracle(MANIFEST)
    rec = judge_card("Command Tower", BY_NAME["Command Tower"], oracle, SCHEMA, "0.36", use_checker=True)
    assert rec["compilerVerdict"] == "supported"
    assert rec["checkerVerdict"] in ("pass", "unsupported", "fail")  # a real verdict, never "skipped"
    assert rec["fullySupported"] == (rec["checkerVerdict"] == "pass")


# Ruling 2026-11-27-a81c4fc item 0: a basic-typed land prints its mana only as reminder text (CR 305.6),
# which normalisation removes; a manifest without `v06.intrinsicLandMana` (before 0.3.15) keeps it blocked.
@pytest.mark.parametrize("name", ["Plateau", "Radiant Summit", "Cinder Glade", "Forest"])
def test_basic_typed_land_without_explicit_mana_ability_is_not_compiled(name):
    assert BY_NAME[name]["oracle_text"].startswith("({T}: Add ")
    card, residue = compile_card(BY_NAME[name], "0.36", PRE_INTRINSIC)
    assert card is None
    assert "needs intrinsic mana, CR 305.6" in residue


def test_basic_typed_land_with_an_explicit_mana_ability_is_not_blocked():
    scry = dict(BY_NAME["Plateau"], oracle_text="{T}: Add {W}.")
    card, residue = compile_card(scry, "0.36", MANIFEST)
    assert residue == [] and card is not None


def test_a_land_without_a_basic_land_type_needs_no_intrinsic_mana():
    card, residue = compile_card(BY_NAME["Command Tower"], "0.36", MANIFEST)
    assert residue == [] and card is not None


def test_a_quoted_mana_ability_is_not_the_lands_own():
    scry = dict(BY_NAME["Plateau"], oracle_text='Creatures you control have "{T}: Add {G}."')
    _card, residue = compile_card(scry, "0.36", PRE_INTRINSIC)
    assert "needs intrinsic mana, CR 305.6" in residue


def test_residue_phrases_are_not_repeated():
    # parse_text reports a sentence in both `residue` and `missing[].oraclePhrase`.
    for name in ("Shadowspear", "Rhythm of the Wild", "Chain Reaction"):  # Lightning Greaves compiles from 0.25,
        # Blade of Selves from 0.28, Torbran from 0.30 (engine 0.3.46 reads a coloured replacement source)
        _card, residue = compile_card(BY_NAME[name], "0.36", MANIFEST)
        assert residue and len(residue) == len(set(residue)), (name, residue)


def test_stripped_cost_reminder_text_is_flagged():
    oracle = ManifestOracle(MANIFEST)
    rec = judge_card("Plateau", BY_NAME["Plateau"], oracle, SCHEMA, "0.36", False, MANIFEST)
    assert rec["strippedCostText"] == ["({T}: Add {R} or {W}.)"]
    rec = judge_card("Command Tower", BY_NAME["Command Tower"], oracle, SCHEMA, "0.36", False, MANIFEST)
    assert rec["strippedCostText"] == []


@pytest.mark.parametrize("text,flagged", [
    ("({T}: Add {G}.)", True),
    ("Equip {2} ({2}: Attach to target creature you control. Equip only as a sorcery.)", True),
    ("Cycling (Pay 2 life, Sacrifice this: Draw a card.)", True),
    ("Flying (This creature can't be blocked except by creatures with flying or reach.)", False),
    ("Scry 1. (Look at the top card of your library.)", False),
])
def test_stripped_cost_text_detector(text, flagged):
    assert bool(stripped_cost_text(text)) is flagged
