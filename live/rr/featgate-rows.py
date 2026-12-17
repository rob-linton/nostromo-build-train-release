#!/usr/bin/env python3
"""featgate-rows.py <PR> <head40> [--missing F | --from-head BASE] [--tsv T] [--signer S] [--clone G] [--self-test]

L6 5 Dec 18:5xZ (XO ruling on autolaunch (a), from L4's count): the gated rows autocover may launch for a head are keyed on
the SIGNER's own FEATURE-GATE refusal, not on gated-rows.py's selection (which asked for ~100x more rows than the signer needs).

Reads the signer's head-bound FEATURE-GATE-MISSING file (/var/tmp/lane-nine/feature-gate-missing.json, written by the signer's
timer round: {"<pr>": {"head": <40>, "missing": [{crate, pkg, features, tests}]}, "_written": <utc>}; L9 5 Dec, XO: key on it,
never on skip-cache.json, which holds no head-bound list). Only an entry whose head is <head40> counts; its `crate` values are
the units (backend/crates/<c> or tools/<x>; a bare name is looked up under both in the head tree). For each unit it picks the gated-rows.tsv rows the SIGNER would
credit: rows naming the unit's package whose command the signer's own pure fg_why() passes for that unit at <head40> (the
crate's features read from the head tree by the signer's t_head_inputs/fg_crate, never by hand). Of those it prints ONE label
per unit: never a label in gated-rows.py PER_PR_EXCLUDE (cluster-mode: the Captain's single-server ruling; queue-X-gated-nx.sh
refuses them at a PR head anyway), rows without "embedded-frontend" (~400 core-min) first, then the one with the fewest --test
targets (a whole-crate row last).
Output, one per line:
  FG-LABEL <label>                       a row to launch
  FG-NOROW <unit> <why>                  the signer names the unit but no tsv row would clear it (hand row needed)
  FG-NONE <why>                          nothing to launch (no entry, a different head, or no FEATURE-GATE reason)
--from-head BASE (optimiser 18 Dec 2026, A193; the observer and the XO asked): the same labels BEFORE the signer has refused the
head, so the gated row goes out with the head's first rows instead of one round trip later (24 h to 20:52Z 17 Dec: 38 heads
on 31 PRs waited for that round trip, median 8.5 min). The missing entries are made the signer's own way, from the head alone:
the change's files (git diff from the merge-base with BASE), the signer's t_units / t_head_inputs / fg_crate / fg_why /
fg_missing, and --planned FILE (the test steps auto-one is about to place, one command per line). A crate is named only when a
planned step tests it and no planned step passes the signer's fg_why for it: the signer's own "near" refusal, made in advance.
Otherwise FG-NONE and no row is added. Then the same pick() as --missing.
Exit 0 on a readable file (2 when it is missing or unreadable: the batch that writes it is not applied). Read-only.
"""
import importlib.util, json, os, re, sys

RR = os.path.dirname(os.path.abspath(__file__))


def load_signer(path):
    sp = importlib.util.spec_from_file_location('l9signer', path)
    m = importlib.util.module_from_spec(sp)
    sp.loader.exec_module(m)
    return m


def fg_units(entry, paths=()):
    """The units of a feature-gate-missing.json entry, in order, deduplicated. A bare crate name resolves through the head
    tree's Cargo.toml paths (backend/crates/<c> first, then tools/<c>); an unresolved one is kept as given (NOROW later)."""
    have = {x.rsplit('/', 1)[0] for x in paths if x.endswith('/Cargo.toml')}
    out = []
    for mi in entry.get('missing') or []:
        c = mi.get('crate') if isinstance(mi, dict) else None
        if not isinstance(c, str) or not c:
            continue
        if '/' not in c:
            c = next((d for d in (f'backend/crates/{c}', f'tools/{c}') if d in have), c)
        if c not in out:
            out.append(c)
    return out


def step_pkgs(cmd):
    """The packages a planned test step tests (auto-one's own pkgs(): -p names in a cargo test / nextest command)."""
    return set(re.findall(r'(?:^|\s)-p\s+([A-Za-z0-9_.-]+)', cmd)) if re.search(r'\bcargo\s+(test|nextest)\b|nextest-lanes\.sh', cmd) else set()


def head_entries(m, clone, head, base, planned):
    """The FEATURE-GATE-MISSING entries the signer will write for <head> after the planned test steps run, made before they
    run, with the signer's own functions (A193). A crate unit of the change is named when a planned step tests its package
    and NO planned step passes the signer's fg_why for it: exactly the signer's "near" refusal (a step ran a test of the unit
    without the features its gated files need). A crate no planned step tests, or one a planned step already covers, is not
    named, so a change that touches no gated scope adds no row. The unit's info is filled as the signer fills it (fold
    groups, test paths, item gates). -> (entries, why-none). Read-only (git merge-base, diff, ls-tree, cat-file, show, grep)."""
    rc, mb = m.sh(['git', '-C', clone, 'merge-base', base, head])
    if rc != 0 or not mb.strip():
        return [], f'no merge-base of {head[:8]} with {base} (fetch it first)'
    rc, out = m.sh(['git', '-C', clone, 'diff', '--name-only', mb.strip(), head])
    if rc != 0:
        return [], 'cannot diff the change'
    tfl = [x for x in out.splitlines() if x.strip()]
    tun = m.t_units(tfl)
    crates = sorted(u for u, k in tun.items() if k in ('crate', 'tool'))
    if not crates:
        return [], 'the change touches no crate'
    thi = m.t_head_inputs(clone, head, tun, changed=tfl)
    if thi is None:
        return [], 'cannot read the head tree (fetch it first)'
    out, itemf = [], None
    for u in crates:
        info = m.fg_crate(u, thi[3].get(u, {}), thi[1].get(u + '/Cargo.toml'))
        if not isinstance(info, dict):
            continue
        testers = [c for c in planned if info['pkg'] in step_pkgs(c)]
        if not testers:
            continue
        if info['pkg'] == 'sample_project-api':   # as the signer fills freq (its .60 FGSCOPE fold programs)
            r = m.sh(['git', '-C', clone, 'show', f'{head}:{u}/{m.FOLD_GROUPS_REL}'])
            info['fold'] = m.fold_groups_parse(r[1] if r[0] == 0 else None)
        info['tpaths'] = [x for x in thi[0] if x.startswith(u + '/tests/') and x.endswith('.rs') and x.count('/') == u.count('/') + 2]
        if itemf is None:
            itemf = m.fg_itemf_at(clone, head)
        info['itemf'] = itemf
        if any(m.fg_why(c, u, info) is None for c in testers):
            continue
        pk, fs, ts = m.fg_missing(u, info, tfl)
        out.append(dict(crate=u, pkg=pk, features=fs, tests=ts))
    return out, ('' if out else 'every crate a planned step tests is already covered by it, or no planned step tests a gated crate')


def tsv_rows(tsv):
    rows = []
    for line in open(tsv, errors='replace'):
        if line.startswith('#') or not line.strip():
            continue
        c = line.rstrip('\n').split('\t')
        if len(c) >= 3:
            rows.append((set(c[0].split(',')), c[1], c[2]))
    return rows


def rank(label, cmd):
    n = len(re.findall(r'(?:^|\s)--test\s', cmd))
    return ('embedded-frontend' in label, n == 0, n, label)


def per_pr_exclude(gated_rows_py):
    """The labels gated-rows.py keeps out of per-PR launches; None when the line cannot be read (fail closed)."""
    try:
        for line in open(gated_rows_py, errors='replace'):
            mm = re.match(r"^PER_PR_EXCLUDE = \{(.*)\}", line)
            if mm:
                return {x.strip().strip("'\"") for x in mm.group(1).split(',') if x.strip()}
    except OSError:
        pass
    return None


def pick(units, rows, info_of, fg_why, exclude=frozenset()):
    """Pure given info_of(unit) and fg_why. -> list of ('LABEL', label) / ('NOROW', unit, why)."""
    out, seen = [], set()
    rows = [r for r in rows if r[1] not in exclude]
    for u in units:
        info = info_of(u)
        if info is None:
            out.append(('NOROW', u, 'the signer finds no feature-gated file in it at this head'))
            continue
        if info == 'UNREADABLE':
            out.append(('NOROW', u, 'its Cargo.toml could not be read'))
            continue
        ok = [(lab, cmd) for crates, lab, cmd in rows if info['pkg'] in crates and fg_why(cmd, u, info) is None]
        if not ok:
            out.append(('NOROW', u, f'no gated-rows.tsv row for {info["pkg"]} passes the signer\'s fg_why'))
            continue
        lab = sorted(ok, key=lambda x: rank(*x))[0][0]
        if lab not in seen:
            seen.add(lab)
            out.append(('LABEL', lab))
    return out


def main(a):
    if a.from_head:
        m = load_signer(a.signer)
        try:
            planned = [l.rstrip('\n') for l in open(a.planned)] if a.planned else []
        except OSError as e:
            print(f'FG-NONE #{a.pr} {a.head[:8]}: cannot read the planned steps {a.planned}: {e}')
            return 2
        ents, why = head_entries(m, a.clone, a.head, a.from_head, planned)
        if not ents:
            print(f'FG-NONE #{a.pr} {a.head[:8]}: {why} (from the head)')
            return 0
        d = {str(a.pr): dict(head=a.head, missing=ents)}
        return pick_and_print(a, m, d[str(a.pr)])
    try:
        d = json.load(open(a.missing))
        assert isinstance(d, dict)
    except (OSError, ValueError, AssertionError) as e:
        print(f'FG-NONE cannot read the signer FEATURE-GATE-MISSING file {a.missing}: {e}')
        return 2
    e = d.get(str(a.pr))
    if not isinstance(e, dict) or not e.get('missing'):
        print(f'FG-NONE #{a.pr}: the signer names no FEATURE-GATE gap (written {d.get("_written")})')
        return 0
    if e.get('head') != a.head:
        print(f'FG-NONE #{a.pr}: the signer entry is for head {str(e.get("head"))[:8]}, not {a.head[:8]}')
        return 0
    return pick_and_print(a, load_signer(a.signer), e)


def pick_and_print(a, m, e):
    rc, out = m.sh(['git', '-C', a.clone, 'ls-tree', '-r', '--name-only', a.head])
    units = fg_units(e, out.splitlines() if rc == 0 else ())
    if not units:
        print(f'FG-NONE #{a.pr} {a.head[:8]}: the entry names no crate')
        return 0
    thi = m.t_head_inputs(a.clone, a.head, {u: 'crate' for u in units})
    if thi is None:
        print(f'FG-NONE #{a.pr} {a.head[:8]}: cannot read the head tree (fetch it first)')
        return 0

    def info_of(u):
        return m.fg_crate(u, thi[3].get(u, {}), thi[1].get(u + '/Cargo.toml'))
    exc = per_pr_exclude(os.path.join(RR, 'gated-rows.py'))
    if exc is None:
        print(f'FG-NONE #{a.pr} {a.head[:8]}: PER_PR_EXCLUDE unreadable in gated-rows.py (fail closed)')
        return 0
    for r in pick(units, tsv_rows(a.tsv), info_of, m.fg_why, exc):
        print(f'FG-LABEL {r[1]}' if r[0] == 'LABEL' else f'FG-NOROW {r[1]} {r[2]}')
    return 0


def self_test():
    """pick() and fg_units() against a stub fg_why that mirrors the rule's shape (features must cover the --test scope)."""
    files = {'c/a/tests/t1.rs': frozenset({'x'}), 'c/a/tests/t2.rs': frozenset({'y'})}
    info = dict(pkg='a', files=files, table={}, default=[])

    def why(cmd, u, inf):
        f = set(re.findall(r'--features (\S+)', cmd)[0].split(',')) if '--features' in cmd else set()
        tests = set(re.findall(r'--test (\S+)', cmd))
        scope = {p: g for p, g in inf['files'].items() if not tests or p.rsplit('/', 1)[1][:-3] in tests}
        return None if all(g <= f for g in scope.values()) else 'missing'
    R = [({'a'}, 'a[x]', 'cargo test -p a --features x'),
         ({'a'}, 'a[x-only]', 'cargo test -p a --features x --test t1'),
         ({'a'}, 'a[all]', 'cargo test -p a --features x,y'),
         ({'a'}, 'a[embedded-frontend]', 'cargo test -p a --features x,y --test t1 --test t2 --test t9'),
         ({'b'}, 'b[z]', 'cargo test -p b --features z')]
    cases = [
        ('a whole-crate row lacking y is not credited; the --test x row is picked (fewest targets)',
         pick(['c/a'], R, lambda u: info, why), [('LABEL', 'a[x-only]')]),
        ('embedded-frontend never preferred',
         pick(['c/a'], [R[2], R[3]], lambda u: info, why), [('LABEL', 'a[all]')]),
        ('an excluded label is never picked, even the narrowest', pick(['c/a'], [({'a'}, 'a[cluster-mode]', 'cargo test -p a --features x,y --test t1'), R[2]], lambda u: info, why, {'a[cluster-mode]'}), [('LABEL', 'a[all]')]),
        ('only an excluded row credits -> NOROW', pick(['c/a'], [({'a'}, 'a[cluster-mode]', 'cargo test -p a --features x,y')], lambda u: info, why, {'a[cluster-mode]'})[0][0], 'NOROW'),
        ('PER_PR_EXCLUDE read from the live gated-rows.py', 'sample_project-api[cluster-mode]' in (per_pr_exclude(os.path.join(RR, 'gated-rows.py')) or ()), True),
        ('PER_PR_EXCLUDE unreadable -> None', per_pr_exclude('/nonexistent'), None),
        ('embedded-frontend only when nothing else credits',
         pick(['c/a'], [R[0], R[3]], lambda u: info, why), [('LABEL', 'a[embedded-frontend]')]),
        ('no crediting row -> NOROW', pick(['c/a'], [R[0], R[4]], lambda u: info, why)[0][0], 'NOROW'),
        ('ungated unit -> NOROW', pick(['c/q'], R, lambda u: None, why)[0][0], 'NOROW'),
        ('unreadable toml -> NOROW', pick(['c/q'], R, lambda u: 'UNREADABLE', why)[0][0], 'NOROW'),
        ('two units, same row -> one label', pick(['c/a', 'c/a2'], [R[1]], lambda u: info, why), [('LABEL', 'a[x-only]')]),
        ('fg_units: paths kept, bare names resolved, deduplicated',
         fg_units({'missing': [{'crate': 'backend/crates/sampleci-nas', 'pkg': 'sampleci-nas', 'features': [], 'tests': '--lib'},
                               {'crate': 'sampleci-console'}, {'crate': 'sample_storage-api'}, {'crate': 'backend/crates/sampleci-nas'}, {'x': 1}, 'junk']},
                  ['backend/crates/sample_storage-api/Cargo.toml', 'tools/sampleci-console/Cargo.toml', 'backend/crates/sampleci-nas/Cargo.toml']),
         ['backend/crates/sampleci-nas', 'tools/sampleci-console', 'backend/crates/sample_storage-api']),
        ('fg_units: no missing list', fg_units({'head': 'x'}), []),
    ]
    f = 0
    for name, got, want in cases:
        if got != want:
            f += 1
            print(f'FAIL {name}: got {got} want {want}')
    print(f'self-test: {len(cases) - f} passed, {f} failed')
    return 1 if f else 0


if __name__ == '__main__':
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument('pr', nargs='?')
    ap.add_argument('head', nargs='?')
    ap.add_argument('--missing', default=os.environ.get('FEATGATE_MISSING', '/var/tmp/lane-nine/feature-gate-missing.json'))
    ap.add_argument('--tsv', default=os.path.join(RR, 'gated-rows.tsv'))
    ap.add_argument('--signer', default='/var/tmp/lane-nine/autosign-l9.py')
    ap.add_argument('--clone', default='/home/reviewer/src/sample_project6')
    ap.add_argument('--self-test', action='store_true')
    ap.add_argument('--from-head', metavar='BASE', help='make the missing entries from the head alone (A193): BASE is the base ref')
    ap.add_argument('--planned', metavar='FILE', help='with --from-head: the planned test steps, one command per line')
    a = ap.parse_args()
    if a.self_test:
        sys.exit(self_test())
    if not (a.pr and a.head and re.fullmatch(r'[0-9a-f]{40}', a.head)):
        ap.error('need <PR> <head40>')
    sys.exit(main(a))
