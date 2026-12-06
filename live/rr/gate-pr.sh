#!/bin/bash
# L6 hand gates (until train2's gate step ships): kernel + triggered local gates on a main+head sim; every non-zero
# gate is re-run on main and its finding lines diffed (new = in sim, not in main). Usage: gate-pr.sh <pr> <head-sha> [md-only]
set -u; PR=${1:?pr}; H=${2:?head}; MDONLY=${3:-}
G=/var/tmp/example-lane/gates13533; O=/var/tmp/example-lane/gates$PR-${H:0:8}; mkdir -p $O
cd /home/reviewer/src/sample_project6 || exit 2
git fetch -q origin main "$H" 2>/dev/null; M=$(git rev-parse origin/main)
T=$(git merge-tree --write-tree "$M" "$H") || { echo "SIM-CONFLICT $PR"; exit 3; }
C=$(git commit-tree "$T" -p "$M" -p "$H" -m "sim $PR")
W=/var/tmp/poc-l6-wt-$PR; MW=/var/tmp/poc-l6-wt-main-${M:0:8}
[ -e $W ] && git worktree remove --force $W; git worktree add -q --detach $W $C
[ -e $MW ] || git worktree add -q --detach $MW $M
git diff --name-only "$M...$H" > $O/files.txt
[ -n "$MDONLY" ] && { grep '\.md$' $O/files.txt > $O/files.sel; } || cp $O/files.txt $O/files.sel
python3 -I $G/select.py $W/scripts/local-gates.tsv $O/files.sel > $O/rows.tsv
echo "SIM $C main $M head $H rows $(wc -l < $O/rows.tsv) files $(wc -l < $O/files.txt) sel $(wc -l < $O/files.sel)"
GT=1000 bash $G/run.sh $W $O/sim $O/rows.tsv > $O/sim.out 2>&1
echo "rc0=$(grep -c '^GATE rc=0 ' $O/sim.out)/$(grep -c '^GATE rc=' $O/sim.out)"
grep -E '^GATE (rc=[^0]|MISSING)' $O/sim.out | cut -c1-200
grep -E '^GATE rc=[^0]' $O/sim.out | awk '{print $4}' | sort -u > $O/red.txt
: > $O/rows.main.tsv; while read -r s; do awk -F'\t' -v s="$s" '$1==s' $O/rows.tsv >> $O/rows.main.tsv; done < $O/red.txt
if [ -s $O/rows.main.tsv ]; then
  GT=1000 bash $G/run.sh $MW $O/main $O/rows.main.tsv > $O/main.out 2>&1
  while read -r s; do b=$(echo "$s" | tr '/' '_')
    n=$(comm -23 <(grep -E 'FAIL|ERROR|[Ee]rror|drift|missing|not found|stale' $O/sim/$b.log | sed -E 's/[0-9]+(\.[0-9]+)?s\b//g' | sort -u) \
                 <(grep -E 'FAIL|ERROR|[Ee]rror|drift|missing|not found|stale' $O/main/$b.log 2>/dev/null | sed -E 's/[0-9]+(\.[0-9]+)?s\b//g' | sort -u))
    echo "== $s main: $(grep -E "^GATE rc=[0-9]+ .* $s " $O/main.out | cut -d' ' -f2) NEW-LINES=$(printf '%s' "$n" | grep -c .)"; printf '%s\n' "$n" | grep . | head -n 12 | cut -c1-220
  done < $O/red.txt
fi; echo GATE-PR-DONE $PR
