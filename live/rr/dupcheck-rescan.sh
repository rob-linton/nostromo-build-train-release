#!/bin/bash
# dupcheck-rescan.sh (optimiser 13 Dec 2026, dupcheck v3/v4; observer reviews 21:5x and 22:0x AEDT): run every 10 min from
# l6-sched-grade.service (ExecStartPre drop-in), so also after every boot. An rr/dupcheck-pending/<id> entry is an ORPHAN when
# its follower is not alive: no active unit (DCP_UNIT) and no live fallback process with the journaled start time (DCP_PID +
# DCP_PSTART), which also covers an entry with neither. Orphans get their follower started again (dupcheck-spawn.sh; the follower
# re-reads the store, so a step that ran meanwhile is not relaunched). Entries older than DUPCHECK_ORPHAN_S (16200) log PENDING-OLD.
rr=${DUPCHECK_RR:-/var/tmp/example-lane/rr}; d=${DUPCHECK_PENDING_DIR:-$rr/dupcheck-pending}; log=${DUPCHECK_LOG:-$rr/dupcheck.log}
export XDG_RUNTIME_DIR=${XDG_RUNTIME_DIR:-/run/user/$(id -u)}
. "$rr/dupcheck-alive.sh" || exit 0
[ -d "$d" ] || exit 0; now=$(date +%s)
for f in "$d"/*.pending; do
  [ -e "$f" ] || continue
  age=$(( now - $(stat -c %Y "$f") ))
  [ "$age" -ge "${DUPCHECK_ORPHAN_S:-16200}" ] && echo "$(date -u +%FT%TZ) PENDING-OLD $(basename "$f") age ${age}s" >> "$log"
  if ! dc_follower_alive "$f"; then
    echo "$(date -u +%FT%TZ) RESCAN-RESPAWN $(basename "$f") (no live follower)" >> "$log"
    bash "$rr/dupcheck-spawn.sh" "$f"
  fi
done
exit 0
