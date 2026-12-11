#!/usr/bin/env python3
# L6 1 Dec (XO fix-now): which feature-gated rows (gated-rows.tsv) a change needs. Usage: gated-rows.py <clone> <base> <head> [--labels]
# Affected (per-PR default) = crates whose files changed. --transitive adds every crate that path-depends on one (for the integration-tip sweep).
# backend/Cargo.toml: every row. backend/Cargo.lock: crates whose locked graph changed (--lock-all = old all-rows rule). backend/migrations/: NO extra rows (XO ruling 12 Dec 14:40Z (a), narrowed by L6: a migration change gets the gated rows of the crates
# the PR itself touches, its own src or tests, never every DB-backed crate; the Captain's one whole-test run per release cut covers the rest;
# the old every-$TL-row rule is kept only under --mig-all, for a sweep). Read-only; no cargo.
# In plain English: a database migration no longer pulls in every database-backed test suite, only the suites of the code the change edits.
import subprocess, sys, tomllib, os, collections
clone, base, head = sys.argv[1:4]
def git(*a): return subprocess.run(['git','-C',clone,*a],capture_output=True,text=True,check=True).stdout
files = git('diff','--name-only',f'{base}...{head}').split()
tomls = [p for p in git('ls-tree','-r','--name-only',head).split() if p.endswith('/Cargo.toml') and (p.startswith('backend/crates/') or p.startswith('tools/'))]
name_of, dir_of, deps = {}, {}, collections.defaultdict(set)
for p in tomls:
    try: t = tomllib.loads(git('show',f'{head}:{p}'))
    except Exception: continue
    n = t.get('package',{}).get('name'); 
    if not n: continue
    d = os.path.dirname(p); name_of[d] = n; dir_of[n] = d
    for sect in ('dependencies','dev-dependencies','build-dependencies'):
        for k,v in (t.get(sect) or {}).items():
            if isinstance(v,dict) and 'path' in v: deps[n].add(v.get('package',k))
    for tgt in (t.get('target') or {}).values():
        for sect in ('dependencies','dev-dependencies'):
            for k,v in (tgt.get(sect) or {}).items():
                if isinstance(v,dict) and 'path' in v: deps[n].add(v.get('package',k))
rdeps = collections.defaultdict(set)
for n,ds in deps.items():
    for x in ds: rdeps[x].add(n)
glob = ('backend/Cargo.toml' in files and '--lock-all' not in sys.argv) or '--all' in sys.argv
mig = any(f.startswith('backend/migrations/') for f in files)
lockchg = set()
if 'backend/Cargo.lock' in files and not glob:
    # Narrow rule (L6 1 Dec, for XO ruling): a Cargo.lock change affects only workspace crates whose locked graph changed:
    # a package whose version/source/checksum/deps changed, walked up the lock's reverse-dependency graph to workspace members.
    def lock(ref):
        try: return tomllib.loads(git('show', f'{ref}:backend/Cargo.lock'))
        except Exception: return {'package': []}
    mb = git('merge-base', base, head).strip()
    def table(l):
        t = {}
        for p in l.get('package', []):
            t[(p['name'], p.get('version'))] = (p.get('source'), p.get('checksum'), tuple(sorted(p.get('dependencies', []))))
        return t
    a, b = table(lock(mb)), table(lock(head))
    changed_pk = {k[0] for k in set(a) ^ set(b)} | {k[0] for k in set(a) & set(b) if a[k] != b[k]}
    rev = collections.defaultdict(set)
    for p in lock(head).get('package', []):
        for d in p.get('dependencies', []):
            rev[d.split(' ')[0]].add(p['name'])
    # L6 12 Dec (XO, after L5's #85942 catch): when every changed lock entry is a workspace member with no source (a path crate whose own
    # dependency list changed, e.g. sampleci-agent gaining sample_project-db), no external crate moved: add just those members, no reverse walk
    # (the per-PR rule never walks path dependants; --transitive is the sweep's). An external crate added, removed or bumped keeps the walk.
    ent = {k: v for k, v in list(a.items()) + list(b.items()) if k in (set(a) ^ set(b)) or (k in a and k in b and a[k] != b[k])}
    if changed_pk and all(k[0] in dir_of and v[0] is None for k, v in ent.items()):
        todo = []; seen = set(changed_pk)
    else:
        seen = set(changed_pk); todo = list(changed_pk)
    while todo:
        x = todo.pop()
        for r in rev.get(x, ()):
            if r not in seen: seen.add(r); todo.append(r)
    lockchg = {n for n in seen if n in dir_of}
changed = set()
for f in files:
    for d,n in name_of.items():
        if f.startswith(d+'/'): changed.add(n)
aff = set(dir_of) if glob else (set(changed) | lockchg)
todo = list(aff) if '--transitive' in sys.argv else []
while todo:
    x = todo.pop()
    for r in rdeps.get(x,()):
        if r not in aff: aff.add(r); todo.append(r)
# XO 1 Dec 02:5xZ + 03:1xZ (Captain single-server ruling: no cluster walks, repros or tests): out of per-PR selection; --all (backstop sweep) keeps them. api[cluster-mode] baseline = 27 fails (rr/baseline-api-cluster-mode.txt); only a NEW fail counts.
PER_PR_EXCLUDE = {'cluster-crates[cluster-mode]', 'sample_project-api[cluster-mode]'}
# L9 2 Dec (L6 ask): a row whose crate is not a backend workspace member AT THE HEAD (e.g. sampleci-agent on main) cannot run
# ("cannot specify features for packages outside of workspace"): skip it and say so (SKIP-NOT-MEMBER), never silently.
import fnmatch
try:
    ws = tomllib.loads(git('show', f'{head}:backend/Cargo.toml')).get('workspace', {})
    bdirs = [d[len('backend/'):] for d in name_of if d.startswith('backend/')]
    mem = {d for pat in ws.get('members', []) for d in bdirs if fnmatch.fnmatch(d, pat)} - {d for pat in ws.get('exclude', []) for d in bdirs if fnmatch.fnmatch(d, pat)}
    members = {name_of['backend/' + d] for d in mem}
except Exception:
    members = None   # unreadable workspace: filter nothing (old behaviour)
skipped = []
rows = []
for line in open(os.path.join(os.path.dirname(os.path.abspath(__file__)),'gated-rows.tsv')):
    if line.startswith('#') or not line.strip(): continue
    crates, label, cmd = line.rstrip('\n').split('\t')
    if label in PER_PR_EXCLUDE and '--all' not in sys.argv: continue
    if set(crates.split(',')) & aff or (mig and '--mig-all' in sys.argv and '$TL' in cmd):
        cs = set(crates.split(','))
        own_ws = '--manifest-path' in cmd and cs <= set(dir_of)   # its own workspace (tools/sampleci-ner-sidecar): membership n/a
        if members is not None and not own_ws and not cs <= members: skipped.append(label); continue
        rows.append((label, cmd))
if '--labels' in sys.argv:
    print(f'GATED files={len(files)} changed_crates={sorted(changed)} lock_crates={sorted(lockchg - changed)} migrations={mig} global={glob} rows={len(rows)}')
    for l,_ in rows: print('  ', l)
    for l in skipped: print('SKIP-NOT-MEMBER', l)
else:
    for l in skipped: print('SKIP-NOT-MEMBER', l, file=sys.stderr)
    for l,c in rows: print(f'T:{l}|{c}')
