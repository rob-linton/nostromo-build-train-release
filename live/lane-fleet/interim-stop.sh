#!/bin/bash
# interim-stop.sh <worker_a|worker_b|worker_c> [--dry-run] [--cap-min N]: twin of interim-start.sh (Captain 2 Dec 12:42 AEDT).
#   1 put the host in rr/SLOTPICK-AVOID and its slots in rr/SLOT-EXCLUSIVE (no new row lands, a pinned launch is refused)
#   2 wait until no unfinished row is alive on it, at most --cap-min (default 120); at the cap each live row is stopped with
#     rr/ec2-stop-started.sh <tag> host-stop (TERM, then its grace) and the tags are printed for their lanes to relaunch
#   3 ec2 stop-instances (NEVER terminate), wait for stopped, read back state and the stop time (StateTransitionReason)
# --dry-run (or ISTOP_DRY=1): no change anywhere; prints the live rows and what each stage would do.
# Fixture seams: ISTOP_AWS, ISTOP_BH, ISTOP_RR, ISTOP_POLL_S.
set -uo pipefail
case " $* " in *" worker_c "*|*i-00000000000000000*) echo "REFUSE worker_c (i-00000000000000000) is TERMINATED by Captain order 2 Dec 21:36 AEDT: never started, stopped, pinned or reached; no third build machine unless the Captain directs it" >&2; exit 3;; esac   # L6 2 Dec (Captain order via XO)
H=${1:?host}; shift; DRY=${ISTOP_DRY:-0}; CAP=120
while [ $# -gt 0 ]; do case $1 in --dry-run) DRY=1;; --cap-min) CAP=$2; shift;; *) echo "bad arg $1"; exit 2;; esac; shift; done
AWS=${ISTOP_AWS:-aws}; BH=${ISTOP_BH:-/var/tmp/lane-fleet/bh.sh}; RR=${ISTOP_RR:-/var/tmp/example-lane/rr}; REG=ap-southeast-2; T0=$(date +%s)
case $H in
  worker_a) IID=i-00000000000000000; SL='h i j k p q r s x y z a b c d e f g';;
  worker_b) IID=i-00000000000000000; SL='l m n o t u v w 2 3 4 5 6 7 8 9 0 1 2b 2c 2d 2e 2f 2g 2h 2i 2j 2k 2l 2m 2n 2o';;
  worker_c) IID=i-00000000000000000; SL='3a 3b 3c 3d 3e 3f 3g 3h 3i 3j 3k 3l 3m 3n 3o 3p 3q 3r 3s 3t 3u 3v 3w 3x';;
  *) echo "usage: interim-stop.sh <worker_a|worker_b|worker_c> [--dry-run] [--cap-min N]"; exit 2;;
esac
ts() { echo "[$(date -u +%TZ)] +$(( ($(date +%s) - T0) / 60 ))m $*"; }
die() { ts "STOP: $*"; exit 1; }
live() { bash "$BH" "$H" run 'for f in ~/nostromo-*/detached/*.log; do [ -e "$f" ] || continue; t=$(basename $f .log); grep -q "DETACHED-END" $f && continue; [ "$(pgrep -fc -- "$t")" -gt 0 ] && echo $t; done; echo LIVE-READ-OK' 2>/dev/null; }
ts "STOP-HOST $H $IID (dry=$DRY, cap ${CAP} min)"
FL=${ISTOP_FL:-/var/tmp/lane-fleet}   # review MED c (XO GO): the same per-host lock as interim-start.sh
if [ "$DRY" != 1 ]; then mkdir -p "$FL/$H"; exec 6>"$FL/$H/.startstop.lock"; flock -n 6 || die "another interim-start/stop of $H holds $FL/$H/.startstop.lock"; fi
# 1
if [ "$DRY" = 1 ]; then ts "1 DRY would add $H to SLOTPICK-AVOID and slots ($SL) to SLOT-EXCLUSIVE"
else
  grep -qx "$H" "$RR/SLOTPICK-AVOID" 2>/dev/null || { cp -p "$RR/SLOTPICK-AVOID" "$RR/SLOTPICK-AVOID.new" 2>/dev/null || : > "$RR/SLOTPICK-AVOID.new"; echo "$H" >> "$RR/SLOTPICK-AVOID.new"; mv "$RR/SLOTPICK-AVOID.new" "$RR/SLOTPICK-AVOID"; }
  cp -p "$RR/SLOT-EXCLUSIVE" "$RR/SLOT-EXCLUSIVE.new" 2>/dev/null || : > "$RR/SLOT-EXCLUSIVE.new"
  for s in $SL; do awk -v s="$s" '$1 == s {f=1} END {exit !f}' "$RR/SLOT-EXCLUSIVE.new" || echo "$s $H-stopping-$(date -u +%Y%m%dT%H%MZ)" >> "$RR/SLOT-EXCLUSIVE.new"; done
  mv "$RR/SLOT-EXCLUSIVE.new" "$RR/SLOT-EXCLUSIVE"; ts "1 $H avoided for every row; its slots are exclusive (pinned launches refused)"
fi
# 2
cap=$(( T0 + CAP * 60 ))
while :; do
  r=$(live); grep -q LIVE-READ-OK <<< "$r" || { ts "2 host unreadable (ssh): cannot prove it is idle"; [ "$DRY" = 1 ] && break; sleep "${ISTOP_POLL_S:-120}"; [ $(date +%s) -ge $cap ] && die "unreadable at the cap: not stopping blind"; continue; }
  rows=$(grep -v LIVE-READ-OK <<< "$r" | grep .); n=$(grep -c . <<< "$rows")
  ts "2 live rows: $n${rows:+ ($(echo $rows))}"
  [ "$n" = 0 ] && break
  [ "$DRY" = 1 ] && { ts "2 DRY: would wait for these (cap ${CAP} min), then stop each still live with ec2-stop-started.sh"; break; }
  if [ $(date +%s) -ge $cap ]; then ts "2 CAP reached: stopping $n row(s); their lanes relaunch them elsewhere: $(echo $rows)"
    [ -n "${CAPPED:-}" ] && die "rows still live after the cap stop ($(echo $rows)): ec2-stop-started.sh refused or missed them; not stopping the instance (needs a human)"
    for t in $rows; do ts "2   $(bash "$RR/ec2-stop-started.sh" "$t" host-stop 2>&1 | tail -n 1 | cut -c1-120)"; done
    CAPPED=1; sleep "${ISTOP_GRACE_S:-190}"; continue; fi   # review HIGH 3: one stop round at the cap, then a final verdict
  sleep "${ISTOP_POLL_S:-120}"
done
# 3
if [ "$DRY" = 1 ]; then ts "3 DRY would: $AWS ec2 stop-instances --region $REG --instance-ids $IID (never terminate)"; exit 0; fi
$AWS ec2 stop-instances --region $REG --instance-ids $IID --output text >/dev/null || die "stop-instances failed"
$AWS ec2 wait instance-stopped --region $REG --instance-ids $IID || die "never reached stopped"
# XO 2 Dec ruling (A): associate the host's Elastic IP now, while stopped, so its next start keeps a fixed IP
eip=$($AWS ec2 describe-addresses --region $REG --filters "Name=tag:Name,Values=worker-${H#interim}" --query 'Addresses[0].[AllocationId,InstanceId,PublicIp]' --output text 2>&1) || { ts "3 WARN: describe-addresses failed: $eip"; eip=; }
read -r ealloc einst eip_ip <<< "$eip"
st2=$($AWS ec2 describe-instances --region $REG --instance-ids $IID --query 'Reservations[0].Instances[0].State.Name' --output text 2>&1)
[ "$st2" = stopped ] || { ts "3 WARN: state is '$st2', not stopped: EIP not associated"; ealloc=; }
if [[ "$ealloc" == eipalloc-* ]] && [ "$einst" != "$IID" ]; then
  $AWS ec2 associate-address --region $REG --allocation-id "$ealloc" --instance-id $IID --output text >/dev/null && ts "3 Elastic IP $eip_ip ($ealloc) associated while stopped: the next start must rewrite the IP-carrying files once (interim-start.sh, ISTART_REWRITE=all)" || ts "3 WARN: associate-address $ealloc failed"
elif [[ "$ealloc" == eipalloc-* ]]; then ts "3 Elastic IP $eip_ip already associated"; else ts "3 WARN: no Elastic IP tagged worker-${H#interim}"; fi
ts "3 $($AWS ec2 describe-instances --region $REG --instance-ids $IID --query 'Reservations[0].Instances[0].[State.Name,StateTransitionReason]' --output text)"
# XO 3 Dec: the signer skips a host with HOST-STOPPED-<host> (else every round refuses every PR on ssh rc=255): written only
# after the state read back "stopped"; interim-start.sh removes it once the host answers ssh.
SM=${ISTOP_SM:-/var/tmp/lane-nine}
if [ "$st2" = stopped ]; then echo "$H stopped $(date -u +%FT%TZ) by interim-stop.sh" > "$SM/HOST-STOPPED-$H.new" && mv "$SM/HOST-STOPPED-$H.new" "$SM/HOST-STOPPED-$H" \
  && ts "3 wrote $SM/HOST-STOPPED-$H (the signer skips $H until interim-start.sh removes it)" || ts "3 WARN: could not write $SM/HOST-STOPPED-$H"
else ts "3 WARN: state was '$st2', not stopped: HOST-STOPPED-$H not written"; fi
ts "STOPPED $H"
