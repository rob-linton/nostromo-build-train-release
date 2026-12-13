#!/bin/bash
# dupcheck-follow.sh (optimiser 13 Dec 2026, dupcheck v2/v3; observer direction 21:41 AEDT (iii), review 21:5x AEDT): runs as its own
# transient user unit (dupcheck-spawn.sh) for ONE rr/dupcheck-pending/<id>.pending entry written by the slotdefault.sh DUPCHECK hook:
# steps held back because a RUNNING row at the same head holds the same test. The entry carries the tags, script, cwd, args and the
# launch's environment. Waits until every covering row has ended (poll DUPCHECK_POLL_S, 60), then relaunches the held-back steps
# that never got a step result at the head (dupcheck.py --settled), with L6_SLOT unset and L6_DUPCHECK_FOLLOWUP=1. Every step ran
# (green or red) = nothing relaunched. Past DUPCHECK_WAIT_S (14400) or a read error = relaunch them all. The entry is removed at
# FOLLOW-DONE, and at FOLLOW-RELAUNCH just before the relaunch starts (from there it is an ordinary launch; removing it later could
# launch it twice after a restart). If this unit is killed first, rr/dupcheck-rescan.sh starts it again from the entry. v4: the
# entry is CLAIMED by an atomic rename before either, so if two followers ever run for one entry only one settles it.
rr=${DUPCHECK_RR:-/var/tmp/example-lane/rr}
# Legacy form "<tags> <script> <cwd> <args...>": a v2 hook still loaded in a launcher that waited across the v3 install. Journal it
# from this environment and hand it to a durable unit, so it is never lost.
if [ "${1:-}" != --pending ] && [ $# -ge 4 ]; then
  lp=$(bash "$rr/dupcheck-journal.sh" "$@") && [ -n "$lp" ] && { echo "$(date -u +%FT%TZ) LEGACY-FOLLOW journaled $(basename "$lp")" >> "${DUPCHECK_LOG:-$rr/dupcheck.log}"; exec bash "$rr/dupcheck-spawn.sh" "$lp"; }
fi
[ "${1:-}" = --pending ] && [ -r "${2:-}" ] || { echo "usage: dupcheck-follow.sh --pending <file>" >&2; exit 2; }
pf=$2; . "$pf" || exit 2
rr=${DUPCHECK_RR:-/var/tmp/example-lane/rr}; log=${DUPCHECK_LOG:-$rr/dupcheck.log}
set -- "${DCP_ARGS[@]}"; tags=$DCP_TAGS; scr=$DCP_SCRIPT; cwd=$DCP_CWD
b=$(basename "$scr"); gtag="${L6_NX_TAGPFX:-gated}${L6_TAGSFX:-}"; tg=${1:-}; case "$b" in queue-X-gated*) tg=$gtag;; esac
h=; for a in "$@"; do [[ "$a" =~ ^[0-9a-f]{40}$ ]] && { h=${a:0:8}; break; }; done
t0=${DCP_T0:-$(date +%s)}
while :; do
  out=$(timeout 30 python3 -I "$rr/dupcheck.py" --settled "$tags" "$b" "$gtag" "${L6_GATED_ONLY:-}" "$@" 2>/dev/null </dev/null)
  [ "$out" = PENDING ] || break
  [ $(( $(date +%s) - t0 )) -ge "${DUPCHECK_WAIT_S:-14400}" ] && { out=TIMEOUT; break; }
  sleep "${DUPCHECK_POLL_S:-60}"
done
claim() { mv "$pf" "$pf.claimed.$$" 2>/dev/null && rm -f "$pf.claimed.$$" && return 0; echo "$(date -u +%FT%TZ) FOLLOW-LOST-CLAIM $tg ${h:-nohead}: another follower settled $(basename "$pf")" >> "$log"; exit 0; }
if grep -qx SKIPALL <<< "$out"; then claim; echo "$(date -u +%FT%TZ) FOLLOW-DONE $tg ${h:-nohead}: every held-back step ran in $tags; nothing relaunched" >> "$log"; exit 0; fi
if idx=$(grep -m1 '^KEEPIDX' <<< "$out"); then new=(); for i in ${idx#KEEPIDX}; do new+=("${@:$((i + 1)):1}"); done; why=never-ran
else new=("$@"); why="${out:0:40}"; fi
claim; echo "$(date -u +%FT%TZ) FOLLOW-RELAUNCH $tg ${h:-nohead} ($why after $tags ended): $(printf '%s ' "${new[@]}" | cut -c1-300)" >> "$log"
cd "$cwd" 2>/dev/null || cd "$rr"
env -u L6_SLOT L6_DUPCHECK_FOLLOWUP=1 bash "$scr" "${new[@]}" >> "${DUPCHECK_FOLLOW_OUT:-$rr/dupcheck-follow.out}" 2>&1 </dev/null
echo "$(date -u +%FT%TZ) FOLLOW-RELAUNCHED $tg ${h:-nohead} rc=$?" >> "$log"
