#!/bin/bash
# batch-migration-check.sh <P> <P-head40> < later members ("<q> <h40>" lines): XO 3 Dec migration landing rule, called by
# batch-preflight.sh. Each member's new backend/migrations versions (in its head, not in the base refs/l9/base-<P> or an earlier
# member) must sort above the max of the base and every earlier member. Prints MIG-OK, or one BATCH-BROKEN line (exit 1); a BAD
# member's queue line is dropped (its owner renumbers). Seams: AM_GIT, AM_QEDIT, AM_QUEUE.
set -u; P=${1:?pr}; PH=${2:?head}
# XO 3 Dec migration landing rule (review HIGH): before ANY member lands, each member's new backend/migrations versions (in its
# head, not in the base or an earlier member) must sort above the max of the base and every earlier member. A BAD member's queue
# line is dropped (its owner renumbers), so the chain re-batches without it; git trouble = BATCH-BROKEN (fail closed).
GR=${AM_GIT:-/home/reviewer/src/sample_project}; BR=$(git -C "$GR" rev-parse -q --verify "refs/l9/base-$P" 2>/dev/null) || { echo "BATCH-BROKEN #$P migration check: no base ref refs/l9/base-$P"; exit 1; }
mm="$P:$PH"
while read -r q h; do [ -n "$q" ] && mm="$mm $q:$h"; done
for x in $mm; do git -C "$GR" cat-file -e "${x#*:}^{commit}" 2>/dev/null || git -C "$GR" fetch -q origin "+pull/${x%%:*}/head:refs/l9/pr${x%%:*}" 2>/dev/null; done
mo=$(python3 - "$GR" "$BR" $mm <<'PYM'
import re, subprocess, sys
g, base, ms = sys.argv[1], sys.argv[2], sys.argv[3:]
def V(ref):
    o = subprocess.run(['git', '-C', g, 'ls-tree', '-r', '--name-only', ref, '--', 'backend/migrations'], capture_output=True, text=True)
    if o.returncode: print(f'ERR cannot read {ref[:12]}'); sys.exit(2)
    return {m.group(1) for l in o.stdout.split() for m in [re.match(r'backend/migrations/([0-9]{8,})_', l)] if m}
seen = V(base); mx = max(seen, default='0')
for m in ms:
    q, h = m.split(':'); new = V(h) - seen
    bad = sorted(v for v in new if int(v) <= int(mx))
    if bad: print(f'BAD {q} {h} {" ".join(bad)} not above max {mx}'); sys.exit(1)
    seen |= new; mx = max([mx] + sorted(new), key=int)
print('OK')
PYM
); mr=$?
case "$mr:$mo" in
  0:OK) echo MIG-OK;;
  1:BAD*) set -- $mo; python3 ${AM_QEDIT:-/var/tmp/lane-nine/qedit.py} ${AM_QUEUE:-/var/tmp/example-lane/rr/automerge-queue-int.txt} drop "$2" "$3" >/dev/null 2>&1
          echo "BATCH-BROKEN #$2 MIGRATION-ORDER BAD ${mo#BAD $2 $3 } (dropped from the queue: its owner renumbers)"; exit 1;;
  *) echo "BATCH-BROKEN migration check could not look: ${mo:-rc $mr}"; exit 1;;
esac
