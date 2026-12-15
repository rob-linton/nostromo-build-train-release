#!/bin/bash
# fixture for dupcheck v3 (observer 16 Dec 00:22 AEDT): "ended-green" = what the signer credits. Scratch only, reads nothing live.
# Usage: fixture5.sh <dupcheck.py>
D=${1:?}; T=$(mktemp -d); trap 'rm -rf "$T"' EXIT; pass=0; fail=0
H=bd0e61f91addfcbe1b3144b776946b73195059f3
mkdir -p "$T/launch" "$T/rr"; printf '# c\tl\tcmd\n' > "$T/gated.tsv"
export DUPCHECK_DB=$T/db DUPCHECK_LAUNCH=$T/launch DUPCHECK_GATED_TSV=$T/gated.tsv DUPCHECK_RR=$T/rr
python3 -c "import sqlite3,sys; c=sqlite3.connect(sys.argv[1]); c.execute('create table rows(tag text, state text, steps text, sha text, rc integer)'); c.commit()" "$T/db"
row() { python3 -c "import sqlite3,sys; c=sqlite3.connect(sys.argv[1]); c.execute('delete from rows where tag=?',(sys.argv[2],)); rc=None if sys.argv[6]=='-' else int(sys.argv[6]); c.execute('insert into rows values(?,?,?,?,?)',(sys.argv[2],sys.argv[3],sys.argv[4],sys.argv[5],rc)); c.commit()" "$T/db" "$@"; }
rec() { local tag=$1 head=$2; shift 2; python3 -c 'import json,sys,shlex; json.dump({"args":" ".join(shlex.quote(a) for a in sys.argv[2:]), "env": "L6_TAGSFX=x"},open(sys.argv[1],"w"))' "$T/launch/$tag.json" "$@"; }
dc() { python3 -I "$D" "$@" 2>&1 | tr '\n' ' '; }
ck() { if [[ "$3" =~ $2 ]]; then pass=$((pass+1)); echo "ok   $1"; else fail=$((fail+1)); echo "FAIL $1: want /$2/ got [$3]"; fi; }
F='T:rustfmt|cargo fmt --all -- --check'
# the #86860 shape: rustfmt green inside l5gg-9b8fd790-m, killed rc 143 by the resize stop, then VOIDed
rec l5gg $H "$F"; row l5gg ended '[[0,"T:rustfmt"]]' $H 143
o=$(dc queue-X-l1-rows-run.sh x '' l5hg $H "$F"); ck "N1 green step inside a row that ended rc 143: NOT a cover, the step runs" '^KEEPIDX 0 1 2 $' "$o"
echo 'l5gg VOID-host worker_b-resize-stop-2026-12-15T08:39Z' > "$T/rr/void-rows.txt"; row l5gg ended '[[0,"T:rustfmt"]]' $H 0
o=$(dc queue-X-l1-rows-run.sh x '' l5hg $H "$F"); ck "N2 VOIDed row with a green step and END rc 0: NOT a cover" '^KEEPIDX 0 1 2 $' "$o"
row l5gg ended '[[0,"T:rustfmt"]]' $H -
: > "$T/rr/void-rows.txt"
o=$(dc queue-X-l1-rows-run.sh x '' l5hg $H "$F"); ck "N3 ended row with no recorded rc: NOT a cover" '^KEEPIDX 0 1 2 $' "$o"
rec ok1 $H "$F"; row ok1 ended '[[0,"T:rustfmt"]]' $H 0
o=$(dc queue-X-l1-rows-run.sh x '' l5hg $H "$F"); ck "N4 honest green row (END rc 0, not VOID): dropped as before" '^DROP T:rustfmt ended-green:ok1 .*SKIPALL' "$o"
echo 'ok1 VOID-test' > "$T/rr/void-rows.txt"; rec run1 $H "$F"; row run1 running '[]' $H -
o=$(dc queue-X-l1-rows-run.sh x '' l5hg $H "$F"); ck "N5 a VOID green row no longer covers; a running non-VOID row still holds it back with a follow-up" '^DROP T:rustfmt running:run1 FOLLOW 2 run1 SKIPALL' "$o"
echo 'run1 VOID-test' >> "$T/rr/void-rows.txt"
o=$(dc queue-X-l1-rows-run.sh x '' l5hg $H "$F"); ck "N6 a VOID running row holds nothing back" '^KEEPIDX 0 1 2 $' "$o"
# settled (the follow-up's question after its covering row ends)
echo 'ok1 VOID-test' > "$T/rr/void-rows.txt"; row run1 ended '[[0,"T:rustfmt"]]' $H 143   # ok1 stays VOID so run1 is the only cover
o=$(dc --settled run1 queue-X-l1-rows-run.sh x '' l5hg $H "$F"); ck "S1 covering row killed rc 143 after a green step: the follow-up relaunches" '^KEEPIDX 0 1 2 $' "$o"
row run1 ended '[[1,"T:rustfmt"]]' $H 143
o=$(dc --settled run1 queue-X-l1-rows-run.sh x '' l5hg $H "$F"); ck "S2 covering row killed after a RED step: the red stands, nothing relaunched" '^SKIPALL' "$o"
row run1 ended '[[0,"T:rustfmt"]]' $H 0
o=$(dc --settled run1 queue-X-l1-rows-run.sh x '' l5hg $H "$F"); ck "S3 covering row ended rc 0 with the step green: nothing relaunched" '^SKIPALL' "$o"
printf 'ok1 VOID-test\nrun1 VOID-test\n' > "$T/rr/void-rows.txt"
o=$(dc --settled run1 queue-X-l1-rows-run.sh x '' l5hg $H "$F"); ck "S4 covering row VOIDed after it ended green: the follow-up relaunches" '^KEEPIDX 0 1 2 $' "$o"
# v3.1: an unreadable (not missing) void-rows.txt keeps everything; a missing one voids nothing
ckn() { if [[ "$3" =~ $2 ]]; then fail=$((fail+1)); echo "FAIL $1: must not match /$2/ got [$3]"; else pass=$((pass+1)); echo "ok   $1"; fi; }
rm -f "$T/rr/void-rows.txt"; row ok1 ended '[[0,"T:rustfmt"]]' $H 0
o=$(dc queue-X-l1-rows-run.sh x '' l5hg $H "$F"); ck "U1 void-rows.txt missing: nothing voided, an honest green still drops" '^DROP T:rustfmt ended-green' "$o"
mkdir "$T/rr/void-rows.txt"
o=$(dc queue-X-l1-rows-run.sh x '' l5hg $H "$F"); ckn "U2 void-rows.txt unreadable (a directory): no KEEPIDX/SKIPALL, the caller launches as given" '(KEEPIDX|SKIPALL)' "$o"; ck "U2 ... and it says ERROR" '^ERROR' "$o"
echo "PASS $pass FAIL $fail"; [ $fail = 0 ]
