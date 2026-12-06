#!/bin/bash
# L6 1 Dec (XO): standing pre-proofs. Every 5 min read origin main and integration; on a move, build a scratch commit
# L6 2 Dec 18:3xZ (XO ruling 05:17): a STARTED pre-proof is never stopped; pp-pred.sh cancels only QUEUED predecessors and holds the launch (no state line) while one runs. Test: test-pp-pred.sh. Backup .bak-nostop. 2 Dec 20:2xZ (XO M1/M3): int-chat goes through pp-pred; pp-pred drops a DEAD predecessor (idle 30 min AND no live process). Backup .bak-dead.
# L6 2 Dec 14:55Z (XO 01:51 via L9): pre-proofs pick from worker_a cold slots (L6_PP_SLOTS, default "b d e f i") to warm them.
# L6 1 Dec 15:4xZ (L9 disk-cause ruling #66): pre-proofs pick heavy slots only (SLOTPICK_HEAVY=1: g a c / 0 1 n); L6_PP_SLOTS overrides.
# (tip + only #85094's 3 nextest harness files) in its own worktree, push it to PR/l6-<kind>-preproof, and launch
# queue-X-cut33pp.sh (api 13 features + every sampleci-* crate + sampleci-inference serial + doctests) on a picked worker_b slot;
# integration also gets the full chat suite. Prints one LAUNCH line per move and exits after 115 min (re-arm).
# L6 2 Dec 17:3xZ (L9 handoff item 2): an empty slotpick is NOPICK: no launch, no tag, no state line (retries next round); slotpick stderr kept (XO).
# L6 2 Dec 13:3xZ (L9 sar: worker_b over-full, worker_a idle): slotpick picks across BOTH hosts (no letters), and a
# new launch first cancels the previous head's pre-proofs of that kind that are still QUEUED (ec2-cancel-queued.sh
# refuses a started job). Last tags per kind in rr/pp-loop.last-<kind>.
set -u; R=/home/reviewer/src/sample_project6; RR=/var/tmp/example-lane/rr; ST=$RR/pp-loop.state; touch $ST
I2="n o t u v w 2 3 4 5 6 7 8 9 0 1 2b 2c 2d 2e 2f 2g"; end=$(( $(date +%s) + 6900 ))
H94=$(git -C $R rev-parse refs/remotes/pr/85094)
while [ $(date +%s) -lt $end ]; do
 for kind in main int; do
  case $kind in main) ref=refs/heads/main; br=PR/l6-cut33-preproof; tag=cut33pp; W=/var/tmp/l6-cut33pp;; int) ref=refs/heads/integration/ExampleOrg-agents; br=PR/l6-int-preproof; tag=intpp; W=/var/tmp/l6-intpp;; esac
  tip=$(git -C $R ls-remote origin $ref | cut -f1); [ ${#tip} = 40 ] || continue
  grep -qx "$kind $tip" $ST && continue
  # L6 1 Dec (XO, observer 04:53): a backend pre-proof only when a file it builds or reads changed since the last tip whose
  # proof finished or is running (rr/pp-loop.proved-<kind>), per rr/pp-need.py; DOCLINKS tips get the doc-link tests only.
  PV=$RR/pp-loop.proved-$kind; DOBACK=1; X=""; L=$RR/pp-loop.last-$kind; PVC=$RR/pp-loop.chatproved-$kind  # review HIGH-1: never reuse another kind's X/L
  if [ -s $PV ]; then nr=$(python3 $RR/pp-need.py $R "$(cat $PV)" $tip 2>&1); nrc=$?; nr=$(echo "$nr" | tail -n 1); else nr="no proved tip on record"; nrc=0; fi
  case $nrc in
    1) DOBACK=0; echo "$(date -u +%H:%MZ) SKIP $kind tip=${tip:0:8} since proved $(cut -c1-8 $PV): $nr";;
    3) DOBACK=0; if grep -qx "$tip" $RR/pp-loop.doclinks-$kind 2>/dev/null; then echo "$(date -u +%H:%MZ) DOCLINKS-DONE $kind tip=${tip:0:8} (launched in an earlier round)"; else o=$(cd $RR && env -u L6_SLOT bash queue-X-doclinks.sh $tip ${tag}links); echo "$(date -u +%H:%MZ) DOCLINKS $kind tip=${tip:0:8} ($nr): $o"; t=$(echo "$o" | grep -oE '^[^ ]+ DETACHED-LAUNCH rc=0' | cut -d' ' -f1); [ -n "$t" ] && { echo $t >> $RR/tags-interim.txt; echo $tip >> $RR/pp-loop.doclinks-$kind; }; fi;;
    *) echo "$(date -u +%H:%MZ) PROOF-NEEDED $kind tip=${tip:0:8} rc=$nrc: $nr";;
  esac
  if [ $DOBACK = 1 ]; then
  # L6 2 Dec (XO ruling 05:17): a STARTED pre-proof runs to its end. Settle predecessors first: ended dropped, queued
  # cancelled; one still running holds this launch (no state line, so the next round retries at the then-newest tip).
  pp=$(bash $RR/pp-pred.sh $RR/pp-loop.last-$kind); prc=$?; [ -n "$pp" ] && echo "$pp" | sed "s/^/$(date -u +%H:%MZ) /"
  [ $prc != 0 ] && { echo "$(date -u +%H:%MZ) HOLD-RUNNING $kind tip=${tip:0:8}: a started pre-proof runs to its end (pp-pred.sh rc=$prc); retry next round"; continue; }
  [ -d $W ] || git -C $R worktree add -q --detach $W $tip
  ( set -e; cd $W; git fetch -q origin $tip; git checkout -q --detach $tip; git checkout -q $H94 -- scripts/nextest-lanes.sh scripts/nextest-slot-wrapper.sh backend/.config/nextest.toml
    git -c user.name=L6 -c user.email=l6@nostromo.invalid commit -q -m "scratch(l6): $kind pre-proof harness at ${tip:0:8} plus #85094's nextest harness files (not for merge)"
    git push -q -f origin HEAD:refs/heads/$br >/dev/null 2>&1 ) || { echo "$(date -u +%H:%MZ) SCRATCH-FAIL $kind ${tip:0:8}"; continue; }
  X=$(git -C $W rev-parse HEAD); cd $RR
  s=$(SLOTPICK_HEAVY=1 bash slotpick.sh ${L6_PP_SLOTS:-} </dev/null); [ -n "$s" ] || { echo "$(date -u +%H:%MZ) NOPICK $kind tip=${tip:0:8} (slotpick printed nothing; retry next round)"; continue; }; o=$(L6_SLOT=$s L6_PPTAG=$tag bash queue-X-cut33pp.sh $X); echo "$(date -u +%H:%MZ) LAUNCH $kind tip=${tip:0:8} $o"; echo "$o" | grep -q "DETACHED-LAUNCH rc=0" || { echo "$(date -u +%H:%MZ) LAUNCH-FAIL $kind tip=${tip:0:8}: not recorded, retry next round"; continue; }; echo "$tag-${X:0:8}-$s" >> tags-interim.txt; echo "$tag-${X:0:8}-$s" >> $L; echo $tip > $PV.new && mv $PV.new $PV
  fi
  # int chat suite: on the backend proof's scratch commit when that launched; else on the tip itself, only when chat/,
  # packages/ or a pubspec changed since the last chat proof (rr/pp-loop.chatproved-int; falls back to the proved tip).
  cd $RR; o=""; CX=$X; if [ $kind = int ] && [ -z "$X" ]; then b=$(cat $PVC 2>/dev/null || cat $PV 2>/dev/null); if [ -z "$b" ] || git -C $R diff --name-only "$b" $tip 2>/dev/null | grep -qE '^(chat|packages)/|pubspec\.(yaml|lock)$'; then CX=$tip; else echo "$(date -u +%H:%MZ) SKIP int-chat tip=${tip:0:8}: no chat/packages change since ${b:0:8}"; fi; fi
  # XO 2 Dec (M3): intpp-chat is a proof under the same ruling. With no backend launch this round, settle predecessors first
  # (a backend launch this round already did); a running one holds the chat launch and the tip retries next round.
  if [ $kind = int ] && [ -n "$CX" ] && [ -z "$X" ]; then pp=$(PP_CANCEL_ONLY=intppchat- bash $RR/pp-pred.sh $RR/pp-loop.last-$kind); prc=$?; [ -n "$pp" ] && echo "$pp" | sed "s/^/$(date -u +%H:%MZ) /"; [ $prc != 0 ] && { echo "$(date -u +%H:%MZ) HOLD-RUNNING int-chat tip=${tip:0:8}: pp-pred.sh $RR/pp-loop.last-$kind rc=$prc (int-chat waits)"; continue; }; fi
  if [ $kind = int ] && [ -n "$CX" ]; then s=$(SLOTPICK_HEAVY=1 bash slotpick.sh ${L6_PP_SLOTS:-} </dev/null); if [ -z "$s" ]; then echo "$(date -u +%H:%MZ) NOPICK int-chat tip=${tip:0:8}"; [ -z "$X" ] && continue; else o=$(L6_SLOT=$s L6_CHATTAG=intppchat bash queue-X-chatfull.sh $CX); echo "$(date -u +%H:%MZ) LAUNCH int-chat $o"; if echo "$o" | grep -q "DETACHED-LAUNCH rc=0"; then echo "intppchat-${CX:0:8}-$s" >> tags-interim.txt; echo "intppchat-${CX:0:8}-$s" >> $L; elif [ -z "$X" ]; then echo "$(date -u +%H:%MZ) LAUNCH-FAIL int-chat tip=${tip:0:8}: retry next round"; continue; fi; fi; fi; [ $kind = int ] && [ -n "$CX" ] && echo "$o" | grep -q "DETACHED-LAUNCH rc=0" && { echo $tip > $PVC.new && mv $PVC.new $PVC; }
  echo "$kind $tip" >> $ST
 done; sleep 300; done; echo PP-LOOP-CAP
