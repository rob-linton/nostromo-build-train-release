#!/bin/bash
# bh.sh (L9; L8's b2.sh generalised): reach a fleet host as builder, pinned from the console (no trust on first use).
#   bh.sh <host> pin <aws-profile> <instance-id>   |   bh.sh <host> run '<remote command>'   (host = buildnode_b | buildnode_c | node_d-buildnode_a [run only])
set -uo pipefail; set +x; umask 077
case " $* " in *" worker_c "*|*i-00000000000000000*) echo "REFUSE worker_c (i-00000000000000000) is TERMINATED by Captain order 2 Dec 21:36 AEDT: never started, stopped, pinned or reached; no third build machine unless the Captain directs it" >&2; exit 3;; esac   # L6 2 Dec (Captain order via XO)
case " $* " in *" worker_a "*|*i-00000000000000000*) echo "REFUSE worker_a (i-00000000000000000) is TERMINATED and its disk deleted by Captain order 15 Dec (via XO): never started, pinned or reached" >&2; exit 3;; esac   # L9 15 Dec
H="${1:?host}"; D=/var/tmp/lane-fleet/$H; mkdir -p "$D"; KH=$D/known_hosts; IPF=$D/ip; R=ap-southeast-2
KEY_SSM=/nottracked/example-observer/ssh-nostromo-build-node_c-0720c8b.txt
SSM=$/nonexistent/review/credential-helper-disabled
# L6 15 Dec (XO 01:0x AEDT; Captain 00:58/01:00/01:02 "that box is all yours"; MASTER_PLAN 2A): node_d-buildnode_a = node_d VM 9300, the
# offload runner (build-train train/bin/node_d-runner.conf: contact-489077@example.invalid, key ssh-node_d-buildnode_a, pinned known_hosts). No pin
# step: the IP and host key come from the pinned offload file; a missing or second 192.0.2.13 line STOPs. Its own key, so a
# per-call agent (the shared agent holds the node_c key), fed by a pipe, never a file. Unreachable = ssh rc 255 (fail closed).
F5=0; F5U=builder; if [ "$H" = node_d-buildnode_a ]; then F5=1
  # L6 15 Dec (L9 ask, XO "one list"): host, user, key name and known_hosts come from build-train train/bin/node_d-runner.conf
  # (NODE_D_SSH, NODE_D_KEY_SSM, NODE_D_KNOWN_HOSTS), read as text (never sourced); a missing or malformed value STOPs.
  CF=${NODE_D_CONF:-/home/reviewer/src/build-train/train/bin/node_d-runner.conf}
  cv() { sed -n "s/^$1=\([^[:space:]#]*\).*/\1/p" "$CF" 2>/dev/null | head -n 1; }
  F5S=$(cv NODE_D_SSH); KEY_SSM=$(cv NODE_D_KEY_SSM); F5K=$(cv NODE_D_KNOWN_HOSTS); F5U=${F5S%@*}; F5IP=${F5S#*@}
  [[ "$F5U" =~ ^[a-z][a-z0-9_-]*$ ]] && [[ "$F5IP" =~ ^[0-9]+\.[0-9]+\.[0-9]+\.[0-9]+$ ]] && [[ "$KEY_SSM" =~ ^/nottracked/[A-Za-z0-9/._-]+$ ]] && [ -r "$F5K" ] \
    || { echo "STOP: node_d-runner.conf ($CF) lacks a valid NODE_D_SSH / NODE_D_KEY_SSM / NODE_D_KNOWN_HOSTS"; exit 1; }
  [ "${2:-}" = run ] || { echo "STOP: node_d-buildnode_a has no pin step (pinned in NODE_D_KNOWN_HOSTS)"; exit 2; }
  grep -F "$F5IP ssh-0720c8b " "$F5K" | grep -E "^${F5IP//./\\.} ssh-0720c8b " > $KH.new 2>/dev/null; [ "$(wc -l < $KH.new)" = 1 ] || { rm -f $KH.new; echo "STOP: expected one pinned $F5IP 0720c8b line in $F5K"; exit 1; }
  mv -f $KH.new $KH; echo "$F5IP" > $IPF; fi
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
  if [ $F5 = 0 ] && { SSH_AUTH_SOCK=$SHA ssh-add -l >/dev/null 2>&1 || { bash /var/tmp/lane-fleet/build-agent-up.sh >/dev/null 2>&1 && SSH_AUTH_SOCK=$SHA ssh-add -l >/dev/null 2>&1; }; }; then
    export SSH_AUTH_SOCK=$SHA; unset SSH_AGENT_PID
  else
  eval "$(ssh-agent -s)" >/dev/null; trap 'ssh-agent -k >/dev/null 2>&1' EXIT
  python3 -I $SSM get $KEY_SSM --out - 2>/dev/null | ssh-add -q - 2>/dev/null || { echo "STOP: key not loaded from SSM"; exit 1; }
  fi
  ssh -o StrictHostKeyChecking=yes -o UserKnownHostsFile=$KH -o BatchMode=yes -o ConnectTimeout=20 "$F5U"@"$(cat $IPF)" "${3:?remote command}" ;;
*) echo "<host> pin <profile> <instance-id> | <host> run '<cmd>'"; exit 2 ;;
esac
