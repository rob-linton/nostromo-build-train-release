#!/bin/bash
# charge-watch-run.sh: keeps charge-tripwire-v4.py up for as long as rr/PICK-CHARGE-BY-KIND may be or is in (the observer's
# term for step A, 8 Dec 13:42 AEDT: the watch runs under a restarting wrapper BEFORE the minute; anything that kills it
# must not leave a pacing file in with nothing watching). Start it before the file goes in: the watch arms and waits.
# The watch's own ends that end this wrapper too: 0 (it took the file out, or its hours ended with no file), 4 (the file
# went by another hand), 6 (it wanted the file out and could not rename it: said loudly). 5 (the engine's flag went) ends
# it only when the flag stays gone a further minute: if the flag is back the watch is started again (8 Dec 2026: a
# swap's three-second flag-off ended the watch and this wrapper, and the file was unwatched for 23 s).
# Any other end (its hours up with the file in = 7, a crash, a kill) with the file in or not yet in: it is started again,
# with a line "WATCH RESTARTED": a restart loses the open runs and the host-minutes counted for bar (b).
# If the watch ends that way 3 times inside 5 minutes while the file is in, the wrapper cannot keep it up: the file comes
# out (one rename to .withdrawn-<UTC>, one CHANGES line) and the wrapper ends with 9.
# CHARGE_WATCH / CHARGE_TRIPWIRE_RR point it elsewhere (tests). Waits at most CHARGE_ARM_S (default 2 h) for the file.
set -u; H=$(cd "$(dirname "$0")" && pwd); W=${CHARGE_WATCH:-$H/charge-tripwire-v4.py}; RR=${CHARGE_TRIPWIRE_RR:-/var/tmp/example-lane/rr}; F=$RR/PICK-CHARGE-BY-KIND
st() { date -u +%FT%TZ; }; t_arm=$(date +%s); ends=()
echo "$(st) wrapper up: watch $W ($(sha256sum "$W" | cut -c1-12)); file ${F}: $([ -e $F ] && echo in || echo 'not in yet')"
while :; do
  python3 -B "$W" 11; rc=$?
  if [ $rc = 5 ] && [ -e $F ]; then
    # the watch says the engine's flag went (it waits 20 s before saying so). With the file still in, the wrapper waits up
    # to CHARGE_FLAG_WAIT_S (60) for the flag to come back and starts the watch again: only a flag that STAYS gone ends it.
    w=0; while [ ! -e $RR/SCHED-V3-ON ] && [ $w -lt "${CHARGE_FLAG_WAIT_S:-60}" ]; do sleep 2; w=$((w + 2)); done
    if [ -e $RR/SCHED-V3-ON ] && [ -z "$(ls $RR | grep -E '^SCHED-V3-ON\.tripped|^sched-v3-fallback')" ]; then
      echo "$(st) WATCH RESTARTED after the engine's flag went and came back (the file is in; the flag was back after $w s more): its open runs and the host-minutes counted for bar (b) are lost"; continue
    fi
    echo "$(st) the engine's flag has stayed gone (or a tripped or fallback file is there) with the file STILL IN: the wrapper ends; nothing is watching the file: a person takes it out or brings the engine back"; exit 5
  fi
  case $rc in
    0|4|5) echo "$(st) the watch ended with $rc (0 = it took the file out or no file; 4 = the file went by another hand; 5 = the engine's flag went): the wrapper ends; file now: $([ -e $F ] && echo STILL IN || echo not in)"; exit $rc;;
    6) echo "$(st) THE WATCH WANTED THE FILE OUT AND COULD NOT RENAME IT: file still in, nothing more is tried here: a person takes it out"; exit 6;;
  esac
  now=$(date +%s)
  if [ ! -e $F ]; then
    [ $((now - t_arm)) -lt "${CHARGE_ARM_S:-7200}" ] || { echo "$(st) no file went in within the arming time: the wrapper ends"; exit 0; }
    echo "$(st) WATCH RESTARTED while armed (it ended with $rc before any file was in)"; sleep 2; continue
  fi
  ends+=("$now"); n=0; for e in "${ends[@]}"; do [ $((now - e)) -le 300 ] && n=$((n + 1)); done
  if [ $n -ge 3 ]; then
    dst=$F.withdrawn-$(date -u +%Y%m%dT%H%M%SZ)
    if mv "$F" "$dst"; then
      echo "$(st) v3 (session -54) PICK-CHARGE-BY-KIND WITHDRAWN by the watch's wrapper: the watch ended $n times inside five minutes (last exit $rc) and cannot be kept up; the observer's term of 8 Dec: no pacing file in with nothing watching. File is now ${dst##*/} (kept); the flat charge 10 applies again." >> $RR/CHANGES.md
      echo "$(st) THE WATCH CANNOT BE KEPT UP ($n ends in five minutes, last exit $rc): THE FILE IS OUT: $dst"; exit 9
    fi
    echo "$(st) THE WATCH CANNOT BE KEPT UP AND THE FILE COULD NOT BE RENAMED: a person takes it out"; exit 6
  fi
  echo "$(st) WATCH RESTARTED with the file in (it ended with $rc): its open runs and the host-minutes counted for bar (b) are lost; $n such end(s) in the last five minutes"; sleep 2
done
