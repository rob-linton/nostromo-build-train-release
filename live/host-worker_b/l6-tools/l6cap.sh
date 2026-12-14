# l6cap.sh: sourced on a build host by each RAM PG nextest step (rr/l6-rampg-cap-wrap.sh). L6 2 Dec 23:1xZ: moved out of the step
# text (the inline version carried each command twice and pushed multi-label launches past the 128 KiB ssh argument: E2BIG).
# l6cap sets L6CAPH (the PG host the step uses) and leaves fd $l6cfd open: a held slot lock, or /dev/null.
#   RAMPG-OFF row -> L6CAPH=127.0.0.2 at once. Else take one of L6_CAP_N (3; XO 3 Dec 02:1xZ raised it to 6, XO 02:0xZ put it back to 3: worker_b PG crashed again, DROP DATABASE rate cannot keep up with 6 fresh-clone rows) flock slots /tmp/l6-rampg-fresh.<i>, WAITING for one
#   as long as it takes (XO/Captain 3 Dec 00:0xZ: no disk fallback on a timer; disk is 8-20x slower per reset). The only ways to the
#   disk PG while waiting are availability: the guard's AVOID flag (~/review_lane/raw/rampg/AVOID) or the RAM PG not answering
#   pg_isready. A wait prints a RAMPG-CAP line every 300 s. Each outcome prints one RAMPG-CAP line. Never fails a step.
#   L6_CAP_N=3: 3 x ~16 GB in flight per 12-slot run + WAL (~3 GB, max_wal_size 1GB) + ~10 GB base = ~61 GB of the 93 GB
#   /dev/shm (66%): over guard v2's 60% drop-all-asides line (a backstop, not a failure), under its 90% AVOID line.
l6cap() {
  local i w=0 why; L6CAPH=127.0.0.2; l6cs=
  if [ -n "${L6_RAMPG_OFF:-}" ]; then exec {l6cfd}</dev/null; echo "RAMPG-CAP RAM PG off for this row: this run uses the disk PG 127.0.0.2"; return 0; fi
  while :; do
    why=; [ -e "${L6_RAMPG_DIR:-$HOME/review_lane/raw/rampg}/AVOID" ] && why="guard AVOID flag set"
    [ -z "$why" ] && ! ${L6_PGREADY:-pg_isready -q -t 5 -h 127.0.0.12} >/dev/null 2>&1 && why="RAM PG not answering"
    if [ -n "$why" ]; then exec {l6cfd}</dev/null; echo "RAMPG-CAP $why after ${w}s: this run uses the disk PG 127.0.0.2"; return 0; fi
    for i in $(seq 0 $((${L6_CAP_N:-3} - 1))); do
      exec {l6cfd}>>"${L6_CAP_DIR:-/tmp}/l6-rampg-fresh.$i" || continue
      if flock -n $l6cfd; then l6cs=$i; L6CAPH=127.0.0.12; echo "RAMPG-CAP slot=$i of ${L6_CAP_N:-3} waited=${w}s: RAM PG 127.0.0.12"; return 0; fi
      exec {l6cfd}>&-
    done
    [ $w -gt 0 ] && [ $((w % ${L6_CAP_NOTE:-300})) -eq 0 ] && echo "RAMPG-CAP waiting ${w}s for one of ${L6_CAP_N:-3} RAM PG slots (no timer: RAM PG is up)"
    sleep ${L6_CAP_SLEEP:-10}; w=$((w + ${L6_CAP_SLEEP:-10}))
  done
}
