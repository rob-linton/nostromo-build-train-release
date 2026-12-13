#!/bin/bash
# dupcheck-spawn.sh (optimiser 13 Dec 2026, dupcheck v3/v4; observer reviews 21:5x and 22:0x AEDT): start the follower for ONE pending
# entry as its own transient user unit (DCP_UNIT, fixed per entry: systemd refuses a second copy), so a launcher, lane or
# train-service restart cannot kill it. Nothing is started while the entry's follower is alive (dupcheck-alive.sh). If systemd-run
# fails, fall back to setsid and journal DCP_PID + DCP_PSTART, so dupcheck-rescan.sh can tell a live fallback from a dead one.
# Usage: dupcheck-spawn.sh <pending-file>
f=${1:?pending file}; rr=${DUPCHECK_RR:-/var/tmp/example-lane/rr}; log=${DUPCHECK_LOG:-$rr/dupcheck.log}
. "$rr/dupcheck-alive.sh" || exit 2
[ -e "$f" ] || exit 0
u=$(sed -n 's/^DCP_UNIT=//p' "$f" | head -n 1); [ -n "$u" ] || { u="dupfollow-$(basename "$f" .pending | tr -c 'A-Za-z0-9_.-' '_')"; echo "DCP_UNIT=$u" >> "$f"; }
export XDG_RUNTIME_DIR=${XDG_RUNTIME_DIR:-/run/user/$(id -u)}
dc_follower_alive "$f" && exit 0
systemctl --user reset-failed "$u" >/dev/null 2>&1
if ${DUPCHECK_SYSTEMD_RUN:-systemd-run} --user --quiet --collect --unit="$u" -p TimeoutStopSec=15 /usr/bin/bash "$rr/dupcheck-follow.sh" --pending "$f" >/dev/null 2>&1; then exit 0; fi
systemctl --user is-active --quiet "$u" 2>/dev/null && exit 0
setsid /usr/bin/bash "$rr/dupcheck-follow.sh" --pending "$f" </dev/null >/dev/null 2>&1 &
pid=$!; ps=; for i in 1 2 3 4 5; do ps=$(dc_pstart "$pid"); [ -n "$ps" ] && break; sleep 0.2; done
[ -e "$f" ] && printf 'DCP_PID=%s\nDCP_PSTART=%s\n' "$pid" "${ps:-unknown}" >> "$f"
echo "$(date -u +%FT%TZ) SPAWN-FALLBACK $u: systemd-run failed; setsid follower pid $pid start ${ps:-unknown}" >> "$log"
