#!/bin/bash
# drift.sh: one pass of the drift recorder (WP1), run by train-drift.timer every 10 minutes.
# Copies the live train scripts into live/ (snapshot.py: read-only on the live side), commits and pushes any change,
# then records that it ran in the state store (kv drift.last_commit_t), which the watchdog's DRIFT rule reads.
# A failed push never fails the unit: the commit is safe locally and the next pass pushes it. The push result is
# recorded (kv drift.push_rc) so STATUS.md shows a push that keeps failing.
set -u
REPO=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
cd "$REPO" || { echo "DRIFT cannot enter $REPO"; exit 0; }

# 14 Dec 2026: the host-side train scripts (worker_b, node_a, node_b) are mirrored here first, at most once an hour
timeout 150 bash train/bin/host-mirror.sh || echo "DRIFT host-mirror failed or timed out (the last mirror is kept)"

python3 train/bin/snapshot.py --commit --push; snap_rc=$?

# snapshot.py pushes only when it has just committed: a commit whose push failed earlier is pushed here, after
# drift-sync.sh has rebased the checkout onto the remote if the remote moved on (a held or failed sync leaves the push
# to fail, so drift.push_rc and the status page show it)
push_rc=0
if git rev-parse -q --verify '@{u}' >/dev/null 2>&1; then
  ahead=$(git rev-list --count '@{u}..HEAD' 2>/dev/null || echo 0)
  if [ "${ahead:-0}" -gt 0 ]; then
    # level with the remote first when it moved on (docs/ and live/ only; anything else is held: drift-sync.sh)
    bash train/bin/drift-sync.sh "$REPO"
    ahead=$(git rev-list --count '@{u}..HEAD' 2>/dev/null || echo "$ahead")
    timeout 120 git push -q origin HEAD; push_rc=$?
    echo "DRIFT-PUSH $ahead commit(s) ahead of the remote: push rc $push_rc"
  fi
fi

# only a pass whose snapshot worked counts as "the recorder ran"
if [ "$snap_rc" = 0 ]; then
  python3 - "$push_rc" <<'PY' || echo "DRIFT could not write the state store (the watchdog will report the recorder as stale)"
import os, sys
sys.path.insert(0, os.path.join(os.getcwd(), "train", "lib"))
import trainlib as T
c = T.db()
T.kv_set(c, "drift.last_commit_t", T.now())
T.kv_set(c, "drift.push_rc", int(sys.argv[1]))
c.commit()
PY
else
  echo "DRIFT snapshot.py failed rc $snap_rc: drift.last_commit_t not advanced"
fi
exit 0
