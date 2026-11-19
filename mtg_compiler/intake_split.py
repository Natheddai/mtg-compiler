"""intake-split: one pasted model-output text -> one file per `FILE: <name>.json` block.

No repair (ruling 2026-11-19). A header is exactly `FILE: <name>.json` on its own line,
outside any code fence. Per block the body is the first ``` fenced section (or, with no
fence, the whole block, verbatim); chatter after the closing fence is dropped. A block
with no header (non-blank text before the first header), a bad file name, or a duplicate
card key (the file stem) rejects the whole run with the block number. A malformed body
is written as-is, so the intake fails it as an `input` failure."""

from __future__ import annotations

import re

_HEADER = re.compile(r"FILE: (\S.*)")
_NAME = re.compile(r"[a-z0-9][a-z0-9._-]*\.json")


class SplitError(ValueError):
    def __init__(self, errors: list[str]):
        super().__init__("; ".join(errors))
        self.errors = errors


def _body(lines: list[str]) -> str:
    if not any(l.strip() for l in lines):
        return ""
    first = next(i for i, l in enumerate(lines) if l.strip())
    if lines[first].startswith("```"):
        out = []
        for l in lines[first + 1:]:
            if l.rstrip() == "```":
                break
            out.append(l)
        return "\n".join(out) + "\n" if out else ""
    return "\n".join(lines[first:]).rstrip() + "\n"


def split_blocks(text: str) -> list[tuple[str, str]]:
    """-> [(file name, file content)]; raises SplitError listing every problem."""
    pre: list[str] = []
    blocks: list[tuple[str, list[str]]] = []
    fenced = False
    for line in text.splitlines():
        if not fenced:
            m = _HEADER.fullmatch(line.rstrip())
            if m:
                blocks.append((m.group(1), []))
                continue
        if line.lstrip().startswith("```"):
            fenced = not fenced if blocks else fenced
        (blocks[-1][1] if blocks else pre).append(line)
    errors, out, seen = [], [], set()
    n = 0
    if any(l.strip() for l in pre):
        n += 1
        errors.append(f"block {n}: no FILE header")
    for name, lines in blocks:
        n += 1
        if not _NAME.fullmatch(name):
            errors.append(f"block {n}: bad file name {name!r}")
            continue
        key = name[:-len(".json")]
        if key in seen:
            errors.append(f"block {n}: duplicate card key {key!r}")
            continue
        seen.add(key)
        out.append((name, _body(lines)))
    if errors:
        raise SplitError(errors)
    return out
