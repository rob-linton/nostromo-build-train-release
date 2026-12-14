#!/bin/bash
# l6-checkpoint.sh: commit L6 lane WIP (scripts, ledgers, bookings, lane state) into a LOCAL-ONLY git repo
# /var/tmp/poc-l6-ckpt.git (never pushed). Captain standing order 26 Nov 22:58Z: checkpoint at least every 30 min.
# Secret guard: any file matching a credential pattern, or named like a key/token/header, is left out.
set -u; G=/var/tmp/poc-l6-ckpt.git; W=/var/tmp; cd $W || exit 1
[ -d $G ] || git init -q --bare $G
g(){ git --git-dir=$G --work-tree=$W -c user.name=L6 -c user.email=l6@localhost "$@"; }
cp -f /home/reviewer/.observer-term/lane-state/sample_project6-9e3fa4b5.md /var/tmp/poc-l6-ckpt-tools/lane-state-copy.md 2>/dev/null
L=$(mktemp); trap 'rm -f $L' EXIT
{ find example-lane poc-l6-daemon-aws poc-l6-pve poc-l6-ckpt-tools -maxdepth 1 -type f \( -name '*.sh' -o -name '*.py' -o -name '*.md' -o -name '*.tsv' -o -name '*.inc' -o -name '*.log' \) -size -2M
  find example-lane/rr -maxdepth 1 -type f \( -name '*.sh' -o -name '*.inc' -o -name '*.txt' -o -name '*.py' \) -size -1M
  find poc-l6-pve -maxdepth 1 -name 'tripwire-*.log' -size -2M; } \
 | grep -viE '\.hdr$|key|secret|token|\.pem$|/pin$' | sort -u > $L
tr '\n' '\0' < $L | xargs -0 grep -lE 'PVEAPIToken=|BEGIN [A-Z ]*PRIVATE KEY|AKIA[0-9A-Z]{16}|aws_secret_access_key|ghp_[A-Za-z0-9]{20}|github_pat_' 2>/dev/null > $L.bad
grep -vxF -f $L.bad $L > $L.ok; rm -f $L.bad
g reset -q 2>/dev/null; tr '\n' '\0' < $L.ok | xargs -0 git --git-dir=$G --work-tree=$W add -f -- 2>/dev/null
n=$(wc -l < $L.ok); rm -f $L.ok
if g diff --cached --quiet 2>/dev/null; then echo "$(date -u +%FT%TZ) CKPT no change ($n files)"; else g commit -q -m "L6 checkpoint $(date -u +%FT%TZ) ($n files)"; echo "$(date -u +%FT%TZ) CKPT $(g rev-parse --short HEAD) ($n files)"; fi
