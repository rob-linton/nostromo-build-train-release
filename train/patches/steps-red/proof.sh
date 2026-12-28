#!/usr/bin/env bash
# usage: proof.sh <old detached-rr.py> <new detached-rr.py>
# Runs the real closing part of a detached row, old and new, on made-up rows, in a folder of its own. Nothing is launched.
set -uo pipefail
OLD=${1:?old}; NEW=${2:?new}; W=$(mktemp -d); bad=0
say(){ [ "$1" = 0 ] && echo "ok   $2" || { echo "BAD  $2"; bad=1; }; }
cat > "$W/tail.py" <<'P'
import re, sys
s = open(sys.argv[1]).read(); tag = sys.argv[2]
m = re.search(r"^def steps_red\(tag\):\n(?:    .*\n|\n)+", s, re.M)
ns = {}
if m: exec(m[0], ns)
i = s.index("""' <&3; rc=$?; kill $sp""")
e = s.index("\n", i); expr = s[i:e].rstrip(); assert expr.endswith(")"); expr = expr[:-1]
ns["tag"] = tag; sys.stdout.write(eval(expr, ns))
P
row(){ # name, code of the row; the row's own output on stdin
  local n=$1 rc=$2 v f; cat > "$W/$n.body"
  for v in OLD NEW; do mkdir -p "$W/$v/review_lane/detached"; f="$W/$v/review_lane/detached/$n.log"
    { printf 'exec 3< <(sleep 60); sp=$!; env R=1 bash -c "cat %s; exit %s"' "$W/$n.body" "$rc"; python3 -I "$W/tail.py" "${!v}" "$n"; } > "$W/$v.sh"
    HOME="$W/$v" bash "$W/$v.sh" > "$f" 2>&1; done
  O="$W/OLD/review_lane/detached/$n.log"; N="$W/NEW/review_lane/detached/$n.log"; }
same(){ # everything but the new line is byte for byte the same (the time of the closing line apart)
  cmp -s <(sed 's/ utc=2.*//' "$O") <(grep -av '^STEPS-RED=' "$N" | sed 's/ utc=2.*//'); }
last(){ tail -n 1 "$N" | grep -q "^DETACHED-END rc=$1 "; }
sig(){ tail -n 3 "$1" | grep -o 'DETACHED-END rc=[0-9]*' | tail -n 1; }   # how the signer reads it
one(){ [ "$(grep -a '^STEPS-RED=' "$N")" = "$1" ]; }
chk(){ same; say $? "$n: nothing else changed"; last "$2"; say $? "$n: the closing line is last, code $2"; [ "$(sig "$O")" = "$(sig "$N")" ]; say $? "$n: the signer reads the same code"; one "$1"; say $? "$n: \"$1\""; }
n=one-red; row $n 0 <<< $'== rc=101 T:clippy-workspace\nREMOTE-RUN END rc=0 secs=5'; chk 'STEPS-RED=1 of 1: clippy-workspace (code 101)' 0
n=red-among-green; row $n 0 <<< $'== rc=0 T:a\n== rc=1 T:b\n== rc=0 T:c\n== rc=100 T:d\nREMOTE-RUN END rc=0 secs=5'; chk 'STEPS-RED=2 of 4: b (code 1), d (code 100)' 0
n=all-green; row $n 0 <<< $'== rc=0 T:a\n== rc=0 T:b\nREMOTE-RUN END rc=0 secs=5'; chk 'STEPS-RED=0 of 2' 0
n=no-steps; row $n 0 <<< $'hello\nREMOTE-RUN END rc=0 secs=5'; chk '' 0
n=row-itself-red; row $n 7 <<< $'== rc=0 T:a\nREMOTE-RUN END rc=7 secs=5'; chk 'STEPS-RED=0 of 1' 7
n=text-that-looks-like-a-step; row $n 0 <<< $'  == rc=9 T:x\n== rc=$r T:y\n== rc=0 T:a\nREMOTE-RUN END rc=0 secs=5'; chk 'STEPS-RED=0 of 1' 0
n=fifteen-red; row $n 0 < <(for i in $(seq 15); do echo "== rc=1 T:s$i"; done); chk 'STEPS-RED=15 of 15: s1 (code 1), s2 (code 1), s3 (code 1), s4 (code 1), s5 (code 1), s6 (code 1), s7 (code 1), s8 (code 1), s9 (code 1), s10 (code 1), s11 (code 1), s12 (code 1), and 3 more' 0
grep -aq '^STEPS-RED=.*rc=' "$W"/NEW/review_lane/detached/*.log; [ $? = 1 ]; say $? 'the new line never holds "rc="'
grep -aq '^STEPS-RED=' "$W"/OLD/review_lane/detached/*.log; [ $? = 1 ]; say $? "the old script prints no such line (red side)"
[ "$bad" = 0 ] && echo "PROOF PASS" || { echo "PROOF FAIL ($W)"; exit 1; }
