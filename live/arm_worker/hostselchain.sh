#!/bin/bash
# L6: run the select arm on a build host. vecrow/<PR> (one slot-l vec tag, must carry the head sha8) skips check-vector-security-suites.sh in that arm (XO GO 1 Dec). args: <worker_a|worker_b> name:sha ... . check-required-contexts-are-produced runs on node_c (needs gh) when selected.
set -u; HOSTN=$1; shift
case $HOSTN in worker_a) IP=198.51.100.66;; worker_b) IP=198.51.100.118;; *) echo "bad host"; exit 2;; esac
K=/var/tmp/build-train/ec2/known_hosts-interim; D=$(mktemp -d /dev/shm/l6k.XXXX); chmod 700 $D; trap 'find "$D" -type f -exec shred -u {} +; rmdir "$D"' EXIT
python3 /nonexistent/review/credential-helper-disabled get /example/disabled --out $D/k >/dev/null; chmod 600 $D/k
S="ssh -i $D/k -o UserKnownHostsFile=$K -o StrictHostKeyChecking=yes -o BatchMode=yes builder@$IP"
for a in "$@"; do n=${a%%:*}; h=${a#*:}
  GR=/home/reviewer/src/sample_project6; git -C $GR cat-file -e $h^{commit} 2>/dev/null || git -C $GR fetch -q origin +pull/$n/head:refs/l6/pr$n 2>/dev/null; git -C $GR cat-file -e $h^{commit} 2>/dev/null || git -C $GR fetch -q origin $h 2>/dev/null; git -C $GR cat-file -e $h^{commit} 2>/dev/null || { echo "$n PUSH-FAIL: head $h not fetchable"; continue; }
  out=$(bash /var/tmp/lane-fleet/push-refs.sh $HOSTN $h $n 2>&1); mb=$(echo "$out" | grep -oE '^MERGE-BASE [0-9a-f]{40}' | cut -d' ' -f2)
  [ -n "$mb" ] || { echo "$n PUSH-FAIL: $(echo "$out" | tail -n 2)"; continue; }
  vr=; [ -s /var/tmp/example-lane/arm_worker/vecrow/$n ] && vr=$(head -n 1 /var/tmp/example-lane/arm_worker/vecrow/$n | tr -dc 'a-z0-9-')  # XO 1 Dec: vec suite graded by the slot-l row
  case "$vr" in "") ;; *-${h:0:8}-l) ;; *) echo "$n VECROW-IGNORED $vr (not slot l at ${h:0:8}): vec suite stays in the arm"; vr=;; esac
  timeout 3600 $S "bash -s -- $n $mb $vr" < /var/tmp/example-lane/arm_worker/remote-arm.sh | sed "s/^/$n /"
  $S "cat /tmp/l6-$n-res.json" > /var/tmp/example-lane/arm_worker/l6-$n-res-$HOSTN.json 2>/dev/null
done
echo "HOST-CHAIN-DONE $(date -u +%H:%MZ)"
