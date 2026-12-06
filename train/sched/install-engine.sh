#!/bin/bash
# install-engine.sh [--check]: install the PINNED copy of the decision engine that the hand-over lines in rr/slotpick.sh run
# (~/train-v3/sched/pick.py). The live picker never runs the working tree: a commit or an edit here changes nothing live
# until this script is run. Refuses while rr/SCHED-V3-ON exists unless --force (do not swap the engine under a live
# decision without the XO knowing the second). Writes ~/train-v3/sched/PINNED (sha256, source commit, UTC time).
set -u; HERE=$(cd "$(dirname "$0")" && pwd); D=$HOME/train-v3/sched; RR=${SCHED_RR:-/var/tmp/example-lane/rr}
src=$(sha256sum "$HERE/pick.py" | cut -d' ' -f1); cur=$(sha256sum "$D/pick.py" 2>/dev/null | cut -d' ' -f1)
if [ "${1:-}" = --check ]; then echo "source ${src:0:12} installed ${cur:0:12}$([ "$src" = "$cur" ] && echo ' (same)' || echo ' (DIFFERENT)'); pinned: $(cat "$D/PINNED" 2>/dev/null || echo none); flag: $([ -e "$RR/SCHED-V3-ON" ] && echo ON || echo off) shadow: $([ -e "$RR/SCHED-V3-SHADOW" ] && echo on || echo off)"; [ "$src" = "$cur" ]; exit; fi
[ -e "$RR/SCHED-V3-ON" ] && [ "${1:-}" != --force ] && { echo "REFUSE: rr/SCHED-V3-ON exists (the engine is deciding); --force to swap anyway"; exit 1; }
python3 -I -S -m py_compile "$HERE/pick.py" || { echo "REFUSE: pick.py does not compile"; exit 1; }
[ -z "$(git -C "$HERE" status --porcelain -- pick.py)" ] || { echo "REFUSE: pick.py has uncommitted changes: commit first, so the pinned copy is a recorded version"; exit 1; }
mkdir -p "$D" && cp "$HERE/pick.py" "$D/pick.py.new" && mv "$D/pick.py.new" "$D/pick.py" || { echo "REFUSE: copy failed"; exit 1; }
echo "$src commit $(git -C "$HERE" log -1 --format=%h -- pick.py) installed $(date -u +%FT%TZ)" > "$D/PINNED"; echo "INSTALLED $(cat "$D/PINNED")"
