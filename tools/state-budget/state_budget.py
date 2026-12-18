"""State-file budget check (REVIEWER_START 10.3; Second Opinion rules, adopted 2026-12-17).

    python3 state_budget.py --file HANDOFF.md --archive docs/archive/handoff-archive.md \
        --ids 'O-[0-9]+[a-z]?' [--base <git rev>]

Fails (exit 1) when:
  1. the file's first line has no `<!-- budget total=N preamble=M -->`, a `## ` heading has no
     `<!-- budget N -->`, or the budgets add up to more than the total;
  2. the file, its preamble (before the first `## `) or any `## ` section is over its budget in bytes;
  3. with --base: an open-item ID (--ids regex) that starts a line of the file at <base> starts no line
     of the file now and starts no archive line added since <base> (it vanished instead of being moved;
     an ID that was already in the archive does not count, so deleting its line is caught). An ID counts
     only where it starts a line (after indent, a list mark `-`/`*`/`+`/`1.` and `**`), so a mention of
     it in another item's text does not hide a deleted item (milestone 2 audit, 2026-12-17);
  4. with --base: a line of an --archive file at <base> is missing from it now (archives only grow).
Standard library only; no network. The same file is relayed to the builders (relay/state-budget/).
"""
import argparse, re, subprocess, sys

HEAD = re.compile(r'<!--\s*budget\s+total=(\d+)\s+preamble=(\d+)\s*-->')
SEC = re.compile(r'<!--\s*budget\s+(\d+)\s*-->')


def at(rev, path):
    r = subprocess.run(['git', 'show', f'{rev}:{path}'], capture_output=True)
    return r.stdout.decode('utf-8') if r.returncode == 0 else None


def read(path):
    with open(path, 'rb') as f:
        return f.read().decode('utf-8')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--file', required=True)
    ap.add_argument('--archive', action='append', default=[])
    ap.add_argument('--ids', required=True)
    ap.add_argument('--base')
    a = ap.parse_args()
    errs = []
    text = read(a.file)
    lines = text.splitlines(keepends=True)
    m = HEAD.search(lines[0]) if lines else None
    if not m:
        errs.append(f'{a.file}: line 1 needs <!-- budget total=N preamble=M -->')
        total, pre = len(text.encode()), None
    else:
        total, pre = int(m.group(1)), int(m.group(2))
    size = len(text.encode())
    if size > total:
        errs.append(f'{a.file}: {size} bytes, budget {total}')
    # split into preamble + sections
    parts, name, buf = [], '(preamble)', []
    for ln in lines:
        if ln.startswith('## '):
            parts.append((name, ''.join(buf)))
            name, buf = ln.rstrip('\n'), []
        buf.append(ln)
    parts.append((name, ''.join(buf)))
    budgets = [] if pre is None else [pre]
    for i, (nm, body) in enumerate(parts):
        n = len(body.encode())
        if i == 0:
            b = pre
        else:
            s = SEC.search(nm)
            if not s:
                errs.append(f'{a.file}: heading without <!-- budget N -->: {nm[:60]}')
                continue
            b = int(s.group(1))
            budgets.append(b)
        if b is not None and n > b:
            errs.append(f'{a.file}: section {SEC.sub("", nm).strip()[:50]!r} {n} bytes, budget {b}')
    if pre is not None and sum(budgets) > total:
        errs.append(f'{a.file}: section budgets add up to {sum(budgets)}, more than total {total}')
    if a.base:
        ids = re.compile(r'^[ \t]*(?:(?:[-*+]|\d+\.)[ \t]+)?(?:\*\*)?(' + a.ids + r')(?![0-9A-Za-z])', re.M)
        old = at(a.base, a.file)
        if old is not None:
            added = []
            for p in a.archive:
                before = set((at(a.base, p) or '').splitlines())
                if _exists(p):
                    added += [ln for ln in read(p).splitlines() if ln not in before]
            have = set(ids.findall(text)) | set(ids.findall('\n'.join(added)))
            for i in sorted(set(ids.findall(old)) - have):
                errs.append(f'{a.file}: open item {i} vanished (not in the file, nor in archive lines added since base)')
        for p in a.archive:
            olda = at(a.base, p)
            if olda is None:
                continue
            nowa = set(read(p).splitlines()) if _exists(p) else set()
            for ln in olda.splitlines():
                if ln.strip() and ln not in nowa:
                    errs.append(f'{p}: archive lost a line: {ln[:70]!r}')
    for e in errs:
        print('FAIL', e)
    print(f'RESULT {a.file}: {size}/{total} bytes, {len(errs)} problem(s)')
    return 1 if errs else 0


def _exists(p):
    try:
        open(p, 'rb').close()
        return True
    except OSError:
        return False


if __name__ == '__main__':
    sys.exit(main())
