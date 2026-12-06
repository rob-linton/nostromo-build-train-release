#!/bin/bash
# test-docs-md-only.sh (XO 3 Dec 02:5xZ, Captain): a docs/**.md-only PR needs no TREE-EQ/union (UNION-NOTHING = nothing to
# compile); every other docs bar stays. Signer half (docs_reasons) and loop half (automerge.sh DMD branch), both ways.
set -u; SIGNER=${SIGNER:-/var/tmp/lane-nine/autosign-l9.py}; AM=${AM:-/var/tmp/example-lane/rr/automerge.sh}; bad=0
python3 -I - "$SIGNER" <<'PY' || bad=1
import importlib.util, sys
spec = importlib.util.spec_from_file_location('a', sys.argv[1]); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
b = 0
def ok(n, c):
    global b; print(('PASS ' if c else 'FAIL ') + n); b += not c
A = {m.ANCHORS_KEY: 0}; DL = 'DOCLINKS #1 abc broken=0 (main 1) ok'
D = ['docs/admin-manual/src/a.md', 'docs/user-manual/src/b.md']
ok('docs/**.md only, not TREE-EQ, union NONE -> no D: reason', m.docs_reasons(D, A, DL, 't1', 't2', 'NONE') == [])
ok('Documentation/*.md (not docs/) not TREE-EQ -> still needs TREE-EQ/union', any('not TREE-EQ' in w for w in m.docs_reasons(['Documentation/x.md'], A, DL, 't1', 't2', 'NONE')))
ok('docs/ png beside the md -> still needs TREE-EQ/union', any('not TREE-EQ' in w for w in m.docs_reasons(D + ['docs/x.png'], A, DL, 't1', 't2', 'NONE')))
ok('.claude skill md -> still needs TREE-EQ/union', any('not TREE-EQ' in w for w in m.docs_reasons(['.claude/skills/X/SKILL.md'], A, DL, 't1', 't2', 'NONE')))
ok('docs/**.md but doc-links broken -> refused', any(w.startswith('D: doc-links') for w in m.docs_reasons(D, A, 'DOCLINKS #1 abc broken=3 (main 1) WORSE', 't1', 't2', 'NONE')))
ok('docs/**.md but check-anchors not 0 -> refused', any('check-anchors' in w for w in m.docs_reasons(D, {m.ANCHORS_KEY: 1}, DL, 't1', 't2', 'NONE')))
ok('docs/**.md but merge conflicts (no merge tree) -> refused', any('cannot compute the merge tree' in w for w in m.docs_reasons(D, A, DL, 't1', '', 'NONE')))
ok('empty file list is not docs-md-only', not m.docs_md_only([]))
sys.exit(1 if b else 0)
PY
# loop half: run automerge.sh's DMD expression on real history: #84735 (docs/**.md only) and #85202 (workflow)
G=/home/reviewer/src/sample_project6; expr=$(grep -E '^DMD=0;' "$AM" | head -n 1)
[ -n "$expr" ] || { echo "FAIL automerge.sh has no DMD line"; bad=1; }
dmd() { local BF=$1 H=$2 P=x; local DMD; GOK=$3; eval "$(echo "$expr" | sed "s|/var/tmp/example-lane/gated-ok/\$H|$GOK|")"; echo $DMD; }
T=$(mktemp); echo "   DOCS-ONLY path (XO 2 Dec (a)): DOCLINKS ok" > $T; E=$(mktemp)
cd $G
r=$(dmd 9f88ea87fe 490b821230 $T); [ "$r" = 1 ] && echo "PASS loop: #84735's docs/**.md diff with a docs receipt -> DMD=1" || { echo "FAIL loop: #84735 DMD=$r"; bad=1; }
r=$(dmd 490b821230^ 490b821230 $E); [ "$r" = 0 ] && echo "PASS loop: same diff, receipt without the docs-path note -> DMD=0" || { echo "FAIL loop: no-note DMD=$r"; bad=1; }
r=$(dmd 6cda6f2342 60e1a8ebf3 $T); [ "$r" = 0 ] && echo "PASS loop: #85202 (.github workflow) -> DMD=0" || { echo "FAIL loop: #85202 DMD=$r"; bad=1; }
rm -f $T $E
[ $bad = 0 ] && echo "TEST-DOCS-MD-ONLY: PASS" || echo "TEST-DOCS-MD-ONLY: FAIL"; exit $bad
