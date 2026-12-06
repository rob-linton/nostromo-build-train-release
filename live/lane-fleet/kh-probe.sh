#!/bin/bash
# kh-probe.sh <known_hosts file> <ip>: one ssh -o StrictHostKeyChecking=yes probe as builder (L6 cond. 4). Key: the XO's shared agent
# (/run/user/<uid>/nostromo-build.agent, build-agent-up.sh) first, else a private agent loaded from SSM.
set -uo pipefail; KH=$1; IP=$2; SHA=/run/user/$(id -u)/nostromo-build.agent
if SSH_AUTH_SOCK=$SHA ssh-add -l >/dev/null 2>&1 || { bash /var/tmp/lane-fleet/build-agent-up.sh >/dev/null 2>&1 && SSH_AUTH_SOCK=$SHA ssh-add -l >/dev/null 2>&1; }; then
  export SSH_AUTH_SOCK=$SHA; unset SSH_AGENT_PID
else
  eval "$(ssh-agent -s)" >/dev/null; trap 'ssh-agent -k >/dev/null 2>&1' EXIT
  python3 -I $/nonexistent/review/credential-helper-disabled get /example/disabled --out - 2>/dev/null | ssh-add -q - 2>/dev/null || exit 1
fi
ssh -o StrictHostKeyChecking=yes -o UserKnownHostsFile="$KH" -o BatchMode=yes -o ConnectTimeout=20 builder@"$IP" true
