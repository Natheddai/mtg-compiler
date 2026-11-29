"""Which Scryfall fields the compiler keeps from fetched oracle data.

Offline and dependency-free. tools/fetch_oracle.py imports this to trim
what it writes to data/oracle/; tests import it to prove the trim loses
nothing the pipeline reads. (Tests never import the fetch script: C1.)

The list is what the pipeline reads (normalize.py, pipeline.py,
keywords.py, patterns.py and tools/deck_report.py). Prices, image links and other per-day churn are
dropped. Face-level power/toughness/loyalty are kept as well: the same
fields the pipeline already reads at card level, for double-faced cards.
cmc, edhrec_rank, game_changer and legalities are Commander-bracket inputs:
kept in the fetched data, never written into the DSL.
"""

from __future__ import annotations

CARD_FIELDS: tuple[str, ...] = (
    "card_faces", "cmc", "color_identity", "color_indicator", "edhrec_rank", "game_changer", "games", "id", "keywords", "layout",
    "legalities", "loyalty", "mana_cost", "name", "object", "oracle_id", "oracle_text",
    "power", "set", "set_type", "toughness", "type_line",
)
FACE_FIELDS: tuple[str, ...] = (
    "loyalty", "mana_cost", "name", "oracle_text", "power", "toughness",
    "type_line",
)


def trim_card(card: dict) -> dict:
    """Keep only CARD_FIELDS (and FACE_FIELDS inside card_faces).

    Absent fields stay absent: nothing is invented or defaulted.
    """
    out = {k: card[k] for k in CARD_FIELDS if k in card}
    if isinstance(out.get("card_faces"), list):
        out["card_faces"] = [
            {k: f[k] for k in FACE_FIELDS if k in f} if isinstance(f, dict) else f
            for f in out["card_faces"]
        ]
    return out
