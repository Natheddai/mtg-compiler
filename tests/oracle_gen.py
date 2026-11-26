"""Seeded random DSL v0.6-style cards for the manifest-oracle cross-check corpus.

Files are stamped with the version of SCHEMA (0.12 since engine 0.3.11; 0.10 at 0.3.8; 0.8 at 0.3.3, which
ruled the v0.6 and v0.7 schemas defective, F1) and judged schema-first: a schema-invalid file
is ``Structure`` (engine F3), whatever the manifest oracle alone would say.

Every choice is drawn from the vendored manifest's tables (``v06`` plus the
top-level vocabularies the oracle reads); nothing here names a constraint,
node rule or limit. Draws are biased toward legal values so the corpus holds a
useful share of supported cards, with a small rate of off-table values, wrong
JSON types and stray keys so every rejection cause appears.

Only ``random.Random(seed).randrange`` is used (via ``_pick``/``_chance``), so
the corpus is the same on every Python the CI matrix runs.

    python tests/oracle_gen.py --write   # regenerate tests/golden/oracle_v06_random.*
"""

from __future__ import annotations

import collections
import hashlib
import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SEED = 20261115
COUNT = 2000
GOLDEN = ROOT / "tests" / "golden" / "oracle_v06_random.jsonl"
META = ROOT / "tests" / "golden" / "oracle_v06_random.meta.json"
SCHEMA = ROOT / "schema" / "card-dsl.v0.12.json"

JUNK_WORDS = ["Artifact", "bogus", "Test", "targetPermanent", "eachArtifact", "pump"]


class Gen:
    def __init__(self, manifest: dict, seed: int):
        self.M = manifest
        self.V = manifest["v06"]
        self.r = random.Random(seed)
        self.sh = {p: {w: json.loads(s) for w, s in d.items()}
                   for p, d in self.V["selector"]["shorthands"].items()}

    # -------------------------------------------------------------- primitives
    def _chance(self, pct: int) -> bool:
        return self.r.randrange(100) < pct

    def _pick(self, seq):
        seq = list(seq)
        return seq[self.r.randrange(len(seq))]

    def _some(self, seq, lo=1, hi=2):
        seq = list(seq)
        n = lo + self.r.randrange(hi - lo + 1)
        return [self._pick(seq) for _ in range(n)]

    def _junk(self):
        return self._pick(JUNK_WORDS)

    def _wrong_type(self):
        return self._pick([None, 7, "x", True, [], {}])

    # -------------------------------------------------------------- card
    def card(self, i: int) -> dict:
        M, V = self.M, self.V
        c = {"id": f"r{i:04d}", "oracleId": f"oracle-r{i:04d}", "name": f"Random {i:04d}"}
        roll = self.r.randrange(100)
        if roll < 82:
            types = [self._pick(M["cardTypes"])]
        elif roll < 92:
            types = self._some(M["cardTypes"], 2, 2)
        elif roll < 97:
            types = [self._junk()]
        else:
            types = []
        c["types"] = types
        if self._chance(15):
            c["supertypes"] = self._some(M["supertypes"] + ([self._junk()] if self._chance(10) else []), 1, 2)
        if self._chance(40):
            subs = self._some(V["subtypes"], 1, 2)
            if self._chance(10):
                subs = [s.replace("'", "’") for s in subs] + ["Urza’s"]
            if self._chance(6):
                subs.append(self._junk())
            c["subtypes"] = subs
        if self._chance(30):
            kws = self._some(M["keywords"], 1, 2)
            if self._chance(8):
                kws = [k.upper().replace("_", "-") for k in kws]
            if self._chance(5):
                kws.append(self._junk())
            c["keywords"] = kws
        if self._chance(5):
            c["layout"] = self._pick(M["layouts"] + M["layoutsDefinedNotImplemented"] + ["NORMAL", "prepare", 3])
        if self._chance(2):
            c[self._pick(M["unsupportedCardKeys"])] = []
        if any(t in ("Creature",) for t in types):
            c["power"], c["toughness"] = self.r.randrange(6), 1 + self.r.randrange(5)
        spellish = any(t in ("Instant", "Sorcery") for t in types)
        if (spellish and self._chance(88)) or (not spellish and self._chance(5)):
            c["spell"] = self.body("spell")
        n = 1 + self.r.randrange(2) if not spellish else (1 if self._chance(10) else 0)
        if n:
            c["abilities"] = [self.ability() for _ in range(n)]
        if self._chance(8):
            self.mutate(c)
        return c

    def mutate(self, c: dict) -> None:
        """One structural fault somewhere in the card."""
        holders = []

        def walk(o):
            if isinstance(o, dict):
                holders.append(o)
                for v in o.values():
                    walk(v)
            elif isinstance(o, list):
                for v in o:
                    walk(v)
        walk(c)
        h = self._pick(holders)
        roll = self.r.randrange(3)
        if roll == 0:
            h["bogusField"] = 1
        elif roll == 1 and h:
            h[self._pick(sorted(h))] = self._wrong_type()
        elif h:
            del h[self._pick(sorted(h))]

    # -------------------------------------------------------------- abilities
    def ability(self) -> dict:
        kinds = sorted(self.V["abilityKinds"])
        weighted = kinds + ["triggered"] * 4 + ["activated"] * 4 + ["static"] * 2
        kind = self._junk() if self._chance(3) else self._pick(weighted)
        if kind not in self.V["abilityKinds"]:
            return {"kind": kind}
        a = {"kind": kind}
        a.update(self.body(kind))
        return a

    def body(self, kind: str) -> dict:
        spec = self.V["abilityKinds"][kind]
        out = {}
        for name in sorted(spec["fields"]):
            fs = spec["fields"][name]
            if fs.get("required") and not self._chance(3) or not fs.get("required") and self._chance(30):
                out[name] = self.value(fs, kind)
        if kind == "static":
            self.static_params(out)
        if kind == "spell" and isinstance(out.get("effects"), list) and out["effects"] and self._chance(85):
            self.agree_spell_targets(out)
        return out

    def static_params(self, a: dict) -> None:
        node = a.get("static")
        rule = self.V["staticNodes"].get(node) if isinstance(node, str) else None
        if not rule or self._chance(10):
            return
        fields = self.V["abilityKinds"]["static"]["fields"]
        for f in list(a):
            if f not in ("kind", "static", "affected", "duration", "while") and f not in rule["allowed"] and self._chance(85):
                del a[f]
        for f in rule["required"] + ([self._pick(rule["allowed"])] if rule["anyOf"] and rule["allowed"] else []):
            if f not in a:
                a[f] = self.value(fields[f], "static")
        if a.get("duration") == "asLongAs" and "while" not in a and self._chance(85):
            a["while"] = self.condition("while")
        if a.get("duration") != "asLongAs" and "while" in a and self._chance(85):
            del a["while"]

    def agree_spell_targets(self, body: dict) -> None:
        e = body["effects"][0]
        if not isinstance(e, dict) or not isinstance(e.get("target"), dict):
            return
        canon = json.dumps(e["target"], sort_keys=True)
        word = next((w for w, s in self.sh["target"].items() if json.dumps(s, sort_keys=True) == canon), None)
        hits = [t for t in self.M["spellTriples"] if t["node"] == e.get("node") and t["target"] == word]
        if hits:
            t = self._pick(hits)
            if t["targets"] == "none" and self._chance(50):
                body.pop("targets", None)
            else:
                body["targets"] = t["targets"]

    # -------------------------------------------------------------- values
    def value(self, fs: dict, kind: str):
        t = fs.get("type")
        if self._chance(1):
            return self._wrong_type()
        if t == "enum":
            vals = self.V["subtypes"] if fs.get("valuesFrom") == "subtypes" else fs.get("values") or []
            impl = fs.get("implemented")
            if self._chance(3) or not vals:
                return self._junk()
            if impl and self._chance(80):
                return self._pick(impl)
            return self._pick(vals)
        if t == "int":
            lo = fs.get("min", 0)
            return lo - 1 + self.r.randrange(5) if self._chance(10) else lo + self.r.randrange(4)
        if t == "bool":
            return self._chance(50)
        if t == "string":
            return "   " if self._chance(4) else self._pick(["Soldier", "Germ", "grizzly", "Thopter"])
        if t == "mana":
            return self._pick(["{1}", "{2}{R}", "{W}{W}", "{C}"]) if not self._chance(8) else self._pick(["{X}", "2R", ""])
        if t == "strlist":
            vals = self.V["subtypes"] if fs.get("valuesFrom") == "subtypes" else fs.get("values") or ["x"]
            impl = fs.get("implemented")
            if self._chance(5):
                return []
            src = impl if impl and self._chance(80) else vals
            out = self._some(src, 1, 2 if not fs.get("implLen") or self._chance(15) else fs["implLen"])
            return out + [self._junk()] if self._chance(4) else out
        if t == "object":
            return {n: self.value(s, kind) for n, s in sorted(fs.get("fields", {}).items())
                    if s.get("required") or self._chance(30)}
        if t == "selector":
            return self.selector(fs.get("position"), kind)
        if t == "amount":
            return self.amount(fs.get("position"), fs.get("min"))
        if t == "condition":
            return self.condition(fs.get("position"))
        if t == "conditions":
            return [self.condition(None) for _ in range(1 + self.r.randrange(2))]
        if t == "costs":
            return self.costs(kind)
        if t == "effects":
            return self.effects(kind)
        return self._wrong_type()

    def selector(self, position, kind="", node=None):
        shorthands = self.sh.get(position, {})
        if shorthands and self._chance(70):
            words = list(shorthands)
            shapes = self._shape_words(kind, node)
            if shapes and self._chance(92):
                words = [w for w in words if w in shapes] or words
            return dict(shorthands[self._pick(words)])
        fields = self.V["selector"]["fields"]
        legal = [f for f in sorted(fields) if position in fields[f]["positions"]]
        names = sorted(fields) if self._chance(10) else legal
        s = {}
        if self._chance(15) and "self" in legal:
            s["self"] = True
        elif self._chance(95):
            s["of"] = self._pick(fields["of"]["values"])
        for f in self._some(names, 0, 3):
            if f in ("of",):
                continue
            s[f] = self.selector_value(fields[f])
        return s

    def selector_value(self, f: dict):
        t = f["type"]
        vals = self.V["subtypes"] if f.get("valuesFrom") == "subtypes" else f.get("values")
        if t == "bool":
            return self._chance(70)
        if t == "string":
            return self._pick(["grizzly", "   "])
        if t == "enum":
            return self._pick(vals) if not self._chance(5) else self._junk()
        if t == "enumlist":
            return [] if self._chance(5) else self._some(vals, 1, 2)
        if t == "stats":
            sub = f["sub"]
            return [{"stat": self._pick(sub["stat"]), "op": self._pick(sub["op"]), "value": self.r.randrange(5)}]
        if t == "quantity":
            q = {"kind": self._pick(f["sub"]["kind"])}
            if self._chance(60):
                q["n"] = self.r.randrange(4)
            return q
        return None

    def _shape_words(self, kind, node):
        if node is None:
            return None
        if kind == "spell":
            return {t["target"] for t in self.M["spellTriples"] if t["node"] == node}
        if kind == "triggered":
            return set(self.V["triggerShapes"].get(node, []))
        if kind == "activated":
            if node in self.V["activatedTargets"]:
                return set(self.V["activatedTargets"][node])
            return {a["target"] for a in self.M["activatedShapes"] if a["node"] == node}
        return None

    def amount(self, position, mn):
        roll = self.r.randrange(100)
        lo = mn or 0
        if roll < 72:
            return lo + self.r.randrange(4)
        if roll < 78:
            return lo - 1
        kinds = self.V["amount"]["kinds"]
        k = "fixed" if roll < 88 else self._pick(sorted(kinds))
        a = {"kind": k}
        for n, s in sorted(kinds[k].get("params", {}).items()):
            if s.get("required") or self._chance(40):
                a[n] = self.value(s, "amount") if s["type"] != "selector" else self.selector(s.get("position"))
        return a

    def condition(self, position):
        kinds = self.V["conditions"]["kinds"]
        names = [k for k in sorted(kinds) if position is None or position in kinds[k]["positions"]]
        if not names or self._chance(8):
            names = sorted(kinds)
        k = self._pick(names)
        c = {"condition": k}
        if k == "controls" and self._chance(60):
            c["selector"] = {"of": "permanent", "definition": "grizzly"}
            return c
        for n, s in sorted(kinds[k]["params"].items()):
            if s.get("required") or self._chance(30):
                if s["type"] == "selector":
                    c[n] = self.selector(s.get("position"))
                elif s["type"] == "condition":
                    c[n] = self.condition(None)
                else:
                    c[n] = self.value(s, "condition")
        return c

    def costs(self, kind):
        ck = self.V["costs"]["kinds"]
        spec = self.V["abilityKinds"].get(kind, {})
        pos = "activated" if kind == "keyword" else kind
        names = spec.get("costs") or [k for k in sorted(ck) if pos in ck[k]["positions"]]
        if not names or self._chance(4):
            names = sorted(ck)
        if self._chance(3):
            return []
        out = []
        for _ in range(1 + (self.r.randrange(2) if self._chance(35) else 0)):
            k = self._pick(names)
            c = {"cost": k}
            for n, s in sorted(ck[k]["params"].items()):
                if s.get("required") or self._chance(40):
                    if s["type"] == "selector":
                        c[n] = {"self": True} if self._chance(80) else self.selector(s.get("position"))
                    else:
                        c[n] = self.value(s, "cost")
            out.append(c)
        return out

    def effects(self, kind):
        ak = self.V["abilityKinds"][kind]
        if not ak["effects"]:
            return []
        n = 1 if self._chance(85) else (2 if self._chance(70) else 0)
        out = []
        for _ in range(n):
            pool = ak["effectsImplemented"] if ak["effectsImplemented"] and self._chance(90) else ak["effects"]
            node = self._pick(pool) if not self._chance(2) else self._pick(sorted(self.V["effects"]))
            e = {"node": node}
            for name, s in sorted(self.V["effects"][node]["slots"].items()):
                if s.get("required") and not self._chance(3) or not s.get("required") and self._chance(30):
                    if s["type"] == "selector":
                        e[name] = self.selector(s.get("position"), kind, node if name == "target" else None)
                    else:
                        e[name] = self.value(s, kind)
            out.append(e)
        return out


# ------------------------------------------------------------------ corpus I/O

def manifest_path() -> Path:
    from mtg_compiler.version import ENGINE_VERSION
    return ROOT / f"capabilities-{ENGINE_VERSION}.json"


def stamp() -> str:
    sys.path.insert(0, str(ROOT))
    from mtg_compiler.version import schema_version_for
    return schema_version_for(json.loads(SCHEMA.read_text(encoding="utf-8")))


def generate(manifest: dict, seed: int = SEED, count: int = COUNT) -> list[dict]:
    g = Gen(manifest, seed)
    v = stamp()
    return [{"schemaVersion": v, "cards": [g.card(i)]} for i in range(count)]


def build(manifest_file: Path | None = None) -> tuple[list[dict], dict]:
    sys.path.insert(0, str(ROOT))
    from mtg_compiler.oracle_v06 import ManifestOracle, schema_first_verdicts

    mpath = manifest_file or manifest_path()
    manifest = json.loads(mpath.read_text(encoding="utf-8"))
    schema = json.loads(SCHEMA.read_text(encoding="utf-8"))
    oracle = ManifestOracle(manifest)
    rows, causes, valid = [], collections.Counter(), collections.Counter()
    masked = 0
    for n, f in enumerate(generate(manifest)):
        # Judge the file as committed (sorted keys), which is also what the engine
        # reads: an unknown-key failure is collected in document order, so the
        # in-memory insertion order can give a different `causes` order.
        f = json.loads(dump_rows([f]))
        sv, verdicts = schema_first_verdicts(oracle, f, schema)
        r = verdicts[0]
        rows.append({"n": n, "file": f, "schemaValid": sv, "verdict": r.as_dict()})
        causes[r.cause or "supported"] += 1
        valid[f"schemaValid={sv} supported={r.supported}"] += 1
        if not sv and oracle.check_file(f)[0].supported:
            masked += 1  # the pre-0.3.3 bug: the manifest oracle alone says supported
    meta = {"seed": SEED, "count": COUNT, "generator": "tests/oracle_gen.py",
            "manifest": mpath.name,
            "manifestSha256": hashlib.sha256(mpath.read_bytes()).hexdigest(),
            "schema": SCHEMA.name, "schemaSha256": hashlib.sha256(SCHEMA.read_bytes()).hexdigest(),
            "order": "schema first: schemaValid=false gives Structure (engine 0.3.3 F3)",
            "verdicts": dict(sorted(causes.items())), "schemaVsOracle": dict(sorted(valid.items())),
            "schemaInvalidOracleAloneSupported": masked,
            "engineVerdicts": None,
            "note": "Compiler verdicts only (schema, then manifest oracle). The cross-check needs the engine "
                    "loader's verdicts on these same files (engineVerdicts is null until then)."}
    return rows, meta


def dump_rows(rows: list[dict]) -> str:
    return "".join(json.dumps(r, sort_keys=True, ensure_ascii=False, separators=(",", ":")) + "\n" for r in rows)


if __name__ == "__main__" and "--write" in sys.argv:
    rows, meta = build()
    GOLDEN.write_text(dump_rows(rows), encoding="utf-8")
    META.write_text(json.dumps(meta, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"wrote {GOLDEN.name} ({len(rows)} files) and {META.name}: {meta['verdicts']}")
