#!/bin/bash
. /var/tmp/example-lane/rr/slotdefault.sh  # L6_SLOT set by the caller = one pinned slot (observer 21:47: a solo row, not beside parallel test slots)
# L6 4 Dec 11:1xZ (L4, observer 21:47): the cbr absent-case timing-class SOLO row: two #[ignore] tests run one at a time,
# --test-threads=1, in a row of their own. Expected: solo = PASS; planted = its test passes only if the class detects the
# planted delay ("unknown" in both blocks). The test prints its own load at start and end; COULD-NOT-LOOK is not green.
# Usage: L6_SLOT=<letter> queue-X-l6-l4cbr.sh <head40>
(
set -u; cd /var/tmp/example-lane/rr
H=${1:?sha}; [ ${#H} = 40 ] || { echo NEED-FULL-SHA; exit 2; }
( . ./slot${L6_SLOT}-q.sh; P="$P|^test |^test result|panicked|FAILED|left:|right:|TIMING-CLASS|^     Running"
eval "$(declare -f q | sed 's/head -n 40/head -n 400/; s/grep -E -A4/grep -E -A12/; s/tail -n 8/tail -n 40/')"
F="--features test-hooks,test-license-injection --test pr_2026_10_06_cbr_conversation_api_tests"
q l4cbr-${H:0:8}-${L6_SLOT} $H \
  "T:timing-class-solo|$TL cargo test --locked -p sample_project-api $F -- --ignored --exact absent_cases_timing_class_solo --test-threads=1 --nocapture" \
  "T:timing-class-planted|$TL cargo test --locked -p sample_project-api $F -- --ignored --exact absent_cases_timing_class_detects_a_planted_delay --test-threads=1 --nocapture"
) 2>&1 | grep -E 'DETACHED-LAUNCH|ERROR|Error'
)
