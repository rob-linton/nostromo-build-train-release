#!/bin/bash
# l6-rampg-cap-wrap.sh "<step command>": L6 2 Dec (XO GO F2, RAM PG clone cap). Prints the step command to run on the host.
# A step that runs nextest-lanes against the RAM PG (127.0.0.12) with fresh clones (any --fresh except off) gets the cap: it sources
# the host helper ~/review_lane/tools/l6cap.sh (rr/l6cap.sh; L6_CAP_HELPER overrides), whose l6cap picks the PG host (one of
# L6_CAP_N=1 slots for up to 600 s, else, or for a RAMPG-OFF row, the disk PG 127.0.0.2) and prints a RAMPG-CAP line. The command
# is carried ONCE, with 127.0.0.12 replaced by ${L6CAPH} (23:1xZ: the old inline form doubled it and caused E2BIG). The lock fd is
# closed for the command itself. A missing helper runs the step uncapped on the RAM PG with a RAMPG-CAP line. Never fails or skips.
# Every other step is printed unchanged. Fixture: rr/test-rampg-cap.sh.
c=$1
case "$c" in *nextest-lanes*) ;; *) printf '%s' "$c"; exit 0;; esac
case "$c" in *127.0.0.12*) ;; *) printf '%s' "$c"; exit 0;; esac
case "$c" in *"--fresh off"*) printf '%s' "$c"; exit 0;; esac
v=${c//127.0.0.12/\$\{L6CAPH\}}
printf '{ l6hp="${L6_CAP_HELPER:-$HOME/review_lane/tools/l6cap.sh}"; if . "$l6hp" 2>/tmp/l6cap-src.$$.err; then l6cap; else L6CAPH=127.0.0.12; exec {l6cfd}</dev/null; echo "RAMPG-CAP helper missing: RAM PG uncapped (path=$l6hp HOME=${HOME:-unset} shell=$0 err=$(head -c 160 /tmp/l6cap-src.$$.err 2>/dev/null | tr \"\\n\" \" \"))"; fi; rm -f /tmp/l6cap-src.$$.err; { %s\n} {l6cfd}>&-; l6crc=$?; exec {l6cfd}>&-; (exit $l6crc); }' "$v"
