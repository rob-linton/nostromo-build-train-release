#!/bin/bash
# PARALLEL exec variant (L6 1 Dec, XO lever 6). runs ON the build host (stdin script): remote-arm.sh <name> <merge-base40>. Uses ~/sample_project refs pushed by L9 push-refs.sh.
set -u; n=$1; MB=$2; VR=${3:-}; cd ~/sample_project || exit 2; mkdir -p ~/gatearm
W=~/gatearm/wt-$n-par
if [ -d $W ]; then git -C $W checkout -q -f --detach refs/l9/pr-$n && git -C $W clean -fdq; else git worktree add -q --detach $W refs/l9/pr-$n; fi || { echo "ARM-FAIL worktree"; exit 3; }
echo "ARM $n head=$(git -C $W rev-parse --short=8 HEAD) base=${MB:0:8} host=$(hostname) $(date -u +%TZ)"
python3 /var/tmp/l6-docsgate-sel.py $W $MB > /tmp/l6-$n-sel0.json || { echo "ARM-FAIL select"; exit 4; }
python3 - "$n" "$VR" <<'PY'
import json,sys
n=sys.argv[1]
d=json.load(open(f'/tmp/l6-{n}-sel0.json'))
skip=('check-chat-tests','check-required-contexts-are-produced')
vr=sys.argv[2] if len(sys.argv)>2 else ''
if vr: skip=skip+('check-vector-security-suites.sh',); print('vec suite: graded by slot-l row', vr)
g=[x for x in d['gates'] if not any(s in x['key'] for s in skip)]
a='Documentation/verification/check-anchors.py'
if not any(x['key']==a for x in g): g.append({'key':a,'script':a,'args':[],'why':'L6 add','skipped':None,'not_applicable':None})
d['gates']=g; json.dump(d,open(f'/tmp/l6-{n}-sel.json','w'))
print('SELECTED', len(g), 'of', len(d['gates'])+0)
PY
export NOSTROMO_CARGO_LOCK=/tmp/l6-arm-$n-cargo.lock  # L6 1 Dec: cargo is stubbed in the arm; a private lock stops the vec suite waiting 900 s on the host lock a slot-l vec row holds
t0=$(date +%s); python3 /var/tmp/l6-docsgate-exec-par.py $W /tmp/l6-$n-sel.json /tmp/l6-$n-res-par.json > /tmp/l6-$n-exec-par.log 2>&1
echo "ARM-DONE $n secs=$(( $(date +%s)-t0 ))"; grep -E "GATE rc=|SUMMARY" /tmp/l6-$n-exec-par.log
# L6 9 Dec (XO/observer DISK order): the arm removes its own worktree when it ends. Results live in /tmp/l6-$n-*.json/log, not in
# $W, and the next arm of this PR re-adds the worktree (line 5). Only this arm's own $W; a failure to remove is logged, never fatal.
# A second arm of the same PR (a moved head) may share $W on this host: then keep it (the last one to end removes it).
if [ "$(ps -eo args= | grep -cE "^bash -s -- $n [0-9a-f]{40}")" -gt 1 ]; then echo "ARM-WT-KEPT $n (another arm of #$n runs here)"; exit 0; fi
cd ~/sample_project && { git worktree remove --force "$W" 2>/dev/null || rm -rf --one-file-system "$W"; git worktree prune 2>/dev/null; }
[ -e "$W" ] && echo "ARM-WT-KEPT $n (remove failed)" || echo "ARM-WT-REMOVED $n"
