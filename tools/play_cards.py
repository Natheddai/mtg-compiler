#!/usr/bin/env python3
"""Play the scripted cards on the pinned engine (ruling COMPILER-2026-12-24-c10 goal 2).

Compiles each card of `tools/card-play/scripts.json` and its helpers, builds the one player (`tools/card-play/`, the
vendored `MtgEngine.dll`, no packages, no network) and runs every script. Exit 0 when all pass.

    python tools/play_cards.py                     # all cards
    python tools/play_cards.py "Rakish Heir" ...   # only these
    python tools/play_cards.py --engine <MtgEngine.dll> --manifest <capabilities.json> ...   # an older engine, by hand
"""

from __future__ import annotations

import argparse
import gzip
import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

import deck_report  # noqa: E402
from mtg_compiler.version import ENGINE_VERSION  # noqa: E402

PLAYER = ROOT / "tools" / "card-play"
SCRIPTS = PLAYER / "scripts.json"
ORACLE = ROOT / "data" / "oracle" / "oracle-cards-20261127.jsonl.gz"


def official(names: list[str]) -> dict[str, dict]:
    out: dict[str, dict] = {}
    with gzip.open(ORACLE, "rt", encoding="utf-8") as f:
        for line in f:
            c = json.loads(line)
            if c["name"] in names and c.get("legalities", {}).get("commander") == "legal":
                out[c["name"]] = c
    missing = sorted(set(names) - set(out))
    if missing:
        raise SystemExit(f"not in the official data: {missing}")
    return out


def scenario(only: list[str], manifest_path: Path) -> dict:
    doc = json.loads(SCRIPTS.read_text(encoding="utf-8"))
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    names = only or list(doc["cards"])
    cards = []
    cards += [h["dsl"] for h in doc["helpers"] if "dsl" in h]
    plain = [dict(h, oracle_id=f"helper-{h['name']}") for h in doc["helpers"] if "dsl" not in h]
    for scry in plain + list(official(names).values()):
        card, residue = deck_report.compile_card(scry, manifest["dsl"], manifest)
        if card is None:
            raise SystemExit(f"{scry['name']} does not compile: {residue}")
        cards.append(card)
    scripts = [dict(s, name=f"{name}: {s['name']}") for name in names for s in doc["cards"][name]]
    return {"schemaVersion": manifest["dsl"], "cards": cards, "scripts": scripts}


def build(out: Path, engine: Path | None = None) -> Path:
    """The player, compiled into `out` (the repo tree stays clean)."""
    empty = out / "no-packages"
    empty.mkdir(parents=True, exist_ok=True)
    cmd = ["dotnet", "build", str(PLAYER / "CardPlay.csproj"), "-c", "Release", "-nologo", "-v", "q",
           f"--source={empty}", f"-o={out / 'bin'}", f"-p:BaseIntermediateOutputPath={out / 'obj'}/"]
    if engine:
        cmd.append(f"-p:EngineDll={engine.resolve()}")
    done = subprocess.run(cmd, capture_output=True, text=True)
    if done.returncode:
        raise SystemExit("the player does not build:\n" + done.stdout + done.stderr)
    return out / "bin" / "CardPlay.dll"


def play(only: list[str], engine: Path | None = None, manifest: Path | None = None) -> subprocess.CompletedProcess:
    manifest = manifest or ROOT / f"capabilities-{ENGINE_VERSION}.json"
    with tempfile.TemporaryDirectory() as tmp:
        dll = build(Path(tmp), engine)
        path = Path(tmp) / "scenario.json"
        path.write_text(json.dumps(scenario(only, manifest)), encoding="utf-8")
        return subprocess.run(["dotnet", str(dll), str(path)], capture_output=True, text=True, timeout=600)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("cards", nargs="*")
    ap.add_argument("--engine", type=Path)
    ap.add_argument("--manifest", type=Path)
    args = ap.parse_args()
    done = play(args.cards, args.engine, args.manifest)
    print(done.stdout + done.stderr, end="")
    return done.returncode


if __name__ == "__main__":
    sys.exit(main())
