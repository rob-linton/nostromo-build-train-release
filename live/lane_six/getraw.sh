#!/bin/bash
# L6 25 Dec: getraw.sh <path under ~/review_lane on the build machine> <local file>: copy one result file here, sizes compared
K=$(mktemp -d -p /dev/shm); trap 'find "$K" -type f -exec shred -u {} +; rmdir "$K"' EXIT; export SSH_AUTH_SOCK=/nonexistent/review/disabled-agent; ssh-add -L > $K/k; chmod 600 $K/k
H=$(tr -d ' \n' < /var/tmp/lane-fleet/worker_b/ip); ss(){ timeout 200 ssh -i $K/k -o UserKnownHostsFile=/var/tmp/lane-fleet/worker_b/known_hosts -o StrictHostKeyChecking=yes -o BatchMode=yes builder@$H "$1"; }
[[ $1 =~ ^[A-Za-z0-9._+/-]+$ ]] || exit 2; ss "cat ~/review_lane/$1" > "$2"; a=$(ss "sha256sum < ~/review_lane/$1" | cut -c1-64); b=$(sha256sum < "$2" | cut -c1-64); [ "$a" = "$b" ] && echo "OK $(stat -c %s "$2") $2 $b" || echo "DIFFERS $2"
