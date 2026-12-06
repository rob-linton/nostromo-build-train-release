#!/bin/bash
# watch-next.sh <seen-file> <tag>...: exit as soon as ANY listed tag ends that is not yet in <seen-file>; print its summary and
# append it to <seen-file>. Re-arm after each fire. (26 Nov: watch-tags.sh waits for ALL tags, so single results sat unread.)
cd /var/tmp/example-lane/rr; S=$1; shift; touch "$S"
for i in $(seq 1 115); do
  for t in "$@"; do grep -qxF "$t" "$S" && continue
    if bash poll-detached.sh $t 3 2>/dev/null | grep -q '^DETACHED-END'; then echo "$t" >> "$S"; echo "== $t"
      bash poll-detached.sh $t 600 2>/dev/null | grep -E '^== rc=|test result|FAILED|panicked|: error|: warning|DETACHED-END' | grep -v '^test .* ok$' | sort -u | cut -c1-220 | tail -n 30
      left=$(for u in "$@"; do grep -qxF "$u" "$S" || echo $u; done | wc -l); echo "LEFT=$left"; exit 0; fi
  done; sleep 60; done; echo TIMEOUT
