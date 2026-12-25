# o2.sh <sha> <branch> "<title>" <body> "<hold words>": body without its own title line, then op.sh
cd /home/reviewer/src/sample_project6; [ -s "$4" ] || { echo "NO-BODY $1"; exit 1; }
python3 -I - "$4" /tmp/lane_six/bz-$1.md "$3" <<'P'
import sys,re
l=open(sys.argv[1]).read().split('\n')
if re.match(r'^(TITLE:|Title:|#+ )?\s*(feat|fix|docs|test|chore|refactor)(\(|:)',l[0]) or l[0].startswith(('TITLE','Title')): l=l[1:]
open(sys.argv[2],'w').write('\n'.join(l).lstrip('\n'))
P
grep -nE '@@[A-Z]+@@|@REVIEW@' /tmp/lane_six/bz-$1.md && echo "EMPTY-MARK in the text of $1"
bash /tmp/lane_six/op.sh $(git rev-parse $1) "$2" "$3" /tmp/lane_six/bz-$1.md "$5" 2>&1 | grep -v '^remote:' | tail -1 | cut -c1-220
