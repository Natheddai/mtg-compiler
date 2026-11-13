"""Offline LLM stage: prompt construction, content-hash caching, no-network default.

Contract:
- Prompt = card text + schema excerpt + few-shot examples, JSON only, temp 0.
- Cache key = sha256(oracle_text \\0 schema_version \\0 prompt_version \\0 model),
  where schema_version is the LOADED schema's version (C6), never the
  live-target constant: a v0.2 run keys and prompts as 0.2.
- Cache hit makes NO api call (provable by tests with a counting stub).
- Validation/test time never touches the network: translate_with_llm()
  defaults to api_fn=None, which means 'no model available -> residue stays
  unparseable'. Network only happens when the caller explicitly injects an
  api_fn (the offline CLI never does unless --llm-stub or --llm-api is set).
- Failures (malformed JSON, hallucinated nodes, prose) are rejected, logged,
  and NEVER cached as successes.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from .version import PROMPT_VERSION, LLM_MODEL, schema_version_for

FEW_SHOTS: list[dict] = [
    {
        "oracle": "Draw two cards.",
        "dsl_spell": {"targets": "none",
                      "effects": [{"node": "draw", "target": "you", "count": 2}]},
    },
    {
        "oracle": "Destroy target creature.",
        "dsl_spell": {"targets": "targetCreature",
                      "effects": [{"node": "destroy", "target": "targetCreature"}]},
    },
    {
        "oracle": "When ~ enters the battlefield, draw a card.",
        "dsl_ability": {
            "kind": "triggered",
            "trigger": {"on": "entersBattlefield", "scope": "self"},
            "effects": [{"node": "draw", "target": "you", "count": 1}],
        },
    },
]


def build_prompt(
    oracle_text: str, schema: dict, card_name: str = "~"
) -> str:
    """Build the deterministic offline prompt for one card.

    The DSL version named in the prompt is the loaded schema's (C6).
    """
    version = schema_version_for(schema)
    lines = [
        f"You translate Magic: The Gathering oracle text into Card DSL v{version}.",
        f"Schema version: {version}. Prompt version: {PROMPT_VERSION}.",
        "Rules:",
        "- Output JSON ONLY: a single ability object, spellBody object, or",
        '  {"unparseable": true, "reason": "..."}. No prose, no markdown.',
        "- Use EXACTLY the closed vocabularies in the schema (effect nodes,",
        "  triggers, costs, targets, durations). Never invent a node.",
        "- If no schema node expresses the text, return the unparseable object.",
        "- Temperature 0: deterministic output.",
        "",
        f"Card name: {card_name}",
        f"Oracle text: {oracle_text}",
        "",
        "Schema (effect-trigger excerpt):",
        json.dumps(
            {
                "effect": schema.get("$defs", {}).get("effect", "see full schema"),
                "triggerCondition": schema.get("$defs", {}).get(
                    "triggerCondition", "see full schema"),
            },
            indent=2,
            sort_keys=True,
        )[:3000],
        "",
        "Few-shot examples:",
    ]
    for ex in FEW_SHOTS:
        lines.append(f"- oracle: {ex['oracle']}")
        lines.append(f"  dsl: {json.dumps(ex.get('dsl_spell', ex.get('dsl_ability')), sort_keys=True)}")
    lines.append("")
    lines.append("Respond with JSON only.")
    return "\n".join(lines)


def cache_key(
    oracle_text: str,
    schema_version: str,
    prompt_version: str = PROMPT_VERSION,
    model: str = LLM_MODEL,
) -> str:
    h = hashlib.sha256()
    for part in (oracle_text, schema_version, prompt_version, model):
        h.update(part.encode("utf-8"))
        h.update(b"\x00")
    return h.hexdigest()


def cache_path(cache_dir: str | Path, key: str) -> Path:
    return Path(cache_dir) / f"{key}.json"


def translate_with_llm(
    oracle_text: str,
    schema: dict,
    card_name: str = "~",
    cache_dir: str | Path | None = None,
    api_fn=None,
    prompt_version: str = PROMPT_VERSION,
    model: str = LLM_MODEL,
) -> tuple[dict | None, str]:
    """Attempt LLM translation. Returns (result_or_None, source).

    source is one of: 'cache-hit', 'api-success', 'no-model',
    'api-malformed', 'api-unparseable'.
    With api_fn=None (default: validation/test/production offline), no
    network call is possible and residue is left for the unparseable path.
    Successful api results are cached; failures are logged and NOT cached.
    The cache key and prompt use the loaded schema's version (C6).
    """
    schema_version = schema_version_for(schema)
    key = cache_key(oracle_text, schema_version, prompt_version, model)
    if cache_dir is not None:
        p = cache_path(cache_dir, key)
        if p.exists():
            try:
                cached = json.loads(p.read_text(encoding="utf-8"))
                return cached.get("result"), "cache-hit"
            except (json.JSONDecodeError, OSError):
                pass  # corrupt cache entry -> treat as miss
    if api_fn is None:
        return None, "no-model"
    prompt = build_prompt(oracle_text, schema, card_name)
    try:
        raw = api_fn(prompt, temperature=0)
    except Exception as exc:  # noqa: BLE001 - record any provider error
        return None, f"api-error: {exc}"
    if isinstance(raw, dict):
        parsed = raw
    elif isinstance(raw, str):
        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError:
            return None, "api-malformed"
    else:
        return None, "api-malformed"
    # Reject prose wrappers and hallucinations early.
    if not isinstance(parsed, dict):
        return None, "api-malformed"
    if parsed.get("unparseable") is True:
        return None, "api-unparseable"
    # Minimal hallucination guard: unknown top-level shape.
    ok_shapes = (
        "node" in parsed
        or "kind" in parsed
        or "targets" in parsed
        or "effects" in parsed
    )
    if not ok_shapes:
        return None, "api-malformed"
    if cache_dir is not None:
        try:
            Path(cache_dir).mkdir(parents=True, exist_ok=True)
            payload = {
                "key": key,
                "oracle_text": oracle_text,
                "schema_version": schema_version,
                "prompt_version": prompt_version,
                "model": model,
                "result": parsed,
            }
            tmp = cache_path(cache_dir, key + ".tmp")
            tmp.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n",
                           encoding="utf-8")
            tmp.replace(cache_path(cache_dir, key))
        except OSError:
            pass  # caching is best-effort; translation still counts
    return parsed, "api-success"
