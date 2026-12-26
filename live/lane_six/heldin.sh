# heldin.sh [open.tsv]: which open head contains the head of a change that is on hold (L6 26 Dec, after #90369 landed inside #90392). Fetches only heads git does not have
cd /home/reviewer/src/sample_project6; T=${1:-/tmp/lane_six/open.tsv}; n=()
while IFS=$'\t' read -r p h x d b; do git cat-file -e $h 2>/dev/null || n+=("+refs/pull/$p/head:refs/l2sim/pr-$p"); done < $T
[ ${#n[@]} = 0 ] || timeout 100 git fetch -q --no-write-fetch-head origin "${n[@]}"; echo "fetched ${#n[@]}"
python3 -I - "$T" <<'P'
import sys,subprocess
R=[l.rstrip('\n').split('\t') for l in open(sys.argv[1])]
G=lambda *a:subprocess.run(['git',*a],capture_output=True,text=True)
main='refs/l2sim/main-now'; heads={h:p for p,h,*_ in R}; held={p:x=='true' for p,h,x,*_ in R}
for p,h,x,d,b in R:
    own=G('rev-list',h,'^'+main).stdout.split()
    if not own: print('NO-DATA #'+p); continue
    c=[heads[o] for o in own if o in heads and o!=h]
    if c: print(('held ' if x=='true' else 'FREE ')+'#'+p,h[:8],'contains',' '.join('#'+q+('(hold)' if held[q] else '(free)') for q in c))
P
