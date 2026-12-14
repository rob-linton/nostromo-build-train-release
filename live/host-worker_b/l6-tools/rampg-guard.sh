#!/bin/bash
# rampg-guard.sh [threshold-pct] [interval-s] [pg-host]: L6 1 Dec 19:3xZ (XO: worker_b /dev/shm 100% at 19:19Z took the RAM PG down).
# XO 2 Dec 01:36Z (Captain: fix it directly): AGE_Z default 60 -> 5 s and AVOID_ON 90 -> 80; launch as `rampg-guard.sh 40 2`. Cause of the 01:19Z worker_b death (evidence ~/review_lane/raw/rampg/evidence-0120Z): three --fresh test nextest runs made ~2,000 set-aside clones a minute (~1.1 GB/s); a 60 s age let ~60 GB of dead clones exist, wal_log clones put 18 GB in pg_wal, tmpfs filled, a backend PANICked on pg_wal and crash recovery refilled it.
# Runs ON an interim host beside the RAM PG (127.0.0.12, data in /dev/shm/l6-rampg). Every interval it reads /dev/shm use;
# at or above the threshold it drops every nextest set-aside lane copy (sample_project_test_l9<7-digit pid><2-digit lane>_z<ns>)
# of ANY run. A set-aside copy is a used test database the slot wrapper renamed aside before making a fresh one: nothing
# connects to it again (scripts/nextest-slot-wrapper.sh), so dropping it early is safe. Live lane databases (no _z) are
# never touched. The per-run reaper (every 30 s, sequential) fell behind two concurrent sampleci-nas test-fakes steps
# (~1000 resets each at ~38 MB) and the tmpfs filled. Log: ~/review_lane/raw/rampg/guard.log. One instance per host (flock).
# v2, L6 2 Dec 23:0xZ (XO GO F3, after the 22:07/22:12/22:29 worker_b fills; cause report: a delayed stampede of --fresh runs,
# wal_log WAL outrunning checkpoints, orphans of stopped rows). Every pass, whatever the shm %, when PG accepts:
#   (a) drops every set-aside copy (_z<ns>) older than RAMPG_ASIDE_AGE s (60); at or above the threshold, every copy (as v1);
#   (b) drops the lane databases of a run whose pid is DEAD on this host and whose database directories have not changed for
#       RAMPG_ORPHAN_AGE s (300): the orphans a stopped or killed row leaves. A live run's lane databases are never touched.
# When PG does not answer, or shm >= RAMPG_AVOID_ON (90), it writes the AVOID flag (~/review_lane/raw/rampg/AVOID; the dev box
# mirrors it into rr/SLOTPICK-AVOID.d/ so no new row lands here) and takes a snapshot; it clears the flag only when PG accepts
# and shm < RAMPG_AVOID_OFF (50). It NEVER deletes a file under the data dir: a down PG gets a snapshot and the flag only.
# Drops wait only on their own psql jobs (v1's bare `wait` also waited on a background snapshot). Fixture: test-rampg-guard-v2.sh.
set -u
TH=${1:-60}; IV=${2:-5}; H=${3:-127.0.0.12}; L=$HOME/review_lane/raw/rampg/guard.log
mkdir -p "${L%/*}"
exec 9> /tmp/l6-rampg-guard-$H.lock
flock -n 9 || { echo "GUARD-ALREADY-RUNNING $H"; exit 0; }
pct() { df --output=pcent /dev/shm | tail -n 1 | tr -dc 0-9; }
# L6 2 Dec 22:4xZ (XO MAJOR, RAM PG cause hunt item 4): RECORDING ONLY. At or above SNAP_TH (default 70%) /dev/shm use, at most
# once per SNAP_EVERY s (default 30), write one snapshot to snap.log IN THE BACKGROUND (the drop below is not delayed or changed):
# shm %, MemAvailable, pg_isready, pg_wal and base size, and per nextest run (DB prefix sample_project_test_l9<7-digit pid>) the
# set-aside and live DB counts, MB, whether the run pid is alive, its worktree, and the row tag (the detached log naming its
# lanes). PG down: a filesystem fallback (base dir count, the 5 largest base dirs, pg_wal file count). Each query is time-capped.
AGE_Z=${RAMPG_ASIDE_AGE:-5}; AGE_O=${RAMPG_ORPHAN_AGE:-300}; AV_ON=${RAMPG_AVOID_ON:-80}; AV_OFF=${RAMPG_AVOID_OFF:-50}; FLAG=${L%/*}/AVOID
SNAP_TH=${SNAP_TH:-70}; SNAP_EVERY=${SNAP_EVERY:-30}; SL=${L%/*}/snap.log; D=${RAMPG_DATA:-/dev/shm/l6-rampg/data}; last_snap=0
snap() {
  local t; t=$(date -u +%FT%TZ)
  {
    echo "=== SNAP $t shm=$1% memavail_mb=$(awk '/MemAvailable/{print int($2/1024)}' /proc/meminfo) pg=$(timeout 5 pg_isready -h "$H" 2>&1 | sed 's/.* - //')"
    echo "SNAP $t du_mb pg_wal=$(timeout 20 du -sm "$D/pg_wal" 2>/dev/null | cut -f1) base=$(timeout 20 du -sm "$D/base" 2>/dev/null | cut -f1)"
    local q
    q=$(timeout 20 psql -h "$H" -U builder -d postgres -X -tA -F'|' -c "SELECT coalesce(substring(datname from '^sample_project_test_l9([0-9]{7})'),'other:'||regexp_replace(datname,'[0-9_]+$','')), count(*) FILTER (WHERE datname ~ '_z[0-9]+$'), count(*) FILTER (WHERE datname !~ '_z[0-9]+$'), round(sum(pg_database_size(oid))/1048576.0) FROM pg_database GROUP BY 1 ORDER BY 4 DESC" 2>&1)
    if [ $? = 0 ]; then
      local logs; logs=$(find "$HOME"/review_lane*/detached -maxdepth 1 -type f -mmin -720 2>/dev/null)
      while IFS='|' read -r k z l mb; do
        [ -n "$k" ] || continue
        case $k in other:*) echo "SNAP $t db=$k asides=$z live=$l mb=$mb"; continue;; esac
        local pid=$((10#$k)) alive=dead wt=- tag=-
        [ -d /proc/$pid ] && { alive=alive; wt=$(readlink /proc/$pid/cwd 2>/dev/null); }
        tag=$(grep -lsa "sample_project_test_l9${k}00" $logs 2>/dev/null | head -n 2 | xargs -r -n1 basename | tr '\n' ',')
        echo "SNAP $t run=$k asides=$z live=$l mb=$mb pid=$alive wt=${wt:--} tag=${tag:--}"
      done <<< "$q"
    else
      echo "SNAP $t PG-DOWN (${q:0:120}) fs: base_dirs=$(ls "$D/base" 2>/dev/null | wc -l) pg_wal_files=$(ls "$D/pg_wal" 2>/dev/null | wc -l)"
      timeout 20 du -sm "$D"/base/* 2>/dev/null | sort -rn | head -n 5 | sed "s|^|SNAP $t fs-top |"
    fi
  } >> "$SL" 2>&1
}
echo "$(date -u +%FT%TZ) GUARD-START th=${TH}% iv=${IV}s host=$H pid=$$ shm=$(pct)%" >> "$L"
pgup() { timeout 5 pg_isready -q -h "$H" >/dev/null 2>&1; }
# drop <with-force 0|1> names on stdin; prints the count; waits only on its own jobs
dropn() {
  local f=$1 n=0 a; local -a J=()
  while read -r a; do
    [[ "$a" =~ ^sample_project_test_l9[0-9]{9}(_z[0-9]+)?$ ]] || continue
    if [ "$f" = 1 ]; then psql -h "$H" -U builder -d postgres -X -q -c "DROP DATABASE IF EXISTS $a WITH (FORCE)" >/dev/null 2>&1 &
    else psql -h "$H" -U builder -d postgres -X -q -c "DROP DATABASE IF EXISTS $a" >/dev/null 2>&1 & fi
    J+=($!); n=$((n + 1)); (( n % 64 == 0 )) && { wait "${J[@]}"; J=(); }
  done
  [ ${#J[@]} -gt 0 ] && wait "${J[@]}"; echo $n
}
while :; do
  u=$(pct); t0=$(date +%s); up=0; pgup && up=1
  if { [ "${u:-0}" -ge "$SNAP_TH" ] || [ $up = 0 ]; } && [ $(( $(date +%s) - last_snap )) -ge "$SNAP_EVERY" ]; then last_snap=$(date +%s); snap "$u" & fi
  if [ $up = 1 ]; then
    R=$(timeout 20 psql -h "$H" -U builder -d postgres -X -tA -F'|' -c "SELECT oid, datname FROM pg_database WHERE datname ~ '^sample_project_test_l9[0-9]{9}(_z[0-9]+)?\$'" 2>/dev/null)
    now=$(date +%s%N); nows=$(date +%s)
    # (a) set-aside copies: older than AGE_Z, or all of them at/above the threshold
    za=$(awk -F'|' -v now="$now" -v age="$AGE_Z" -v all=$([ "${u:-0}" -ge "$TH" ] && echo 1 || echo 0) \
      '$2 ~ /_z[0-9]+$/ { z=$2; sub(/.*_z/, "", z); if (all || (now - z) / 1e9 > age) print $2 }' <<< "$R" | dropn 0)
    # (b) orphans: lane databases of a dead run whose database dirs are all older than AGE_O
    declare -A OK=() OLD=(); ol=""
    while IFS='|' read -r oid dn; do
      [[ "$dn" =~ ^sample_project_test_l9([0-9]{7})[0-9]{2}$ ]] || continue
      k=${BASH_REMATCH[1]}; [ "${OK[$k]:-1}" = 0 ] && continue
      if [ -d /proc/$((10#$k)) ]; then OK[$k]=0; continue; fi
      m=$(stat -c %Y "$D/base/$oid" 2>/dev/null) || { OK[$k]=0; continue; }
      [ $(( nows - m )) -gt "$AGE_O" ] || { OK[$k]=0; continue; }
      OK[$k]=1; OLD[$k]="${OLD[$k]:-} $dn"
    done <<< "$R"
    orr=0; od=0
    for k in "${!OLD[@]}"; do [ "${OK[$k]}" = 1 ] || continue; orr=$((orr + 1)); od=$((od + $(printf '%s\n' ${OLD[$k]} | dropn 1))); ol="$ol $k"; done
    unset OK OLD
    if [ "$za" -gt 0 ] || [ "$od" -gt 0 ] || [ "${u:-0}" -ge "$TH" ]; then
      echo "$(date -u +%FT%TZ) GUARD-PASS shm_before=${u}% asides_dropped=$za orphan_runs=$orr orphan_dbs=$od${ol:+ (runs$ol)} secs=$(( $(date +%s) - t0 )) shm_after=$(pct)%" >> "$L"
    fi
  fi
  ua=$(pct)
  if [ $up = 0 ] || [ "${ua:-0}" -ge "$AV_ON" ]; then
    [ -e "$FLAG" ] || { echo "$(date -u +%FT%TZ) pg_up=$up shm=${ua}%" > "$FLAG"; echo "$(date -u +%FT%TZ) AVOID-ON pg_up=$up shm=${ua}%" >> "$L"; }
  elif [ -e "$FLAG" ] && [ "${ua:-0}" -lt "$AV_OFF" ]; then
    rm -f "$FLAG"; echo "$(date -u +%FT%TZ) AVOID-OFF pg_up=1 shm=${ua}%" >> "$L"
  fi
  sleep "$IV"
done
