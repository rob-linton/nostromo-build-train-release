#!/bin/bash
# heavy-sampler.sh <minutes> <out>: XO 02:4x AEDT 3 Dec. Every 5 min, per interim: load1/5/15, cores, and the heavy rows running
# (whole-backend TL = check-tests-lane.sh --all; tip proof = l9uniontip*/tip-proof*/cut*pp; release build = build-release/release-build).
# Reads ps on each host through bh.sh (read-only). One line per host per reading.
N=${1:?minutes}; OUT=${2:?out}; end=$(( $(date +%s) + N * 60 ))
while [ "$(date +%s)" -le "$end" ]; do
  for h in worker_a worker_b; do
    o=$(bash /var/tmp/lane-fleet/bh.sh $h run '
      la=$(cut -d" " -f1-3 /proc/loadavg); c=$(nproc)
      ps -eo args= | grep -v "/proc/loadavg" > /tmp/.l9hs.$$
      tl=$(grep -cE "^bash [^ ]*check-tests-lane\.sh" /tmp/.l9hs.$$)
      tp=$(grep -cE "tip-proof|queue-X-cut[^ ]*pp|cutpp|intpp" /tmp/.l9hs.$$); ur=$(grep -cE "^bash [^ ]*/l9union[a-z]*[0-9]+-[0-9a-f]{8}-" /tmp/.l9hs.$$)   # L9 2 Dec (XO q): my union rows are NOT proofs
      rb=$(grep -cE "build-release|release-build|build-sampleci-release|make-release" /tmp/.l9hs.$$)
      tags=$(grep -oE "review_lane-[0-9a-z]+/remote-wt/[0-9a-f]{8}" /tmp/.l9hs.$$ | sort -u | wc -l)
      rm -f /tmp/.l9hs.$$; echo "load $la cores $c TLall=$tl tipproof=$tp release=$rb worktrees=$tags unionrow=$ur"' 2>/dev/null)
    echo "$(date -u +%TZ) $h ${o:-UNREADABLE}" >> "$OUT"
  done
  sleep 300
done
