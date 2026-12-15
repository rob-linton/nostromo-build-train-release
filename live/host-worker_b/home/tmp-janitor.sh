#!/bin/bash
# tmp-janitor.sh: remove the train's own leavings under /tmp as work goes, so /tmp never grows without bound.
#
# Why (15 Dec 2026): worker_b's /tmp was never cleaned while it ran. At the resize stop it held well over 131,179
# top-level entries, and the image's boot rule (`D /tmp ... 30d`) emptied them one at a time for over an hour
# before sshd started: a two-hour outage. The Captain: "in future you need to make sure the tmp folder is cleaned
# up as you go". The observer (23:30 AEDT) set the rules this script keeps. Installed on worker_b and node_d buildnode_a
# as the train user's cron job, never at boot. Source of truth: build-train train/host/tmp-janitor.sh.
#
# What it removes: a top-level entry of /tmp that
#   - the user running this owns (the train's user; it never touches another user's or root's files),
#   - and has a per-run name: a run of 4+ digits (a pid, a PR, a time), or a last token of 6+ characters mixing
#     letters with digits or upper with lower case (mktemp's XXXXXX). A fixed name (/tmp/sample_project-test, /tmp/render,
#     a tool's cache) is kept: it is reused across runs, so it may be an input put there once and then only read
#     (observer, 23:45 AEDT), and fixed names cannot grow without bound (the 15 Dec old /tmp held 640 of 131,177),
#   - and whose own time and everything under it are older than TMPJ_AGE_MIN minutes (modified) AND were not read
#     for TMPJ_ATIME_MIN minutes (default 1440; relatime records a read at most once a day, so 24 h is the window
#     it can see),
#   - and that no process of this user has open: no fd, no cwd and no mapped file under it,
#   - and that is not a socket or named pipe, not a lock file (`*.lock*`: the cargo locks and BUILD-VM-IN-USE.lock), and holds
#     no socket.
# The age default is 720 minutes (12 h): the longest train row in the 7 days to 15 Dec was 7.5 h (crschedg, a
# whole-suite row; p99 127 min), so 12 h leaves 4.5 h of margin.
#
# Usage: tmp-janitor.sh            dry run: lists what it would remove, removes nothing, logs mode=dry
#        tmp-janitor.sh --apply    removes, at idle I/O priority
# Every pass appends one line to $TMPJ_LOG (default ~/tmp-janitor/janitor.log), for the watchdog:
#   <utc> TMPJ host=<h> mode=dry|apply age_min=<n> scanned=<n> candidates=<n> removed=<n> bytes=<n>
#        skipped_open=<n> skipped_recent=<n> skipped_socket=<n> skipped_fixed=<n> left=<n> secs=<n>
# TMPJ_ROOT (default /tmp) exists for the fixture only.
set -uo pipefail
ROOT=${TMPJ_ROOT:-/tmp}; AGE=${TMPJ_AGE_MIN:-720}; AAGE=${TMPJ_ATIME_MIN:-1440}; LOG=${TMPJ_LOG:-$HOME/tmp-janitor/janitor.log}
APPLY=0; [ "${1:-}" = --apply ] && APPLY=1
[[ "$AGE" =~ ^[0-9]+$ ]] && [ "$AGE" -ge 60 ] || { echo "tmp-janitor: TMPJ_AGE_MIN must be a whole number of minutes, at least 60" >&2; exit 2; }
mkdir -p "$(dirname "$LOG")"; exec 9>"$(dirname "$LOG")/.lock"; flock -n 9 || exit 0
t0=$(date +%s); ME=$(id -un)
uniq_name() { local n=$1 t; [[ $n =~ [0-9]{4,} ]] && return 0; t=${n##*[.-]}; [ ${#t} -ge 6 ] || return 1
  { [[ $t =~ [0-9] && $t =~ [A-Za-z] ]] || [[ $t =~ [A-Z] && $t =~ [a-z] ]]; }; }

# every path under ROOT that a process of this user holds: open fds, working directories, mapped files
OPEN=$( { find /proc/[0-9]*/fd /proc/[0-9]*/cwd -maxdepth 1 -user "$ME" -printf '%l\n' 2>/dev/null
          cat /proc/[0-9]*/maps 2>/dev/null | awk '{print $6}'; } \
        | awk -v r="$ROOT/" 'index($0, r) == 1 { split(substr($0, length(r) + 1), p, "/"); print r p[1] }' | sort -u )

scanned=0 cand=0 removed=0 bytes=0 s_open=0 s_recent=0 s_sock=0 s_fixed=0
while IFS= read -r -d '' e; do
  scanned=$((scanned + 1))
  if ! uniq_name "${e##*/}"; then s_fixed=$((s_fixed + 1)); continue; fi
  if grep -qxF -- "$e" <<< "$OPEN"; then s_open=$((s_open + 1)); continue; fi
  if [ -n "$(find "$e" \( -mmin -"$AGE" -o -amin -"$AAGE" \) -print -quit 2>/dev/null)" ]; then s_recent=$((s_recent + 1)); continue; fi
  if [ -n "$(find "$e" \( -type s -o -type p -o -name '*.lock*' \) -print -quit 2>/dev/null)" ]; then s_sock=$((s_sock + 1)); continue; fi
  cand=$((cand + 1)); b=$(du -sb -- "$e" 2>/dev/null | cut -f1); b=${b:-0}
  if [ "$APPLY" = 1 ]; then
    nice -n 19 ionice -c3 rm -rf --one-file-system -- "$e" 2>/dev/null
    [ -e "$e" ] || { removed=$((removed + 1)); bytes=$((bytes + b)); }
  else
    [ "$cand" -le 30 ] && printf 'would remove %s (%s bytes, %s)\n' "$e" "$b" "$(date -u -r "$e" +%FT%H:%MZ)"
    bytes=$((bytes + b))
  fi
done < <(find "$ROOT" -mindepth 1 -maxdepth 1 -user "$ME" -mmin +"$AGE" ! -type s ! -type p ! -name '*.lock*' -print0 2>/dev/null)

left=$(find "$ROOT" -mindepth 1 -maxdepth 1 2>/dev/null | wc -l)
line="$(date -u +%FT%TZ) TMPJ host=$(hostname) mode=$([ "$APPLY" = 1 ] && echo apply || echo dry) age_min=$AGE scanned=$scanned candidates=$cand removed=$removed bytes=$bytes skipped_open=$s_open skipped_recent=$s_recent skipped_socket=$s_sock skipped_fixed=$s_fixed left=$left secs=$(( $(date +%s) - t0 ))"
echo "$line" >> "$LOG"; echo "$line"
