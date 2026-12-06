#!/bin/bash
# guest-intake-loop.sh: Program C guest intake as a loop (Program D unit train-guest-intake). One copy (one-copy.sh guard).
# Same command as the transient l6-guest-intake.service it replaces: one guest-intake.py pass (900 s cap), then 120 s.
. /var/tmp/example-lane/rr/one-copy.sh guest-intake "$@"
RR=${GUEST_RR:-/var/tmp/example-lane/rr}
while :; do timeout 900 python3 "$RR/guest-intake.py" >> "$RR/guest-state/intake.out" 2>&1; sleep 120; done
