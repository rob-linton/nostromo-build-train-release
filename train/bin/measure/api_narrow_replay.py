#!/usr/bin/env python3
"""api_narrow_replay.py: what "narrow the API crate runs to the tests that changed" would have saved. Read-only.

The Captain's order of 9 Dec 2026. Today the product's scripts/check-tests-lane.sh runs a changed crate WHOLE; for
sample_project-api that is every integration test program (1,174 on 9 Dec). The selection rule is ONE file,
check-tests-lane-api-select.py (the product's scripts/ copy when the checkout has it, else train/patches/): this replay
imports that file by path and holds no second copy of the rule.

Over the store's ENDED rows of the window whose steps include T:check-tests-lane:
  - the change's files: the status page's cache <state>/pr-changes.json (a list shorter than the count beside it is
    flagged "cut short"); for a change the cache does not hold, git in a clone of the product (read only: the merge base
    of the row's commit and its target branch, else the merge commit's own diff), flagged by its source;
  - for a row whose change touches backend/crates/sample_project-api/: the programs that ran (every program at the row's
    commit) against the programs the rule selects, with the tests folder of THAT commit as the script's root (taken
    with `git archive` into a temp folder and removed again);
  - WHOLE-backend rows (the change touches backend/Cargo.toml or backend/Cargo.lock: the script's own rule) are counted
    and left as they are; so are rows where a migration or .sql file pulls the API crate in.

THE TIME MODEL, measured, not assumed: the store and lane 6's launch records (rr/launch/<row>.json, read only) hold
hand rows of the last 7 days that built the API crate and ran a few NAMED programs (cargo test -p sample_project-api
--test <name> ...), all steps green, no clippy step. Their seconds, by how many programs they named, are the estimate
for a narrowed row: the median, with the 25th and 75th percentile as the range.
    0 programs selected (src only: the lib tests)   the 1-program figure (no lib-only rows on record: an upper side)
    1 to 5                                          the figure for that many
    6 to 20                                         the figure for "6 or more"
    over 20 (a shared helper changed)               F + (measured - F) x selected / ran, F = the 1-program median
An estimate is never more than the row's measured seconds. Not in the model: the crate's lib unit tests as a step of
their own (the hand rows did not run them), and, for a change that also touches OTHER backend crates, those crates'
own whole runs (such rows are listed apart). A place-hour is one row on one slot for an hour.

usage: api_narrow_replay.py [--hours 24] [--clone DIR] [--out DIR]     writes nothing unless --out names a folder
"""
import argparse, collections, importlib.util, json, os, re, shlex, shutil, sqlite3, statistics, subprocess, sys, tarfile, tempfile, time, io

STATE = os.environ.get('TRAIN_V3_STATE', os.path.expanduser('~/train-v3'))
RR = os.environ.get('TRAIN_RR', '/var/tmp/example-lane/rr')
PRODUCT = os.environ.get('TRAIN_PRODUCT_CHECKOUT', '/home/reviewer/src/sample_project')
HERE = os.path.dirname(os.path.abspath(__file__))
API = 'backend/crates/sample_project-api/'
TESTS = API + 'tests'
WHOLE = ('backend/Cargo.toml', 'backend/Cargo.lock')
CUT_STEM = re.compile(r'^(cr[a-z0-9-]+|cut\d+[a-z0-9-]*|precut[a-z0-9-]*|l\d+precut[a-z0-9-]*)$')


def load_select(product=PRODUCT):
    """The ONE selection rule, imported by path: the product's own copy when its checkout has it, else train/patches/."""
    for p in (os.path.join(product, 'scripts', 'check-tests-lane-api-select.py'), os.path.join(HERE, '..', '..', 'patches', 'check-tests-lane-api-select.py')):
        if os.path.isfile(p):
            spec = importlib.util.spec_from_file_location('api_select', p)
            m = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(m)
            return m, os.path.abspath(p)
    raise SystemExit('the selection script is in neither place')


def answer_of(got):
    """Pure. What the file's select() gave -> (names, why, ignored, does the crate run WHOLE). The first form of the file
    gave three things and had no WHOLE answer."""
    return got[0], got[1], got[2], bool(got[3]) if len(got) > 3 else False


def per_change(stem, kind, pr):
    """Pure. Is this a row of ONE change, as apart from a pre-cut row of a release? The store gives a per-change row its
    change number; a release's pre-cut rows have none and are named for the cut (crall, crcon, cr3bin, crfe-full, ...:
    lane 6's cut names; cut<N>-..., precut, l9precut), or carry the kind 'release'."""
    return pr is not None and kind != 'release' and not CUT_STEM.match(stem or '')


def classify(files):
    """Pure. A change's files -> {'api', 'whole', 'db_set', 'other': [other backend crates]}."""
    return {'api': any(f.startswith(API) for f in files), 'whole': any(f in WHOLE for f in files),
            'db_set': any(f.startswith('backend/migrations/') or f.endswith('.sql') for f in files),
            'other': sorted({f.split('/')[2] for f in files if f.startswith('backend/crates/') and not f.startswith(API) and f.count('/') >= 3})}


def cached_files(entry):
    """Pure. One change's entry of the page's cache -> (its files, is the list cut short), or (None, False) when the
    cache has no list for it. GitHub lists at most 100 paths; a list shorter than the count beside it is cut short."""
    files = entry.get('files') if isinstance(entry, dict) else None
    if not isinstance(files, list):
        return None, False
    return [f for f in files if isinstance(f, str)], entry.get('nfiles') != len(files)


def pct(v, q):
    v = sorted(v)
    return v[min(len(v) - 1, int(q * len(v)))] if v else None


def model_from(samples):
    """Pure. samples: [(programs named, seconds)] of measured narrow rows -> {bucket 1..6: (median, p25, p75, n)}."""
    by = collections.defaultdict(list)
    for k, secs in samples:
        if k >= 1:
            by[min(k, 6)].append(secs)
    return {k: (statistics.median(v), pct(v, 0.25), pct(v, 0.75), len(v)) for k, v in by.items()}


def estimate(model, selected, ran, measured, whole=False):
    """Pure. One row -> (estimate, low, high) in seconds, each at most the measured seconds. See THE TIME MODEL."""
    if whole or not model or 1 not in model:
        return measured, measured, measured
    def at(i):
        if selected <= 5:
            b = model.get(max(1, selected)) or model[1]
            return b[i]
        if selected <= 20:
            return (model.get(6) or model[1])[i]
        f = model[1][i]
        return f + max(0, measured - f) * selected / max(1, ran)
    return tuple(min(measured, x) for x in (at(0), at(1), at(2)))


def git(clone, *a, binary=False):
    r = subprocess.run(['git', '-C', clone, *a], capture_output=True, timeout=300)
    return r.returncode, (r.stdout if binary else r.stdout.decode('utf-8', 'replace'))


def files_from_git(clone, sha, base, merge_commit):
    """A change's files without GitHub -> (files, source) or (None, why)."""
    if sha and base and re.fullmatch(r'[A-Za-z0-9._/-]+', base):
        rc, mb = git(clone, 'merge-base', sha, 'refs/remotes/origin/' + base)
        mb = mb.strip()
        if rc == 0 and mb and mb != sha:
            rc, out = git(clone, 'diff', '--no-renames', '--name-only', mb, sha)
            if rc == 0:
                return [x for x in out.split('\n') if x], 'git: merge base of the row\'s commit and ' + base
    if merge_commit:
        rc, out = git(clone, 'diff', '--no-renames', '--name-only', merge_commit + '^1', merge_commit)
        if rc == 0 and out.strip():
            return [x for x in out.split('\n') if x], 'git: the merge commit\'s own diff'
    return None, 'no file list (not in the page cache, and git could not give one)'


def tests_root(clone, sha, tmp):
    """The API crate's tests folder at a commit, as a root for the selection script -> (root, how many programs) or (None, 0)."""
    rc, tar = git(clone, 'archive', '--format=tar', sha, TESTS, binary=True)
    if rc != 0 or not tar:
        return None, 0
    root = tempfile.mkdtemp(dir=tmp)
    with tarfile.open(fileobj=io.BytesIO(tar)) as tf:
        tf.extractall(root, filter='data')
    d = os.path.join(root, *TESTS.split('/'))
    n = sum(1 for f in os.listdir(d) if f.endswith('.rs') and os.path.isfile(os.path.join(d, f))) if os.path.isdir(d) else 0
    return root, n


def narrow_samples(conn, now, rr=RR, days=7):
    """Measured rows that built the API crate and ran named programs -> [(programs named, seconds)]."""
    out = []
    for tag, steps, secs in conn.execute("select tag, steps, secs from rows where state='ended' and ended_at > ? and secs is not null and steps is not null "
                                         "and steps not like '%check-tests-lane%'", (now - days * 86400,)):
        try:
            rec = json.load(open(os.path.join(rr, 'launch', tag + '.json')))
            toks = [x for x in shlex.split(rec.get('args') or '') if x.startswith('T:')]
            stp = json.loads(steps)
        except (OSError, ValueError, AttributeError):
            continue
        api = [t for t in toks if '-p sample_project-api' in t and 'cargo test' in t]
        if not api or not stp or any(x[0] != 0 for x in stp) or any('clippy' in t for t in toks) or any('--test ' not in t for t in api):
            continue
        out.append((sum(t.count('--test ') for t in api), secs))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--hours', type=float, default=24)
    ap.add_argument('--clone', default=os.environ.get('TRAIN_PRODUCT_CLONE', '/home/reviewer/src/sample_project6'), help='a clone of the product that holds the rows\' commits (read only)')
    ap.add_argument('--out', help='a folder for rows.tsv and summary.txt')
    a = ap.parse_args()
    sel, sel_path = load_select()
    now = int(time.time())
    conn = sqlite3.connect('file:%s?mode=ro' % os.path.join(STATE, 'state.db'), uri=True, timeout=30)
    try:
        meta = json.load(open(os.path.join(STATE, 'pr-changes.json'))).get('p') or {}
    except (OSError, ValueError):
        meta = {}
    chg = {pr: (base, mc) for pr, base, mc in conn.execute('select pr, base, merge_commit from changes')}
    model = model_from(narrow_samples(conn, now))
    rows = conn.execute("select tag, stem, kind, pr, sha, secs, script, steps from rows where state='ended' and ended_at > ? and steps like '%\"T:check-tests-lane\"%' order by ended_at",
                        (now - int(a.hours * 3600),)).fetchall()
    tmp = tempfile.mkdtemp(prefix='api-narrow-replay-')
    roots, out, n = {}, [], collections.Counter()
    try:
        for tag, stem, kind, pr, sha, secs, script, steps in rows:
            secs = secs or 0
            form = 'gate row' if os.path.basename(script or '') == 'queue-X-gaterow.sh' else 'scoped row'
            if not per_change(stem, kind, pr):
                n['not a per-change row (no change number, or a cut row)'] += 1
                continue
            e = meta.get(str(pr)) or {}
            files, cut = cached_files(e)
            src = 'the page cache'
            if files is None:
                files, src = files_from_git(a.clone, sha, (chg.get(pr) or ('', ''))[0] or e.get('base'), (chg.get(pr) or ('', ''))[1])
            if files is None:
                n['no file list'] += 1
                continue
            k = classify(files)
            base = e.get('base') or (chg.get(pr) or ('', ''))[0] or ''
            wide = form == 'gate row' and base not in ('', 'main')
            if not k['api']:
                n['the change does not touch sample_project-api' + (' (but a migration or .sql file pulls the API crate in)' if k['db_set'] and not k['whole'] else '')] += 1
                if k['whole']:
                    n['WHOLE-backend, change does not touch sample_project-api'] += 1
                continue
            if sha not in roots:
                roots[sha] = tests_root(a.clone, sha, tmp)
            root, ran = roots[sha]
            if root is None:
                n['the row\'s commit is not in the clone'] += 1
                continue
            try:
                got = sel.select(files, root)
            except sel.CouldNotLook as ex:
                n['the selection could not look (%s)' % ex] += 1
                continue
            names, why, ignored, crate_whole = answer_of(got)
            est, lo, hi = estimate(model, len(names), ran, secs, whole=k['whole'] or crate_whole)
            out.append({'tag': tag, 'pr': pr, 'sha8': (sha or '')[:8], 'form': form, 'wide': wide, 'secs': secs, 'ran': ran, 'selected': len(names),
                        'by_helper': sum(1 for v in why.values() if v.startswith('includes ')), 'by_name': sum(1 for v in why.values() if v.startswith('names ')),
                        'ignored': len(ignored), 'whole': k['whole'], 'crate_whole': crate_whole, 'other': k['other'], 'cut': cut, 'src': src, 'est': est, 'lo': lo, 'hi': hi,
                        'green': all(x[0] == 0 for x in json.loads(steps))})
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    h = lambda s: s / 3600.0
    L = []
    L.append('API crate narrowing, replayed over the last %g h (read %s UTC). Selection rule: %s' % (a.hours, time.strftime('%Y-%m-%d %H:%MZ', time.gmtime(now)), sel_path))
    L.append('ended rows with T:check-tests-lane in the window: %d; left out: %s' % (len(rows), '; '.join('%d %s' % (v, k) for k, v in sorted(n.items())) or 'none'))
    L.append('the time model (measured rows that built the API crate and ran NAMED programs, last 7 days, all steps green, no clippy step):')
    for k in sorted(model):
        L.append('   %s program%s: %d rows, median %d s (25th to 75th percentile: %d to %d s)' % (k if k < 6 else '6 or more', '' if k == 1 else 's', model[k][3], model[k][0], model[k][1], model[k][2]))
    groups = (('rows whose change touches sample_project-api and no other backend crate, not WHOLE-backend', lambda r: not r['whole'] and not r['other']),
              ('rows whose change ALSO touches other backend crates (their whole runs stay: the estimate is too low by that much)', lambda r: not r['whole'] and r['other']),
              ('WHOLE-backend rows (the change touches backend/Cargo.toml or backend/Cargo.lock: left as they are)', lambda r: r['whole']))
    for title, f in groups:
        g = [r for r in out if f(r)]
        L.append('%s: %d' % (title, len(g)))
        if not g:
            continue
        L.append('   programs ran %d in all (median %d a row); selected %d in all (median %d a row; rows with 0: %d, 1 to 5: %d, 6 to 20: %d, over 20: %d); selected through a changed helper: %d; selected because the program names a changed file in a string: %d; rows where the selection answers WHOLE (a changed data file that no program names: the crate runs whole, nothing saved): %d' % (
            sum(r['ran'] for r in g), statistics.median(r['ran'] for r in g), sum(r['selected'] for r in g), statistics.median(r['selected'] for r in g),
            sum(1 for r in g if r['selected'] == 0), sum(1 for r in g if 1 <= r['selected'] <= 5), sum(1 for r in g if 6 <= r['selected'] <= 20), sum(1 for r in g if r['selected'] > 20),
            sum(r['by_helper'] for r in g), sum(r['by_name'] for r in g), sum(1 for r in g if r['crate_whole'])))
        L.append('   seconds now: %d in all = %.1f place-hours (median %d s a row); estimated narrowed: %.1f place-hours (range %.1f to %.1f); saved: %.1f place-hours (range %.1f to %.1f)' % (
            sum(r['secs'] for r in g), h(sum(r['secs'] for r in g)), statistics.median(r['secs'] for r in g), h(sum(r['est'] for r in g)), h(sum(r['lo'] for r in g)), h(sum(r['hi'] for r in g)),
            h(sum(r['secs'] - r['est'] for r in g)), h(sum(r['secs'] - r['hi'] for r in g)), h(sum(r['secs'] - r['lo'] for r in g))))
        L.append('   of them: file list cut short: %d; file list from git, not the page cache: %d; red rows: %d; gate-row form on a change whose base is not main (its scope is the whole branch against main, wider than the change): %d' % (
            sum(1 for r in g if r['cut']), sum(1 for r in g if not r['src'].startswith('the page')), sum(1 for r in g if not r['green']), sum(1 for r in g if r['wide'])))
    L.append('by form of the row, among rows whose change touches sample_project-api: scoped rows (lane 6\'s nltl form) %d; gate rows %d, of which on a base that is not main %d' % (
        sum(1 for r in out if r['form'] == 'scoped row'), sum(1 for r in out if r['form'] == 'gate row'), sum(1 for r in out if r['wide'])))
    print('\n'.join(L))
    if a.out:
        os.makedirs(a.out, exist_ok=True)
        with open(os.path.join(a.out, 'summary.txt'), 'w') as fh:
            fh.write('\n'.join(L) + '\n')
        with open(os.path.join(a.out, 'rows.tsv'), 'w') as fh:
            cols = ('tag', 'pr', 'sha8', 'form', 'wide', 'green', 'secs', 'ran', 'selected', 'by_helper', 'by_name', 'ignored', 'whole', 'crate_whole', 'other', 'cut', 'src', 'est', 'lo', 'hi')
            fh.write('\t'.join(cols) + '\n')
            for r in out:
                fh.write('\t'.join(','.join(r[c]) if isinstance(r[c], list) else str(int(r[c]) if isinstance(r[c], float) else r[c]) for c in cols) + '\n')
    return 0


if __name__ == '__main__':
    sys.exit(main())
