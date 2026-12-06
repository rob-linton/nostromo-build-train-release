#!/bin/bash
# test-recheck-l6.sh: the XO 2 Dec 08:04 pre-merge signer recheck in automerge.sh (#85063 shape). Runs the runner's OWN block
# text (RECHECK_TARGET overrides the file) against a stub signer and a temp queue. Both ways:
#   signer RECHECK-OK (rc 0)      -> falls through to the merge path, queue untouched
#   signer RECHECK-REFUSE (rc 1)  -> WITHDRAWN, its line dropped through qedit, the other lines kept in order, no merge
#   signer could not look (rc 2)  -> REFUSE this round, line KEPT (could-not-look is never a withdraw and never a pass)
# Exit 0 = PASS.
set -u; T=$(mktemp -d); trap 'rm -rf "$T"' EXIT; bad=0
blk=$(awk '/XO 2 Dec 08:04 \(#85063/{f=1} f{print} f&&/could not look \(rc/{exit}' ${RECHECK_TARGET:-/var/tmp/example-lane/rr/automerge.sh})
[ -n "$blk" ] || { echo "FAIL block not found in the runner"; echo TEST-RECHECK-L6 FAIL; exit 1; }
A=$(printf 'a%.0s' {1..40}); B=$(printf 'b%.0s' {1..40}); C=$(printf 'c%.0s' {1..40})
run() { # $1 = stub rc, $2 = stub last line
  printf '13784 %s main\n15063 %s main\n14040 %s main\n' "$C" "$B" "$A" > $T/q
  printf '#!/bin/bash\necho "noise"\necho "%s"\nexit %s\n' "$2" "$1" > $T/rk.sh
  : > $T/log
  out=$(P=15063 H=$B RR=$T AUTOMERGE_RECHECK="bash $T/rk.sh" AUTOMERGE_QUEUE=$T/q bash -c '
    say(){ echo "$*" >> '"$T"'/log; }
    '"$blk"'
    echo FELL-THROUGH' 2>&1); rc=$?
}
ok() { if eval "$2"; then echo "PASS $1"; else echo "FAIL $1 (rc=$rc out=$out log=$(cat $T/log) q=$(cat $T/q | tr '\n' '|'))"; bad=1; fi; }
run 0 "RECHECK-OK #85063 bbbbbbbb"
ok "signer OK: falls through to merge, queue untouched" '[ $rc = 0 ] && echo "$out" | grep -q FELL-THROUGH && [ $(wc -l < $T/q) = 3 ]'
run 1 "RECHECK-REFUSE #85063 bbbbbbbb :: G: gated row classification (red rc=1)"
ok "signer REFUSE: WITHDRAWN, its line dropped, others kept in order, no merge" '[ $rc = 1 ] && ! echo "$out" | grep -q FELL-THROUGH && grep -q "^WITHDRAWN #85063 bbbbbbbb signer RECHECK-REFUSE" $T/log && [ "$(cat $T/q)" = "$(printf "13784 %s main\n14040 %s main" "$C" "$A")" ]'
run 2 "Traceback: gh api 502"
ok "signer could not look: REFUSE this round, line KEPT, no merge" '[ $rc = 1 ] && ! echo "$out" | grep -q FELL-THROUGH && grep -q "could not look (rc 2)" $T/log && [ $(wc -l < $T/q) = 3 ]'
[ $bad = 0 ] && echo "TEST-RECHECK-L6 PASS" || echo "TEST-RECHECK-L6 FAIL"; exit $bad
