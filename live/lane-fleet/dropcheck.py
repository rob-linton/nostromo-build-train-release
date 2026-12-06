# dropcheck.py <ref> <commit>...: for each commit, every added line (stripped, len>=12) must appear in <ref>'s copy of that file.
import subprocess, sys
ref = sys.argv[1]
def git(*a): return subprocess.run(['git', *a], capture_output=True, text=True).stdout
for c in sys.argv[2:]:
    cur = None; added = {}
    for l in git('show', '--format=', '--unified=0', c).splitlines():
        if l.startswith('+++ '): cur = l[6:] if l.startswith('+++ b/') else None
        elif l.startswith('+') and cur:
            s = l[1:].strip()
            if len(s) >= 12: added.setdefault(cur, []).append(s)
    tot = miss = 0; missing = []
    for f, lines in added.items():
        body = git('show', f'{ref}:{f}')
        norm = set(x.strip() for x in body.splitlines())
        for s in lines:
            tot += 1
            if s not in norm: miss += 1; missing.append((f, s))
    title = git('log', '-1', '--format=%s', c)[:70]
    print(f"{c[:8]} {title} :: added {tot}, on main {tot-miss}, MISSING {miss}")
    files = {}
    for f, s in missing: files[f] = files.get(f, 0) + 1
    for f, n in sorted(files.items(), key=lambda x: -x[1])[:6]: print(f"     {n:4d} {f}")
