#!/bin/bash
# L6 2 Dec: run stdin as a bash script on worker_a|worker_b as builder (key via /nonexistent/review/credential-helper-disabled into /dev/shm, shredded after).
case $1 in worker_a) IP=198.51.100.66;; worker_b) IP=198.51.100.194;; worker_c) echo "REFUSE worker_c (i-00000000000000000) is TERMINATED by Captain order 2 Dec 21:36 AEDT: no row is queued, moved, started or read there; no third build machine unless the Captain directs it" >&2; exit 3;; *) echo "bad host"; exit 2;; esac
K=/var/tmp/build-train/ec2/known_hosts-interim; [ "$1" = worker_c ] && K=/var/tmp/lane-fleet/worker_c/known_hosts; D=$(mktemp -d /dev/shm/l6k.XXXX); chmod 700 $D
trap 'find "$D" -type f -exec shred -u {} +; rmdir "$D"' EXIT
{ SSH_AUTH_SOCK=/nonexistent/review/disabled-agent ssh-add -L > $D/k 2>/dev/null && export SSH_AUTH_SOCK=/nonexistent/review/disabled-agent; } || python3 /nonexistent/review/credential-helper-disabled get /example/disabled --out $D/k >/dev/null; chmod 600 $D/k
ssh -i $D/k -o UserKnownHostsFile=$K -o StrictHostKeyChecking=yes -o BatchMode=yes -o ConnectTimeout=20 builder@$IP 'bash -s'
