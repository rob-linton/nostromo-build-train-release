#!/bin/bash
# L6 24 Dec: raw.sh <sha8>-<stem> ...: panics (12 lines each) and summary from the raw nextest files only.
for t in "$@"; do bash /tmp/lane_six/rlog.sh "for f in \$(ls ~/review_lane/raw/named/$t-*.out 2>/dev/null); do grep -qE '^ +(FAIL|TIMEOUT|SIGABRT) ' \$f || continue; echo \"## \$f\"; grep -aE -A9 'panicked at' \$f | grep -v RUST_BACKTRACE | cut -c1-900 | awk '!s[\$0]++' | head -40; grep -aE '^ +Summary' \$f | head -1; done"; done
