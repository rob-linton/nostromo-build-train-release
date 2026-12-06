#!/bin/bash
# L6 1 Dec 10:4xZ XO SWITCH (crate by crate after the #85031 both-ways proof): gated rows now run under nextest-lanes,
# EXCEPT rows matching L6_NX_EXCLUDE (default sampleci-inference: 3 class-A tests, serial cargo test until L3 #85095).
# Same tags (prefix "gated"), same args <head40> <base40>. Old serial script: queue-X-gated-serial.sh. Each step prints STEPSECS=.
exec env L6_NX_EXCLUDE="${L6_NX_EXCLUDE:-^T:sampleci-inference}" L6_NX_TAGPFX="${L6_NX_TAGPFX:-gated}" bash /var/tmp/example-lane/rr/queue-X-gated-nx.sh "$@"
