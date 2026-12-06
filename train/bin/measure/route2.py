"""route2.py: for every full test-suite row in the store whose own log said WHOLE-backend, why it went whole, and what a
narrow rule would have put in scope. Read-only: the store, the scope lines read earlier from the hosts (tl-scope2.txt),
and git plumbing in the product clone (no fetch, no checkout). The narrow rule for backend/Cargo.lock is lane 6's
rr/gated-rows.py (a lock change affects only workspace crates whose locked graph changed); for backend/Cargo.toml the
rule here is NEW and only measured: workspace crates whose own manifest inherits a [workspace.dependencies] entry that
changed, plus their dependents; any other change to the workspace manifest (members, profiles, lints, features) stays whole."""
import collections, json, os, re, sqlite3, subprocess, sys, tomllib
G = '/home/reviewer/src/sample_project6'
S = os.path.dirname(os.path.abspath(__file__))
def git(*a):
    r = subprocess.run(['git', '-C', G, *a], capture_output=True, text=True)
    return r.stdout if r.returncode == 0 else None
c = sqlite3.connect('file:%s?mode=ro' % os.path.expanduser('~/train-v3/state.db'), uri=True)
whole = []
for l in open(S + '/tl-scope2.txt'):
    tag, _, line = l.rstrip('\n').partition('|')
    if 'WHOLE-backend' in line: whole.append(tag)
base_of = {str(r[0]): r[1] for r in c.execute("select pr, base from changes")}
out = collections.Counter(); detail = []; secs_by = collections.defaultdict(list)
def toml_at(ref, path):
    t = git('show', '%s:%s' % (ref, path))
    try: return tomllib.loads(t) if t else None
    except Exception: return None
def members(ref):
    names = {}
    ls = git('ls-tree', '-r', '--name-only', ref, 'backend/crates') or ''
    for p in ls.split():
        if p.endswith('/Cargo.toml') and p.count('/') == 3:
            t = toml_at(ref, p)
            if t and t.get('package', {}).get('name'): names[t['package']['name']] = (p, t)
    return names
seen = set()
for tag in whole:
    row = c.execute("select sha, sha8, pr, secs, tag from rows where tag like ? order by started_at desc limit 1", (tag + '%',)).fetchone()
    if not row: out['row not in the store'] += 1; continue
    sha, sha8, pr, secs, full = row
    head = sha or sha8
    if (pr, head) in seen: dup = True
    else: dup = False; seen.add((pr, head))
    if git('cat-file', '-e', head + '^{commit}') is None: out['commit not in the clone'] += 1; continue
    base = base_of.get(str(pr)) or 'main'
    ref = 'origin/' + base
    mb_main = (git('merge-base', head, 'origin/main') or '').strip()
    mb = (git('merge-base', head, ref) or '').strip() or mb_main
    f_main = set((git('diff', '--name-only', mb_main, head) or '').split())
    f_base = set((git('diff', '--name-only', mb, head) or '').split())
    trig_main = sorted(f_main & {'backend/Cargo.toml', 'backend/Cargo.lock'})
    trig_base = sorted(f_base & {'backend/Cargo.toml', 'backend/Cargo.lock'})
    if not trig_main: why = 'no manifest or lock in the diff from main (whole for another reason)'
    elif not trig_base: why = 'manifest or lock differ from MAIN only (the base fix alone narrows it)'
    else: why = 'changes ' + ' and '.join(x.split('/')[-1] for x in trig_base) + ' against its own base'
    narrow = None
    if trig_base:
        # crates changed by path
        mem = members(head)
        by_path = {n for n, (p, _) in mem.items() if any(f.startswith(os.path.dirname(p) + '/') for f in f_base)}
        aff = set(by_path); whole_still = False
        if 'backend/Cargo.lock' in trig_base:
            def table(ref_):
                t = toml_at(ref_, 'backend/Cargo.lock') or {'package': []}
                return {(p['name'], p.get('version')): (p.get('source'), p.get('checksum'), tuple(sorted(p.get('dependencies', [])))) for p in t.get('package', [])}, t
            (a, _), (b, tb) = table(mb), table(head)
            ch = {k[0] for k in set(a) ^ set(b)} | {k[0] for k in set(a) & set(b) if a[k] != b[k]}
            rev = collections.defaultdict(set)
            for p in tb.get('package', []):
                for d in p.get('dependencies', []): rev[d.split(' ')[0]].add(p['name'])
            todo = list(ch); sn = set(ch)
            while todo:
                x = todo.pop()
                for r in rev.get(x, ()):
                    if r not in sn: sn.add(r); todo.append(r)
            aff |= {n for n in sn if n in mem}
        if 'backend/Cargo.toml' in trig_base:
            wa, wb = toml_at(mb, 'backend/Cargo.toml') or {}, toml_at(head, 'backend/Cargo.toml') or {}
            da, db = (wa.get('workspace') or {}).get('dependencies') or {}, (wb.get('workspace') or {}).get('dependencies') or {}
            strip = lambda w: {k: v for k, v in w.items() if k != 'workspace'} | {'workspace': {k: v for k, v in (w.get('workspace') or {}).items() if k != 'dependencies'}}
            if strip(wa) != strip(wb): whole_still = True          # members, profiles, lints, patch: stays whole
            chd = {k for k in set(da) | set(db) if da.get(k) != db.get(k)}
            for n, (p, t) in mem.items():
                for sect in ('dependencies', 'dev-dependencies', 'build-dependencies'):
                    for k, v in (t.get(sect) or {}).items():
                        if isinstance(v, dict) and v.get('workspace') and k in chd: aff.add(n)
        # dependents inside the workspace (path deps)
        rdep = collections.defaultdict(set)
        for n, (p, t) in mem.items():
            for sect in ('dependencies', 'dev-dependencies', 'build-dependencies'):
                for k, v in (t.get(sect) or {}).items():
                    if isinstance(v, dict) and ('path' in v or v.get('workspace')):
                        dn = v.get('package', k)
                        if dn in mem: rdep[dn].add(n)
        todo = list(aff)
        while todo:
            x = todo.pop()
            for r in rdep.get(x, ()):
                if r not in aff: aff.add(r); todo.append(r)
        narrow = 'STAYS WHOLE (the workspace manifest changed outside its dependency table)' if whole_still else ('sample_project-api in scope (%d crates)' % len(aff) if 'sample_project-api' in aff else 'sample_project-api NOT in scope (%d crates: %s)' % (len(aff), ' '.join(sorted(aff))[:70]))
    key = (why, narrow)
    out[key] += 1; secs_by[key].append(secs or 0)
    detail.append((full, pr, base, why, narrow, secs))
tot = sum(sum(v) for v in secs_by.values()) / 3600
print('rows whose own log said WHOLE-backend: %d; judged here: %d (%.1f slot-hours)' % (len(whole), sum(len(v) for v in secs_by.values()), tot))
for k, n in out.most_common():
    if isinstance(k, tuple):
        h = sum(secs_by[k]) / 3600
        print('  %3d rows %6.1f slot-hours | %s | narrow rule: %s' % (n, h, k[0], k[1]))
    else: print('  %3d rows | %s' % (n, k))
json.dump(detail, open(S + '/route2-detail.json', 'w'))
