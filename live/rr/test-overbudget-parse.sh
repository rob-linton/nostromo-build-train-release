#!/bin/bash
# test-overbudget-parse.sh [overbudget.sh to test] [seam file(s) whose guard line to test...]  (L6 12 Dec; XO follow-up to rule 4)
# Which change number the rule-4 guard finds, for every tag form the launchers use, against the live launch counts (read-only
# state.db). Uses #85679 (n=138, no allow line: must be REFUSED), #86216 (under 40: passes), #85942 (allow line 146: passes) and the
# cut and no-PR forms (must pass: a missing number never fails closed). The gatednx15679g1 and gated85679a1 cases FAIL on the
# pre-12-Dec overbudget.sh ("<PR>g" only). Seam files: each one's guard line is run with its source path pointed at the file under
# test and must refuse #85679 given only by L6_PLACE_PR or L6_HEADCHECK. Writes nothing. In plain English: proves a change number
# written anywhere a launcher puts it is seen by the over-40 stop.
set -u
OB=${1:-/var/tmp/example-lane/rr/overbudget.sh}; shift || true
H=952e2f8d5ecf82c5e86b577b5811f3740e39423b; pass=0; fail=0
ok() { if [ "$2" = "$3" ]; then echo "PASS $1: $3"; pass=$((pass+1)); else echo "FAIL $1: want $2 got $3"; fail=$((fail+1)); fi; }
run() { ( . "$OB"; if out=$(l6_overbudget "$1" "$2"); then echo "REFUSED"; else echo "ALLOWED"; fi ); }
# refused: #85679 in every launcher form
ok 'gatednx15679g1 (direct gated-nx, default prefix)' REFUSED "$(run '' 'gatednx15679g1 ')"
ok 'gated85679g1 (gated.sh form)'                    REFUSED "$(run '' 'gated85679g1 ')"
ok 'gated85679f (observer form)'                     REFUSED "$(run '' 'gated85679f ')"
ok 'gated85679a1 (letter then digit)'                REFUSED "$(run '' 'gated85679a1 ')"
ok 'gated85679 (bare)'                               REFUSED "$(run '' 'gated85679 ')"
ok 'cover15679g1281'                                 REFUSED "$(run '' 'cover15679g1281 ')"
ok 'hint #85679'                                     REFUSED "$(run '' 'gatedd1 x #85679')"
ok 'stem l7xt15679'                                  REFUSED "$(run '' 'l7xt15679 ')"
ok 'first arg 15679'                                 REFUSED "$(run 15679 'gatedd1 ')"
# allowed
ok 'gated86216g1 (under 40)'                         ALLOWED "$(run '' 'gated86216g1 ')"
ok 'gated85942f (allow line 146)'                    ALLOWED "$(run '' 'gated85942f ')"
ok 'crfe (cut)'                                      ALLOWED "$(run '' 'crfe ')"
ok 'gatedd1 (no PR: never fails closed)'             ALLOWED "$(run '' 'gatedd1 ')"
ok 'gatedr36 #int (release row)'                     ALLOWED "$(run '' 'gatedr36 #int')"
# seam guard lines: PR only in the environment
for f in "$@"; do
  g=$(grep -m1 '^\. /var/tmp/example-lane/rr/overbudget.sh' "$f"); g=${g/\/var\/tmp\/example-lane\/rr\/overbudget.sh/$OB}
  for e in "L6_PLACE_PR=15679" "L6_HEADCHECK=15679 $H"; do
    env "$e" L6_NX_TAGPFX=gated L6_TAGSFX=d1 bash -c "set -- zz $H; $g; exit 0" >/dev/null 2>&1; r=$?; [ $r = 3 ] && r=REFUSED || r="ALLOWED(rc=$r)"
    ok "$(basename "$f") [$e, suffix d1]" REFUSED "$r"; done
  env L6_NX_TAGPFX=gated L6_TAGSFX=d1 bash -c "set -- zz $H; $g; exit 0" >/dev/null 2>&1; r=$?; [ $r = 3 ] && r=REFUSED || r="ALLOWED(rc=$r)"
  ok "$(basename "$f") [no PR anywhere]" "ALLOWED(rc=0)" "$r"
done
echo "OVERBUDGET-PARSE-TEST pass=$pass fail=$fail ($OB${*:+; seams: $*})"; [ $fail = 0 ]
