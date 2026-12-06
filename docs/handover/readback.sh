#!/bin/bash
# readback.sh [since_epoch]: D-4 guest-intake read-back. Read-only. Prints one PASS/FAIL line per check, then READBACK OK|FAIL.
RR=/var/tmp/example-lane/rr; S=${1:-0}; f=0; ok() { echo "PASS $*"; }; bad() { echo "FAIL $*"; f=1; }
a=$(systemctl --user is-active train-guest-intake); e=$(systemctl --user is-enabled train-guest-intake 2>/dev/null)
mp=$(systemctl --user show -p MainPID --value train-guest-intake); nr=$(systemctl --user show -p NRestarts --value train-guest-intake)
[ "$a" = active ] && [ "$e" = enabled ] && ok "train-guest-intake $e $a pid $mp restarts $nr" || bad "train-guest-intake $e $a pid $mp restarts $nr"
o=$(systemctl --user is-active l6-guest-intake 2>/dev/null); [ "$o" != active ] && ok "old l6-guest-intake $o" || bad "old l6-guest-intake still $o"
n=0; m=0; for p in /proc/[0-9]*; do c=$( { tr '\0' ' ' < $p/cmdline; } 2>/dev/null) || continue
  case "$c" in *guest-intake-loop.sh*|*"guest-intake.py"*) case "$c" in *readback*|*grep*|*install.sh*) continue;; esac
    n=$((n+1)); grep -q '/train-guest-intake.service' $p/cgroup 2>/dev/null || { m=$((m+1)); echo "  outside: ${p#/proc/} ${c:0:100}"; };; esac; done
[ $m = 0 ] && [ $n -ge 1 ] && ok "copies: $n process(es), all in train-guest-intake's cgroup" || bad "copies: $n, outside the unit: $m"
hp=$(cat $RR/loop-locks/guest-intake.lock.pid 2>/dev/null); [ -n "$hp" ] && [ -d /proc/$hp ] && ok "one-copy lock held by pid $hp" || bad "one-copy lock holder '${hp:-none}' not alive"
lm=$(stat -c %Y $RR/guest-state/open.json); [ $lm -ge $S ] && ok "pass ran: guest-state/open.json written at $(date -u -d @$lm +%TZ) (>= since $(date -u -d @$S +%TZ))" || bad "guest-state/open.json last written $(date -u -d @$lm +%TZ), before since $(date -u -d @$S +%TZ)"
echo "INFO intake.log last line: $(tail -n 1 $RR/guest-state/intake.log | cut -c1-110)"
t=$(tail -n 2 $RR/loop-logs/train-guest-intake.out 2>/dev/null | cut -c1-120 | tr '\n' ' '); echo "INFO unit log tail: ${t:-<empty>}"
echo "INFO --check: $(bash /var/tmp/lane_six/progD-179dbf0e/scripts/buildtrain/services/install.sh --check 2>&1 | grep -E '^guest-intake ' | cut -c1-200)"
[ $f = 0 ] && echo "READBACK OK" || { echo "READBACK FAIL"; exit 1; }
