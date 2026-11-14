"""fetch_oracle.py miss handling, offline.

The script is run in a child process (never imported here, C1) with a stub
transport injected through main(post=...). Proxies point at a dead port, so a
real request would fail loudly.
"""

import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

CHILD = r'''
import json, runpy, sys
ns = runpy.run_path(sys.argv[1], run_name="fetch_oracle_child")
mode = sys.argv[2]
def post(names):
    if mode == "boom":
        raise OSError("stub: unreachable")
    data, nf = [], []
    for n in names:
        if mode == "miss" and n == "Bad Card":
            nf.append({"name": n})
        elif mode == "wrongname" and n == "Card B":
            data.append({"name": "Something Else", "oracle_text": "x"})
        else:
            data.append({"name": n, "oracle_text": "t", "type_line": "Instant"})
    return {"data": data, "not_found": nf}
sys.exit(ns["main"](sys.argv[3:], post=post))
'''

DECK = "1x Card A (abc) 1 [Land]\n1x Card B (abc) 2 [Land]\n1x Bad Card (abc) 3 [Land]\n1x Boss (abc) 4 [Commander]\n"


def _run(tmp_path, mode, deck=DECK):
    decks = tmp_path / "decks"
    decks.mkdir(exist_ok=True)
    (decks / "d.txt").write_text(deck, encoding="utf-8")
    out = tmp_path / "oracle" / "corpus-oracle.json"
    dead = "http://127.0.0.1:9"
    env = {k: v for k, v in os.environ.items() if k.lower() != "no_proxy"}
    env.update({"HTTPS_PROXY": dead, "https_proxy": dead, "HTTP_PROXY": dead,
                "http_proxy": dead, "PYTHONIOENCODING": "utf-8"})
    r = subprocess.run([sys.executable, "-c", CHILD, str(ROOT / "tools" / "fetch_oracle.py"),
                        mode, "--decks", str(decks), "--out", str(out)],
                       capture_output=True, text=True, encoding="utf-8", env=env, timeout=60)
    return r, out


def test_complete_run_writes_final_only(tmp_path):
    deck = DECK.replace("1x Bad Card (abc) 3 [Land]\n", "")
    r, out = _run(tmp_path, "ok", deck)
    assert r.returncode == 0, r.stderr
    d = json.loads(out.read_text(encoding="utf-8"))
    assert [c["name"] for c in d["data"]] == ["Boss", "Card A", "Card B"]
    assert d["fetchedAt"] and "missing" not in d
    assert r.stdout.strip().startswith("wrote 3 cards ->")
    assert not (out.parent / "corpus-oracle.partial.json").exists()
    assert not (out.parent / "not-found.txt").exists()


def test_not_found_writes_partial_and_list_never_final(tmp_path):
    r, out = _run(tmp_path, "miss")
    assert r.returncode == 1
    assert not out.exists()  # the guard: the final file is never written on a miss
    part = json.loads((out.parent / "corpus-oracle.partial.json").read_text(encoding="utf-8"))
    assert [c["name"] for c in part["data"]] == ["Boss", "Card A", "Card B"]
    assert part["missing"] == ["Bad Card"]
    assert (out.parent / "not-found.txt").read_text(encoding="utf-8") == "Bad Card\n"
    assert "Bad Card" in r.stderr and "NOT written" in r.stderr


def test_every_miss_is_listed_and_wrong_names_count(tmp_path):
    r, out = _run(tmp_path, "wrongname")
    assert r.returncode == 1 and not out.exists()
    missing = (out.parent / "not-found.txt").read_text(encoding="utf-8").splitlines()
    assert missing == ["Card B"]
    assert "Something Else" in r.stderr  # the unrequested return is printed too


def test_transport_error_writes_nothing(tmp_path):
    r, out = _run(tmp_path, "boom")
    assert r.returncode == 1
    assert list(out.parent.glob("*")) == [] if out.parent.exists() else True
    assert "nothing was written" in r.stderr


def test_complete_run_removes_stale_partial(tmp_path):
    r, out = _run(tmp_path, "miss")
    assert r.returncode == 1
    deck = DECK.replace("1x Bad Card (abc) 3 [Land]\n", "")
    r, out = _run(tmp_path, "ok", deck)
    assert r.returncode == 0, r.stderr
    assert out.exists()
    assert not (out.parent / "corpus-oracle.partial.json").exists()
    assert not (out.parent / "not-found.txt").exists()
