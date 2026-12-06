#!/bin/bash
# test-union-prune-started.sh: XO 2 Dec 08:01 (1). A stale union row that waited and then STARTED (the cancel tool refuses
# "already started") is stopped with ec2-stop-started.sh; a waiting one is still cancelled; a queued tree is kept.
set -u; P=${P:-/var/tmp/lane-nine/union-prune.sh}; T=$(mktemp -d); trap 'rm -rf "$T"' EXIT; pass=0; fail=0
ok() { pass=$((pass+1)); echo "PASS $1"; }; no() { fail=$((fail+1)); echo "FAIL $1"; }
git init -q --bare $T/origin.git; git init -q $T/g; cd $T/g; git config user.email t@t; git config user.name t
echo a > a; git add a; git commit -qm a; git remote add origin $T/origin.git; git push -q origin HEAD:main HEAD:integration/ExampleOrg-agents
mkdir -p $T/rr $T/u; : > $T/rr/automerge-queue.txt; : > $T/rr/automerge-queue-int.txt
echo 'echo "${1:0:0}"' > $T/rr/poll-detached.sh   # nothing started, not ended (looks waiting)
printf 'case "$1" in *started*) echo "REFUSE: $1 already started";; *) echo "CANCELLED $1";; esac\n' > $T/rr/ec2-cancel-queued.sh
printf 'echo "STOPPED $1 ($2)" >> %s/stopped; echo "STOPPED pgid=1"\n' $T > $T/rr/ec2-stop-started.sh
A=$(printf 'a%.0s' $(seq 40)); B=$(printf 'b%.0s' $(seq 40))
echo "PENDING l9unionstarted-x $A" > $T/u/$A; echo "PENDING l9unionwaiting-y $B" > $T/u/$B
o=$(cd $T/g && UNION_G=$T/g UNION_DIR=$T/u UNION_RR=$T/rr bash $P 2>&1)
grep -q 'l9unionstarted-x' $T/stopped 2>/dev/null && grep -q '^CANCELLED' $T/u/$A && ok "started-after-wait row: cancel refused -> stopped, status CANCELLED" || no "started row not stopped: $o"
grep -q '^CANCELLED' $T/u/$B && ! grep -q l9unionwaiting-y $T/stopped 2>/dev/null && ok "waiting row cancelled, not stopped" || no "waiting row: $o"
grep -q "CANCEL $A l9unionstarted-x stopped" $T/u/prune.log && ok "log names it stopped" || no "log: $(cat $T/u/prune.log)"
# XO 08:01 (2): a chain member keeps only its chained tree; its per-change row is cancelled; a non-member keeps its own
cd $T/g; git checkout -qb f1; echo b > b; git add b; git commit -qm b; H1=$(git rev-parse HEAD); git checkout -qb f2 main 2>/dev/null || git checkout -q -b f2 HEAD~1
echo c > c; git add c; git commit -qm c; H2=$(git rev-parse HEAD); git push -q origin f1 f2
R1=$(git merge-tree --write-tree origin/integration/ExampleOrg-agents $H1 | head -n 1); R2=$(git merge-tree --write-tree origin/integration/ExampleOrg-agents $H2 | head -n 1)
C1=$(printf 'c%.0s' $(seq 40)); printf '901 %s integration/ExampleOrg-agents\n902 %s integration/ExampleOrg-agents\n' $H1 $H2 > $T/rr/automerge-queue-int.txt
echo "901 $H1 $C1 simsha" > $T/u/chain-integration.txt
echo "PENDING l9union901-a-q $R1" > $T/u/$R1; echo "PENDING l9unionc901-b-r $C1" > $T/u/$C1; echo "PENDING l9union902-c-s $R2" > $T/u/$R2
o=$(cd $T/g && UNION_G=$T/g UNION_DIR=$T/u UNION_RR=$T/rr bash $P 2>&1)
grep -q '^CANCELLED' $T/u/$R1 && ok "chain member: per-change row cancelled" || no "per-change row of a chain member kept: $o"
grep -q '^PENDING' $T/u/$C1 && ok "chain member: chained row kept" || no "chained row cancelled"
grep -q '^PENDING' $T/u/$R2 && ok "non-member: its own row kept" || no "non-member row cancelled"
# XO 08:25 (3a): a CANCELLED row that started anyway (lost the race) is stopped on the next pass; an ended one is left alone
E=$(printf 'e%.0s' $(seq 40)); F=$(printf 'f%.0s' $(seq 40)); echo "CANCELLED l9unionraced-s x" > $T/u/$E; echo "CANCELLED l9unionended-t x" > $T/u/$F
printf 'case "$1" in *raced*) printf "REMOTE-RUN START\\nNOT-RUN cancelled-while-queued utc=x reason=y\\n";; *ended*) printf "REMOTE-RUN START\\nDETACHED-END rc=0\\n";; esac\n' > $T/rr/poll-detached.sh
: > $T/stopped; o=$(cd $T/g && UNION_G=$T/g UNION_DIR=$T/u UNION_RR=$T/rr bash $P 2>&1)
grep -q l9unionraced-s $T/stopped && ok "cancelled-but-started row stopped" || no "raced row not stopped: $o"
! grep -q l9unionended-t $T/stopped && ok "cancelled row that ended is left alone" || no "ended row stopped"
# a refused stop is logged STOP-FAILED, not counted
G=$(printf '9%.0s' $(seq 40)); echo "CANCELLED l9unionrefused-u x" > $T/u/$G
printf 'case "$1" in *raced*|*refused*) printf "REMOTE-RUN START\\nNOT-RUN cancelled-while-queued\\n";; esac\n' > $T/rr/poll-detached.sh
printf 'echo "REFUSE already ended"\n' > $T/rr/ec2-stop-started.sh
o=$(cd $T/g && UNION_G=$T/g UNION_DIR=$T/u UNION_RR=$T/rr bash $P 2>&1); grep -q 'STOP-FAILED .* l9unionrefused-u' $T/u/prune.log && ok "refused stop logged STOP-FAILED" || no "refused stop: $o"
echo "test-union-prune-started: $pass passed, $fail failed"; [ $fail = 0 ]
