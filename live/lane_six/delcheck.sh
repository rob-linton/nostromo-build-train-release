# delcheck.sh <main-ref> < lines "PR<TAB>head40": files that the trial merge with main deletes. L6 26 Dec (XO)
cd /home/reviewer/src/sample_project6; M=$1
while read n h; do
 git cat-file -e $h 2>/dev/null || timeout 60 git fetch -q --no-tags origin +refs/pull/$n/head:refs/l2sim/pr$n
 git cat-file -e $h 2>/dev/null || { echo "#$n ${h:0:8} NO-OBJECT"; continue; }
 o=$(git merge-tree --write-tree $M $h 2>&1); rc=$?; t=$(echo "$o" | head -1)
 d=$(git diff --diff-filter=D --no-renames --name-only $M $t 2>&1); c=$(printf '%s' "$d" | grep -c .)
 echo "#$n ${h:0:8} mt-rc=$rc deleted=$c"; [ $c -gt 0 ] && printf '%s\n' "$d" | head -8 | sed 's/^/     /'
done
