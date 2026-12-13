# dupcheck-alive.sh (sourced; optimiser 13 Dec 2026, dupcheck v4, observer review 22:0x AEDT): dc_follower_alive <pending-file>
# returns 0 when the entry's follower is running: its unit (DCP_UNIT) is active, or its fallback process (DCP_PID) is alive with the
# same start time (DCP_PSTART, field 22 of /proc/<pid>/stat, so a reused pid never counts). Otherwise 1 (an orphan).
dc_pstart() { [ -r "/proc/$1/stat" ] && sed -E 's/^.*\) //' "/proc/$1/stat" 2>/dev/null | awk '{print $20}'; }
dc_follower_alive() {
  local f=$1 u p s
  u=$(sed -n 's/^DCP_UNIT=//p' "$f" | tail -n 1); p=$(sed -n 's/^DCP_PID=//p' "$f" | tail -n 1); s=$(sed -n 's/^DCP_PSTART=//p' "$f" | tail -n 1)
  [ -n "$u" ] && systemctl --user is-active --quiet "$u" 2>/dev/null && return 0
  [ -n "$p" ] && [ -n "$s" ] && [ "$(dc_pstart "$p")" = "$s" ] && return 0
  return 1
}
