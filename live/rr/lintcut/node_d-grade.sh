#!/bin/bash
# node_d-grade.sh (installs as rr/lintcut/node_d-grade.sh). L6 15 Dec 2026 (optimiser ask, copy observer): grade ONE node_d scheduled
# pass result, rr/lintcut/state/node_d/fsched-<main|int>-<sha8>.res, written by the node_d loop. Format (the loop's): one line per step,
# TAB-separated "rc  T:<label>  tests-run  failed  raw-log-path-on-buildnode_a  secs", then a last line "END <rc> <utc> sha=<40> disk=<N>G".
# A file without its END line is not graded (exit 3, the pass is still writing); an .aborted file is never a verdict and never read here.
# Per step: RED when rc != 0 or failed > 0; NO DATA when rc 0 with 0 tests run (a step that ran nothing proved nothing). Grade: RED if any
# step is red; else NO DATA if any step is NO DATA (or there are no step lines); else GREEN. Every red and NO DATA item goes to an owner
# lane by rr/lintcut/sched-owners.tsv (first matching ERE on the item, no match = XO), one line per lane, the same form as
# sched-wholesuite-grade.sh: "OWNER <lane> <br> <sha8>: <item>; <item> (suspects: #PR ...)", a zero-leak item first. An item reads
# "<T:label> rc=<rc> failed=<n> run=<n> at node_d (raw buildnode_a:<path>)". Suspects = first-parent merges on the branch since the last
# node_d GREEN sha of that branch (state/node_d/last-green-<br>.sha, written here on GREEN), at most 8; with none, "no last green sha".
# Each new OWNER line is appended once to state/owners.log. Exit: 0 GREEN, 1 RED, 2 NO DATA, 3 not ended, 64 usage.
# In plain English: read one finished node_d result file, say green or red, and name a lane for each failure.
set -u
R=${1:-}; [ -f "$R" ] || { echo "usage: node_d-grade.sh <fsched-<br>-<sha8>.res>"; exit 64; }
b=$(basename "$R"); [[ "$b" =~ ^fsched-(main|int)-([0-9a-f]{8})\.res$ ]] || { echo "NODE_D-GRADE bad name $b"; exit 64; }
BR=${BASH_REMATCH[1]}; s8=${BASH_REMATCH[2]}
C=${NODE_D_CLONE:-/home/reviewer/src/sample_project6}; W=${SCHED_STATE_DIR:-/var/tmp/example-lane/rr/lintcut/state}
OWN=${SCHED_OWNERS:-/var/tmp/example-lane/rr/lintcut/sched-owners.tsv}; ZL=${ZEROLEAK_RE:-'zero.?leak|vector-security-suites'}
FD=${NODE_D_STATE_DIR:-$W/node_d}
last=$(tail -n 1 "$R"); [[ "$last" =~ ^END\ ([0-9]+)\ ([^ ]+)\ sha=([0-9a-f]{40}) ]] || { echo "NODE_D-GRADE $BR $s8 NOT-ENDED"; exit 3; }
erc=${BASH_REMATCH[1]}; S=${BASH_REMATCH[3]}
[ "${S:0:8}" = "$s8" ] || { echo "NODE_D-GRADE $BR $s8 SHA-MISMATCH END sha=$S"; exit 64; }
items=$(mktemp); trap 'rm -f $items' EXIT; n=0; nr=0; nd=0
while IFS=$'\t' read -r rc lab run fl raw secs; do
  [ -n "${lab:-}" ] || continue; [[ "$rc" =~ ^[0-9]+$ ]] || continue; n=$((n+1))
  [[ "${run:-}" =~ ^[0-9]+$ ]] || run=0; [[ "${fl:-}" =~ ^[0-9]+$ ]] || fl=0
  it="$lab rc=$rc failed=$fl run=$run at node_d (raw buildnode_a:$raw)"
  if [ "$rc" != 0 ] || [ "$fl" != 0 ]; then nr=$((nr+1)); echo "RED $it" >> $items
  elif [ "$run" = 0 ]; then nd=$((nd+1)); echo "NO-DATA $it" >> $items; fi
done < <(grep -v '^END ' "$R")
if [ $nr -gt 0 ]; then g=RED; rc=1; elif [ $nd -gt 0 ] || [ $n = 0 ]; then g="NO DATA"; rc=2; else g=GREEN; rc=0; fi
echo "GRADE NODE_D $BR $s8 $g (steps=$n red=$nr nodata=$nd end_rc=$erc)"
LG=$(cat $FD/last-green-$BR.sha 2>/dev/null)
sus() { [[ "$LG" =~ ^[0-9a-f]{40}$ ]] || { echo "no last green sha"; return; }
  git -C $C cat-file -e "$S^{commit}" 2>/dev/null || { echo "sha not in clone"; return; }
  git -C $C log --first-parent --format=%s "$LG..$S" 2>/dev/null | grep -oE '#[0-9]+' | awk '!s[$0]++' | head -n 8 | tr '\n' ' ' | sed 's/ $//'; }
if [ -s $items ]; then su=$(sus)
  awk -v of="$OWN" 'BEGIN { while ((getline l < of) > 0) { if (l ~ /^#/ || l !~ /\t/) continue; split(l, a, "\t"); k++; re[k] = a[1]; ln[k] = a[2] } }
    { o = "XO"; for (i = 1; i <= k; i++) if ($0 ~ re[i]) { o = ln[i]; break }; print o "\t" $0 }' $items > $items.o
  for lane in $(cut -f1 $items.o | awk '!s[$0]++'); do
    its=$( { awk -F'\t' -v l="$lane" -v z="$ZL" '$1 == l && tolower($2) ~ z {print "ZERO-LEAK " $2}' $items.o
             awk -F'\t' -v l="$lane" -v z="$ZL" '$1 == l && tolower($2) !~ z {print $2}' $items.o; } | paste -sd';' | sed 's/;/; /g')
    ol="OWNER $lane $BR $s8: $its (suspects: ${su:-none found})"; echo "$ol"
    cut -d' ' -f2- $W/owners.log 2>/dev/null | grep -qxF "$ol" || echo "$(date -u +%FT%TZ) $ol" >> $W/owners.log
  done; rm -f $items.o
fi
[ $rc = 0 ] && echo "$S" > $FD/last-green-$BR.sha
echo "GRADE-END NODE_D $BR $s8 rc=$rc"; exit $rc
