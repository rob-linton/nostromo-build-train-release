G=/var/tmp/lane-nine/dryG.git; S=$1
git -C $G fetch -q origin '+refs/heads/*:refs/remotes/origin/*' 2>/dev/null
n=0; hit=0; for r in $(git -C $G for-each-ref --format='%(refname)' refs/remotes/origin/); do n=$((n+1)); git -C $G ls-tree --name-only $r backend/migrations/ 2>/dev/null | grep -q "/$S" && { hit=$((hit+1)); echo "HIT $r"; }; done
echo "scanned $n refs, hits $hit for $S"; grep -c "$S" /var/tmp/lane-nine/mig-canonical.txt /var/tmp/lane-nine/int-stamp-map.txt
