"""Commander decklist parser (Moxfield text export).

One card per line:

    <qty>[x] <name> (<set>) <collector> [*F*|*E*] [[<categories>]]
    <qty>[x] <name> [[<categories>]]

e.g. ``1x Klauth, Unrivaled Ancient (afc) 50 *F* [Ramp]`` or ``1x Rule of Law [Stax]``
(a card added by hand, with no printing chosen).

Rules (C4: never guess, never skip):
- Blank lines are ignored, and so are the two section headers of an Archidekt
  text export, exactly ``Commander`` and ``Mainboard`` (alone on a line; they
  carry no card and the commander is still only the ``[Commander]`` tag).
  Any other line that does not match is a hard DeckError naming file:line.
- Names are kept exactly, NFC-normalized; never case-folded or ASCII-folded.
  ``A // B`` names are kept whole.
- Set code, collector number (any token, e.g. ``MM2-8``) and finish are
  provenance only; card data is looked up by name. A line may leave out the
  printing (set, number and finish together); its ``set_code`` and
  ``collector`` are then None. The name is still matched exactly against the
  oracle data, so a misspelt name fails there, never silently.
- Categories are the user's own tags, kept verbatim as metadata. They never
  affect card meaning. The single exception is the commander marker: a line
  whose category text is exactly ``Commander`` or ``Commander{...}``.
  Exactly one commander per deck; the commander is never inferred from
  position.
- A card on two lines, a quantity of 0, an empty deck, or a file that is not
  valid UTF-8 is a hard DeckError.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path

LINE_RE = re.compile(
    r"^(?P<qty>\d+)x? (?P<name>[^\[\]]+?)"
    r"(?: \((?P<set>[a-z0-9]+)\) (?P<num>\S+)(?: \*(?P<finish>[FE])\*)?)?"
    r"(?: \[(?P<cats>[^\]]*)\])?$"
)
SECTION_HEADERS = frozenset({"Commander", "Mainboard"})
COMMANDER_RE = re.compile(r"^Commander(?:\{[^}]*\})?$")


class DeckError(ValueError):
    """A decklist that cannot be parsed exactly. Never skipped."""


@dataclass(frozen=True)
class DeckLine:
    lineno: int
    qty: int
    name: str            # NFC-normalized, otherwise exactly as written
    set_code: str | None   # None when the line names no printing
    collector: str | None
    finish: str | None   # "F" (foil), "E" (etched) or None
    categories: str | None  # raw text inside [...], or None

    @property
    def is_commander(self) -> bool:
        return self.categories is not None and bool(COMMANDER_RE.match(self.categories))


@dataclass(frozen=True)
class Deck:
    slug: str
    source: str
    lines: tuple[DeckLine, ...]

    @property
    def commander(self) -> DeckLine:
        return next(line for line in self.lines if line.is_commander)

    @property
    def total(self) -> int:
        return sum(line.qty for line in self.lines)

    @property
    def names(self) -> list[str]:
        return [line.name for line in self.lines]


def parse_deck_text(text: str, source: str, slug: str) -> Deck:
    lines: list[DeckLine] = []
    seen: dict[str, int] = {}
    for lineno, raw in enumerate(text.splitlines(), start=1):
        stripped = raw.rstrip(" \t")
        if not stripped.strip() or stripped in SECTION_HEADERS:
            continue
        m = LINE_RE.match(stripped)
        if not m:
            raise DeckError(f"{source}:{lineno}: not a deck line: {raw!r}")
        qty = int(m.group("qty"))
        if qty < 1:
            raise DeckError(f"{source}:{lineno}: quantity must be at least 1: {raw!r}")
        name = unicodedata.normalize("NFC", m.group("name"))
        if name in seen:
            raise DeckError(f"{source}:{lineno}: {name!r} already listed on line {seen[name]}")
        seen[name] = lineno
        lines.append(DeckLine(lineno=lineno, qty=qty, name=name,
                              set_code=m.group("set"), collector=m.group("num"),
                              finish=m.group("finish"), categories=m.group("cats")))
    if not lines:
        raise DeckError(f"{source}: no cards")
    commanders = [line for line in lines if line.is_commander]
    if len(commanders) != 1:
        found = ", ".join(f"{c.name!r} (line {c.lineno})" for c in commanders) or "none"
        raise DeckError(f"{source}: expected exactly one [Commander] line, found "
                        f"{len(commanders)}: {found}")
    return Deck(slug=slug, source=source, lines=tuple(lines))


def load_deck(path: str | Path) -> Deck:
    p = Path(path)
    try:
        text = p.read_bytes().decode("utf-8")  # strict: no replacement chars
    except UnicodeDecodeError as e:
        raise DeckError(f"{p}: not valid UTF-8: {e}") from e
    return parse_deck_text(text, source=str(p), slug=p.stem)


def load_decks(decks_dir: str | Path) -> list[Deck]:
    """Every *.txt in the directory, sorted by slug. An empty dir is an error."""
    paths = sorted(Path(decks_dir).glob("*.txt"))
    if not paths:
        raise DeckError(f"{decks_dir}: no *.txt decklists")
    return [load_deck(p) for p in paths]
