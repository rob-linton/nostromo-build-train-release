#!/bin/bash
# test-guard-before-pick.sh <seam file>...  (L6 12 Dec; XO B second finding)
# The rule-4 guard must refuse an over-budget row BEFORE slotdefault.sh asks the picker, so it never takes a pick or a PACE start.
# Each seam is copied to a temp dir with its slotdefault.sh source pointed at a stub that writes PICK-ASKED to a record file and
# exits 0 (so nothing past the pick ever runs: no launch, no host). Live launch counts are read from state.db, read-only.
# Expect: #85679 (n=138, no allow line) -> rc 3, NO pick asked; #86216 (under 40) and a no-PR tag -> the pick IS asked.
# The pre-12-Dec seams ask the pick first and refuse after it, so the over-budget case FAILS on them.
# In plain English: proves a change that has used its 40 jobs is turned away before it can take a build slot.
set -u
W=$(mktemp -d /tmp/l6-gbp.XXXXXX); trap 'rm -rf "$W"' EXIT
printf 'echo PICK-ASKED >> "%s/rec"; exit 0\n' "$W" > "$W/slotdefault-stub.sh"
H=952e2f8d5ecf82c5e86b577b5811f3740e39423b; pass=0; fail=0
ok() { if [ "$2" = "$3" ]; then echo "PASS $1: $3"; pass=$((pass+1)); else echo "FAIL $1: want $2 got $3"; fail=$((fail+1)); fi; }
for f in "$@"; do
  b=$(basename "$f"); sed "s#/var/tmp/example-lane/rr/slotdefault.sh#$W/slotdefault-stub.sh#" "$f" > "$W/$b"
  case "$b" in
    queue-X-gaterow*)  args() { echo "$H $1 scripts/check-share-cap-guard.sh"; } ;;
    queue-X-chatfull*) args() { echo "$H"; } ;;
    *)                 args() { echo "$1 $H T:x|true"; } ;;
  esac
  for c in "over-budget:cover15679g517c:" "under-budget:l1fb16216c:" "no-PR:gatedr36:" "over-budget-env-only:gatedd1:15679"; do
    IFS=: read -r name tag pr <<< "$c"; : > "$W/rec"
    ( cd /var/tmp/example-lane/rr && env ${pr:+L6_PLACE_PR=$pr} L6_CHATTAG="$tag" SLOTPICK_TAGHINT="$tag" timeout 30 bash "$W/$b" $(args "$tag") </dev/null >/dev/null 2>&1 ); rc=$?
    asked=$([ -s "$W/rec" ] && echo asked || echo not-asked)
    case "$name" in over-budget*) ok "$b $name ($tag${pr:+ PR=$pr})" "rc=3 not-asked" "rc=$rc $asked";;
                    *)            ok "$b $name ($tag)" "asked" "$asked";; esac
  done
done
echo "GUARD-BEFORE-PICK-TEST pass=$pass fail=$fail ($*)"; [ $fail = 0 ]
