#!/usr/bin/env bash
# L6 19 Dec (observer ruling 10:36 AEDT via XO): the CLOSING FULL RUN for must 1, both halves, with the daily service's own
# commands (train/github-full-run/daily.sh main: fullrun.py tests --os 26.04 --swap --fresh-db, then fullrun.py rest --os 26.04),
# named closing-<h8> / closing-<h8>r (outside the daily names, ee7657b8 precedent). Once only: guard file. Log: closing-run.log.
set -u
G=/tmp/lane_six/closing-run.done; L=/tmp/lane_six/closing-run.log
exec >> $L 2>&1
[ -e $G ] && { echo "$(date -u +%FT%TZ) CLOSING already dispatched ($(cat $G)); nothing run"; exit 0; }
repo=/home/reviewer/src/sample_project6; here=/home/reviewer/src/build-train/train/github-full-run
sha=$(git ls-remote origin refs/heads/main 2>/dev/null | cut -f1)
[ -z "$sha" ] && sha=$(git -C $repo ls-remote origin refs/heads/main | cut -f1)
[[ $sha =~ ^[0-9a-f]{40}$ ]] || { echo "$(date -u +%FT%TZ) CLOSING no main sha"; exit 3; }
git -C $repo cat-file -e $sha^{commit} 2>/dev/null || git -C $repo fetch -q origin $sha || { echo "CLOSING fetch $sha failed"; exit 3; }
h=${sha:0:8}; echo "$sha $(date -u +%FT%TZ) ${1:-}" > $G
echo "$(date -u +%FT%TZ) CLOSING DISPATCH main tip=$sha why=${1:-unspecified}"
cd /home/reviewer/src/build-train || exit 4
rc=0
python3 $here/fullrun.py tests main $sha closing-$h --os 26.04 --swap --fresh-db || rc=$?
echo "$(date -u +%FT%TZ) CLOSING tests dispatch rc=$rc"
r2=0; python3 $here/fullrun.py rest main $sha closing-${h}r --os 26.04 || r2=$?
echo "$(date -u +%FT%TZ) CLOSING rest dispatch rc=$r2"
echo "CLOSING-END tests_rc=$rc rest_rc=$r2"
