#!/bin/bash
# test-url-source-scan.sh <run2.sh> [product clone]: what the main check does with the product's scanner list. Builds and starts nothing: it
# loads only scan_step from the script, and a stub stands for step(). Exit 0 = all pass.
set -u; F=$(readlink -f "${1:?run2.sh}"); GG=${2:-/home/reviewer/src/sample_project6}; T=$(mktemp -d); trap 'rm -rf "$T"' EXIT; ok=0; bad=0
sed -n '/^scan_step() {/,/^}/p' "$F" > "$T/fn"; echo 'early_red() { :; }' >> "$T/fn"; [ -s "$T/fn" ] || { echo "FAIL the script has no scan_step"; exit 1; }
[ "$(grep -c '^  scan_step$' "$F")" = 1 ] && ok=1 || { bad=1; echo "FAIL the rust tier calls scan_step once"; }
mkdir -p "$T/w/scripts" "$T/L"; L=$T/L M=main TIP=x; LIST=$(git -C "$GG" show origin/main:scripts/check-tests-lane-scanners.tsv)
run() { # run <list text> <rc> <step output>; prints what it said, the command, then REDS
  ( rm -rf "$T/w/backend" "$T/cmd"; cd "$T/w"; printf '%s\n' "$1" > scripts/check-tests-lane-scanners.tsv
    while IFS=$'\t' read -r c b w; do case "$c$b" in *[!a-z0-9_-]*|'') ;; *) [ "$b" = gone_tests ] || { mkdir -p "backend/crates/$c/tests"; : > "backend/crates/$c/tests/$b.rs"; } ;; esac; done <<< "$1"
    [ -n "${NOURL:-}" ] || { mkdir -p backend/crates/sampleci-mcp/tests; : > backend/crates/sampleci-mcp/tests/url_source_scan.rs; }
    REDS=" frontend-lint"; step() { printf '%s\n' "$5" > "$T/cmd"; printf '%s\n' "$O" > "$L/$M-$2.out"; case $RC in 0) ;; disk) REDS="$REDS $2(disk)" ;; *) REDS="$REDS $2" ;; esac; }
    RC=$2 O=$3; . "$T/fn"; scan_step; [ -f "$T/cmd" ] && echo "CMD $(cat "$T/cmd")"; echo "REDS=[$REDS]" ); }
ck() { if eval "$2"; then ok=$((ok+1)); echo "ok   $1"; else bad=$((bad+1)); echo "FAIL $1"; printf '%s\n' "$r" | sed 's/^/       /'; fi; }
line() { echo 'test result: ok. 3 passed; 0 failed; 0 ignored; 0 measured; 0 filtered out; finished in 1s'; }
G7=$(for i in 1 2 3 4 5 6 7 8; do line; done)
r=$(run "$LIST" 0 "$G7")
ck "main's own list: the 7 always programs and url_source_scan, sampleci-mcp named once, no API test, share_cap_guard among them" '[ "$(grep -oE -- "--test [a-z]" <<< "$r" | wc -l)" = 8 ] && [ "$(grep -o -- "-p sampleci-mcp " <<< "$r" | wc -l)" = 1 ] && [[ "$r" == *"--test url_source_scan"* ]] && [[ "$r" == *share_cap_guard* && "$r" != *"-p sample_project-api"* ]]'
ck "all ran and passed: no red" '[[ "$r" == *"REDS=[ frontend-lint]"* && "$r" == *"programs=8 of 8"* ]]'
ck "its command parses" 'bash -n <<< "$(sed -n "s/^CMD //p" <<< "$r")"'
r=$(run "$LIST" 101 "$(for i in 1 2 3 4 5; do line; done; echo 'test result: FAILED. 3 passed; 1 failed; 0 ignored'; echo 'test result: FAILED. 0 passed; 1 failed; 0 ignored'; echo 'error: test failed, to rerun pass `-p sample_project-db --test pr_2026_12_09_iceberg_name_collation_tests`'; echo 'error: test failed, to rerun pass `-p sample_project-policy --test pr_2026_12_19_device_trust_floor_one_rule_source_tests`')")
ck "a red names the failing programs, and an earlier red stays" '[[ "$r" == *"REDS=[frontend-lint scanners(pr_2026_12_09_iceberg_name_collation_tests,pr_2026_12_19_device_trust_floor_one_rule_source_tests)]"* ]]'
r=$(run "$LIST" 101 'error[E0425]: cannot find value'); ck "a build that fails is red without names" '[[ "$r" == *" scanners]"* ]]'
r=$(run "$LIST" 0 "$(for i in 1 2 3 4 5 6 7; do line; done; echo 'test result: ok. 0 passed; 0 failed; 4 ignored; 0 measured')"); ck "a program that ran no test is red" '[[ "$r" == *"scanners(ran-7-of-8)"* ]]'
r=$(run "$LIST" disk ""); ck "a disk stop stays a disk stop" '[[ "$r" == *"scanners(disk)]"* && "$r" != *ran-* ]]'
r=$(run "# nothing" 0 ""); ck "no always line is red, and nothing starts" '[[ "$r" == *"scanners(absent)"* && "$r" != *CMD* ]]'
r=$(run "$(printf 'sample_project-acl\tshare_cap_guard\talways\nsample_project-db\tgone_tests\talways\nsample_project-db\tx; touch pwned\talways')" 0 "$(line)")
ck "a missing file and a line with shell text are red and not run; the good line runs" '[[ "$r" == *"scanners-list(bad-line)"* && "$r" == *"--test share_cap_guard --"* && "$(grep ^CMD <<< "$r")" != *gone_tests* && "$(grep ^CMD <<< "$r")" != *pwned* ]]'
r=$(NOURL=1; run "$LIST" 0 "$(for i in 1 2 3 4 5 6 7; do line; done)"); ck "its file gone is red, and the seven still run" '[[ "$r" == *"scanners-list(bad-line)"* && "$r" == *"programs=7 of 7"* ]]'
r=$(M=int; run "$LIST" 0 "$(for i in 1 2 3 4 5 6 7; do line; done)"); ck "another branch than main runs the list alone" '[[ "$r" == *"programs=7 of 7"* && "$r" != *url_source_scan* && "$r" == *"REDS=[ frontend-lint]"* ]]'
echo "$ok ok, $bad failed"; [ $bad = 0 ]
