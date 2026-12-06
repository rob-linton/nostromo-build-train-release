#!/bin/bash
# poll-detached-b1.sh <tag> [lines]: read-only tail of ~/review_lane/detached/<tag>.log on node_d-buildnode_a (key from SSM, shredded on exit)
set -eu; tag=$1; n=${2:-30}
D=$(mktemp -d -p /dev/shm); trap 'find "$D" -type f -exec shred -u {} +; rmdir "$D"' EXIT
python3 /nonexistent/review/credential-helper-disabled get /example/disabled --out $D/k >/dev/null; chmod 600 $D/k
timeout 60 ssh -i $D/k -o UserKnownHostsFile=/home/reviewer/src/sample_project6/scripts/build-vm-known-hosts -o StrictHostKeyChecking=yes -o BatchMode=yes -o ConnectTimeout=15 contact-489077@example.invalid "tail -n $n \$HOME/review_lane/detached/$tag.log"
