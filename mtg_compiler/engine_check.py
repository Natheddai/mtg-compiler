"""Engine check: compare compiled cards against capabilities.json.

Anything the engine does not implement marks the card
compiled-but-engine-unsupported with a visible reason — never a silent
no-op, never a crash. Mirrors the headless `check-card` smoke command:
exit 0 pass / 2 unsupported (+reason) / 1 fail.
"""

from __future__ import annotations

import json
from pathlib import Path

from .version import dsl_at_least

EXIT_PASS = 0
EXIT_FAIL = 1
EXIT_UNSUPPORTED = 2


def load_capabilities(path: str | Path) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


# Targets the schema fixes to a single const for their node. These bypass
# target selection entirely (fixed set, no prompting, no offering arms),
# so the manifest's effectTargets list — which gates the target-resolution
# arms — does not enumerate them. The schema const already guarantees the
# pairing (validated before this check runs); node support is checked
# separately. If the manifest ever lists them, the exemption is a no-op.
SCHEMA_CONST_TARGETS = {("destroyAll", "eachCreature")}


def check_card(card: dict, caps: dict, *, dsl: str) -> tuple[str, list[str]]:
    """Return (status, reasons): status in {'pass','unsupported'}.

    `dsl` is the DSL version the card is written in (its file stamp, or the
    loaded schema's version in the pipeline). Rules that depend on the
    card's vocabulary key on this, never on the manifest's `dsl` field.
    Required: there is no safe default.
    """
    reasons: list[str] = []

    impl_nodes = set(caps.get("effectNodes", []))
    keywords_ok = set(caps.get("keywords", []))
    triggers_ok = set(caps.get("triggerEvents", []))
    costs_ok = set(caps.get("costs", []))
    conds_ok = set(caps.get("conditions", []))
    steps_ok = set(caps.get("steps", []))
    durations_ok = set(caps.get("durations", []))
    statics_ok = set(caps.get("staticEffects", []))
    spell_targets_ok = set(caps.get("spellTargets", []))
    # New in the 0.2.2 manifest: explicit support boundaries for effect
    # targets, trigger scopes and static targets. Older manifests predate
    # these keys, so a missing key means "no data — skip the dimension"
    # (never fail open into a false unsupported, never fail closed into a
    # false pass).
    effect_targets_ok = caps.get("effectTargets")
    trigger_scopes_ok = caps.get("triggerScopes")
    static_targets_ok = caps.get("staticTargets")

    def need_node(node: str, where: str) -> None:
        if node not in impl_nodes:
            reasons.append(f"effect node '{node}' not implemented ({where})")

    def need_effect_target(target: str | None, where: str, node: str | None = None) -> None:
        if effect_targets_ok is not None and target not in effect_targets_ok:
            if (node, target) in SCHEMA_CONST_TARGETS:
                return
            reasons.append(f"effect target '{target}' not implemented ({where})")

    # Layout / faces / modes: schema-specified but engine-unsupported.
    if card.get("layout", "normal") != "normal" or card.get("faces") or card.get("modes"):
        reasons.append(
            f"layout '{card.get('layout', 'mdfc')}'/modes not implemented")

    for k in card.get("keywords", []):
        if k not in keywords_ok:
            reasons.append(f"keyword '{k}' not implemented")

    for ab in card.get("abilities", []):
        kind = ab.get("kind")
        if kind == "triggered":
            on = ab.get("trigger", {}).get("on")
            if on not in triggers_ok:
                reasons.append(f"trigger '{on}' not implemented")
            # Phase-2 structural rules (visible in capabilities + examples).
            effs = ab.get("effects", [])
            if len(effs) > 1:
                reasons.append("trigger with >1 effects not implemented (Phase 2: single-effect only)")
            for e in effs:
                need_node(e.get("node", "?"), "trigger effect")
                if e.get("node") in ("draw", "gainLife") and e.get("target") != "you":
                    reasons.append(
                        f"trigger effect '{e['node']}' to '{e.get('target')}' "
                        f"not implemented (Phase 2: draw/gainLife to you only)")
            scope = ab.get("trigger", {}).get("scope", "self")
            if on in ("entersBattlefield", "dies", "leavesBattlefield",
                      "attacks", "dealsDamage") and scope != "self":
                reasons.append(
                    f"trigger '{on}' with scope '{scope}' not implemented "
                    f"(Phase 2: self-scoped events require scope self)")
            if trigger_scopes_ok is not None and scope not in trigger_scopes_ok:
                reasons.append(f"trigger scope '{scope}' not implemented")
            for e in effs:
                need_effect_target(e.get("target"), "trigger effect", e.get("node"))
            if ab.get("interveningIf", {}).get("condition") not in (None, *conds_ok):
                reasons.append(
                    f"condition '{ab.get('interveningIf', {}).get('condition')}' not implemented")
            if ab.get("delayUntil") and ab["delayUntil"] not in steps_ok:
                reasons.append(f"step '{ab['delayUntil']}' not implemented")
        elif kind == "activated":
            effs = ab.get("effects", [])
            costs = ab.get("costs", [])
            is_land_mana = (
                len(costs) == 1 and costs[0].get("cost") == "tap"
                and len(effs) == 1 and effs[0].get("node") == "addMana"
            )
            if not is_land_mana:
                reasons.append("activated ability beyond tap->addMana not implemented (Phase 2)")
            for e in effs:
                need_node(e.get("node", "?"), "activated effect")
                need_effect_target(e.get("target"), "activated effect", e.get("node"))
            for c in costs:
                if c.get("cost") not in costs_ok:
                    reasons.append(f"cost '{c.get('cost')}' not implemented")
        elif kind == "static":
            node = ab.get("static")
            if node == "pump" and node not in statics_ok and "modifyPT" in statics_ok:
                # The loader normalizes the legacy `pump` spelling to
                # `modifyPT` (symmetric-only), so the manifest dropped the
                # `pump` name. Mirror that: symmetric pump passes where
                # modifyPT is implemented; asymmetric pump has no spelling
                # the loader accepts.
                if ab.get("power") != ab.get("toughness"):
                    reasons.append(
                        "static 'pump' with asymmetric +P/+T not implemented "
                        "(loader normalizes pump to modifyPT, symmetric-only)")
                node = "modifyPT"
            if node not in statics_ok:
                reasons.append(f"static '{ab.get('static')}' not implemented")
            if static_targets_ok is not None:
                if ab.get("target") not in static_targets_ok:
                    reasons.append(f"static target '{ab.get('target')}' not implemented")
            elif ab.get("target") != "otherCreaturesYouControl":
                reasons.append(
                    f"static target '{ab.get('target')}' not implemented "
                    f"(Phase 2: otherCreaturesYouControl only)")
            if ab.get("duration") not in durations_ok:
                reasons.append(f"duration '{ab.get('duration')}' not implemented")
        elif kind == "replacement":
            # Replacement hook (replaces/instead). Event and instead-node
            # vocabularies are manifest-driven; scope has no manifest
            # dimension (the schema closes it: you/each/self). Manifests
            # predating the hook lack both keys, and those engines lack the
            # hook, so a missing key means unsupported (never a false pass).
            rep = ab.get("replaces", {})
            instead = ab.get("instead", {})
            replaces_ok = caps.get("replacesEvents")
            instead_ok = caps.get("insteadNodes")
            if replaces_ok is None:
                reasons.append("replacement hook not implemented (no replacesEvents in manifest)")
            elif rep.get("event") not in replaces_ok:
                reasons.append(f"replaces event '{rep.get('event')}' not implemented")
            if instead_ok is None:
                reasons.append("replacement hook not implemented (no insteadNodes in manifest)")
            elif instead.get("node") not in instead_ok:
                reasons.append(f"instead node '{instead.get('node')}' not implemented")
            if ab.get("duration") not in durations_ok:
                reasons.append(f"duration '{ab.get('duration')}' not implemented")
            if "while" in ab and ab["while"].get("condition") not in conds_ok:
                reasons.append(
                    f"condition '{ab['while'].get('condition')}' not implemented")
        elif kind == "ward":
            for c in ab.get("costs", []):
                if c.get("cost") not in costs_ok:
                    reasons.append(f"cost '{c.get('cost')}' not implemented")
            if len(ab.get("costs", [])) != 1:
                reasons.append("ward with !=1 costs not implemented (Phase 2: single mana amount)")

    spell = card.get("spell")
    if spell:
        if spell.get("targets") not in spell_targets_ok:
            reasons.append(f"spell target '{spell.get('targets')}' not implemented")
        if len(spell.get("effects", [])) > 1:
            reasons.append("spell with >1 effects not implemented (Phase 2: single-effect only)")
        for e in spell.get("effects", []):
            need_node(e.get("node", "?"), "spell effect")
            need_effect_target(e.get("target"), "spell effect", e.get("node"))
        # DSL 0.2+ loader rule (handoff rule 3): spell `targets` MUST agree
        # with the effect's target — the loader never scans the effects
        # list to infer targeting, so a mismatch loads as
        # unsupported-with-reason. A target on the spell-target list must be
        # named identically; fixed sets, self and eachCreature take `none`.
        # Keyed on the CARD's DSL version (the vocabulary it is written in),
        # not caps["dsl"]: a manifest that names a later DSL (0.2.16: "0.5")
        # must not switch the rule off for 0.2-stamped cards.
        if dsl_at_least(dsl, "0.2"):
            for e in spell.get("effects", []):
                want = e.get("target") if e.get("target") in spell_targets_ok else "none"
                if spell.get("targets") != want:
                    reasons.append(
                        f"spell targets '{spell.get('targets')}' disagree with "
                        f"effect target '{e.get('target')}' (0.2 loader rule: "
                        f"must agree)")

    if reasons:
        # Dedupe preserving order.
        seen: set[str] = set()
        uniq = []
        for r in reasons:
            if r not in seen:
                seen.add(r)
                uniq.append(r)
        return "unsupported", uniq
    return "pass", []


def check_card_file(card_file: dict, caps: dict) -> tuple[int, list[str]]:
    """Mimic `check-card` exit codes for a single-card file."""
    cards = card_file.get("cards", [card_file] if "id" in card_file else [])
    if not cards:
        return EXIT_FAIL, ["no cards in file"]
    status, reasons = check_card(
        cards[0], caps, dsl=card_file.get("schemaVersion", "0.1"))
    if status == "pass":
        return EXIT_PASS, []
    return EXIT_UNSUPPORTED, reasons
