#!/bin/bash
# 28 Dec 10:48: no second row at a head somebody else has started (lane 9 and I both started f397c7bd within a minute). AGAIN=1 starts it all the same.
o=$(ls /var/tmp/example-lane/rr/launch | grep -E -- "-${3:0:8}-[^-]*[.]json$" | tr '\n' ' '); [ -z "$o" ] || [ -n "$AGAIN" ] || { echo "REFUSED: ${3:0:8} has a row already: $o"; exit 3; }
# oprow.sh <number> "<purpose>" <sha40> <stem> <step>... : L6's R.sh / r1.sh with a wish list of slots that leaves out the six L6 keeps for the join.
# 16800-16899: the lint rows at main alone (L6, 28 Dec 15:21).
# 17200-17249 mine, 17250-17299 L5. 17300-17399 mine: L6, 28 Dec 23:07.
# 17400-17599 mine: L6, 29 Dec 01:12.
# 17600-17799 mine: L6, 29 Dec 05:56. 18000-18199 drafts, 18200-18249 main chat row: L6, 29 Dec 09:20.
# 30000-30199 drafts, 30200-30299 by hand: L6, 30 Dec 13:31.
# For an app row the steps file exists already (mkch.py): give no step. Numbers 16400-16499 (L6, 28 Dec 13:37), stems op*.
# 18300-18399 mine: L6, 29 Dec 11:50.  19600-19799 by hand, 19800-19999 drafts: L6, 30 Dec 05:08.  18600-18799 mine: L6, 29 Dec 17:53.  18800-18999 mine: L6, 29 Dec 19:22 (after 18799).  19000-19199 mine: L6, 29 Dec 22:36.  19300-19499 drafts, 19500-19599 hand rows: L6, 30 Dec 00:46.
cd /tmp/lane_six || exit 1
N=$1 P=$2 H=$3 ST=$4; shift 4
[[ $N =~ ^((16[489]|17[0-7]|18[01234])[0-9][0-9]|185[0-3][0-9]|18[6789][0-9][0-9]|19[013-9][0-9][0-9]|30[0-2][0-9][0-9])$ && $H =~ ^[0-9a-f]{40}$ && $ST =~ ^op[A-Za-z][A-Za-z0-9]?$ ]] || { echo "REFUSE arguments"; exit 2; }
[ -e postcut-rows-$N.sh ] && { echo "REFUSE number $N used"; exit 2; }
[ "$(git -C /home/reviewer/src/sample_project6 cat-file -t $H 2>/dev/null)" = commit ] || { echo "REFUSE commit not in the clone"; exit 2; }
RES=" 8 2e 2c 4n 2s 4a "
. ./mkf.sh
# the wish list falls back to every slot, so the six must read as taken here
LIVE="$LIVE$RES"
if [ $# -gt 0 ]; then python3 -I nxrow.py $H $ST "$@" > nxrow.op.out 2>&1; fi
[ -s s-$ST-${H:0:8}.txt ] || { echo "NO-STEPS $(tail -1 nxrow.op.out | cut -c1-300)"; exit 3; }
grep -oE '^T:[^|]+' s-$ST-${H:0:8}.txt | tr '\n' ' '; echo
mkf $N "$P" $H $ST ${WANT:-}
