#!/bin/bash
# rsend.sh <local file> <path under /dev/shm on the build machine>: one file through the ssh pipe into a 0700 folder, 0600; compares the sums
set -euo pipefail; [[ "$2" == /dev/shm/l6-lic-*/* ]] || { echo "only /dev/shm/l6-lic-*"; exit 2; }
D=$(mktemp -d -p /dev/shm); trap 'find "$D" -type f -exec shred -u {} +; rmdir "$D"' EXIT; export SSH_AUTH_SOCK=/nonexistent/review/disabled-agent
ssh-add -L > $D/k 2>/dev/null; chmod 600 $D/k; O=(-i $D/k -o UserKnownHostsFile=/var/tmp/build-train/ec2/known_hosts-interim -o StrictHostKeyChecking=yes -o BatchMode=yes -o ConnectTimeout=15)
r=$(timeout 60 ssh "${O[@]}" contact-90ba78@example.invalid "umask 077; mkdir -p $(dirname "$2") && cat > $2 && sha256sum < $2 | cut -c1-64" < "$1"); [ "$r" = "$(sha256sum < "$1" | cut -c1-64)" ] && echo "SENT, sums equal" || { echo "SEND-DIFFERS"; exit 1; }
