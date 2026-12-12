#!/bin/bash
# rr/test-headgate-strip-gateev.sh [headgate.sh] [moved-to-cut.txt]: l6_strip_at_cut must not read the GATEEV snip's own
# '[ "$G" = scripts/check-bin-target-tests.sh ]' as the step's script (L6 12 Dec: l6cm16348 g065 --self-test was falsely stripped),
# and must still strip a real moved gate. Offline: gh is stubbed (the PR "edits" nothing) and the strip log is a scratch file.
# Fixtures: rr/fixtures/sac-g065-rowform-gateev.txt (the real l6cm16348 step), rr/fixtures/sac-bintarget-rowform-gateev.txt
# (gen-guest gate() output for check-bin-target-tests). Prints RESULT PASS=n FAIL=m; exit 0 only when FAIL=0.
# In plain English: a gate run inside an ordinary row must not be thrown away just because its result checker mentions another gate.
HERE=$(cd "$(dirname "$0")" && pwd); RR=/var/tmp/example-lane/rr; HG=${1:-$RR/headgate.sh}; LIST=${2:-$RR/moved-to-cut.txt}; FX=$HERE/fixtures
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
awk '/^l6_strip_at_cut\(\) \{/{f=1} f{print} f&&/^}/{exit}' "$HG" > "$T/fn.sh"
printf '#!/bin/bash\nexit 0\n' > "$T/gh"; chmod +x "$T/gh"
export L6_SAC_GH="$T/gh" L6_SAC_LOG="$T/log" L6_SAC_LIST="$LIST" L6_SAC_RR="$RR" L6_SAC_OFF_FILE="$T/no-off-switch"
H=da82f0b117badf4121430d63c6c98ae6b12054d9; P=0; F=0
ck() { local name=$1 want=$2 got=$3; if [ "$want" = "$got" ]; then P=$((P+1)); echo "ok   $name"; else F=$((F+1)); echo "FAIL $name: want $want got $got"; fi; }
run() { ( source "$T/fn.sh"; l6_strip_at_cut 16348 "l6zz16348 #86348" $H "$@" >/dev/null 2>&1; echo "rc=$? n=${#L6_SAC_STEPS[@]}" ); }
G065=$(head -n 1 "$FX/sac-g065-rowform-gateev.txt"); BT=$(head -n 1 "$FX/sac-bintarget-rowform-gateev.txt")
case "$G065" in *'"$G" = scripts/check-bin-target-tests.sh'*) ck "fixture g065 carries the GATEEV comparison" y y;; *) ck "fixture g065 carries the GATEEV comparison" y n;; esac
ck "rows: g065 row-form step with GATEEV is KEPT"            "rc=0 n=1" "$(run rows "$G065")"
ck "rows: check-bin-target-tests row-form step is STRIPPED"  "rc=3 n=0" "$(run rows "$BT")"
ck "rows: g065 kept beside a stripped bin-target step"       "rc=0 n=1" "$(run rows "$BT" "$G065")"
ck "gates: check-bin-target-tests STRIPPED"                  "rc=3 n=0" "$(run gates scripts/check-bin-target-tests.sh)"
ck "gates: g065 +--self-test KEPT"                           "rc=0 n=1" "$(run gates scripts/g065-t3-value-level-both-halves.sh+--self-test)"
echo "RESULT PASS=$P FAIL=$F (headgate $(sha256sum "$HG" | cut -c1-16), list $(sha256sum "$LIST" | cut -c1-16))"
[ $F = 0 ]
