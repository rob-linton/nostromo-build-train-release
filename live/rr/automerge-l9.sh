#!/bin/bash
# L9 copy (handover 2 Dec 13:36Z): G -> L9 clone, own sim/merge-int copies and log. Source: automerge.sh
# L6 1 Dec (XO S8.9 lever 4, Captain order): auto-merge ONE PR on full green, using the SAME steps as a hand merge.
# usage: automerge.sh <PR> <head40> <main|integration/ExampleOrg-agents>
# Refuses (exit 1, one REFUSE line) unless ALL hold, in this order:
#  1. no hold file: rr/HOLD-ALL, or rr/HOLD-INTEGRATION for integration (a lab-cut pin, an XO hold)
#  2. PR OPEN, not draft, base == target (a stacked PR never auto-merges), head unmoved, no hold/train-hold label
#  3. chain order: no OPEN PR listed before it in rr/chain-order.txt ("A B" = A must merge first)
#  4. my grading receipt gated-ok/<head> exists (rows + gated + arm graded by me; inherited reds named there)
#  5. vecrow/<PR> present -> that slot-l tag carries the head and its every step is rc 0 (XO vec-skip condition)
#  6. CI GREEN (ci-grade.py, latest non-cancelled run per check)
#  7. premerge-sim.sh: merge-tree rc 0, check-anchors FAILED 0 and regen 0 pages on the merge result
# Then merges with merge-pinned.sh (main) or merge-int.sh (integration), pinned to the head and the base sha read
# in step 7, and reads back the merged tree == the sim tree. Prints AUTOMERGED <PR> <head8> -> <sha> or REFUSE/STOP.
set -uo pipefail
P=${1:?pr} H=${2:?head} T=${3:?target}; RR=/var/tmp/example-lane/rr; G=/home/reviewer/src/sample_project; cd $G
LOG=$RR/automerge-l9.log; say(){ echo "$(date -u +%Y-%m-%dT%H:%M:%SZ) $*" | tee -a $LOG; }
[ ${#H} = 40 ] || { say "REFUSE #$P need full head"; exit 1; }
case $T in main|integration/ExampleOrg-agents) ;; *) say "REFUSE #$P bad target $T"; exit 1;; esac
# L6 12 Dec (Captain: cuts apply to both branches; UNION-SKIP int): integration merges no longer wait for a merged-tree compile (union)
# check, as main (automerge.sh USKIP, Captain via optimiser ~08:1xZ). USKIP=1 (target integration only) drops, for this pass:
# union-post-poll.sh (no tip grade, so no union red writes HOLD-INTEGRATION) and the new-tip union launch after a merge (one
# "UNION-SKIPPED (Captain 12 Dec) new-tip check" line per pass), the SYNC-FIRST chain-conflict hold, turn_int, the union-status
# wait, the per-change and chain-row union launch/wait, and the DEFERRED-TO-UNION (P=A) defer gate. Every merge that would have
# needed the union logs "UNION-SKIPPED (Captain 12 Dec)" with its PR and head8. Kept: hold files (an existing HOLD-INTEGRATION
# still refuses), PR state, chain-order.txt, receipt, vec row, CI (CI-OFF as now), signer --recheck, premerge-sim (merge-tree
# rc 0, anchors, regen), the migration-order guard, stack carry, held-dropped and the pinned merge. Revert: touch
# rr/UNION-SKIP-INT-OFF (path from env UNION_SKIP_INT_OFF_FILE for tests), separate from main's UNION-SKIP-OFF so each branch
# reverts on its own: with that file present this script behaves as the live 0449e118 did.
USKIP=0; [ "$T" != main ] && [ ! -e "${UNION_SKIP_INT_OFF_FILE:-$RR/UNION-SKIP-INT-OFF}" ] && USKIP=1
ntskip() { [ -n "${NTS:-}" ] || { NTS=1; say "UNION-SKIPPED (Captain 12 Dec) new-tip check #$P ${H:0:8}: $1"; }; }
# XO merge-bar order (4): grade the post-merge tip checks first; a red one writes HOLD-INTEGRATION, refused just below.
[ $USKIP = 1 ] && ntskip "union-post-poll not run (no tip grade; a union red writes no HOLD)"   # L6 12 Dec (Captain: cuts apply to both branches; UNION-SKIP int)
[ $USKIP = 0 ] && [ "$T" != main ] && bash /var/tmp/lane-nine/union-post-poll.sh 2>&1 | while read -r l; do say "$l"; done
[ -e $RR/HOLD-ALL ] && { say "REFUSE #$P HOLD-ALL: $(head -c 120 $RR/HOLD-ALL)"; exit 1; }
[ "$T" = main ] && [ -e $RR/HOLD-MAIN ] && { say "REFUSE #$P HOLD-MAIN: $(head -c 120 $RR/HOLD-MAIN)"; exit 1; }
# L9 6 Dec (XO GO; observer 15:45 AEDT integration hold for the #85810 sync): a line "EXEMPT <PR>" in the hold file lets THAT PR
# through this hold only (exact line; every later bar still applies). Any other PR, or an unreadable hold file, is refused as before.
if [ "$T" != main ] && [ -e $RR/HOLD-INTEGRATION ]; then
  grep -qxF "EXEMPT $P" $RR/HOLD-INTEGRATION 2>/dev/null || { say "REFUSE #$P HOLD-INTEGRATION: $(head -c 120 $RR/HOLD-INTEGRATION)"; exit 1; }
  say "HOLD-INTEGRATION present; #$P is EXEMPT (line \"EXEMPT $P\" in the hold file): goes on to the other bars"; fi
# L6 15 Dec STAGED (XO; Captain 14 Dec 23:33 "merges to the chat branch pause about 25 minutes while it lands"): while the
# daily-sync burst session is OPEN (rr/slotpick-burst-state "session <pr> <until> ...", written by slotpick.sh v3 only after its
# gh check showed the sync PR), its until is ahead and the switch rr/CRIT-WINDOW-BURST is still present, every OTHER PR to a
# non-main target is refused (SYNC-PAUSE). The sync PR itself, main, and every case without an open session are unchanged.
# Bounded: slotpick opens a session only with until <= open + 1920 s, once a day. Undo early: rm rr/CRIT-WINDOW-BURST.
if [ "$T" != main ] && [ -e "${SYNC_PAUSE_SWITCH:-$RR/CRIT-WINDOW-BURST}" ] && [ -r "${SYNC_PAUSE_STATE:-$RR/slotpick-burst-state}" ]; then
  read -r _sh _sp _su _ < "${SYNC_PAUSE_STATE:-$RR/slotpick-burst-state}" 2>/dev/null
  if [ "${_sh:-}" = session ] && [[ "${_sp:-}" =~ ^[0-9]+$ ]] && [[ "${_su:-}" =~ ^[0-9]{10}$ ]] && [ "$_su" -gt "$(date +%s)" ] && [ "$_sp" != "$P" ]; then
    # v3.1 (XO 15 Dec 00:5xZ, L9 NOTE-2: the pause is "while it lands"): one gh read of the sync PR; MERGED or CLOSED lifts the
    # pause for this PR (logged); any other answer, or a failed read, keeps the pause (bounded by until).
    _ss=$(timeout 20 ${SYNC_PAUSE_GH:-gh} pr view "$_sp" --json state -q .state 2>/dev/null)
    case "$_ss" in MERGED|CLOSED) say "SYNC-PAUSE LIFTED for #$P: the daily sync #$_sp is $_ss (until $(date -u -d "@$_su" +%H:%M:%SZ) not reached)";;
      *) say "REFUSE #$P SYNC-PAUSE: the daily sync #$_sp is landing (${_ss:-state unread}); int merges pause until $(date -u -d "@$_su" +%H:%M:%SZ)"; exit 1;; esac; fi; fi
j=$(gh pr view $P --json state,isDraft,baseRefName,headRefOid,labels 2>/dev/null) || { say "REFUSE #$P gh view failed"; exit 1; }
why=$(python3 -c '
import json,sys; d=json.loads(sys.argv[1]); h,t=sys.argv[2],sys.argv[3]; b=[]
if d["state"]!="OPEN": b.append("state "+d["state"])
if d["isDraft"]: b.append("draft")
if d["baseRefName"]!=t: b.append("base "+d["baseRefName"]+" (stacked or wrong target)")
if d["headRefOid"]!=h: b.append("head moved "+d["headRefOid"][:8])
L=[l["name"] for l in d.get("labels") or [] if "hold" in l["name"].lower()]
if L: b.append("hold label "+",".join(L))
print("; ".join(b))' "$j" "$H" "$T")
[ -n "$why" ] && { say "REFUSE #$P $why"; exit 1; }
if [ -f $RR/chain-order.txt ]; then
  for a in $(awk -v p=$P '$2==p{print $1}' $RR/chain-order.txt); do
    s=$(gh pr view $a --json state -q .state 2>/dev/null); [ "$s" = OPEN ] && { say "REFUSE #$P chain order: #$a must merge first"; exit 1; }
  done
fi
# L6 12 Dec (XO GO 21:4xZ): KEYSTONE FIRST. rr/keystone-first.txt lines "<keystone PR> <target branch> [exempt PRs...]": while the
# keystone is OPEN, no other PR to that target merges ahead of it (PRs opened later included), except the listed exempt PRs.
# In plain English: one named PR goes first on its branch; everyone else waits unless named as an exception. No file = no rule.
if [ -f ${KEYSTONE_FILE:-$RR/keystone-first.txt} ]; then
  while read -r ks kt kx; do case "$ks" in ''|\#*) continue;; esac; [ "$kt" = "$T" ] && [ "$ks" != "$P" ] || continue
    case " $kx " in *" $P "*) say "NOTE #$P keystone-first: exempt from #$ks"; continue;; esac
    s=$(gh pr view $ks --json state -q .state 2>/dev/null); [ "$s" = OPEN ] && { say "REFUSE #$P keystone first: #$ks must merge first on $T"; exit 1; }
  done < ${KEYSTONE_FILE:-$RR/keystone-first.txt}
fi
[ -s /var/tmp/example-lane/gated-ok/$H ] || { say "REFUSE #$P no grading receipt gated-ok/${H:0:12}"; exit 1; }
if [ -s /var/tmp/example-lane/arm_worker/vecrow/$P ]; then
  vt=$(head -n 1 /var/tmp/example-lane/arm_worker/vecrow/$P | tr -dc 'a-z0-9-'); case "$vt" in *-${H:0:8}-l) ;; *) say "REFUSE #$P vecrow $vt not at ${H:0:8}"; exit 1;; esac
  vo=$(bash $RR/poll-detached.sh $vt 6000 2>/dev/null </dev/null | grep -v REMOTE-RUN)
  echo "$vo" | grep -q '^DETACHED-END' || { say "REFUSE #$P vec row $vt not finished"; exit 1; }
  echo "$vo" | grep -E '^== rc=' | grep -vq '^== rc=0 ' && { say "REFUSE #$P vec row $vt has a non-zero step"; exit 1; }
fi
# Optimiser 12 Dec (Captain: GitHub CI off 02:22Z; bypass order 08:03:35Z): with rr/CI-OFF the int path grades no GitHub
# CI (integration has no required checks). Revert = rm rr/CI-OFF.
if [ -e $RR/CI-OFF ]; then say "CI-OFF #$P ${H:0:8} GitHub CI is off: not graded"
else
ci=$(gh pr view $P --json statusCheckRollup 2>/dev/null | python3 $RR/ci-grade.py 2>/dev/null | tail -n 1)
[ "$ci" = GREEN ] || { say "REFUSE #$P CI $ci"; exit 1; }
fi
# XO MED-3: just before merging, re-ask the signer about THIS head now (its base may have moved and need new gated rows).
rv=$(timeout 600 python3 ${L9_SIGNER:-/var/tmp/lane-nine/autosign-l9.py} --recheck $P $H 2>&1 </dev/null | grep -m1 -E '^RECHECK-'); case "$rv" in RECHECK-OK*) ;; *) say "REFUSE #$P signer recheck: ${rv:-no verdict (signer failed)}"; exit 1;; esac
sim=$(bash $RR/premerge-sim-l9.sh $P $H $T 2>&1 </dev/null); echo "$sim" > /tmp/l9-am-sim-$P.txt
B=$(echo "$sim" | awk '/^base /{print $3}'); echo "$sim" | grep -q '^merge-tree rc=0' || { say "REFUSE #$P sim: $(echo "$sim" | grep -m1 -E 'merge-tree|HEAD-MOVED|FETCH')"; exit 1; }
C=$(echo "$sim" | grep -E '^check-anchors ' | tail -n 1 | awk '{print $2}')
echo "$sim" | grep -E "^check-anchors $C (rc=0 +FAILED : 0|MOVED-TO-CUT$)" >/dev/null || { say "REFUSE #$P anchors on result: $(echo "$sim" | grep -E "^check-anchors $C")"; exit 1; }
echo "$sim" | grep -E "^regen $C (rc=0 0 pages|MOVED-TO-CUT$)" >/dev/null || { say "REFUSE #$P regen on result: $(echo "$sim" | grep -E "^regen $C")"; exit 1; }
CT=$(git rev-parse "$C^{commit}^{tree}")
BF=$(git rev-parse refs/l9/base-$P); case "$BF" in $B*) ;; *) say "STOP #$P base ref $BF vs sim $B"; exit 1;; esac
# XO merge-bar order (2), Captain 18 Nov: merge only if the TESTED tree (the head's) EQUALS the merge result, or a compile-level
# UNION check of the MERGED tree passed (union-check.sh: cargo check --tests on the touched crates, flutter analyze + touched tests).
HT=$(git rev-parse "$H^{tree}")
# XO/Captain 2 Dec 07:25 (c): the chain's planned tree for this head vs the REAL merge tree (CT). Logged only: the merge
# step below is unchanged (a real tree with no PASS refuses, fail closed). Many mismatches = stop and tell the XO.
pl=$(awk -v p=$P -v h=$H '$1 == p && $2 == h {print $3}' /var/tmp/lane-nine/union/chain-integration.txt 2>/dev/null | head -n 1)
[ -n "$pl" ] && [ "$pl" != "$CT" ] && echo "$(date -u +%FT%TZ) CHAIN-MISMATCH #$P ${H:0:8} planned ${pl:0:12} real ${CT:0:12} base ${BF:0:8}" >> /var/tmp/lane-nine/union/chain-mismatch.log
[ -n "$pl" ] && [ "$pl" = "$CT" ] && echo "$(date -u +%FT%TZ) CHAIN-MATCH #$P ${H:0:8} tree ${CT:0:12} base ${BF:0:8}" >> /var/tmp/lane-nine/union/chain-mismatch.log
# XO 2 Dec 08:25 (1) SYNC-FIRST: a change the chain left out because it CONFLICTS neither merges nor launches while the chain
# head's union is PENDING (the head is the sync #85170 now); it goes after the head lands.
# L6 12 Dec (Captain: cuts apply to both branches; UNION-SKIP int): no sync-first hold while USKIP=1 (logged when it would have applied)
[ $USKIP = 1 ] && grep -qx "$P $H" /var/tmp/lane-nine/union/chain-conflict.txt 2>/dev/null && say "UNION-SKIPPED (Captain 12 Dec) #$P ${H:0:8} on union/chain-conflict.txt: the sync-first hold on the chain head's union is not applied"
if [ $USKIP = 0 ] && grep -qx "$P $H" /var/tmp/lane-nine/union/chain-conflict.txt 2>/dev/null; then
  # (review M2, XO ruling) hold while the head's union is not final: PENDING, NONE (cleared/not yet relaunched) or CANCELLED (a
  # dead row being relaunched). Fail closed when the chain file cannot be read.
  ch=$(awk 'NR == 1 {print $1, $3}' /var/tmp/lane-nine/union/chain-integration.txt 2>/dev/null)
  [[ "$ch" =~ ^[0-9]+\ [0-9a-f]{40}$ ]] || { say "REFUSE #$P conflicts on the chain and the chain file is unreadable: no merge, no launch (sync first, fail closed)"; exit 1; }
  hs=$(bash /var/tmp/lane-nine/union-status.sh "${ch#* }" 2>/dev/null | head -n 1)
  if [ "${ch%% *}" != "$P" ] && ! [[ "$hs" =~ ^(PASS|FAIL|HOLD) ]]; then
    say "REFUSE #$P conflicts on the chain; the chain head #${ch%% *} union is ${hs%% *}: no merge, no launch until it lands (sync first)"; exit 1; fi; fi
# SYNC-FIRST-END
# XO 3 Dec migration landing rule: on integration, the change's NEW backend/migrations versions must sort above the max on
# the exact base it merges onto (BF, so an earlier batch member that raised the max counts). Runs BEFORE the batch
# section (review HIGH: a refusal after batch-inflight is written would hold integration); batch-preflight.sh checks later members. BAD/COULD-NOT-LOOK: refuse, drop
# its queue line (the owner renumbers at restack and re-queues), never merge.
if [ "$T" != main ]; then
  mo=$(MO_GIT=$G bash ${AM_MIGCHECK:-/var/tmp/lane-nine/check-migration-order.sh} "$H" "$BF" 2>&1); morc=$?; mo=$(printf '%s\n' "$mo" | tail -n 1)
  # L9 14 Dec (XO minute + observer, 20:4xZ): a sync pinned in sync-exempt.txt passes ONLY when the checker exits 0 and its
  # line names THIS head and THIS PR ("SYNC-EXEMPT head <head8> (#<P>): "). Any other SYNC-EXEMPT line, a -REFUSED line, or a
  # nonzero rc still refuses and drops. The 13 Dec SYNC-EXEMPT install missed this reader (#86447 dropped 20:40:43Z).
  sx="MIGRATION-ORDER SYNC-EXEMPT head ${H:0:8} (#$P): "
  case "$mo" in "$sx"*) [ "$morc" = 0 ] || mo="MIGRATION-ORDER SYNC-EXEMPT-RC-$morc $mo" ;; esac
  case "$mo" in "MIGRATION-ORDER OK"*|"MIGRATION-ORDER NONE"*|"$sx"*) ;;
    *) python3 ${AM_QEDIT:-/var/tmp/lane-nine/qedit.py} ${AM_QUEUE:-$RR/automerge-queue-int.txt} drop "$P" "$H" >/dev/null 2>&1
       say "REFUSE #$P $mo -> dropped from the queue (send back to its owner)"; exit 1;; esac
fi
# observer 08:53 ruling (option 2, the sync union deadlock): a sync signs without U, so its merge must wait on the union for
# its merged tree. A receipt with the signer's SYNC note never takes TREE-EQ (a fresh sync's head tree IS the merged tree
# while integration has not moved): it takes the union path below like any change whose head tree differs.
# observer 09:32: no fail-open. grep rc 0 = the SYNC note is there (SYN=1), rc 1 = read and absent (SYN=0); any other rc (the
# receipt vanished or cannot be read at merge time) REFUSES: never TREE-EQ on a receipt nobody could read.
grep -qE '^ *SYNC: parents [0-9a-f]{8} ' /var/tmp/example-lane/gated-ok/$H; grc=$?
case $grc in 0) SYN=1;; 1) SYN=0;; *) say "REFUSE #$P grading receipt gated-ok/${H:0:12} unreadable at merge time (grep rc=$grc): no merge"; exit 1;; esac
# L9 9 Dec (observer ruling P=A, delegated, via XO ~00:26Z): a receipt with any "DEFERRED-TO-UNION: <check>" line takes the union
# path even when TREE-EQ, never lands from a batch credit, and merges only when union-defer-gate.sh reads "== rc=0 T:<check>" for
# every deferred check in this PR's own union log. Fail closed: grep rc > 1 (unreadable receipt) refuses.
grep -q '^ *DEFERRED-TO-UNION: ' /var/tmp/example-lane/gated-ok/$H; dgr=$?
case $dgr in 0) DEF=1;; 1) DEF=0;; *) say "REFUSE #$P grading receipt gated-ok/${H:0:12} unreadable at merge time (grep rc=$dgr): no merge"; exit 1;; esac
# L9 10 Dec (XO docs-only (2), observer read pending): the no-union path covers the whole pinned docs-at-once pattern (docs/ md,png,svg,jpg;
# Documentation/ md,html,png,svg,jpg,css), the same pin the signer accepts (DOCS_AT_ONCE_PIN), read from rr/docs-at-once.ere and used only when
# that file is EXACTLY the pin (else the old docs/**.md). union-check.sh skips every such path (:84/:100 '*.md|Documentation/*|docs/*'), so
# its union could only say PASS nothing-to-compile: the run is skipped, not a check. Chain order stays (turn). --no-renames: a rename
# from code into docs/ shows its code side.
DMD=0; dpin='^(docs/.+\.(md|png|svg|jpg)|Documentation/.+\.(md|html|png|svg|jpg|css))$'; dere='^docs/.+\.md$'; [ "$(cat ${AM_DOCS_ERE:-/var/tmp/example-lane/rr/docs-at-once.ere} 2>/dev/null)" = "$dpin" ] && dere=$dpin; dmb=$(git merge-base "$BF" "$H") && dfl=$(git diff --name-only --no-renames "$dmb" "$H") && [ -n "$dfl" ] && ! printf '%s\n' "$dfl" | grep -qvE "$dere" && grep -q 'DOCS-ONLY path' /var/tmp/example-lane/gated-ok/$H && DMD=1
# A no-union merge on integration must not void the chained unions ahead of it (as automerge.sh turn(), main): it merges only
# when no line ahead of it in the integration queue is a member of union/chain-integration.txt at that head. Fail closed: an
# unreadable member list = every line ahead counts.
turn_int() { local a cm=${AUTOMERGE_CHAIN_INT:-${UNION_DIR:-/var/tmp/lane-nine/union}/chain-integration.txt} all=0
  [ -r "$cm" ] || { cm=/dev/null; all=1; }
  a=$(awk -v p="$P" -v all=$all 'FILENAME == ARGV[1] { m[$1 " " $2] = 1; next } /^[[:space:]]*(#|$)/ {next}
    $1 == p {exit} (all || (($1 " " $2) in m)) {print $1; exit}' "$cm" "${AM_QUEUE:-$RR/automerge-queue-int.txt}" 2>/dev/null)
  [ -z "$a" ] || { say "REFUSE #$P not its turn: #$a is ahead in the integration queue and in the chain (a no-union merge would void the chained unions ahead)"; exit 1; }; }
if [ $DMD = 1 ] && [ $DEF = 0 ] && [ "$HT" != "$CT" ]; then
  [ $USKIP = 1 ] || turn_int; say "DOCS-ONLY-NO-UNION #$P every file docs-only ($dere), docs-path receipt: no union needed (nothing to compile; XO docs-only (2)) merged tree ${CT:0:8}"
elif [ "$HT" != "$CT" ] || [ $SYN = 1 ] || [ $DEF = 1 ]; then
  # L6 12 Dec (Captain: cuts apply to both branches; UNION-SKIP int): no union-status read, no union launch, no defer gate; log and go on
  if [ $USKIP = 1 ]; then say "UNION-SKIPPED (Captain 12 Dec) #$P ${H:0:8} merged tree ${CT:0:8} ($([ "$HT" != "$CT" ] && echo "head tree ${HT:0:8} != merge result" || echo "TREE-EQ")$([ $SYN = 1 ] && echo ", SYNC receipt")$([ $DEF = 1 ] && echo ", DEFERRED-TO-UNION checks not gated")$([ -n "$pl" ] && echo ", chain row ${pl:0:8} not waited"))"
  else
  us=$(UNION_FOR=$P bash /var/tmp/lane-nine/union-status.sh "$CT")   # L9 4 Dec (XO GO, #85378): a PASS another PR's row wrote is FOREIGN here
  case "$us" in
    # XO 3 Dec batched train (review HIGH 1/2): a PASS-BATCH prefix lands only as part of its whole batch. Before the batch's
    # first member merges, every later member must pass the item checks now (batch-preflight.sh), else the batch's credits are
    # dropped and nothing lands; a stalled batch is held by union-chain.sh (batch-inflight-<tail12>, 45 min without progress).
    PASS-BATCH*) [ $DEF = 1 ] && { say "REFUSE #$P deferred checks (P=A) credited from a batch: it needs its own single union"; exit 1; }
      tt=$(awk '{for (i = 1; i < NF; i++) if ($i == "of") {print $(i + 1); exit}}' <<< "$us"); IF=/var/tmp/lane-nine/union/batch-inflight-$tt
      [[ "$tt" =~ ^[0-9a-f]{12}$ ]] || { say "REFUSE #$P PASS-BATCH line without a tail tree: $us"; exit 1; }
      if [ ! -e "$IF" ]; then pf=$(bash /var/tmp/lane-nine/batch-preflight.sh "$P" "$tt" 2>&1 | tail -n 1)
        case "$pf" in BATCH-OK*) echo "$tt $(date +%s) first=#$P $pf" > "$IF";;
          *) grep -l "^PASS-BATCH .* of $tt " /var/tmp/lane-nine/union/[0-9a-f]* 2>/dev/null | xargs -r rm -f
             say "REFUSE #$P batch preflight: $pf: batch $tt credits dropped, no prefix lands (the chain re-batches)"; exit 1;; esac; fi
      BATCH_PREFIX=$IF; say "UNION-OK #$P merged tree ${CT:0:8} ($us)";;
    PASS*) say "UNION-OK #$P merged tree ${CT:0:8} ($us)"
      if [ $DEF = 1 ]; then dg=$(bash ${AM_DEFER_GATE:-/var/tmp/lane-nine/union-defer-gate.sh} "$P" "$H" --tree "$CT" 2>&1 | tail -n 1); case "$dg" in DEFER-OK*) say "$dg";; *) say "REFUSE #$P deferred checks: $dg"; exit 1;; esac; fi
      for f in /var/tmp/lane-nine/union/batch-inflight-*; do [ -e "$f" ] || continue; case "$CT" in "${f##*-}"*) BATCH_TAIL=$f;; esac; done;;
    PENDING*) say "REFUSE #$P union check pending on merged tree ${CT:0:8} (${us#PENDING })"; exit 1;;
    FAIL*) say "REFUSE #$P union check RED on merged tree ${CT:0:8} (${us#FAIL }); owner rebases"; exit 1;;
    HOLD*) say "REFUSE #$P union HELD on merged tree ${CT:0:8} (${us#HOLD }): a red step whose control is not green yet"; exit 1;;
    # XO 2 Dec 08:01 (2): one live union row per queued change per tip. A change the chain covers gets its row from
    # union-chain.sh (rebuilt on every tip move); the runner launches nothing beside it and waits in order.
    *) [ -n "$pl" ] && { say "REFUSE #$P union of this change is the chain's row (chained tree ${pl:0:8}, real ${CT:0:8}): no per-change launch, waiting"; exit 1; }
       uo=$(UNION_BRANCH=$T bash /var/tmp/lane-nine/union-check.sh "$(git rev-parse "$C")" "$BF" "$H" "$P" 2>&1 | tail -n 1); say "REFUSE #$P union check launched on merged tree ${CT:0:8}: $uo"; exit 1;;
  esac
  fi   # L6 12 Dec (Captain: cuts apply to both branches; UNION-SKIP int): end of the USKIP=0 union path
else say "TREE-EQ #$P head tree = merge result ${CT:0:8} (tested tree)"; fi
# L9 2 Dec (XO ruling 02:53, Captain): a stacked child lands at its UNMOVED head once its parent (chain-order "A P") has
# merged: merge-tree rc 0 on the new tip (above) AND its own code diff unchanged, i.e. the code patch-id of parent-head..head
# equals that of new-tip..sim-result. Then its signed results carry and it merges with no rebase; else its owner rebases.
for a in $(awk -v p=$P '$2==p{print $1}' $RR/chain-order.txt 2>/dev/null); do
  # optimiser 12 Dec 23:4xZ (PR-hour cut; #85942 was refused 3 rounds on the dead line "15874 15942"): a prerequisite that GitHub
  # reports CLOSED and never merged did not land, so there is no merged parent to carry across: the check does not apply.
  # An unreadable answer falls through to the check as before.
  [ "$(gh pr view $a --json state,mergedAt -q '.state+":"+(.mergedAt//"")' 2>/dev/null)" = "CLOSED:" ] && { say "CHAIN-DEAD-PREREQ #$a (closed unmerged) for #$P: stack carry not applied"; continue; }
  ah=$(gh pr view $a --json headRefOid -q .headRefOid 2>/dev/null) || continue
  git cat-file -e "$ah^{commit}" 2>/dev/null || git fetch -q origin "+pull/$a/head:refs/l9/pr$a" 2>/dev/null
  git merge-base --is-ancestor "$ah" "$H" 2>/dev/null || continue
  # optimiser 13 Dec (observer ruling 12:3x AEDT for the Captain, NARROW form; XO minute; signed #85989 was refused 4 rounds on
  # "15942 15989"): the comparison assumes the child is exactly parent + own change. When the child's head already holds base-branch
  # commits that the parent's head lacks (its owner re-merged the base), parent-head..head also carries those commits and cannot
  # match: the check is skipped. A pure stack keeps the check. Only an exact "not an ancestor" (rc 1) skips; an unreadable
  # merge-base or any other rc falls through to the check as before.
  mbh=$(git merge-base "$H" "$BF" 2>/dev/null); scr=0
  if [ -n "$mbh" ]; then git merge-base --is-ancestor "$mbh" "$ah" 2>/dev/null; scr=$?; fi
  [ "$scr" = 1 ] && { say "STACK-CARRY-SKIP (child re-merged base) #$P after #$a: head holds base commit ${mbh:0:8} that #$a's head lacks; merge-tree rc=0 on tip ${BF:0:8}"; continue; }
  sc=$(bash $RR/stack-carry.sh "$ah" "$H" "$BF" "$C") || { say "REFUSE #$P stack carry: own code patch-id ${sc% *} on #$a head != ${sc#* } on tip ${BF:0:8} (merge-tree rc=0); owner rebases"; exit 1; }
  say "STACK-CARRY #$P after #$a: merge-tree rc=0 on tip ${BF:0:8}, own code patch-id ${sc% *} unchanged"
done
# XO 3 Dec (#85241 merged although a queue drop meant to hold it): re-read the queue line and the hold file JUST before merging
hd=$(bash ${AM_HELDCHECK:-/var/tmp/lane-nine/held-dropped-check.sh} "$P" "$H" "$T" 2>&1); [ "$hd" = OK ] || { say "REFUSE #$P $hd"; exit 1; }
if [ "$T" = main ]; then
  F=$(git diff --name-only $BF...$H | paste -sd,); o=$(bash $RR/merge-pinned.sh $P $H $BF "$F" 2>&1 </dev/null); m=$(echo "$o" | grep -oE '^MERGED b=[0-9a-f]{40}' | cut -d= -f2)
else
  o=$(bash $RR/merge-int-l9.sh $BF $P:$H 2>&1 </dev/null); m=$(echo "$o" | grep -oE '^DONE integration=[0-9a-f]{40}' | cut -d= -f2)
fi
# review HIGH 3: a merge step that stopped after the target moved, or a landed tree that is not the checked one, put an
# UNCHECKED tree on the target: write its HOLD (HOLD-INTEGRATION / HOLD-MAIN) before exiting.
HF=$RR/HOLD-INTEGRATION; [ "$T" = main ] && HF=$RR/HOLD-MAIN
if [ -z "$m" ]; then nt=$(git ls-remote origin "refs/heads/$T" 2>/dev/null | cut -f1)
  [ "$nt" = "$BF" ] || echo "$(date -u +%FT%TZ) merge step for #$P stopped and $T moved ${BF:0:8} -> ${nt:-unreadable}: the landed tree is unchecked (automerge-l9)" > "$HF"
  say "STOP #$P merge step: $(echo "$o" | tail -n 3 | tr '\n' ' ' | cut -c1-240)$([ "$nt" = "$BF" ] || echo " -> HOLD written ${HF##*/}")"; exit 2; fi
# L6 15 Dec (observer ruling): the post-merge fetch shares this clone with other fetchers; retry it, and read the landed
# tree from GitHub when the commit still is not local, so a lost ref race never stops a merge that landed.
for fi_ in 1 2 3 4 5; do git fetch -q origin "$T" 2>/dev/null && git cat-file -e "$m^{commit}" 2>/dev/null && break; sleep 2; done
MT=$(git rev-parse "$m^{tree}" 2>/dev/null || gh api "repos/ExampleOrg/sample_project/commits/$m" -q .commit.tree.sha 2>/dev/null)
[ "$MT" = "$CT" ] && say "AUTOMERGED #$P ${H:0:8} -> $T $m (tree = sim ${CT:0:8})" || { echo "$(date -u +%FT%TZ) #$P landed tree ${MT:0:12} != the checked tree ${CT:0:12} on $T $m (automerge-l9)" > "$HF"; say "AUTOMERGED-TREE-DIFF #$P -> $m tree ${MT:0:8} != sim ${CT:0:8} -> HOLD written ${HF##*/}"; exit 5; }
# XO merge-bar order (4): a cheap union check of the NEW TIP (the files that moved); union-post-poll.sh grades it, red -> HOLD.
[ -n "${BATCH_TAIL:-}" ] && { rm -f "$BATCH_TAIL"; say "BATCH-LANDED #$P: tail tree ${CT:0:8} is the tip (the tested tree)"; }
if [ -n "${BATCH_PREFIX:-}" ]; then touch "$BATCH_PREFIX"; say "TIP-CHECK #$P skipped: batch prefix (the batch tail's tip gets the check)"
elif [ "$T" != main ] && [ $USKIP = 1 ]; then ntskip "no union launched on the new tip ${m:0:8}"   # L6 12 Dec (Captain: cuts apply to both branches; UNION-SKIP int)
elif [ "$T" != main ]; then po=$(UNION_BRANCH=$T bash /var/tmp/lane-nine/union-check.sh "$m" "$BF" "$H" "tip$P" 2>&1 | tail -n 1)
  echo "$m $MT $P $BF $H" >> /var/tmp/lane-nine/union/post-int.txt; say "TIP-CHECK #$P tip ${m:0:8}: $po"; fi
