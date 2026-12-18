#!/bin/bash
# reh44-start.sh <SHA40>: L6 18 Dec, rehearsal R1+R2 (L14's runner, kit 0cb081b5 (attempt 2; regenerated runner, LLM_MODES from kit 0cb081b5)). REHEARSAL, never a release.
set -u; S=/home/builduser/REHEARSAL-44; SHA=$1; cd $S || exit 2
[ -e $S/in/go-reh44-r1 ] && { echo "REFUSE go file exists"; exit 3; }
[ -s $S/in/eval-reh44-r1.lic ] && [ -s $S/run-reh44-r1.sh ] && [ -s $S/in/llama.cpp-b10736.tar.gz ] || { echo "REFUSE inputs missing"; exit 4; }
# 1. source: fresh repo, prerequisite from a slot clone (read-only), then the bundle, staged as refs/lg-rel/src
git init -q $S/sample_project || exit 5
git -C $S/sample_project fetch -q /home/builduser/review_lane-0/remote-clone 2a9e370deba93c7ddf7abb170628b774cc1bbe46:refs/l6/base || exit 6
git -C $S/sample_project fetch -q $S/in/src.bundle +refs/heads/reh44-src:refs/lg-rel/src || exit 7
[ "$(git -C $S/sample_project rev-parse refs/lg-rel/src)" = "$SHA" ] && echo "staged $SHA" || { echo "STAGE-MISMATCH"; exit 8; }
# 2. start: 16 fixed cores (32-47, = the runner's CARGO_BUILD_JOBS=16), niced so the musts' rows win
T0=$(date -u +%FT%TZ); echo "START $T0 sha=$SHA cores=32-47 nice=10" | tee $S/logs/reh44-times.txt
LG_RUNNER_ROOT=$S setsid taskset -c 32-47 nice -n 10 bash $S/run-reh44-r1.sh </dev/null >/dev/null 2>&1 &
RP=$!; echo "RUNNER-PID $RP (session leader)" | tee -a $S/logs/reh44-times.txt
sleep 3; printf '%s %s -\n' "$SHA" "$(date -u +%Y.%m.%d.%H%M%S)" > $S/in/go-reh44-r1; echo "GO written: $(cat $S/in/go-reh44-r1)"
# 3. sampler: every 15 s the run session's summed RSS and host MemAvailable; peak kept; END when status says DONE/FAILED or the session is gone
setsid bash -c '
S='$S'; SID='$RP'; pk=0; mn=999999
while :; do
  r=$(ps -o rss= -s $SID 2>/dev/null | awk "{s+=\$1} END {print int(s/1024)}"); a=$(awk "/^MemAvailable:/{print int(\$2/1024)}" /proc/meminfo)
  [ "${r:-0}" -gt $pk ] && pk=$r; [ "$a" -lt $mn ] && mn=$a
  echo "$(date -u +%FT%TZ) rss_mib=$r avail_mib=$a peak_rss_mib=$pk min_avail_mib=$mn" >> $S/logs/reh44-mem.tsv
  st=$(cat $S/status-reh44-r1 2>/dev/null)
  case "$st" in *DONE*|*FAILED*) echo "END $(date -u +%FT%TZ) status=[$st] peak_rss_mib=$pk min_avail_mib=$mn" >> $S/logs/reh44-times.txt; exit 0;; esac
  ps -s $SID >/dev/null 2>&1 || { echo "END $(date -u +%FT%TZ) session gone status=[$st] peak_rss_mib=$pk min_avail_mib=$mn" >> $S/logs/reh44-times.txt; exit 0; }
  sleep 15
done' </dev/null >/dev/null 2>&1 &
echo "SAMPLER started"
