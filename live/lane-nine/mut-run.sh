#!/bin/bash
W=/var/tmp/lane-nine/wt15422m; cd $W || exit 9
RA=deploy/sampleci/sampleci-redis-auth.sh; CE=deploy/sampleci/sampleci-connect-env.sh
run() { # name file sed-expr test
  git checkout -q -- "$2"; sed -i "$3" "$2"
  if git diff --quiet -- "$2"; then echo "$1: MUTANT NOT APPLIED"; return; fi
  echo "$1 diff: $(git diff -U0 -- "$2" | grep '^[+-][^+-]' | tr '\n' ' ' | cut -c1-230)"
  bash "$4" > /var/tmp/lane-nine/mut-$1.out 2>&1; rc=$?
  echo "$1 rc=$rc :: $(grep -E 'FAIL|passed, ' /var/tmp/lane-nine/mut-$1.out | head -3 | tr '\n' '|' | cut -c1-300)"
  git checkout -q -- "$2"
}
run R1-wrongpass $RA '156s/"\$PASS"/"${PASS}x"/' scripts/test-redis-auth.sh
run R2-noinclude $RA "161s/printf '\\\\ninclude %s\\\\n' \"\$INC\" >> \"\$RCONF\"/:/" scripts/test-redis-auth.sh
run C1-nofilter $CE '62s/.*/        :/' deploy/test-systemd-units.sh
run C2-keepkms $CE '35s/RUST_LOG"/RUST_LOG KMS_PASSPHRASE"/' deploy/test-systemd-units.sh
git status --porcelain | head -3; echo END
