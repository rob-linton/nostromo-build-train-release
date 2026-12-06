#!/bin/bash
# test-route-b.sh: route B (observer ruling 3 Dec) for check-consumer-workspaces-test ONLY. The XO's four cases:
#   1. head row = the euid-0 CANNOT-TELL text, #85195 merged (ancestor of the base), union "== rc=0 T:check-consumer-
#      workspaces-test" -> the signer defers (receipt line) and the merge loop's union check says CWT-OK (merges);
#   2. the same, but the union has no T:check-consumer-workspaces-test step -> CWT-REFUSE;
#   3. a different rc 2 text (or rc, extra CANNOT-TELL, final line, bad, src) -> head failure (R: reason), no deferral;
#   4. #85195 not merged / not an ancestor -> refused.
# The head row is the REAL step block of gr15169-1b47c539-k (rr/fixtures/cwt-euid0-step.txt), read through collect().
# SIGNER= CWTCHK= AUTOMERGE= override the files under test (mutant runs). Exit 0 = PASS.
set -u; T=$(mktemp -d); trap 'rm -rf "$T"' EXIT; RR=/var/tmp/example-lane/rr; bad=0
SIGNER=${SIGNER:-/var/tmp/lane-nine/autosign-l9.py}; CWTCHK=${CWTCHK:-$RR/union-cwt-check.sh}; AM=${AUTOMERGE:-$RR/automerge.sh}
ok() { if [ "$2" = 1 ]; then echo "PASS $1"; else echo "FAIL $1"; bad=1; fi; }
cp "$SIGNER" $T/sig.py; D=$T/home/demo/detached; mkdir -p $D; B=$RR/fixtures/cwt-euid0-step.txt
mk() { { echo "REMOTE-RUN START host=x sha=$1"; cat; echo "DETACHED-END rc=2 utc=x"; } > $D/gr-$1-k.log; }
mk aaaa0001 < $B
sed 's/render_dir_group_writable_chmods_dir_0770 requires euid 0/some_other_test requires network/' $B | mk aaaa0002
sed 's/^== rc=2 /== rc=1 /; s/ rc=2 src=repo/ rc=1 src=repo/' $B | mk aaaa0003
sed 's/ bad=0 / bad=1 /' $B | mk aaaa0004
awk '{print} /CANNOT-TELL: render_dir_group_writable_chmods_dir_0770/{print "      CANNOT-TELL: another_test requires euid 0 (x). PRECONDITION ABSENT"}' $B | mk aaaa0005
grep -v 'this into a real verdict\.' $B | mk aaaa0006
sed 's/ src=repo / src=modified /' $B | mk aaaa0007
# L6 2 Dec: the CURRENT output form (test name and CANNOT-TELL on one line), real block of cover15262sg8372-aceb654b-w
B2=$RR/fixtures/cwt-euid0-step-v2.txt
mk aaaa0008 < $B2
sed 's/render_dir_group_writable_chmods_dir_0770 requires euid 0/some_other_test requires network/' $B2 | mk aaaa0009
awk '{print} /\.\.\. CANNOT-TELL: render_dir_group_writable_chmods_dir_0770/{print "      test x::another_test ... CANNOT-TELL: another_test requires euid 0 (x). PRECONDITION ABSENT"}' $B2 | mk aaaa0010
# git: fix commit F, main M (child of F), sibling S (not containing F)
R=$T/g; git init -q $R; g() { git -C $R -c user.email=x@x -c user.name=x "$@"; }
g commit -q --allow-empty -m root; g commit -q --allow-empty -m fix; F=$(g rev-parse HEAD); g commit -q --allow-empty -m main; M=$(g rev-parse HEAD)
g checkout -q -b side HEAD~2; g commit -q --allow-empty -m side; S=$(g rev-parse HEAD)
HOME=$T/home GR=$R FIX=$F MAIN=$M SIDE=$S python3 -I - $T/sig.py > $T/sig.out 2>&1 <<'PY'
import importlib.util, sys, os, subprocess
spec = importlib.util.spec_from_file_location('a', sys.argv[1]); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
bad = 0
def ok(n, c):
    global bad; print(('PASS ' if c else 'FAIL ') + n); bad += not c
m.sh = lambda cmd, inp=None, t=200: (lambda r: (r.returncode, r.stdout))(subprocess.run(['bash', '-s'], input=inp, capture_output=True, text=True)) if inp is not None else (lambda r: (r.returncode, r.stdout))(subprocess.run(cmd, capture_output=True, text=True))
H = ['aaaa000%d' % i for i in range(1, 10)] + ['aaaa0010']
logs_all = m.collect(H)
K, LAB = m.CWT_KEY, 'T:check-consumer-workspaces-test'
def rv(h):
    logs = {f: v for f, v in logs_all.items() if f'-{h}-' in f}
    rw, newest = m.rows_verdict(logs); return logs, rw, list(m.LAST_DEFER_CWT)
logs, rw, dc = rv('aaaa0001'); ev = next(iter(logs.values())).get('gateev', {}).get(K, {})
ok('collector: real gr15169 step parsed (rc 2, bad 0, src repo, 2 CANNOT-TELL lines)', ev.get('rc') == 2 and ev.get('bad') == 0 and ev.get('src') == 'repo' and len(ev.get('ct', ())) == 2)
ok('case 1: the real euid-0 text is the exact shape', m.cwt_euid0_only(ev))
ok('case 1: rows_verdict parks it (no R: reason, one parked step)', not any(r.startswith('R:') for r in rw) and len(dc) == 1 and dc[0][0] == LAB and dc[0][1] == 2)
os.environ  # git oracle for #85195 in the base
m.G = os.environ['GR']
ok('case 1: fix commit is an ancestor of main -> in base', m.cwt_fix_in_base(os.environ['MAIN'], mc=os.environ['FIX']))
kind, txt = m.cwt_defer_decision(dc, True)
logs8, rw8, dc8 = rv('aaaa0008'); ev8 = next(iter(logs8.values())).get('gateev', {}).get(K, {})
ok('current form: real cover15262sg8372 step parsed (rc 2, bad 0, src repo, 2 CANNOT-TELL lines, test line normalised)', ev8.get('rc') == 2 and ev8.get('bad') == 0 and ev8.get('src') == 'repo' and len(ev8.get('ct', ())) == 2 and any(c.startswith(m.CWT_TEST) for c in ev8.get('ct', ())))
ok('current form: exact shape, parked (no R: reason, one parked step)', m.cwt_euid0_only(ev8) and not any(r.startswith('R:') for r in rw8) and len(dc8) == 1 and dc8[0][0] == LAB and dc8[0][1] == 2)
ok('case 1: decision = defer, receipt line starts DEFERRED-TO-UNION: check-consumer-workspaces-test', kind == 'defer' and txt.startswith('DEFERRED-TO-UNION: check-consumer-workspaces-test '))
open(os.environ['HOME'] + '/receipt', 'w').write('SIGNED x\n' + ''.join(f'   {x}\n' for x in [txt]))   # the signer's receipt format
for h, what in [('aaaa0002', 'another test named'), ('aaaa0003', 'rc 1 with the same text'), ('aaaa0004', 'bad=1'),
                ('aaaa0005', 'an extra CANNOT-TELL test line'), ('aaaa0006', 'a different final line'), ('aaaa0007', 'src=modified'),
                ('aaaa0009', 'current form, another test named'), ('aaaa0010', 'current form, an extra inline CANNOT-TELL test line')]:
    logs, rw, dc = rv(h)
    ok(f'case 3: {what} -> head failure (R: {LAB} newest rc=...), not parked', any(r.startswith(f'R: {LAB} newest rc=') for r in rw) and dc == [])
ok('case 4: #85195 not merged (no merge commit) -> not in base', not m.cwt_fix_in_base(os.environ['MAIN'], mc=''))
ok('case 4: fix commit not an ancestor of the base -> not in base', not m.cwt_fix_in_base(os.environ['SIDE'], mc=os.environ['FIX']))
kind, txt = m.cwt_defer_decision([(LAB, 2, 'gr-aaaa0001-k.log')], False)
ok('case 4: decision = refuse with an R: reason', kind == 'refuse' and txt.startswith(f'R: {LAB} rc=2 '))
# XO ruling 2 Dec 06:0xZ: the fix is in base when #85195 OR #85212 is MERGED with its merge commit an ancestor of the base
F, MN, SD = os.environ['FIX'], os.environ['MAIN'], os.environ['SIDE']; seen = []
def lk(d): return lambda n: (seen.append(n), d.get(n, ''))[1]
ok('case 5: the fix PR set is exactly (15195, 15212, 15146) (XO 6 Dec: #85146 = 35928ed4 on integration)', tuple(getattr(m, 'CWT_FIX_PRS', ())) == (15195, 15212, 15146))
ok('case 5: neither merged -> not in base -> refuse', not m.cwt_fix_in_base(MN, lookup=lk({})) and sorted(set(seen)) == [15146, 15195, 15212] and m.cwt_defer_decision([(LAB, 2, 'x.log')], m.cwt_fix_in_base(MN, lookup=lk({})))[0] == 'refuse')
ok('case 6: #85212 merged (merge commit an ancestor of main), #85195 open -> in base -> defer (route B)', m.cwt_fix_in_base(MN, lookup=lk({15212: F})) and m.cwt_defer_decision([(LAB, 2, 'x.log')], m.cwt_fix_in_base(MN, lookup=lk({15212: F})))[0] == 'defer')
ok('case 7: #85195 merged alone -> in base', m.cwt_fix_in_base(MN, lookup=lk({15195: F})))
ok('case 7: #85212 merged but its merge commit is not an ancestor of the base -> not in base', not m.cwt_fix_in_base(MN, lookup=lk({15212: SD})))
ok('case 7: the receipt names both PRs', '#85195 or #85212' in m.cwt_defer_decision([(LAB, 2, 'x.log')], True)[1])
# L6 2 Dec: the real merge-commit lookup (no injection) must name the repo; the signer runs from a non-git cwd and a bare
# gh pr view there returns nothing, so route B always refused. Static check of the call plus a run from a non-git cwd with gh stubbed.
ok('real lookup passes --repo REPO to gh (works outside a git checkout)', "'gh', 'pr', 'view', str(n), '--repo', REPO," in open(sys.argv[1]).read())
_calls = []; _sh0 = m.sh
m.sh = lambda cmd, inp=None, t=200: (_calls.append(cmd), (0, os.environ['FIX'] + '\n'))[1] if cmd[:2] == ['gh', 'pr'] else _sh0(cmd, inp, t)
m._CWT_FIX_MC.clear(); _r = m.cwt_fix_in_base(os.environ['MAIN']); m.sh = _sh0; m._CWT_FIX_MC.clear()
ok('real lookup: gh called with --repo for each fix PR, merged fix in base -> True', _r and len(_calls) >= 1 and all('--repo' in c for c in _calls))
ok('rule is CWT-only: a check-tests-lane / bin-target step never uses it', not m.cwt_euid0_only(dict(ev, script='scripts/check-bin-target-tests.sh')) and not m.cwt_euid0_only(dict(ev, script='scripts/check-tests-lane.sh')))
src = open(sys.argv[1]).read()
ok('per-PR loop routes the parked step through cwt_defer_decision (ignored on defer, why on refuse)', "kind, txt = cwt_defer_decision(deferc, frc == 0 and cwt_fix_in_base(f'refs/l9s/base-{p}'))" in src and "(ignored if kind == 'defer' else why).append(txt)" in src)
ok('news loop leaves the CWT NOT-RUN/CB arm step to the route B decision only when a step is parked', "if k == CWT_KEY and deferc and (rc == 'NOT-RUN' or cat == 'CB'):" in src)
sys.exit(1 if bad else 0)
PY
r=$?; cat $T/sig.out; [ $r = 0 ] || bad=1
ok "automerge: the receipt line written by the signer matches its marker grep" $(grep -q '^ *DEFERRED-TO-UNION: check-consumer-workspaces-test' $T/home/demo && echo 1 || echo 0)
ok "automerge: a marked receipt forces the union path even when TREE-EQ, and calls union-cwt-check on PASS" $(grep -qF 'if [ "$HT" != "$CT" ] || [ $CWTD = 1 ]; then' $AM && grep -qF 'cw=$(bash $RR/union-cwt-check.sh "$CT"' $AM && echo 1 || echo 0)
# union check: fake union dir + poll
U=$T/union; mkdir -p $U; printf '#!/bin/bash\ncat %s/u-$1.log 2>/dev/null\n' "$T" > $T/poll.sh
printf '== rc=0 C:check\n== rc=0 T:check-consumer-workspaces-test\nDETACHED-END rc=0\n' > $T/u-tagok.log
printf '== rc=0 C:check\nDETACHED-END rc=0\n' > $T/u-tagno.log
printf '== rc=0 C:check\n== rc=2 T:check-consumer-workspaces-test\nDETACHED-END rc=2\n' > $T/u-tagred.log
printf '== rc=0 T:check-consumer-workspaces-test\n' > $T/u-tagrun.log
echo "PASS tagok" > $U/t1; echo "PASS tagno" > $U/t2; echo "PASS tagred" > $U/t3; echo "PENDING tagok x" > $U/t4; echo "PASS tagrun" > $U/t6
cw() { UNION_DIR=$U UNION_POLL=$T/poll.sh bash "$CWTCHK" "$1" 2>&1 | tail -n 1; }
ok "case 1: union PASS with == rc=0 T:check-consumer-workspaces-test -> CWT-OK (merges)" $(cw t1 | grep -q '^CWT-OK' && echo 1 || echo 0)
ok "case 2: union PASS but no T:check-consumer-workspaces-test step -> CWT-REFUSE" $(cw t2 | grep -q '^CWT-REFUSE.*has no T:check-consumer-workspaces-test step' && echo 1 || echo 0)
ok "union step red -> CWT-REFUSE" $(cw t3 | grep -q '^CWT-REFUSE.*red step' && echo 1 || echo 0)
ok "union PENDING -> CWT-REFUSE" $(cw t4 | grep -q '^CWT-REFUSE.*not PASS' && echo 1 || echo 0)
ok "no union status -> CWT-REFUSE" $(cw t5 | grep -q '^CWT-REFUSE no union status' && echo 1 || echo 0)
ok "union log not finished (no DETACHED-END) -> CWT-REFUSE" $(cw t6 | grep -q '^CWT-REFUSE cannot read' && echo 1 || echo 0)
[ $bad = 0 ] && echo "TEST-ROUTE-B: PASS" || echo "TEST-ROUTE-B: FAIL"; exit $bad
