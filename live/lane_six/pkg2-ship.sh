#!/bin/bash
# PURPOSE: copy package 2 deb to L10's handoff dir on 192.0.2.43 and check its sha there
set -u
D=$(cat ~/evidence/pkg2-a95de0ec/deb-path.txt) || exit 3
[ -f "$D" ] || { echo NO-DEB; exit 3; }
S=$(sha256sum "$D" | cut -d' ' -f1); B=$(basename "$D")
timeout 280 scp -q -o BatchMode=yes "$D" 192.0.2.43:/var/tmp/xo-handoff/"$B" || { echo SCP-FAIL; exit 4; }
R=$(timeout 60 ssh -o BatchMode=yes 192.0.2.43 "sha256sum /var/tmp/xo-handoff/$B" | cut -d' ' -f1)
echo "DEB $B local=$S remote=$R $( [ "$S" = "$R" ] && echo SHA-MATCH || echo SHA-MISMATCH ) $(date -u +%H:%M:%SZ)"
