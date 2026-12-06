#!/usr/bin/env python3
# L6 1 Dec: print "<H40>\t<launch cmd without L6_SLOT>" for a queued gated<SFX>-<sha8>-<slot> tag, rebuilt from rr/wcmd/*.txt. Exit 1 if not exactly one source line.
import re, sys, glob, subprocess
tag = sys.argv[1]
m = re.fullmatch(r'gated(\w+?)-([0-9a-f]{8})-([a-z0-9]{1,2})', tag)
if not m: sys.exit("BAD-TAG")
sfx, s8, slot = m.groups()
hits = []
for f in sorted(glob.glob('/var/tmp/example-lane/rr/wcmd/*.txt')):
    for ln in open(f):
        if 'queue-X-gated.sh' in ln and re.search(r'L6_TAGSFX=%s\b' % re.escape(sfx), ln): hits.append((f, ln.strip()))
cands = []
for f, ln in hits:
    base = re.search(r'queue-X-gated\.sh \$H ([0-9a-f]{40})', ln).group(1)
    mode = re.search(r'L6_GATED_MODE=(\S+)', ln); mode = f'L6_GATED_MODE={mode.group(1)} ' if mode else ''
    loop = re.findall(r"'([a-z]):([^']*)'", ln)
    if loop:
        d = dict(loop)
        if slot in d: cands.append((f, f"{mode}L6_GATED_ONLY='{d[slot]}' L6_TAGSFX={sfx} bash queue-X-gated.sh $H {base}"))
    else:
        so = re.search(r"L6_SLOT=([a-z])", ln)
        if so and so.group(1) != slot: continue
        go = re.search(r"L6_GATED_ONLY='([^']*)'", ln); go = f"L6_GATED_ONLY='{go.group(1)}' " if go else ''
        cands.append((f, f"{mode}{go}L6_TAGSFX={sfx} bash queue-X-gated.sh $H {base}"))
import os
uniq = sorted(set(c for _, c in cands))
if len(uniq) > 1 and os.environ.get("L6_NEWEST") == "1":
    newest = max(cands, key=lambda fc: os.path.getmtime(fc[0])); uniq = [newest[1]]
if len(uniq) != 1: sys.exit(f"AMBIGUOUS {len(uniq)} {[f for f,_ in cands]}")
h = subprocess.run(['git', '-C', '/home/reviewer/src/sample_project6', 'rev-parse', s8], capture_output=True, text=True).stdout.strip()
if len(h) != 40: sys.exit("NO-SHA")
print(h + "\t" + uniq[0])
