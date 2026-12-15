#!/bin/bash
# L9 copy (XO post-merge arm ruling): args may be <name>:<head>:<base40>; a given base is the arm's diff base (e.g. a merge
# commit's first parent), else push-refs' merge-base with integration as before. Results: l6-<name>-res-<host>-par.json.
# L6 1 Dec PARALLEL variant (XO lever 6; exec /var/tmp/l6-docsgate-exec-par.py shipped each run; res -> l6-<n>-res-<host>-par.json). run the select arm on a build host. vecrow/<PR> (one slot-l vec tag, must carry the head sha8) skips check-vector-security-suites.sh in that arm (XO GO 1 Dec). args: <worker_a|worker_b> name:sha ... . check-required-contexts-are-produced runs on node_c (needs gh) when selected.
set -u; HOSTN=$1; shift
# Captain 2 Dec 12:24 AEDT: worker_c is being stopped; while rr/SLOTPICK-AVOID names a host, no arm launches there
grep -qx "$HOSTN" /var/tmp/example-lane/rr/SLOTPICK-AVOID 2>/dev/null && { echo "HOST-AVOIDED $HOSTN is in rr/SLOTPICK-AVOID (worker_c stop): use worker_a or worker_b"; exit 2; }
case $HOSTN in worker_a) IP=198.51.100.66;; worker_b) IP=198.51.100.118;; worker_c) echo "worker_c TERMINATED (Captain 2 Dec 21:36 AEDT): no third build host"; exit 3;; *) echo "bad host"; exit 2;; esac
K=/var/tmp/build-train/ec2/known_hosts-interim; [ $HOSTN = worker_c ] && K=/var/tmp/lane-fleet/worker_c/known_hosts; D=$(mktemp -d /dev/shm/l6k.XXXX); chmod 700 $D; trap 'find "$D" -type f -exec shred -u {} +; rmdir "$D"' EXIT
python3 /nonexistent/review/credential-helper-disabled get /example/disabled --out $D/k >/dev/null; chmod 600 $D/k
S="ssh -i $D/k -o UserKnownHostsFile=$K -o StrictHostKeyChecking=yes -o BatchMode=yes builder@$IP"
$S "cat > /var/tmp/l6-docsgate-exec-par.py" < /var/tmp/l6-docsgate-exec-par.py || { echo "PAR-EXEC-SHIP-FAIL"; exit 3; }
for a in "$@"; do n=${a%%:*}; h=${a#*:}; XB=; case $h in *:*) XB=${h#*:}; h=${h%%:*};; esac
  GR=/home/reviewer/src/sample_project6; git -C $GR cat-file -e $h^{commit} 2>/dev/null || git -C $GR fetch -q origin +pull/$n/head:refs/l6/pr$n 2>/dev/null; git -C $GR cat-file -e $h^{commit} 2>/dev/null || git -C $GR fetch -q origin $h 2>/dev/null; git -C $GR cat-file -e $h^{commit} 2>/dev/null || { echo "$n PUSH-FAIL: head $h not fetchable"; continue; }
  out=$(bash /var/tmp/lane-fleet/push-refs.sh $HOSTN $h $n 2>&1); mb=$(echo "$out" | grep -oE '^MERGE-BASE [0-9a-f]{40}' | cut -d' ' -f2)
  [ -n "$mb" ] && [ -n "$XB" ] && mb=$XB
  # Build-train optimiser 12 Dec (observer + XO, the int arm chain): as hostselchain-par.sh, the ref push-refs.sh took that merge-base
  # against ("base=<ref>") goes to the arm as L6_ARM_BASEREF (env, safe chars only); the host selector then reads local-gates.tsv from
  # that base tip when it carries #86274 and the PR leaves the tsv alone, else the head's (one NARROW-BASE-TSV line says which, and why).
  # NOT when an explicit diff base was given (<name>:<head>:<base40>, the post-merge arm): that arm keeps today's head tsv exactly.
  bref=; [ -z "$XB" ] && bref=$(echo "$out" | grep -oE '^MERGE-BASE [0-9a-f]{40} base=origin/[A-Za-z0-9._/-]+$' | head -n 1 | sed 's/^.* base=//'); case "$bref" in *..*) bref=;; esac
  # XO 3 Dec: a push that STOPs leaves the arm NOT-RUN (relaunch), never silent; the stale result of an earlier run is removed
  [ -n "$mb" ] || { echo "$n PUSH-FAIL: $(echo "$out" | tail -n 2)"; echo "$n ARM-NOT-RUN push-fail head=${h:0:12}: relaunch ($(cat /var/tmp/lane-fleet/push-notrun/$n-$HOSTN 2>/dev/null))"
    rm -f /var/tmp/example-lane/arm_worker/l6-$n-res-$HOSTN-par.json; continue; }
  vr=; [ -s /var/tmp/example-lane/arm_worker/vecrow/$n ] && vr=$(head -n 1 /var/tmp/example-lane/arm_worker/vecrow/$n | tr -dc 'a-z0-9-')  # XO 1 Dec: vec suite graded by the slot-l row
  case "$vr" in "") ;; *-${h:0:8}-l) ;; *) echo "$n VECROW-IGNORED $vr (not slot l at ${h:0:8}): vec suite stays in the arm"; vr=;; esac
  timeout 3600 $S "${bref:+L6_ARM_BASEREF=$bref }bash -s -- $n $mb $vr" < /var/tmp/example-lane/arm_worker/remote-arm-par.sh | sed "s/^/$n /"
  $S "cat /tmp/l6-$n-res-par.json" > /var/tmp/example-lane/arm_worker/l6-$n-res-$HOSTN-par.json 2>/dev/null
done
echo "HOST-CHAIN-DONE $(date -u +%H:%MZ)"
