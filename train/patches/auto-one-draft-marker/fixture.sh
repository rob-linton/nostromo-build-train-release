#!/bin/bash
# fixture.sh <auto-one.sh>: a row refused as a draft does not keep its "placed" marker once the PR is ready (24 Dec 2026). Takes
# draft_unmark() and the sweep's marker test from the given file and runs them on made-up launch folders. A file without the function
# keeps the marker, which is the defect.
set -u; F=$(readlink -f "${1:?auto-one.sh}"); T=$(mktemp -d /tmp/draftmark.XXXX); trap 'rm -rf "$T"' EXIT; mkdir -p $T/rr/launch
pass=0; fail=0; chk() { if [ "$2" = "$3" ]; then pass=$((pass + 1)); echo "PASS $1"; else fail=$((fail + 1)); echo "FAIL $1 (want $2, got $3)"; fi; }
{ echo "RR=$T/rr; DRY=\${DRY:-0}; ROWS=$T/rows-stub-$$.sh; lg() { echo \"\$*\" >> $T/log; }"
  awk '/^draft_unmark\(\) \{/{on=1} on{print} on && /; \}$/{exit}' "$F"; awk '/^relook_due\(\) \{/{on=1} on{print} on && /-ge .*; \}$/{exit}' "$F"
  echo 'p=$1; H=$2'; grep -E '^    draft_unmark "\$p"' "$F"
  echo 'while :; do'; grep -E '^    if \[ "\$DRY" != 1 \] && \[ -e "\$RR/launch/.autoone-\$p-\$\{H:0:8\}" \] && ! relook_due' "$F" | sed 's/then continue; fi/then echo KEPT; exit; fi/'; echo 'echo LOOK; exit; done'; } > $T/h.sh
H=9d570c945c765a2b2c5a5339a0c9f88d151556b8; h=01234567; L=$T/rr/launch
mk() { echo "PLACED 1 x" > $L/.autoone-$1-$h; date +%s > $L/.autoone-relook-$1-$h; printf '%b' "$2" > $L/.autoone-$1-$h.out; }
go() { bash $T/h.sh $1 $H; }
mk 1 'REFUSE-DRAFT l6one1 #1 01234567: why\n';                                chk "refused as a draft: looked at again at once" LOOK "$(go 1)"
chk "... and logged" 1 "$(grep -c '^DRAFT-UNMARK #1 ' $T/log 2>/dev/null)"
mk 2 'slotpick: t\nl6one2-01234567-t DETACHED-LAUNCH rc=0\n';                 chk "a row that launched keeps its marker" KEPT "$(go 2)"
mk 3 'REFUSE-DRAFT l6one3 #3 01234567: why\nl6one3-01234567-t DETACHED-LAUNCH rc=0\n'; chk "refused, then launched: keeps it" KEPT "$(go 3)"
mk 4 'l6one4-01234567-t DETACHED-LAUNCH rc=0\nREFUSE-DRAFT cover4one #4 01234567: gate\n'; chk "launched, then a gate refused: looked at again (carry skips what ran)" LOOK "$(go 4)"
mk 5 'slotpick: HOLD\n';                                                      chk "still waiting for a slot: keeps it" KEPT "$(go 5)"
mk 6 'it said REFUSE-DRAFT somewhere\n';                                      chk "only the launcher's own line counts" KEPT "$(go 6)"
mk 7 'REFUSE-DRAFT l6one7 #7 01234567: why\n'; printf 'sleep 6\n' > $T/rows-stub-$$.sh; bash $T/rows-stub-$$.sh l6one7 $H & sleep 0.3; chk "another row of that look still waits: keeps it" KEPT "$(go 7)"; wait
chk "... and it is looked at once that row is gone" LOOK "$(go 7)"
mk 8 'REFUSE-DRAFT l6one8 #8 01234567: why\n'; go 8 > /dev/null; echo "PLACED 2 x" > $L/.autoone-8-$h; date +%s > $L/.autoone-relook-8-$h; chk "once per refusal: a new marker stays" KEPT "$(go 8)"
mk 9 'REFUSE-DRAFT l6one9 #9 01234567: why\n'; [ "$(DRY=1 go 9)" = LOOK ] && [ -e $L/.autoone-9-$h ] && r=kept || r=gone; chk "a dry read removes nothing" kept $r
echo "RESULT $pass passed, $fail failed"; [ $fail = 0 ]
