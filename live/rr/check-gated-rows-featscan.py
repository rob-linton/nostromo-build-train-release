#!/usr/bin/env python3
"""check-gated-rows-featscan.py [--featscan F] [--tsv T] [--exclude-feature X ...] [--self-test]

L6 5 Dec 18:3xZ (XO GO, part (b)): every feature-gated test file in L9's featscan (crate <TAB> path <TAB> #![cfg(...)] line)
must be covered by a row of gated-rows.tsv:
  - the row's crate list names the crate;
  - the row's cargo command has a LITERAL --features/-F value (no $VAR, no backquote: the signer's FEATURE-GATE rule fails
    closed on those) whose features include every feature the file's gate names;
  - the row runs the file: either it names no --test target at all (whole crate), or one of its --test values is the file's stem.
A gate naming no feature is ignored; an any()/not() gate is reported UNREADABLE (only --all-features covers it).
--exclude-feature (default: cluster-mode, the Captain's single-server ruling keeps cluster rows out of per-PR selection) skips
files whose gate names that feature. Output: one MISSING / UNREADABLE line per file, then a per-(crate, features) summary and
GATED-ROWS-FEATSCAN OK|FAIL. Exit 0 = every file covered; 1 = a gap; 2 = could not read an input. Read-only.
"""
import argparse, os, re, shlex, sys, tempfile

RR = os.path.dirname(os.path.abspath(__file__))
CFG = re.compile(r'^\s*#!\[cfg\((.*)\)\]\s*(//.*|/\*.*\*/\s*)?$')


def gate_features(cfgline):
    """The set of features a file-level gate needs, None when it names none, 'UNREADABLE' for any()/not() or an open line."""
    m = CFG.match(cfgline)
    if not m:
        return 'UNREADABLE'
    expr = m.group(1)
    feats = re.findall(r'feature\s*=\s*"([^"]+)"', expr)
    if not feats:
        return None
    if re.search(r'\b(any|not)\s*\(', expr):
        return 'UNREADABLE'
    return frozenset(feats)


def row_spec(cmd):
    """(features set or None if not literal/absent, set of --test stems (empty = whole crate)) for the first cargo test call."""
    try:
        toks = shlex.split(cmd.replace(';', ' ; ').replace('&&', ' && '))
    except ValueError:
        return None, set()
    feats, tests, seen_ct, literal = set(), set(), False, True
    i = 0
    while i < len(toks):
        t = toks[i]
        if t == 'cargo' and i + 1 < len(toks) and toks[i + 1] in ('test', 'nextest'):
            seen_ct = True
        if seen_ct:
            if t in ('--features', '-F') and i + 1 < len(toks):
                v = toks[i + 1]
                if '$' in v or '`' in v:
                    literal = False
                feats |= {x for x in re.split(r'[,\s]+', v) if x}
                i += 2
                continue
            if t.startswith('--features='):
                v = t.split('=', 1)[1]
                if '$' in v or '`' in v:
                    literal = False
                feats |= {x for x in re.split(r'[,\s]+', v) if x}
            if t == '--test' and i + 1 < len(toks):
                tests.add(toks[i + 1])
                i += 2
                continue
            if t in (';', '&&', '--'):
                break
        i += 1
    if not seen_ct:
        return None, set()
    return (frozenset(feats) if literal else None), tests


def read_rows(tsv):
    rows = []
    for line in open(tsv, errors='replace'):
        if line.startswith('#') or not line.strip():
            continue
        c = line.rstrip('\n').split('\t')
        if len(c) < 3:
            continue
        feats, tests = row_spec(c[2])
        rows.append((set(c[0].split(',')), c[1], feats, tests))
    return rows


def check(featscan, tsv, exclude, out=sys.stdout):
    try:
        rows = read_rows(tsv)
        scan = [l.rstrip('\n').split('\t') for l in open(featscan, errors='replace') if l.strip()]
    except OSError as e:
        print(f'GATED-ROWS-FEATSCAN COULD-NOT-READ {e}', file=out)
        return 2
    bad, summary = 0, {}
    for c in scan:
        if len(c) < 3:
            continue
        crate, path, cfg = c[0], c[1], c[2]
        need = gate_features(cfg)
        if need is None:
            continue
        stem = os.path.splitext(os.path.basename(path))[0]
        if need == 'UNREADABLE':
            print(f'UNREADABLE {crate} {path}: {cfg.strip()[:120]}', file=out); bad += 1
            continue
        if need & exclude:
            continue
        key = (crate, ','.join(sorted(need)))
        ok = [lab for crates, lab, feats, tests in rows
              if crate in crates and feats is not None and need <= feats and (not tests or stem in tests)]
        summary.setdefault(key, [0, 0])[0 if ok else 1] += 1
        if not ok:
            print(f'MISSING {crate} [{",".join(sorted(need))}] {path}', file=out); bad += 1
    for (crate, f), (okn, miss) in sorted(summary.items()):
        print(f'  {crate} [{f}] covered={okn} missing={miss}', file=out)
    print(f'GATED-ROWS-FEATSCAN {"OK" if not bad else "FAIL"} files_with_gaps={bad} rows={len(rows)}', file=out)
    return 0 if not bad else 1


def self_test():
    import io
    d = tempfile.mkdtemp()
    fs, tv = os.path.join(d, 'fs.tsv'), os.path.join(d, 'g.tsv')
    def run(scan, tsv, ex=frozenset({'cluster-mode'})):
        open(fs, 'w').write(scan); open(tv, 'w').write(tsv); o = io.StringIO(); rc = check(fs, tv, ex, o); return rc, o.getvalue()
    S = 'a\tbackend/crates/a/tests/t1.rs\t#![cfg(feature = "x")]\n'
    cases = [
        ('covered by a whole-crate row', S, 'a\ta[x]\t$TL cargo test --locked -p a --features x --no-fail-fast\n', 0),
        ('covered by a --test row', S, 'a\ta[x]\tcargo test -p a --features x,y --test t1 --test t9\n', 0),
        ('no row for the crate', S, 'b\tb[x]\tcargo test -p b --features x\n', 1),
        ('row lacks the feature', S, 'a\ta[y]\tcargo test -p a --features y\n', 1),
        ('row has --test but not this stem', S, 'a\ta[x]\tcargo test -p a --features x --test t2\n', 1),
        ('$VAR features never cover', S, 'a\ta[x]\tcargo test -p a --features $APIF,x\n', 1),
        ('all() needs every feature', 'a\tp/t1.rs\t#![cfg(all(feature = "x", feature = "z"))]\n', 'a\ta[x]\tcargo test -p a --features x\n', 1),
        ('all() covered by both', 'a\tp/t1.rs\t#![cfg(all(feature = "x", feature = "z"))]\n', 'a\ta[x]\tcargo test -p a --features z,x\n', 0),
        ('any() is UNREADABLE', 'a\tp/t1.rs\t#![cfg(any(feature = "x", test))]\n', 'a\ta[x]\tcargo test -p a --features x\n', 1),
        ('a no-feature gate is ignored', 'a\tp/t1.rs\t#![cfg(test)]\n', '', 0),
        ('cluster-mode is excluded by default', 'a\tp/t1.rs\t#![cfg(feature = "cluster-mode")]\n', '', 0),
        ('excluded feature is checked when not excluded', 'a\tp/t1.rs\t#![cfg(feature = "cluster-mode")]\n', '', 1, frozenset()),
        ('a script row (no cargo test) never covers', S, 'a\ta[x]\tbash ../scripts/x.sh --features x\n', 1),
    ]
    p = f = 0
    for case in cases:
        name, scan, tsv, want = case[:4]
        ex = case[4] if len(case) > 4 else frozenset({'cluster-mode'})
        rc, o = run(scan, tsv, ex)
        if rc == want: p += 1
        else: f += 1; print(f'FAIL {name}: rc={rc} want {want}\n{o}')
    rc = check(os.path.join(d, 'nope'), tv, frozenset(), io.StringIO())
    if rc == 2: p += 1
    else: f += 1; print('FAIL unreadable featscan -> 2')
    print(f'self-test: {p} passed, {f} failed')
    return 0 if f == 0 else 1


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--featscan', default='/var/tmp/lane-nine/featscan-raw.tsv')
    ap.add_argument('--tsv', default=os.path.join(RR, 'gated-rows.tsv'))
    ap.add_argument('--exclude-feature', action='append')
    ap.add_argument('--self-test', action='store_true')
    a = ap.parse_args()
    if a.self_test:
        sys.exit(self_test())
    ex = frozenset(a.exclude_feature) if a.exclude_feature is not None else frozenset({'cluster-mode'})
    sys.exit(check(a.featscan, a.tsv, ex))
