"""v0.6 intake: externally translated cards (docs/V06_INTAKE.md).

    python -m mtg_compiler.cli intake --in data/translations/v06/<batch> --batch <id>

Checks, in order; the first failure decides the status:
  input (strict JSON, format, ids, oracle-text hash) -> v0.6 schema -> semantic
  -> manifest oracle -> round-trip -> review rules -> accepted.

Everything is a pure function of the input files, the vendored oracle data,
schema and manifest, and the committed review files, so verdicts are recomputed
on every run (never cached) and a re-pin re-judges the store. Offline (C1):
nothing here imports network code. Until the engine's verdicts on the oracle
cross-check corpus are vendored, every output is labelled ``provisional``.
"""

from __future__ import annotations

import hashlib
import json
import math
import random
import unicodedata
from collections import Counter
from pathlib import Path

from .activated_extras import unoffered_target
from .oracle_v06 import ManifestOracle, ORACLE_DSL
from .version import dsl_at_least, schema_version_for
from .roundtrip_v06 import Vocabulary, oracle_clean, roundtrip
from .validate import validate_against_schema

FORMAT = "mtg-v06-translation/1"
PROVISIONAL = True  # flips when contract/oracle/verdicts-random-2000.jsonl is vendored and agrees
SAMPLE_CAP = 40
F1_MARK = "is valid under each of"
F1_NOTE = ("contract F1: the v0.6/v0.7 schema's ability oneOf matches both activatedAbility and abilityV06; "
           "judge with schema/card-dsl.v0.18.json (any 0.10-or-later schema resolves it)")

STATUSES = ("accepted", "accepted-pending-review", "failed-validation", "unsupported", "round-trip-mismatch",
            "translator-unparseable", "rejected-by-review", "overridden")


def text_sha256(text: str) -> str:
    return hashlib.sha256(unicodedata.normalize("NFC", text).encode("utf-8")).hexdigest()


def dump(obj) -> str:
    return json.dumps(obj, indent=2, sort_keys=True, ensure_ascii=False) + "\n"


# ------------------------------------------------------------------ oracle data

DEFAULT_ORACLE = ("data/oracle/corpus-oracle.json", "data/oracle/precon-oracle.json", "data/sample_bulk.json")


def load_oracle_index(paths) -> dict[str, dict]:
    """oracleId -> {name, oracleText, typeLine, manaCost, sha}. Single-face cards
    with a card-level oracle_text only; the first file listing an id wins."""
    index: dict[str, dict] = {}
    for p in paths:
        doc = json.loads(Path(p).read_text(encoding="utf-8"))
        rows = doc.get("data", doc) if isinstance(doc, dict) else doc
        for c in rows:
            oid, text = c.get("oracle_id"), c.get("oracle_text")
            if not oid or text is None or c.get("card_faces") or oid in index:
                continue
            index[oid] = {"name": c.get("name", ""), "oracleText": text, "typeLine": c.get("type_line", ""),
                          "manaCost": c.get("mana_cost", ""), "sha": text_sha256(text), "raw": c}
    return index


# ------------------------------------------------------------------ strict parsing

class InputError(Exception):
    pass


def _no_dup_keys(pairs):
    seen = {}
    for k, v in pairs:
        if k in seen:
            raise InputError(f"duplicate key {k!r}")
        seen[k] = v
    return seen


def _no_constants(name):
    raise InputError(f"not JSON: {name}")


def parse_strict(data: bytes):
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as e:
        raise InputError(f"not UTF-8: {e}") from None
    try:
        return json.loads(text, object_pairs_hook=_no_dup_keys, parse_constant=_no_constants)
    except InputError:
        raise
    except json.JSONDecodeError as e:
        raise InputError(f"not JSON: {e.msg} at line {e.lineno}") from None


# ------------------------------------------------------------------ judging one file

class Judge:
    def __init__(self, index: dict, schema: dict, manifest: dict, overrides_dir: Path | None):
        self.index = index
        self.schema = schema
        # C6: the file stamp is the schema's own version (0.8 by default: engine
        # 0.3.3 ruled v0.6/v0.7 defective, F1). Below 0.6 there is no v0.6 checker.
        self.stamp = schema_version_for(schema)
        if not dsl_at_least(self.stamp, ORACLE_DSL):
            raise ValueError(f"intake needs a v{ORACLE_DSL}+ schema, got v{self.stamp}")
        self.oracle = ManifestOracle(manifest)
        self.vocab = Vocabulary(manifest)
        self.manifest = manifest
        self.overrides = {p.stem for p in Path(overrides_dir).glob("*.json")} if overrides_dir and Path(overrides_dir).is_dir() else set()

    def judge(self, name: str, data: bytes) -> dict:
        row = {"file": name, "oracleId": None, "name": None, "status": None, "stage": None, "reasons": [],
               "notes": [], "cause": None, "causes": [], "promptVersion": None, "oracleTextSha256": None,
               "rendered": None, "perCardFallback": False}

        def fail(stage, *reasons, status="failed-validation"):
            row.update(status=status, stage=stage, reasons=list(reasons))
            return row

        # 0. input
        try:
            doc = parse_strict(data)
        except InputError as e:
            return fail("input", str(e))
        if not isinstance(doc, dict):
            return fail("input", "top level is not an object")
        if doc.get("format") != FORMAT:
            return fail("input", f"unknown format {doc.get('format')!r} (want {FORMAT!r})")
        oid = doc.get("oracleId")
        row["oracleId"], row["name"] = oid, doc.get("name")
        tr = doc.get("translator")
        row["promptVersion"] = tr.get("promptVersion") if isinstance(tr, dict) else None
        if not isinstance(oid, str) or oid not in self.index:
            return fail("input", f"oracleId {oid!r} is not a single-face card in the vendored oracle data")
        ref = self.index[oid]
        row["name"] = ref["name"]
        row["oracleTextSha256"] = ref["sha"]
        if name != f"{oid}.json":
            return fail("input", f"file name must be {oid}.json")
        if doc.get("oracleTextSha256") != ref["sha"]:
            if isinstance(doc.get("oracleText"), str) and doc["oracleText"] == ref["oracleText"]:
                return fail("input", "oracleTextSha256 does not match the oracle text the file carries (copy error)")
            return fail("stale", "oracle text changed since translation: hash "
                                 f"{str(doc.get('oracleTextSha256'))[:12]}… != current {ref['sha'][:12]}…")
        if doc.get("oracleText") != ref["oracleText"]:
            return fail("input", "oracleText differs from the vendored oracle text (hash matches)")
        if oid in self.overrides:
            return fail("override", f"overrides/{oid}.json outranks translations", status="overridden")
        declined = [k for k in ("unsure", "unparseable") if k in doc]
        if declined:
            if "card" in doc or len(declined) > 1:
                return fail("input", "a file carries exactly one of card / unsure / unparseable")
            why = doc[declined[0]]
            why = why.get("reason") if isinstance(why, dict) else why
            return fail("translator", f"translator declined: {why}", status="translator-unparseable")
        card = doc.get("card")
        if not isinstance(card, dict):
            return fail("input", "no card object")
        if card.get("oracleId") != oid:
            return fail("input", f"card.oracleId {card.get('oracleId')!r} != file oracleId")
        file_doc = {"schemaVersion": self.stamp, "cards": [card]}

        # 1. schema
        errs = validate_against_schema(file_doc, self.schema)
        if errs:
            return fail("schema", *[f"{e} ({F1_NOTE})" if F1_MARK in e else e for e in errs])
        # 2. semantic (beyond the schema)
        sem = semantic_v06(card)
        if sem:
            return fail("semantic", *sem)
        # 3. oracle
        v = self.oracle.check(card, self.stamp)
        row["cause"], row["causes"] = v.cause, list(v.causes)
        if not v.supported:
            return fail("oracle", f"unsupported ({v.cause}): causes {list(v.causes)}", status="unsupported")
        unoffered = unoffered_target(card)
        if unoffered is not None:
            return fail("oracle", f"unsupported ({unoffered.construct}): {unoffered.reason}", status="unsupported")
        # 4. round-trip
        rt = roundtrip(card, ref["oracleText"], self.vocab, ref["typeLine"])
        row["rendered"], row["perCardFallback"] = rt["rendered"], rt["perCardFallback"]
        row["notes"] = [f"round-trip review: {s}" for s in rt["soft"]]
        if rt["hard"]:
            return fail("round-trip", *rt["hard"], status="round-trip-mismatch")
        row.update(status="accepted", stage="accepted")
        row["_card"], row["_stamp"] = card, self.stamp
        return row


def semantic_v06(card: dict) -> list[str]:
    errs = []
    if "Creature" in (card.get("types") or []) and not (
            isinstance(card.get("power"), int) and isinstance(card.get("toughness"), int)):
        errs.append("creature missing integer power/toughness")
    return errs


# ------------------------------------------------------------------ batch run

def _effect_shapes(card: dict, manifest: dict) -> set[tuple]:
    """(ability kind, node, target word) for every effect; the word is the
    manifest shorthand the target selector matches, else its canonical JSON."""
    from .oracle_v06 import _canon
    words = {}
    for pos, ws in manifest["v06"]["selector"]["shorthands"].items():
        for w, s in ws.items():
            words[(pos, _canon(json.loads(s)))] = w
    out = set()
    bodies = [(a.get("kind"), a) for a in card.get("abilities", []) or []]
    if isinstance(card.get("spell"), dict):
        bodies.append(("spell", card["spell"]))
    for kind, b in bodies:
        if kind == "static":
            out.add((kind, b.get("static"), words.get(("staticAffected", _canon(b.get("affected"))), "custom")))
        for e in b.get("effects", []) or []:
            t = e.get("target")
            w = words.get(("target", _canon(t)), "custom") if t is not None else "-"
            out.add((kind, e.get("node"), w))
    return out


def _prior_batches(out_dir: Path, batch: str) -> list[dict]:
    reports = []
    for p in sorted((out_dir / "batches").glob("*.json")):
        if p.stem < batch:
            reports.append(json.loads(p.read_text(encoding="utf-8")))
    return reports


def _review(reviews_dir: Path | None, batch: str) -> dict:
    if not reviews_dir:
        return {}
    p = Path(reviews_dir) / f"v06-{batch}.json"
    if not p.is_file():
        return {}
    doc = json.loads(p.read_text(encoding="utf-8"))
    bad = doc.get("bad", {})
    if not isinstance(bad, dict):
        raise ValueError(f"{p}: 'bad' must map oracleId -> reason")
    return bad


def run_intake(in_dir, batch: str, out_dir, *, schema: dict, manifest: dict, oracle_paths=DEFAULT_ORACLE,
               overrides_dir="overrides", reviews_dir="reviews") -> dict:
    in_dir, out_dir = Path(in_dir), Path(out_dir)
    if not in_dir.is_dir():
        raise FileNotFoundError(f"--in {in_dir} is not a directory")
    index = load_oracle_index(oracle_paths)
    judge = Judge(index, schema, manifest, Path(overrides_dir) if overrides_dir else None)
    rows = [judge.judge(p.name, p.read_bytes()) for p in sorted(in_dir.glob("*.json"))]

    # Review rules (docs/V06_INTAKE.md §6): this batch's bad list, and escalation /
    # suspension from earlier batches' reviews, per prompt version.
    prior = _prior_batches(out_dir, batch)
    bad_by_batch_prompt: Counter = Counter()
    seen_prompts: set = set()
    seen_shapes: set = set()
    for rep in prior:
        rbad = _review(reviews_dir, rep["batch"])
        for r in rep["rows"]:
            seen_prompts.add(r.get("promptVersion"))
            if r["oracleId"] in rbad:
                bad_by_batch_prompt[(rep["batch"], r.get("promptVersion"))] += 1
            for s in r.get("shapes", []):
                seen_shapes.add(tuple(s))
    suspended = {p for (_, p), n in bad_by_batch_prompt.items() if n >= 2}
    escalated = {p for (_, p), n in bad_by_batch_prompt.items() if n >= 1}
    this_bad = _review(reviews_dir, batch)
    for r in rows:
        if r["status"] != "accepted":
            continue
        if r["oracleId"] in this_bad:
            r.update(status="rejected-by-review", stage="review", reasons=[f"reviewer: {this_bad[r['oracleId']]}"])
        elif r["promptVersion"] in suspended:
            r.update(status="accepted-pending-review", stage="review",
                     reasons=[f"prompt version {r['promptVersion']!r} suspended: 2+ bad in one earlier batch"])

    # Always-sampled reasons, in oracleId order so "first of a shape" is stable.
    pool = sorted((r for r in rows if r["status"] in ("accepted", "accepted-pending-review")),
                  key=lambda r: r["oracleId"])
    for r in pool:
        shapes = sorted(_effect_shapes(r["_card"], manifest), key=lambda t: tuple(map(str, t)))
        r["shapes"] = [list(s) for s in shapes]
        why = []
        new = [s for s in shapes if s not in seen_shapes]
        if new:
            why.append("first accepted card of shape " + ", ".join("/".join(map(str, s)) for s in new))
            seen_shapes.update(new)
        if r["notes"]:
            why.append("soft round-trip divergence")
        if r["perCardFallback"]:
            why.append("per-card round-trip fallback")
        if r["promptVersion"] not in seen_prompts:
            why.append(f"new prompt version {r['promptVersion']!r}")
        r["alwaysSampled"] = why
    for r in rows:
        r.setdefault("shapes", [])
        r.setdefault("alwaysSampled", [])
        r.setdefault("sampled", None)

    always, random_part = select_sample(pool, batch, escalated)
    write_outputs(rows, batch, out_dir, index, always, random_part, escalated, suspended)
    counts = Counter(r["status"] for r in rows)
    return {"batch": batch, "counts": dict(sorted(counts.items())), "files": len(rows)}


def select_sample(pool: list[dict], batch: str, escalated: set) -> tuple[list[dict], list[dict]]:
    """Always-sampled cards first (all of them; render_sample shows SAMPLE_CAP in
    full), then a seeded random share of the rest per prompt version, filling the
    room left under SAMPLE_CAP."""
    always = [r for r in pool if r["alwaysSampled"]]
    rest = [r for r in pool if not r["alwaysSampled"]]
    rng = random.Random(int(hashlib.sha256(batch.encode()).hexdigest(), 16))
    picked = []
    for p in sorted({r["promptVersion"] for r in rest}, key=str):
        group = [r for r in rest if r["promptVersion"] == p]
        share = max(10, math.ceil(math.sqrt(len(group)))) * (2 if p in escalated else 1)
        idx = sorted(range(len(group)), key=lambda i: rng.random())[:share]
        picked += [group[i] for i in sorted(idx)]
    random_part = picked[:max(0, SAMPLE_CAP - len(always))]
    for r in random_part:
        r["sampled"] = "random"
    for r in always[:SAMPLE_CAP]:
        r["sampled"] = "always"
    for r in always[SAMPLE_CAP:]:
        r["sampled"] = "always (listed by id: over the cap)"
    return always, random_part


# ------------------------------------------------------------------ outputs

def _public(r: dict) -> dict:
    return {k: v for k, v in r.items() if not k.startswith("_")}


def write_outputs(rows, batch, out_dir: Path, index, always, random_part, escalated, suspended) -> None:
    (out_dir / "batches").mkdir(parents=True, exist_ok=True)
    store = out_dir / "store"
    store.mkdir(parents=True, exist_ok=True)
    # This batch owns its store entries: drop them, then write the accepted ones.
    owned = {}
    for p in sorted(store.glob("*.json")):
        e = json.loads(p.read_text(encoding="utf-8"))
        if e.get("batch") == batch:
            p.unlink()
        else:
            owned[p.stem] = e.get("batch")
    for r in rows:
        if r["status"] != "accepted":
            continue
        sha = r["oracleTextSha256"]
        other = owned.get(sha)
        if other is not None and other > batch:
            r["notes"].append(f"store keeps batch {other!r} for this oracle text")
            continue
        entry = {"provisional": PROVISIONAL, "batch": batch, "oracleId": r["oracleId"], "name": r["name"],
                 "oracleTextSha256": sha, "promptVersion": r["promptVersion"], "rendered": r["rendered"],
                 "file": {"schemaVersion": r["_stamp"], "cards": [r["_card"]]}}
        (store / f"{sha}.json").write_text(dump(entry), encoding="utf-8")
    report = {"batch": batch, "provisional": PROVISIONAL,
              "counts": dict(sorted(Counter(r["status"] for r in rows).items())),
              "rows": [_public(r) for r in rows]}
    (out_dir / "batches" / f"{batch}.json").write_text(dump(report), encoding="utf-8")
    (out_dir / f"sample-{batch}.md").write_text(render_sample(batch, rows, index, always, random_part,
                                                              escalated, suspended), encoding="utf-8")


def render_sample(batch, rows, index, always, random_part, escalated, suspended) -> str:
    pool = [r for r in rows if r["status"] in ("accepted", "accepted-pending-review")]
    full = always[:SAMPLE_CAP] + random_part
    out = [f"# v0.6 intake sample — batch `{batch}`", ""]
    if PROVISIONAL:
        out += ["**PROVISIONAL**: the engine's verdicts on the oracle cross-check corpus are not vendored yet; "
                "`accepted` means the compiler's gates passed.", ""]
    if len(always) > SAMPLE_CAP:
        out += [f"**{len(always)} cards are always-sampled, over the cap of {SAMPLE_CAP}.** The first "
                f"{SAMPLE_CAP} are shown in full; the rest are listed by id at the end.", ""]
    counts = Counter(r["status"] for r in rows)
    out += ["| status | files |", "|---|---|"] + [f"| {k} | {v} |" for k, v in sorted(counts.items())] + [""]
    out += [f"Accepted or pending: {len(pool)}. Shown: {len(full)} ({min(len(always), SAMPLE_CAP)} always-sampled, "
            f"{len(random_part)} random, seeded by the batch id).",
            f"Escalated prompt versions: {sorted(map(str, escalated)) or 'none'}. "
            f"Suspended: {sorted(map(str, suspended)) or 'none'}.", "",
            "Reply with `ok` or `bad <oracleId>: <why>` per card; the user commits it as "
            f"`reviews/v06-{batch}.json` as `{{\"bad\": {{\"<oracleId>\": \"<why>\"}}}}`.", ""]
    for i, r in enumerate(full, 1):
        ref = index[r["oracleId"]]
        out += [f"## {i}. {r['name']} — `{r['oracleId']}`", "",
                f"Status: {r['status']}. Sampled: {r['sampled']}"
                + (f" ({'; '.join(r['alwaysSampled'])})" if r["alwaysSampled"] else "") + ".",
                f"Prompt version: `{r['promptVersion']}`.", ""]
        if r["notes"]:
            out += ["Notes: " + "; ".join(r["notes"]), ""]
        out += ["Oracle text:", "", "```text", oracle_clean(ref["oracleText"], ref["name"], type_line=ref["typeLine"]), "```", "",
                "Rendered DSL:", "", "```text", r["rendered"] or "", "```", "",
                "JSON:", "", "```json", json.dumps(r["_card"], indent=2, sort_keys=True, ensure_ascii=False), "```", ""]
    if len(always) > SAMPLE_CAP:
        out += ["## Always-sampled, listed by id (over the cap)", ""]
        out += [f"- `{r['oracleId']}` {r['name']}: {'; '.join(r['alwaysSampled'])}" for r in always[SAMPLE_CAP:]]
        out.append("")
    return "\n".join(out).rstrip("\n") + "\n"


# ------------------------------------------------------------------ queue

def build_queue(oracle_paths, store_dir, overrides_dir="overrides") -> list[dict]:
    """Cards to send for translation: playable single-face cards with no
    accepted store entry for their current text and no override."""
    from .normalize import is_playable
    index = load_oracle_index(oracle_paths)
    have = {p.stem for p in Path(store_dir).glob("*.json")} if store_dir and Path(store_dir).is_dir() else set()
    over = {p.stem for p in Path(overrides_dir).glob("*.json")} if overrides_dir and Path(overrides_dir).is_dir() else set()
    rows = []
    for oid, c in index.items():
        ok, _ = is_playable(c["raw"])
        if not ok or c["sha"] in have or oid in over:
            continue
        rows.append({"oracleId": oid, "name": c["name"], "typeLine": c["typeLine"], "manaCost": c["manaCost"],
                     "power": c["raw"].get("power"), "toughness": c["raw"].get("toughness"),
                     "oracleText": c["oracleText"], "oracleTextSha256": c["sha"]})
    return sorted(rows, key=lambda r: (r["name"], r["oracleId"]))
