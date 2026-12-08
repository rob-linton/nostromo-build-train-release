#!/usr/bin/env bash
# L6 8 Dec (XO-approved census plan 21:1x AEDT; observer gentle rules): ONE first-level folder of /home/builduser at a time,
# ionice -c3 nice -n19, slot targets (remote-target-l6) excluded; load1 checked before each folder and every 10 s during
# it (the du is this script's own child, stopped by its $! if load1 > 80); the caller wraps the whole run in timeout 1200.
# Read-only: sizes and names only. Each finished folder is appended at once to the output file.
set -u
O=${1:?out file}; LOADMAX=80
load1() { cut -d' ' -f1 /proc/loadavg; }
over() { awk -v m="$LOADMAX" '{exit !($1 > m)}' /proc/loadavg; }
echo "CENSUS START $(date -u +%TZ) / avail=$(df -BG --output=avail / | tail -n 1 | tr -d ' ') GiB" >> "$O"
for d in /home/builduser/*/ /home/builduser/.[!.]*/; do
  [ -d "$d" ] || continue
  over && { echo "STOP-LOAD before $d load1=$(load1) $(date -u +%TZ)" >> "$O"; break; }
  t=$(mktemp); ionice -c3 nice -n19 du -sxBG --exclude=remote-target-l6 "$d" > "$t" 2>/dev/null & c=$!
  stopped=0
  while kill -0 "$c" 2>/dev/null; do sleep 10; over && { kill -TERM "$c"; stopped=1; break; }; done
  wait "$c" 2>/dev/null
  if [ $stopped = 1 ]; then echo "STOP-LOAD during $d load1=$(load1) $(date -u +%TZ)" >> "$O"; rm -f "$t"; break; fi
  echo "$(cut -f1 "$t") $d $(date -u +%TZ)" >> "$O"; rm -f "$t"
done
echo "CENSUS-END $(date -u +%TZ) / avail=$(df -BG --output=avail / | tail -n 1 | tr -d ' ') GiB" >> "$O"
