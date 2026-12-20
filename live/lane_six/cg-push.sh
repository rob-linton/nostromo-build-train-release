#!/bin/bash
# cg-push.sh <head40>: L6 20 Dec (observer 17:57 ruling, L9 setup): feed worker_b's cleangates bare repo by PUSH from the fleet box.
# Pushes <head40> -> refs/l9rev/h-<h8> and the CURRENT main sha (git ls-remote) -> refs/l9rev/mainnow into
# builder@worker_b:/home/builduser/cleangates/repo.git. The key stays in the fleet box's agent (push-refs.sh method); nothing
# goes onto the host. Also pushes main -> refs/remotes/origin/main and integration -> refs/remotes/origin/integration/ExampleOrg-agents
# (the fleet r.git has both; check-preview-manual-hold.sh merge-bases against origin/main and gave NO DATA rc=2 without it). Shas are fetched into sample_project6 refs/l2sim/* only (never a hand fetch of main). Prints CG-PUSHED.
set -uo pipefail; umask 077
H40="${1:?head40}"; [[ "$H40" =~ ^[0-9a-f]{40}$ ]] || { echo "STOP: need a 40-hex head"; exit 2; }
R=/home/reviewer/src/sample_project6; D=/var/tmp/lane-fleet/build-2604; LOG=/var/tmp/l6-cg/push.log; mkdir -p /var/tmp/l6-cg
[ -s $D/known_hosts ] && [ -s $D/ip ] || { echo "STOP: worker_b not pinned ($D)"; exit 1; }
M=$(timeout 60 git -C $R ls-remote origin refs/heads/main | cut -f1); [[ "$M" =~ ^[0-9a-f]{40}$ ]] || { echo "STOP: ls-remote main failed"; exit 1; }
I=$(timeout 60 git -C $R ls-remote origin refs/heads/integration/ExampleOrg-agents | cut -f1); [[ "$I" =~ ^[0-9a-f]{40}$ ]] || { echo "STOP: ls-remote integration failed"; exit 1; }
for s in "$H40" "$M" "$I"; do git -C $R cat-file -e "$s^{commit}" 2>/dev/null || timeout 300 git -C $R fetch -q origin "$s:refs/l2sim/cg-${s:0:12}" 2>/dev/null
  git -C $R cat-file -e "$s^{commit}" 2>/dev/null || { echo "STOP: $s not fetchable"; exit 1; }; done
if SSH_AUTH_SOCK=/nonexistent/review/disabled-agent ssh-add -l >/dev/null 2>&1; then export SSH_AUTH_SOCK=/nonexistent/review/disabled-agent; unset SSH_AGENT_PID
else eval "$(ssh-agent -s)" >/dev/null; trap 'ssh-agent -k >/dev/null 2>&1' EXIT
  python3 -I $/nonexistent/review/credential-helper-disabled get /example/disabled --out - 2>/dev/null | ssh-add -q - 2>/dev/null || { echo "STOP: key"; exit 1; }
fi
export GIT_SSH_COMMAND="ssh -o StrictHostKeyChecking=yes -o UserKnownHostsFile=$D/known_hosts -o BatchMode=yes"
exec 8>"$D/.cg-push.lock"; flock -w 600 8 || { echo "STOP: cg push lock busy"; exit 1; }
timeout 600 git -C $R push -q -f "builder@$(cat $D/ip):/home/builduser/cleangates/repo.git" "$H40:refs/l9rev/h-${H40:0:8}" "$M:refs/l9rev/mainnow" "$M:refs/remotes/origin/main" "$I:refs/remotes/origin/integration/ExampleOrg-agents" 2>/var/tmp/l6-cg/push.err; r=$?
echo "$(date -u +%FT%TZ) head=$H40 mainnow=$M integration=$I rc=$r" >> $LOG
[ $r = 0 ] || { echo "STOP: push rc=$r: $(head -n 2 /var/tmp/l6-cg/push.err | tr '\n' ' ')"; exit 1; }
echo "CG-PUSHED head=$H40 mainnow=$M integration=$I"
