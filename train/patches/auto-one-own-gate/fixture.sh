#!/bin/bash
# fixture.sh <auto-one.sh>: a shell unit's own test ("T: unit X: no green gate row T:<label> ... (its own test)") is placed through
# the head's local-gates.tsv (#87260, 17 Dec 2026). Runs the planner (v9_plan's python) cut out of the given file, on a temp repo.
set -u; F=$(readlink -f "${1:?auto-one.sh}"); T=$(mktemp -d /tmp/owngate.XXXX); trap 'rm -rf "$T"' EXIT
pass=0; fail=0; chk() { if [[ "$3" == $2 ]]; then pass=$((pass + 1)); echo "PASS $1"; else fail=$((fail + 1)); echo "FAIL $1 (got: ${3:0:260})"; fi; }
awk '/^v9_plan\(\) \{/{on=1; next} on && /^PY$/{exit} on' "$F" > $T/plan.py; [ -s $T/plan.py ] || { echo "FAIL no planner found"; exit 1; }
awk '/^cv9\(\) \{/{on=1; next} on && /^PY$/{exit} on' "$F" > $T/cv9.py; [ -s $T/cv9.py ] || { echo "FAIL no cv9 found"; exit 1; }
git init -q $T/g; cd $T/g; git config user.email t@example.invalid; git config user.name t; mkdir -p scripts deploy; echo a > deploy/x.sh; echo a > deploy/m.sh
printf 'deploy/test-x.sh\ttriggered\tglob:deploy/x.sh\t-\tbare\nscripts/test-s.sh\ttriggered\tglob:deploy/x.sh\t--self-test\targs\nscripts/test-dup.sh\ttriggered\tglob:deploy/x.sh\t-\tone\ndeploy/test-dup.sh\ttriggered\tglob:deploy/x.sh\t-\ttwo\ntools/test-t.sh\ttriggered\tglob:deploy/x.sh\t-\ttools\nbench/test-b.sh\ttriggered\tglob:deploy/x.sh\t-\tbench\nscripts/lint.py\ttriggered\tglob:deploy/x.sh\t-\tpy\nscripts/test-off.sh\texcluded\t-\t-\toff\nscripts/test-m.sh\ttriggered\tglob:deploy/m.sh\t-\tbare of two\nscripts/test-m.sh\ttriggered\tglob:deploy/x.sh\t--self-test\tself of two\n' > scripts/local-gates.tsv
git add -A; git commit -qm base; B=$(git rev-parse HEAD); echo b > deploy/x.sh; git commit -qam head; H=$(git rev-parse HEAD); mkdir -p $T/rr/launch; : > $T/steps
own() { echo "WHY T: unit deploy/$1.sh: no green gate row T:$2 at this head (its own test)"; }
plan() { printf '%s\n' "$1" > $T/why; printf '%s' "${2:-}" > $T/carry; env AUTOONE_ARMCOVER=/bin/true AUTOONE_NAMED_COVER=/bin/true ${3:-X=1} python3 -I $T/plan.py 1 "$H" "$B" ${H:0:8} $T/why $T/carry $T/steps $T/rr $T/g 2>&1; }
o=$(plan "$(own x test-x)");            chk "a bare gate outside scripts/ is placed"     'GATE deploy/test-x.sh' "$(grep ^GATE <<< "$o")"
                                        chk "... and kept from the strip"                'KEEP deploy/test-x.sh' "$(grep ^KEEP <<< "$o")"
o=$(plan "$(own x test-s)");            chk "a gate's argument comes from its one row"   'GATE scripts/test-s.sh+--self-test' "$(grep ^GATE <<< "$o")"
o=$(plan "$(own x lint.py)");           chk "a .py gate keeps its extension in the label" 'GATE scripts/lint.py' "$(grep ^GATE <<< "$o")"
o=$(plan "$(own x test-x)
$(own m test-s)");                      chk "two reasons, two gates"                     '2' "$(grep -c ^GATE <<< "$o")"
o=$(plan "$(own x test-x)" "TOK deploy/test-x.sh
TOKL deploy/test-x.sh T:test-x
"); grep -q '^GATE' <<< "$o" && r=placed || r=none
                                        chk "a gate already in a live row is not placed again" 'none' "$r"
# carry end to end: a launch record at this head -> cv9 -> the planner. state = queued | red (its gate step ran, rc 1) | notrun
carry() { printf '{"sha":"%s","args":"%s cover1one deploy/test-x.sh\\\\ scripts/test-s.sh+--self-test\\\\ bench/test-b.sh ","env":""}' $H $H > $T/rr/launch/hand1-${H:0:8}-u.json
  case $1 in queued) J='["queued",[],[]]';; red) J='["ended",[],["test-x","test-s","test-b"]]';; notrun) J='["notrun",[],[]]';; esac
  AUTOONE_RSJ="{\"hand1-${H:0:8}-u\":$J}" python3 -I $T/cv9.py $T/rr/launch ${H:0:8} $H 1; }
placed() { grep -c ^GATE <<< "$(plan "$(own x test-x)" "$(carry $1)
")"; }
chk "a deploy/ gate waiting in another row is not placed again" '0' "$(placed queued)"
chk "a deploy/ gate that ran red at this head is not re-run"    '0' "$(placed red)"
chk "a deploy/ gate whose row never ran is placed"              '1' "$(placed notrun)"
for st in queued red; do chk "a bench/ gate ($st) is not placed again (lane 6, 17 Dec)" '0' "$(grep -c ^GATE <<< "$(plan "$(own x test-b)" "$(carry $st)
")")"; done
chk "a scripts/ token is still read"                            '*TOK scripts/test-s.sh+--self-test*' "$(carry queued)"
rm -f $T/rr/launch/*
o=$(plan "$(own x test-dup)");          chk "two scripts with one label: nothing placed" '' "$(grep ^GATE <<< "$o")"
                                        chk "... and the note says why"                  '*2 local-gates.tsv scripts*hand row*' "$(grep ^NOTE <<< "$o")"
o=$(plan "$(own x test-none)");         chk "an unlisted test: nothing placed"           '' "$(grep ^GATE <<< "$o")"
                                        chk "... and the note says why"                  '*0 local-gates.tsv scripts*hand row*' "$(grep ^NOTE <<< "$o")"
o=$(plan "$(own x test-t)
$(own m test-x)");                      chk "a path the gate row refuses does not take the other gates with it" 'GATE deploy/test-x.sh' "$(grep ^GATE <<< "$o")"
                                        chk "... and the note says why"                  '*the gate row refuses tools/test-t.sh (hand row)*' "$(grep ^NOTE <<< "$o")"
o=$(plan "$(own x test-off)");          chk "an excluded gate is not placed"             '' "$(grep ^GATE <<< "$o")"
o=$(plan "WHY T: unit deploy/x.sh has no tests"); chk "a near-miss reason is still not placeable" '*not placeable here*' "$(grep ^NOTE <<< "$o")"
o=$(plan "WHY T: thing gate=scripts/test-s.sh+--self-test needs it"); chk "the old gate= road is unchanged" 'GATE scripts/test-s.sh+--self-test' "$(grep ^GATE <<< "$o")"
o=$(plan "$(own x test-x)" "" AUTOONE_OWNGATE=0); chk "AUTOONE_OWNGATE=0 is the old behaviour" '*not placeable here*' "$(grep ^NOTE <<< "$o")"
echo "RESULT $pass passed, $fail failed"; [ $fail = 0 ]
