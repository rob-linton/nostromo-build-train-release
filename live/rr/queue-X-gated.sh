#!/bin/bash
# L6 6 Dec (XO ruling (2), Captain 22:00 "the only full run on the train should be the pre-release cut"): NOFULL. A gated row in --all mode (L6_GATED_MODE=--all, a whole-crate run per label)
# is refused HERE, before any slot pick: prints one "ERROR NOFULL ..." line, launches nothing, exit 3 (10 Dec, observer: a refused launch is a failure; was exit 0) (the launcher goes on to its next
# row). Exempt only the release cut's own pre-cut run, which sets L6_CUT_FULL=1 from the run sheet. Main-based tests-lane rows
# never come through this script. To reverse: restore the .bak of this file.
# L6 23 Dec (Captain 21:25 AEDT "accept your test cut suggestions", XO GO install-first): no per-PR feature-gated rows; the daily GitHub
# full run covers every feature. Only the release cut (L6_CUT_FULL=1) or rr/PER-PR-GATED-ON passes. Exit 0: a skip, not a failure.
[ "${L6_CUT_FULL:-0}" = 1 ] || [ -e /var/tmp/example-lane/rr/PER-PR-GATED-ON ] || { echo "GATED-OFF ${L6_TAGSFX:-?} ${1:0:8}: per-PR gated rows stopped (Captain 21:25 AEDT); nothing launched"; exit 0; }
case " ${L6_GATED_MODE:-} " in *" --all "*) [ "${L6_CUT_FULL:-0}" = 1 ] || { echo "ERROR NOFULL refused: gated --all ${L6_TAGSFX:-?} ${1:0:8} (Captain 22:00; diff-selected gated rows run as before)"; exit 3; };; esac
# L6 1 Dec 10:4xZ XO SWITCH (crate by crate after the #85031 both-ways proof): gated rows now run under nextest-lanes,
# EXCEPT rows matching L6_NX_EXCLUDE (default sampleci-inference: 3 class-A tests, serial cargo test until L3 #85095).
# Same tags (prefix "gated"), same args <head40> <base40>. Old serial script: queue-X-gated-serial.sh. Each step prints STEPSECS=.
# CAPTAIN ORDER 12 Dec 01:13 AEDT rule 4 (L6): a change past 40 launched jobs gets no further train job until the XO decides (rr/overbudget.sh).
. /var/tmp/example-lane/rr/overbudget.sh; if l6_overbudget "" "gated${L6_TAGSFX:-} ${SLOTPICK_TAGHINT:-}"; then exit 3; fi
exec env L6_NX_EXCLUDE="${L6_NX_EXCLUDE:-^T:sampleci-inference}" L6_NX_TAGPFX="${L6_NX_TAGPFX:-gated}" bash /var/tmp/example-lane/rr/queue-X-gated-nx.sh "$@"
