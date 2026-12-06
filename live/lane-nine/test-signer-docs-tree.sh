#!/bin/bash
# test-signer-docs-tree.sh: XO 2 Dec MAJOR. docs_path() must compute THIS head's merge tree and read the union status of THAT
# tree only. Scratch repo: main moves after two docs PRs branch (neither is TREE-EQ); union PASS exists only for PR A's
# merge tree. A signs, B refuses; distinct trees; the suspension marker refuses both. SIGNER overrides the module. Exit 0 = PASS.
set -u; A=${SIGNER:-/var/tmp/lane-nine/autosign-l9.py}; T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
g(){ git -C $T/r -c user.name=t -c user.email=t@t "$@"; }
mkdir -p $T/r/docs $T/union $T/rr; git -C $T/r init -q -b main; echo a > $T/r/docs/x.md; echo c > $T/r/code.rs; g add -A; g commit -qm base
g checkout -qb a; echo A >> $T/r/docs/a.md; g add -A; g commit -qm a; HA=$(g rev-parse HEAD)
g checkout -q main; g checkout -qb b; mkdir -p $T/r/Documentation; echo B >> $T/r/Documentation/b.md;   # L6 3 Dec: Documentation/, not docs/**.md (XO docs-md-only rule needs no union)
 g add -A; g commit -qm b; HB=$(g rev-parse HEAD)
g checkout -q main; echo moved >> $T/r/code.rs; g add -A; g commit -qm main-moves
g checkout -qb c; echo C >> $T/r/docs/c.md; echo x > $T/r/tool.sh; g add -A; g commit -qm c; HC=$(g rev-parse HEAD)
g checkout -q main; g checkout -qb d; echo D >> $T/r/docs/d.md; g add -A; g commit -qm d; HD=$(g rev-parse HEAD)
g checkout -q main; g merge -q --squash $HD; g commit -qm squash-d   # d is now merged into main (squash): main+d == main
TA=$(g merge-tree --write-tree main $HA | head -n 1); TB=$(g merge-tree --write-tree main $HB | head -n 1)
echo "PASS l9union-a" > $T/union/$TA
printf '#!/bin/bash\ncat %s/union/"$1" 2>/dev/null || echo NONE\n' "$T" > $T/us.sh
printf '#!/bin/bash\necho "DOCLINKS #${1%%%%:*} ${1#*:} broken=0 (main 0) ok"\n' > $T/dl.sh
python3 -I - "$A" "$T" "$HA" "$HB" "$TA" "$TB" "$HC" "$HD" <<'PY'
import importlib.util, sys
spec = importlib.util.spec_from_file_location('a', sys.argv[1]); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
T, HA, HB, TA, TB, HC, HD = sys.argv[2:]; m.RR = T + '/rr'; G = T + '/r'; bad = 0
rows = [{'key': m.ANCHORS_KEY, 'rc': 0}]
def ok(n, c):
    global bad; print(('PASS ' if c else 'FAIL ') + n); bad += not c
def run(p, H): return m.docs_path(G, 'main', H, p, rows, doclinks_cmd=['bash', T + '/dl.sh'], union_status_cmd=['bash', T + '/us.sh'])
ok('the two PRs have distinct merge trees', TA != TB)
da, wa, na = run('1', HA); db, wb, nb = run('2', HB)
ok('PR A docs-only, its own tree has a union PASS -> signs (no D: reason)', da and wa == [] and f'merge tree {TA[:8]}' in na)
ok('PR B docs-only, its own tree has NO union -> refused, and it read ITS tree (not A\'s PASS)', db and any('not TREE-EQ and no union PASS on merge tree ' + TB[:8] in w for w in wb) and f'merge tree {TB[:8]}' in nb)
dc, wc, _ = run('3', HC)
ok('a head adding a non-allowlisted file (tool.sh) is NOT docs-only (the docs path never signs it)', not dc)
dd, wd, nd = run('4', HD)
ok('a head already squash-merged into main: merge tree == base tree -> refused', dd and any('equals the base tree' in w for w in wd))
open(T + '/rr/DOCS-PATH-SUSPENDED', 'w').write('x\n'); da2, wa2, _ = run('1', HA)
ok('suspension marker -> even PR A refuses', any('SUSPENDED' in w for w in wa2))
sys.exit(1 if bad else 0)
PY
r=$?; [ $r = 0 ] && echo TEST-SIGNER-DOCS-TREE PASS || echo TEST-SIGNER-DOCS-TREE FAIL; exit $r
