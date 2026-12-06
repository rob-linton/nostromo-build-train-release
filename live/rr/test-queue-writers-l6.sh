#!/bin/bash
# test-queue-writers-l6.sh: XO 2 Dec H1 (L9 review; #85170 vanished to an unlocked rewrite). The main loop's post-merge drop
# is taken VERBATIM from automerge-loop2.sh (LOOP overrides) and run on a temp queue while another writer HOLDS the queue lock
# and then appends (the signer's qedit append). Both changes must survive: the merged line gone, the appended line kept.
set -u; LOOP=${LOOP:-/var/tmp/example-lane/rr/automerge-loop2.sh}; T=$(mktemp -d); trap 'rm -rf "$T"' EXIT; bad=0
cmd=$(grep -oE '\*" AUTOMERGED #"\*\) .*; echo "\$o" >> \$M' "$LOOP" | head -n 1 | sed -E 's/^\*" AUTOMERGED #"\*\) //; s/; echo "\$o" >> \$M$//')
[ -n "$cmd" ] || { echo "FAIL drop command not found in $LOOP"; echo TEST-QUEUE-WRITERS-L6 FAIL; exit 1; }
echo "drop command under test: $cmd"
A=$(printf 'a%.0s' {1..40}); B=$(printf 'b%.0s' {1..40}); N=$(printf 'c%.0s' {1..40})
Q=$T/automerge-queue.txt; printf '1 %s main\n2 %s main\n' "$A" "$B" > $Q
# writer W behaves as qedit does: take the lock, READ, work for 1.5 s, write temp + rename, unlock (the signer's append)
python3 - "$Q" "3 $N main" <<'PY' &
import fcntl, os, sys, time
q, line = sys.argv[1:]
with open(q + '.lock', 'a') as lk:
    fcntl.flock(lk, fcntl.LOCK_EX); cur = open(q).read(); time.sleep(1.5)
    open(q + '.w', 'w').write(cur + line + '\n'); os.replace(q + '.w', q)
PY
sleep 0.5
# the loop's drop, as it runs in the loop (p, h, Q set as there)
( p=1; h=$A; eval "$cmd" ) 2>/dev/null
wait
got=$(cat $Q)
if ! grep -q "^1 $A " $Q && grep -q "^2 $B main$" $Q && grep -q "^3 $N main$" $Q; then echo "PASS concurrent: merged line dropped, the other kept, the signer's append kept"; else echo "FAIL concurrent: queue is [$(echo "$got" | tr '\n' '|')]"; bad=1; fi
[ $bad = 0 ] && echo TEST-QUEUE-WRITERS-L6 PASS || echo TEST-QUEUE-WRITERS-L6 FAIL; exit $bad
