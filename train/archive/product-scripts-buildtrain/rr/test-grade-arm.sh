#!/bin/bash
# test-grade-arm.sh: grade-arm.py counts an arm row that never ran as bad (2 Dec 2026, XO MAJOR: #85068 merged an uncapped
# query because its share-cap gate was cargo-blocked in the arm and the old grader left CB out of the bad list).
# Cases: cargo-blocked (CB, even with the base's tail), NOT-RUN, a "no free lane" tail; and the rows that stay out:
# rc 0, train2 N/A, and a real failure identical to the base's (SAME-TAIL). A could-not-look or NO DATA tail is bad (graded NOT-RUN)
# even when it matches the base's (XO 2 Dec): SAME-TAIL covers only a real failure.
set -u; D=$(cd "$(dirname "$0")" && pwd); T=$(mktemp -d); trap 'rm -rf "$T"' EXIT; bad=0
ok() { if eval "$2"; then echo "PASS $1"; else echo "FAIL $1"; bad=1; fi; }
cat > "$T/base.json" <<'J'
[{"key":"scripts/a.sh","rc":2,"cargo_blocked":1,"tail":"COULD-NOT-LOOK"},{"key":"scripts/s.sh","rc":1,"cargo_blocked":0,"tail":"same old red"},{"key":"scripts/d.sh","rc":2,"cargo_blocked":0,"tail":"FAIL(2): could not count targets, which is could-not-look"},{"key":"scripts/e.sh","rc":1,"cargo_blocked":0,"tail":"VERDICT=NO DATA"}]
J
cat > "$T/arm.json" <<'J'
[{"key":"scripts/a.sh","rc":2,"cargo_blocked":1,"tail":"COULD-NOT-LOOK"},
 {"key":"scripts/n.sh","rc":"NOT-RUN","cargo_blocked":0,"tail":"train2 skipped"},
 {"key":"scripts/l.sh","rc":1,"cargo_blocked":0,"tail":"[test-lane] ERROR: no free lane"},
 {"key":"scripts/ok.sh","rc":0,"cargo_blocked":0,"tail":""},
 {"key":"scripts/na.sh","rc":"N/A","cargo_blocked":0,"tail":""},
 {"key":"scripts/s.sh","rc":1,"cargo_blocked":0,"tail":"same old red"},
 {"key":"scripts/new.sh","rc":1,"cargo_blocked":0,"tail":"a new red"},
 {"key":"scripts/d.sh","rc":2,"cargo_blocked":0,"tail":"FAIL(2): could not count targets, which is could-not-look"},
 {"key":"scripts/e.sh","rc":1,"cargo_blocked":0,"tail":"VERDICT=NO DATA"}]
J
# shellcheck disable=SC2034  # o is read inside the ok() eval strings
o=$(python3 "$D/grade-arm.py" "$T/base.json" "$T/arm.json")
ok 'a cargo-blocked row is bad, even with the base tail' 'grep -q "('"'"'scripts/a.sh'"'"', 2, '"'"'CB'"'"')" <<<"$o"'
ok 'a NOT-RUN row is bad' 'grep -q "scripts/n.sh'"'"', '"'"'NOT-RUN'"'"', '"'"'NOT-RUN'"'"'" <<<"$o"'
ok 'a no-free-lane tail is graded NOT-RUN' 'grep -q "scripts/l.sh'"'"', '"'"'NOT-RUN'"'"', '"'"'NOT-RUN'"'"'" <<<"$o"'
ok 'a could-not-look tail is bad (NOT-RUN) even when the base tail matches' 'grep -q "scripts/d.sh'"'"', '"'"'NOT-RUN'"'"', '"'"'NOT-RUN'"'"'" <<<"$o"'
ok 'a NO DATA tail is bad (NOT-RUN) even when the base tail matches' 'grep -q "scripts/e.sh'"'"', '"'"'NOT-RUN'"'"', '"'"'NOT-RUN'"'"'" <<<"$o"'
ok 'a new red is bad' 'grep -q "scripts/new.sh'"'"', 1, '"'"'NEW'"'"'" <<<"$o"'
ok 'rc 0, N/A and a same-tail red stay out' '! grep -qE "ok.sh|na.sh|s.sh" <<<"$o"'
ok 'the summary counts 6 bad of 7 non-zero (N/A is not non-zero)' 'grep -q "ran=9 nonzero=7 bad=6" <<<"$o"'
[ $bad = 0 ] && echo TEST-GRADE-ARM PASS || echo TEST-GRADE-ARM FAIL; exit $bad
