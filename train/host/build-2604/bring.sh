#!/usr/bin/env bash
# bring.sh <instance-id>: from the fleet box, pin the new machine's host key and run setup.sh on it: root, builder, check. Safe to run again.
# The product's source goes over as a git push from this box, so the machine holds no GitHub credential.
set -euo pipefail
I=${1:?instance id}; H=build-2604; HERE=$(cd "$(dirname "$0")" && pwd); R=$(cd "$HERE/../../.." && pwd); F=/var/tmp/lane-fleet/$H; SRC=/home/reviewer/src/sample_project6
name=$(aws ec2 describe-instances --region ap-southeast-2 --instance-ids "$I" --query 'Reservations[0].Instances[0].Tags[?Key==`Name`]|[0].Value' --output text)
[ "$name" = nostromo-build-2604 ] || { echo "STOP: $I is '$name', not nostromo-build-2604" >&2; exit 1; }
# the console shows the host key a few minutes after the first start
for n in $(seq 1 20); do bash /var/tmp/lane-fleet/bh.sh $H pin default "$I" && break; [ "$n" -lt 20 ] || { echo "STOP: host key not pinned" >&2; exit 1; }; sleep 15; done
bash /var/tmp/lane-fleet/build-agent-up.sh >/dev/null 2>&1 || true
SSH_AUTH_SOCK=/nonexistent/review/disabled-agent$(id -u)/nostromo-build.agent; export SSH_AUTH_SOCK; IP=$(cat "$F/ip")
export GIT_SSH_COMMAND="ssh -o StrictHostKeyChecking=yes -o UserKnownHostsFile=$F/known_hosts -o BatchMode=yes -o ConnectTimeout=20 -o ServerAliveInterval=30"
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT; mkdir -p "$T/bring/host-tools"; cp "$HERE/setup.sh" "$T/bring/"
cp "$R"/live/host-worker_b/l6-tools/{setup-rampg,rampg-guard}.sh "$R/live/host-worker_b/locks/rustc-sem.sh" "$R/train/host/tmp-janitor.sh" "$T/bring/host-tools/"
[ ! -x ~/.local/bin/promtool ] || cp ~/.local/bin/promtool "$T/bring/host-tools/"
on() { local u=$1; shift; $GIT_SSH_COMMAND "$u@$IP" "$@"; }
send() { tar -C "$T" -cz bring | on "$1" 'rm -rf ~/bring && tar -xz'; }
send ubuntu; on ubuntu 'sudo bash ~/bring/setup.sh root'
# 26.04 mounts /tmp in memory; setup.sh masks that, which takes effect at the next boot
if on ubuntu 'findmnt -n /tmp' >/dev/null; then
  on ubuntu 'sudo systemctl reboot' || true; sleep 20
  for n in $(seq 1 40); do on ubuntu true 2>/dev/null && break; [ "$n" -lt 40 ] || { echo "STOP: no ssh after the reboot" >&2; exit 1; }; sleep 6; done
  ! on ubuntu 'findmnt -n /tmp' >/dev/null || { echo "STOP: /tmp is still in memory after the reboot" >&2; exit 1; }
fi
send builder; on builder 'git init -q ~/sample_project'
git -C $SRC fetch -q origin main integration/ExampleOrg-agents
git -C $SRC push -q "ssh://builder@$IP/home/builduser/sample_project" +origin/main:refs/remotes/origin/main +origin/integration/ExampleOrg-agents:refs/remotes/origin/integration/ExampleOrg-agents
on builder 'git -C ~/sample_project checkout -q --detach origin/main && bash ~/bring/setup.sh builder && bash ~/bring/setup.sh check'
