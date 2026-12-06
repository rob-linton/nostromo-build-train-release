"""reuse.py: how much row time re-ran a check whose inputs had not changed since a green run of the same check on the same
change? ("Re-test only what changed", the operator's ruling of 6 Dec.) Read-only: the event store and git plumbing in the
product clone. Single-step rows only (a row's time can then be put on its step). For a change's rows in time order: when
step X ran green at commit A and runs again at a later commit B, the files that differ between A and B are compared with
the gate's own "applies-when" globs in scripts/local-gates.tsv at B. No changed file matching = by the repo's own list
nothing this gate is triggered by changed between the two commits. That is a PROXY for "identical inputs": a gate may read
files its trigger list does not name, so this is an upper bound on what an input-tree hash would credit."""
import collections, fnmatch, json, os, re, sqlite3, subprocess, sys
G = '/home/reviewer/src/sample_project6'
def git(*a):
    r = subprocess.run(['git', '-C', G, *a], capture_output=True, text=True)
    return r.stdout if r.returncode == 0 else None
c = sqlite3.connect('file:%s?mode=ro' % os.path.expanduser('~/train-v3/state.db'), uri=True)
rows = c.execute("select pr, sha, sha8, started_at, secs, steps, tag from rows where pr is not null and started_at is not null and secs is not null order by pr, started_at").fetchall()
tsv_cache = {}
unknown_when = collections.Counter()
def globs(head, label):
    if head not in tsv_cache:
        t = git('show', head + ':scripts/local-gates.tsv') or ''
        d = {}
        for line in t.splitlines():
            f = line.split('\t')
            if len(f) >= 3 and f[0].startswith('scripts/'):
                d.setdefault(os.path.splitext(os.path.basename(f[0]))[0], []).append((f[0], f[2]))
        tsv_cache[head] = d
    stem = label[2:] if label.startswith('T:') else label
    ent = tsv_cache[head].get(stem)
    if not ent: return None
    out = []
    for script, when in ent:
        out.append(script)
        if when.startswith('glob:'): out += [g.strip() for g in when[5:].split(',') if g.strip()]
        elif when.startswith('any Rust change'): out.append('RUST')        # backend/**, tools/**, SampleCompany/** (.rs, Cargo.*)
        elif when.strip() in ('-', ''): return 'ALWAYS'
        else: unknown_when[when[:60]] += 1; return None                    # a trigger this script cannot read: not judged
    return out
diff_cache = {}
def changed(a, b):
    if (a, b) not in diff_cache:
        t = git('diff', '--name-only', a, b)
        diff_cache[(a, b)] = None if t is None else t.split()
    return diff_cache[(a, b)]
def hit(files, gl):
    for f in files:
        if 'RUST' in gl and f.startswith(('backend/', 'tools/', 'SampleCompany/')) and (f.endswith('.rs') or os.path.basename(f).startswith('Cargo.')):
            return True
        for g in gl:
            if g == 'RUST': continue
            if fnmatch.fnmatch(f, g) or f == g or (g.endswith('/') and f.startswith(g)) or f.startswith(g.rstrip('*').rstrip('/') + '/'):
                return True
    return False
tot = collections.Counter(); hrs = collections.Counter(); bylab = collections.defaultdict(lambda: [0, 0.0, 0, 0.0])
last_green = {}
for pr, sha, sha8, st, secs, steps, tag in rows:
    try: s = json.loads(steps or '[]')
    except ValueError: continue
    if len(s) != 1 or len(s[0]) < 2: continue
    rc, label = s[0][0], s[0][1]
    head = sha or sha8
    h = secs / 3600.0
    tot['single-step rows'] += 1; hrs['single-step rows'] += h
    key = (pr, label)
    prev = last_green.get(key)
    if prev and prev != head:
        tot['re-runs at a later commit after a green'] += 1; hrs['re-runs at a later commit after a green'] += h
        gl = globs(head, label)
        fl = changed(prev, head)
        b = bylab[label]; b[0] += 1; b[1] += h
        if gl is None: k = 'gate not in the repo\'s list (cannot judge)'
        elif gl == 'ALWAYS': k = 'gate applies to every change (no trigger list)'
        elif fl is None: k = 'a commit is not in the clone (cannot judge)'
        elif not hit(fl, gl): k = 'NO file the gate is triggered by changed between the two commits'; b[2] += 1; b[3] += h
        else: k = 'a file the gate is triggered by changed'
        tot[k] += 1; hrs[k] += h
    elif prev == head:
        tot['re-runs at the SAME commit after a green'] += 1; hrs['re-runs at the SAME commit after a green'] += h
    if rc == 0: last_green[key] = head
t0, t1 = c.execute("select min(started_at), max(started_at) from rows where secs is not null").fetchone()
days = (t1 - t0) / 86400.0
print('store window %.1f days; all figures are single-step rows of changes on record' % days)
for k in ('single-step rows', 're-runs at the SAME commit after a green', 're-runs at a later commit after a green', 'NO file the gate is triggered by changed between the two commits', 'a file the gate is triggered by changed', 'gate applies to every change (no trigger list)', "gate not in the repo's list (cannot judge)", 'a commit is not in the clone (cannot judge)'):
    print('  %5d rows %7.1f slot-hours (%.1f a day)  %s' % (tot[k], hrs[k], hrs[k] / days, k))
print('by step, the re-runs with no triggering file changed (top by slot-hours):')
for lab, b in sorted(bylab.items(), key=lambda x: -x[1][3])[:10]:
    if b[2]: print('  %-44s %3d of %3d re-runs, %6.1f of %6.1f slot-hours' % (lab[:44], b[2], b[0], b[3], b[1]))
print('trigger texts this script could not read (their gates are in "cannot judge"):', dict(unknown_when.most_common(6)))
