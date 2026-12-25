# sqj.sh <head> <landed parent head> "<merge message>" : join a stacked head with main after its parent was squashed: git joins with the parent as the common base; prints the new sha when no conflict and the own +/- lines are identical. L6 26 Dec
cd /home/reviewer/src/sample_project6; git fetch -q --no-tags origin +refs/heads/main:refs/l2sim/main; M=$(git rev-parse refs/l2sim/main); H=$(git rev-parse $1); P=$(git rev-parse $2)
git merge-base --is-ancestor $P $H || { echo "NOT-STACKED: $2 is not in $1"; exit 1; }
o=$(git merge-tree --write-tree --merge-base=$P $M $H); rc=$?; T=$(head -1 <<<"$o"); [ $rc = 0 ] || { grep CONFLICT <<<"$o"; exit 1; }
f(){ git diff "$1" "$2" | grep -E '^[+-]' | grep -vE '^(\+\+\+|---)' | sort | sha256sum | cut -c1-12; }; a=$(f $P $H); b=$(f $M $T); s1=$(git diff --shortstat $P $H); s2=$(git diff --shortstat $M $T)
echo "own:$s1 / joined:$s2 lines-same=$([ $a = $b ] && echo yes || echo NO) deleted=$(git diff --diff-filter=D --no-renames --name-only $M $T | wc -l) main=${M:0:8}"
[ $a = $b ] && echo "SHA $(git commit-tree $T -p $H -p $M -m "$3")"
