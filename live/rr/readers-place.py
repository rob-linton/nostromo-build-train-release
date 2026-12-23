#!/usr/bin/env python3
"""rr/readers-place.py: auto-one's reader steps (step (g), signer READERS-OWN-T), derived from the repository's
scripts/check-tests-lane-readers.tsv and the ONE light list /var/tmp/lane-nine/readers-light.tsv (L9, observer YES 17:12 AEDT
22 Dec 2026 via XO; replaces the six-binary ARGS table).

Input (environment): G (git dir), H (head sha), MB (merge-base sha), FLR (changed paths, one per line, --no-renames),
HAVE (labels already launched at this head), LIGHT (optional: the light-list path).
Output: one line per step, "T:<label>|( @TL@ cargo test --locked --no-fail-fast -p <crate> [--features a,b] --test <bin>
-- --test-threads=1 )". A row whose binary cannot be placed (it does not exist at the head, or its #![cfg] is not a feature
form) gets a step that prints READER-ERROR and exits 1: the row shows it, the signer refuses, the PR's other steps still run.
An unreadable light list, table or changed-path list prints one AUTOONE-ERROR line (auto-one then places nothing).

Pure parts (load_light, glob_match, features, place) are imported by test-readers-light.sh. The glob rule and the light
membership are the signer's own (readers_glob_match, readers_light_load / readers_light_in); the test checks both agree.
"""
import os
import re
import subprocess
import sys

LIGHT_DEFAULT = '/var/tmp/lane-nine/readers-light.tsv'
TSV = 'scripts/check-tests-lane-readers.tsv'


def load_light(text, name='readers-light.tsv'):
    """(None, heavy, excluded) or (reason, None, None). Same rule as the signer's readers_light_load."""
    heavy, excl = set(), {}
    for n, ln in enumerate(text.splitlines(), 1):
        if not ln.strip() or ln.startswith('#'):
            continue
        c = ln.split('\t')
        if c[0] == 'heavy' and len(c) == 2 and c[1].strip():
            heavy.add(c[1].strip())
        elif c[0] == 'exclude' and len(c) == 4 and all(x.strip() for x in c[1:]):
            excl[(c[1].strip(), c[2].strip())] = c[3].strip()
        else:
            return f'{name}:{n} is not heavy<TAB>crate or exclude<TAB>crate<TAB>binary<TAB>why', None, None
    if not heavy:
        return f'{name} names no heavy crate', None, None
    return None, frozenset(heavy), excl


def light_in(crate, binary, heavy, excl):
    return binary != '*' and crate not in heavy and (crate, binary) not in excl


def _match_one(p, path):
    import fnmatch
    if p.endswith('/**'):
        b = p[:-3]
        return path == b or path.startswith(b + '/')
    return fnmatch.fnmatchcase(path, p)


def glob_match(pattern, path):
    """The signer's readers_glob_match: a comma list; a matching '!' pattern takes the path out."""
    pats = pattern.split(',')
    if any(_match_one(p[1:], path) for p in pats if p.startswith('!')):
        return False
    return any(_match_one(p, path) for p in pats if not p.startswith('!'))


def table_rows(text):
    """[(glob, crate, binary)] or raises ValueError, as the signer's readers_table_rows."""
    rows = []
    for n, ln in enumerate(text.splitlines(), 1):
        if not ln.strip() or ln.startswith('#'):
            continue
        c = ln.split('\t')
        if len(c) < 3 or not all(c[:3]):
            raise ValueError(f'{TSV}:{n} is not <glob>TAB<crate>TAB<binary|*>')
        rows.append((c[0].strip(), c[1].strip(), c[2].strip()))
    if not rows:
        raise ValueError(f'{TSV} has no rows')
    return rows


_CFG_LINE = re.compile(r'^\s*#!\[cfg\((.*)\)\]\s*$', re.M)
_CFG_ANY = re.compile(r'^\s*#!\[cfg\(', re.M)
_LINUX_TRUE = {'unix', 'target_os = "linux"', 'not(windows)', 'target_family = "unix"'}


def features(src):
    """(sorted features, None) or (None, reason) from the test file's inner #![cfg(...)] lines. Accepted: feature = "x",
    all(...) of those, and a predicate true on every Linux build host. Anything else (any, not(feature), a cfg over
    several lines) is a reason: never a featureless run of a gated file (it compiles to 0 tests)."""
    found = _CFG_LINE.findall(src)
    if len(found) != len(_CFG_ANY.findall(src)):
        return None, 'a #![cfg(...)] over more than one line'
    feats = []
    for body in found:
        body = body.strip()
        m = re.fullmatch(r'all\((.*)\)', body, re.S)
        parts = [x.strip() for x in m.group(1).split(',') if x.strip()] if m else [body]
        for p in parts:
            fm = re.fullmatch(r'feature\s*=\s*"([A-Za-z0-9_-]+)"', p)
            if fm:
                feats.append(fm.group(1))
            elif p not in _LINUX_TRUE:
                return None, f'#![cfg({body})] is not feature = "x", all(feature...) or a Linux predicate'
    return sorted(set(feats)), None


def test_source(show, crate, binary):
    """(path, source, required_features) of crate's test binary at the head, or (None, None, []) when it does not exist.
    show(path) -> text or None. A [[test]] block naming the binary gives its path and required-features."""
    base = f'backend/crates/{crate}'
    toml = show(f'{base}/Cargo.toml')
    if toml is None:
        return None, None, []
    path, rf = None, []
    for blk in re.split(r'^\[\[test\]\]\s*$', toml, flags=re.M)[1:]:
        blk = re.split(r'^\[', blk, maxsplit=1, flags=re.M)[0]
        m = re.search(r'^name\s*=\s*"([^"]+)"', blk, re.M)
        if not m or m.group(1) != binary:
            continue
        mp = re.search(r'^path\s*=\s*"([^"]+)"', blk, re.M)
        if mp:
            path = f'{base}/{mp.group(1)}'
        mr = re.search(r'^required-features\s*=\s*\[([^\]]*)\]', blk, re.M)
        if mr:
            rf = re.findall(r'"([^"]+)"', mr.group(1))
    for p in ([path] if path else [f'{base}/tests/{binary}.rs', f'{base}/tests/{binary}/main.rs']):
        src = show(p)
        if src is not None:
            return p, src, rf
    return None, None, rf


def place(rows, changed, heavy, excl, show, have=(), h8=''):
    """The step lines, in table order, one per (crate, binary)."""
    out, done, labels = [], set(), {}
    for g, c, b in rows:
        k = (c, b)
        if k in done or not light_in(c, b, heavy, excl) or not any(glob_match(g, f) for f in changed):
            continue
        done.add(k)
        lab = 'reader-' + b.replace('_', '-')
        if labels.get(lab, c) != c:
            lab = 'reader-' + c + '-' + b.replace('_', '-')
        labels[lab] = c
        if lab in have:
            continue
        path, src, rf = test_source(show, c, b)
        if src is None:
            why = f'{c}:{b} is named in {TSV} but has no test target at {h8}: fix the row'
        else:
            feats, why = features(src)
            if why is None:
                feats = sorted(set(feats) | set(rf))
        if why is not None:
            out.append(f"T:{lab}|( echo 'READER-ERROR {why.replace(chr(39), '')}'; exit 1 )")
            continue
        args = f'-p {c}' + (f' --features {",".join(feats)}' if feats else '') + f' --test {b}'
        out.append(f'T:{lab}|( @TL@ cargo test --locked --no-fail-fast {args} -- --test-threads=1 )')
    return out


def main():
    G, H, MB = os.environ.get('G', ''), os.environ.get('H', ''), os.environ.get('MB', '')
    light = os.environ.get('LIGHT') or LIGHT_DEFAULT
    changed = [x for x in os.environ.get('FLR', '').splitlines() if x]
    have = set(os.environ.get('HAVE', '').split())

    def show(path, ref=H):
        r = subprocess.run(['git', '-C', G, 'show', f'{ref}:{path}'], capture_output=True, text=True)
        return r.stdout if r.returncode == 0 else None

    try:
        text = open(light, encoding='utf-8').read()
    except OSError as e:
        print(f'AUTOONE-ERROR T:reader: {light} unreadable ({type(e).__name__})')
        return 0
    err, heavy, excl = load_light(text, light)
    if err:
        print(f'AUTOONE-ERROR T:reader: {err}')
        return 0
    if not changed:
        return 0
    rows = []
    for ref in (H, MB):
        t = show(TSV, ref)
        if t is None:
            print(f'AUTOONE-ERROR T:reader: {TSV} unreadable at {ref[:8]}')
            return 0
        try:
            rows += table_rows(t)
        except ValueError as e:
            print(f'AUTOONE-ERROR T:reader: {e} at {ref[:8]}')
            return 0
    for line in place(rows, changed, heavy, excl, show, have, H[:8]):
        print(line)
    return 0


if __name__ == '__main__':
    sys.exit(main())
