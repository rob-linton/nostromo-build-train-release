#!/bin/bash
# base-arm-par.sh <worker_a|worker_b> base-<sha8>:<sha40> <PR>   (L6 14 Dec, staged for L9's ARM-INHERITED v2; observer limit 18:07 AEDT)
# ONE base arm per base sha, re-running ONLY the gates that were red (integer rc != 0) in <PR>'s own arm, at the bare base sha
# (int tip, main tip or the PR's merge-base), so the signer can read a red PR-arm gate as inherited when the base is red too.
# Never per PR, never on a timer: a person launches it when a PR arm has reds and no base arm exists at that sha.
# Signer binding (stage-arminh): run log arm_worker/run-base-<sha8>-par.log with "base-<sha8> ARM base-<sha8> head=<sha8> ... host=..."
# and "base-<sha8> ARM-DONE base-<sha8> secs=N"; result arm_worker/l6-base-<sha8>-res-<host>-par.json (same rows: key, rc, tail).
# Refusals (nothing runs, exit 2): a malformed key or PR, sha8 != the first 8 of sha40, the sha not a commit here, a base arm
# already DONE at this sha8 (once per base sha), no res json for <PR>, the PR arm's selection missing on the host.
# BASEARM_DRY=1: every check and the gate list, then stop before anything is pushed or run (the self-test uses it).
set -u; HOSTN=${1:-}; KEY=${2:-}; PR=${3:-}
HA=${BASEARM_HA:-/var/tmp/example-lane/arm_worker}; GR=${BASEARM_GR:-/home/reviewer/src/sample_project6}
case $HOSTN in worker_a) IP=198.51.100.66;; worker_b) IP=198.51.100.194;; *) echo "BASE-ARM-REFUSED bad host '$HOSTN'"; exit 2;; esac
[[ "$KEY" =~ ^base-([0-9a-f]{8}):([0-9a-f]{40})$ ]] || { echo "ARM-KEY-REFUSED: not base-<sha8>:<sha40>; nothing run"; exit 2; }
s8=${BASH_REMATCH[1]}; S=${BASH_REMATCH[2]}; ID=base-$s8
[ "${S:0:8}" = "$s8" ] || { echo "ARM-KEY-REFUSED: sha8 $s8 is not the start of $S; nothing run"; exit 2; }
[[ "$PR" =~ ^[0-9]{1,7}$ ]] || { echo "BASE-ARM-REFUSED: PR '$PR' is not 1-7 digits; nothing run"; exit 2; }
git -C $GR cat-file -e "$S^{commit}" 2>/dev/null || { echo "BASE-ARM-REFUSED: $S is not a commit in $GR (fetch it first); nothing run"; exit 2; }
PL=$HA/run-$ID-par.log
if [ -e "$PL" ] && grep -qE "^$ID ARM-DONE $ID " "$PL"; then echo "BASE-ARM-REFUSED: a base arm is already DONE at $s8 ($PL); once per base sha"; exit 2; fi
RJ=$(ls -t $HA/l6-$PR-res-*-par.json 2>/dev/null | head -n 1)
[ -n "$RJ" ] || { echo "BASE-ARM-REFUSED: no arm result for #$PR in $HA; nothing run"; exit 2; }
# the red gates of the PR arm: integer rc != 0 (NOT-RUN / ARM-FAIL rows ran nothing, so there is nothing to compare); the dev-box
# L9:check-migration-order.sh row is not a host gate and is left out.
KB=$(python3 - "$RJ" <<'PY'
import json,sys,base64
d=json.load(open(sys.argv[1]))
k=[g['key'] for g in d if isinstance(g.get('rc'),int) and g['rc']!=0 and not g['key'].startswith('L9:')]
print(base64.b64encode(json.dumps(k).encode()).decode())
PY
) || { echo "BASE-ARM-REFUSED: $RJ unreadable"; exit 2; }
NK=$(python3 -c 'import json,sys,base64; print(len(json.loads(base64.b64decode(sys.argv[1]))))' "$KB")
[ "$NK" -gt 0 ] || { echo "BASE-ARM-NOTHING-RED #$PR ($RJ): no red gate, no base arm needed"; exit 0; }
echo "BASE-ARM-PLAN $ID sha=$S from=#$PR res=$(basename $RJ) red=$NK"
python3 -c 'import json,sys,base64; [print("BASE-ARM-GATE", k) for k in json.loads(base64.b64decode(sys.argv[1]))]' "$KB"
[ -n "${BASEARM_DRY:-}" ] && { echo "BASE-ARM-DRY stop before push"; exit 0; }
emit(){ if [ "$(readlink -f /proc/$$/fd/1)" = "$PL" ]; then cat; else tee -a "$PL"; fi; }
K=/var/tmp/build-train/ec2/known_hosts-interim; D=$(mktemp -d /dev/shm/l6k.XXXX); chmod 700 $D; trap 'find "$D" -type f -exec shred -u {} +; rmdir "$D"' EXIT
python3 /nonexistent/review/credential-helper-disabled get /example/disabled --out $D/k >/dev/null; chmod 600 $D/k
SSH="ssh -i $D/k -o UserKnownHostsFile=$K -o StrictHostKeyChecking=yes -o BatchMode=yes builder@$IP"
$SSH "cat > /var/tmp/l6-docsgate-exec-par.py" < /var/tmp/l6-docsgate-exec-par.py || { echo "PAR-EXEC-SHIP-FAIL" | emit; exit 3; }
out=$(PUSHREFS_BASE=integration bash /var/tmp/lane-fleet/push-refs.sh $( [ "$HOSTN" = worker_b ] && echo build-2604 || echo $HOSTN ) $S $ID 2>&1)
echo "$out" | grep -q '^PUSHED ' || { echo "$ID ARM-NOT-RUN push failed: $(echo "$out" | tail -n 2 | tr '\n' ' ') (relaunch)" | emit; rm -f $HA/l6-$ID-res-$HOSTN-par.json; exit 3; }
timeout 7200 $SSH "bash -s -- $ID $PR $KB" < ${BASEARM_REMOTE:-$HA/remote-base-arm-par.sh} | sed "s/^/$ID /" | emit
$SSH "cat /tmp/l6-$ID-res-par.json" > $HA/l6-$ID-res-$HOSTN-par.json 2>/dev/null || rm -f $HA/l6-$ID-res-$HOSTN-par.json
