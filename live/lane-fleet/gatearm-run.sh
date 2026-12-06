#!/bin/bash
# gatearm-run.sh (L9): ON a fleet host. Repeat L6's #84983 gate arm: worktree at refs/l9/proof-14983, L6's exec helper, detached.
set -u; W=$HOME/gatearm/wt-14983; mkdir -p $HOME/gatearm
[ -d $W ] || git -C $HOME/sample_project worktree add -q --detach $W refs/l9/proof-14983
git -C $W log -1 --format='head %H'
export PATH=$HOME/.cargo/bin:$HOME/opt/node-v24.22.3/bin:$HOME/flutter/bin:$PATH
nohup setsid python3 /var/tmp/l6-docsgate-exec.py $W /var/tmp/l6-14983-sel.json $HOME/gatearm/l9-14983-res.json > $HOME/gatearm/l9-14983-exec.log 2>&1 < /dev/null &
echo "started pid $! $(date -u +%T)"
