#!/bin/bash
cd /var/tmp/lane-nine; G=$PWD/dryG.git; N=94d54e2f431513e31a1882bbf0ed5b3313b68987; MAIN=$(git --git-dir=$G rev-parse refs/l9/main); O=rowsets-1937; R=/home/reviewer/src/build-train-cw/train/bin/rows.py
chk() { # pr head src
  local p=$1 H=$2 S=$3
  git --git-dir=$G cat-file -e $H 2>/dev/null || timeout 100 git --git-dir=$G fetch -q $S $H:refs/l9/rs-$p-${H:0:8} 2>&1 | tail -1
  echo "######## $p $H"
  git --git-dir=$G merge-tree --write-tree $N $H >/dev/null 2>&1; echo "mt=$?"
  MO_GIT=$G bash check-migration-order.sh $H $N 2>&1 | tail -1 | cut -c1-160
  W=wt-rc-$p; [ -d $W ] || git --git-dir=$G worktree add -q --detach $W $H; (cd $W && git checkout -q --detach $H && timeout 200 python3 Documentation/verification/check-anchors.py 2>&1 | tail -1 | cut -c1-70; timeout 60 python3 scripts/build-api-catalogue.py --check 2>&1 | tail -1 | cut -c1-50)
  git --git-dir=$G worktree remove --force $W >/dev/null 2>&1   # XO 12 Dec disk: never left behind
  o=$(timeout 200 bash /var/tmp/example-lane/rr/premerge-preview-hold.sh --git-dir $G --base $N --head $H --pr $p --subject recheck --main $MAIN 2>&1); echo "premerge rc=$? $(echo "$o"|tail -1|cut -c1-90)"
  echo "trailers $(git --git-dir=$G log --format=%B $N..$H | grep -ciE '^(co-authored-by|🤖 generated)')"
}
gen() { # pr head base tags...
  local p=$1 H=$2 B=$3; shift 3; local f=$O/$p-${H:0:4}
  timeout 200 python3 /var/tmp/example-lane/rr/named-cover.py $p $H $B --clone $G > $f.named 2>$f.err
  timeout 100 python3 /var/tmp/example-lane/rr/gated-rows.py $G $B $H > $f.gated 2>>$f.err
  for t in "$@"; do timeout 60 python3 $R $t --all-heads 2>/dev/null | grep -oE 'T:[A-Za-z0-9._/-]+'; done | sort -u > $f.gaterow
  [ -s $f.gaterow ] || { [ -n "$GWDEF" ] && echo "$GWDEF" > $f.gaterow; }
  n=$(grep -c '^T:' $f.named); g=$(grep -c '^T:' $f.gated); w=$(grep -c . $f.gaterow)
  echo "SET $p ${H:0:8} named=$n gated=$g gaterow=[$(tr '\n' ' ' < $f.gaterow)] k=$((n+g+(w>0?1:0))) files=$f.{named,gated,gaterow}" | tee $f.set
}
chk 15025 38fc4fadfce5802a2e350d3f2175baf7e643570a /home/reviewer/src/sample_project3
chk 15478 6bbdd4a9ba356248e54589ee9d9b5d1907607045 /home/reviewer/src/sample_project3
GWDEF= gen 14961 470468c01497e176638d19d9f24c4c9703a88ae7 $N l6gw14961
GWDEF=T:check-bin-target-tests gen 14993 4962d5e858f6bd6cf8440b63197d1ff5a08689e5 $N
GWDEF= gen 15942 ef206a5665ca1d899e00f36e531e0882c7d1f581 $N l5gw15871 l6gw15871
GWDEF= gen 15025 38fc4fadfce5802a2e350d3f2175baf7e643570a $N l6gw15025
GWDEF= gen 15478 6bbdd4a9ba356248e54589ee9d9b5d1907607045 $N l6gw15478 l6gw15478b
echo RECHECK2-DONE
