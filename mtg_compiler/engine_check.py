"""Engine check: compare compiled cards against capabilities.json.

Anything the engine does not implement marks the card
compiled-but-engine-unsupported with a visible reason — never a silent
no-op, never a crash. Mirrors the headless `check-card` smoke command:
exit 0 pass / 2 unsupported (+reason) / 1 fail.

Engine support is read only from the manifest (C3). Keys added in engine
0.2.18 (layouts, dslAccepted, insteadPairings, insteadTargets,
copyNewTargets) and damageScopes are read here. Older manifests lack some
of them; a missing key never produces a false pass:
- a key that only narrows existing vocabulary (dslAccepted, the
  insteadPairings pair check, insteadTargets) is skipped when absent, like
  effectTargets;
- when a key that governs a feature is absent, any non-default use of that
  feature is unsupported ("not declared"): a layout other than the DSL
  default (absent = normal), any instead `mode`, `newTargets` other than
  the default `same`, `damageScope` other than the default `all`.

Engine 0.2.19 added the limit keys that replace the hand-copied Phase-2
rules: cardTypes/supertypes, spellTriples, effectsPerAbility,
activatedShapes, ward, unsupportedCardKeys, selfScopedTriggerEvents. They
are read here and nothing else decides those limits. A manifest without a
key skips that dimension (no data, so no verdict; never a literal copied
from a README). effectTargets is deprecated: it is read only by a manifest
that has no spellTriples (frozen old-manifest tests).

Engine 0.3.0 added `triggerShapes` (trigger effect node -> allowed
targets), which replaced the trigger-target rule once hand-copied from
COMPILER_README "Triggers". Still hand-coded, with no manifest key to read:
the symmetric-pump spelling bridge.
"""

from __future__ import annotations

import json
from pathlib import Path

from .version import dsl_at_least, dsl_tuple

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


def _hashable_target(target):
    """Since 0.12 (D1, addManaIdentity; D2, createToken predefined) a target can be a
    v06-selector object ({"controller": ..., "of": ...}) instead of one of the legacy bare-string
    names every exact-shape table here (activatedShapes, spellTriples) still enumerates as plain
    strings. Those tables have no entry shaped like the object (by design -- see missing-nodes.md),
    so the comparison must still come out "not implemented", not crash building the hashable
    tuple/set. A dict is canonicalised to a sorted items tuple; it can never equal a legacy string,
    so the comparison result is unchanged, only the crash is removed."""
    if isinstance(target, dict):
        return tuple(sorted(target.items()))
    return target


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
    # 0.2.19 limit keys (None = manifest predates the key: skip).
    spell_triples = caps.get("spellTriples")
    triples_ok = (None if spell_triples is None else
                  {(t["node"], t["target"], t["targets"]) for t in spell_triples})
    card_types_ok = caps.get("cardTypes")
    supertypes_ok = caps.get("supertypes")
    per_ability = caps.get("effectsPerAbility")
    act_shapes = caps.get("activatedShapes")
    # R-5 (ruling 2026-11-27, O-6): activatedShapes/spellTriples are pre-0.6 loader tables
    # (COMPILER_README 0.3.1 B1: activatedShapes covers only plain addMana). A file stamped 0.6 or
    # later is judged by the v06.* checks (ManifestOracle) and the real engine checker instead;
    # consulting these two narrow exact-match tables for it (below) would report a false
    # "unsupported" for a v0.6+ shape they were never meant to cover (addManaIdentity, createToken
    # predefined, ...). This flag gates only those two specific checks, not `spell_triples`/
    # `act_shapes` themselves -- `need_effect_target`'s separate deprecated-key fallback still reads
    # `spell_triples is None` to decide whether to consult `effectTargets`, and changing that value
    # here would wrongly re-enable a pre-0.2.19 path this manifest has long since outgrown.
    try:
        is_v06_plus = dsl_at_least(dsl, "0.6")
    except ValueError:
        # A malformed stamp is reported below (the dslAccepted check); treat it as pre-0.6 here so
        # this new gate never masks that report by raising first.
        is_v06_plus = False
    ward_caps = caps.get("ward")
    bad_card_keys = caps.get("unsupportedCardKeys")
    self_scoped = caps.get("selfScopedTriggerEvents")

    def too_many_effects(kind: str, n: int, where: str) -> None:
        limit = (per_ability or {}).get(kind)
        if limit is not None and n > limit:
            reasons.append(f"{where} with {n} effects not implemented "
                           f"(effectsPerAbility.{kind} = {limit})")
    trigger_scopes_ok = caps.get("triggerScopes")
    trigger_shapes = caps.get("triggerShapes")
    static_targets_ok = caps.get("staticTargets")

    def need_node(node: str, where: str) -> None:
        if node not in impl_nodes:
            reasons.append(f"effect node '{node}' not implemented ({where})")

    def need_effect_target(target: str | None, where: str, node: str | None = None) -> None:
        # Deprecated key (0.2.19): read only when spellTriples is absent.
        if spell_triples is None and effect_targets_ok is not None \
                and target not in effect_targets_ok:
            if (node, target) in SCHEMA_CONST_TARGETS:
                return
            reasons.append(f"effect target '{target}' not implemented ({where})")

    copy_new_targets_ok = caps.get("copyNewTargets")

    def need_new_targets(e: dict, where: str) -> None:
        # copySpell `newTargets` (absent = "same").
        if "newTargets" not in e:
            return
        value = e["newTargets"]
        if copy_new_targets_ok is None:
            if value != "same":
                reasons.append(f"newTargets '{value}' not declared "
                               f"(manifest has no copyNewTargets) ({where})")
        elif value not in copy_new_targets_ok:
            reasons.append(f"newTargets '{value}' not implemented ({where})")

    # DSL version: the card's MAJOR.MINOR must be one the loader accepts.
    accepted = caps.get("dslAccepted")
    if accepted is not None:
        try:
            major_minor = "%d.%d" % dsl_tuple(dsl)
        except ValueError:
            major_minor = None
        if major_minor not in accepted:
            reasons.append(f"DSL version '{dsl}' not accepted by engine "
                           f"(dslAccepted: {', '.join(accepted)})")

    # Layout: from the manifest's layouts table (absent layout = normal).
    layout = card.get("layout", "normal")
    layouts_ok = caps.get("layouts")
    if layouts_ok is None:
        if layout != "normal":
            reasons.append(f"layout '{layout}' not declared (manifest has no layouts key)")
    elif layout not in layouts_ok:
        if layout in caps.get("layoutsDefinedNotImplemented", []):
            reasons.append(f"layout '{layout}' defined but not implemented")
        else:
            reasons.append(f"layout '{layout}' unknown to engine")
    # Card types / supertypes: cardTypes lists the single types that load;
    # any multi-type set is unsupported. supertypes must be a subset.
    types = card.get("types", [])
    if card_types_ok is not None:
        if len(types) != 1 or types[0] not in card_types_ok:
            reasons.append(f"card type set {sorted(types)} not implemented "
                           f"(cardTypes: {', '.join(card_types_ok)}; single type only)")
    if supertypes_ok is not None:
        for st in card.get("supertypes", []):
            if st not in supertypes_ok:
                reasons.append(f"supertype '{st}' not implemented")
    # Top-level keys that make a card unsupported (unsupportedCardKeys).
    # The schema ties `faces` to the multi-face layouts ("anything but
    # normal requires faces"), which the layouts table above decides, so
    # `faces` is its own reason only on the default single-face layout.
    for key in bad_card_keys or []:
        if card.get(key) and not (key == "faces" and layout != "normal"):
            reasons.append(f"{key} not implemented (unsupportedCardKeys)")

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
            too_many_effects("trigger", len(effs), "trigger")
            for e in effs:
                need_node(e.get("node", "?"), "trigger effect")
                # Manifest `triggerShapes` (engine 0.3.0+): node -> allowed targets.
                # It replaces the rule hand-copied from COMPILER_README "Triggers".
                # A manifest without the key skips this dimension; a node it does
                # not list gets no verdict here (node support is need_node's).
                node_, tgt_ = e.get("node"), e.get("target")
                if trigger_shapes is not None and node_ in trigger_shapes \
                        and tgt_ not in trigger_shapes[node_]:
                    reasons.append(
                        f"trigger effect '{node_}' to '{tgt_}' not implemented "
                        f"(manifest triggerShapes: {node_} -> {sorted(trigger_shapes[node_])})")
            scope = ab.get("trigger", {}).get("scope", "self")
            if self_scoped is not None and on in self_scoped and scope != "self":
                reasons.append(
                    f"trigger '{on}' with scope '{scope}' not implemented "
                    f"(selfScopedTriggerEvents require scope self)")
            if trigger_scopes_ok is not None and scope not in trigger_scopes_ok:
                reasons.append(f"trigger scope '{scope}' not implemented")
            for e in effs:
                need_effect_target(e.get("target"), "trigger effect", e.get("node"))
                need_new_targets(e, "trigger effect")
            if ab.get("interveningIf", {}).get("condition") not in (None, *conds_ok):
                reasons.append(
                    f"condition '{ab.get('interveningIf', {}).get('condition')}' not implemented")
            if ab.get("delayUntil") and ab["delayUntil"] not in steps_ok:
                reasons.append(f"step '{ab['delayUntil']}' not implemented")
        elif kind == "activated":
            effs = ab.get("effects", [])
            costs = ab.get("costs", [])
            too_many_effects("activated", len(effs), "activated ability")
            if act_shapes is not None and not is_v06_plus:
                # A shape is one cost + one effect (node, target); the
                # ability's cost kinds must be exactly that one cost.
                have = {(tuple(c.get("cost") for c in costs), e.get("node"), _hashable_target(e.get("target")))
                        for e in effs}
                ok = {((s["cost"],), s["node"], s["target"]) for s in act_shapes}
                if not effs or not have <= ok:
                    reasons.append(
                        "activated ability shape not implemented (activatedShapes: "
                        + ", ".join(f"{s['cost']}->{s['node']}->{s['target']}" for s in act_shapes)
                        + ")")
            for e in effs:
                need_node(e.get("node", "?"), "activated effect")
                need_effect_target(e.get("target"), "activated effect", e.get("node"))
                need_new_targets(e, "activated effect")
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
            node, event, mode = instead.get("node"), rep.get("event"), instead.get("mode")
            # (node, event) pairing and per-pair modes, from insteadPairings.
            # Only checked once node and event are each implemented, so a
            # card is not reported twice for the same gap.
            pairings = caps.get("insteadPairings")
            if pairings is None:
                if mode is not None:
                    reasons.append(f"instead mode '{mode}' not declared "
                                   f"(manifest has no insteadPairings)")
            elif (instead_ok is not None and node in instead_ok
                  and replaces_ok is not None and event in replaces_ok):
                if event not in pairings.get(node, {}):
                    reasons.append(f"instead '{node}' on '{event}' not implemented "
                                   f"(no insteadPairings entry)")
                elif mode is not None and mode not in pairings[node][event]:
                    reasons.append(f"instead mode '{mode}' for '{node}' on '{event}' "
                                   f"not implemented")
            # Fixed instead targets, from insteadTargets.
            targets_ok = caps.get("insteadTargets")
            if targets_ok is not None and "target" in instead \
                    and instead["target"] not in targets_ok:
                reasons.append(f"instead target '{instead['target']}' not implemented")
            # damageScope (absent = "all"), from damageScopes.
            if "damageScope" in rep:
                scopes_ok = caps.get("damageScopes")
                if scopes_ok is None:
                    if rep["damageScope"] != "all":
                        reasons.append(f"damageScope '{rep['damageScope']}' not declared "
                                       f"(manifest has no damageScopes)")
                elif rep["damageScope"] not in scopes_ok:
                    reasons.append(f"damageScope '{rep['damageScope']}' not implemented")
            if ab.get("duration") not in durations_ok:
                reasons.append(f"duration '{ab.get('duration')}' not implemented")
            if "while" in ab and ab["while"].get("condition") not in conds_ok:
                reasons.append(
                    f"condition '{ab['while'].get('condition')}' not implemented")
        elif kind == "ward":
            for c in ab.get("costs", []):
                if c.get("cost") not in costs_ok:
                    reasons.append(f"cost '{c.get('cost')}' not implemented")
                if ward_caps is not None and c.get("cost") not in ward_caps.get("costKinds", []):
                    reasons.append(f"ward cost '{c.get('cost')}' not implemented "
                                   f"(ward.costKinds: {', '.join(ward_caps.get('costKinds', []))})")
    if ward_caps is not None and "maxPerCard" in ward_caps:
        n_ward = sum(1 for ab in card.get("abilities", []) if ab.get("kind") == "ward")
        if n_ward > ward_caps["maxPerCard"]:
            reasons.append(f"{n_ward} ward abilities not implemented "
                           f"(ward.maxPerCard = {ward_caps['maxPerCard']})")

    spell = card.get("spell")
    if spell:
        effs = spell.get("effects", [])
        too_many_effects("spell", len(effs), "spell")
        for e in effs:
            need_node(e.get("node", "?"), "spell effect")
            need_effect_target(e.get("target"), "spell effect", e.get("node"))
            need_new_targets(e, "spell effect")
        if triples_ok is not None and not is_v06_plus:
            # spellTriples is authoritative: a (node, target, targets)
            # shape outside the list is unsupported even if each word is
            # individually known. An unimplemented node is reported by
            # need_node above, not twice.
            for e in effs:
                tgt = e.get("target")
                triple = (e.get("node"), _hashable_target(tgt), spell.get("targets", "none"))
                if e.get("node") in impl_nodes and triple not in triples_ok:
                    reasons.append(
                        f"spell shape (node={triple[0]}, target={tgt!r}, "
                        f"targets={triple[2]}) not in spellTriples")
        elif triples_ok is None:
            # Manifest predates spellTriples: independent node/target lists. (This legacy fallback
            # assumes bare-string targets throughout, same as spellTriples above -- it is reached
            # only for a pre-0.2.19 manifest judging a pre-0.6 file, never for this slice's
            # v06-selector-object targets, so it is deliberately left as-is rather than widened.)
            if spell.get("targets") not in spell_targets_ok:
                reasons.append(f"spell target '{spell.get('targets')}' not implemented")
            # DSL 0.2+ loader rule (handoff rule 3): spell `targets` must
            # agree with the effect's target.
            if dsl_at_least(dsl, "0.2"):
                for e in effs:
                    want = e.get("target") if e.get("target") in spell_targets_ok else "none"
                    if spell.get("targets") != want:
                        reasons.append(
                            f"spell targets '{spell.get('targets')}' disagree with "
                            f"effect target '{e.get('target')}' (0.2 loader rule: "
                            f"must agree)")
        # else: triples_ok is not None but is_v06_plus -- a 0.6+ file with a manifest that does
        # have spellTriples; R-5 says don't consult this pre-0.6 table for it (O-6), and it does
        # not predate spellTriples either, so neither branch above applies.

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
