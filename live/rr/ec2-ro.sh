#!/bin/bash
# ec2-ro.sh '<read-only command>': run one read-only command on ec2-buildnode_a (key from SSM into a 0600 file in /dev/shm, shredded on exit)
set -eu
D=$(mktemp -d -p /dev/shm); trap 'find "$D" -type f -exec shred -u {} +; rmdir "$D"' EXIT
{ SSH_AUTH_SOCK=/nonexistent/review/disabled-agent ssh-add -L > $D/k 2>/dev/null && export SSH_AUTH_SOCK=/nonexistent/review/disabled-agent; } || python3 /nonexistent/review/credential-helper-disabled get /example/disabled --out $D/k >/dev/null
timeout 90 ssh -i $D/k -o UserKnownHostsFile=/var/tmp/build-train/ec2/known_hosts -o BatchMode=yes -o ConnectTimeout=15 contact-5fb022@example.invalid "$1"
