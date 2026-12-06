#!/bin/bash
# fixture for tlhold-int.sh: flag absent / main / integration / unread base / list without tests-lane
set -u; RR=$(mktemp -d); trap 'rm -rf "$RR"' EXIT; . /var/tmp/example-lane/rr/tlhold-int.sh; LOG=$RR/log; bad=0
K="scripts/a.sh scripts/check-tests-lane.sh scripts/b.sh"
t(){ if [ "$2" = "$3" ]; then echo "  ok  $1"; else echo "  FAIL $1: got '$2' want '$3'"; bad=1; fi; }
t "no flag keeps tests-lane" "$(TLHOLD_BASE=integration/ExampleOrg-agents tlhold_filter 1 "$K")" "$K"
touch $RR/TL-HOLD-INT
t "flag + main keeps it" "$(TLHOLD_BASE=main tlhold_filter 2 "$K")" "$K"
t "flag + integration drops it" "$(TLHOLD_BASE=integration/ExampleOrg-agents tlhold_filter 3 "$K")" "scripts/a.sh scripts/b.sh"
t "flag + integration logs" "$(grep -c 'TL-HOLD-INT: tests-lane deferred #3' $LOG)" "1"
t "flag + unread base drops it" "$(TLHOLD_BASE= tlhold_filter 4 "$K")" "scripts/a.sh scripts/b.sh"
t "flag + only tests-lane -> empty" "$(TLHOLD_BASE=integration/ExampleOrg-agents tlhold_filter 5 scripts/check-tests-lane.sh)" ""
t "flag + no tests-lane unchanged" "$(TLHOLD_BASE=integration/ExampleOrg-agents tlhold_filter 6 "scripts/a.sh scripts/check-tests-lane-x.sh")" "scripts/a.sh scripts/check-tests-lane-x.sh"
[ $bad = 0 ] && echo "TEST-TLHOLD-INT PASS" || echo "TEST-TLHOLD-INT FAIL"; exit $bad
