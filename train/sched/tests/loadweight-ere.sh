#!/bin/bash
# loadweight-ere.sh [bash picker file]: does the engine read rr/PICK-LOAD-WEIGHT's pattern exactly as the bash picker does,
# POSIX classes and alternation included? (observer, 6 Dec: lane 6 proposed "10 gs13lab|#(15926|15906)[[:space:]]".)
# Both pickers answer the same calls on one stub fixture (no ssh); stdout, exit code and every stderr line must be equal,
# and the heavy-pick line must appear exactly for the hints the pattern names. Temp dir only. Exit 0 = PASS.
set -u; HERE=$(cd "$(dirname "$0")" && pwd); REF=${1:-/var/tmp/example-lane/rr/slotpick.sh}; . "$HERE/fixture.sh"; T=$(mktemp -d); trap 'rm -rf "$T"' EXIT; bad=0
PAT='10 gs13lab|#(15926|15906)[[:space:]]'
for side in bash v3; do D=$T/$side; mkfix "$D"; for x in b c; do mk "$D" worker_a $x none; done; for x in 9 4; do mk "$D" worker_b $x none; done
  hl "$D" worker_a 70.0; hl "$D" worker_b 50.0; printf '%s\n' "$PAT" > "$D/PICK-LOAD-WEIGHT"
  [ $side = bash ] && cp "$REF" "$D/slotpick.sh" || cp "$HERE/../slotpick.sh" "$D/slotpick.sh"; done
ask() { local side=$1 hint=$2 D=$T/$1; usefix "$D"; : > "$D/ledger"
  out=$(SLOTPICK_HOST_GAP_S=0 SLOTPICK_PICK_CHARGE=0 SLOTPICK_HEAVY_SLOTS=" " SLOTPICK_HEAVY_OK=" " SCHED_V3_DECISION_LOG=off SLOTPICK_TAGHINT="$hint" bash "$D/slotpick.sh" b c 9 4 2> "$D/err"); echo "rc=$? out=$out"; sed -E 's/[0-9]{10}/T/g' "$D/err"; }
chk() { local hint=$1 want=$2 a b; a=$(ask bash "$hint"); b=$(ask v3 "$hint"); local lw=no; grep -q 'LOAD-WEIGHT: heavy pick' <<< "$a" && lw=yes
  if [ "$a" = "$b" ] && [ "$lw" = "$want" ]; then echo "PASS hint '$hint': both pickers answer the same; heavy-pick line: $lw"
  else echo "FAIL hint '$hint' (heavy-pick line in bash: $lw, want $want; equal: $([ "$a" = "$b" ] && echo yes || echo NO))"; diff <(echo "$a") <(echo "$b") | head -6; bad=1; fi; }
chk 'l1gs13lab15900 #85900' yes          # the old pattern's word
chk 'l1g91x15926 #85926' yes             # "#85926" followed by the space the picker pads the hint with
chk 'cover #85906 x' yes
chk 'l1g91x159260 #159260' no            # "#85926" followed by a digit: the POSIX class must not match
chk 'l1g91x15927 #85927' no
chk 'x 15926' no                         # no "#"
[ $bad = 0 ] && echo "LOADWEIGHT-ERE: PASS (pattern: $PAT)" || echo "LOADWEIGHT-ERE: FAIL"; exit $bad
