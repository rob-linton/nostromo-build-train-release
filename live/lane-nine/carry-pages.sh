#!/bin/bash
# carry-pages.sh <PR> <oldhead> <newhead> <main> : XO pre-ruling 00:0xZ 12 Dec: a pages-only (site/public) restack carries by tree-equality.
G=/var/tmp/lane-nine/dryG.git; P=$1 O=$2 N=$3 M=$4; SP='Documentation/verification/site/public'
for h in $O $N; do git --git-dir=$G cat-file -e $h || { echo "NO-OBJECT $h"; exit 2; }; done
BO=$(git --git-dir=$G merge-base $M $O); BN=$(git --git-dir=$G merge-base $M $N); echo "#$P old ${O:0:8} (mb ${BO:0:8}) new ${N:0:8} (mb ${BN:0:8}) main ${M:0:8}"
echo "site/public tracked at new head: $(git --git-dir=$G ls-tree -r --name-only $N -- $SP | wc -l)"
echo "tree old vs new outside site/public, minus base delta:"
d1=$(git --git-dir=$G diff --name-only $O $N -- . ":!$SP" | sort); d2=$(git --git-dir=$G diff --name-only $BO $BN -- . ":!$SP" | sort)
echo "  files changed old->new: $(echo "$d1" | grep -c .); base-delta files: $(echo "$d2" | grep -c .); changed but NOT in base delta: $(comm -23 <(echo "$d1") <(echo "$d2") | grep -c .)"
comm -23 <(echo "$d1") <(echo "$d2") | head -5 | sed 's/^/    !! /'
bad=0; for f in $(echo "$d1"); do a=$(git --git-dir=$G diff $BO $BN -- "$f" | git patch-id --stable | cut -c1-12); b=$(git --git-dir=$G diff $O $N -- "$f" | git patch-id --stable | cut -c1-12); [ "$a" = "$b" ] || { bad=$((bad+1)); [ $bad -le 5 ] && echo "    !! $f old->new differs from base delta"; }; done; echo "  old->new == base delta (per file, outside site/public): $([ $bad -eq 0 ] && echo EQUAL || echo "DIFFERENT $bad")"
echo "base delta outside site/public: $(echo "$d2" | tr '\n' ' ')"
git --git-dir=$G merge-tree --write-tree $M $N >/dev/null 2>&1; echo "mt onto main rc=$?"
echo "trailers $(git --git-dir=$G log --format=%B $O..$N | grep -ciE '^(co-authored-by|🤖 generated)')"
