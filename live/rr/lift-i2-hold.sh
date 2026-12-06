#!/bin/bash
# lift-i2-hold.sh <green-proof-tag>: XO 3 Dec 00:1xZ ruling (4): at the moment of worker_b's RAM PG HOLD lift, switch its 24 slot
# defaults to 127.0.0.12 (disk only as the availability fallback). Regenerates each slot file from its CURRENT text (.new + mv),
# backup .bak-i2disk; then moves the host HOLD aside. Refuses unless the proof tag ended DETACHED-END rc=0 with every step rc 0.
set -u; cd /var/tmp/example-lane/rr; T=${1:?proof tag}
o=$(bash poll-detached.sh "$T" 2>&1); echo "$o" | grep -q '^DETACHED-END rc=0' || { echo "REFUSE: $T has not ended rc 0"; exit 1; }
echo "$o" | grep -E '^== rc=' | grep -vq '^== rc=0 ' && { echo "REFUSE: $T has a non-zero step"; exit 1; }
# 00:2xZ lesson: rampg2 passed 95/95 ON THE DISK PG (its cap fell back after 600 s). A RAM proof must hold a RAM slot.
echo "$o" | grep -qE '^RAMPG-CAP slot=[0-9]+ of [0-9]+ waited=[0-9]+s: RAM PG 127\.0\.0\.12' || { echo "REFUSE: $T never held a RAM PG slot (no RAMPG-CAP slot= line)"; exit 1; }
echo "$o" | grep -E '^RAMPG-(CAP|OFF)' | grep -q 'disk PG' && { echo "REFUSE: $T ran (some of) its steps on the disk PG"; exit 1; }
n=0; for f in slot*-q.sh; do grep -q env-worker_b "$f" || continue; grep -qF 'L6_PG_HOST:-127.0.0.2}' "$f" || continue
  cp "$f" "$f.bak-i2disk"; sed 's/L6_PG_HOST:-127\.0\.0\.2}/L6_PG_HOST:-127.0.0.12}/g' "$f" > "$f.new" && bash -n "$f.new" && mv "$f.new" "$f" && n=$((n+1)); done
echo "SWITCHED $n worker_b slot defaults to 127.0.0.12"
echo 'mv ~/review_lane/raw/rampg/HOLD ~/review_lane/raw/rampg/HOLD.lifted-$(date -u +%H%M%SZ) && ls ~/review_lane/raw/rampg/ | grep HOLD' | timeout 100 bash ssh-interim.sh worker_b
echo "- $(date -u +%FT%TZ) worker_b HOLD LIFTED after $T green; $n slot defaults -> 127.0.0.12 (XO ruling 4), backups .bak-i2disk" >> CHANGES.md
