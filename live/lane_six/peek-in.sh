#!/bin/bash
# peek-in.sh <tag> (L6 8 Dec): read-only; lists the step labels in the row input file <tag>.in on its host (from poll-detached.sh)
set -eu; tag=$1; n=${2:-30}
case "${tag##*-}" in 3[a-x]) echo "REFUSE worker_c (i-00000000000000000) is TERMINATED by Captain order 2 Dec 21:36 AEDT: no row is queued, moved, started or read there; no third build machine unless the Captain directs it" >&2; exit 3;; h|i|j|k|p|q|r|s|x|y|z|a|b|c|d|e|f|g|1b|1c|1d|1e) HOST=contact-317ae6@example.invalid; KH=/var/tmp/build-train/ec2/known_hosts-interim;; l|m|n|o|t|u|v|w|2|3|4|5|6|7|8|9|0|1|2b|2c|2d|2e|2f|2g) HOST=contact-218424@example.invalid; KH=/var/tmp/build-train/ec2/known_hosts-interim;; *) HOST=contact-5fb022@example.invalid; KH=/var/tmp/build-train/ec2/known_hosts;; esac
D=$(mktemp -d -p /dev/shm); trap 'find "$D" -type f -exec shred -u {} +; rmdir "$D"' EXIT
{ SSH_AUTH_SOCK=/nonexistent/review/disabled-agent ssh-add -L > $D/k 2>/dev/null && export SSH_AUTH_SOCK=/nonexistent/review/disabled-agent; } || python3 /nonexistent/review/credential-helper-disabled get /example/disabled --out $D/k >/dev/null
timeout 60 ssh -i $D/k -o UserKnownHostsFile=$KH -o StrictHostKeyChecking=yes -o BatchMode=yes -o ConnectTimeout=15 $HOST "ls -la \$HOME/review_lane/detached/$tag.in; grep -oE 'T:[A-Za-z0-9_.-]+\[[^]]*\]' \$HOME/review_lane/detached/$tag.in | sort -u"
