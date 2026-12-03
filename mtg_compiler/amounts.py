"""Computed amounts (ruling COMPILER-2026-11-29-4e19593 item 2; engine 0.3.25, DSL 0.18).

An amount worked out when the effect is applied, not a fixed number. The grammar is the general wording of the
amount phrase, read once here and fed to three patterns (P054 a spell, P055 a self trigger, P056 an activated
ability), so one English reader feeds one engine reader:

    amount phrase   the number of <permanents>                       -> {"kind": "count", "of": <selector>}
                    the greatest <power|toughness|mana value> among <permanents>
                                                                      -> {"kind": "greatest", "stat", "of"}
                    the total <power|toughness|mana value> of <permanents>
                                                                      -> {"kind": "total", "stat", "of"}
                    its power / this creature's power / ~'s power     -> {"kind": "statOf", "stat", "of": "source"}
                    that creature's power                            -> {"kind": "statOf", "stat", "of": "target"}
    effect clause   <SELF> deals damage equal to <A> to <T>   |   <SELF> deals damage to <T> equal to <A>
                    <SELF> deals X damage to <T>, where X is <A>
                    <SELF> deals N damage to <T> for each <permanent>
                    You gain|lose life equal to <A>   |   You gain|lose X life, where X is <A>
                    You gain|lose N life for each <permanent>   (also: Each opponent|player loses ...)
                    Draw cards equal to <A>   |   Draw X cards, where X is <A>   |   Draw a card|N cards for each <permanent>

Every `<permanents>` goes through `cost_modifiers.parse_permanents` (the cost-modifier count reader), so a word it
cannot read leaves the whole sentence as residue (C4). Everything the engine can say comes from the pinned manifest
(C3): `v06.amount.kinds` (with `supportedSince`, `implementedPositions`, `countFields`, `countOf`, and `of`'s
`implemented` words), `computedSlots`, `computedOwners`, and the owner's target words (`triggerShapes`,
`activatedTargets`, `spellTargets`/`effectTargets`). A sentence read in full that the manifest cannot say is refused
by name (`Refused`, construct `amount_computed`), never emitted with a part dropped.
"""

from __future__ import annotations

import re

from .cost_modifiers import _field_ok, _manifest, parse_permanents
from . import tokens
from .search import Refused
from .version import dsl_at_least

CONSTRUCT = "amount_computed"

_NUM = {"a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7,
        "eight": 8, "nine": 9, "ten": 10}
_N = r"(?:\d+|one|two|three|four|five|six|seven|eight|nine|ten)"
_STATS = {"power": "power", "toughness": "toughness", "mana value": "manaValue"}
_STAT = r"(?:power|toughness|mana value)"
_SELF = r"(?:~|this (?:creature|artifact|enchantment|land|permanent))"

# The amount phrase. `np` is a noun phrase for parse_permanents; the statOf words are fixed.
_AMOUNT = (rf"(?:the number of .+?|the greatest {_STAT} among .+?|the total {_STAT} of .+?"
           rf"|(?:its|~'s|this (?:creature|artifact|enchantment|land|permanent)'s) {_STAT}"
           rf"|(?:that creature's|target creature's) {_STAT})")
_AMOUNT_RX = {
    "count": re.compile(r"the number of (?P<np>.+)", re.IGNORECASE),
    "greatest": re.compile(rf"the greatest (?P<stat>{_STAT}) among (?P<np>.+)", re.IGNORECASE),
    "total": re.compile(rf"the total (?P<stat>{_STAT}) of (?P<np>.+)", re.IGNORECASE),
    "source": re.compile(rf"(?:its|~'s|this (?:creature|artifact|enchantment|land|permanent)'s) (?P<stat>{_STAT})",
                         re.IGNORECASE),
    "target": re.compile(rf"(?:that creature's|target creature's) (?P<stat>{_STAT})", re.IGNORECASE),
}

# A player or object word -> (node target word). The word is checked against the owner's list in the manifest.
_DAMAGE_TO = {"each opponent": "eachOpponent", "each player": "eachPlayer", "you": "you", "any target": "targetAny",
              "target creature": "targetCreature", "target player": "targetPlayer",
              "target opponent": "targetOpponent", "each creature": "eachCreature",
              "each creature your opponents control": "eachCreatureOpponentsControl"}
_LOSE_TO = {"you": "you", "each opponent": "eachOpponent", "each player": "eachPlayer",
            "target player": "targetPlayer", "target opponent": "targetOpponent"}
_T_DAMAGE = "(?:" + "|".join(re.escape(w) for w in sorted(_DAMAGE_TO, key=len, reverse=True)) + ")"

# --- effect clauses. Group names: n, a (amount phrase), x, t (target), np (the `for each` noun phrase). ---
_DEAL = rf"{_SELF} deals "
_CLAUSES: list[tuple[str, str, re.Pattern]] = [
    # (node, shape, regex over the clause without its final period)
    ("damage", "equal", re.compile(rf"{_DEAL}damage equal to (?P<a>{_AMOUNT}) to (?P<t>{_T_DAMAGE})", re.I)),
    ("damage", "equal", re.compile(rf"{_DEAL}damage to (?P<t>{_T_DAMAGE}) equal to (?P<a>{_AMOUNT})", re.I)),
    ("damage", "where", re.compile(rf"{_DEAL}X damage to (?P<t>{_T_DAMAGE}), where X is (?P<a>{_AMOUNT})", re.I)),
    ("damage", "each", re.compile(rf"{_DEAL}(?P<n>{_N}) damage to (?P<t>{_T_DAMAGE}) for each (?P<np>.+)", re.I)),
    ("gainLife", "equal", re.compile(rf"you gain life equal to (?P<a>{_AMOUNT})", re.I)),
    ("gainLife", "where", re.compile(rf"you gain X life, where X is (?P<a>{_AMOUNT})", re.I)),
    ("gainLife", "each", re.compile(rf"you gain (?P<n>{_N}) life for each (?P<np>.+)", re.I)),
    ("loseLife", "equal", re.compile(r"(?P<t>you|each opponent|each player|target player|target opponent)"
                                     rf" loses? life equal to (?P<a>{_AMOUNT})", re.I)),
    ("loseLife", "where", re.compile(r"(?P<t>you|each opponent|each player|target player|target opponent)"
                                     rf" loses? X life, where X is (?P<a>{_AMOUNT})", re.I)),
    ("loseLife", "each", re.compile(r"(?P<t>you|each opponent|each player|target player|target opponent)"
                                    rf" loses? (?P<n>{_N}) life for each (?P<np>.+)", re.I)),
    ("draw", "equal", re.compile(rf"draw cards equal to (?P<a>{_AMOUNT})", re.I)),
    ("draw", "where", re.compile(rf"draw X cards, where X is (?P<a>{_AMOUNT})", re.I)),
    ("draw", "each", re.compile(r"draw (?P<n>a card|one card|two cards|three cards|four cards|five cards|\d+ cards)"
                                r" for each (?P<np>.+)", re.I)),
]
_SLOT = {"damage": "amount", "gainLife": "amount", "loseLife": "amount", "draw": "count", "createToken": "count"}

# One regex per owner. Each only claims a sentence that names a computed amount ("equal to", "for each",
# ", where X is"), so it never shadows a pattern earlier in the list or hides a sentence it cannot read.
_MARK = r"(?:equal to|for each|, where X is)"
_EVENTS = {"attacks": "attacks", "enters": "entersBattlefield", "enters the battlefield": "entersBattlefield",
           "dies": "dies", "leaves the battlefield": "leavesBattlefield"}
SPELL_REGEX = rf"^(?!(?:When|Whenever|At the beginning)\b)(?P<body>[^:\"]*\b{_MARK}\b[^:\"]*)\.$"
TRIGGER_REGEX = (rf"^(?:When|Whenever) ~ (?P<event>attacks|enters(?: the battlefield)?|dies|leaves the battlefield),"
                 rf" (?P<body>[^:\"]*\b{_MARK}\b[^:\"]*)\.$")
# parse_activation_costs' cost list; kept in step with patterns._COSTS by the audit test.
_COST_PART = r'(?:(?:\{(?:[0-9]+|[WUBRGCT])\})+|Sacrifice [^,:"]+|Pay [1-9][0-9]* life)'
ACTIVATED_REGEX = (rf"^(?P<costs>{_COST_PART}(?:, {_COST_PART})*): (?P<body>[^:\"]*\b{_MARK}\b[^:\"]*)\.$")

# The M01 (variable_x) exception: a bare X is read here only in these four "where X is <amount>" shapes, and only when
# the amount names where it counts (a controller or the battlefield) or a stat of the source or target. Any other X
# ("the number of cards in your hand") stays the named variable_x blocker.
_NOT_X = r"(?:(?!\bX\b)[^.])"
X_FORM = (rf"\A{_NOT_X}*?\b(?:deals X damage|gains? X life|loses? X life|draw X cards?)\b{_NOT_X}*?, where X is (?:"
          rf"(?:the number of|the greatest {_STAT} among|the total {_STAT} of) {_NOT_X}+?"
          rf" (?:you control|your opponents control|an opponent controls|on the battlefield|attacking)"
          rf"|(?:its|~'s|this (?:creature|artifact|enchantment|land|permanent)'s|that creature's) {_STAT})\.\Z")


def _number(tok: str) -> int | None:
    tok = tok.lower()
    return int(tok) if tok.isdigit() else _NUM.get(tok)


def _refuse(why: str) -> Refused:
    return Refused(CONSTRUCT, why)


def _kind_ok(name: str, node: str, owner: str, manifest: dict, dsl: str) -> Refused | None:
    """The manifest says whether this amount kind can fill this slot of this owner at this DSL."""
    amount = manifest["v06"].get("amount", {})
    spec = amount.get("kinds", {}).get(name)
    if spec is None:
        return _refuse(f"the pinned manifest has no amount kind {name}")
    if "supportedSince" not in spec or not dsl_at_least(dsl, spec["supportedSince"]):
        return _refuse(f"amount kind {name} is not supported at DSL {dsl} in the pinned manifest")
    if "effect" not in spec.get("implementedPositions", []):
        return _refuse(f"amount kind {name} is not implemented at the effect position")
    if _SLOT[node] not in amount.get("computedSlots", {}).get(node, []):
        return _refuse(f"{node}.{_SLOT[node]} does not take a computed amount in the pinned manifest")
    if owner not in amount.get("computedOwners", []):
        return _refuse(f"a {owner} ability does not take a computed amount in the pinned manifest")
    return None


def _count_selector(np: str, spec: dict, manifest: dict, dsl: str, plural: bool) -> dict | Refused | None:
    """A permanents phrase -> the `of` selector, a refusal, or None when a word is unread."""
    if re.search(r"\bhistoric\b", np, re.IGNORECASE):
        return _refuse("historic is not a count field in the pinned manifest")
    read = parse_permanents(np, manifest, plural=plural)
    if read is None:
        return None
    sel, zoned = read
    if not zoned and not sel.get("attacking"):          # only an attacker is surely on the battlefield
        return _refuse(f"the count names no controller or the battlefield: {np}")
    if sel["of"] != spec.get("countOf"):
        return _refuse("the manifest counts another kind of object")
    for field in sorted(sel):
        if not _field_ok(field, "effectCount", set(spec.get("countFields", [])), manifest, dsl):
            return _refuse(f"{field}: not a count field in the pinned manifest")
    return sel


def parse_amount(phrase: str, node: str, owner: str, manifest: dict, dsl: str, *, targeted: bool = False,
                 times: int | None = None, singular_np: bool = False, its_ok: bool = False) -> dict | Refused | None:
    """The amount phrase -> an amount object, a `Refused`, or None when unread.

    `times` is the N of "N for each <permanent>" (a singular noun phrase, `singular_np`)."""
    phrase = phrase.strip()
    if singular_np:
        name, m = "count", re.fullmatch(r"(?P<np>.+)", phrase)
    else:
        name = m = None
        for key, rx in _AMOUNT_RX.items():
            m = rx.fullmatch(phrase)
            if m:
                name = key
                break
        if m is None:
            return None
    kind = {"source": "statOf", "target": "statOf"}.get(name, name)
    refusal = _kind_ok(kind, node, owner, manifest, dsl)
    spec = manifest["v06"].get("amount", {}).get("kinds", {}).get(kind, {})
    if name in ("source", "target"):
        stat = _STATS[m.group("stat").lower()]
        which = name
        if which == "source" and phrase.lower().startswith("its ") and not its_ok:
            return None          # "its" is the effect's own subject only in "~ deals damage equal to its power"
        if which == "source" and owner == "spell":
            return _refuse("a spell has no power or toughness of its own to read")
        if which not in spec.get("params", {}).get("of", {}).get("implemented", []):
            return refusal or _refuse(f"statOf {which} is not implemented in the pinned manifest")
        if which == "target" and not targeted:
            return refusal or _refuse("'that creature's' needs a targeted effect in the same spell or ability")
        return refusal or {"kind": "statOf", "stat": stat, "of": which}
    sel = _count_selector(m.group("np"), spec, manifest, dsl, plural=not singular_np) if spec else None
    if sel is None or isinstance(sel, Refused):
        return sel if isinstance(sel, Refused) else None
    if refusal:
        return refusal
    if name == "count":
        out: dict = {"kind": "count", "of": sel}
        if times is not None and times != 1:
            out["times"] = times
        return out
    return {"kind": name, "stat": _STATS[m.group("stat").lower()], "of": sel}


def _targets(node: str, owner: str, word: str, manifest: dict) -> tuple[str, str] | Refused | None:
    """The English target word -> (node target word, spell `targets` envelope), or a refusal. None when unread."""
    word = word.lower()
    table = _LOSE_TO if node == "loseLife" else _DAMAGE_TO
    w = "you" if node in ("gainLife", "draw") else table.get(word)
    if w is None:
        return None
    v06 = manifest["v06"]
    if owner == "spell":                 # the manifest's (node, target, targets) triples are the whole truth
        for triple in manifest.get("spellTriples", []):
            if triple.get("node") == node and triple.get("target") == w:
                return w, triple["targets"]
        return _refuse(f"{node} to {w!r}: not a spell (node, target, targets) triple in the pinned manifest")
    if owner == "triggered":
        allowed = manifest.get("triggerShapes", {}).get(node, [])
    else:
        allowed = v06.get("activatedTargets", {}).get(node, [])
    if w.startswith("target"):
        return _refuse(f"a targeted {node} in a {owner} ability has no declared target; not read")
    if w not in allowed:
        return _refuse(f"{node} to {w!r}: not in the pinned manifest's {owner} target words")
    return w, "none"


def build_effect(body: str, owner: str, manifest: dict, dsl: str) -> tuple[dict, str] | Refused | None:
    """One effect clause -> (effect node, spell `targets` envelope), a `Refused`, or None when unread."""
    if " for each " in body and tokens.mentions_token(body):      # 0.3.27: a token count, `createToken.count`
        return tokens.build_token(body, owner, manifest, dsl)
    for node, shape, rx in _CLAUSES:
        m = rx.fullmatch(body)
        if not m:
            continue
        groups = m.groupdict()
        tword = groups.get("t") or ("you" if node != "damage" else None)
        if node == "damage" and tword is None:
            return None
        resolved = _targets(node, owner, tword or "you", manifest)
        if resolved is None or isinstance(resolved, Refused):
            return resolved
        target, envelope = resolved
        targeted = envelope != "none"
        if shape == "each":
            n = groups["n"]
            n = 1 if n.lower() in ("a card", "one card") else _number(n.split(" ")[0])
            if n is None:
                return None
            amount = parse_amount(groups["np"], node, owner, manifest, dsl, times=n, singular_np=True)
        else:
            amount = parse_amount(groups["a"], node, owner, manifest, dsl, targeted=targeted,
                                  its_ok=node == "damage")
        if amount is None or isinstance(amount, Refused):
            return amount
        return {"node": node, "target": target, _SLOT[node]: amount}, envelope
    return None


def build(m: re.Match, owner: str, manifest: dict | None = None, dsl: str | None = None) -> dict | Refused | None:
    """A P054/P055/P056 match -> {"spell"|"ability": ...}, a `Refused`, or None when any word is unread."""
    man = manifest or _manifest()
    dsl = dsl or man["dsl"]
    built = build_effect(m.group("body"), owner, man, dsl)
    if built is None or isinstance(built, Refused):
        return built
    effect, envelope = built
    if owner == "spell":
        return {"spell": {"targets": envelope, "effects": [effect]}}
    if owner == "triggered":
        return {"ability": {"kind": "triggered", "trigger": {"on": _EVENTS[m.group("event").lower()],
                                                              "scope": "self"}, "effects": [effect]}}
    return {"costs_text": m.group("costs"), "effects": [effect]}
