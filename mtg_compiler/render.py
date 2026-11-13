"""Round-trip renderer: DSL back to plain English for divergence flagging."""

from __future__ import annotations

import re


def _num(n: int, singular: str = "card", plural: str = "cards") -> str:
    if n == 1:
        return f"a {singular}"
    if n == 2 and plural == "cards":
        return "two cards"
    if n == 3 and plural == "cards":
        return "three cards"
    return f"{n} {plural if n != 1 else singular}"


def render_effect(effect: dict) -> str:
    node = effect.get("node")
    if node == "draw":
        return f"draw {_num(int(effect.get('count', 1)))}"
    if node == "destroy":
        return f"destroy {effect.get('target', 'targetCreature')}"
    if node == "damage":
        return f"deals {effect.get('amount', 0)} damage to {effect.get('target', '')}"
    if node == "gainLife":
        return f"you gain {effect.get('amount', 0)} life"
    if node == "loseLife":
        return f"{effect.get('target', '')} loses {effect.get('amount', 0)} life"
    if node == "counter":
        return "counter target spell"
    if node == "addMana":
        return f"add {{{effect.get('color', 'C')}}}"
    if node == "createToken":
        c = effect.get("count", 1)
        return f"create {c} {effect.get('power', '?')}/{effect.get('toughness', '?')} {effect.get('name', 'token')}"
    if node == "addCounters":
        return f"put {effect.get('count', 1)} +1/+1 counters on {effect.get('target', '')}"
    if node == "moveZone":
        return f"move {effect.get('target', '')} to {effect.get('destination', '')}"
    if node == "destroyAll":
        t = effect.get("target", "")
        return "destroy all creatures" if t == "eachCreature" else f"destroy all {t}"
    return f"<unknown effect {node}>"


def render_replacement(ab: dict) -> str:
    """Render a kind: replacement ability (replaces/instead)."""
    rep = ab.get("replaces", {})
    instead = ab.get("instead", {})
    scope = rep.get("scope", "")
    scope_word = {"you": "you", "each": "each permanent", "self": "~"}.get(scope, scope)
    event_word = {
        "dies": "would die",
        "draw": "would draw a card",
        "damage": "would be dealt damage",
        "zoneChange": "would change zones",
        "lifeGain": "would gain life",
        "lifeLoss": "would lose life",
    }.get(rep.get("event", ""), rep.get("event", ""))
    node = instead.get("node", "")
    if node == "moveZone":
        dest = instead.get("destination", "")
        instead_word = {
            "exile": "exile it",
            "hand": "return it to its owner's hand",
            "graveyard": "put it into its owner's graveyard",
            "battlefield": "put it onto the battlefield",
            "libraryTop": "put it on top of its owner's library",
            "libraryBottom": "put it on the bottom of its owner's library",
        }.get(dest, f"move it to {dest}")
    elif node == "skip":
        instead_word = "skip it"
    elif node == "preventDamage":
        instead_word = f"prevent {instead.get('amount', 0)} damage"
    elif node == "draw":
        instead_word = f"draw {_num(int(instead.get('amount', 1)))}"
    elif node == "gainLife":
        instead_word = f"gain {instead.get('amount', 0)} life"
    else:
        instead_word = f"<unknown instead {node}>"
    return f"if {scope_word} {event_word}, {instead_word} instead."


TRIGGER_PHRASE = {    "entersBattlefield": "when ~ enters the battlefield",
    "dies": "when ~ dies",
    "leavesBattlefield": "when ~ leaves the battlefield",
    "attacks": "whenever ~ attacks",
    "dealsDamage": "whenever ~ deals damage",
    "upkeep": "at the beginning of each upkeep",
    "endStep": "at the beginning of each end step",
    "draw": "whenever you draw a card",
}


def render_ability(ab: dict) -> str:
    kind = ab.get("kind")
    if kind == "activated":
        costs = "+".join(c.get("cost", "?") for c in ab.get("costs", []))
        effs = "; ".join(render_effect(e) for e in ab.get("effects", []))
        return f"{costs}: {effs}."
    if kind == "triggered":
        trig = ab.get("trigger", {})
        head = TRIGGER_PHRASE.get(trig.get("on", ""), trig.get("on", "?"))
        effs = "; ".join(render_effect(e) for e in ab.get("effects", []))
        tail = ""
        if ab.get("delayUntil"):
            tail = " (delayed until end step)"
        cond = ""
        if ab.get("interveningIf"):
            if ab["interveningIf"].get("condition") == "controlsCommander":
                cond = " if you control a commander"
            else:
                cond = f" if you control {ab['interveningIf'].get('permanent', '')}"
        return f"{head}{cond}, {effs}{tail}."
    if kind == "static":
        return (
            f"other creatures you control get "
            f"+{ab.get('power', 0)}/+{ab.get('toughness', 0)}."
        )
    if kind == "ward":
        amt = ab.get("costs", [{}])[0].get("amount", "{?}")
        return f"ward {amt}."
    if kind == "replacement":
        return render_replacement(ab)
    return f"<unknown ability {kind}>"


def render_card_dsl(card: dict) -> str:
    """Render a compiled card DSL dict back to plain English."""
    parts: list[str] = []
    for k in card.get("keywords", []):
        parts.append(k.replace("_", " "))
    for ab in card.get("abilities", []):
        parts.append(render_ability(ab))
    spell = card.get("spell")
    if spell:
        parts.append("; ".join(render_effect(e) for e in spell.get("effects", [])) + ".")
    modes = card.get("modes")
    if modes:
        opts = " / ".join(o.get("label", "") for o in modes.get("options", []))
        parts.append(f"choose {modes.get('choose', 1)}: {opts}")
    return " ".join(parts)


def _canon(s: str) -> str:
    s = s.lower()
    s = re.sub(r"\(.*?\)", "", s)  # ignore reminder text in oracle
    s = re.sub(r"[^a-z0-9{}+/ ]+", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s


def roundtrip_diff(oracle_text: str, card_dsl: dict) -> dict:
    """Compare rendered DSL against oracle text (normalised token overlap).

    Returns {rendered, divergence: bool, detail}. Divergence=True means a
    human should review the card. This is intentionally recall-oriented:
    missing content words in the render flag divergence; extra filler does not.
    """
    rendered = render_card_dsl(card_dsl)
    o = _canon(oracle_text.replace("~", card_dsl.get("name", "~")))
    r = _canon(rendered)
    # Content words that must survive the round trip (deduped).
    keywords = ["draw", "destroy", "counter", "life", "damage", "token",
                "add", "hand", "exile", "gain", "flying", "ward"]
    o_words = set(o.split())
    r_words = set(r.split())
    missing = sorted(w for w in keywords if w in o_words and w not in r_words)
    # Number check: digits in oracle should appear in render.
    o_nums = set(re.findall(r"\d+", o))
    r_nums = set(re.findall(r"\d+", r))
    num_missing = sorted(o_nums - r_nums - {"0"})
    # 'each opponent' / modal markers must survive when present.
    for phrase in ("each opponent", "choose one", "instead", "kicker"):
        if phrase in o and phrase not in r:
            if phrase not in missing:
                missing.append(phrase)
    divergence = bool(missing or num_missing)
    detail = ""
    if divergence:
        detail = f"missing words/phrases: {missing}; missing numbers: {num_missing}"
    return {"rendered": rendered, "divergence": divergence, "detail": detail}
