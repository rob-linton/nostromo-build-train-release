#!/bin/bash
# Wait until every detached tag ended; print each one's step rcs, test results, failures, deb lines. Usage: watch-tags.sh <tag>...
cd /var/tmp/example-lane/rr
for i in $(seq 1 170); do all=1; for t in "$@"; do bash poll-detached.sh $t 3 2>/dev/null | grep -q '^DETACHED-END' || { all=0; break; }; done
  if [ $all = 1 ]; then for t in "$@"; do echo "== $t"; bash poll-detached.sh $t 600 2>/dev/null | grep -E '^== rc=|test result|FAILED|panicked|: error|: warning|^## |PUBKEY|FATAL|OUT-EXISTS|[0-9a-f]{64}  |DETACHED-END' | grep -v '^test .* ok$' | sort -u | cut -c1-220 | tail -n 30; done; exit 0; fi; sleep 60; done; echo TIMEOUT
