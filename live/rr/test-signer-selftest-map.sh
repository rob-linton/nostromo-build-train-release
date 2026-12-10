#!/bin/bash
# test-signer-selftest-map.sh (XO 3 Dec GO, #85209): test-build-train / test-build-lock gate rows count with rc 0, repo
# script, exact final line and GATEEV-STRICT sbad == 0 (bad counted only from "  FAIL "/"  NO DATA " lines); every other gate
# keeps the generic bad-word rule. Also runs the REAL collector over a fake row log. SIGNER= overrides. Exit 0 = PASS.
set -u; SIGNER=${SIGNER:-/var/tmp/lane-nine/autosign-l9.py}; SNIP=${SNIP:-/var/tmp/example-lane/rr/l6-gateev.snip}
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT; mkdir -p $T/home/demo/detached $T/backend
# a fake gate-row log built with the REAL snippet: test-build-train output whose ok lines name NO DATA, rc 0
mk() { local G=$1 r=$2 body=$3 o; o=$(mktemp); printf "$body" > $o; (cd $T/backend && G=$G r=$r o=$o eval "$(cat $SNIP)"); rm -f $o; }
{ echo "REMOTE-RUN START host=x"; printf '  ok   ARG (a): a member step is NO DATA for that member alone\n  ok   SKIP path handled\nTEST-BUILD-TRAIN VERDICT=PASS\n'
  mk scripts/test-build-train.sh 0 '  ok   ARG (a): a member step is NO DATA for that member alone\n  ok   SKIP path handled\nTEST-BUILD-TRAIN VERDICT=PASS\n'
  echo "== rc=0 T:test-build-train"
  printf '  ok   S1 holds\ntest-build-lock: all  arms hold\n'; mk scripts/test-build-lock.sh 0 '  ok   S1 holds\ntest-build-lock: all  arms hold\n'
  echo "== rc=0 T:test-build-lock"; echo "DETACHED-END rc=0 utc=x"; } > $T/home/demo/detached/grx-cc61c6f5-q.log
# XO 3 Dec ~22:3xZ (#84954): the REAL test-api-catalogue-cwd gate log (cover14954g22d8-e992346d-5), and three made from it
REAL=${REAL_CWD_LOG:-$(dirname "$0")/real-14954-cwd.log}; [ -s "$REAL" ] || { echo "FAIL no real #84954 gate log at $REAL"; exit 1; }
mkf() { local G=$1 r=$2 f=$3 o; o=$(mktemp); cat "$f" > $o; (cd $T/backend && G=$G r=$r o=$o eval "$(cat $SNIP)"); rm -f $o; }
cwdlog() { # cwdlog <sha8> <rc> <body file>
  { echo "REMOTE-RUN START host=x"; cat "$3"; mkf scripts/test-api-catalogue-cwd.sh $2 "$3"; echo "== rc=$2 T:test-api-catalogue-cwd"; echo "DETACHED-END rc=0 utc=x"; } > $T/home/demo/detached/grx-$1-q.log; }
cwdlog 5316d602 0 "$REAL"                                                                         # (a) the real log, rc 0
{ grep -v '^API-CATALOGUE-CWD' "$REAL"; echo "API-CATALOGUE-CWD VERDICT=FAIL bad=2"; } > $T/b.txt; cwdlog 2ba341fd 1 $T/b.txt   # (b) FAIL line, rc 1
grep -v '^API-CATALOGUE-CWD' "$REAL" > $T/c.txt; cwdlog 5b7f2324 0 $T/c.txt                         # (c) rc 0, no final PASS line
cwdlog 54f8682e 1 "$REAL"                                                                         # (d) PASS line, rc 1
{ cat "$REAL"; echo "trailing output after the verdict"; } > $T/e.txt; cwdlog 4df68cb2 0 $T/e.txt   # (e) PASS line not final
# XO 3 Dec ~23:4xZ (#85230): the REAL test-check-tests-lane.sh output (cover15230gb6e0-22bfee43-1, 73 arms), and four made from it
RT=${REAL_TCTL_LOG:-$(dirname "$0")/real-15230-tctl.log}; [ -s "$RT" ] || { echo "FAIL no real #85230 gate log at $RT"; exit 1; }
tctllog() { # tctllog <sha8> <rc> <body file>
  { echo "REMOTE-RUN START host=x"; cat "$3"; mkf scripts/test-check-tests-lane.sh $2 "$3"; echo "== rc=$2 T:test-check-tests-lane"; echo "DETACHED-END rc=0 utc=x"; } > $T/home/demo/detached/grx-$1-q.log; }
tctllog 39ebea1a 0 "$RT"                                                                                        # (a) the real output, rc 0
{ grep -v '^SELF-TEST PASS' "$RT"; echo "  FAIL  G040 census on the real tree => 1"; echo "SELF-TEST FAIL (1 arm)"; } > $T/tb.txt; tctllog eac0989c 1 $T/tb.txt   # (b) a FAIL arm + FAIL line, rc 1
grep -v '^SELF-TEST PASS' "$RT" > $T/tc.txt; tctllog f23e3c0c 0 $T/tc.txt                                          # (c) rc 0, no final PASS line
tctllog c2b8ee26 1 "$RT"                                                                                        # (d) PASS line, rc 1
{ cat "$RT"; echo "trailing output after the verdict"; } > $T/te.txt; tctllog 1b87e05c 0 $T/te.txt                # (e) PASS line not final
# XO 4 Dec (#85566 C-B, #85562 C-B3): four built-in self-tests, each serving itself. shiplog <sha8> <script> <label> <rc> <body>
SD=${REAL_SHIP_DIR:-$(dirname "$0")}; for b in trainfix-RED trainfix-GREEN shiptrain-GREEN shipmerge-GREEN skillgate-GREEN notice-GREEN; do [ -s "$SD/body-$b.txt" ] || { echo "FAIL no body $SD/body-$b.txt"; exit 1; }; done
shiplog() { { echo "REMOTE-RUN START host=x"; cat "$5"; mkf $2 $4 "$5"; echo "== rc=$4 T:$3"; echo "DETACHED-END rc=0 utc=x"; } > $T/home/demo/detached/grx-$1-q.log; }
shiplog 86d1a607 scripts/train-fix.sh train-fix 1 "$SD/body-trainfix-RED.txt"                                 # the REAL red (no git identity on the host)
shiplog 5aa31a60 scripts/train-fix.sh train-fix 0 "$SD/body-trainfix-GREEN.txt"
shiplog fcccd5b7 scripts/ship-train-only.sh ship-train-only 0 "$SD/body-shiptrain-GREEN.txt"
shiplog b61a3dc5 scripts/ship-merge.sh ship-merge 0 "$SD/body-shipmerge-GREEN.txt"
shiplog 60ff978b scripts/skillgate-hook-selftest.sh skillgate-hook-selftest 0 "$SD/body-skillgate-GREEN.txt"
shiplog b09c6a79 scripts/train-verdict-notice.sh train-verdict-notice 0 "$SD/body-notice-GREEN.txt"
sed '$d' "$SD/body-trainfix-RED.txt" > $T/tf0.txt; shiplog dbc4efa5 scripts/train-fix.sh train-fix 0 $T/tf0.txt                     # rc 0 but no final PASS line
shiplog 33637d74 scripts/ship-merge.sh ship-merge 1 "$SD/body-shipmerge-GREEN.txt"                              # PASS line, rc 1
{ cat "$SD/body-shiptrain-GREEN.txt"; echo "trailing output"; } > $T/st2.txt; shiplog a5335797 scripts/ship-train-only.sh ship-train-only 0 $T/st2.txt   # PASS not final
{ cat "$SD/body-skillgate-GREEN.txt"; echo "  FAIL arm 180 broke"; echo "SKILLGATE-HOOK-SELFTEST rc=0"; } > $T/sk2.txt; shiplog 82eec0dd scripts/skillgate-hook-selftest.sh skillgate-hook-selftest 0 $T/sk2.txt   # a real "  FAIL " line
# XO/observer 13:36 AEDT 8 Dec (#85194): the REAL green of scripts/test-gate-verdict-lines.sh at 43377e0e (run by L9 on a scratch copy,
# stub cargo; checks=26 bad=18 sbad=0), and three made from it: one PASS line dropped (25), a real "  FAIL " line, the FAIL final line + rc 1
RG=${REAL_GVL_LOG:-$(dirname "$0")/real-15194-gvl.log}; [ -s "$RG" ] || { echo "FAIL no real #85194 gate log at $RG"; exit 1; }
gvlog() { shiplog "$1" scripts/test-gate-verdict-lines.sh test-gate-verdict-lines "$2" "$3"; }
gvlog 740e1d74 0 "$RG"
awk '/^  PASS  /&&!d{d=1;next}1' "$RG" > $T/gv25.txt; gvlog e9eb9f66 0 $T/gv25.txt
{ grep -v '^TEST-GATE-VERDICT-LINES' "$RG"; echo "  FAIL  check-tests-lane: an arm broke"; echo "TEST-GATE-VERDICT-LINES: PASS"; } > $T/gvf.txt; gvlog 58b9d701 0 $T/gvf.txt
{ grep -v '^TEST-GATE-VERDICT-LINES' "$RG"; echo "TEST-GATE-VERDICT-LINES: FAIL"; } > $T/gvx.txt; gvlog a826bf7e 1 $T/gvx.txt
python3 -I - "$SIGNER" "$T" <<'PY'
import importlib.util, sys, subprocess, os
spec = importlib.util.spec_from_file_location('a', sys.argv[1]); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
T = sys.argv[2]; bad = 0
def ok(n, c):
    global bad; print(('PASS ' if c else 'FAIL ') + n); bad += not c
if not hasattr(m, 'SELFTEST_STRICT'): print('FAIL signer has no SELFTEST_STRICT'); sys.exit(1)
ge = m.gate_evidence
B = dict(script='scripts/test-build-train.sh', rc=0, src='repo', checks=150, bad=15, last='', tests=0, final='TEST-BUILD-TRAIN VERDICT=PASS', sbad=0)
L = dict(B, script='scripts/test-build-lock.sh', checks=56, bad=0, final='test-build-lock: all  arms hold')
ok('test-build-train: rc 0, exact line, sbad 0, generic bad=15 -> counted', ge(B)[0] > 0)
ok('test-build-lock: "all  arms hold" (empty word) -> counted', ge(L)[0] > 0)
ok('test-build-lock: "all applicable arms hold" -> counted', ge(dict(L, final='test-build-lock: all applicable arms hold'))[0] > 0)
ok('a real "  FAIL " line (sbad 1) -> refused', ge(dict(B, sbad=1))[0] == 0)
ok('no GATEEV-STRICT line (old row) -> refused', ge(dict(B, sbad=None))[0] == 0)
ok('rc 1 -> refused', ge(dict(B, rc=1))[0] == 0)
ok('script modified at the head -> refused', ge(dict(B, src='adhoc'))[0] == 0)
MK = dict(B, script='scripts/buildtrain/rr/test-mkslot.sh', checks=10, bad=0, final='TEST-MKSLOT PASS')
ok('test-mkslot: exact TEST-MKSLOT PASS -> counted; TEST-MKSLOT FAIL -> refused', ge(MK)[0] > 0 and ge(dict(MK, final='TEST-MKSLOT FAIL'))[0] == 0)
ok('FAIL verdict line -> refused', ge(dict(B, final='TEST-BUILD-TRAIN VERDICT=FAIL arms_failed=4'))[0] == 0)
ok('test-build-lock "N failure(s)" line -> refused', ge(dict(L, final='test-build-lock: 2 failure(s)'))[0] == 0)
FS = dict(B, script='scripts/full-surface-classification-lane.sh', checks=0, bad=21, final='LANE-SELFTEST VERDICT=PASS cases=107 failed=0 e2e=26')
ok('lane self-test (#85187): exact PASS line, generic bad=21 -> counted', ge(FS)[0] > 0)
ok('lane self-test: failed=1 -> refused', ge(dict(FS, final='LANE-SELFTEST VERDICT=FAIL cases=107 failed=1 e2e=26'))[0] == 0 and ge(dict(FS, final='LANE-SELFTEST VERDICT=PASS cases=107 failed=1 e2e=26'))[0] == 0)
ok('lane self-test: cases=0 -> refused', ge(dict(FS, final='LANE-SELFTEST VERDICT=PASS cases=0 failed=0 e2e=0'))[0] == 0)
IS = dict(B, script='scripts/test-ci-isolated-test-runner.sh', checks=103, bad=8, final='SELF-TEST PASS (103 arms)')   # real gate15246iso-d3c6c903-j
ok('isolated-runner self-test (#85246): exact PASS line, sbad 0, generic bad=8 (ok lines naming COULD NOT LOOK) -> counted', ge(IS)[0] > 0)
ok('isolated-runner: SELF-TEST FAIL line or a real "  FAIL " line -> refused', ge(dict(IS, final='SELF-TEST FAIL (1 arm(s))'))[0] == 0 and ge(dict(IS, sbad=1))[0] == 0)
ok('isolated-runner: 0 arms, rc 2 (its NO DATA exit) or no GATEEV-STRICT -> refused', ge(dict(IS, final='SELF-TEST PASS (0 arms)'))[0] == 0 and ge(dict(IS, rc=2))[0] == 0 and ge(dict(IS, sbad=None))[0] == 0)
ok('another gate with bad=15 keeps the generic rule -> refused', ge(dict(B, script='scripts/check-share-cap-guard.sh', final='SHARE-CAP-GUARD VERDICT=PASS passed=3 failed=0'))[0] == 0)
CW = dict(B, script='scripts/test-api-catalogue-cwd.sh', checks=6, bad=2, final='API-CATALOGUE-CWD VERDICT=PASS')   # real cover14954g22d8-e992346d-5: rc=0 src=repo checks=6 bad=2 sbad=0
ok('catalogue-cwd (a): rc 0, exact final PASS line, sbad 0, generic bad=2 (planted-RED lines) -> counted', ge(CW)[0] > 0)
ok('catalogue-cwd (b): "VERDICT=FAIL bad=N" final line with rc 1 -> refused', ge(dict(CW, rc=1, final='API-CATALOGUE-CWD VERDICT=FAIL bad=2'))[0] == 0)
ok('catalogue-cwd (c): rc 0 without the exact final line (empty, FAIL line, PASS + extra text, another gate\'s PASS) -> refused',
   all(ge(dict(CW, final=x))[0] == 0 for x in ('', 'API-CATALOGUE-CWD VERDICT=FAIL bad=1', 'API-CATALOGUE-CWD VERDICT=PASS extra', 'xAPI-CATALOGUE-CWD VERDICT=PASS', 'API-CATALOGUE VERDICT=PASS routes=908 skills=5')))
ok('catalogue-cwd (d): PASS line present but rc 1 / rc 2 -> refused', ge(dict(CW, rc=1))[0] == 0 and ge(dict(CW, rc=2))[0] == 0)
ok('catalogue-cwd (e): PASS line present but another line is final -> refused', ge(dict(CW, final='trailing output after the verdict'))[0] == 0)
ok('catalogue-cwd: a real "  FAIL " line (sbad 1), no GATEEV-STRICT, or a modified script -> refused', ge(dict(CW, sbad=1))[0] == 0 and ge(dict(CW, sbad=None))[0] == 0 and ge(dict(CW, src='adhoc'))[0] == 0)
TC = dict(B, script='scripts/test-check-tests-lane.sh', checks=73, bad=0, final='SELF-TEST PASS (73 arms)')   # real cover15230gb6e0-22bfee43-1: rc=0 src=repo checks=73 bad=0 sbad=0
ok('tests-lane self-test (a): rc 0, exact "SELF-TEST PASS (73 arms)" final line, sbad 0 -> counted', ge(TC)[0] > 0)
ok('tests-lane self-test (b): "SELF-TEST FAIL (1 arm)" final line or a real "  FAIL " line (sbad 1) -> refused', ge(dict(TC, final='SELF-TEST FAIL (1 arm)'))[0] == 0 and ge(dict(TC, sbad=1))[0] == 0)
ok('tests-lane self-test (c): 0 arms, an empty final line, or PASS + extra text -> refused', all(ge(dict(TC, final=x))[0] == 0 for x in ('SELF-TEST PASS (0 arms)', '', 'SELF-TEST PASS (73 arms) but')))
ok('tests-lane self-test (d): rc 1 / rc 2, no GATEEV-STRICT, or a modified script -> refused', all(ge(x)[0] == 0 for x in (dict(TC, rc=1), dict(TC, rc=2), dict(TC, sbad=None), dict(TC, src='adhoc'))))
# the real collector over the fake log
r = subprocess.run(['bash', '-c', m.COLLECT % 'cc61c6f5'], capture_output=True, text=True, env=dict(os.environ, HOME=T + '/home'))
gs = [l for l in r.stdout.splitlines() if l.startswith('@@GS ')]; gf = [l for l in r.stdout.splitlines() if l.startswith('@@GF ')]
ok('collector emits @@GS sbad=0 for both gates', sum(' sbad=0' in l for l in gs) == 2)
ok('collector @@GF final line is the gate line, never the GATEEV-STRICT line', all('GATEEV-STRICT' not in l for l in gf) and any('TEST-BUILD-TRAIN VERDICT=PASS' in l for l in gf) and any('all  arms hold' in l for l in gf))
# end to end: collect() parsing -> gateev with sbad -> gate_evidence
m.BH = None
logs = {}
for l in r.stdout.splitlines():
    p = l.split(' ')
    if p[0] == '@@R': logs[p[1]] = dict(host='x', mtime=int(p[2]), start=int(p[3]), end=' '.join(p[4:]), steps=[], passed=0, notrun=[])
real_sh = m.sh; m.sh = lambda cmd, inp=None, t=200: (0, r.stdout) if cmd and cmd[0] is None else real_sh(cmd, inp, t)
L2 = m.collect(['cc61c6f5']) if False else None
src = open(sys.argv[1]).read()
ok("@@G branch attaches sbad from @@GS", "ev['sbad'] = logs[p[1]].get('gstrict', {}).get(ev['script'])" in src)
# XO 3 Dec ~22:3xZ: the real #84954 gate log and its four variants, through the REAL snippet + collector, then gate_evidence
def cwd_ev(sha):
    rr = subprocess.run(['bash', '-c', m.COLLECT % sha], capture_output=True, text=True, env=dict(os.environ, HOME=T + '/home'))
    ev = dict(script='scripts/test-api-catalogue-cwd.sh', tests=0, last='', final='', sbad=None)
    for l in rr.stdout.splitlines():
        p = l.split(' ')
        if p[0] == '@@G':
            kv = dict(x.split('=', 1) for x in p[2:] if '=' in x); ev.update(rc=int(kv['rc']), src=kv['src'], checks=int(kv['checks']), bad=int(kv['bad']))
        elif p[0] == '@@GS': ev['sbad'] = int(l.rsplit('sbad=', 1)[1])
        elif p[0] == '@@GF': ev['final'] = ' '.join(p[3:])
    return ev
ra = cwd_ev('5316d602')
ok('real #84954 log via collector: rc=0 checks=6 bad=2 sbad=0 final=PASS line', (ra.get('rc'), ra.get('checks'), ra.get('bad'), ra.get('sbad'), ra.get('final')) == (0, 6, 2, 0, 'API-CATALOGUE-CWD VERDICT=PASS'))
ok('real #84954 log (a): credited (src as the host reported it, repo)', ge(dict(ra, src='repo'))[0] > 0)
ok('real #84954 log under the generic rule (script name not in the map) -> refused: the entry is what credits it', ge(dict(ra, src='repo', script='scripts/not-in-the-map.sh'))[0] == 0)
for sha, name in (('2ba341fd', '(b) FAIL final line, rc 1'), ('5b7f2324', '(c) rc 0, no final PASS line'), ('54f8682e', '(d) PASS line, rc 1'), ('4df68cb2', '(e) PASS line not final')):
    e = cwd_ev(sha); c, why = ge(dict(e, src='repo'))
    ok('variant log %s -> refused [%s]' % (name, why), c == 0 and 'rc' in e)
# XO 3 Dec ~23:4xZ: the real #85230 self-test output and its four variants, through the REAL snippet + collector, then gate_evidence
def tctl_ev(sha): return dict(cwd_ev(sha), script='scripts/test-check-tests-lane.sh')
rt = tctl_ev('39ebea1a')
ok('real #85230 log via collector: rc=0 checks=73 bad=0 sbad=0 final=SELF-TEST PASS (73 arms)', (rt.get('rc'), rt.get('checks'), rt.get('bad'), rt.get('sbad'), rt.get('final')) == (0, 73, 0, 0, 'SELF-TEST PASS (73 arms)'))
ok('real #85230 log (a): credited (src as the host reported it, repo)', ge(dict(rt, src='repo'))[0] > 0)
ok('real #85230 log under the generic rule (script name not in the map) -> refused: the entry is what credits it', ge(dict(rt, src='repo', script='scripts/not-in-the-map.sh'))[0] == 0)
for sha, name in (('eac0989c', '(b) FAIL arm + FAIL line, rc 1'), ('f23e3c0c', '(c) rc 0, no final PASS line'), ('c2b8ee26', '(d) PASS line, rc 1'), ('1b87e05c', '(e) PASS line not final')):
    e = tctl_ev(sha); c, why = ge(dict(e, src='repo'))
    ok('variant #85230 log %s -> refused [%s]' % (name, why), c == 0 and 'rc' in e)
# XO 4 Dec: the four self-serve entries (#85566, #85562), both ways, through the REAL snippet + collector, then gate_evidence
def sev(sha, script): return dict(cwd_ev(sha), script=script, src='repo')
for sha, s, want in (('5aa31a60', 'scripts/train-fix.sh', 'TRAIN-FIX SELF-TEST PASS'), ('fcccd5b7', 'scripts/ship-train-only.sh', 'SELF-TEST PASSED (46 arms)'),
                     ('b61a3dc5', 'scripts/ship-merge.sh', 'SELF-TEST PASSED (19 arms)'), ('60ff978b', 'scripts/skillgate-hook-selftest.sh', 'SKILLGATE-HOOK-SELFTEST rc=0'),
                     ('b09c6a79', 'scripts/train-verdict-notice.sh', 'SELF-TEST PASSED (10 arms)')):
    e = sev(sha, s); c, why = ge(e)
    ok('%s green: rc 0, final "%s", sbad 0 -> credited [%s]' % (s, want, why), c > 0 and e.get('final') == want and e.get('sbad') == 0)
    ok('%s green under an unmapped name -> refused (the entry is what credits it)' % s, ge(dict(e, script='scripts/not-in-the-map.sh'))[0] == 0 or e.get('bad', 0) == 0 and ge(dict(e, script='scripts/not-in-the-map.sh'))[1] != 'ok (self-test strict map)')
    ok('%s green but a modified script (src adhoc) or no GATEEV-STRICT -> refused' % s, ge(dict(e, src='adhoc'))[0] == 0 and ge(dict(e, sbad=None))[0] == 0)
e = sev('86d1a607', 'scripts/train-fix.sh'); c, why = ge(e)
ok('REAL red train-fix log (l3tf15562-ee0f7897-3: no git identity) -> refused [%s]' % why, c == 0 and e.get('rc') == 1 and e.get('final') == 'TRAIN-FIX SELF-TEST FAIL')
for sha, s, name in (('dbc4efa5', 'scripts/train-fix.sh', 'rc 0 but the final line is a FAIL: line'), ('33637d74', 'scripts/ship-merge.sh', 'PASS line, rc 1'),
                     ('a5335797', 'scripts/ship-train-only.sh', 'PASS line not final'), ('82eec0dd', 'scripts/skillgate-hook-selftest.sh', 'a real "  FAIL " line before the PASS line')):
    e = sev(sha, s); c, why = ge(e)
    ok('%s variant (%s) -> refused [%s]' % (s, name, why), c == 0 and 'rc' in e)
ok('0 arms / FAIL / extra text never match the ship entries', all(ge(dict(sev('fcccd5b7', 'scripts/ship-train-only.sh'), final=x))[0] == 0 for x in ('SELF-TEST PASSED (0 arms)', 'SELF-TEST FAILED', 'SELF-TEST PASSED (46 arms) x', '')))
ok('row labels match the signer: gate_row_label gives train-fix / ship-train-only / ship-merge / skillgate-hook-selftest',
   [m.gate_row_label(x) for x in ('scripts/train-fix.sh', 'scripts/ship-train-only.sh', 'scripts/ship-merge.sh', 'scripts/skillgate-hook-selftest.sh', 'scripts/train-verdict-notice.sh')] == ['train-fix', 'ship-train-only', 'ship-merge', 'skillgate-hook-selftest', 'train-verdict-notice'])
# XO/observer 13:36 AEDT 8 Dec (#85194): test-gate-verdict-lines, strict entry + a minimum of 26 check lines (its arm calls at 43377e0e)
GV = 'scripts/test-gate-verdict-lines.sh'
g0 = sev('740e1d74', GV); c, why = ge(g0)
ok('gvl real green via collector: rc=0 checks=26 bad=18 sbad=0 final=TEST-GATE-VERDICT-LINES: PASS', (g0.get('rc'), g0.get('checks'), g0.get('bad'), g0.get('sbad'), g0.get('final')) == (0, 26, 18, 0, 'TEST-GATE-VERDICT-LINES: PASS'))
ok('gvl real green (checks=26) -> credited 26 [%s]' % why, c == 26)
ok('gvl real green under an unmapped name -> refused (the entry is what credits it)', ge(dict(g0, script='scripts/not-in-the-map.sh'))[0] == 0)
g1 = sev('e9eb9f66', GV); c, why = ge(g1)
ok('gvl real green with one PASS line dropped (checks=25, PASS final line) -> refused by the minimum [%s]' % why, g1.get('checks') == 25 and g1.get('final') == 'TEST-GATE-VERDICT-LINES: PASS' and c == 0 and 'strict minimum' in why)
ok('gvl checks=25 (dict) -> refused; checks=27 -> credited', ge(dict(g0, checks=25))[0] == 0 and ge(dict(g0, checks=27))[0] == 27)
g2 = sev('58b9d701', GV); c, why = ge(g2)
ok('gvl a real "  FAIL " line before the PASS line (sbad 1) -> refused [%s]' % why, g2.get('sbad') == 1 and c == 0)
g3 = sev('a826bf7e', GV); c, why = ge(g3)
ok('gvl FAIL final line, rc 1 -> refused [%s]' % why, g3.get('final') == 'TEST-GATE-VERDICT-LINES: FAIL' and c == 0)
ok('gvl FAIL final line with rc 0 -> refused', ge(dict(g0, final='TEST-GATE-VERDICT-LINES: FAIL'))[0] == 0)
ok('gvl rc 1 / rc 2 with the PASS line -> refused', ge(dict(g0, rc=1))[0] == 0 and ge(dict(g0, rc=2))[0] == 0)
ok('gvl modified script or no GATEEV-STRICT -> refused', ge(dict(g0, src='adhoc'))[0] == 0 and ge(dict(g0, sbad=None))[0] == 0)
ok('gvl PASS + extra text / another final line -> refused', all(ge(dict(g0, final=x))[0] == 0 for x in ('TEST-GATE-VERDICT-LINES: PASS x', 'checks=26 failed=0', '')))
GS = GV + m.SELFTEST_SUFFIX; gst = dict(g0, script=GS, gcmd=[(m.selftest_label(GV), GV, '--self-test')])
ok('gvl through the --self-test route: 26 -> credited, 25 -> refused by the minimum', ge(gst)[0] == 26 and ge(dict(gst, checks=25))[0] == 0 and 'strict minimum' in ge(dict(gst, checks=25))[1])
ok('every other strict entry keeps no minimum: test-build-lock with checks=1, tests-lane self-test with checks=1 -> credited', ge(dict(L, checks=1))[0] == 1 and ge(dict(TC, checks=1))[0] == 1)
ok('the minimum keeps test-gate-verdict-lines at 26, and every minimum names a strict-map gate (L9 10 Dec: the 9-10 Dec ruled MINs)', (getattr(m, 'SELFTEST_STRICT_MIN', None) or {}).get(GV) == 26 and set(m.SELFTEST_STRICT_MIN) <= set(m.SELFTEST_STRICT))
sv = os.environ.get('SERVES_FILE', '')
if sv:
    sd = dict(l.split()[:2] for l in open(sv) if len(l.split()) >= 2 and not l.startswith('#'))
    ok('script-serves: each of the five serves itself', all(sd.get(x) == x for x in ('scripts/train-fix.sh', 'scripts/ship-train-only.sh', 'scripts/ship-merge.sh', 'scripts/skillgate-hook-selftest.sh', 'scripts/train-verdict-notice.sh')))
sys.exit(1 if bad else 0)
PY
r=$?; [ $r = 0 ] && echo "TEST-SIGNER-SELFTEST-MAP: PASS" || echo "TEST-SIGNER-SELFTEST-MAP: FAIL"; exit $r
