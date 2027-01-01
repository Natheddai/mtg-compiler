"""Pattern parser: sentence-level data-driven patterns producing DSL nodes.

Each pattern is DATA (dict) with its own test and sample cards (see
tests/test_patterns.py and tests/golden/golden_100.json). The parser never
guesses: a sentence matching no pattern is residue. Residue goes to the
LLM stage (offline, cached) or becomes unparseable with a missing-node
record. Partial abilities are never emitted.
"""

from __future__ import annotations

import re
from collections import Counter

from .search import Refused
from . import (
    activated_extras, attack_duty, attack_goad, auras, batch12, batch13, batch14, batch2, batch3, batch4, batch5,
    batch6, batch7, batch8, choices, chosen_destroy, class_levels, creature_grants, dice, events, exile_play, grants,
    joined_parts, mana_timing, mixed_mana, monarch_sneak, optional, other_casts, pay_reveal, planeswalkers, prepared, sagas,
    stack_copies, token_copy, x_costs)
from .version import dsl_at_least
from .pattern_build import build_from_match
from .pattern_missing import match_missing

# Read elsewhere under this module's name.
from .pattern_build import SELF_COST_MODIFIER  # noqa: F401
from .pattern_costs import _COSTS, parse_activation_costs  # noqa: F401
from .pattern_missing import MISSING_PATTERNS  # noqa: F401
from .pattern_table import GRANT_BUILDERS, PATTERNS  # noqa: F401
from .pattern_words import (  # noqa: F401
    NUMBER_WORDS, draw_count, grantable_keyword_tokens, parse_count, subtype_to_perm_id, word_number)


def build_modal(sentences: list[str], dsl: str = "0.1") -> dict | None:
    """Assemble a modes block from modal oracle text.

    Handles 'Choose one — \\n• opt1 \\n• opt2' where each option is itself
    pattern-parseable (currently draw/destroy/counter/gainLife options).
    Returns None if any option is unparseable (caller records missing).
    """
    full = " ".join(sentences)
    m = re.match(r"^Choose (one|two) —\.?\s*(.*)$", full, re.IGNORECASE | re.DOTALL)
    if not m:
        return None
    choose = 1 if m.group(1).lower() == "one" else 2
    rest = m.group(2)
    # Options split on • (already split into sentences may have lost bullets;
    # re-split on '•' fallback: split on period-boundaries starting with •).
    opts = [o.strip() for o in re.split(r"•", rest) if o.strip()]
    if len(opts) < 2:
        # Try splitting sentences that start after the header.
        opts = [s for s in sentences[1:] if s.strip()]
        if len(opts) < 2:
            return None
    options = []
    for o in opts:
        o = o.strip()
        if not o.endswith("."):
            o += "."
        pat, mm = match_pattern(o, dsl)
        if pat is None or mm is None:
            return None
        frag = build_from_match(pat["id"], mm, o, dsl)
        if "spell" not in frag:
            return None
        sp = frag["spell"]
        options.append(
            {
                "label": o,
                "targets": sp.get("targets", "none"),
                "effects": sp["effects"],
            }
        )
    return {"choose": choose, "options": options}


PERMANENT_TYPES = frozenset({"Artifact", "Creature", "Enchantment", "Land", "Planeswalker", "Battle"})


def stray_spell_sentences(types: list[str], spell: dict | None, oracle_text: str, dsl: str) -> list[str]:
    """The permanent guard (ruling 2026-11-27-1ae8518 item 5): a permanent card never carries a one-shot
    top-level `spell`. -> [] when that holds; else the sentences that built the spell (the whole text when
    no single sentence did, e.g. a proposal from the LLM stage)."""
    from .normalize import split_sentences

    if spell is None or not PERMANENT_TYPES & set(types):
        return []
    found = []
    for sentence in split_sentences(oracle_text):
        pat, m = match_pattern(sentence, dsl)
        if pat is not None and "spell" in build_from_match(pat["id"], m, sentence, dsl):
            found.append(sentence)
    return found or [oracle_text]


def _merge_bound_residue(marked: list[tuple[str, bool]], parsed: list[str]) -> list[str]:
    """The bound sentences and the parser's own residue as one list, in text order."""
    pending = Counter(parsed)
    out: list[str] = []
    for sentence, bound in marked:
        if bound:
            out.append(sentence)
        elif pending[sentence]:
            pending[sentence] -= 1
            out.append(sentence)
    assert not +pending, f"residue not found in the text: {list(+pending)}"      # never drop residue (C4)
    return out


def _bind_ability_costs(marked: list[tuple[str, bool]], dsl: str) \
        -> tuple[list[tuple[str, bool]], dict[str, list[dict | None]]]:
    """"This ability costs {1} less to activate ..." belongs to the activated ability before it on its line
    (P053). -> (the sentences with each consumed cost sentence removed, {host sentence: its modifier per
    occurrence}). It is consumed when the host parses to one activated ability (the modifier goes on it) or
    when the host is residue, which keeps the card out whole (C4). Any other host leaves it as residue; so
    does a second one."""
    consumed: set[int] = set()
    hosts: dict[str, list[dict | None]] = {}
    host: int | None = None
    done = False
    for i, (sentence, bound) in enumerate(marked):
        if not bound:
            host, done = i, False
            hosts.setdefault(sentence, []).append(None)
            continue
        if host is None or done or match_missing(sentence, dsl):
            continue
        pat, m = match_pattern(sentence, dsl)
        if pat is None or pat["id"] != "P053_cost_modifier":
            continue
        cost = build_from_match(pat["id"], m, sentence, dsl).get("abilityCost")
        text = marked[host][0]
        if cost is None or ":" not in re.sub(r'"[^"]*"', "", text):
            continue
        abilities, spell, residue, _missing = parse_sentences([text], dsl)
        if residue == [text]:
            consumed.add(i)
        elif not residue and spell is None and len(abilities) == 1 and abilities[0].get("kind") == "activated":
            consumed.add(i)
            hosts[text][-1] = cost
        done = i in consumed
    return [x for i, x in enumerate(marked) if i not in consumed], hosts


def _bind_if_you_do(marked: list[tuple[str, bool]], dsl: str) \
        -> tuple[list[tuple[str, bool]], dict[str, list[list[dict] | None]]]:
    """"{cost}: You may <A>. If you do, <B>." -> `<B>` belongs to the activated ability before it on its line. B is read
    as the same ability with the same cost ("{cost}: <B>"), and its effects, each with `ifYouDid`, join the host's.
    -> (the sentences with each consumed "If you do" sentence removed, {host sentence: its extra effects per
    occurrence}). A sentence that cannot be bound stays where it was and ends as residue (C4); a host that is residue
    keeps its "If you do" sentence out of the way (it is bound, so `_merge_bound_residue` adds it to the residue)."""
    consumed: set[int] = set()
    hosts: dict[str, list[list[dict] | None]] = {}
    host: int | None = None
    done = False
    for i, (sentence, bound) in enumerate(marked):
        if not bound:
            host, done = i, False
            hosts.setdefault(sentence, []).append(None)
            continue
        m = optional.IF_YOU_DO.match(sentence.strip())
        if host is None or done or m is None or match_missing(sentence, dsl):
            continue
        text = marked[host][0]
        costs, sep, _ = re.sub(r'"[^"]*"', lambda q: "_" * len(q.group(0)), text).partition(":")
        if not sep:
            continue
        cost_text = text[:len(costs)]
        abilities, spell, residue, _missing = parse_sentences([text], dsl)
        if residue or spell is not None or len(abilities) != 1:
            continue
        host_ability = abilities[0]
        follow_abilities, follow_spell, follow_residue, _fm = parse_sentences([f"{cost_text}: {m.group('rest')}"], dsl)
        if follow_residue or follow_spell is not None or len(follow_abilities) != 1:
            continue
        follow = follow_abilities[0]
        if follow.get("kind") != "activated" or follow.get("costs") != host_ability.get("costs") \
                or follow.get("costModifier") or follow.get("timing") != host_ability.get("timing"):
            continue
        effects = optional.if_you_do_effects(follow["effects"], host_ability, events._manifest(), dsl)
        if isinstance(effects, Refused):
            continue
        hosts[text][-1] = effects
        consumed.add(i)
        done = True
    return [x for i, x in enumerate(marked) if i not in consumed], hosts


def _bind_second_effect(marked: list[tuple[str, bool]], dsl: str, taken: dict[str, list]) \
        -> tuple[list[tuple[str, bool]], dict[str, list[list[dict] | None]]]:
    """"{cost}: <A>. You gain N life." -> "You gain N life." is the second effect of the activated ability before it on its
    line (`activated_extras.py`). -> (the sentences with each consumed sentence removed, {host sentence: the extra
    effects per occurrence}). Consumed only when the host parses alone to exactly one activated ability with one effect,
    has no "If you do" effects already (`taken`), and the manifest allows a second effect; any other sentence stays where
    it was and ends as residue (C4)."""
    consumed: set[int] = set()
    hosts: dict[str, list[list[dict] | None]] = {}
    host: int | None = None
    done = False
    index = 0
    for i, (sentence, bound) in enumerate(marked):
        if not bound:
            host, done = i, False
            index = len(hosts.setdefault(sentence, []))
            hosts[sentence].append(None)
            continue
        effect = activated_extras.gain_life_effect(sentence) or (
            batch7.damage_to_you_effect(sentence) if dsl_at_least(dsl, batch7.SINCE) else None)
        if host is None or done or effect is None or match_missing(sentence, dsl):
            continue
        text = marked[host][0]
        if ":" not in re.sub(r'"[^"]*"', "", text):
            continue
        if taken.get(text) and index < len(taken[text]) and taken[text][index] is not None:
            continue
        abilities, spell, residue, _missing = parse_sentences([text], dsl)
        if residue or spell is not None or len(abilities) != 1 or abilities[0].get("kind") != "activated" \
                or len(abilities[0].get("effects", [])) != 1:
            continue
        if activated_extras.second_effect_refusal(abilities[0], events._manifest(), dsl,
                                                  effect["node"]) is not None:
            continue
        hosts[text][index] = [effect]
        consumed.add(i)
        done = True
    return [x for i, x in enumerate(marked) if i not in consumed], hosts


def _bind_activation_restriction(marked: list[tuple[str, bool]], dsl: str) \
        -> tuple[list[tuple[str, bool]], dict[str, list[dict | None]], list[dict]]:
    """"{cost}: <A>. Activate only as a sorcery." / "... Activate only once each turn." -> the restriction belongs to the
    activated ability before it on its line (`mana_timing.py`; like `_bind_second_effect`). -> (the sentences with each
    consumed restriction removed, {host sentence: the fields per occurrence}, named refusals). Consumed only when the host
    parses alone to exactly one activated ability and the manifest implements the value; any other sentence stays where it
    was and ends as residue (C4), with the named refusal `activation_restriction` when only the gate stopped it."""
    consumed: set[int] = set()
    hosts: dict[str, list[dict | None]] = {}
    refusals: list[dict] = []
    host: int | None = None
    host_ability: dict | None = None
    index = 0
    for i, (sentence, bound) in enumerate(marked):
        if not bound:
            host, host_ability = i, None
            index = len(hosts.setdefault(sentence, []))
            hosts[sentence].append(None)
            text = sentence
            if ":" in re.sub(r'"[^"]*"', "", text):
                abilities, spell, residue, _missing = parse_sentences([text], dsl)
                if not residue and spell is None and len(abilities) == 1 and abilities[0].get("kind") == "activated":
                    host_ability = abilities[0]
            continue
        fields = mana_timing.restriction_fields(sentence)
        if fields is None and host is not None and host_ability is not None and not match_missing(sentence, dsl):
            # Card batch 3 (DSL 0.27): "Activate only if ...", "Spend this mana only ...", a spend rider (`batch3.py`).
            so_far = hosts[marked[host][0]][index] or {}
            extra = batch3.follow(sentence, {**host_ability, **so_far}, dsl)
            if extra is None:                              # card batch 4 (DSL 0.28): an "Activate only during" step
                extra = batch4.follow(sentence, {**host_ability, **so_far}, dsl)
            if isinstance(extra, Refused):
                refusals.append({"construct": extra.construct, "oraclePhrase": sentence.strip(),
                                 "proposedNodeShape": {"note": extra.reason}})
            elif extra is not None:
                hosts[marked[host][0]][index] = {**so_far, **extra}
                consumed.add(i)
            continue
        if host is None or host_ability is None or fields is None or match_missing(sentence, dsl):
            continue
        so_far = hosts[marked[host][0]][index] or {}
        refusal = mana_timing.restriction_refusal({**host_ability, **so_far}, fields, events._manifest(), dsl)
        if refusal is not None:
            refusals.append({"construct": refusal.construct, "oraclePhrase": sentence.strip(),
                             "proposedNodeShape": {"note": refusal.reason}})
            continue
        hosts[marked[host][0]][index] = {**so_far, **fields}
        consumed.add(i)
    return [x for i, x in enumerate(marked) if i not in consumed], hosts, refusals


def _manifest_for_conditions() -> dict:
    from . import events
    return events._manifest()


def _refuse_shared_target(spell: dict | None, sentences: list[str], residue: list[str],
                          missing: list[dict]) -> tuple[dict | None, list[str]]:
    """C9a (CR 601.2c; Agony Warp ruling 2017-03-14): each "target" in a spell picks its own. The engine asks once for a
    spell, so one that says "target <noun>" twice is refused, never compiled with one shared target (C4)."""
    if spell is None:
        return spell, residue
    text = [s for s in sentences if ":" not in s]
    nouns = [n.lower() for s in text for n in re.findall(r"\btarget ([a-z]+)", s, re.IGNORECASE) if n.lower() != "of"]
    if len(nouns) == len(set(nouns)):
        return spell, residue
    bad = [s for s in text if re.search(r"\btarget [a-z]", s, re.IGNORECASE)]
    for s in bad:
        missing.append({"construct": "shared_target", "oraclePhrase": s.strip(),
                        "proposedNodeShape": {"note": "a spell with two \"target\"s of one noun needs two choices"}})
    return None, residue + [s for s in bad if s not in residue]


def parse_text(oracle_text: str, dsl: str = "0.1") -> tuple[list[dict], dict | None, dict | None, list[str], list[dict]]:
    """The text read by the readers of whole sentences; what they leave unread is taken apart and joined
    (`joined_parts.py`), all of the card or nothing."""
    read = _parse_text(oracle_text, dsl)
    if read[3] or read[4] or (read[0] and read[1] is not None and joined_parts.torn(oracle_text, dsl, _parse_text)):
        joined = joined_parts.read(oracle_text, dsl, _parse_text)
        if joined is not None:
            return joined[0], joined[1], None, [], []
    return read


def _parse_text(
    oracle_text: str,
    dsl: str = "0.1",
) -> tuple[list[dict], dict | None, dict | None, list[str], list[dict]]:
    """Full text parse: keywords + patterns.

    Returns (abilities, spell, modes, residue, missing). Caller decides
    compiled vs unparseable: any residue or missing -> not fully parsed.
    `dsl` selects the target contract (see build_from_match).
    """
    from .keywords import extract_keywords
    from .normalize import mark_after_activated

    chosen = choices.read_text(oracle_text, events._manifest(), dsl, _parse_text, parse_text)   # P160-P163: bullets and gift (0.43)
    if chosen is not None:
        return chosen
    classed = class_levels.read_text(oracle_text, events._manifest(), dsl, _parse_text)   # P212 (0.46)
    if classed is not None:
        return classed
    saga = sagas.read_text(oracle_text, events._manifest(), dsl, _parse_text)   # P225 (0.49)
    if saga is not None:
        return saga
    lines, ways = other_casts.split_ways(mark_after_activated(oracle_text), dsl)     # P176: overload, flashback (0.44)
    marked = batch7.strip_ability_words(lines, dsl)        # card batch 7: 'Landfall — Whenever ...'
    if dsl_at_least(dsl, "0.25"):
        marked = grants.join_attach_then_grant(marked)     # P071: the attach trigger and its "That creature gains"
    marked = batch3.join(marked, dsl)                      # P079 / P086: two-sentence wordings read as one (0.27)
    marked = batch4.join(marked, dsl)                      # P094 / P095: two-sentence wordings read as one (0.28)
    marked = batch5.join(marked, dsl)                      # P099: Exile target creature + its controller gains life (0.30)
    marked = batch6.join(marked, dsl)                      # P102-P104: spell bodies, activations and triggers read whole (0.35)
    marked = batch12.join(marked, events._manifest(), dsl)   # P130/P131: a look and its continuation sentences (0.39)
    marked = batch13.join(marked, events._manifest(), dsl)   # P144/P145: a trigger and its second sentence (0.40)
    marked = batch14.join(marked, events._manifest(), dsl)   # P146-P158: sentences read only together (0.42)
    marked = x_costs.join(marked) if dsl_at_least(dsl, "0.43") else marked   # P168
    marked = exile_play.join(marked, dsl)                  # P169/P170
    marked = auras.join(marked, dsl)                       # P175
    marked = other_casts.join(marked, dsl)                 # P179
    marked = mixed_mana.join(marked, dsl)                  # P181/P182
    marked = pay_reveal.join(marked, dsl)                  # P187
    for reader in (token_copy, attack_goad, creature_grants,    # P188-P199
                   planeswalkers, chosen_destroy, class_levels, monarch_sneak,
                   stack_copies, attack_duty, prepared):    # P200-P230
        marked = reader.join(marked, dsl)
    sentences = [s for s, _ in marked]
    marked, ability_costs = _bind_ability_costs(marked, dsl)
    marked, if_you_do = _bind_if_you_do(marked, dsl)
    marked, second = _bind_second_effect(marked, dsl, if_you_do)
    marked, restrictions, restriction_missing = _bind_activation_restriction(marked, dsl)
    for host_text, extras in second.items():
        for i, extra in enumerate(extras):
            if extra is not None:
                if_you_do.setdefault(host_text, [None] * len(extras))[i] = extra
    keywords, ward_abilities, remaining, kw_missing = extract_keywords([s for s, bound in marked if not bound], dsl)
    # A protection line P066/P067 read at this stamp is not a missing keyword (0.25, engine 0.3.36).
    kw_missing = [k for k in kw_missing if not grants.reads(k.get("oraclePhrase", ""), dsl)
                  and not auras.reads(k.get("oraclePhrase", ""), events._manifest(), dsl)   # P171
                  and not isinstance(batch12.spell(k.get("oraclePhrase", ""), events._manifest(), dsl), dict)   # P135
                  and not (dsl_at_least(dsl, batch13.SINCE) and k.get("oraclePhrase", "").strip().rstrip(".") == "Myriad")]
    abilities, spell, residue, pat_missing = parse_sentences(remaining, dsl, ability_costs, if_you_do, restrictions)
    # A sentence bound to an activated ability on its line is not parsed alone: no pattern joins it to
    # that ability, so it is residue (C4).
    residue = _merge_bound_residue(marked, residue)
    abilities = list(ward_abilities) + abilities
    missing = list(kw_missing) + list(pat_missing) + restriction_missing
    # Re-check residue for missing constructs missed earlier.
    for r in residue:
        mm = match_missing(r, dsl)
        if mm and all(x["oraclePhrase"] != mm["oraclePhrase"] for x in missing):
            missing.append(mm)
    modes: dict | None = None
    if any("Choose one" in s or "Choose two" in s for s in sentences):
        modes = build_modal(sentences, dsl)
    if modes is not None:
        # Modal options are consumed into modes; standalone spell/ability
        # fragments from option sentences must not leak into residue.
        return list(ward_abilities), None, modes, [], list(kw_missing)
    # A roll on a card whose text depends on the result is refused with it (`dice.py`): never a roll without the
    # table or the "equal to the result" that gives it meaning (C4). Checked here, over the whole card, because the
    # result sentence is often bound to the roll's activated ability and never reaches parse_sentences.
    unread = [s for s in sentences if batch14.read(s, events._manifest(), dsl, lambda t: (None, {})) is None
              and not class_levels.ROLL_BENEATH.fullmatch(" ".join(s.split()))
              and not isinstance(attack_duty.read(" ".join(s.split()), events._manifest(), dsl), dict)]
    if dice.has_result_text(unread) and (dice.has_roll(abilities) or dice.has_roll(spell)):
        abilities = [a for a in abilities if not dice.has_roll(a)]
        spell = None if dice.has_roll(spell) else spell
        for s in sentences:
            if dice.ROLL_CLAUSE.search(s) and not dice.RESULT.search(s):
                if s not in residue:
                    residue.append(s)
                missing.append({"construct": "dice_result", "oraclePhrase": s.strip(),
                                "proposedNodeShape": {"note": "this card's text depends on the result of the roll"}})
        order = {s: i for i, s in enumerate(sentences)}
        residue = sorted(residue, key=lambda r: order.get(r, len(order)))
    # Card batch 8: "<a spell already read>. Draw a card." as one effect list.
    spell, residue = batch8.append_spell_tail(spell, sentences, residue, dsl, lambda t: parse_sentences([t], dsl)[1])
    spell, residue = other_casts.append_free_cast(spell, sentences, residue, events._manifest(), dsl, batch8._shape_key)
    spell, residue = _refuse_shared_target(spell, sentences, residue, missing)
    spell, residue, way_missing = other_casts.apply_ways(ways, spell, modes, residue, events._manifest(), dsl)
    missing.extend(way_missing)
    abilities = batch5.drop_unsatisfiable_planeswalker_conditions(abilities, sentences, residue, missing, _manifest_for_conditions())
    # Dedupe missing records (keyword extraction and sentence parsing can
    # flag the same sentence twice).
    seen: set[tuple[str, str]] = set()
    uniq: list[dict] = []
    for mrec in missing:
        key = (mrec.get("construct", ""), mrec.get("oraclePhrase", ""))
        if key not in seen:
            seen.add(key)
            uniq.append(mrec)
    return abilities, spell, modes, residue, uniq


# These modules import this one back, so they come after the definitions.
from .pattern_sentences import match_pattern, parse_sentences  # noqa: E402
from .pattern_sentences import _read_sentence  # noqa: E402, F401  (read under this name by tests)
