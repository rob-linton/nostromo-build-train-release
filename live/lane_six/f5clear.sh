#!/bin/bash
# L6 25 Dec (XO's order 11:22-11:25 AEDT, optimiser's yes for offload/target): runs ON node_d-buildnode_a while it holds the shared queue lock. Deletes build output only, by exact path; logs, raw output, keep/ and the worktree folders of offload stay.
set -u
date -u +"START %FT%TZ"; df -BG --output=used,avail / | tail -1
p=$(ps -eo pid,comm | grep -E ' (cargo|rustc|cargo-nextest|clippy-driver|flutter_tester|dartvm|dart)$' || true); [ -z "$p" ] || { echo "BUSY: $p"; exit 9; }
for d in /home/builduser/offload/target /home/builduser/review_lane-f5/remote-target-l6 /home/builduser/review_lane-f5/remote-target-guest /home/builduser/review_lane/remote-target-l6 /home/builduser/review_lane/train-target; do
  [ -d "$d" ] && [ ! -L "$d" ] && [ "$(readlink -f "$d")" = "$d" ] || { echo "SKIP $d (absent, a link, or not itself)"; continue; }
  s=$(du -sh --one-file-system "$d" 2>/dev/null | cut -f1); rm -rf --one-file-system -- "$d" && echo "GONE $d $s"
done
sync; sudo fstrim -v /; df -BG --output=used,avail / | tail -1; date -u +"CLEARED %FT%TZ, holding the lock for the shutdown"
for i in $(seq 1 480); do [ -e /home/builduser/L6-RELEASE ] && { rm -f /home/builduser/L6-RELEASE; echo RELEASED; exit 0; }; sleep 15; done
