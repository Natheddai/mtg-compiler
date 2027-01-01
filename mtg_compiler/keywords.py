"""Keyword extraction: map keyword phrases to DSL keyword entries.

Cycling, prowess and exalted become the ability they stand for (`written_out.py`).
Parameterised abilities (ward) produce both a keyword entry and an ability
node. Constructs the schema cannot represent (protection, etc.) are
returned as missing-node records, never guessed.
"""

from __future__ import annotations

import re

# Canonical engine keywords (capabilities.json) keyed by oracle phrase.
KEYWORD_PHRASES: dict[str, str] = {
    "flying": "flying",
    "first strike": "first_strike",
    "double strike": "double_strike",
    "deathtouch": "deathtouch",
    "defender": "defender",
    "flash": "flash",
    "haste": "haste",
    "hexproof": "hexproof",
    "indestructible": "indestructible",
    "lifelink": "lifelink",
    "menace": "menace",
    "reach": "reach",
    "trample": "trample",
    "vigilance": "vigilance",
    "can't attack": "cant_attack",
    "cant attack": "cant_attack",
    "can't block": "cant_block",
    "cant block": "cant_block",
}

# Card batch 7 (read only at DSL 0.35 or later, so older stamps keep their output, I13): `shroud` as a keyword line, and
# the host's own restriction as one, "This creature can't block." (tilde-normalised). Neither goes in KEYWORD_PHRASES,
# which is also the table of what a sentence may grant ("gains can't block" is no sentence).
BATCH7_SINCE = "0.35"
BATCH7_LINES: dict[str, list[str]] = {"shroud": ["shroud"]}
CONVOKE_SINCE = "0.43"   # manifest keywords: read off a spell's cost when it is paid (702.51, 702.126)
CONVOKE_LINES: dict[str, list[str]] = {"convoke": ["convoke"], "improvise": ["improvise"]}
CHANGELING_SINCE = "0.46"   # manifest ownKeywords: every creature type, printed on the card (702.73a)
CHANGELING_LINES: dict[str, list[str]] = {"changeling": ["changeling"]}
BATCH11_SINCE = "0.38"
BATCH11_LINES: dict[str, list[str]] = {"storied": ["storied"]}
SELF_RESTRICTIONS: dict[str, list[str]] = {
    "~ can't block": ["cant_block"],
    "~ can't attack": ["cant_attack"],
    "~ can't attack or block": ["cant_attack", "cant_block"],
}

WARD_RE = re.compile(r"^ward\s+(\{[^}]*\})\s*\.?$", re.IGNORECASE)

# Constructs that look like keywords but have no schema representation.
MISSING_KEYWORD_PATTERNS: list[tuple[str, str, dict]] = [
    (
        "protection",
        r"protection\s+from\s+",
        {
            "construct": "keyword_protection",
            "proposedNodeShape": {
                "keyword": "protection",
                "params": {"from": "<quality>"},
                "note": "needs new keyword-protection node with 'from' set",
            },
        },
    ),
    (
        "kicker",
        r"^kicker\b",
        {
            "construct": "additional_cost_kicker",
            "proposedNodeShape": {
                "cost": "additionalCost",
                "params": {"kind": "kicker", "amount": "{...}"},
            },
        },
    ),
    (
        "toxic",
        r"^toxic\s+\d+",
        {
            "construct": "keyword_toxic",
            "proposedNodeShape": {"keyword": "toxic", "params": {"amount": 1}},
        },
    ),
    (
        "enchant",
        r"^enchant\b",
        {
            "construct": "keyword_enchant",
            "proposedNodeShape": {"keyword": "enchant", "params": {"what": "<quality>"}},
        },
    ),
    # "equip" was here (keyword_equip) before patterns.py's P036_equip recogniser
    # existed: now that a real recogniser emits the manifest-declared
    # {"kind": "keyword", "keyword": "equip", ...} shape, flagging every "Equip ..."
    # sentence missing here too would permanently keep equip cards unparseable
    # (parse_text ORs kw_missing with pat_missing unconditionally). An equip variant
    # the recogniser's regex doesn't match (e.g. "Equip legendary creature {3}.") now
    # falls through as plain residue instead -- still unparseable, just not
    # double-recorded as a missing-construct.
]


def extract_keywords(
    sentences: list[str],
    dsl: str | None = None,
) -> tuple[list[str], list[dict], list[str], list[dict]]:
    """Extract keywords from normalised sentences.

    Returns (keywords, ward_abilities, remaining_sentences, missing).
    `missing` entries are {construct, oraclePhrase, proposedNodeShape}.
    Matching is case-insensitive on already-tilde-substituted text.
    """
    from . import written_out
    from .version import dsl_at_least
    lines = {**BATCH7_LINES, **SELF_RESTRICTIONS} if dsl and dsl_at_least(dsl, BATCH7_SINCE) else {}
    if dsl and dsl_at_least(dsl, BATCH11_SINCE):
        lines = {**lines, **BATCH11_LINES}
    if dsl and dsl_at_least(dsl, CONVOKE_SINCE):
        lines = {**lines, **CONVOKE_LINES}
    if dsl and dsl_at_least(dsl, CHANGELING_SINCE):
        lines = {**lines, **CHANGELING_LINES}
    keywords: list[str] = []
    ward_abilities: list[dict] = []
    remaining: list[str] = []
    missing: list[dict] = []

    for s in sentences:
        low = s.strip().lower().rstrip(".")
        if lines and low.startswith("this creature "):          # card batch 7: "this creature can't block" = "~ can't block"
            low = "~" + low[len("this creature"):]
        # Ward with cost: 'Ward {2}.'
        m = WARD_RE.match(s.strip())
        if m:
            keywords.append("ward")
            ward_abilities.append(
                {
                    "kind": "ward",
                    "costs": [{"cost": "mana", "amount": m.group(1)}],
                }
            )
            continue
        # Comma-separated keyword line: 'Flying, haste' or single keyword.
        parts = [p.strip().lower() for p in low.split(",")]
        if parts and all(p in KEYWORD_PHRASES for p in parts):
            keywords.extend(KEYWORD_PHRASES[p] for p in parts)
            continue
        # A keyword line with cycling, prowess or exalted in it: those are written out, each instance on its own.
        written = [None if p in KEYWORD_PHRASES else written_out.ability(p, dsl) for p in parts]
        if any(written) and all(w is not None or p in KEYWORD_PHRASES for p, w in zip(parts, written)):
            keywords.extend(KEYWORD_PHRASES[p] for p in parts if p in KEYWORD_PHRASES)
            ward_abilities.extend(w for w in written if w is not None)
            continue
        if low in KEYWORD_PHRASES:
            keywords.append(KEYWORD_PHRASES[low])
            continue
        if low in lines:
            keywords.extend(lines[low])
            continue
        # Missing-keyword detectors.
        hit_missing = False
        for _name, pat, shape in MISSING_KEYWORD_PATTERNS:
            if re.search(pat, s.strip(), re.IGNORECASE):
                missing.append(
                    {
                        "construct": shape["construct"],
                        "oraclePhrase": s.strip(),
                        "proposedNodeShape": shape["proposedNodeShape"],
                    }
                )
                hit_missing = True
                break
        if hit_missing:
            remaining.append(s)
            continue
        remaining.append(s)

    # Dedupe keywords preserving order.
    seen: set[str] = set()
    deduped: list[str] = []
    for k in keywords:
        if k not in seen:
            seen.add(k)
            deduped.append(k)
    return deduped, ward_abilities, remaining, missing
