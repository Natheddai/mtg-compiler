"""Pattern parser, one part: one sentence or paragraph read by the rows and the readers of the other modules. See `patterns.py`."""

from __future__ import annotations

import re

from .search import Refused
from . import (
    activated_extras, attack_duty, attack_goad, auras, batch10, batch11, batch12, batch13, batch14, batch2, batch3,
    batch4, batch5, batch6, batch8, batch9, choices, chosen_destroy, class_levels, creature_grants, events,
    exile_play, group_bonus, library_top, mana_timing, mixed_mana, monarch_sneak, optional, other_casts, pay_reveal,
    planeswalkers, prepared, sagas, stack_copies, token_copy, x_costs)
from .version import dsl_at_least
from .pattern_build import SELF_COST_MODIFIER, build_from_match
from .pattern_costs import parse_activation_costs
from .pattern_missing import match_missing
from .pattern_table import PATTERNS


def _since_ok(pat: dict, dsl: str) -> bool:
    """A pattern only matches contracts at or past its `since` version.

    Numeric (major, minor) comparison via dsl_at_least: a string `<=`
    would order "0.10" before "0.2".
    """
    return dsl_at_least(dsl, pat.get("since", "0.1"))


def match_pattern(sentence: str, dsl: str = "0.1") -> tuple[dict | None, dict | None]:
    """Try every pattern against one sentence.

    Returns (pattern_dict_or_None, match_or_None).
    """
    s = sentence.strip()
    for pat in PATTERNS:
        if not _since_ok(pat, dsl):
            continue
        rx = pat["regex02"] if "regex02" in pat and dsl_at_least(dsl, "0.2") else pat["regex"]
        m = re.match(rx, s, re.IGNORECASE)
        if m and "accept" in pat and not pat["accept"].search(s):
            continue
        if m:
            return pat, m
    return None, None


def _read_043(s: str, dsl: str) -> tuple[str | None, dict] | None:
    """The texts of `choices.py`, `x_costs.py`, `exile_play.py` and `auras.py` (DSL 0.43)."""
    if not dsl_at_least(dsl, choices.SINCE):
        return None
    man, text = events._manifest(), " ".join(s.split())
    built = choices.read_trigger(text, man, dsl)
    if built is None:
        built = exile_play.read(text, man, dsl, batch14.parse_costs)
    if built is not None and not isinstance(built, Refused):
        built = {"ability": built}
    if built is None:
        built = x_costs.spell_body(text, man, dsl, lambda t, d: parse_text(t, d))
        if built is not None and not isinstance(built, Refused):
            built = {"spell": built}
    if built is None:
        built = auras.read(text, man, dsl, lambda t: _read_sentence(t, dsl))
    if built is None:
        return None
    if isinstance(built, Refused):
        return None, {"missing_only": {"construct": built.construct, "oraclePhrase": s.strip(),
                                       "proposedNodeShape": {"note": built.reason}}}
    return "P160_c11", built


def _read_sentence(s: str, dsl: str) -> tuple[str | None, dict]:
    """One sentence: the older readers first, then the bonuses of an Aura's host and of a described group (P231, P232),
    which so change no sentence read before."""
    got = _read_older(s, dsl)
    if got[1] and "missing_only" not in got[1] and "missing" not in got[1]:
        return got
    text = " ".join(s.split())
    for reader in (auras.read_bonus, group_bonus.read_group):
        built = reader(text, events._manifest(), dsl)
        if isinstance(built, dict):
            return "P231_bonus", built
        if built is not None and not got[1]:
            return None, {"missing_only": {"construct": built.construct, "oraclePhrase": s.strip(),
                                           "proposedNodeShape": {"note": built.reason}}}
    return got


def _read_older(s: str, dsl: str) -> tuple[str | None, dict]:
    """One sentence through the missing-construct detectors and the patterns -> (pattern id, fragment).
    {} is "no pattern read it"; {"missing_only": record} is a missing-construct hit."""
    joined = batch4.read_joined(s, dsl, parse_activation_costs)
    if joined is not None:                                 # P095: a sentence only `batch4.join` makes (DSL 0.28)
        return joined
    joined = batch5.read_joined(s, dsl)
    if joined is not None:                                 # P099: a sentence only `batch5.join` makes (DSL 0.30)
        return joined
    joined = batch6.read_joined(s, dsl)
    if joined is not None:                                 # P102-P104: a text only `batch6.join` makes (DSL 0.35)
        return joined
    cast = other_casts.read(" ".join(s.split()), events._manifest(), dsl, batch14.parse_costs)   # P177-P179 (0.44)
    if isinstance(cast, Refused):
        return None, {"missing_only": {"construct": cast.construct, "oraclePhrase": s.strip(),
                                       "proposedNodeShape": {"note": cast.reason}}}
    if cast is not None:
        return "P177_cast", cast
    for reader in (mixed_mana, group_bonus, pay_reveal, token_copy, attack_goad, creature_grants):   # P180-P199
        built = reader.read(" ".join(s.split()), events._manifest(), dsl)
        if isinstance(built, Refused):
            return None, {"missing_only": {"construct": built.construct, "oraclePhrase": s.strip(),
                                           "proposedNodeShape": {"note": built.reason}}}
        if built is not None:
            return ("P180_c13" if reader in (mixed_mana, group_bonus, pay_reveal) else "P188_c14a"), built
    text, man = " ".join(s.split()), events._manifest()
    for reader in (planeswalkers, chosen_destroy, library_top, class_levels):   # P200-P215
        args = (lambda t: _read_sentence(t, dsl)[1],) if reader in (planeswalkers, chosen_destroy) else ()
        built = reader.read(text, man, dsl, *args)
        if isinstance(built, Refused):
            return None, {"missing_only": {"construct": built.construct, "oraclePhrase": s.strip(),
                                           "proposedNodeShape": {"note": built.reason}}}
        if built is not None:
            return "P200_c14b", built
    built = monarch_sneak.read(text, man, dsl, lambda t: _read_sentence(t, dsl)[1])   # P216-P219
    if isinstance(built, Refused):
        return None, {"missing_only": {"construct": built.construct, "oraclePhrase": s.strip(),
                                       "proposedNodeShape": {"note": built.reason}}}
    if built is not None:
        return "P216_c15", built
    built = stack_copies.read(text, man, dsl, batch14.parse_costs)   # P220-P222
    if isinstance(built, Refused):
        return None, {"missing_only": {"construct": built.construct, "oraclePhrase": s.strip(),
                                       "proposedNodeShape": {"note": built.reason}}}
    if built is not None:
        return "P220_c16", built
    built = attack_duty.read(text, man, dsl)   # P223-P224
    if isinstance(built, Refused):
        return None, {"missing_only": {"construct": built.construct, "oraclePhrase": s.strip(),
                                       "proposedNodeShape": {"note": built.reason}}}
    if built is not None:
        return "P223_c17", built
    for reader in (sagas, prepared):   # P226-P230
        built = reader.read(text, man, dsl, lambda t: _read_sentence(t, dsl)[1])
        if isinstance(built, Refused):
            return None, {"missing_only": {"construct": built.construct, "oraclePhrase": s.strip(),
                                           "proposedNodeShape": {"note": built.reason}}}
        if built is not None:
            return "P226_c18", built
    early = _read_043(s, dsl)                              # P164-P175 (DSL 0.43)
    if early is not None:
        return early
    early = batch14.read(s, events._manifest(), dsl, lambda t: _read_sentence(t, dsl))   # P146-P159 (DSL 0.42)
    if early is not None:
        return early
    early = batch13.read_joined(s, events._manifest(), dsl)   # P137-P145 (DSL 0.40, 0.41)
    if early is not None:
        return early
    early = batch12.read_joined(s, events._manifest(), dsl)   # P130: a text `batch12.join` makes (DSL 0.39)
    if early is not None:
        return early
    early = batch9.read(s, events._manifest(), dsl)
    if early is not None:                                  # 0.36 shapes an older reader would refuse first
        return early
    early = batch10.read(s, events._manifest(), dsl, lambda t: _read_sentence(t, dsl))   # 0.37 (C8c)
    if early is not None:
        return early
    early = batch11.read(s, events._manifest(), dsl)      # 0.38 (C8d)
    if early is not None:
        return early
    miss = match_missing(s, dsl)
    if miss:
        return None, {"missing_only": miss}
    pat, m = match_pattern(s, dsl)
    frag = build_from_match(pat["id"], m, s, dsl) if pat is not None else {}
    if not frag:
        # Card batch 2 (DSL 0.26, `batch2.py`) reads only what no older pattern read, so every older output is unchanged.
        alt = batch2.read(s, dsl)
        if alt is not None:
            return alt
        # The compiler-only side job (DSL 0.26, `mana_timing.py`): also only what no older pattern read.
        alt = mana_timing.read(s, dsl, parse_activation_costs)
        if alt is not None:
            return alt
        # Card batch 3 (DSL 0.27, `batch3.py`): also only what no older reader read.
        alt = batch3.read(s, dsl, parse_activation_costs)
        if alt is not None:
            return alt
        # Card batch 4 (DSL 0.28, `batch4.py`): also only what no older reader read.
        alt = batch4.read(s, dsl, parse_activation_costs)
        if alt is not None:
            return alt
        # Card batch 5 (DSL 0.29, `batch5.py`): also only what no older reader read.
        alt = batch5.read(s, dsl, parse_activation_costs)
        if alt is not None:
            return alt
        # Card batch 6 (DSL 0.35, `batch6.py`): also only what no older reader read.
        alt = batch6.read(s, dsl, parse_activation_costs)
        if alt is not None:
            return alt
        # Card batch 8 (DSL 0.35, `batch8.py`): also only what no older reader read.
        alt = batch8.read(s, dsl)
        if alt is not None:
            return alt
    if pat is None:
        return None, {}
    return pat["id"], frag


def _read_without_label_or_may(s: str, dsl: str) -> tuple[str, dict] | None:
    """A sentence no pattern read as written, read again without an ability word ("Enrage — ") and without a leading
    "you may" (`optional.py`). Used only when what remains is read in full by a pattern; an unread remainder leaves the
    sentence as it was. "you may" becomes `optional` on the one effect, or a named refusal (a spell, more than one
    effect, a kind or node the manifest does not list)."""
    for rest, may in optional.strip(s):
        pid, frag = _read_sentence(rest, dsl)
        if pid is None or not frag or "missing_only" in frag or pid == "P022_modal":
            continue
        if "missing" in frag:
            return pid, {"missing": {**frag["missing"], "oraclePhrase": s.strip()}}
        if may:
            made = optional.make_optional(frag, events._manifest(), dsl)
            if isinstance(made, Refused):
                return pid, {"missing": {"construct": made.construct, "oraclePhrase": s.strip(),
                                         "proposedNodeShape": {"note": made.reason}}}
            frag = made
        return pid, frag
    return None


def _read_from_hand(s: str, dsl: str) -> tuple[str, dict] | None:
    """"[Channel — ]<costs>, Discard this card: <effect>" read as "<costs>: <effect>" by the patterns that exist, then
    made an ability from the hand (`activated_extras.py`). Used only for a sentence nothing read as written, and only
    when what remains is read in full as one plain activated ability."""
    split = activated_extras.split_hand_cost(s)
    if split is None:
        return None
    text, position = split
    pid, frag = _read_sentence(text, dsl)
    if pid is None or not frag or "missing_only" in frag or pid == "P022_modal":
        return None
    if "missing" in frag:
        return pid, {"missing": {**frag["missing"], "oraclePhrase": s.strip()}}
    if "ability" not in frag:
        return None
    ability = activated_extras.to_hand_ability(frag["ability"], position)
    if ability is None:
        return None
    refusal = activated_extras.hand_refusal(events._manifest(), dsl)
    if refusal is not None:
        return pid, {"missing": {"construct": refusal.construct, "oraclePhrase": s.strip(),
                                 "proposedNodeShape": {"note": refusal.reason}}}
    return pid, {"ability": ability}


def parse_sentences(
    sentences: list[str],
    dsl: str = "0.1",
    ability_costs: dict[str, list[dict | None]] | None = None,
    if_you_do: dict[str, list[list[dict] | None]] | None = None,
    restrictions: dict[str, list[dict | None]] | None = None,
) -> tuple[list[dict], dict | None, list[str], list[dict]]:
    """Parse normalised sentences into DSL fragments.

    Returns (abilities, spell_or_None, residue, missing).
    `abilities` are ability dicts, `spell_or_None` is a spellBody (for
    instants/sorceries), `residue` sentences no pattern covered, `missing`
    missing-node records. Modal detection returns modes via spell=None and
    a modal marker in residue handling (see parse_text). `dsl` selects the
    target contract (see build_from_match).
    """
    abilities: list[dict] = []
    spell: dict | None = None
    residue: list[str] = []
    missing: list[dict] = []
    modal_hit = False
    queued = {k: list(v) for k, v in (ability_costs or {}).items()}
    queued_follow = {k: list(v) for k, v in (if_you_do or {}).items()}
    queued_restriction = {k: list(v) for k, v in (restrictions or {}).items()}

    for s in sentences:
        own_cost = queued[s].pop(0) if queued.get(s) else None
        own_follow = queued_follow[s].pop(0) if queued_follow.get(s) else None
        own_restriction = queued_restriction[s].pop(0) if queued_restriction.get(s) else None
        pid, frag = _read_sentence(s, dsl)
        if "missing_only" in frag or not frag:
            # Not read as written: an ability word and "you may" in front of it are dropped when what remains is read
            # in full (`optional.py`); a sentence read before this change is never touched.
            alt = _read_without_label_or_may(s, dsl)
            if alt is not None:
                pid, frag = alt
        if not frag:
            hand = _read_from_hand(s, dsl)         # "Channel — {2}, Discard this card: ..." (`activated_extras.py`)
            if hand is not None:
                pid, frag = hand
        if "missing_only" in frag:
            missing.append(frag["missing_only"])
            residue.append(s)
            continue
        if not frag:
            residue.append(s)
            continue
        if "missing" in frag:                    # read in full and refused with a named reason (P049-P051)
            missing.append(frag["missing"])
            residue.append(s)
            continue
        if pid == "P022_modal":
            modal_hit = True
            residue.append(s)
            continue
        if "ability" in frag:
            if SELF_COST_MODIFIER in frag["ability"] and any(SELF_COST_MODIFIER in a for a in abilities):
                residue.append(s)                  # a card has one self cost modifier field: never merge two (C4)
                continue
            if own_cost is not None:
                frag["ability"]["costModifier"] = own_cost
            if own_follow is not None:           # the effects of the "If you do, ..." sentence that follows (`ifYouDid`)
                frag["ability"]["effects"] = list(frag["ability"]["effects"]) + own_follow
            if own_restriction is not None:     # "Activate only as a sorcery." etc. on its line (`mana_timing.py`)
                frag["ability"] = {**frag["ability"], **own_restriction}
            abilities.append(frag["ability"])
        elif "abilityCost" in frag:                # no activated ability before it on its line
            missing.append({"construct": "cost_modifier_activated", "oraclePhrase": s.strip(),
                            "proposedNodeShape": {"note": "no activated ability on its line to belong to"}})
            residue.append(s)
        elif "abilities" in frag:
            # A single sentence producing more than one ability atomically
            # (e.g. "Equipped creature gets +N/+M and has <keyword>.") --
            # build_from_match already returned {} instead when any part of
            # the combination wasn't representable, so this is never partial.
            abilities.extend(frag["abilities"])
        elif "spell" in frag:
            if spell is not None:
                # Two spell bodies: only valid for multi-ability permanents
                # if both are abilities; two spells = ambiguous -> residue.
                residue.append(s)
                continue
            spell = frag["spell"]
        else:
            residue.append(s)

    modal_modes: dict | None = None
    if modal_hit:
        modal_modes = build_modal(sentences, dsl)
        if modal_modes is None:
            missing.append(
                {
                    "construct": "modal_modes",
                    "oraclePhrase": "Choose one — ...",
                    "proposedNodeShape": {
                        "modes": {"choose": 1, "options": [{"label": "...", "effects": []}]},
                        "note": "schema HAS modes but option-effect mapping needs per-option patterns",
                    },
                }
            )
    return abilities, spell, residue, missing


# These modules import this one back, so they come after the definitions.
from .patterns import build_modal, parse_text  # noqa: E402
