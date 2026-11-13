"""C1 guard: the compiler and its tests never touch the network.

tools/fetch_oracle.py is the only network code in the repository. Nothing in
mtg_compiler/ or tests/ may import a network module or the fetch script.
Static (AST) check; a dynamic importlib call would not be caught, so don't
write one.
"""

import ast
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from mtg_compiler.version import ENGINE_VERSION

ROOT = Path(__file__).resolve().parents[1]
FORBIDDEN = ("urllib", "http", "socket", "ssl", "requests", "httpx",
             "aiohttp", "urllib3", "tools", "fetch_oracle")


def _network_imports(source: str, filename: str) -> list[str]:
    hits = []
    for node in ast.walk(ast.parse(source, filename)):
        if isinstance(node, ast.Import):
            mods = [a.name for a in node.names]
        elif isinstance(node, ast.ImportFrom):
            mods = [node.module or ""] + [f"{node.module}.{a.name}" for a in node.names]
        else:
            continue
        for m in mods:
            if m.split(".")[0] in FORBIDDEN:
                hits.append(f"{filename}:{node.lineno}: {ast.unparse(node)}")
                break
    return hits


def test_guard_detects_network_imports():
    # Negative control: each of these must be flagged...
    for snippet in ("import urllib.request", "from urllib import request",
                    "import http.client", "from http.client import HTTPSConnection",
                    "import socket", "import requests",
                    "from tools import fetch_oracle", "from tools.fetch_oracle import main",
                    "import fetch_oracle"):
        assert _network_imports(snippet, "<s>"), snippet
    # ...and these must not.
    for snippet in ("import json", "from pathlib import Path",
                    "from mtg_compiler.oracle_fields import trim_card",
                    "x = 'urllib'"):
        assert not _network_imports(snippet, "<s>"), snippet


def test_package_and_tests_never_import_network_code():
    hits = []
    for folder in ("mtg_compiler", "tests"):
        for path in sorted((ROOT / folder).glob("*.py")):
            hits += _network_imports(path.read_text(encoding="utf-8"),
                                     str(path.relative_to(ROOT)))
    assert hits == [], "C1: network import outside tools/:\n" + "\n".join(hits)


def test_fetch_script_dry_run_is_offline():
    # Runs the script as a separate process (never imported). --dry-run must
    # parse the decks and make no request: every proxy points at a dead port,
    # so any network attempt would fail loudly.
    dead = "http://127.0.0.1:9"
    env = {k: v for k, v in os.environ.items() if k.lower() != "no_proxy"}
    env.update({"HTTPS_PROXY": dead, "https_proxy": dead, "HTTP_PROXY": dead,
                "http_proxy": dead, "PYTHONIOENCODING": "utf-8"})
    r = subprocess.run([sys.executable, str(ROOT / "tools" / "fetch_oracle.py"), "--dry-run"],
                       capture_output=True, text=True, encoding="utf-8", env=env, timeout=60)
    assert r.returncode == 0, r.stderr
    lines = r.stdout.splitlines()
    assert lines[-1] == "dry run: 220 distinct names from 3 decks; 3 requests would be made"
    assert "Dáin of the Ancient Halls" in lines
    assert "Bofur, Reliable Guardian // Concerted Care" in lines
    assert not (ROOT / "data" / "oracle" / "corpus-oracle.json.tmp").exists()


# --- trimmed data loses nothing the pipeline reads -------------------------

# Fields a full Scryfall card object carries that the trim drops, with
# realistic values. The sample cards hold only fields on the keep list, so
# without these the equivalence test below would compare a card to itself.
SCRYFALL_EXTRAS = {
    "object": "card", "lang": "en", "uri": "https://api.scryfall.com/cards/x",
    "scryfall_uri": "https://scryfall.com/card/x", "rulings_uri": "https://api.scryfall.com/r",
    "prints_search_uri": "https://api.scryfall.com/p", "released_at": "2021-06-18",
    "cmc": 3.0, "colors": ["R"], "produced_mana": ["R"], "rarity": "rare",
    "flavor_text": "It never misses.", "artist": "A. Painter", "collector_number": "123",
    "legalities": {"commander": "legal", "vintage": "restricted"},
    "prices": {"usd": "1.23", "eur": None}, "image_uris": {"normal": "https://img/x.jpg"},
    "edhrec_rank": 4242, "reserved": False, "digital": False, "promo": False,
    "reprint": True, "frame": "2015", "border_color": "black", "full_art": False,
    "highres_image": True, "booster": True, "story_spotlight": False,
    "keywords": ["Flying"], "oracle_tags": ["ramp"],
}


def _as_full_scryfall(card: dict) -> dict:
    full = {**SCRYFALL_EXTRAS, **card}
    if isinstance(full.get("card_faces"), list):
        full["card_faces"] = [
            {"object": "card_face", "artist": "A. Painter", "flavor_text": "f",
             "image_uris": {"normal": "https://img/f.jpg"}, "colors": ["R"], **f}
            for f in full["card_faces"]]
    return full


def test_trimmed_cards_compile_identically():
    from mtg_compiler.oracle_fields import trim_card
    from mtg_compiler.pipeline import run_compiler
    bulk = json.loads((ROOT / "data" / "sample_bulk.json").read_text(encoding="utf-8"))["data"]
    golden = json.loads((ROOT / "tests" / "golden" / "golden_100.json").read_text(encoding="utf-8"))
    cards = [_as_full_scryfall(c) for c in bulk + [g["scry"] for g in golden]]
    schema = json.loads((ROOT / "schema" / "card-dsl.v0.5.json").read_text(encoding="utf-8"))
    caps = json.loads((ROOT / f"capabilities-{ENGINE_VERSION}.json").read_text(encoding="utf-8"))
    full = run_compiler(cards, schema, caps)
    trimmed = run_compiler([trim_card(c) for c in cards], schema, caps)
    assert trimmed["results"] == full["results"]
    assert trimmed["coverage"]["overall"] == full["coverage"]["overall"]
    # The trim really removes something on these inputs (else the test is empty).
    assert any(trim_card(c) != c for c in cards)


@pytest.mark.parametrize("card,expected", [
    ({"name": "A", "prices": {"usd": "1"}, "image_uris": {}}, {"name": "A"}),
    ({"name": "A // B", "card_faces": [{"name": "A", "image_uris": {}, "oracle_text": "x"}]},
     {"name": "A // B", "card_faces": [{"name": "A", "oracle_text": "x"}]}),
    ({"oracle_text": ""}, {"oracle_text": ""}),   # kept, not dropped as falsy
    ({}, {}),                                      # nothing invented
])
def test_trim_card(card, expected):
    from mtg_compiler.oracle_fields import trim_card
    assert trim_card(card) == expected
