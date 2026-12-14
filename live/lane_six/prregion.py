#!/usr/bin/env python3
# prregion.py <repo> <mb> <head> <full.diff> <strip-dir-or-''> <out.diff>
# Apply a whole-file formatter diff to a scratch worktree at <head>, re-cut it -U0, keep only hunks
# whose pre-format (= head) line span overlaps a line the PR adds or changes (git diff -U0 mb head).
# Prints KEEP/DROP per hunk and a summary; proves the result applies with --unidiff-zero on a clean head.
import os, re, subprocess, sys, tempfile
repo, mb, head, full, sub, out = sys.argv[1:]
def g(*a, cwd=repo, check=True, inp=None):
    return subprocess.run(['git', *a], cwd=cwd, check=check, text=True, capture_output=True, input=inp)
wt = tempfile.mkdtemp(prefix='l6-prr-'); os.rmdir(wt)
g('worktree', 'add', '-q', '--detach', wt, head)
try:
    d = ['--directory=' + sub] if sub else []
    g('apply', *d, full, cwd=wt)
    u0 = g('diff', '-U0', cwd=wt).stdout
    files = sorted(set(re.findall(r'^\+\+\+ b/(.+)$', u0, re.M)))
    pr = {}
    for f in files:
        for m in re.finditer(r'^@@ -\S+ \+(\d+)(?:,(\d+))? @@', g('diff', '-U0', mb, head, '--', f).stdout, re.M):
            s = int(m.group(1)); n = int(m.group(2) if m.group(2) is not None else 1)
            pr.setdefault(f, []).append((s, s + max(n, 1) - 1))
    res = []; cur = None; keep = drop = 0; hdr = []
    for l in u0.splitlines(keepends=True):
        if l.startswith('diff --git'):
            hdr = [l]; cur = None; continue
        if l.startswith(('index ', '--- ', '+++ ')) and cur is None:
            hdr.append(l)
            if l.startswith('+++ '): f = l[6:].rstrip('\n')
            continue
        m = re.match(r'@@ -(\d+)(?:,(\d+))? ', l)
        if m:
            s = int(m.group(1)); n = int(m.group(2) if m.group(2) is not None else 1); e = s + max(n, 1) - 1
            hit = any(s <= b and e >= a for a, b in pr.get(f, []))
            print(('KEEP ' if hit else 'DROP ') + f'{f}:{s}-{e}')
            if hit:
                keep += 1
                if hdr: res.extend(hdr); hdr = []
            else: drop += 1
            cur = hit;
            if hit: res.append(l)
            continue
        if cur: res.append(l)
    open(out, 'w').write(''.join(res))
    g('checkout', '-q', '--', '.', cwd=wt)
    ok = g('apply', '--check', '--unidiff-zero', out, cwd=wt, check=False).returncode if keep else 0
    print(f'PRREGION keep={keep} drop={drop} apply_check_rc={ok} out={out}')
finally:
    g('worktree', 'remove', '--force', wt, check=False)
