"""The vendored engine card checker (R-5): `tools/engine-checkcard/`, a framework-dependent
`dotnet publish` of the engine's own `src/MtgEngine.Tests` (SOURCE.txt), copied unchanged from
`Natheddai/mtg-reviewer` `relay/engine-checkcard-0.3.53/`. Run it, never read or change it (CLAUDE.md).

This file only pins the vendored bytes against the engine's own SHA256SUMS (its own words: "SHA256SUMS
is the engine's own"). Running the checker needs the .NET 10 runtime; `mtg_compiler.engine_checkcard`
(the thin subprocess wrapper used by the deck-report tool and the R-5 cross-check) skips with a visible
reason when `dotnet` is not on PATH, so this repo works offline (C1) without it -- CI installs it
(ruling item 2) so the real cross-check always runs there.
"""

import hashlib
from pathlib import Path

from conftest import require_checker_or_skip

ROOT = Path(__file__).resolve().parents[1]
CHECKER_DIR = ROOT / "tools" / "engine-checkcard"
SUMS_FILE = CHECKER_DIR / "SHA256SUMS"


def _recorded() -> list[tuple[str, str]]:
    rows = []
    for line in SUMS_FILE.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        digest, name = line.split(maxsplit=1)
        rows.append((digest, name.lstrip("*")))
    return rows


def test_sha256sums_present_and_nonempty():
    assert SUMS_FILE.exists(), "SHA256SUMS not vendored"
    assert _recorded(), "SHA256SUMS is empty"


def test_vendored_checker_files_match_the_engines_sha256sums():
    rows = _recorded()
    bad = [name for digest, name in rows
           if hashlib.sha256((CHECKER_DIR / name).read_bytes()).hexdigest() != digest]
    assert bad == [], f"vendored checker files changed since vendoring: {bad}"


# SOURCE.txt and SHA256SUMS are relay/report metadata, not hashed payload -- the engine's own
# SHA256SUMS does not list itself (test_contract.py's `_pack_sums_files` notes the same convention).
_EXPECTED_FILES = {"BUILD.txt", "MtgEngine.Tests.deps.json", "MtgEngine.Tests.dll", "MtgEngine.Tests.runtimeconfig.json",
                   "MtgEngine.dll", "README.md", "SHA256SUMS", "SOURCE.txt"}


def test_every_expected_checker_file_is_vendored():
    present = {p.name for p in CHECKER_DIR.iterdir() if p.is_file()}
    assert _EXPECTED_FILES <= present, f"missing: {_EXPECTED_FILES - present}"


# Since 0.3.32 the pack's SHA256SUMS lists README.md again, next to the four binaries (0.3.30 and 0.3.31 hashed
# only the binaries: reported then). SOURCE.txt and SHA256SUMS itself stay unhashed relay metadata. Since 0.3.42 the
# pack also carries BUILD.txt (the commit, SDK and command the engine's dist-check rebuilds from), hashed too.
_HASHED_FILES = {"BUILD.txt", "MtgEngine.Tests.deps.json", "MtgEngine.Tests.dll", "MtgEngine.Tests.runtimeconfig.json",
                 "MtgEngine.dll", "README.md"}


def test_sha256sums_covers_every_file_except_its_own_metadata():
    covered = {name for _, name in _recorded()}
    assert covered == _HASHED_FILES


def test_source_names_the_engine_commit_and_pin():
    source = (CHECKER_DIR / "SOURCE.txt").read_text(encoding="utf-8")
    assert "engine-checkcard-0.3.53" in source
    assert "3f9ea50" in source  # the engine commit this re-pin names (merge of engine PR 29)


def test_checker_runs_and_exits_cleanly_on_an_empty_card_list():
    require_checker_or_skip()
    from mtg_compiler.engine_checkcard import run_checker
    # A minimal file with zero cards: the checker should still start, read it, and exit cleanly
    # (0 cards -> nothing unsupported, nothing failed -> exit 0), proving the binary actually runs
    # under the installed runtime rather than merely existing on disk.
    import json
    import tempfile
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
        json.dump({"schemaVersion": "0.36", "cards": []}, f)
        path = f.name
    result = run_checker(path)
    assert result.exit_code == 0, result
