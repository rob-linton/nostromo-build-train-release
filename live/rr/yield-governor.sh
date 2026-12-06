#!/bin/bash
# yield-governor.sh (L6 5 Dec 19:1xZ, XO order: launchers yield to covers only for a bounded share).
# lp.sh pick() yields (sleeps 30 s, no slotpick) while ANY fresh rr/launch/.autocover-wait-* exists (< 20 min old). Covers are
# launched and retried all the time, so one is nearly always fresh and every launcher starved (5 Dec 18:5xZ: 74 launchers, all
# picks by covers). This governor gives covers a bounded share WITHOUT restarting any launcher (pick() reads the files per call):
# a cycle of LPG_FRESH_S (120 s) "cover window" + LPG_OPEN_S (180 s) "open window". In the open window every .autocover-wait-*
# file is renamed to .autocover-paused-* (mv keeps its mtime), so launchers pick through PACE as normal; in the cover window they
# are renamed back, so launchers yield and a waiting cover picks first. A cover that ends while paused removes nothing (its rm -f
# misses), so a paused file whose cover is gone would come back; files older than LPG_DROP_MIN (20 min, the yield horizon) are
# therefore dropped instead of restored (they no longer cause a yield anyway). One copy (flock). Stop = restore all, then exit.
set -u
D=${LPG_DIR:-/var/tmp/example-lane/rr/launch}; F=${LPG_FRESH_S:-120}; O=${LPG_OPEN_S:-180}; TK=${LPG_TICK_S:-5}
DROP=${LPG_DROP_MIN:-20}; LOG=${LPG_LOG:-/var/tmp/example-lane/rr/yield-governor.log}; N=${LPG_ROUNDS:-0}
exec 7>"$D/.yield-governor.lock"; flock -n 7 || { echo "yield-governor: another copy runs"; exit 75; }
say() { echo "$(date -u +%TZ) $*" >> "$LOG"; }
pause() { local f n=0; for f in "$D"/.autocover-wait-*; do [ -e "$f" ] || continue; mv -f "$f" "$D/.autocover-paused-${f##*/.autocover-wait-}" 2>/dev/null && n=$((n+1)); done; [ $n = 0 ] || say "OPEN paused $n"; }
resume() { local f n=0 x=0; for f in "$D"/.autocover-paused-*; do [ -e "$f" ] || continue
    if [ -n "$(find "$f" -maxdepth 0 -mmin +"$DROP" 2>/dev/null)" ]; then rm -f "$f"; x=$((x+1)); continue; fi
    mv -f "$f" "$D/.autocover-wait-${f##*/.autocover-paused-}" 2>/dev/null && n=$((n+1)); done; [ $((n+x)) = 0 ] || say "COVER resumed $n dropped-old $x"; }
trap 'resume; say STOP; exit 0' TERM INT
say "START cover=${F}s open=${O}s tick=${TK}s"
r=0; while :; do
  ph=$(( $(date +%s) % (F + O) ))
  if [ "$ph" -lt "$F" ]; then resume; else pause; fi
  r=$((r+1)); [ "$N" -gt 0 ] && [ "$r" -ge "$N" ] && { resume; say "END rounds=$r"; exit 0; }
  sleep "$TK"; done
