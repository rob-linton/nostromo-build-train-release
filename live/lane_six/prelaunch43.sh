#!/bin/bash
# L6 r43 step 4 real pre-launch at main 2a9597a3 (XO GO 04:4xZ), pinned.
set -o pipefail
cd /var/tmp/developer/release-43-base || exit 9
C=33490f2edf70038f9fc2ef80f0d864d95c451198
[ "$(git rev-parse HEAD)" = "$C" ] || { echo "WT-NOT-AT-BASE"; exit 9; }
KIT=/var/tmp/l6-rel43-kit
[ "$(git -C $KIT rev-parse HEAD)" = 77c88b098d36a46bdf4751fab7773d7837f7afe7 ] || { echo "KIT-MOVED"; exit 9; }
bash scripts/release/prelaunch.sh --n 43 --pin-main "$C" --kit "$KIT" --ssm-route "$KIT/scripts/release-cut/ssm-route.py" --cut-host-files "$KIT/scripts/release-cut/launch-cut.sh $KIT/scripts/release-cut/cut.env" > /var/tmp/developer/release-work/43/prelaunch-2a9597a3.out 2>&1
r=$?; grep -E 'FAIL|NOT READY|PRE-LAUNCH' /var/tmp/developer/release-work/43/prelaunch-2a9597a3.out | tail -n 12; echo "PRELAUNCH rc=$r"; tail -n 1 /var/tmp/developer/release-work/43/prelaunch-2a9597a3.out
