#!/usr/bin/env python3
# Proof for the int port of #86328/#86324: on int before the port, check-anchors is a prose trigger that fires on any
# cited source change and /commit-pull-push runs fix-anchors --apply; after it, check-anchors fires only on its own
# tooling (manifest semantics: fnmatchcase, any pattern) and the command no longer runs --apply. rc 0 = all arms hold.
import subprocess, sys, fnmatch
clone, before, after = sys.argv[1:4]
def show(r, p): return subprocess.run(['git','-C',clone,'show',f'{r}:{p}'],capture_output=True,text=True,check=True).stdout
def row(r):
    for l in show(r,'scripts/local-gates.tsv').splitlines():
        c = l.split('\t')
        if c[0] == 'Documentation/verification/check-anchors.py': return c
def fires(c, path):
    w = c[2]
    if not w.startswith('glob:'): return None
    pats = [p.strip() for p in w[5:].split(',')]
    return any(fnmatch.fnmatchcase(path, p) for p in pats if not p.startswith('!')) and not any(fnmatch.fnmatchcase(path, p[1:]) for p in pats if p.startswith('!'))
fails = 0
def check(ok, what):
    global fails; print(('PASS ' if ok else 'FAIL ') + what); fails += 0 if ok else 1
b, a = row(before), row(after)
check(b is not None and not b[2].startswith('glob:'), 'before: check-anchors is a prose trigger (fires on any cited source change)')
check(a is not None and a[1] == 'triggered' and a[2].startswith('glob:'), 'after: check-anchors is a glob: triggered row')
for p in ('backend/crates/sample_project-api/src/lib.rs', 'Documentation/verification/modules/16-s3-wire-config/05-rest-e2e-test-plan.md', '.claude/skills/sample_projectApi/EndpointReference.md'):
    check(fires(a, p) is False, f'after: a change to {p} does NOT fire check-anchors')
for p in ('Documentation/verification/check-anchors.py', 'Documentation/verification/fix-anchors.py'):
    check(fires(a, p) is True, f'after: a change to {p} fires check-anchors')
cb, ca = show(before, '.claude/commands/commit-pull-push.md'), show(after, '.claude/commands/commit-pull-push.md')
check('fix-anchors.py --apply > /tmp/fix-anchors.out' in cb, 'before: /commit-pull-push runs fix-anchors.py --apply')
check('fix-anchors.py --apply >' not in ca and '--apply | tail' not in ca and 'anchors n/a (at the cut)' in ca, 'after: /commit-pull-push runs no fix-anchors --apply and prints anchors n/a (at the cut)')
lr = show(after, '.claude/skills/BuildTrain/LaneRules.md')
check('re-point' in lr and 'integration' in lr, 'after: LaneRules.md (citations at the cut; main and integration) is on the branch')
print(f'ANCHPORT-PROOF {"PASS" if not fails else "FAIL"} failed={fails}'); sys.exit(1 if fails else 0)
