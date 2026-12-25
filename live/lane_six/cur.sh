cd /home/reviewer/src/sample_project6; git fetch -q origin +main:refs/l2sim/main-now
grep -P "CURRENT " /var/tmp/bt-narrow-stage/bundles-waiting.tsv | while IFS=$'\t' read -r a b m h p rest; do f=$p; [ $m = local ] || f=/var/tmp/l6-share/lanes65/$m/$(basename $p); [ -s $f ] || { echo "NOFILE $f"; continue; }
r=$(git bundle list-heads $f | grep $h | head -1); git fetch -q $f "+${r#* }:refs/l2sim/cur-${h:0:8}" 2>/dev/null || { echo "FETCH-FAIL $f"; continue; }
[ "$(git rev-parse refs/l2sim/cur-${h:0:8})" = $h ] || { echo "HEAD? $h"; continue; }
o=$(git merge-tree --write-tree --name-only refs/l2sim/main-now $h); mm=$?; n=$(basename $f .bundle | sed -E 's/\.NEWER.*//; s/-[0-9a-f]{8,10}$//'); bd=$(ls -t $(dirname $f)/$n*{BODY,body}*.md /var/tmp/xo-handoff/$n*{BODY,body}*.md 2>/dev/null | head -1)
echo "${h:0:8} mt=$mm $n | ${r#* } | $(git log -1 --no-merges --format=%s $h | cut -c1-95) | body=$bd | $(git diff --name-only refs/l2sim/main-now...$h | sed -E 's,/.*,,' | sort | uniq -c | tr -s ' \n' ' ')"; [ $mm = 0 ] || sed -n '2,/^$/p' <<<"$o" | head -4; done
