#!/bin/bash
# cutover.sh <loop> [--old-pid <pid>] [--dry-run]: move ONE train loop from its hand-started copy to its unit train-<loop>
# (docs/CUTOVER.md). Steps: re-check, write the rollback, guard if needed, stop the old copy between rounds, confirm no
# copy, enable the unit, read back now and after 3 minutes, show a second copy is refused. Any failed step stops here and
# prints what to do; nothing is retried blindly.
#
#   cutover.sh guest-intake                    old copy = transient unit l6-guest-intake
#   cutover.sh union-prune --old-pid 4068976   old copy = a shell in the harness scope, stopped by that exact pid
#   cutover.sh --readback <loop> [since]       read-back only (read-only)
#   cutover.sh --rollback <loop>               disable the unit and print the old start line
set -u
HERE=$(cd "$(dirname "$0")" && pwd); INST="$HERE/../services/install.sh"
RR=${TRAIN_RR:-/var/tmp/example-lane/rr}; S9=${TRAIN_S9:-/var/tmp/lane-nine}; ST=${TRAIN_V3_STATE:-$HOME/train-v3}/cutover
declare -A OLD_UNIT=([guest-intake]=l6-guest-intake [rampg-avoid-sync]=l6-rampg-avoid-sync [autocover]=l6-autocover
  [slot-mover]=l6-slot-mover [merge-main]=l6-automerge-loop2 [headcache]=l6-headcache)
declare -A NEEDS_GUARD=([rampg-avoid-sync]=1 [autocover]=1 [slot-mover]=1 [merge-main]=1)
# a file or folder whose modification time moves each round of the loop
declare -A PROOF=([guest-intake]=$RR/guest-state/open.json [rampg-avoid-sync]=$RR/loop-logs/train-rampg-avoid-sync.out
  [autocover]=$RR/autocover.log [slot-mover]=$RR/loop-logs/train-slot-mover.out [union-prune]=$S9/union/prune-loop.log
  [merge-main]=$RR/main-tip-guard.log [headcache]=$RR/pr-heads.tsv [signer]=$S9/autosign-timer.log [merge-int]=$S9/amrun.log [build-agent]=/run/user/$(id -u)/nostromo-build.agent)
declare -A PERIOD=([guest-intake]=140 [rampg-avoid-sync]=40 [autocover]=700 [slot-mover]=120 [union-prune]=140 [merge-main]=120 [headcache]=90
  [signer]=1800 [merge-int]=300 [build-agent]=1)
say() { echo "$(date -u +%TZ) $*"; }
die() { say "CUTOVER-STOP $*"; exit 1; }

between_rounds() {   # between_rounds <pid>: 0 when every process under it is a shell or a sleep (with at least one sleep),
  local t c n=0     # or it has no children and itself sleeps (python time.sleep)
  tree() { local k; for k in $(cat /proc/"$1"/task/*/children 2>/dev/null); do echo "$k"; tree "$k"; done; }
  t=$(tree "$1")
  for c in $t; do case "$(cat /proc/"$c"/comm 2>/dev/null)" in sleep) n=$((n + 1));; bash|sh|'') ;; *) return 1;; esac; done
  [ $n -gt 0 ] && return 0
  [ -z "$t" ] && grep -q nanosleep /proc/"$1"/wchan 2>/dev/null
}

cg_strays() {   # cg_strays <unit> <pid>: print each process in the unit's cgroup (and its sub-cgroups) that is not <pid> or under it.
  # A loop that starts work with setsid (autocover.sh: cover_finish, the auto-one sweep) leaves it in the cgroup but outside the
  # loop's tree, where between_rounds cannot see it, and a stop of the unit kills it (observer 17 Dec 2026 21:20 AEDT).
  local u=$1 pid=$2 cg root=${CUTOVER_CGROOT:-/sys/fs/cgroup} mine p
  cg=$(systemctl --user show -p ControlGroup --value "$u" 2>/dev/null); [ -n "$cg" ] || { echo "no-cgroup"; return; }
  tree() { local k; for k in $(cat /proc/"$1"/task/*/children 2>/dev/null); do echo "$k"; tree "$k"; done; }
  mine=" $pid $(tree "$pid" | tr '\n' ' ') "
  for p in $(find "$root$cg" -name cgroup.procs -exec cat {} + 2>/dev/null); do
    case "$mine" in *" $p "*) ;; *) echo "$p $(cat /proc/"$p"/comm 2>/dev/null) $(tr '\0' ' ' < /proc/"$p"/cmdline 2>/dev/null | cut -c1-100)";; esac
  done
}
quiet() {   # quiet <unit-or-empty> <pid>: between rounds, and (for a unit) nothing else alive in its cgroup
  between_rounds "$2" || return 1
  [ -z "$1" ] && return 0
  [ -z "$(cg_strays "$1" "$2")" ]
}
[ "${CUTOVER_LIB:-0}" = 1 ] && return 0 2>/dev/null
readback() {   # readback <loop> <since-epoch>: read-only; prints PASS/FAIL lines, returns 1 on any FAIL
  local l=$1 s=${2:-0} f=0 u=train-$1 a e mp nr hp lm chk
  a=$(systemctl --user is-active "$u" 2>/dev/null); e=$(systemctl --user is-enabled "$u" 2>/dev/null)
  mp=$(systemctl --user show -p MainPID --value "$u"); nr=$(systemctl --user show -p NRestarts --value "$u")
  [ "$a" = active ] && [ "$e" = enabled ] && [ "$nr" = 0 ] && echo "PASS $u $e $a pid $mp restarts $nr" || { echo "FAIL $u ${e:-?} ${a:-?} pid $mp restarts $nr"; f=1; }
  chk=$(bash "$INST" --check 2>&1 | grep -E "^$l \|")
  case "$chk" in *"outside the unit: none"*) echo "PASS no copy outside the unit";; *) echo "FAIL copies outside the unit: ${chk##*outside the unit: }"; f=1;; esac
  if [ "$l" != build-agent ]; then
    hp=$(cat "$RR/loop-locks/$l.lock.pid" 2>/dev/null)
    case "$l" in union-prune|signer|merge-int) echo "INFO $l takes its own flock (no one-copy pid file)";;
      *) [ -n "$hp" ] && [ -d "/proc/$hp" ] && echo "PASS one-copy lock held by pid $hp" || { echo "FAIL one-copy lock holder '${hp:-none}' not alive"; f=1; };; esac
  fi
  if [ "$l" = build-agent ]; then
    SSH_AUTH_SOCK=${PROOF[$l]} ssh-add -l >/dev/null 2>&1 && echo "PASS the build agent answers and holds a key" || { echo "FAIL the build agent does not answer or holds no key"; f=1; }
  else
    lm=$(stat -c %Y "${PROOF[$l]}" 2>/dev/null || echo 0)
    [ "$lm" -ge "$s" ] && echo "PASS a round ran: ${PROOF[$l]} written $(date -u -d @"$lm" +%TZ)" || { echo "FAIL no round yet: ${PROOF[$l]} last written $(date -u -d @"$lm" +%TZ), before $(date -u -d @"$s" +%TZ)"; f=1; }
  fi
  echo "INFO unit log tail: $(tail -n 2 "$RR/loop-logs/$u.out" 2>/dev/null | cut -c1-140 | tr '\n' ' ')"
  [ $f = 0 ] && echo "READBACK OK $l" || { echo "READBACK FAIL $l"; return 1; }
}

case "${1:-}" in
  --readback) readback "${2:?loop}" "${3:-0}"; exit $?;;
  --rollback) l=${2:?loop}; bash "$INST" --rollback "$l"; echo "then start it the old way: $(cat "$ST/$l.rollback" 2>/dev/null || echo "see install.sh --rollback output")"; exit 0;;
  ""|-h|--help) sed -n 2,11p "$0"; exit 2;;
esac
L=$1; shift; OLDPID=; DRY=0
while [ $# -gt 0 ]; do case "$1" in --old-pid) OLDPID=${2:?pid}; shift 2;; --dry-run) DRY=1; shift;; *) die "unknown argument $1";; esac; done
[ -n "${PROOF[$L]:-}" ] || die "unknown loop $L"
mkdir -p "$ST" || die "cannot make $ST"
OU=${OLD_UNIT[$L]:-}

say "STEP 0 re-check"
[ "$(tr -d ' \n' < /var/tmp/build-train/claims.json 2>/dev/null)" = "[]" ] || die "a release claim is open: no cut-over"
bash "$INST" --check > "$ST/$L.check-before.txt" 2>&1; tail -n 1 "$ST/$L.check-before.txt" | grep -q 'CHECK OK' || die "install.sh --check is not OK (see $ST/$L.check-before.txt)"
if [ -n "$OU" ]; then
  [ "$(systemctl --user is-active "$OU" 2>/dev/null)" = active ] || die "old unit $OU is not active: nothing to cut over (is the loop running some other way?)"
  OLDPID=$(systemctl --user show -p MainPID --value "$OU")
  systemctl --user show "$OU" -p ExecStart -p Restart -p RuntimeMaxUSec -p KillMode > "$ST/$L.old-unit.txt"
else
  [ -n "$OLDPID" ] && [ -d "/proc/$OLDPID" ] || die "give the old copy's live pid with --old-pid"
  tr '\0' ' ' < "/proc/$OLDPID/cmdline" > "$ST/$L.old-cmdline.txt"; readlink "/proc/$OLDPID/cwd" >> "$ST/$L.old-cmdline.txt"
fi
say "old copy: ${OU:-bare process} pid $OLDPID :: $(tr '\0' ' ' < /proc/$OLDPID/cmdline | cut -c1-160)"

say "STEP 1 rollback line"
{ echo "bash $INST --rollback $L   # disable --now train-$L; then confirm no copy with: bash $INST --check | grep '^$L '"
  if [ -n "$OU" ]; then echo "# then start the old unit again with its exact command (from $ST/$L.old-unit.txt):"; echo "systemd-run --user --unit $OU <the argv in ExecStart>"
  else echo "# then start it the old way: cd $(readlink /proc/$OLDPID/cwd) && setsid nohup $(tr '\0' ' ' < /proc/$OLDPID/cmdline) >/dev/null 2>&1 &"; fi; } > "$ST/$L.rollback"
cat "$ST/$L.rollback"
T0=$(date +%s); echo "$T0" > "$ST/$L.T0"
[ $DRY = 1 ] && { say "DRY RUN: would guard=${NEEDS_GUARD[$L]:-0}, stop pid $OLDPID between rounds, enable train-$L, read back"; between_rounds "$OLDPID" && say "old copy is between rounds now" || say "old copy is mid-round now"; [ -n "$OU" ] && say "cgroup strays outside the loop's tree: $(cg_strays "$OU" "$OLDPID" | tr '\n' ';' | cut -c1-300)"; exit 0; }

if [ "${NEEDS_GUARD[$L]:-0}" = 1 ]; then
  say "STEP 2 guard"; bash "$INST" --guard "$L" || die "guard failed"
fi

say "STEP 3 stop the old copy between rounds"
ok=0; for i in $(seq 1 400); do if quiet "$OU" "$OLDPID"; then ok=1; break; fi; sleep 3; done
[ $ok = 1 ] || die "the old copy was never between rounds with an empty cgroup in 20 min: nothing stopped (strays: $([ -n "$OU" ] && cg_strays "$OU" "$OLDPID" | tr '\n' ';' | cut -c1-200))"
[ -n "$OU" ] && say "cgroup of $OU at the stop: $(systemctl --user show -p ControlGroup --value "$OU" | xargs -I{} find "${CUTOVER_CGROOT:-/sys/fs/cgroup}{}" -name cgroup.procs -exec cat {} + | while read -r p; do printf '%s:%s ' "$p" "$(cat /proc/$p/comm 2>/dev/null)"; done)"
if [ -n "$OU" ]; then systemctl --user stop "$OU" || die "systemctl stop $OU failed"
else kids=$(cat /proc/"$OLDPID"/task/*/children 2>/dev/null); kill -TERM "$OLDPID" || die "kill $OLDPID failed"; for k in $kids; do [ "$(cat /proc/"$k"/comm 2>/dev/null)" = sleep ] && kill -TERM "$k" 2>/dev/null; done; fi
for i in 1 2 3 4 5 6 7 8 9 10; do [ -d "/proc/$OLDPID" ] || break; sleep 1; done
[ -d "/proc/$OLDPID" ] && die "old pid $OLDPID is still alive after the stop: ROLL BACK is not needed (nothing was enabled); look at it"
say "old copy stopped"

say "STEP 4 no copy outside the unit"
o=$(bash "$INST" --check 2>&1 | grep -E "^$L \|"); case "$o" in *"outside the unit: none"*) say "none";; *) die "a copy still runs outside the unit: $o :: the loop is DOWN now; either stop that copy or run the rollback in $ST/$L.rollback";; esac

say "STEP 5 enable"
bash "$INST" --enable "$L" || die "enable failed: the loop is DOWN now; run the rollback in $ST/$L.rollback"

say "STEP 6 read-back now"
sleep 5; readback "$L" 0 || say "first read-back not clean yet (a round may not have run); the +3 min read-back decides"
say "waiting 3 minutes (and one period) for the second read-back"; sleep $(( 180 > PERIOD[$L] + 30 ? 180 : PERIOD[$L] + 30 ))
readback "$L" "$T0" || die "READBACK FAIL after 3 minutes: run the rollback in $ST/$L.rollback"

say "STEP 7 a second copy is refused"
case "$L" in union-prune|signer|merge-int|build-agent) say "INFO $L refuses a second copy by its own flock or ExecStartPre (not probed)";;
  *) if flock -n "$RR/loop-locks/$L.lock" true 2>/dev/null; then die "the one-copy lock for $L could be taken: a second copy would run"; else say "PASS the one-copy lock is held: a second start exits 75"; fi;; esac
say "CUTOVER-DONE $L unit train-$L pid $(systemctl --user show -p MainPID --value train-$L)"
