#!/bin/bash
# lockhold.sh [picker-before] [picker-after] [n]: how long a SAMPLED call of the picker holds the ledger lock, before and
# after the one install (observer's condition, 7 Dec: the waiter-list copies are made under the lock, so measure it).
# Fixture: 2 stub hosts, the ordered picker on, a waiter list the size of the live one (89 lines, 16 KB), the shadow flag
# at 1 (every call sampled), the shadow engine replaced by a no-op (it runs after the lock is released and is not measured).
# Both pickers get the same two clock probes (a copy in the temp dir; the files given are not changed): the clock is read
# right after each `flock` succeeds and right before the `exec 9>&-` in the shadow trap that releases the lock; the
# lock-hold is the difference. No tracing (a first version used bash -x, whose own output of the 16 KB list was most of
# what it measured). Calls alternate between the two pickers. Everything lives in a temp dir; nothing live is read or written.
set -u; HERE=$(cd "$(dirname "$0")" && pwd); . "$HERE/fixture.sh"
A=${1:-$HERE/../slotpick.sh.base-000000000000}; B=${2:-$HERE/../slotpick.sh.install2-on-000000000000}; N=${3:-100}
T=$(mktemp -d); sleep 900 & SL=$!; trap 'kill $SL 2>/dev/null; python3 -c "import shutil,sys; shutil.rmtree(sys.argv[1], True)" "$T"' EXIT
echo 'pass' > "$T/noop.py"; export SCHED_V3_ENGINE="$T/noop.py"
setup() { local D=$1 p=$2; mkfix "$D"
  python3 -I - "$p" "$D/slotpick.sh" <<'PY' || { echo "LOCKHOLD: could not place the probes in $p"; exit 2; }
import sys
s = open(sys.argv[1]).read()
a = 'flock -w "${SLOTPICK_LOCK_WAIT:-90}" 9'
b = '; exec 9>&-   # this call'
if s.count(a) != 3 or s.count(b) != 1: sys.exit(1)
s = s.replace(a, a + ' && _lh0=$EPOCHREALTIME').replace(b, '; _lh1=$EPOCHREALTIME; exec 9>&-; echo "${_lh0:-NA} $_lh1" >> "$LOCKHOLD_OUT"   # this call')
open(sys.argv[2], 'w').write(s)
PY
 : > "$D/SCHED-V3-TESTMODE"; echo 1 > "$D/SCHED-V3-SHADOW"; : > "$D/PICKER-ORDERED"
  mk "$D" worker_a b none; mk "$D" worker_a c 1; mk "$D" worker_b 9 none; mk "$D" worker_b 4 1; }
waiters() { local D=$1 now i; now=$(date +%s)      # 88 other waiters, alive (the sleeper's pid), seen now: none is pruned
  for i in $(seq 1 88); do printf 'queue-X-coversplit.sh 15%03d cover15%03d check-tests-lane l6tl%d a long launch hint to make the line the live length, about one hundred and eighty bytes in all, as measured|%s\t%d\t%d\t%d\t%d\t0\tqueue-X-coversplit.sh 15%03d cover15%03d\n' "$i" "$i" "$((i % 5))" "$SL" "$((2 + i % 3))" "$((now - 30 - i))" "$now" "$SL" "$i" "$i"; done > "$D/w.tsv"
  for i in $(seq 1 40); do echo "b $((now - 400 - i))"; done > "$D/ledger"; }
one() { local D=$1 kind=$2 tr=$1/probe; usefix "$D"; waiters "$D"; : > "$tr"
  if [ "$kind" = hold ]; then hl "$D" worker_a 95.0; hl "$D" worker_b 95.0; else hl "$D" worker_a 20.0; hl "$D" worker_b 20.0; fi
  SLOTPICK_HOLD_OK=1 SLOTPICK_HOST_GAP_S=0 SLOTPICK_PICK_CHARGE=0 SLOTPICK_TAGHINT="queue-X-coversplit.sh 15563 cover15563" SCHED_V3_DECISION_LOG=off \
    LOCKHOLD_OUT="$tr" bash "$D/slotpick.sh" b c 9 4 > "$D/out" 2>/dev/null
  awk 'END { if (NR == 1 && $1 != "NA") printf "%.3f\n", ($2 - $1) * 1000; else print "NA" }' "$tr"
}
setup "$T/a" "$A"; setup "$T/b" "$B"
for kind in hold pick; do : > "$T/a.$kind"; : > "$T/b.$kind"
  for i in $(seq 1 "$N"); do one "$T/a" $kind >> "$T/a.$kind"; one "$T/b" $kind >> "$T/b.$kind"; done; done
sleep 1; left=$(ls "$T/a" "$T/b" | command grep -c 'v3pre\|v3post')
python3 -I - "$T" "$N" "$(sha256sum "$A" | cut -c1-12)" "$(sha256sum "$B" | cut -c1-12)" "$left" <<'PY'
import sys
T, n, ha, hb, left = sys.argv[1:6]
def stat(p):
    v = sorted(float(x) for x in open(p).read().split() if x != 'NA'); na = open(p).read().split().count('NA')
    return v, na
print('LOCK-HOLD of a sampled call (ms; %s calls a side, alternating; 89-line 16 KB waiter list)' % n)
for kind, what in (('hold', 'answered HOLD (both hosts over the load hold)'), ('pick', 'picked a slot')):
    a, na = stat('%s/a.%s' % (T, kind)); b, nb = stat('%s/b.%s' % (T, kind))
    if not a or not b:
        print('  %s: no reading (before %d NA, after %d NA)' % (kind, na, nb)); continue
    q = lambda v, f: v[min(len(v) - 1, int(len(v) * f))]
    print('  %s:' % what)
    print('    before %s  median %.3f  p90 %.3f  max %.3f  (%d read, %d not)' % (ha, q(a, .5), q(a, .9), a[-1], len(a), na))
    print('    after  %s  median %.3f  p90 %.3f  max %.3f  (%d read, %d not)' % (hb, q(b, .5), q(b, .9), b[-1], len(b), nb))
    print('    difference of medians %+.3f ms' % (q(b, .5) - q(a, .5)))
print('  copies of the waiter list left behind in the two fixtures after the no-op engine ran: %s (the real engine removes them; the no-op does not)' % left)
PY
f=$T/b/w.tsv; s=$(date +%s%N); for i in $(seq 1 300); do cp "$f" "$f.v3pre.$$" 2>/dev/null; cp "$f" "$f.v3post.$$" 2>/dev/null; done; e=$(date +%s%N)
echo "  for scale, two cp calls of that list (what a first draft did under the lock): $(( (e - s) / 300000 )) microseconds a pair (300 pairs, $(wc -c < "$f") bytes)"
