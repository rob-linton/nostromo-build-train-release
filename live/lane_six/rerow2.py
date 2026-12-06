#!/usr/bin/env python3
# rerow2.py <PR> <oldhead40> <newhead40> <base-branch> <tagpfx> <gatedsfx> <armsfx> <out> <note> <src>... (L6 7 Dec 19:5xZ)
# Re-row a PR at a fast-forward/new head from its earlier launchers: keeps that PR's rowsr/rows/gated blocks and hand gate rows
# (continuations kept) whose head is the old head (literal or via H=), rewrites old->new head and the gated merge-base to the
# new one, drops generated g9Nx rows, tl rows and arms, adds gen-gaterows' rows at the new head (no tl) and one arm.
# Variable lines FA= FEAT= F= GP?= EF= are copied once. Header = first 27 lines of postcut-rows-541.sh.
import sys, subprocess, re
pr, old, new, base, pfx, gsfx, armsfx, out, note = sys.argv[1:10]; srcs = sys.argv[10:]
C = '/home/reviewer/src/sample_project6'
git = lambda *a: subprocess.run(['git', '-C', C, *a], capture_output=True, text=True, check=True).stdout.strip()
mb = git('merge-base', new, 'origin/' + base)
hdr = open('/tmp/lane_six/postcut-rows-541.sh').read().split('\n')[:27]
vars_, keep, seen = [], [], set()
for s in srcs:
    L = open(s).read().split('\n')[27:]
    H = None; i = 0
    while i < len(L):
        l = L[i]; m = re.match(r'^H=([0-9a-f]{40})', l)
        if m: H = m.group(1)
        if re.match(r'^(FA|FEAT|F|GPA|GPB|GPC|EF|FLP|HCP|TLI)=', l) and l not in vars_: vars_.append(l)
        blk = [l]
        while blk[-1].rstrip().endswith('\\') and i + 1 < len(L): i += 1; blk.append(L[i])
        head = blk[0]
        isrow = re.match(r'^(L6_GATED_MODE=\S+ )?(rowsr|rows|gated) %s ' % pr, head) or re.match(r'^L6_GATEROW_CMDLINE=1 L6_GATEROW_ROOT_CWD=1 gate %s ' % pr, head)
        if isrow:
            hv = '$H' in head.split()[2:4] or ' $H ' in head
            onold = (old in head) or (hv and H == old)
            gen = re.search(r' %sg9[0-9]+x%s ' % (pfx, pr), head) or re.search(r' [a-z0-9]+tl%s[a-z]* 1 "scripts/check-tests-lane.sh"' % pr, head)
            if onold and not gen:
                txt = '\n'.join(blk).replace(old, '$H') if old in head else '\n'.join(blk)
                txt = re.sub(r'^((?:L6_GATED_MODE=\S+ )?gated %s \$H) \S+ ' % pr, r'\1 $MB ', txt)
                txt = re.sub(r"(gated %s \$H \$MB '[^']*'|gated %s \$H \$MB \"[^\"]*\") \S+$" % (pr, pr), r'\1 ' + gsfx, txt, flags=re.M)
                k = txt.split('\n')[0]
                if k not in seen: seen.add(k); keep.append(txt)
        i += 1
g = subprocess.run(['python3', '/tmp/lane_six/gen-gaterows.py', pr, new, pfx, C, base], capture_output=True, text=True).stdout.split('\n')
g = [x.replace(new, '$H') for x in g if x.startswith('L6_GATEROW_CMDLINE=1 L6_GATEROW_ROOT_CWD=1 gate %s ' % pr)]
ktags = set(re.findall(r'(?:rowsr|rows|gate) %s \$H (\S+) ' % pr, '\n'.join(keep)))
gk = []
for x in g:   # a kept hand row with the same tag wins only when it IS a gate row; a rowsr/rows tag clash renames the generated row
    t = x.split()[5]
    if t not in ktags: gk.append(x); continue
    if re.search(r'^L6_GATEROW_CMDLINE=1 L6_GATEROW_ROOT_CWD=1 gate %s \$H %s ' % (pr, t), '\n'.join(keep), re.M): continue
    gk.append(x.replace(' %s ' % t, ' %s ' % re.sub(r'tg(\d+)$', r'wg\1', t), 1))
g = gk
kgates = [set(m.group(1).split()) for m in re.finditer(r'^L6_GATEROW_CMDLINE=1 L6_GATEROW_ROOT_CWD=1 gate %s \$H \S+ \d+ "([^"]*)"' % pr, '\n'.join(keep), re.M)]
def covered(x):
    m = re.search(r' \d+ "([^"]*)"$', x)
    return bool(m) and any(set(m.group(1).split()) <= k for k in kgates)
g = [x for x in g if not covered(x)]   # every gate already in one kept row = no second run
body = ['# %s (L6 rerow2): %s' % (out.split('/')[-1], note), '# #%s %s -> %s (base %s, mb %s); sources: %s' % (pr, old[:8], new[:8], base, mb[:8], ' '.join(x.split('/')[-1] for x in srcs))]
body += vars_ + ['H=%s; MB=%s' % (new, mb)] + keep + g
body += ['okhead %s $H arm && { systemd-run --user --unit l6-arm-%s -p RuntimeMaxSec=infinity /usr/bin/bash -c "bash /tmp/lane_six/arm-first-seq-noc.sh %s:$H > /tmp/lane_six/arm-%s.out 2>&1" 2>&1 | tail -n 1; echo "ARM-PLACED #%s $(date -u +%%TZ)"; }' % (pr, armsfx, pr, armsfx, pr),
         'echo "%s-END $(date -u +%%TZ)"' % out.split('/')[-1].upper().replace('.SH', '')]
open(out, 'w').write('\n'.join(hdr + body) + '\n')
print('wrote %s: %d kept blocks, %d gate rows, mb %s' % (out, len(keep), len(g), mb[:8]))
