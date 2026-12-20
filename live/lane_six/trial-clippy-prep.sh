#!/bin/bash
# trial-clippy-prep.sh: after #88010 merges, make local-only trial merges (PR head + new main) and step files for -p clippy info rows (XO 17:0xZ)
set -u; cd /home/reviewer/src/sample_project6
m=$(git ls-remote origin refs/heads/main | cut -f1); git fetch -q --no-write-fetch-head origin $m:refs/l2sim/main-now
grep -aq "AUTOMERGED #88010 f194c390 -> main" /var/tmp/example-lane/rr/automerge.log || { echo "NO-18010 main=${m:0:8}"; exit 1; }
echo "main=${m:0:8} has 18010"
for a in 17751:e3f1b4ddc0cb04dd09c17adcdc7ed468c77f01fa 17983:38424739ce4acf551ce4b72609ff64d8ce3b92a3 18004:d20647162a0df968e896718e31baa53f45ed117f 18005:870cb770b565894f2018cfc3c1f6ed4077b2826d 17981:efc149d27d25087f98a3e0dbaaaf8d98bb56f594; do
  p=${a%%:*}; h=${a#*:}
  cur=$(git ls-remote origin refs/pull/$p/head | cut -f1); [ "$cur" = "$h" ] || echo "HEAD-MOVED #$p $h -> $cur (using current)"; h=$cur
  git cat-file -e $h^{commit} 2>/dev/null || git fetch -q --no-write-fetch-head origin $h:refs/l2sim/pr$p
  if grep -aq "AUTOMERGED #$p ${h:0:8} -> main" /var/tmp/example-lane/rr/automerge.log; then echo "#$p MERGED skip"; continue; fi
  t=$(git merge-tree --write-tree $m $h); rc=$?; t=$(echo "$t" | head -n1)
  [ $rc = 0 ] || { echo "#$p TRIAL-CONFLICT rc=$rc skip"; continue; }
  c=$(git commit-tree $t -p $m -p $h -m "trial merge #$p ${h:0:8} onto main ${m:0:8} (local-only, L6 clippy info)")
  git update-ref refs/l2sim/trial-$p $c
  b=$(git merge-base $m $h)
  bc=$(git diff --name-only $b $h | grep -oE '^backend/crates/[^/]+' | sort -u | sed 's#backend/crates/#-p #' | tr '\n' ' ')
  tc=$(git diff --name-only $b $h | grep -oE '^tools/(sampleci-ctl|sampleci-cluster-config-installer)/' | sort -u | cut -d/ -f2 | tr '\n' ' ')
  echo "#$p head=${h:0:8} trial=$c crates=[$bc] tools=[$tc]"
  echo "$p $c $bc|$tc" >> /tmp/lane_six/trial-clippy.list
done
