#!/bin/bash
# bh.sh (L9; L8's b2.sh generalised): reach a fleet host as builder, pinned from the console (no trust on first use).
#   bh.sh <host> pin <aws-profile> <instance-id>   |   bh.sh <host> run '<remote command>'   (host = buildnode_b | buildnode_c)
set -uo pipefail; set +x; umask 077
case " $* " in *" worker_c "*|*i-00000000000000000*) echo "REFUSE worker_c (i-00000000000000000) is TERMINATED by Captain order 2 Dec 21:36 AEDT: never started, stopped, pinned or reached; no third build machine unless the Captain directs it" >&2; exit 3;; esac   # L6 2 Dec (Captain order via XO)
H="${1:?host}"; D=/var/tmp/lane-fleet/$H; mkdir -p "$D"; KH=$D/known_hosts; IPF=$D/ip; R=ap-southeast-2
KEY_SSM=/nottracked/example-observer/ssh-nostromo-build-node_c-0720c8b.txt
SSM=$/nonexistent/review/credential-helper-disabled
case "${2:-}" in
pin)
  P="${3:?profile}"; I="${4:?instance id}"
  IP=$(aws ec2 describe-instances --profile "$P" --region $R --instance-ids "$I" --query 'Reservations[0].Instances[0].PublicIpAddress' --output text)
  [[ "$IP" =~ ^[0-9.]+$ ]] || { echo "STOP: no public IP for $I"; exit 1; }
  aws ec2 get-console-output --profile "$P" --region $R --instance-id "$I" --latest --output text --query Output 2>/dev/null \
    | sed -n '/BEGIN SSH HOST KEY KEYS/,/END SSH HOST KEY KEYS/p' | grep -E '^ssh-0720c8b ' | awk '{print $1, $2}' | sort -u > $D/console-0720c8b
  [ "$(wc -l < $D/console-0720c8b)" = 1 ] || { echo "STOP: expected one 0720c8b key in the console output, got $(wc -l < $D/console-0720c8b)"; exit 1; }
  echo "$IP $(cat $D/console-0720c8b)" > $KH; echo "$IP" > $IPF
  S=$(ssh-keyscan -T 15 -t 0720c8b "$IP" 2>/dev/null | grep -v '^#' | awk '{print $2, $3}' | sort -u)
  echo "PIN $H ip=$IP $(ssh-keygen -lf $KH | awk '{print $2}')"
  [ "$S" = "$(cat $D/console-0720c8b)" ] && echo "KEYSCAN MATCH" || { echo "STOP: ssh-keyscan differs from the console key"; exit 1; } ;;
run)
  [ -s $KH ] && [ -s $IPF ] || { echo "STOP: pin first"; exit 1; }
  SHA=/run/user/$(id -u)/nostromo-build.agent   # XO 2 Dec: shared agent (build-agent-up.sh); per-call agent only as fallback
  if SSH_AUTH_SOCK=$SHA ssh-add -l >/dev/null 2>&1 || { bash /var/tmp/lane-fleet/build-agent-up.sh >/dev/null 2>&1 && SSH_AUTH_SOCK=$SHA ssh-add -l >/dev/null 2>&1; }; then
    export SSH_AUTH_SOCK=$SHA; unset SSH_AGENT_PID
  else
  eval "$(ssh-agent -s)" >/dev/null; trap 'ssh-agent -k >/dev/null 2>&1' EXIT
  python3 -I $SSM get $KEY_SSM --out - 2>/dev/null | ssh-add -q - 2>/dev/null || { echo "STOP: key not loaded from SSM"; exit 1; }
  fi
  ssh -o StrictHostKeyChecking=yes -o UserKnownHostsFile=$KH -o BatchMode=yes -o ConnectTimeout=20 builder@"$(cat $IPF)" "${3:?remote command}" ;;
*) echo "<host> pin <profile> <instance-id> | <host> run '<cmd>'"; exit 2 ;;
esac
