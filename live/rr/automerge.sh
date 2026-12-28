#!/bin/bash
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
P=${1:?pr} H=${2:?head} T=${3:?target}; RR=/var/tmp/example-lane/rr; G=/home/reviewer/src/sample_project6; cd $G
LOG=$RR/automerge.log; say(){ echo "$(date -u +%Y-%m-%dT%H:%M:%SZ) $*" | tee -a $LOG; }
[ ${#H} = 40 ] || { say "REFUSE #$P need full head"; exit 1; }
case $T in main|integration/ExampleOrg-agents) ;; *) say "REFUSE #$P bad target $T"; exit 1;; esac
[ -e $RR/HOLD-ALL ] && { say "REFUSE #$P HOLD-ALL: $(head -c 120 $RR/HOLD-ALL)"; exit 1; }
[ "$T" = main ] && [ -e $RR/HOLD-MAIN ] && { say "REFUSE #$P HOLD-MAIN: $(head -c 120 $RR/HOLD-MAIN)"; exit 1; }
[ "$T" != main ] && [ -e $RR/HOLD-INTEGRATION ] && { say "REFUSE #$P HOLD-INTEGRATION: $(head -c 120 $RR/HOLD-INTEGRATION)"; exit 1; }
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
# L6 12 Dec (Captain via optimiser ~08:1xZ: UNION-SKIP): main merges no longer wait for a merged-tree compile (union) check.
# USKIP=1 (target main only) drops, for this merge: the union pre-gate, the union-status wait and the union-check launch on the
# merged tree, the route-B / P=A defer gate (DEFERRED-TO-UNION), and turn() (it only kept chained unions ahead from being voided).
# Every merge that would have needed the union logs "UNION-SKIPPED (Captain 12 Dec)" with its PR and head8. Kept: hold files,
# receipt, signer recheck, vec row, CI, premerge-sim (merge-tree rc 0, anchors, regen), the migration-order guard, gaterow, the
# required-check poster and the pinned merge. Revert: touch rr/UNION-SKIP-OFF (path from env UNION_SKIP_OFF_FILE for tests):
# with that file present this script behaves as the live feb1f389 did.
USKIP=0; [ "$T" = main ] && [ ! -e "${UNION_SKIP_OFF_FILE:-$RR/UNION-SKIP-OFF}" ] && USKIP=1
# L9 9 Dec (observer + XO: a main pass took ~10 min, so #86100 waited 6.5 min from union GREEN to merge): PRE-GATE before the
# costly recheck (<=300 s) and premerge-sim. A main-chain member whose chained union (union/chain-main.txt "<pr> <head40>
# <tree> <sim>", this exact head) is still PENDING cannot merge this pass: refuse with the union arm's own wording, so
# automerge-loop2 times it the same way. Refuse-only: on anything but PENDING (PASS, FAIL, NONE, unreadable) the full path
# below runs unchanged and recomputes the real merged tree. Revert = rm rr/AM-PREGATE-ON.
# Observer conditions (09:0xZ, L6's review): (1) never for a "DOCS-ONLY path" receipt (the DOCS-MD-ONLY short-circuit below
# lands those with no union); (2) a PENDING older than 30 min on that chained tree (its union/<tree> file time, else the chain
# file's time; unreadable = old) falls through to the full path, so a stale chain line can never hold a change.
# L6 12 Dec (Captain via optimiser ~08:1xZ: UNION-SKIP): no pre-gate while USKIP=1
if [ $USKIP = 0 ] && [ "$T" = main ] && [ -e $RR/MAIN-CHAIN-ON ] && [ -e $RR/AM-PREGATE-ON ] && ! grep -q 'DOCS-ONLY path' /var/tmp/example-lane/gated-ok/$H; then
  pud=${UNION_DIR:-/var/tmp/lane-nine/union}
  pct=$(awk -v p="$P" -v h="$H" '$1 == p && $2 == h {print $3; exit}' "$pud/chain-main.txt" 2>/dev/null)
  if [[ "$pct" =~ ^[0-9a-f]{40}$ ]]; then
    pus=$(UNION_FOR=$P UNION_CARRY_HEAD=$H bash ${AM_UNION_STATUS:-/var/tmp/lane-nine/union-status.sh} "$pct" 2>/dev/null </dev/null | tail -n 1)
    case "$pus" in PENDING*)
      pt=$(stat -c %Y "$pud/$pct" 2>/dev/null || stat -c %Y "$pud/chain-main.txt" 2>/dev/null || echo 0)
      if [[ "$pt" =~ ^[0-9]+$ ]] && [ "$pt" -gt 0 ] && [ $(( $(date +%s) - pt )) -le ${AM_PREGATE_MAX_AGE:-1800} ]; then
        say "REFUSE #$P union check pending on merged tree ${pct:0:8} (${pus#PENDING }) [pre-gate: chained tree, before recheck]"; exit 1
      fi;;
    esac
  fi
fi
# XO 2 Dec 08:04 (#85063: hand receipt 18:41Z, its full-surface row FAILED 18:44Z, the signer REFUSEd every round, still queued):
# a receipt never outranks the signer's latest grade. Ask it at this head just before merging: RECHECK-REFUSE (rc 1) withdraws
# the line (qedit, the one queue writer); any other non-zero rc = could not look = refuse this round, line kept.
RCK=${AUTOMERGE_RECHECK:-python3 /var/tmp/lane-nine/autosign-l9.py --recheck}
rk=$(timeout 300 $RCK $P $H 2>&1 </dev/null); rkc=$?; rkr=$(echo "$rk" | grep -m 1 '^RECHECK-REFUSE '); rk=$(echo "$rk" | tail -n 1)
# L6 12 Dec (optimiser; PR-hour cut; #86099 WITHDRAWN 09:37:49Z while its l6ci row ran, back only at the next signer round): a
# refusal that names a row still running or queued at THIS head is not final, so the queue line is KEPT and the next pass asks
# again; the merge is still refused this pass. A refusal with no running row withdraws as before. AUTOMERGE_KEEP_RUNNING=0 = old.
if [ $rkc = 1 ] && [ "${AUTOMERGE_KEEP_RUNNING:-1}" = 1 ] && [[ "$rkr" == *" :: R: still running/queued: "* || "$rkr" == *"; R: still running/queued: "* ]]; then say "REFUSE #$P ${H:0:8} signer: a row is still running/queued at this head; line KEPT for the next pass: ${rkr:0:220}"; exit 1; fi
if [ $rkc = 1 ]; then python3 /var/tmp/lane-nine/qedit.py ${AUTOMERGE_QUEUE:-$RR/automerge-queue.txt} drop $P $H >/dev/null 2>&1; say "WITHDRAWN #$P ${H:0:8} signer $rk"; exit 1; fi
[ $rkc = 0 ] || { say "REFUSE #$P signer recheck could not look (rc $rkc): ${rk:0:160}"; exit 1; }
if [ -s /var/tmp/example-lane/arm_worker/vecrow/$P ]; then
  vt=$(head -n 1 /var/tmp/example-lane/arm_worker/vecrow/$P | tr -dc 'a-z0-9-'); case "$vt" in *-${H:0:8}-l) ;; *) say "REFUSE #$P vecrow $vt not at ${H:0:8}"; exit 1;; esac
  vo=$(bash $RR/poll-detached.sh $vt 6000 2>/dev/null </dev/null | grep -v REMOTE-RUN)
  echo "$vo" | grep -q '^DETACHED-END' || { say "REFUSE #$P vec row $vt not finished"; exit 1; }
  echo "$vo" | grep -E '^== rc=' | grep -vq '^== rc=0 ' && { say "REFUSE #$P vec row $vt has a non-zero step"; exit 1; }
fi
# Optimiser 12 Dec (Captain: GitHub CI off 02:22Z; "bypass approval ... push them in" 08:03:35Z): with rr/CI-OFF present
# GitHub CI is not graded. Main: the train's poster posts the 3 required checks HERE (it refuses without SIGN 0 at this
# head and green T:rustfmt/T:flutter-analyze at this sha) and the later poster block is skipped. Int (no protection): no CI
# grade. Revert = rm rr/CI-OFF (the original grade runs unchanged).
if [ -e $RR/CI-OFF ]; then
  if [ "$T" = main ]; then
    po=$(cd /tmp && timeout 1800 python3 ${AM_POSTER_BIN:-/home/reviewer/src/build-train/train/bin/ci-status-post.py} "$P" --post 2>&1 </dev/null); prc=$?
    [ $prc = 0 ] || { say "REFUSE #$P required-check poster: $(echo "$po" | tail -n 1 | cut -c1-200)"; exit 1; }
    say "POSTED #$P ${H:0:8} the 3 required checks (train poster, CI-OFF)"; AM_POSTER=off
  else say "CI-OFF #$P ${H:0:8} GitHub CI is off: not graded (int has no required checks)"; fi
else
ci=$(gh pr view $P --json statusCheckRollup 2>/dev/null | python3 $RR/ci-grade.py 2>/dev/null | tail -n 1)
[ "$ci" = GREEN ] || { say "REFUSE #$P CI $ci"; exit 1; }
fi
sim=$(bash $RR/premerge-sim.sh $P $H $T 2>&1 </dev/null); echo "$sim" > /tmp/l6-am-sim-$P.txt
B=$(echo "$sim" | awk '/^base /{print $3}'); grep -q '^merge-tree rc=0' <<< "$sim" || { say "REFUSE #$P sim: $(echo "$sim" | grep -m1 -E 'merge-tree|HEAD-MOVED|FETCH')"; exit 1; }
C=$(echo "$sim" | grep -E '^check-anchors ' | tail -n 1 | awk '{print $2}')
echo "$sim" | grep -E "^check-anchors $C (rc=0 +FAILED : 0|MOVED-TO-CUT$)" >/dev/null || { say "REFUSE #$P anchors on result: $(echo "$sim" | grep -E "^check-anchors $C")"; exit 1; }
echo "$sim" | grep -E "^regen $C (rc=0 0 pages|MOVED-TO-CUT$)" >/dev/null || { say "REFUSE #$P regen on result: $(echo "$sim" | grep -E "^regen $C")"; exit 1; }
CT=$(git rev-parse "$C^{commit}^{tree}")
BF=$(git rev-parse refs/l6/base-$P); case "$BF" in $B*) ;; *) say "STOP #$P base ref $BF vs sim $B"; exit 1;; esac
# MAIN-MIGRATION-ORDER: XO minute + observer YES 10 Dec 21:1xZ (delegated; not the Captain's words), via XO: main gets the 3 Dec
# migration landing rule; COULD-NOT-LOOK refuses. Every NEW backend/migrations version the head adds must sort above the max on
# the exact base this merge goes onto (BF, pinned by premerge-sim just above). OK/NONE pass; BAD and any other output
# (COULD-NOT-LOOK, empty) refuse and drop the line from THIS target's queue (main: automerge-queue.txt) so the owner re-stamps
# from date -u and re-queues. Placed before every in-flight write below (gaterow, batch-preflight marker, union launch, merge).
# Integration keeps its own check in automerge-l9.sh (this script does not touch automerge-queue-int.txt).
if [ "$T" = main ]; then
  mo=$(MO_GIT=$G bash ${AM_MIGCHECK:-/var/tmp/lane-nine/check-migration-order.sh} "$H" "$BF" 2>&1 </dev/null | tail -n 1)
  case "$mo" in "MIGRATION-ORDER OK"*|"MIGRATION-ORDER NONE"*) ;;
    "MIGRATION-ORDER WINDOW-EXEMPT"*) say "MIGRATION-ORDER WINDOW-EXEMPT #$P (checker, L9 window-exempt.txt): $mo";;
    "MIGRATION-ORDER BAD"*)
       # XO 12 Dec ~20:5xZ: WINDOW-ONLY exemption (rr/window-migexempt.sh; exit 0 only when every BAD file is on integration
       # byte-identical or pinned in rr/window-migexempt-edits.txt); anything else refuses exactly as before.
       git -C "$G" fetch -q origin "+refs/heads/integration/ExampleOrg-agents:refs/remotes/origin/integration/ExampleOrg-agents" 2>/dev/null
       if wx=$(bash ${AM_WINMIG:-$RR/window-migexempt.sh} "$G" "$P" "$H" "$BF" 2>&1 </dev/null); then say "MIGRATION-ORDER WINDOW-EXEMPT #$P: $wx (checker said: $mo)"
       else python3 ${AM_QEDIT:-/var/tmp/lane-nine/qedit.py} ${AUTOMERGE_QUEUE:-$RR/automerge-queue.txt} drop "$P" "$H" >/dev/null 2>&1
       say "REFUSE #$P $mo -> dropped from the queue (send back to its owner)"; exit 1; fi;;
    *) python3 ${AM_QEDIT:-/var/tmp/lane-nine/qedit.py} ${AUTOMERGE_QUEUE:-$RR/automerge-queue.txt} drop "$P" "$H" >/dev/null 2>&1
       say "REFUSE #$P migration-order check could not look (${mo:-no output}) -> dropped from the queue (send back to its owner; never a pass)"; exit 1;;
  esac
fi
# L6 2 Dec (XO ruling): a NOT-ARM gate (real cargo, left out of the arm) whose triggers this PR touches must be green as
# its own row and recorded in the receipt as "GATEROW-GREEN <script> <tag>"; could-not-look is a REFUSE, never a pass.
gn=$(python3 $RR/gaterow-need.py /home/reviewer/src/sample_project6 "$BF" "$H" 2>&1) || { say "REFUSE #$P gaterow-need could not look: $(echo "$gn" | tail -n 1 | cut -c1-120)"; exit 1; }
for gs in $gn; do grep -q "GATEROW-GREEN $gs " /var/tmp/example-lane/gated-ok/$H || { say "REFUSE #$P needs a green $gs row (NOT-ARM gate; rr/queue-X-gaterow.sh) recorded in its receipt"; exit 1; }; done
# XO merge-bar order (2 Dec, Captain 18 Nov restored; L9's gate reused): merge only if the TESTED tree (the head's) EQUALS
# the merge result, or a compile-level UNION check of the MERGED tree passed (union-check.sh: cargo check --tests on the
# touched crates, flutter analyze + touched tests). No carry by patch-id. Pending or red is a REFUSE.
HT=$(git rev-parse "$H^{tree}")
# L6 5 Dec (XO + observer 15:51, option 1 agreed with L9): a NO-UNION merge (DOCS-MD-ONLY or TREE-EQ below) moves main with no
# union of its own, so merged out of order it voids the chained unions of every line AHEAD of it (#85552 voided #85532's union
# after 30 min, 04:36Z). It merges only at its turn: no other line ahead of it in the main queue. "not its turn" is a no-op in
# automerge-loop2 (no chain skip, no in-order timeout), so the chain keeps it in order and it merges at its turn, no hand step.
# Observer 16:09 + pilot review HIGH: only a line still IN the chain counts as ahead. The oracle is the chain's own member list,
# union/chain-main.txt ("<pr> <head40> <tree> <sim>"), which leaves out every member the chain dropped (an unexpired
# chain-skip entry, a held PR, a RED or HOLD union). A line ahead that is not a member at its queue head has no chained union
# this merge could void, so it does not block P. Fail closed: an unreadable member list = every line ahead counts.
turn() { [ "$T" = main ] || return 0; local a cm=${AUTOMERGE_CHAIN_MAIN:-${UNION_DIR:-/var/tmp/lane-nine/union}/chain-main.txt} all=0
  [ -r "$cm" ] || { cm=/dev/null; all=1; }
  a=$(awk -v p="$P" -v all=$all 'FILENAME == ARGV[1] { m[$1 " " $2] = 1; next } /^[[:space:]]*(#|$)/ {next}
    $1 == p {exit} (all || (($1 " " $2) in m)) {print $1; exit}' "$cm" "${AUTOMERGE_QUEUE:-$RR/automerge-queue.txt}" 2>/dev/null)
  [ -z "$a" ] || { say "REFUSE #$P not its turn: #$a is ahead in the main queue and in the chain (a no-union merge would void the chained unions ahead)"; exit 1; }; }
# route B (observer ruling 3 Dec): a receipt that DEFERRED check-consumer-workspaces-test to the union takes the union path
# even when TREE-EQ, and merges only if that union printed "== rc=0 T:check-consumer-workspaces-test" (union-cwt-check.sh).
# L9 9 Dec (observer ruling P=A, delegated, via XO ~00:26Z): generalised. ANY "DEFERRED-TO-UNION: <check>" receipt line (the signer
# now defers check-integration-targets-compile, check-consumer-workspaces-compile and check-consumer-workspaces-test for every
# non-docs change) takes the union path even when TREE-EQ, never lands from a batch credit, and merges only when union-defer-gate.sh
# reads "== rc=0 T:<check>" for every deferred check in this PR's own union log. Fail closed: an unreadable receipt refuses.
grep -q '^ *DEFERRED-TO-UNION: ' /var/tmp/example-lane/gated-ok/$H; dgr=$?
case $dgr in 0) CWTD=1;; 1) CWTD=0;; *) say "REFUSE #$P grading receipt gated-ok/${H:0:12} unreadable at merge time (grep rc=$dgr): no merge"; exit 1;; esac
# XO 3 Dec 02:5xZ (Captain: "get main merging again"): every file docs/**.md and the signer's docs-path note in the receipt
# (doc-links ok, check-anchors 0, CI green) = nothing to compile, so no union (it can only say UNION-NOTHING). Step 7's anchors
# and regen on the merge result still ran above. Mirrors docs_md_only() in autosign-l9.py. Fixture rr/test-docs-md-only.sh.
# L9 10 Dec (XO docs-only (2), observer read pending): the no-union path covers the whole pinned docs-at-once pattern (docs/ md,png,svg,jpg;
# Documentation/ md,html,png,svg,jpg,css), the same pin the signer accepts (DOCS_AT_ONCE_PIN), read from rr/docs-at-once.ere and used only when
# that file is EXACTLY the pin (else the old docs/**.md). union-check.sh skips every such path (:84/:100 '*.md|Documentation/*|docs/*'), so
# its union could only say PASS nothing-to-compile: the run is skipped, not a check. Chain order stays (turn). --no-renames: a rename
# from code into docs/ shows its code side.
DMD=0; dpin='^(docs/.+\.(md|png|svg|jpg)|Documentation/.+\.(md|html|png|svg|jpg|css))$'; dere='^docs/.+\.md$'; [ "$(cat ${AM_DOCS_ERE:-/var/tmp/example-lane/rr/docs-at-once.ere} 2>/dev/null)" = "$dpin" ] && dere=$dpin; dmb=$(git merge-base "$BF" "$H") && dfl=$(git diff --name-only --no-renames "$dmb" "$H") && [ -n "$dfl" ] && ! printf '%s\n' "$dfl" | grep -qvE "$dere" && grep -q 'DOCS-ONLY path' /var/tmp/example-lane/gated-ok/$H && DMD=1
if [ $DMD = 1 ] && [ $CWTD = 0 ] && [ "$HT" != "$CT" ]; then
  [ $USKIP = 1 ] || turn; say "DOCS-MD-ONLY #$P every file docs-only ($dere), docs-path receipt: no union needed (nothing to compile; XO 3 Dec, Captain) merged tree ${CT:0:8}"
elif [ "$HT" != "$CT" ] || [ $CWTD = 1 ]; then
  # L6 12 Dec (Captain via optimiser ~08:1xZ: UNION-SKIP): no union-status read, no union launch, no defer gate; log and go on
  if [ $USKIP = 1 ]; then say "UNION-SKIPPED (Captain 12 Dec) #$P ${H:0:8} merged tree ${CT:0:8} ($([ "$HT" != "$CT" ] && echo "head tree ${HT:0:8} != merge result" || echo "TREE-EQ")$([ $CWTD = 1 ] && echo ", DEFERRED-TO-UNION checks not gated"))"
  else
  us=$(UNION_FOR=$P UNION_CARRY_HEAD=$([ "$T" = main ] && echo "$H") bash /var/tmp/lane-nine/union-status.sh "$CT")   # L6 3 Dec (XO GO (b)): L9 union-status prints FOREIGN for a PASS tagged for another PR
  case "$us" in
    PASS*)
      # K0 MED-1 (XO 6 Dec, switch-on precondition): a main PASS-BATCH prefix lands only if every LATER member of its batch
      # passes the cheap item checks NOW (batch-preflight.sh BATCH_BRANCH=main), checked once per batch before its first
      # prefix lands (marker union/batch-preflight-main-<tail12>; NOT batch-inflight-*, which is integration's stall clock).
      # Broken: drop the batch's credits, revoke the batch (union/batch-revoked-main.txt, so the chain cannot re-credit it and
      # splits to singles instead), refuse. K0 MED-3: a route-B member never lands from a batch credit.
      if [ "$T" = main ] && [[ "$us" == PASS-BATCH* ]]; then UD=${UNION_DIR:-/var/tmp/lane-nine/union}
        [ $CWTD = 1 ] && { say "REFUSE #$P deferred checks (route B / P=A) credited from a batch: it needs its own single union"; exit 1; }
        tt=$(awk '{for (i = 1; i < NF; i++) if ($i == "of") {print $(i + 1); exit}}' <<< "$us")
        [[ "$tt" =~ ^[0-9a-f]{12}$ ]] || { say "REFUSE #$P PASS-BATCH line without a tail tree: $us"; exit 1; }
        if [ ! -e "$UD/batch-preflight-main-$tt" ]; then pf=$(BATCH_BRANCH=main UNION_DIR=$UD bash ${AM_PREFLIGHT:-/var/tmp/lane-nine/batch-preflight.sh} "$P" "$tt" 2>&1 </dev/null | tail -n 1)
          case "$pf" in BATCH-OK*) echo "$tt $(date +%s) first=#$P $pf" > "$UD/batch-preflight-main-$tt";;
            *) grep -l "^PASS-BATCH .* of $tt " "$UD"/[0-9a-f]* 2>/dev/null | xargs -r rm -f; echo "$tt $(date +%s) #$P ${pf:-preflight printed nothing}" >> "$UD/batch-revoked-main.txt"
               say "REFUSE #$P batch preflight: ${pf:-printed nothing}: batch $tt credits dropped and revoked, no prefix lands (the chain splits to singles)"; exit 1;; esac; fi; fi
      say "UNION-OK #$P merged tree ${CT:0:8} ($us)"
      if [ $CWTD = 1 ]; then cw=$(bash ${AM_DEFER_GATE:-/var/tmp/lane-nine/union-defer-gate.sh} "$P" "$H" --tree "$CT" 2>&1 | tail -n 1); case "$cw" in DEFER-OK*) say "$cw";; *) say "REFUSE #$P deferred checks: $cw"; exit 1;; esac; fi;;
    FOREIGN*) say "REFUSE #$P union PASS on merged tree ${CT:0:8} is for another PR (${us#FOREIGN }): no credit; this PR needs its own union"; exit 1;;
    PENDING*) say "REFUSE #$P union check pending on merged tree ${CT:0:8} (${us#PENDING })"; exit 1;;
    FAIL*) say "REFUSE #$P union check RED on merged tree ${CT:0:8} (${us#FAIL }); owner rebases"; exit 1;;
    # L6 3 Dec (XO 01:5x ruling (b), L9 review HIGH-2): with rr/MAIN-CHAIN-ON, union-chain.sh is main's ONLY union launcher;
    # this arm only waits for the chain. Without the flag (revert = rm the flag) it launches as before.
    *) if [ "$T" = main ] && [ -e $RR/MAIN-CHAIN-ON ]; then say "REFUSE #$P union check pending on the main chain (tree ${CT:0:8})"; exit 1; fi
       uo=$(UNION_G=/home/reviewer/src/sample_project6 bash /var/tmp/lane-nine/union-check.sh "$(git rev-parse "$C")" "$BF" "$H" "$P" 2>&1 | tail -n 1); say "REFUSE #$P union check launched on merged tree ${CT:0:8}: $uo"; exit 1;;
  esac
  fi   # L6 12 Dec (Captain via optimiser ~08:1xZ: UNION-SKIP): end of the USKIP=0 union path
else [ $USKIP = 1 ] || turn; say "TREE-EQ #$P head tree = merge result ${CT:0:8} (tested tree)"; fi
# Optimiser 12 Dec (Captain 07:5xZ "make the build train merge automatically again"; Captain 1a 06:36Z): GitHub CI is off and
# main's 3 required checks are accepted from any source. Post them for THIS head with the train's poster just before the
# merge. It posts all three or none (signer SIGN 0 at the head, the PR's own files read complete, a green T:rustfmt /
# T:flutter-analyze at this exact sha, or "not needed" by ci.yml's filters) and logs to ~/train-v3/ci-status-posts.jsonl.
# A refusal is a REFUSE for this pass (exit 1). Revert: this .bak, or AM_POSTER=off.
if [ "$T" = main ] && [ "${AM_POSTER:-on}" != off ]; then
  po=$(cd /tmp && timeout 1800 python3 ${AM_POSTER_BIN:-/home/reviewer/src/build-train/train/bin/ci-status-post.py} "$P" --post 2>&1 </dev/null); prc=$?
  [ $prc = 0 ] || { say "REFUSE #$P required-check poster: $(echo "$po" | tail -n 1 | cut -c1-200)"; exit 1; }
  say "POSTED #$P ${H:0:8} the 3 required checks (train poster)"
fi
if [ "$T" = main ]; then
  F=$(git diff --name-only $BF...$H | paste -sd,); o=$(bash $RR/merge-pinned.sh $P $H $BF "$F" 2>&1 </dev/null); m=$(echo "$o" | grep -oE '^MERGED b=[0-9a-f]{40}' | cut -d= -f2)
  # XO 2 Dec (#83758 waited 12 min): 'mergeable UNKNOWN' is GitHub still computing. When it is the ONLY bar failure, re-ask
  # up to 3 times, 20 s apart, in this pass. Any other failure (CONFLICTING, head moved, a check, main moved) stops at once.
  for ra in 1 2 3; do [ -z "$m" ] && grep -qx 'BAR-FAIL: mergeable UNKNOWN' <<< "$o" || break
    say "RE-ASK #$P mergeable UNKNOWN ($ra/3, 20 s)"; sleep ${L9_REASK_SECS:-20}
    o=$(bash $RR/merge-pinned.sh $P $H $BF "$F" 2>&1 </dev/null); m=$(echo "$o" | grep -oE '^MERGED b=[0-9a-f]{40}' | cut -d= -f2); done
else
  o=$(bash $RR/merge-int.sh $BF $P:$H 2>&1 </dev/null); m=$(echo "$o" | grep -oE '^DONE integration=[0-9a-f]{40}' | cut -d= -f2)
fi
[ -n "$m" ] || { say "STOP #$P merge step: $(echo "$o" | tail -n 3 | tr '\n' ' ' | cut -c1-240)"; exit 2; }
# L6 15 Dec (observer ruling): the post-merge fetch shares this clone with other fetchers; retry it, and read the landed
# tree from GitHub when the commit still is not local, so a lost ref race never stops a merge that landed.
for fi_ in 1 2 3 4 5; do git fetch -q origin "$T" 2>/dev/null && git cat-file -e "$m^{commit}" 2>/dev/null && break; sleep 2; done
MT=$(git rev-parse "$m^{tree}" 2>/dev/null || gh api "repos/ExampleOrg/sample_project/commits/$m" -q .commit.tree.sha 2>/dev/null)
[ "$MT" = "$CT" ] && say "AUTOMERGED #$P ${H:0:8} -> $T $m (tree = sim ${CT:0:8})" || { say "AUTOMERGED-TREE-DIFF #$P -> $m tree ${MT:0:8} != sim ${CT:0:8}"; exit 5; }
