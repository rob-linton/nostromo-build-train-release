#!/bin/bash
# vmrun.sh: run a lane's pre-push command (flutter test / analyze, cargo test / check) on a free build helper instead
# of node_c, and bring the log back. L9, Captain's finish plan item 6 (XO 13 Dec): node_c load under 24.
#
#   cd <your worktree or a subfolder of it>
#   nostromo-slice run -- vmrun.sh --lane L4 [--vm <name>] [--minutes 20] -- <command ...>
#
# The command runs in the same subfolder of the copy as your current folder in the worktree.
#   e.g.  cd frontend && vmrun.sh --lane L7 -- flutter test test/features/admin
#         cd backend  && vmrun.sh --lane L4 -- cargo test -p sample_project-api --test pr_2026_12_13_x
# Exit: the command's own code; 3 = NO HELPER FREE (never fall back to local cargo/flutter on node_c: retry later or ask L6 for a row); 4 = the command never
# ran or never reported its end (NEVER read as a pass); 2 = bad usage.
#
# Helpers, tried in this order (XO 13 Dec):
#   fleet  node_a-developer2 192.0.2.43, node_b-developer1 192.0.2.130, node_b-developer2 192.0.2.138 (the fleet's own, Captain's
#          node_a/node_b GO): login developer@ with ~/.review-disabled/identity-unavailable, host keys pinned in ~/.ssh/known_hosts. One
#          job per helper: flock -n on ~/.prepush.lock (its text names the holder). Copy in ~/prepush/<lane>/, one
#          shared cargo target ~/prepush/target (cargo jobs: one copy ~/prepush/wt for all lanes, see the copy step).
#   bvm    node_d buildnode_a (VMID 9300) and buildnode_b (9400), only when running and free under the shared
#          BUILD-VM-IN-USE.lock protocol (build-vm-queue.sh bvm hold, legacy locks too), disk above the floor, and
#          ~/flutter-3.47.5 for flutter jobs. buildnode_c (9600) is L6's: never used. Copy in ~/offload/vmwt.
# Never queues behind anyone; never starts, stops or changes a host outside its own prepush/offload folders. The lock
# is held across the copy AND the run. The command's end line carries a per-run nonce, so a dropped ssh or output
# that imitates it can never read as a pass.
set -u
HERE=$(cd "$(dirname "$(readlink -f "$0")")" && pwd)
QUEUE=${VMRUN_QUEUE:-$HERE/bvm-queue.sh}
BVM_KH=${VMRUN_BVM_KNOWN_HOSTS:-$HERE/known_hosts}
FLEET_KH=${VMRUN_FLEET_KNOWN_HOSTS:-$HOME/.ssh/known_hosts}
FLEET_KEY=${VMRUN_FLEET_KEY:-$HOME/.review-disabled/identity-unavailable}
SSM=${VMRUN_SSM:/nonexistent/review/credential-helper-disabled}
SSH=${VMRUN_SSH:-ssh}; RSYNC=${VMRUN_RSYNC:-rsync}
LOGDIR=${VMRUN_LOGDIR:-/var/tmp/vmrun-logs}
FLUTTER_DIR=flutter-3.47.5          # on the node_d VMs (no longer used for flutter: XO 13 Dec, fleet helpers only)
FLUTTER_VERSION=${VMRUN_FLUTTER_VERSION:-3.47.5}   # node_c / CI's Flutter; a fleet helper with another version is skipped
# kind|name|user@addr|key (file, or ssm:<name>)|bvm legacy locks
HOSTS=${VMRUN_HOSTS:-"fleet|node_a-developer2|contact-5ec9ae@example.invalid|$FLEET_KEY|
fleet|node_b-developer1|contact-18ff4c@example.invalid|$FLEET_KEY|
bvm|buildnode_a|contact-489077@example.invalid|ssm:/nottracked/example-observer/ssh-node_d-buildnode_a-0720c8b.txt|/tmp/rb-slot1.lock /tmp/rb-slot2.lock /tmp/rb-slot3.lock /home/builduser/.train.lock
bvm|buildnode_b|contact-721780@example.invalid|ssm:/nottracked/example-observer/ssh-node_d-buildnode_b-runner.txt|/home/builduser/.train.lock"}

lane=${NOSTROMO_LANE:-lane}; want=""; mins=20
while [ $# -gt 0 ]; do
  case $1 in
    --lane) lane=${2:?}; shift 2;;
    --vm) want=${2:?}; shift 2;;
    --minutes) mins=${2:?}; shift 2;;
    --) shift; break;;
    *) echo "usage: vmrun.sh [--lane L] [--vm <helper>] [--minutes N] -- <command ...>" >&2; exit 2;;
  esac
done
[ $# -gt 0 ] || { echo "vmrun: no command (put it after --)" >&2; exit 2; }
[[ $lane =~ ^[A-Za-z0-9_-]+$ ]] || { echo "vmrun: bad --lane" >&2; exit 2; }
[[ $mins =~ ^[0-9]+$ ]] || { echo "vmrun: bad --minutes" >&2; exit 2; }
if [ -n "$want" ] && ! cut -d'|' -f2 <<< "$HOSTS" | grep -qx -- "$want"; then
  echo "vmrun: --vm must be one of: $(cut -d'|' -f2 <<< "$HOSTS" | tr '\n' ' ')(buildnode_c is L6's)" >&2; exit 2
fi
ROOT=$(git rev-parse --show-toplevel 2>/dev/null) || { echo "vmrun: run it inside a git worktree" >&2; exit 2; }
REL=${PWD#"$ROOT"}; REL=${REL#/}
CMD=$(printf '%q ' "$@")
case " $* " in *flutter*|*dart\ *) kind=flutter; floor=${VMRUN_FLOOR_FLUTTER_GB:-6};;
               *cargo*) kind=cargo; floor=${VMRUN_FLOOR_CARGO_GB:-25};;
               *) kind=other; floor=${VMRUN_FLOOR_OTHER_GB:-6};; esac
# L9 24 Dec (XO YES, 18:2xZ): a cargo test run gets a database of its own. Without it every run on a helper shared the
# default database `sample_project`, and a branch's migrations stuck there ("migration ... previously applied but is missing"
# for every later run of main: node_a, 23 Dec, four lanes stalled). The run goes through the copy's scripts/test-lane.sh
# (a fresh sample_project_test_l<N> per run, migrated, dropped at the end) when the copy has it and the helper's Postgres
# answers; otherwise it runs as before and says so (VMRUN-TEST-LANE off). A command that already names test-lane.sh or
# nextest-lanes.sh is left alone. VMRUN_NO_TEST_LANE=1 = off.
LANEWRAP=0
if [ $kind = cargo ] && [ -z "${VMRUN_NO_TEST_LANE:-}" ] && [[ " $* " =~ [[:space:]]cargo([[:space:]]+[+-][^[:space:]]*)*[[:space:]]+(test|nextest)[[:space:]] ]] \
   && [[ " $* " != *test-lane.sh* ]] && [[ " $* " != *nextest-lanes.sh* ]]; then LANEWRAP=1; fi
WT=$(basename "$ROOT")
mkdir -p "$LOGDIR"; LOG="$LOGDIR/$lane-$WT-$(date -u +%Y%m%dT%H%M%SZ)-$$.log"
QTEXT=$(printf %q "$(cat "$QUEUE")") || { echo "vmrun: cannot read $QUEUE" >&2; exit 2; }

umask 077
K=$(mktemp -d "${VMRUN_KEYDIR:-/var/tmp}/vmrun-k.XXXXXX")
HW=""; HOLD_PID=""
# L9 24 Dec: the write goes in a subshell. After a BUSY answer the hold session has already ended, and a write to its
# closed pipe raised SIGPIPE in vmrun itself: it died with 141 (no log, no NO-HELPER-FREE line) instead of exiting 3.
release() { if [ -n "$HW" ]; then ( echo leave >&"$HW" ) 2>/dev/null; exec {HW}>&-; HW=""; fi
            [ -n "${HOLD_PID-}" ] && wait "$HOLD_PID" 2>/dev/null; HOLD_PID=""; }
trap 'release; rm -rf "$K"' EXIT
sshh() { "$SSH" -i "$KEY" -o IdentitiesOnly=yes -o BatchMode=yes -o StrictHostKeyChecking=yes \
  -o UserKnownHostsFile="$KHF" -o ConnectTimeout=8 -o ServerAliveInterval=30 "$UA" "$@"; }

# take(): start a hold session on the current host; HELD within VMRUN_TAKE_S = ours, anything else = move on.
take() {   # $1 = the remote hold command
  coproc HOLD { sshh "$1" 2>>"$LOG"; }
  HW=${HOLD[1]-}; local hr=${HOLD[0]-} line end=$(( SECONDS + ${VMRUN_TAKE_S:-45} ))
  TAKE=none
  [ -n "$hr" ] || { HW=""; release; return 1; }   # the session already ended
  while [ $SECONDS -lt $end ]; do
    if IFS= read -r -t 5 -u "$hr" line; then
      case $line in HELD) TAKE=held; return 0;; BUSY*|LOWDISK*|NOFLUTTER*) TAKE=$line; break;; esac
    else [ $? -gt 128 ] || break; fi      # >128 = read timed out (keep waiting); else EOF: the session ended
  done
  release; return 1
}

pick=""; why=""
while IFS='|' read -r hk name UA key legacy; do
  [ -n "$name" ] || continue
  [ -z "$want" ] || [ "$want" = "$name" ] || continue
  case $key in
    ssm:*) KEY=$K/$name; python3 "$SSM" get "${key#ssm:}" --out "$KEY" >/dev/null 2>&1 || { why="$why $name:no-key"; continue; };;
    *) KEY=$key; [ -r "$KEY" ] || { why="$why $name:no-key"; continue; };;
  esac
  if [ "$hk" = bvm ] && [ $kind = flutter ]; then why="$why $name:flutter-fleet-only(XO)"; continue; fi   # XO 13 Dec: Flutter work goes to the fleet helpers, never buildnode_a/buildnode_b
  if [ "$hk" = fleet ]; then
    KHF=$FLEET_KH; RDIR="prepush/wt"; [ $kind = flutter ] && RDIR="prepush/$lane"; TGT="prepush/target"; PFX=${VMRUN_FLEET_PATH:-"/usr/local/bin:\$HOME/.cargo/bin"}
    fl=""; [ $kind = flutter ] && fl="command -v flutter >/dev/null || { echo NOFLUTTER; exit 0; }; flutter --version 2>/dev/null | head -n 1 | grep -q '^Flutter ${FLUTTER_VERSION//./\\.} ' || { echo NOFLUTTER-VERSION; exit 0; };"
    hold="export PATH=$PFX:\$PATH; $fl gb=\$(( \$(df --output=avail -B1 ~ | tail -1) / 1073741824 )); [ \$gb -ge $floor ] || { echo LOWDISK \$gb; exit 0; }
exec 9<>~/.prepush.lock || exit 1; flock -n 9 || { echo BUSY \$(head -c 160 ~/.prepush.lock); exit 0; }
printf 'HOLDER lane=%s host=%s purpose=%s since=%s pid=%s expected_minutes=%s\n' $(printf %q "$lane") $(printf %q "$(hostname -s)") $(printf %q "vmrun $kind") \$(date -u +%FT%TZ) \$\$ $mins > ~/.prepush.lock
echo HELD; cat >/dev/null; : > ~/.prepush.lock"
    take "bash -c $(printf %q "$hold")" || { t=${TAKE// /-}; why="$why $name:${t:0:70}"; continue; }
  else
    KHF=$BVM_KH; RDIR="offload/vmwt"; TGT="offload/target"; PFX="\$HOME/$FLUTTER_DIR/bin:\$HOME/.cargo/bin"
    st=$(sshh "BVM_LEGACY=$(printf %q "$legacy") bash -c $QTEXT bvm status; echo FLUTTER \$( [ -x ~/$FLUTTER_DIR/bin/flutter ] && echo yes || echo no); echo AVAILGB \$(( \$(df --output=avail -B1 ~ | tail -1) / 1073741824 ))" </dev/null 2>/dev/null) \
      || { why="$why $name:unreachable"; continue; }
    grep -q '^AVAILGB [0-9]' <<< "$st" || { why="$why $name:status-unreadable"; continue; }
    if grep -q '^LOCK HELD' <<< "$st"; then why="$why $name:lock-held"; continue; fi
    if sed -n '/^TEXT$/,$p' <<< "$st" | grep -qE '^(HOLDER|WAITING)'; then why="$why $name:queue-line"; continue; fi
    gb=$(grep -m1 '^AVAILGB' <<< "$st" | cut -d' ' -f2)
    [ "$gb" -ge "$floor" ] || { why="$why $name:disk-${gb}G<${floor}G"; continue; }
    if [ $kind = flutter ] && ! grep -q '^FLUTTER yes' <<< "$st"; then why="$why $name:no-$FLUTTER_DIR"; continue; fi
    renv=$(printf 'HH=%q LN=%q FL=nostromo-node_c LA=%q PU=%q MI=%q BVM_LEGACY=%q' \
      "$(hostname -s)" "$USER" "$lane" "vmrun pre-push $kind" "$mins" "$legacy")
    take "env $renv bash -c $QTEXT bvm hold" || { why="$why $name:taken-before-hold"; continue; }
  fi
  pick=$name; break
done <<< "$HOSTS"
if [ -z "$pick" ]; then
  echo "VMRUN NO-HELPER-FREE:$why"
  echo "VMRUN do NOT run cargo or flutter on node_c (standing order): retry in a few minutes, or ask L6 for a row"
  exit 3
fi
[ -n "$why" ] && echo "VMRUN skipped:$why" | tee -a "$LOG"
echo "VMRUN HELD $pick kind=$kind lane=$lane wt=$WT rel=${REL:-.} $(date -u +%TZ) log=$LOG" | tee -a "$LOG"

# L5 20 Dec (vmrun orphans): a killed vmrun drops its ssh and its hold, but the remote command runs on (a cargo step
# writing to a file never meets SIGPIPE), so the next run on that helper shared its copy and /tmp with the orphan. Each run
# writes its process group and nonce to ~/.vmrun-run.pg; under the next hold, a group still alive whose processes carry
# that run's VMRUN_RUN nonce is an orphan (the hold proves no live run owns the helper) and is stopped before the copy.
REAP='f=~/.vmrun-run.pg; if [ -s "$f" ]; then read -r pg nonce < "$f"; me=$(ps -o pgid= $$ | tr -d " ")
if [ -n "$pg" ] && [ -n "$nonce" ] && [ "$pg" != "$me" ]; then hit=""
for p in $(pgrep -g "$pg" 2>/dev/null); do grep -qa "VMRUN_RUN=$nonce" /proc/$p/environ 2>/dev/null && { hit=1; break; }; done
if [ -n "$hit" ]; then echo "VMRUN-REAP orphan of an earlier run stopped: pgid=$pg run=$nonce"; kill -TERM -- -"$pg" 2>/dev/null
for i in 1 2 3 4 5 6 7 8 9 10; do pgrep -g "$pg" >/dev/null 2>&1 || break; sleep 1; done; kill -KILL -- -"$pg" 2>/dev/null; fi; fi; fi; rm -f "$f"'
sshh "bash -c $(printf %q "$REAP")" </dev/null 2>&1 | tee -a "$LOG"

# --- copy the worktree (no .git, no build outputs) into the helper's copy, under the hold
sshh "mkdir -p ~/$RDIR ~/$TGT" </dev/null || { echo "VMRUN mkdir failed on $pick" | tee -a "$LOG"; exit 4; }
t0=$SECONDS
# L3 17 Dec (stale crates): every lane shares one cargo target, and cargo decides "unchanged" by file times alone. rsync -a into a
# folder per lane kept the worktree's old times, so a crate another lane had built LATER passed for this lane's own: a run
# could compile against another lane's source, red or green. Now every cargo run uses ONE copy per helper (the lock above keeps
# it to one job at a time), compared by content (--checksum) and without -t: a file whose content differs from the last run is
# written with the time of NOW, newer than anything built before, and is rebuilt; an unchanged file keeps its time and stays
# cached. Flutter never uses the cargo target: its copy per lane and -a stay.
times=(-rlpgoD --checksum); [ $kind = flutter ] && times=(-a)
if ! "$RSYNC" "${times[@]}" --delete --exclude=/.git --exclude=target/ --exclude=/frontend/build/ --exclude=/chat/build/ \
     --exclude=.dart_tool/ --exclude=node_modules/ \
     -e "$SSH -i $KEY -o IdentitiesOnly=yes -o BatchMode=yes -o StrictHostKeyChecking=yes -o UserKnownHostsFile=$KHF" \
     "$ROOT/" "$UA:$RDIR/" >>"$LOG" 2>&1; then
  echo "VMRUN rsync failed (see $LOG)" | tee -a "$LOG"; exit 4
fi
echo "VMRUN copied in $((SECONDS - t0))s" | tee -a "$LOG"

# --- run; the end line carries a per-run nonce
# XO 14 Dec 18:5x AEDT: no incremental cache in the shared prepush target (it reached 88 G of 115 G on node_a, against the 120 GB tip-check guard); the train builds the same way.
pre="cd ~/$RDIR/${REL} && export PATH=$PFX:\$PATH CARGO_TARGET_DIR=\$HOME/$TGT CARGO_INCREMENTAL=0 CARGO_PROFILE_DEV_DEBUG=0 CARGO_PROFILE_DEV_STRIP=symbols CARGO_PROFILE_TEST_DEBUG=0 CARGO_PROFILE_TEST_STRIP=symbols"
# L2 15 Dec (fold OUT_DIR hazard): every lane shares one CARGO_TARGET_DIR, so sample_project-api-test-fold's OUT_DIR is shared and its
# build.rs (absolute #[path] lines, rerun-if-changed on the last lane's tests/) can compile ANOTHER lane's test files; rsync -a keeps
# source mtimes, so nothing reruns it. Touch the two fold generators so every run regenerates the fold from THIS copy.
[ $kind = flutter ] || pre="$pre && { touch ~/$RDIR/backend/crates/sample_project-api-test-fold/build.rs ~/$RDIR/backend/crates/sample_project-api/tests/fold/build_fold.rs 2>/dev/null; true; }"
[ $kind = flutter ] && pre="$pre && (flutter pub get >/dev/null 2>&1 || flutter pub get)"
if [ $LANEWRAP = 1 ]; then
  CMD="{ if [ -f ~/$RDIR/scripts/test-lane.sh ] && psql -h \${SAMPLECI_TEST_PG_HOST:-localhost} -d postgres -XAtqc 'select 1' >/dev/null 2>&1; then echo 'VMRUN-TEST-LANE on: a database of its own (scripts/test-lane.sh)'; bash ~/$RDIR/scripts/test-lane.sh $CMD; else echo 'VMRUN-TEST-LANE off: no scripts/test-lane.sh in the copy or no Postgres on this helper: the shared default database is used'; $CMD; fi; }"
fi
NONCE=$(od -An -N8 -tx8 /dev/urandom | tr -d ' ')
RCMD="export VMRUN_RUN=$NONCE; echo \"\$(ps -o pgid= \$\$ | tr -d ' ') $NONCE\" > ~/.vmrun-run.pg; echo VMRUN-START \$(hostname) \$(date -u +%FT%TZ); ($pre && $CMD); r=\$?; rm -f ~/.vmrun-run.pg; echo VMRUN-RC-$NONCE=\$r; exit \$r"
sshh "bash -c $(printf %q "$RCMD")" </dev/null 2>&1 | tee -a "$LOG"
src=${PIPESTATUS[0]}
release
rc=$(grep -a "^VMRUN-RC-$NONCE=" "$LOG" | tail -n 1 | cut -d= -f2)
if ! [[ "$rc" =~ ^[0-9]+$ ]]; then
  echo "VMRUN the command never reported its end (ssh rc=$src): NOT a pass. Log: $LOG" | tee -a "$LOG"; exit 4
fi
# XO/observer 18 Dec 21:22 AEDT (node_b ENOSPC run printed VMRUN END rc=0): a run whose log shows a full disk is not a result,
# green or red. It ends 4 ("never read as a pass"), as a lost run does.
if grep -aqE "No space left on device|os error 28" "$LOG"; then
  echo "VMRUN the run hit a full disk (ENOSPC, command rc=$rc, host=$pick): NOT a result, green or red. Log: $LOG" | tee -a "$LOG"; exit 4
fi
echo "VMRUN END rc=$rc host=$pick log=$LOG" | tee -a "$LOG"
exit "$rc"
