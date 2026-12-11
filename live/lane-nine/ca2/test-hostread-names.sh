#!/bin/bash
# test-hostread-names.sh [hostread.sh to test]  (L9 12 Dec, XO ask on guest #86271; C-A2 head key, observer order via XO 9 Dec)
# hostread.sh must list every row log AT THE ASKED HEAD whatever its tag looks like: lane 6's Flutter rows are named
# <tag>-<mode>-<sha8>-<slot> (queue-X-fe.sh: gfe16271-file-ee0f2630-2), the plain rows <tag>-<sha8>-<slot> (gfa16271-ee0f2630-2).
# A row at another head, a non-.log file and a moved row are never listed. Hermetic: a throwaway HOME with a fake
# ~/review_lane/detached; nothing outside it is read or written. The old name rule (^[a-z]+<PR>([a-z][a-z0-9]*)?-<sha8>-)
# misses the Flutter row: run this against the live copy to see FAIL.
set -u
SRC=${1:-$(cd "$(dirname "$0")" && pwd)/hostread.sh}
T=$(mktemp -d /tmp/l9-hostread-test.XXXXXX); trap 'rm -rf "$T"' EXIT
D=$T/home/demo/detached; mkdir -p "$D" "$T/home/demo/raw/gate-logs"
H8=ee0f2630; OTHER=deadbeef
printf 'REMOTE-RUN START utc=2026-12-12T00:00:00Z\n== rc=0 T:pubget\n== rc=0 T:file\nDETACHED-END rc=0 utc=2026-12-12T00:30:00Z\n' > "$D/gfe16271-file-$H8-2.log"
printf 'REMOTE-RUN START utc=2026-12-12T00:00:00Z\n== rc=0 T:analyze\n' > "$D/gfa16271-analyze-$H8-2.log"
printf 'REMOTE-RUN START utc=2026-12-12T00:00:00Z\n== rc=0 T:fmt\nDETACHED-END rc=0 utc=2026-12-12T00:10:00Z\n' > "$D/gfe16271-$H8-3.log"
printf 'REMOTE-RUN START utc=2026-12-12T00:00:00Z\n== rc=0 T:fmt\n' > "$D/gfe16271-file-$OTHER-2.log"          # another head
printf 'x\n' > "$D/gfe16271-file-$H8-2.out"                                                               # not a .log
printf 'REMOTE-RUN START utc=2026-12-12T00:00:00Z\nMOVED-TO gfe16271-file-%s-4\n' "$H8" > "$D/gfe16271-file-$H8-9.log"   # moved
out=$(HOME=$T/home bash -s -- "16271:$H8" < "$SRC")
bad=0
want() { grep -qxF -- "$1" <<< "$out" && echo "PASS $2" || { echo "FAIL $2 (missing: $1)"; bad=$((bad+1)); }; }
never() { grep -qF -- "$1" <<< "$out" && { echo "FAIL $2 (listed: $1)"; bad=$((bad+1)); } || echo "PASS $2"; }
want "ROW gfe16271-file-$H8-2 1 2026-12-12T00:00:00Z 2026-12-12T00:30:00Z" "FLUTTER file row <tag>-file-<sha8>-<slot> is listed, ended"
want "STEP gfe16271-file-$H8-2 0 T:file" "FLUTTER file row's T:file step is listed"
want "ROW gfa16271-analyze-$H8-2 0 2026-12-12T00:00:00Z -" "FLUTTER analyze row <tag>-analyze-<sha8>-<slot> is listed, running"
want "ROW gfe16271-$H8-3 1 2026-12-12T00:00:00Z 2026-12-12T00:10:00Z" "PLAIN row <tag>-<sha8>-<slot> is still listed"
never "$OTHER" "a row at ANOTHER head is never listed"
never "-2.out" "a non-.log file is never listed"
never "gfe16271-file-$H8-9" "a moved row (MOVED-TO) is never listed"
want "HOSTREAD-END" "the end line is printed"
[ "$bad" = 0 ] && { echo "TEST-HOSTREAD-NAMES PASS ($SRC)"; exit 0; } || { echo "TEST-HOSTREAD-NAMES FAIL $bad ($SRC)"; exit 1; }
