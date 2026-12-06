#!/bin/bash
# queue-X-l5probe.sh <tag> <sha40> <keep 0|1> (L6 5 Dec, XO via L5): ONE probe row for L5's 0007 kept-worktree hypothesis.
# Same slot q() as every row, but build_train.py comes from /var/tmp/l5-kwtprobe (detached-rr-l5probe.py), and the kept
# lines include Running, Compiling sampleci-wire-safe and KEPT-WT. Needs L6_SLOT.
set -u; cd /var/tmp/example-lane/rr; T=${1:?tag}; H=${2:?sha}; K=${3:?keep}; [ ${#H} = 40 ] || { echo NEED-FULL-SHA; exit 2; }; : ${L6_SLOT:?}
( . ./slot${L6_SLOT}-q.sh; P="$P|^ *Running |KEPT-WT|Compiling sampleci-wire-safe|^test result|panicked|FAILED|^error"
  eval "$(declare -f q | sed 's/head -n 40/head -n 400/; s/tail -n 8/tail -n 40/; s#python3 detached-rr.py#python3 detached-rr-l5probe.py#')"
  declare -f q | grep -c 'detached-rr-l5probe.py' | sed 's/^/PROBE-Q-PATCHED=/'
  if [ "$K" = 1 ]; then export BUILD_TRAIN_KEEP_WORKTREE=1; else unset BUILD_TRAIN_KEEP_WORKTREE; fi
  echo "PROBE-ENV BUILD_TRAIN_KEEP_WORKTREE=${BUILD_TRAIN_KEEP_WORKTREE:-<unset>}"
  q $T $H "T:kept-wt-probe|cargo test -p sampleci-wire-safe --test kept_wt_probe -- --nocapture"
) 2>&1
