#!/bin/bash
# pkget.sh <artifact dir name on the build machine> <local dir>: copy the package files (not the -latest copy), check SHA256SUMS
D=$(mktemp -d -p /dev/shm); trap 'find "$D" -type f -exec shred -u {} +; rmdir "$D"' EXIT; export SSH_AUTH_SOCK=/nonexistent/review/disabled-agent
ssh-add -L > $D/k 2>/dev/null; chmod 600 $D/k; mkdir -p $2
timeout 235 rsync -a --exclude='sampleci-latest*' --exclude=contents.txt -e "ssh -i $D/k -o UserKnownHostsFile=/var/tmp/build-train/ec2/known_hosts-interim -o StrictHostKeyChecking=yes -o BatchMode=yes -o ConnectTimeout=15" contact-90ba78@example.invalid:review_lane/artifacts/$1/ $2/; echo rsync $?
cd $2 && sed -i '/sampleci-latest/d' SHA256SUMS && sha256sum -c SHA256SUMS; ls -la
