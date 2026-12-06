#!/bin/bash
# push-refs.sh (L9, for L6's gate arm): push the PR head plus the CURRENT origin/main and origin/integration/ExampleOrg-agents
# from node_c's sample_project6 into a fleet host's ~/sample_project, every run (L6: a stale origin/main has bitten before).
#   push-refs.sh <worker_a|worker_b|...> <pr-head-sha> [<name>]   -> host refs: refs/l9/pr-<name>, refs/remotes/origin/{main,integration/ExampleOrg-agents}
# Prints the merge-base with integration, to pass explicitly. Key from SSM into a private agent; host pinned (bh.sh pin).
set -uo pipefail; umask 077; H="$1"; SHA="$2"; N="${3:-$2}"; D=/var/tmp/lane-fleet/$H; R=${PUSH_REPO:-/home/reviewer/src/sample_project6}
[ -s $D/known_hosts ] && [ -s $D/ip ] || { echo "STOP: pin $H first"; exit 1; }
git -C $R fetch -q origin main integration/ExampleOrg-agents || { echo "STOP: fetch failed"; exit 1; }
if SSH_AUTH_SOCK=/nonexistent/review/disabled-agent ssh-add -l >/dev/null 2>&1; then export SSH_AUTH_SOCK=/nonexistent/review/disabled-agent; unset SSH_AGENT_PID  # XO 2 Dec: shared agent
else
eval "$(ssh-agent -s)" >/dev/null; trap 'ssh-agent -k >/dev/null 2>&1' EXIT
python3 -I $/nonexistent/review/credential-helper-disabled get /example/disabled --out - 2>/dev/null | ssh-add -q - 2>/dev/null || { echo "STOP: key"; exit 1; }
fi
export GIT_SSH_COMMAND="ssh -o StrictHostKeyChecking=yes -o UserKnownHostsFile=$D/known_hosts -o BatchMode=yes"
git -C $R push -q -f builder@$(cat $D/ip):sample_project "$SHA:refs/l9/pr-$N" "refs/remotes/origin/main:refs/remotes/origin/main" \
  "refs/remotes/origin/integration/ExampleOrg-agents:refs/remotes/origin/integration/ExampleOrg-agents" || { echo "STOP: push failed"; exit 1; }
echo "PUSHED $H head=${SHA:0:10} main=$(git -C $R rev-parse --short=10 origin/main) integration=$(git -C $R rev-parse --short=10 origin/integration/ExampleOrg-agents)"
echo "MERGE-BASE $(git -C $R merge-base origin/integration/ExampleOrg-agents $SHA)"
