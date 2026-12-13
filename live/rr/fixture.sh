#!/usr/bin/env bash
# fixture.sh <q-faildetail.sh to test>: the q argv fix. PASS/FAIL per case; exit = number of FAILs.
FD=$(readlink -f "$1"); here=$(cd "$(dirname "$0")" && pwd); fails=0
ok() { echo "PASS $*"; }; no() { echo "FAIL $*"; fails=$((fails+1)); }
defq() {  # q with the slot q() launch line (slot0-q.sh) and q_faildetail.py's anchor
q(){ tag=$1 sha=$2; shift 2; c="cd backend"; for s in "$@"; do lbl=${s%%|*}; c="$c; ( ${s#*|} ) > /tmp/l6o.\$\$ 2>&1; r=\$?; grep -E -A4 '$P' /tmp/l6o.\$\$ | head -n 40; rm -f /tmp/l6o.\$\$; echo \"== rc=\$r $lbl\""; done; BUILD_TRAIN_KEPT_WT=$([ -e "/nonexistent-kept-off" ] && echo 0 || echo 1) nohup python3 detached-rr.py "$tag" remote-run --lane l6 --sha "$sha" -- "$c" > "$tag.launch.out" 2>&1 < /dev/null; echo "$tag $(tail -n 1 $tag.launch.out | cut -c1-40)"; }
}
# q_faildetail.py: next to the tested file, else next to this fixture, else the build-train repo's lanes/rr (observer 13 Dec (1))
QFP=; for c in "$(dirname "$FD")/q_faildetail.py" "$here/q_faildetail.py" "$here/../../../lanes/rr/q_faildetail.py" /var/tmp/example-lane/rr/q_faildetail.py; do [ -f "$c" ] && { QFP=$c; break; }; done
[ -n "$QFP" ] || { echo "FAIL 0 q_faildetail.py not found"; exit 99; }
mk() { local d; d=$(mktemp -d); cp "$here/stub-detached-rr.py" "$d/detached-rr.py"; cp "$QFP" "$d/q_faildetail.py"; cp "$FD" "$d/q-faildetail.sh"; mkdir -p "$d/home"; echo "$d"; }
export L6_PLACEMENTS_LOG L6_QSTDIN_ALERT_LOG L6_QSTDIN_CHANGES
big=(); pad=$(head -c 2900 /dev/zero | tr '\0' x); for i in $(seq 1 46); do big+=("T:step$i|echo $pad$i"); done
small=("T:a|echo a" "T:b|echo b")
SHA=9d570c945c765a2b2c5a5339a0c9f88d151556b8
# 1. big row launches: detached-rr.py runs and gets the whole command
d=$(mk); ( cd "$d"; export HOME=$d/home; defq; . ./q-faildetail.sh; q tbig1 $SHA "${big[@]}" >/dev/null 2>&1; declare -f q > q.txt )
if [ -s "$d/argv.json" ] && grep -q 'DETACHED-LAUNCH rc=0' "$d/tbig1.launch.out"; then ok "1 big (46-step) row launches"; else no "1 big row did not launch: $(head -c 150 "$d/tbig1.launch.out")"; fi
# 2. its command arrives intact on stdin, and the argument is the cat-then-bash .in command
if [ -s "$d/argv.json" ] && python3 - "$d" <<'PY'
import json, sys
d = sys.argv[1]; a = json.load(open(d + "/argv.json")); s = open(d + "/stdin.bin", "rb").read()
assert "--stdin-input" in a["argv"] and a["argv"].index("--stdin-input") < a["argv"].index("--"), a["argv"][:8]
assert a["argv"][:6] == ["tbig1", "remote-run", "--lane", "l6", "--sha", "9d570c945c765a2b2c5a5339a0c9f88d151556b8"], a["argv"][:6]
last = a["argv"][-1]; assert last.endswith('bash "$HOME/review_lane/detached/tbig1.in"') and "cat " in last, last
assert len(s) > 131072 and s.startswith(b"cd backend; ( echo xx") and s.rstrip().endswith(b'== rc=$r T:step46"'), (len(s), s[-60:])
assert s.count(b"FD-KEPT") == 46, s.count(b"FD-KEPT")   # q_faildetail block kept on every step
assert a["kept"] == "1", a["kept"]
PY
then ok "2 big row: stdin carries the full command (+ FD block x46), argv is the .in command, KEPT_WT reaches it"; else no "2 big row payload"; fi
# 3. small row: argv byte-identical to the plain launch (no --stdin-input)
d2=$(mk); ( cd "$d2"; export HOME=$d2/home; defq; eval "$(declare -f q | python3 q_faildetail.py)"; q ts $SHA "${small[@]}" >/dev/null 2>&1 ); mv "$d2/argv.json" "$d2/argv.plain.json"
( cd "$d2"; export HOME=$d2/home; defq; . ./q-faildetail.sh; q ts $SHA "${small[@]}" >/dev/null 2>&1 )
if cmp -s "$d2/argv.json" "$d2/argv.plain.json"; then ok "3 small row: argv byte-identical to the plain q launch"; else no "3 small row argv differs"; fi
# 4. launch that prints no DETACHED-LAUNCH stamps a DETACHED-END
d3=$(mk); L6_PLACEMENTS_LOG=$d3/placements.log; ( cd "$d3"; export HOME=$d3/home STUB_DIE=1; defq; . ./q-faildetail.sh; q tdie $SHA "${small[@]}" >/dev/null 2>&1 )
if grep -q '^DETACHED-END rc=9 utc=.* reason=launch-failed' "$d3/home/demo/detached/tdie.log" 2>/dev/null; then ok "4 failed launch stamps DETACHED-END rc=9 launch-failed"; else no "4 no DETACHED-END stamp for a failed launch"; fi
# 5. a good launch writes no stamp
if [ ! -e "$d2/home/demo/detached/ts.log" ]; then ok "5 good launch: no stamp"; else no "5 good launch stamped"; fi
# 6. gaterow-style q (already --stdin-input + here-string) still launches through the wrapper, stdin intact
d4=$(mk); ( cd "$d4"; export HOME=$d4/home; defq; l6qd=$(declare -f q); l6qo='-- "$c" > "$tag.launch.out" 2>&1 < /dev/null'; l6qn='--stdin-input -- "bash \"\$HOME/review_lane/detached/$tag.in\"" > "$tag.launch.out" 2>&1 <<< "$c"'; eval "${l6qd/"$l6qo"/"$l6qn"}"; . ./q-faildetail.sh; q tgr $SHA "${big[@]}" >/dev/null 2>&1 )
if python3 -c "import json,sys; a=json.load(open('$d4/argv.json')); assert a['argv'].count('--stdin-input')==1 and a['stdin_len']>131072, a['argv'][:9]" 2>/dev/null && grep -q 'DETACHED-LAUNCH rc=0' "$d4/tgr.launch.out"; then ok "6 gaterow stdin form: one --stdin-input, payload intact"; else no "6 gaterow form broke: $(head -c 150 "$d4/tgr.launch.out")"; fi
# 7. q's last echo still reads the launch.out last line (the launcher interface)
out=$( cd "$(mk)"; export HOME=$PWD/home; defq; . ./q-faildetail.sh; q tbig2 $SHA "${big[@]}" 2>/dev/null )
case "$out" in "tbig2 DETACHED-LAUNCH rc=0"*) ok "7 q prints '<tag> DETACHED-LAUNCH rc=0...' (launch.out last line)";; *) no "7 q echo: $out";; esac
# 8. a failed launch writes ONE placements.log NOT-LAUNCHED why=error line (the watchdog pages on it)
if [ "$(grep -c '^20[0-9-]*T[0-9:]*Z NOT-LAUNCHED tdie pr=- head=01234567 why=error :: q launch failed rc=9' "$d3/placements.log" 2>/dev/null)" = 1 ]; then ok "8 failed launch: one placements NOT-LAUNCHED why=error line"; else no "8 no placements line: $(cat "$d3/placements.log" 2>/dev/null | head -c 200)"; fi
# 9. a q with another launch shape: NOT-APPLIED goes to the alert log and ONE CHANGES line, not stderr only
d5=$(mk); L6_QSTDIN_ALERT_LOG=$d5/na.log; L6_QSTDIN_CHANGES=$d5/CHANGES; ( cd "$d5"; export HOME=$d5/home; q(){ echo "no launch here"; }; . ./q-faildetail.sh 2>/dev/null; . ./q-faildetail.sh 2>/dev/null )
if [ "$(wc -l < "$d5/na.log" 2>/dev/null)" = 2 ] && [ "$(grep -c 'ALERT Q-STDIN-NOT-APPLIED' "$d5/CHANGES" 2>/dev/null)" = 1 ]; then ok "9 NOT-APPLIED: 2 alert-log lines, 1 CHANGES line (hourly gate)"; else no "9 NOT-APPLIED not loud: na=$(wc -l < "$d5/na.log" 2>/dev/null) changes=$(grep -c ALERT "$d5/CHANGES" 2>/dev/null)"; fi
echo "FAILS=$fails"; exit $fails
