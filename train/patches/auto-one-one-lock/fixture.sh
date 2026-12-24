#!/bin/bash
# fixture.sh <auto-one.sh>: two callers that meet at one change place ONE row (24 Dec 2026). It takes one() from the given file. In a
# file with the lock, one_() is replaced by a stand-in with the real order (marker check, slow read, marker write, launch); in a file
# without it, the stand-in IS one(), which shows the race.
set -u; F=$(readlink -f "${1:?auto-one.sh}"); T=$(mktemp -d /tmp/onelock.XXXX); trap 'rm -rf "$T"' EXIT; mkdir -p $T/rr/launch
pass=0; fail=0; chk() { if [ "$2" = "$3" ]; then pass=$((pass + 1)); echo "PASS $1"; else fail=$((fail + 1)); echo "FAIL $1 (want $2, got $3)"; fi; }
grep -q '^one_() {' "$F" && nm=one_ || nm=one
{ echo "RR=$T/rr; DRY=\${DRY:-0}; lg() { echo \"\$*\" >> $T/log; }"
  awk '/^one\(\) \{ local r lk=/{on=1} on{print} on && /return \$r; \}$/{exit}' "$F"
  echo "$nm() { local m=\$RR/launch/.autoone-\$1-\${2:0:8}; [ -e \$m ] && return 0; [ -z \"\${FAILS:-}\" ] || return 1; sleep 1; echo x > \$m; setsid sleep 77.$$ > /dev/null 2>&1 < /dev/null & lg \"PLACED #\$1\"; return 0; }"
  echo 'one "$@"'; } > $T/h.sh
H=9d570c945c765a2b2c5a5339a0c9f88d151556b8; n() { grep -c "^PLACED #$1" $T/log 2>/dev/null; }
bash $T/h.sh 11 $H main & sleep 0.3; bash $T/h.sh 11 $H main; r2=$?; wait
chk "two callers, one change: one row"                      1 "$(n 11)"
[ $nm = one_ ] && { chk "... the second says it was busy"   1 "$(grep -c '^ONE-BUSY #11 01234567' $T/log)"; chk "... and returns non-0" 1 "$r2"; }
bash $T/h.sh 11 $H main; chk "a later call finds the marker (the waiting row does not hold the lock)" "0 1" "$? $(n 11)"
[ $nm = one_ ] && chk "... and is not told busy"            1 "$(grep -c '^ONE-BUSY #11' $T/log)"
bash $T/h.sh 21 $H main & bash $T/h.sh 22 $H main; wait;    chk "two different changes do not block each other" "1 1" "$(n 21) $(n 22)"
FAILS=1 bash $T/h.sh 31 $H main; chk "one_'s own return code comes back" 1 $?
bash $T/h.sh 31 $H main; chk "... and the lock was released" 1 "$(n 31)"
bash $T/h.sh 41 $H main & sleep 0.3; DRY=1 bash $T/h.sh 41 $H main; wait; [ $nm = one_ ] && chk "a dry read takes no lock" 0 "$(grep -c '^ONE-BUSY #41' $T/log)"
timeout -s KILL 0.4 bash $T/h.sh 61 $H main 2>/dev/null; [ $nm = one_ ] && { chk "a holder killed (SIGKILL) part-way: nothing placed, no marker" "0 no" "$(n 61) $([ -e $T/rr/launch/.autoone-61-${H:0:8} ] && echo yes || echo no)"
  bash $T/h.sh 61 $H main; chk "... and the next call places the row at once: the lock died with it" "1 0" "$(n 61) $(grep -c '^ONE-BUSY #61' $T/log)"; }
chmod 500 $T/rr/launch; [ $nm = one_ ] && { bash $T/h.sh 51 $H main 2>/dev/null; chk "an unwritable folder: goes on without the lock" 1 "$(n 51)"; }; chmod 700 $T/rr/launch
echo "RESULT $pass passed, $fail failed"; [ $fail = 0 ]
