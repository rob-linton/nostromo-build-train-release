#!/bin/bash
# test-qedit.sh: fixtures for the queue-writer lock (XO 2 Dec 07:52/07:56). Temp files only; no live queue touched.
set -u; D=/var/tmp/lane-nine; QE=${QE:-$D/qedit.py}; PR=${PR:-$D/prune-int-queue.sh}; T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
pass=0; fail=0; ok() { pass=$((pass+1)); echo "PASS $1"; }; no() { fail=$((fail+1)); echo "FAIL $1"; }
h() { printf '%040d' "$1"; }
mk() { : > "$1"; for i in $(seq 1 19); do echo "$((15000+i)) $(h $i) integration/ExampleOrg-agents" >> "$1"; done; }
once() { [ "$(sort "$1" | uniq -d | wc -l)" = 0 ]; }
# 1. move a line to the head: same set of lines, each exactly once, moved line first
Q=$T/q1; mk $Q; sort $Q > $T/before; python3 $QE $Q front 15019 >/dev/null
[ "$(head -c5 $Q)" = 15019 ] && [ "$(sort $Q)" = "$(cat $T/before)" ] && once $Q && ok "front: same lines each once, moved line first" || no "front"
python3 $QE $Q after 15005 15019 >/dev/null; [ "$(sed -n 2p $Q | cut -c1-5)" = 15005 ] && [ "$(sort $Q)" = "$(cat $T/before)" ] && ok "after: same set" || no "after"
# 2. a reorder whose result loses a line (the 07:48 shape) is REFUSED and the file is left as it was
cp $Q $T/keep; QEDIT_MUTANT=replace-with-neighbour python3 $QE $Q front 15001 > $T/o; rc=$?
[ $rc = 3 ] && grep -q QEDIT-REFUSED $T/o && cmp -s $Q $T/keep && ok "lost-line reorder refused (rc 3), file unchanged" || no "mutant reorder not refused rc=$rc"
# 3. dedup removes a doubled line only; drop removes exactly one named line
Q=$T/q3; mk $Q; sed -n 15p $Q >> $Q; python3 $QE $Q dedup >/dev/null; [ $(wc -l < $Q) = 19 ] && once $Q && ok "dedup" || no "dedup"
python3 $QE $Q drop 15007 $(h 7) >/dev/null; [ $(wc -l < $Q) = 18 ] && ! grep -q "^15007 " $Q && ok "drop exact line" || no "drop"
python3 $QE $Q drop 15008 $(h 99) >/dev/null; [ $(wc -l < $Q) = 18 ] && ok "drop with a different head removes nothing" || no "drop wrong head"
python3 $QE $Q append "15030 $(h 30) integration/ExampleOrg-agents" >/dev/null; python3 $QE $Q append "15030 $(h 30) integration/ExampleOrg-agents" >/dev/null
[ $(grep -c '^15030 ' $Q) = 1 ] && ok "append is idempotent" || no "append"
# 4. two concurrent writers (plus a reorderer): every entry survives, each once
Q=$T/q4; : > $Q
( for i in $(seq 100 139); do python3 $QE $Q append "$i $(h $i) integration/ExampleOrg-agents" >/dev/null; done ) &
( for i in $(seq 200 239); do python3 $QE $Q append "$i $(h $i) integration/ExampleOrg-agents" >/dev/null; done ) &
( for i in $(seq 1 30); do python3 $QE $Q front $((100 + i)) >/dev/null; python3 $QE $Q front $((200 + i)) >/dev/null; done ) &
wait; [ $(wc -l < $Q) = 80 ] && once $Q && ok "2 concurrent writers + a reorderer: 80/80 entries, each once" || no "concurrent: $(wc -l < $Q) lines"
# 5. the 07:48 race: the timer's pruner reads the queue slowly while a line moves to the head. New pruner: nothing lost.
mkdir -p $T/bin; printf '#!/bin/bash\nsleep 0.2; awk -v p="$3" '"'"'$1 == p {print "OPEN " $2}'"'"' %s/live\n' "$T" > $T/bin/gh; chmod +x $T/bin/gh
race() {   # $1 = pruner script; prints the lines that went missing or doubled
  Q=$T/q5; mk $Q; cp $Q $T/live; sort $Q > $T/b5
  ( PATH=$T/bin:$PATH PRUNE_Q=$Q PRUNE_GH=$T/bin/gh bash $1 >/dev/null 2>&1 ) & sleep 1.5
  "$2" $Q; wait; diff <(sort $Q) $T/b5 | grep -c '^[<>]'; }
newmove() { python3 $QE $1 front 15019 >/dev/null; }
oldmove() { { grep '^15019 ' $1; grep -v '^15019 ' $1; } > $1.t; cat $1.t > $1; }   # the 07:48 hand edit (in place)
n=$(race $PR newmove); [ "$n" = 0 ] && ok "pruner during a reorder (new pruner, helper reorder): no line lost or doubled" || no "new pruner race: $n diffs"
n=$(race $PR oldmove); [ "$n" = 0 ] && ok "new pruner during an in-place hand edit: no line lost or doubled" || no "new pruner vs in-place edit: $n diffs"
if [ -n "${OLD_PR:-}" ]; then sed "s#^Q=.*; : > \$Q.new#Q=\$PRUNE_Q; : > \$Q.new#" $OLD_PR > $T/oldpr.sh
  n=$(race $T/oldpr.sh oldmove); [ "$n" != 0 ] && ok "OLD pruner + in-place edit reproduces the loss ($n diff lines)" || no "old pruner did not reproduce"; fi
# 6. nothing else writes the queue directly any more
for f in $D/autosign-l9.py.new $D/automerge-loop-l9.sh.new; do [ -f $f ] || continue
  if grep -nE "open\(q, 'a'\)|> *\\\$Q\.new|mv \\\$Q\.new" $f >/dev/null; then no "direct queue write left in $f"; else ok "no direct queue write in ${f##*/}"; fi; done
echo "test-qedit: $pass passed, $fail failed"; [ $fail = 0 ]
