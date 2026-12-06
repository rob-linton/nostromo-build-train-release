#!/bin/bash
# merge-batch2.sh: after batch 1 (#83278) is MERGED and every batch-2 member has all checks finished green at its head,
# full-bar merge 13312, 13263, 13313 (after auto-retarget to main), 13317, 13319 back to back; then tree check vs INT2.
cd /home/reviewer/src/sample_project6
declare -A H=([13312]=d09b9a3720e0de17022659c6f6440f6ae80f0f87 [13263]=291daabf9750a9b0591470f75507cf3caaca230b [13313]=a8842149 [13317]=996ba871885150fd57f58a573b31d101f025f4c8 [13319]=a8be5c8636b132b6e0c9b1f9e105a064a1961d74)
H[13313]=$(git rev-parse refs/l6/13313 2>/dev/null)
ORDER="13312 13263 13313 13317 13319"
st(){ gh pr view $1 --json state,headRefOid,baseRefName,statusCheckRollup -q '.state+" "+.headRefOid+" "+.baseRefName+" n="+([.statusCheckRollup[]]|length|tostring)+" pend="+([.statusCheckRollup[]|select(.status!="COMPLETED")]|length|tostring)+" bad="+([.statusCheckRollup[]|select(.status=="COMPLETED" and (.conclusion|IN("SUCCESS","SKIPPED","NEUTRAL")|not))]|length|tostring)' 2>/dev/null; }
for i in $(seq 1 150); do
  b1=$(gh pr view 13278 --json state -q .state 2>/dev/null); ready=1; line="$(date -u +%TZ) 13278=$b1"
  for p in $ORDER; do s=$(st $p); line="$line | $p ${s#OPEN }"; line=${line//${H[$p]}/${H[$p]:0:8}}
    case "$s" in "OPEN ${H[$p]} "*) ;; *) echo "$line"; echo "STOP: #$p state/head changed"; exit 3;; esac
    case "$s" in *" bad=0") ;; *) echo "$line"; echo "STOP: #$p red check"; exit 2;; esac
    case "$s" in *" pend=0 bad=0") n=${s#* n=}; n=${n%% *}; [ "$n" -gt 3 ] || ready=0;; *) ready=0;; esac
  done
  echo "$line" | cut -c1-400
  [ "$b1" = MERGED ] && [ $ready = 1 ] && break
  sleep 90
done
[ "$i" -ge 150 ] && { echo DEADLINE; exit 5; }
for p in $ORDER; do
  if [ $p = 13313 ]; then for j in $(seq 1 20); do bb=$(gh pr view 13313 --json baseRefName -q .baseRefName); [ "$bb" = main ] && break; sleep 15; done; [ "$bb" = main ] || { echo "STOP: #83313 not retargeted to main (base=$bb)"; exit 8; }; sleep 20; fi
  bash /var/tmp/example-lane/fullbar-merge.sh $p ${H[$p]} "$(cat /var/tmp/example-lane/rcpt-$p-${H[$p]:0:8}.txt)" 2>&1 | tail -n 4
  gh pr view $p --json state -q .state | grep -q MERGED || { echo "STOP: #$p not merged"; exit 6; }
  sleep 15
done
git fetch -q origin +main:refs/l6/main; M=$(git rev-parse refs/l6/main); echo "main now $M"
git diff --stat c3e8f4901e7ab04d4866f9f8208fe7b64b9a3c05 $M | tail -n 7
