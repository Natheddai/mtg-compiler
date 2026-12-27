#!/usr/bin/env python3
"""Play the scripted cards on the pinned engine (ruling COMPILER-2026-12-24-c10 goal 2).

Compiles each card of `tools/card-play/scripts.json` and its helpers, builds the one player (`tools/card-play/`, the
vendored `MtgEngine.dll`, no packages, no network) and runs every script. Exit 0 when all pass.

    python tools/play_cards.py                     # all cards
    python tools/play_cards.py "Rakish Heir" ...   # only these
    python tools/play_cards.py --mutants           # every check can fail (ruling c11 goal 3)
    python tools/play_cards.py --engine <MtgEngine.dll> --manifest <capabilities.json> ...   # an older engine, by hand
"""

from __future__ import annotations

import argparse
import copy
import gzip
import json
import os
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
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


def _without(card: dict, *path) -> dict:
    out = copy.deepcopy(card)
    node = out
    for key in path[:-1]:
        node = node[key]
    del node[path[-1]]
    return out


def _mode_removals(card: dict, path: tuple, label: str):
    """Each mode removed in turn. A list needs two (the schema), so of two the other stands in its place."""
    modes = card
    for key in path:
        modes = modes[key]
    listed = modes["list"]
    for i, mode in enumerate(listed):
        if len(listed) > 2:
            yield f"{label} mode {i + 1} removed", _without(card, *path, "list", i)
        else:
            out = copy.deepcopy(card)
            node = out
            for key in path:
                node = node[key]
            node["list"][i] = copy.deepcopy(node["list"][1 - i])
            yield f"{label} mode {i + 1} replaced by the other", out


def mutants(card: dict):
    """(what was removed, the card without it) for every ability, keyword and mode (ruling COMPILER-2026-12-24-c11 3)."""
    for i, ability in enumerate(card.get("abilities", [])):
        yield f"ability {i + 1} ({ability['kind']}) removed", _without(card, "abilities", i)
        if "modes" in ability:
            yield from _mode_removals(card, ("abilities", i, "modes"), f"ability {i + 1}")
    for i, keyword in enumerate(card.get("keywords", [])):
        yield f"keyword {keyword} removed", _without(card, "keywords", i)
    effects = card.get("prepare", {}).get("spell", {}).get("effects", [])
    for i, effect in enumerate(effects):
        yield f"prepare spell effect {i + 1} ({effect['node']}) removed", _without(card, "prepare", "spell", "effects", i)
    spell = card.get("spell")
    if not spell:
        return
    yield "spell removed", _without(card, "spell")
    if "modes" in spell:
        yield from _mode_removals(card, ("spell", "modes"), "spell")
        if "mostIf" in spell["modes"]:
            yield "\"choose both\" removed", _without(card, "spell", "modes", "mostIf")
    if "gift" in spell:
        out = _without(card, "spell", "gift")
        out["spell"]["effects"] = [e for e in out["spell"]["effects"] if "if" not in e]
        yield "gift removed", out
    if len(spell.get("effects", [])) > 1:
        for i, effect in enumerate(spell["effects"]):
            yield f"spell effect {i + 1} ({effect['node']}) removed", _without(card, "spell", "effects", i)


def play_mutants(only: list[str]) -> list[tuple[str, str, str]]:
    """(card, what was removed, "fails" | "does not load" | "PASSES" | "ERROR ...") for the cards under `mutate`."""
    manifest = ROOT / f"capabilities-{ENGINE_VERSION}.json"
    names = only or json.loads(SCRIPTS.read_text(encoding="utf-8"))["mutate"]
    with tempfile.TemporaryDirectory() as tmp:
        dll = build(Path(tmp))
        runs = []
        for name in names:
            doc = scenario([name], manifest)
            at = next(i for i, c in enumerate(doc["cards"]) if name in (c["name"], f"{c['name']} // {c.get('prepare', {}).get('name')}"))
            for what, card in mutants(doc["cards"][at]):
                path = Path(tmp) / f"scenario-{len(runs)}.json"
                path.write_text(json.dumps({**doc, "cards": [*doc["cards"][:at], card, *doc["cards"][at + 1:]]}),
                                encoding="utf-8")
                runs.append((name, what, path))

        def run(job: tuple[str, str, Path]) -> tuple[str, str, str]:
            name, what, path = job
            done = subprocess.run(["dotnet", str(dll), str(path)], capture_output=True, text=True, timeout=600)
            verdict = {0: "PASSES", 1: "fails", 2: "does not load"}.get(done.returncode, "ERROR " + done.stderr[-500:])
            return name, what, verdict

        with ThreadPoolExecutor(os.cpu_count()) as pool:  # each run is its own process; map keeps the order
            out = list(pool.map(run, runs))
    return out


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
    ap.add_argument("--mutants", action="store_true", help="remove each ability in turn: the scripts must then fail")
    args = ap.parse_args()
    if args.mutants:
        rows = play_mutants(args.cards)
        for row in rows:
            print(" | ".join(row))
        return 0 if all(v in ("fails", "does not load") for _, _, v in rows) else 1
    done = play(args.cards, args.engine, args.manifest)
    print(done.stdout + done.stderr, end="")
    return done.returncode


if __name__ == "__main__":
    sys.exit(main())
