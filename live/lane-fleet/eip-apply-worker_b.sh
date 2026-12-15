#!/bin/bash
# eip-apply-worker_b.sh [--apply]  (L9 15 Dec, optimiser ask: worker_b public 198.51.100.142 -> Elastic IP 198.51.100.14, eipalloc-00000000000000000)
# Run ONLY after the optimiser confirms the EIP is attached. Default DRY. Pass 1: repoint-ip.sh (12 /var/tmp files + known_hosts-interim
# line, console-pinned key). Pass 2: the 11 build-train/live copies (rr x6, arm_worker x3, build-train-gen1/ec2 env x2), same cp/sed/bash -n/mv.
# Pass 3: lane-fleet/worker_b ip + known_hosts first field (same instance, same pinned host key; no keyscan, no re-pin). Revert: mv each <f>.bak-eip-20261215 back.
set -u; O=198.51.100.142; N=198.51.100.14; TAG=eip-20261215; AP=${1:-}; oe=${O//./\\.}
# EXCLUDE_L6=1: L6 installs its own rr/ + arm_worker/ copies (both trees); only env + known_hosts + lane-fleet here.
[ "${EXCLUDE_L6:-0}" = 1 ] && export REPOINT_FILES="build-train/ec2/env-worker_b.sh build-train/ec2/env.sh"
REPOINT_HOST=worker_b bash /var/tmp/lane-fleet/repoint-ip.sh $O $N $TAG $AP || { echo "PASS1 FAILED rc=$?"; exit 3; }
L=/home/reviewer/src/build-train/live
for f in rr/rcmd-l6.sh rr/queueprobe.sh rr/ssh-interim.sh rr/hostsar.sh rr/poll-detached.sh rr/ec2-cancel-queued.sh \
         arm_worker/hostselchain-par-l9.sh arm_worker/hostselchain.sh arm_worker/hostselchain-par.sh \
         build-train-gen1/ec2/env-worker_b.sh build-train-gen1/ec2/env.sh; do
  [ "${EXCLUDE_L6:-0}" = 1 ] && case $f in rr/*|arm_worker/*) echo "  excluded live/$f (L6 installs)"; continue;; esac
  p=$L/$f; [ -f "$p" ] || { echo "MISSING $p"; exit 3; }
  grep -q "$oe" "$p" || { echo "  skip $f (no $O)"; continue; }
  c=$(dirname "$p")/.$(basename "$p").repoint; cp -p "$p" "$c"; sed -i "s/\b$oe\b/$N/g" "$c"
  bash -n "$c" || { echo "SYNTAX $p"; rm -f "$c"; exit 3; }
  grep -q "$oe" "$c" && { echo "LEFT $p"; rm -f "$c"; exit 3; }
  echo "  live/$f: $(grep -c "$oe" "$p") line(s) -> $N"
  if [ "$AP" = --apply ]; then cp -p "$p" "$p.bak-$TAG" && mv "$c" "$p" && echo "APPLIED live/$f"; else rm -f "$c"; fi
done
I2=/var/tmp/lane-fleet/worker_b
awk -v o=$O 'NR==1 && $1==o {ok=1} END {exit !ok}' $I2/known_hosts || { echo "lane-fleet/worker_b/known_hosts line 1 is not $O"; exit 3; }
if [ "$AP" = --apply ]; then
  for f in ip known_hosts; do cp -p $I2/$f $I2/$f.bak-$TAG; done
  awk -v o=$O -v n=$N '$1==o {$1=n} {print}' $I2/known_hosts > $I2/.kh.new && chmod --reference=$I2/known_hosts $I2/.kh.new && mv $I2/.kh.new $I2/known_hosts
  echo $N > $I2/.ip.new && mv $I2/.ip.new $I2/ip; echo "APPLIED lane-fleet/worker_b ip=$(cat $I2/ip) kh=$(cut -c1-40 $I2/known_hosts)"
else echo "  lane-fleet/worker_b: ip + known_hosts first field $O -> $N (same pinned key; read back with bh.sh worker_b run)"; fi
