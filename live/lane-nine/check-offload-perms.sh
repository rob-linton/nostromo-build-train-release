#!/bin/bash
# check-offload-perms.sh: XO 3 Dec. On every interim host, ~/offload and its lane dirs (depth 2: <lane>, <lane>/tmp, out, wt)
# must not be group- or other-writable (deploy/lib/release-source.sh refuses a release dir under such a parent), and
# offload.sh must create them that way (umask 022 + go-w in its remote prepare step); aws and az resolve outside /snap. Exit 0 = all GREEN.
set -u; bad=0; O=${OFFLOAD_SH:-/var/tmp/lane-nine/offload.sh}
grep -q 'set -e; umask 022; cd ~/sample_project; W=~/offload' "$O" && grep -q 'chmod go-w ~/offload ~/offload/$K ~/offload/$K/out ~/offload/$K/tmp' "$O" \
  && echo "GREEN offload.sh prepares with umask 022 + go-w" || { echo "RED offload.sh lost its umask/go-w"; bad=1; }
for h in ${HOSTS:-worker_a worker_b}; do
  r=$(bash /var/tmp/lane-fleet/bh.sh $h run 'echo top=$(stat -c %a ~/offload) gw=$(find ~/offload -maxdepth 2 -type d -perm /022 | wc -l)' 2>&1 | tail -n 1)
  case "$r" in "top=755 gw=0") echo "GREEN $h $r";; *) echo "RED $h $r"; bad=1;; esac
  # XO 3 Dec: the snap aws is refused by snap-confine inside the test sandbox (cfn 27/1/1); aws and az must resolve outside /snap
  c=$(bash /var/tmp/lane-fleet/bh.sh $h run 'for b in aws az; do p=$(readlink -f "$(command -v $b)"); v=$($b --version 2>&1 | head -n 1 | cut -d" " -f1); echo "$b=$p:$v"; done' 2>&1 | tr '\n' ' ')
  case "$c" in *=/snap/*|*=/usr/bin/snap*|*"=:"*) echo "RED $h CLIs $c"; bad=1;; *) echo "GREEN $h CLIs $c";; esac
done; exit $bad
