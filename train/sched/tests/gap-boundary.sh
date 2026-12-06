#!/bin/bash
# gap-boundary.sh [bash-picker-file]: the decision behind arm 15 of the ordered suites, with the clock PINNED for both
# pickers (a stub `date` first on PATH for the bash picker and the stub hosts; SCHED_V3_TEST_NOW for the engine).
# State: arm 15's own (ordered picker on, one head that asks for the fast poll, a 120 s gap, the last start on each host at
# T). Asked at T+119 and at T+120. Both pickers must say HOLD-FASTPOLL (exit 4) at T+119 and pick at T+120: the gap opens
# 120 s after the last start, which is one second before the "topen" arm 15 computes (T+121). Exit 0 = PASS.
set -u; HERE=$(cd "$(dirname "$0")" && pwd); REF=${1:-/var/tmp/lane_six/stage-union0/slotpick.sh.new}; . "$HERE/fixture.sh"; T=$(mktemp -d); trap 'rm -rf "$T"' EXIT; bad=0
mkdir -p "$T/bin"; printf '#!/bin/bash\nfor a in "$@"; do case "$a" in -d|--date|--date=*|-d*) exec /usr/bin/date "$@";; esac; done\nexec /usr/bin/date -d "@$FAKE_NOW" "$@"\n' > "$T/bin/date"; chmod +x "$T/bin/date"
T0=$(( $(date +%s) - 114 ))
for side in bash v3; do for at in 119 120; do D=$T/$side-$at; mkfix "$D"; mk "$D" worker_a b none; mk "$D" worker_b 9 none; hl "$D" worker_a 60.0; hl "$D" worker_b 60.0
    [ $side = bash ] && cp "$REF" "$D/slotpick.sh" || cp "$HERE/../slotpick.sh" "$D/slotpick.sh"; touch "$D/PICKER-ORDERED"; printf 'b %s\n9 %s\n' "$T0" "$T0" > "$D/ledger"
    out=$(PATH="$T/bin:$PATH" FAKE_NOW=$((T0 + at)) SCHED_V3_TEST_NOW=$((T0 + at)) SCHED_V3_DECISION_LOG=off SLOTPICK_HOST_GAP_S=120 SLOTPICK_PICK_CHARGE=0 SLOTPICK_WAITER_ID=t15:fp15 SLOTPICK_WAITER_PID=$$ \
      SLOTPICK_TAGHINT="fp15 #85998" SLOTPICK_HOLD_OK=1 SLOTPICK_FASTPOLL_OK=1 bash "$D/slotpick.sh" 2>"$D/err"); rc=$?
    eval "o_${side}_$at=\$out; r_${side}_$at=\$rc"; echo "  $side at last start + $at s: stdout='$out' exit=$rc"; done; done
[ "$o_bash_119" = HOLD-FASTPOLL ] && [ "$r_bash_119" = 4 ] && [ "$o_v3_119" = HOLD-FASTPOLL ] && [ "$r_v3_119" = 4 ] || bad=1
[ -n "$o_bash_120" ] && [ "$r_bash_120" = 0 ] && [ "$o_v3_120" = "$o_bash_120" ] && [ "$r_v3_120" = 0 ] || bad=1
cmp -s "$T/bash-119/err" "$T/v3-119/err" && cmp -s "$T/bash-120/err" "$T/v3-120/err" && cmp -s "$T/bash-120/ledger" "$T/v3-120/ledger" || { echo "  stderr or ledger differ"; bad=1; }
[ $bad = 0 ] && echo "GAP-BOUNDARY PASS (both hold at +119 s and pick at +120 s; same stderr and ledger)" || echo "GAP-BOUNDARY FAIL"; exit $bad
