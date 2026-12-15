#!/usr/bin/env bash
# api-tick.sh: main's API tests every 4 hours on node_d buildnode_a (the Captain, 13 Dec 2026 /blockers: "Every 4 hours";
# 15 Dec ~00:48Z: "I need the scheduled ful jobs off the build train immediately"; observer 16 Dec 2026 ~08:45 AEDT:
# run them on buildnode_a at 4-hour marks, at a step boundary of whatever pass is in hand, never killing a step).
#
# One call = at most one tick. sched-loop.sh calls it before every step and when idle, so a tick starts at the first
# step boundary after a mark (00, 04, 08, 12, 16, 20 UTC). It is a separate file so a new copy takes effect at the next
# call, not at the end of a pass.
#
# A tick runs T:whole (scripts/check-tests-lane.sh --all: every sample_project-api test program with the 13 API features,
# and every other crate's tests; 1.5-1.6 h on buildnode_a) at main's tip, IN PLACE in the clone no pass is using: the main
# clone, or the int clone while a main pass is in hand (its first argument names the pass: main, int, or empty when
# idle). In place, never a worktree: git rewrites only the files that differ, so cargo's mtime freshness stays right
# and the build stays warm (a fresh worktree stamps every file new and rebuilt ~77 crates a row, measured 12 Dec;
# a worktree sharing a target could also leave a later build trusting another checkout's artifacts).
# Slot databases are its own (LC_DB_PREFIX=sample_project_tick), never the pass's.
# It runs nothing when: no mark has passed since the last tick; main's tip already had a green API run on buildnode_a
# (~/fsched/api-green: a tick, or a main pass's T:whole rc 0); or another tick holds ~/fsched/api-tick.lock.
# Result: ~/fsched/res/apitick-main-<s8>.res (not fsched-*: the pass readers never see it) (the loop's line format, then END), which fsched-sync.sh copies to
# the fleet box; a red there gets an OWNER XO line in rr/lintcut/state/owners.log with main's merges since the last green.
#
# Env: APITICK_DRY=1 prints the decision and runs nothing, writes nothing. APITICK_NOW (epoch, tests), APITICK_H (4).
set -u
R=${APITICK_R:-$HOME/fsched}; H=${APITICK_H:-4}; DRY=${APITICK_DRY:-0}
now=${APITICK_NOW:-$(date +%s)}; per=$(( H * 3600 ))
counts() { # tests-run and failed from one log: nextest's Summary line, else the sum of cargo's "test result" lines
  local s; s=$(grep -aE '^ *Summary \[' "$1" | tail -n 1)
  if [ -n "$s" ]; then echo "$s" | awk '{for(i=1;i<=NF;i++){if($(i+1)=="tests"&&$(i+2)=="run:")r=$i; if($(i+1)~/^failed/)f=$i}} END{print r+0, f+0}'
  elif grep -qaE '^test result:' "$1"; then grep -aE '^test result:' "$1" | awk '{for(i=1;i<=NF;i++){if($(i+1)~/^passed/)p+=$i; if($(i+1)~/^failed/)f+=$i}} END{print p+f+0, f+0}'
  else grep -aoE '^[0-9:]+ \+[0-9]+( ~[0-9]+)?( -[0-9]+)?:' "$1" | tail -n 1 | sed -E 's/^[0-9:]+ \+([0-9]+)( ~[0-9]+)?( -([0-9]+))?:/\1 \4/' | awk '{print $1+$2+0, $2+0}' | grep . || echo "0 0"; fi
}
# the loop's own environment (PATH with cargo, the CARGO_* build flags): inherited when the loop calls this; read from the
# loop script when run by hand, so both build the same way (other flags would rebuild the warm target from cold)
[ -n "${CARGO_PROFILE_TEST_DEBUG:-}" ] || eval "$(grep -E '^export (PATH|CARGO_[A-Z_]+)=' "$R/sched-loop.sh" 2>/dev/null)"
log() { [ "$DRY" = 1 ] && echo "APITICK $*" || echo "$(date -u +%FT%TZ) APITICK $*" >> "$R/loop.log"; }

P=${1:-}; C=main; [ "$P" = main ] && C=int
exec 8>"$R/api-tick.lock"; flock -n 8 || { log "SKIP another tick runs"; exit 0; }
due=$(cat "$R/api-due" 2>/dev/null || echo 0)
[ "$now" -ge "$due" ] || { [ "$DRY" = 1 ] && log "NOT-DUE next=$(date -u -d @"$due" +%FT%TZ)"; exit 0; }
next=$(( (now / per + 1) * per ))
git -C "$R/$C" fetch -q origin main 2>/dev/null || { log "SKIP main fetch failed in the $C clone (retry at the next step)"; exit 0; }
s=$(git -C "$R/$C" rev-parse FETCH_HEAD); s8=${s:0:8}
if [ "$(cat "$R/api-green" 2>/dev/null)" = "$s" ]; then
  log "SKIP main $s8 already green on buildnode_a"; [ "$DRY" = 1 ] || echo "$next" > "$R/api-due"; exit 0; fi
fr=$(df --output=avail -BG / | tail -n 1 | tr -dc 0-9)
# a tick never fills the disk under the pass in hand: under APITICK_MIN_FREE_GB (25) it waits for the next step boundary
[ "$fr" -ge "${APITICK_MIN_FREE_GB:-25}" ] || { log "SKIP main $s8: ${fr}G free, under ${APITICK_MIN_FREE_GB:-25}G (retry at the next step)"; exit 0; }
command -v cargo >/dev/null || { log "SKIP main $s8: no cargo on PATH (retry at the next step)"; exit 0; }
log "RUN main $s8 in the $C clone (pass in hand: ${P:-none}; mark passed; next $(date -u -d @"$next" +%FT%TZ))"
[ "$DRY" = 1 ] && exit 0
echo "$next" > "$R/api-due"

W=$R/$C; L=$R/logs/apitick-$s8; mkdir -p "$L" "$R/res"; res="$R/res/apitick-main-$s8.res"; : > "$res.part"
git -C "$W" checkout -q --detach "$s" || { log "SKIP checkout of $s8 in the $C clone failed"; rm -f "$res.part"; exit 0; }
# the int clone now holds main's tip; the next int pass checks its own tip out in place (sched-loop.sh fetch + checkout)
f0=$(df --output=avail -BG / | tail -n 1 | tr -dc 0-9)
# the KMIP test server: the tick needs it when its commit has the lane's kmip_interop_env, as the pass does
unset CHECK_TESTS_LANE_KMIP; kstarted=0
if grep -q 'kmip_interop_env' "$W/scripts/check-tests-lane.sh" 2>/dev/null; then
  export CHECK_TESTS_LANE_KMIP=require
  if ! (exec 3<>/dev/tcp/127.0.0.1/5696) 2>/dev/null; then
    ( cd "$W" && timeout 900 bash scripts/kmip-test-server/start.sh start ) > "$L/kmip-start.log" 2>&1 8>&-; kstarted=1; fi
fi
# the storage daemon for storaged_real, as the loop's whole step has it
unset SAMPLECI_STORAGED_BIN; ( cd "$W/tools/sampleci-storaged" && cargo build --release --locked ) > "$L/storaged-build.log" 2>&1 8>&- 9>&- \
  && export SAMPLECI_STORAGED_BIN="$W/tools/sampleci-storaged/target/release/sampleci-storaged"
t0=$(date +%s)
( cd "$W/backend" && LC_DB_PREFIX=sample_project_tick CHECK_TESTS_LANE_BATCH=25 \
    nice -n 10 timeout ${APITICK_TIMEOUT:-10800} bash ../scripts/check-tests-lane.sh --all ) > "$L/whole.log" 2>&1 8>&- 9>&-
rc=$?
[ "$kstarted" = 1 ] && ( cd "$W" && timeout 300 bash scripts/kmip-test-server/start.sh stop ) >> "$L/kmip-start.log" 2>&1 8>&-
# the counts: the loop's own counts() (copied above, the same reader as a pass's whole step)
c=$(counts "$L/whole.log")
printf '%s\tT:whole\t%s\t%s\t%s\t%ss\n' "$rc" "${c% *}" "${c#* }" "$L/whole.log" "$(( $(date +%s) - t0 ))" >> "$res.part"
nc=$(grep -acE '^ *Compiling ' "$L/whole.log"); nf=$(grep -acE '^ *Fresh ' "$L/whole.log")
echo "END $rc $(date -u +%FT%TZ) sha=$s kind=apitick clone=$C pass=${P:-none} compiled=$nc fresh=$nf free_before=${f0}G disk=$(df --output=avail -BG / | tail -n 1 | tr -dc 0-9)G" >> "$res.part"
mv "$res.part" "$res"
[ "$rc" = 0 ] && [ "${c% *}" -gt 0 ] && echo "$s" > "$R/api-green"
log "END main $s8 clone=$C compiled=$nc free ${f0}G->$(df --output=avail -BG / | tail -n 1 | tr -dc 0-9)G rc=$rc tests=${c% *} failed=${c#* } $(( $(date +%s) - t0 ))s"
exit 0
