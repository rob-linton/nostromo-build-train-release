#!/bin/bash
# L9 14 Dec: on node_a, under the tip-check lock, remove OUR workspace crates' artifacts from target-main and target-slow
# (my PR-head runs shared them with other trees; cargo's path-crate hashes are workspace-relative, so a stale int build
# was reused by main). crates.io deps are kept. Prints CLEAN-DONE or a reason.
set -u
T=$HOME/l9tc; export PATH=$HOME/.cargo/bin:$PATH
exec 7>/tmp/l9-tipcheck.lock; flock -w 3600 7 || { echo "CLEAN-NO-LOCK"; exit 3; }
for m in main slow; do
  W=$T/wt-$m/backend; TD=$T/target-$m
  [ -d "$W" ] && [ -d "$TD" ] || { echo "SKIP $m (no worktree or target)"; continue; }
  names=$(cd "$W" && cargo metadata --no-deps --format-version 1 2>/dev/null | python3 -c 'import json,sys; print(" ".join("-p "+p["name"] for p in json.load(sys.stdin)["packages"]))')
  [ -n "$names" ] || { echo "CLEAN-FAIL $m: no workspace members read"; exit 4; }
  b=$(du -sb "$TD" | cut -f1)
  ( cd "$W" && CARGO_TARGET_DIR=$TD nice -n 19 cargo clean $names ) 2>&1 | tail -n 2
  echo "CLEANED $m members=$(echo $names | wc -w | awk '{print $1/2}') bytes $b -> $(du -sb "$TD" | cut -f1)"
done
echo CLEAN-DONE
