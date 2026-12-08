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
# Resume: a folder already measured in any earlier ~/l6-census-*.txt today is skipped (its figure stands).
done_list=$(cat "$HOME"/l6-census-*.txt 2>/dev/null | awk '$1 ~ /^[0-9]+G$/ {print $2}')
for d in /home/builduser/*/ /home/builduser/.[!.]*/; do
  [ -d "$d" ] || continue
  grep -qxF "$d" <<< "$done_list" && continue
  # XO 21:2x AEDT: a folder that stopped the census 3 times on load is skipped and recorded once as unmeasured.
  grep -qF "UNMEASURED-LOAD $d" "$HOME"/l6-census-*.txt 2>/dev/null && continue
  if [ "$(cat "$HOME"/l6-census-*.txt 2>/dev/null | grep -cF "STOP-LOAD during $d ")" -ge 3 ]; then
    echo "UNMEASURED-LOAD $d ($(basename "$d"): unmeasured (load), 3 load stops) $(date -u +%TZ)" >> "$O"; continue; fi
  # XO 22:1x AEDT 8 Dec: a folder begun twice that ended in neither a figure nor a load stop (the run's timeout 1200 killed
  # it) is skipped and recorded once as UNMEASURED-TIMEOUT; it is reported as unmeasured, never as small.
  grep -qF "UNMEASURED-TIMEOUT $d" "$HOME"/l6-census-*.txt 2>/dev/null && continue
  nb=$(cat "$HOME"/l6-census-*.txt 2>/dev/null | grep -cF "BEGIN $d "); ns=$(cat "$HOME"/l6-census-*.txt 2>/dev/null | grep -cF "STOP-LOAD during $d ")
  if [ $((nb - ns)) -ge 2 ]; then
    echo "UNMEASURED-TIMEOUT $d ($(basename "$d"): unmeasured (timeout), $((nb - ns)) timeouts of 1200 s) $(date -u +%TZ)" >> "$O"; continue; fi
  over && { echo "STOP-LOAD before $d load1=$(load1) $(date -u +%TZ)" >> "$O"; break; }
  echo "BEGIN $d $(date -u +%TZ)" >> "$O"
  t=$(mktemp); ionice -c3 nice -n19 du -sxBG --exclude=remote-target-l6 "$d" > "$t" 2>/dev/null & c=$!
  stopped=0
  while kill -0 "$c" 2>/dev/null; do sleep 10; over && { kill -TERM "$c"; stopped=1; break; }; done
  wait "$c" 2>/dev/null
  if [ $stopped = 1 ]; then echo "STOP-LOAD during $d load1=$(load1) $(date -u +%TZ)" >> "$O"; rm -f "$t"; break; fi
  echo "$(cut -f1 "$t") $d $(date -u +%TZ)" >> "$O"; rm -f "$t"
done
echo "CENSUS-END $(date -u +%TZ) / avail=$(df -BG --output=avail / | tail -n 1 | tr -d ' ') GiB" >> "$O"
