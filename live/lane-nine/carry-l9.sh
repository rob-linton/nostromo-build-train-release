#!/bin/bash
# carry-l9.sh <PR>...: XO CARRY rule. For each PR, find earlier heads that have job logs (rr/*<PR>*-<h8>-*.launch.out), and print
# those whose CODE patch-id (git diff merge-base..head -- backend chat frontend packages scripts deploy) equals the current head's,
# with autosign-l9.py's read-only verdict at that old head. A SIGN there carries to the current head (hand-sign citing it).
G=/home/reviewer/src/sample_project; RR=/var/tmp/example-lane/rr
git -C $G fetch -q origin integration/ExampleOrg-agents main
cid() { local mb; mb=$(git -C $G merge-base "$2" "$1") || return; git -C $G diff "$mb" "$1" -- backend chat frontend packages scripts deploy | git patch-id --stable | cut -c1-12; }
for P in "$@"; do
  j=$(gh pr view $P -R ExampleOrg/sample_project --json headRefOid,baseRefName -q '.headRefOid+" "+.baseRefName'); H=${j%% *}; B=${j#* }
  git -C $G fetch -q origin "+pull/$P/head:refs/l9/pr$P" "+refs/heads/$B:refs/l9/base-$P"
  cur=$(cid $H refs/l9/base-$P); echo "#$P cur ${H:0:8} code-pid $cur"
  for h8 in $(ls $RR | grep -E "^[a-z0-9]*${P}[a-z0-9]*-[0-9a-f]{8}-[a-z0-9]{1,2}\.launch\.out$" | grep -oE -- "-[0-9a-f]{8}-" | tr -d - | sort -u); do
    [ "$h8" = "${H:0:8}" ] && continue
    o=$(git -C $G rev-parse -q --verify "$h8^{commit}" 2>/dev/null) || { git -C $G fetch -q origin "+refs/pull/$P/head" 2>/dev/null; o=$(git -C $G rev-parse -q --verify "$h8^{commit}" 2>/dev/null); } || { echo "   old $h8 not fetchable"; continue; }
    p=$(cid $o refs/l9/base-$P); [ "$p" = "$cur" ] || { echo "   old $h8 code-pid $p (differs)"; continue; }
    v=$(python3 /var/tmp/lane-nine/autosign-l9.py $P:$o 2>&1 | head -n 4 | tr '\n' ' ' | cut -c1-200); echo "   old $h8 SAME code-pid -> $v"
  done
done
