#!/bin/bash
# union-defer-gate.sh <PR> <head40> --tree <tree40> | --base <base40>
# L9 9 Dec (observer ruling P=A, delegated, via XO ~00:26Z; generalises route B / union-cwt-check.sh). The merge-time name check,
# used by BOTH branches' merge steps (rr/automerge.sh main, rr/automerge-l9.sh and rr/merge-int-l9.sh integration).
# The receipt gated-ok/<head40> lists the checks the signer deferred to the union, one "DEFERRED-TO-UNION: <check>" line each.
#   no such line            -> DEFER-NONE (exit 0; nothing deferred, the caller's other bars decide)
#   every deferred check has "== rc=0 T:<check>" in THIS PR's own union of the merged tree (union-status PASS, single, not
#   FOREIGN, not a batch credit, finished log readable) -> DEFER-OK (exit 0)
#   anything else (no union, PENDING/HOLD/FAIL/FOREIGN/PASS-BATCH, a step missing or red, log unreadable, receipt unreadable)
#                           -> DEFER-REFUSE <why> (exit 1). Never a pass on anything it could not read.
# --base: the merged tree is computed here (git merge-tree --write-tree <base> <head>) in a PRIVATE object dir with the clone
# as an alternate (the clone is never written). Seams: UDG_OK_DIR, UNION_DIR, UNION_STATUS, UNION_POLL, UDG_G, UDG_OBJ.
set -u
P=${1:?PR}; H=${2:?head40}; MODE=${3:-}; X=${4:-}
OK=${UDG_OK_DIR:-/var/tmp/example-lane/gated-ok}; U=${UNION_DIR:-/var/tmp/lane-nine/union}
US=${UNION_STATUS:-/var/tmp/lane-nine/union-status.sh}; POLL=${UNION_POLL:-/var/tmp/example-lane/rr/poll-detached.sh}
G=${UDG_G:-/home/reviewer/src/sample_project}; OBJ=${UDG_OBJ:-/var/tmp/lane-nine/simobj}
[[ "$H" =~ ^[0-9a-f]{40}$ ]] || { echo "DEFER-REFUSE head is not 40-hex: ${H:0:50}"; exit 1; }
[ -r "$OK/$H" ] || { echo "DEFER-REFUSE receipt gated-ok/${H:0:12} unreadable"; exit 1; }
d=$(grep -oE '^ *DEFERRED-TO-UNION: [A-Za-z0-9_.-]+' "$OK/$H"); grc=$?
[ $grc -le 1 ] || { echo "DEFER-REFUSE receipt gated-ok/${H:0:12} could not be read (grep rc=$grc)"; exit 1; }
checks=$(sed -E 's/^ *DEFERRED-TO-UNION: //' <<< "$d" | sed '/^$/d' | sort -u | tr '\n' ' ')
[ -n "${checks// }" ] || { echo "DEFER-NONE #$P ${H:0:12}"; exit 0; }
# L9 9 Dec (the Captain's order via XO: drop the three per change): while $U/THREE-OFF exists no union runs them, so a receipt
# signed before the switch is not held for them. Only the three are ever deferred (P=A), so this clears exactly those.
[ -e "$U/THREE-OFF" ] && { echo "DEFER-OK #$P ${H:0:12} three-off: [${checks% }] not required ($U/THREE-OFF)"; exit 0; }
case "$MODE" in
  --tree) T=$X;;
  --base) [[ "$X" =~ ^[0-9a-f]{40}$ ]] || { echo "DEFER-REFUSE --base is not 40-hex"; exit 1; }
    mkdir -p "$OBJ" 2>/dev/null
    o=$(GIT_OPTIONAL_LOCKS=0 GIT_OBJECT_DIRECTORY=$OBJ GIT_ALTERNATE_OBJECT_DIRECTORIES=$G/.git/objects git -C "$G" merge-tree --write-tree "$X" "$H" 2>/dev/null); mrc=$?
    T=${o%%$'\n'*}; [ $mrc = 0 ] || { echo "DEFER-REFUSE merge-tree $X $H rc=$mrc (conflict or unreadable)"; exit 1; };;
  *) echo "DEFER-REFUSE usage: <PR> <head40> --tree <tree40> | --base <base40>"; exit 1;;
esac
[[ "$T" =~ ^[0-9a-f]{40}$ ]] || { echo "DEFER-REFUSE merged tree is not 40-hex: ${T:0:50}"; exit 1; }
st=$(UNION_DIR=$U UNION_FOR=$P bash "$US" "$T" 2>/dev/null </dev/null | head -n 1)
# Switch-over and disagreement (observer 00:46Z): the gate clears a status at most ONCE per tree, marking it in $U/$T.defer-cleared.
# A second time is a visible refusal, never a clear-and-re-launch loop: the signer deferred the three on merge-base..head, but the
# planner on the landing tree (A..M) planned none, or ran without them (e.g. the same code already landed on the base).
MK="$U/$T.defer-cleared"
once() { if [ -e "$MK" ]; then echo "DEFER-REFUSE #$P DISAGREE: the signer deferred [${checks% }] but the union of ${T:0:8} $1 again after one re-launch ($(head -c 80 "$MK")): the signer reads merge-base..head and defers, the planner reads the landing tree (A..M) and plans none of them; owner and XO look (no further clear)"; exit 1; fi
  echo "$(date -u +%FT%TZ) #$P cleared: $1" > "$MK"; rm -f "$U/$T"; echo "DEFER-REFUSE #$P deferred [${checks% }] but the union of ${T:0:8} $1 (planned before P=A or without them): status cleared, re-launch"; exit 1; }
case "$st" in
  "PASS nothing-to-compile"*) once "is PASS nothing-to-compile";;
  "FOREIGN "*": PASS nothing-to-compile"*) once "is PASS nothing-to-compile (written for another PR, or before for= was recorded)";;
  PASS-BATCH*) echo "DEFER-REFUSE #$P deferred [${checks% }] but the union of ${T:0:8} is a batch credit: it needs its own single union"; exit 1;;
  PASS\ *) tag=$(awk '{print $2}' <<< "$st");;
  *) echo "DEFER-REFUSE #$P deferred [${checks% }]: union of ${T:0:8} is not PASS (${st:0:80})"; exit 1;;
esac
o=$(bash "$POLL" "$tag" 6000 2>/dev/null </dev/null)
grep -q '^DETACHED-END' <<< "$o" || { echo "DEFER-REFUSE #$P cannot read the finished union log of $tag"; exit 1; }
miss=; for c in $checks; do grep -qE "^== rc=0 T:$c( |\$)" <<< "$o" && continue
  s=$(grep -m1 -E "^== rc=[0-9]+ T:$c( |\$)" <<< "$o"); miss="$miss $c(${s:+red: $s}${s:-no step})"; done
# Switch-over (a union that PASSED before P=A was installed, planned without the three): union-status grades PASS only when
# every PLANNED step printed, so a deferred check with NO step in a PASS log was never planned for this tree and can never
# appear in it. Clear the status (as union-status does for an incomplete row) so the chain / runner re-launches this tree under
# the current planner, which plans the three. A RED step is never cleared (that refusal stands).
if [ -n "$miss" ] && ! grep -q 'red: ' <<< "$miss"; then once "ran $tag without:$miss"; fi
[ -z "$miss" ] || { echo "DEFER-REFUSE #$P union $tag:$miss"; exit 1; }
echo "DEFER-OK #$P union $tag ${T:0:8}: == rc=0 for [${checks% }]"; exit 0
