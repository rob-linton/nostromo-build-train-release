#!/bin/bash
# restore.sh (L6 5 Dec, XO: /tmp is tmpfs): put back any /tmp/lane_six file the launchers depend on that a reboot or a /tmp clean removed.
# Copies only MISSING files (a newer live copy is never overwritten); prints one line per file.
D=/var/tmp/example-lane/rr/lane_six-durable; T=${LANE_SIX_RESTORE_TARGET:-/tmp/lane_six}; mkdir -p "$T"
for f in queue-X-l1-rows-run.sh clippy-at.py q-rows-run.sed lp.sh selg.py; do
  if [ -e "$T/$f" ]; then echo "PRESENT $T/$f"; else cp -p "$D/$f" "$T/$f" && echo "RESTORED $T/$f"; fi; done
# L6 13 Dec 12:2xZ (C1, optimiser + observer: "C1 comes first"): then every OTHER file the recorder holds in build-train
# live/lane_six/ (copied every few minutes from /tmp/lane_six) that is MISSING from /tmp/lane_six is put back from there; present files are never
# touched. LANE_SIX_RESTORE_TARGET overrides the target (tests only).
R=${LANE_SIX_RECORDER_DIR:-/home/reviewer/src/build-train/live/lane_six}; T=${LANE_SIX_RESTORE_TARGET:-/tmp/lane_six}
if [ -d "$R" ]; then n=0; for p in "$R"/*; do f=${p##*/}; [ -f "$p" ] || continue; [ -e "$T/$f" ] && continue; cp -p "$p" "$T/$f" && { n=$((n+1)); echo "RESTORED-FROM-RECORDER $T/$f"; }; done; echo "RECORDER-RESTORE n=$n from $R"; else echo "RECORDER-RESTORE skipped: no $R"; fi
