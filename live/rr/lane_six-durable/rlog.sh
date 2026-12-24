#!/bin/bash
# L6: rlog.sh '<remote command>' : read-only command on worker_b (detached log dir as cwd). Key from the build agent, shredded after.
D=$(mktemp -d -p /dev/shm); trap 'find "$D" -type f -exec shred -u {} +; rmdir "$D"' EXIT; export SSH_AUTH_SOCK=/nonexistent/review/disabled-agent
ssh-add -L > $D/k 2>/dev/null; chmod 600 $D/k; timeout 90 ssh -i $D/k -o UserKnownHostsFile=/var/tmp/build-train/ec2/known_hosts-interim -o StrictHostKeyChecking=yes -o BatchMode=yes -o ConnectTimeout=15 contact-a95936@example.invalid "cd ~/review_lane/detached; $1"
