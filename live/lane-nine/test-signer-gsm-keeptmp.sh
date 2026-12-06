#!/bin/bash
# test-signer-gsm-keeptmp.sh (L9 4 Dec, XO GO for #85194 e5707b98): the five cargo gates #85194 anchors print a new final line
# "<gate>: PASS". GATE_SUCCESS_MAP already accepts it beside the old form, but a keep-tmp row prints "KEEP-TMP dir=<d> kept=<n>
# rc=<n>" AFTER the gate's own line, so the collector's @@GF (the step's final line) was that bookkeeping line and every such
# green row was refused (#85194's gate15194ctl-e5707b98-1d). The fix skips exactly that line shape in the collector.
# Fixture: the real gate15194ctl log, re-labelled per gate (sed of the stem). Through the REAL collector (awk via a mocked
# sh) and gate_evidence, for each of the five gates:
#   GREEN: new PASS + KEEP-TMP, new PASS alone, old form + KEEP-TMP, old form alone
#   RED:   new-form FAIL, PASS with bad=1 in the GATEEV line, log truncated before GATEEV/END, log truncated before the
#          verdict lines (no PASS, no old form), a KEEP-TMP line of another shape after PASS (not skipped)
set -u; S=${SIGNER:-/var/tmp/lane-nine/autosign-l9.py}; FX=/var/tmp/lane-nine/fixtures/gsm-gate15194ctl-e5707b98-1d.log
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT; D=$T/review_lane/detached; mkdir -p "$D"; cp "$S" "$T/signer.py"
[ -s "$FX" ] || { echo "TEST-SIGNER-GSM-KEEPTMP FAIL (no fixture $FX)"; exit 1; }
grep -qx 'check-tests-lane: PASS' "$FX" && grep -q '^KEEP-TMP dir=' "$FX" || { echo "TEST-SIGNER-GSM-KEEPTMP FAIL (fixture shape changed)"; exit 1; }
GATES="check-bin-target-tests check-integration-targets-compile check-consumer-workspaces-compile check-consumer-workspaces-test check-tests-lane"
old_form() { case $1 in
  check-bin-target-tests) echo 'OK: every bin-target test passed.';;
  check-integration-targets-compile) echo 'OK: every integration target type-checks.';;
  check-consumer-workspaces-compile) printf 'consumer workspaces OK \xe2\x80\x94 3 backend-consuming workspace(s) compile\n';;
  check-consumer-workspaces-test) echo 'consumer workspaces: 3 checked, all tests ran and passed';;
  check-tests-lane) echo 'check-tests-lane: overall exit=0';; esac; }
gi=0
for g in $GATES; do
  gi=$((gi + 1)); base=$T/base-$g.log; sed "s/check-tests-lane/$g/g" "$FX" > "$base"
  of=$(old_form "$g"); P="^$g: PASS\$"; K='^KEEP-TMP dir='
  mk() { cp /dev/stdin "$D/cover$1g0000-$(printf '%02x%02x' $gi $1)aaaa-a.log"; }
  cat "$base" | mk 1                                                           # new PASS + KEEP-TMP (the real shape)
  grep -v "$K" "$base" | mk 2                                                   # new PASS alone
  awk -v P="$g: PASS" -v O="$of" '$0==P{print O; next} {print}' "$base" | mk 3   # old form + KEEP-TMP
  awk -v P="$g: PASS" -v O="$of" '$0==P{print O; next} {print}' "$base" | grep -v "$K" | mk 4
  sed "s/^$g: PASS\$/$g: FAIL/; s/last=$g: PASS\$/last=$g: FAIL/" "$base" | mk 5   # new-form FAIL
  sed "/^GATEEV-VERDICT script=scripts\/$g.sh /s/ bad=0 / bad=1 /" "$base" | mk 6   # PASS but a bad line counted
  n=$(grep -n "$P" "$base" | cut -d: -f1); head -n "$n" "$base" | mk 7          # truncated: no GATEEV, no END
  awk -v P="$g: PASS" -v X="$g: overall exit=0" '$0==P || $0==X || index($0, "'"$g"': restored ")==1 {next} {print}' "$base" | grep -v "$K" | mk 8   # verdict lines gone
  sed 's/^\(KEEP-TMP dir=[^ ]* kept=[0-9]* rc=[0-9]*\)$/\1 extra/' "$base" | mk 9   # KEEP-TMP of another shape
done
python3 - "$T" "$GATES" <<'PY'
import sys, os, subprocess, importlib.util
T, GATES = sys.argv[1], sys.argv[2].split()
sp = importlib.util.spec_from_file_location('signer', T + '/signer.py'); m = importlib.util.module_from_spec(sp); sp.loader.exec_module(m)
m.HOST_STOPPED_DIR = T + '/none'
def sh(cmd, inp=None, t=200):
    if cmd[-1] == 'bash -s':
        if cmd[1] != 'worker_a': return 0, ''
        r = subprocess.run(['bash', '-s'], input=inp, capture_output=True, text=True, env=dict(os.environ, HOME=T)); return r.returncode, r.stdout
    return 1, ''
m.sh = sh
want = {1: True, 2: True, 3: True, 4: True, 5: False, 6: False, 7: False, 8: False, 9: False}
name = {1: 'new PASS + KEEP-TMP', 2: 'new PASS alone', 3: 'old form + KEEP-TMP', 4: 'old form alone', 5: 'new-form FAIL',
        6: 'PASS with bad=1', 7: 'truncated before GATEEV/END', 8: 'verdict lines gone', 9: 'KEEP-TMP of another shape'}
h8s = ['%02x%02xaaaa' % (gi, v) for gi in range(1, len(GATES) + 1) for v in want]
logs = m.collect(h8s); logs = logs[0] if isinstance(logs, tuple) else logs
bad = n = 0
for gi, g in enumerate(GATES, 1):
    for v, w in want.items():
        t = 'cover%dg0000-%02x%02xaaaa-a.log' % (v, gi, v)
        ev = (logs.get(t, {}).get('gateev') or {}).get('scripts/%s.sh' % g)
        c, r = m.gate_evidence(dict(ev, backend_touched=True)) if ev else (0, 'no GATEEV')
        ok = (c > 0) == w; bad += not ok; n += 1
        print(('PASS ' if ok else 'FAIL ') + '%-34s %-28s want=%-5s got=%d %s' % (g, name[v], 'GREEN' if w else 'RED', c, r[:80]))
print('TEST-SIGNER-GSM-KEEPTMP ' + ('PASS (%d cases)' % n if bad == 0 else 'FAIL (%d of %d)' % (bad, n))); sys.exit(1 if bad else 0)
PY
