#!/bin/bash
# test-services.sh: Program D D-2/D-3 proof, on temp dirs only (no live lock, unit, script or systemd manager is touched:
# install.sh runs with TRAIN_RR/TRAIN_UNIT_DIR/TRAIN_CLAIMS in a temp dir and SYSTEMCTL = a stub that only records).
# Arms: one copy (runner and guard share the lock, second start = rc 75 + LOOP-ALREADY-RUNNING), a grandchild that outlives
# the loop does not keep the lock, exit codes pass through, a TERM waits for the loop to be between rounds (and gives up
# at the wait cap), install is idempotent and refuses during a release claim, --check FAILs a forbidden env name, --guard
# adds one line and is idempotent, every unit parses (systemd-analyze verify) with the deliberate-stop codes set, and every
# unit sets IgnoreSIGPIPE=no: arm 8 starts two short transient services in the user manager to read their SigIgn mask.
set -u; S=$(cd "$(dirname "$0")" && pwd); T=$(mktemp -d /tmp/l6-svc.XXXX); trap 'rm -rf "$T"' EXIT
pass=0; fail=0; chk() { if [[ "$3" == $2 ]]; then pass=$((pass + 1)); echo "PASS $1"; else fail=$((fail + 1)); echo "FAIL $1 (got: ${3:0:240})"; fi; }
export TRAIN_LOOP_LOCK_DIR=$T/locks; OC=$S/one-copy.sh
waitpid() { local i; for i in $(seq 1 100); do [ -s "$1" ] && return 0; sleep 0.1; done; return 1; }

# 1. runner: one copy
bash $OC t1 sleep 4 & r1=$!; waitpid $T/locks/t1.lock.pid
o=$(bash $OC t1 true 2>&1); rc=$?
chk "runner: second copy refused rc 75"                 '75' "$rc"
chk "runner: refusal names the holder pid"               "*LOOP-ALREADY-RUNNING t1*pid $(cat $T/locks/t1.lock.pid)*" "$o"
wait $r1
o=$(bash $OC t1 true 2>&1); chk "runner: free again after the first exits" '0' "$?"
# 2. guard (sourced in a loop script) shares the runner's lock; under the runner the guard lets the loop run
printf '#!/bin/bash\n. %s t2 "$@"\necho "LOOP-BODY $*"; sleep "${1:-0}"\n' "$OC" > $T/loop.sh
bash $T/loop.sh 3 > $T/g1.out 2>&1 & g1=$!; waitpid $T/locks/t2.lock.pid
o=$(bash $T/loop.sh 0 2>&1); rc=$?
chk "guard: a hand run beside a running copy is refused rc 75" '75' "$rc"
o=$(bash $OC t2 bash $T/loop.sh 0 2>&1); chk "guard: the runner beside a hand run is refused too" '*LOOP-ALREADY-RUNNING t2*' "$o"
wait $g1; chk "guard: the first copy ran its body" '*LOOP-BODY 3*' "$(cat $T/g1.out)"
o=$(bash $OC t2 bash $T/loop.sh 0 2>&1); chk "guard: under the runner the guard does not re-lock (body runs once)" '*LOOP-BODY 0*' "$o"
chk "guard: ... and only once"                           '1' "$(grep -c LOOP-BODY <<< "$o")"
# 3. a grandchild that outlives the loop never keeps the lock (flock -o)
bash $OC t3 bash -c 'setsid sleep 6 < /dev/null > /dev/null 2>&1 & exit 0'; sleep 0.5
o=$(bash $OC t3 true 2>&1); chk "lock: free while the loop's orphan grandchild still runs" '0' "$?"
# 4. exit codes pass through (5 cap, 2 and 7 deliberate stops)
for c in 5 2 7; do bash $OC t4 bash -c "exit $c" 2>/dev/null; chk "exit $c passes through" "$c" "$?"; done
# 5. graceful stop: TERM mid-round waits for the round, then stops between rounds (rc 0); TERM at the wait cap stops anyway
cat > $T/rounds.sh <<'EOF'
#!/bin/bash
while :; do echo "ROUND-START $(date +%s.%N)"; python3 -c 'import time; time.sleep(3)'; echo "ROUND-END $(date +%s.%N)"; sleep 30; done
EOF
bash $OC t5 bash $T/rounds.sh > $T/r5.out 2>&1 & r5=$!; waitpid $T/locks/t5.lock.pid; sleep 1   # now mid-round (python3)
kill -TERM $r5; wait $r5; rc=$?
chk "stop: TERM mid-round exits 0"                       '0' "$rc"
chk "stop: the round in progress finished first"         '*ROUND-START*ROUND-END*between rounds*' "$(tr '\n' ' ' < $T/r5.out)"
chk "stop: no second round started"                      '1' "$(grep -c ROUND-START $T/r5.out)"
TRAIN_STOP_WAIT_S=1 bash $OC t6 bash -c 'python3 -c "import time; time.sleep(30)"; true' > $T/r6.out 2>&1 & r6=$!; waitpid $T/locks/t6.lock.pid
t0=$(date +%s); kill -TERM $r6; wait $r6; dt=$(( $(date +%s) - t0 ))
chk "stop: at the wait cap it stops mid-round anyway"    '*wait cap reached, mid-round*' "$(cat $T/r6.out)"
chk "stop: ... within a few seconds"                     '1' "$([ $dt -le 5 ] && echo 1 || echo "$dt s")"
python3 -c 'import time; time.sleep(30)' & py=$!; sleep 0.5
chk "between-rounds: a python loop asleep in time.sleep reads as between rounds" '*nanosleep*' "$(cat /proc/$py/wchan)"; kill $py
# 6. install.sh on temp dirs with a recording systemctl stub
mkdir -p $T/rr $T/units; echo '[]' > $T/claims.json; printf '#!/bin/bash\necho "$*" >> %s/sc.log\ncase "$1" in is-active) echo inactive;; is-enabled) echo disabled;; esac\n' $T > $T/sc; chmod +x $T/sc
I() { TRAIN_RR=$T/rr TRAIN_UNIT_DIR=$T/units TRAIN_CLAIMS=$T/claims.json SYSTEMCTL=$T/sc bash $S/install.sh "$@" 2>&1; }
o=$(I); chk "install: first run installs every unit + 2 scripts" '12' "$(grep -c '^INSTALLED' <<< "$o")"
o=$(I); chk "install: second run changes nothing (idempotent)"   '0' "$(grep -c '^INSTALLED' <<< "$o")"
chk "install: only daemon-reload was called (no start/stop/enable)" 'daemon-reload' "$(sort -u $T/sc.log | tr '\n' ' ' | sed 's/ $//')"
echo '[{"n":34}]' > $T/claims.json; o=$(I); chk "install: refused while a release claim is open" '*REFUSE: a release claim is open*' "$o"
o=$(I --enable autocover); chk "enable: refused while a release claim is open" '*REFUSE: a release claim is open*' "$o"; echo '[]' > $T/claims.json
o=$(I --check); chk "check: clean units pass"            '*CHECK OK*' "$o"
cp $S/train-autocover.service $T/bad.service; sed -i 's|ExecStart=/usr/bin/env -i |ExecStart=/usr/bin/env -i GH_TOKEN=x |' $T/bad.service
cp $S/train-autocover.service $T/keep && cp $T/bad.service $S/train-autocover.service; o=$(I --check); cp $T/keep $S/train-autocover.service
chk "check: a TOKEN name in a unit FAILs"                '*FAIL train-autocover.service sets forbidden env name(s): GH_TOKEN*CHECK FAIL*' "$(tr '\n' ' ' <<< "$o")"
printf '#!/bin/bash\nset -u\nwhile :; do sleep 60; done\n' > $T/rr/autocover-loop.sh
o=$(I --guard autocover); chk "guard: one line added after the shebang" "*GUARDED*" "$o"
chk "guard: line 2 is the one-copy guard"                "*one-copy.sh autocover \"\$@\"*" "$(sed -n 2p $T/rr/autocover-loop.sh)"
o=$(I --guard autocover); chk "guard: second run changes nothing" '*UNCHANGED*guard present*' "$o"
o=$(I --guard signer); chk "guard: refused for a loop that locks itself (L9's)" '*REFUSE: --guard is for merge-main, autocover, rampg-avoid-sync, slot-mover*' "$o"
# review H2: --enable refuses a loop whose live script would let a hand start run beside the unit; --guard slot-mover (python)
printf '#!/bin/bash\nwhile :; do sleep 60; done\n' > $T/rr/rampg-avoid-sync.sh
o=$(I --enable rampg-avoid-sync); rc=$?
chk "enable: refused (rc 5) while the live loop has no guard" '5|*has no one-copy guard (run: install.sh --guard rampg-avoid-sync)*' "$rc|$o"
I --guard rampg-avoid-sync > /dev/null; o=$(I --enable rampg-avoid-sync)
chk "enable: after --guard the guard check passes"     '' "$(grep -o 'has no one-copy guard' <<< "$o")"
printf '#!/usr/bin/env python3\n"""fake mover"""\nimport os, sys, time\nprint("MOVER-BODY", flush=True)\nif "--once" not in sys.argv: time.sleep(4)\n' > $T/rr/slot-mover.py
o=$(I --enable slot-mover); chk "enable: slot-mover refused until guarded" '*slot-mover.py has no one-copy guard*' "$o"
o=$(I --guard slot-mover); chk "guard: slot-mover.py guarded"        '*GUARDED*slot-mover.py*' "$o"
o=$(I --guard slot-mover); chk "guard: slot-mover second run changes nothing" '*UNCHANGED*guard present*' "$o"
python3 $T/rr/slot-mover.py > $T/m1.out 2>&1 & m1=$!; waitpid $T/locks/slot-mover.lock.pid
o=$(python3 $T/rr/slot-mover.py 2>&1); rc=$?
chk "guard: a second hand-run mover is refused rc 75"  '75|*LOOP-ALREADY-RUNNING slot-mover*' "$rc|$o"
o=$(python3 $T/rr/slot-mover.py --once 2>&1); chk "guard: --once still runs beside it (no lock)" '*MOVER-BODY*' "$o"
wait $m1; chk "guard: the first mover ran under the lock"   '*MOVER-BODY*' "$(cat $T/m1.out)"
# review H1: signer and merge-int switch over only when the signer starts amrun by its unit (never setsid, never its cgroup)
mkdir -p $T/s9; printf 'exec 7>/tmp/x; flock -n 7 || exit 0\nsetsid nohup bash amrun.sh &\n' > $T/s9/autosign-timer.sh; printf 'exec 8>/tmp/y; flock -n 8 || exit 0\n' > $T/s9/amrun.sh
o=$(TRAIN_S9=$T/s9 I --enable signer); chk "enable: signer refused while it starts amrun with setsid" "*must start amrun with 'systemctl --user start train-merge-int'*" "$o"
o=$(TRAIN_S9=$T/s9 I --enable merge-int); chk "enable: merge-int refused likewise" "*must start amrun with*" "$o"
printf 'exec 7>/tmp/x; flock -n 7 || exit 0\nsystemctl --user start train-merge-int.service\n' > $T/s9/autosign-timer.sh
o=$(TRAIN_S9=$T/s9 I --enable signer); chk "enable: signer passes once it starts amrun by its unit" '' "$(grep -o 'must start amrun' <<< "$o")"
o=$(I --rollback merge-main); chk "rollback: disables the unit and prints the old way" '*ROLLBACK merge-main: run it as before D-4 with: cd*automerge-loop2.sh*' "$(tr '\n' ' ' <<< "$o")"
chk "rollback: called disable --now"                    '*disable --now train-merge-main.service*' "$(cat $T/sc.log)"
# 7. units: parse, deliberate stops, allow-list env, graceful-stop settings
for f in $S/train-*.service; do u=$(basename $f)
  # only lines about this unit (the box's other units print their own warnings); the agent unit may not be installed yet
  v=$(systemd-analyze --user verify "$f" 2>&1 | grep -F "$u" | grep -vE 'train-build-agent.service not found' || true)
  chk "unit $u: systemd-analyze verify clean"            '' "$v"
  chk "unit $u: IgnoreSIGPIPE=no (a pipe here exits 141, not 1)" '1' "$(grep -c '^IgnoreSIGPIPE=no$' $f)"
  case $u in train-build-agent.service) continue;; esac
  chk "unit $u: env -i allow-list"                       '*ExecStart=/usr/bin/env -i HOME=*' "$(grep ^ExecStart= $f)"
  case $u in train-merge-int.service|train-signer.service) rs='Restart=always';; *) rs='Restart=on-failure';; esac   # merge-int: an empty-queue exit 0 must come back; signer: any exit must (XO panel 12 Dec)
  chk "unit $u: KillMode=mixed + $rs"                     '2' "$(grep -cE "^(KillMode=mixed|$rs)\$" $f)"
  w=$(grep -oE 'TRAIN_STOP_WAIT_S=[0-9]+' $f | cut -d= -f2); to=$(grep -oE '^TimeoutStopSec=[0-9]+' $f | cut -d= -f2)
  chk "unit $u: TimeoutStopSec > the round wait"         '1' "$([ "$to" -gt "$w" ] && echo 1 || echo "$to <= $w")"
done
# 17 Dec 2026 (observer 21:13 AEDT): units for the loops a fleet-box reboot dropped. rampg must name worker_b itself (env -i
# clears the hand copy's RAMPG_SYNC_HOSTS and the script's default names the deleted worker_a); headcache starts after the
# /tmp/lane_six refill, and its hand copy beside the unit is allowed (atomic writes of the same answer).
chk "rampg: the unit names only worker_b"                 '*env -i *RAMPG_SYNC_HOSTS=worker_b *one-copy.sh rampg-avoid-sync*' "$(grep ^ExecStart= $S/train-rampg-avoid-sync.service)"
chk "headcache: the unit starts after the /tmp/lane_six refill" 'After=l6-lane_six-restore.service Wants=l6-lane_six-restore.service' "$(grep -E '^(After|Wants)=' $S/train-headcache.service | tr '\n' ' ' | sed 's/ $//')"
chk "headcache: the unit writes the live cache path"      '*HEADCACHE_OUT=/var/tmp/example-lane/rr/pr-heads.tsv *one-copy.sh headcache /bin/bash /tmp/lane_six/headcache-writer.sh' "$(grep ^ExecStart= $S/train-headcache.service)"
o=$(I --enable headcache); chk "enable: headcache needs no script guard" '' "$(grep -oE 'would not be refused|unknown loop' <<< "$o")"
o=$(I --rollback headcache); chk "rollback: headcache prints its old start line" '*ROLLBACK headcache*systemd-run --user --unit=l6-headcache*headcache-writer.sh*' "$(tr '\n' ' ' <<< "$o")"
chk "merge-main: 2 TREE-DIFF and 7 FOREIGN-TIP never restart" 'RestartPreventExitStatus=2 7' "$(grep ^RestartPreventExitStatus $S/train-merge-main.service)"
chk "merge-int: 2 never restarts"                        'RestartPreventExitStatus=2' "$(grep ^RestartPreventExitStatus $S/train-merge-int.service)"
chk "merge-int: no start while AMRUN-STOPPED exists"     '*AMRUN-STOPPED*' "$(grep ^ExecCondition $S/train-merge-int.service)"
chk "merge-int: an empty-queue exit 0 restarts in 10 min" 'Restart=always RestartSec=600' "$(grep -E '^Restart(Sec)?=' $S/train-merge-int.service | tr '\n' ' ' | sed 's/ $//')"
# 8. live: SigIgn of a running service. SIGPIPE is signal 13, bit 0x1000 of the mask. The control shows the systemd default ignores
# it (so this arm can fail); under the units' setting the bit is clear. An empty read (no user manager) fails both, never passes.
sigign() { systemd-run --user --wait --pipe --quiet "$@" /bin/bash -c 'grep ^SigIgn: /proc/self/status' 2>/dev/null | awk '/^SigIgn:/{print $2}'; }
pipebit() { [ -n "$1" ] && echo $(( (16#$1 >> 12) & 1 )) || echo "no SigIgn read"; }
v=$(grep -h '^IgnoreSIGPIPE=' $S/train-*.service | sort -u)
chk "live: every unit carries the same setting"          'IgnoreSIGPIPE=no' "$v"
chk "live: control, a default service ignores SIGPIPE"   '1' "$(pipebit "$(sigign)")"
chk "live: a service with the units' $v sees SIGPIPE"    '0' "$(pipebit "$(sigign -p "$v")")"
echo "RESULT $pass passed, $fail failed"
# The signer credits a gate row only by its own final PASS line ("<gate>: PASS"), never by the count alone.
[ "$fail" = 0 ] && echo "test-services: PASS" || { echo "test-services: FAIL ($fail)"; exit 1; }
