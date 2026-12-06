#!/bin/bash
# avoidd-engine.sh [dir holding slotpick.sh]: the seven cases of rr/test-slotpick-avoidd.sh, asked through the picker's
# real interface. The original suite cannot test a replacement: it cuts the avoid block's own bash lines out of the file
# (awk on the text) and runs them with a fake host_of. Here the same seven states (slots a, b on worker_a; l, m on
# worker_b; the hand file SLOTPICK-AVOID and the DB flag dir SLOTPICK-AVOID-DB.d) go to slotpick.sh on a stub fixture and
# the candidate list is read from the pick line ("of queue/deps a=0/0 ..."). Default dir: the engine shim's. Exit 0 = PASS.
set -u; HERE=$(cd "$(dirname "$0")" && pwd); SRC=${1:-$HERE/..}; . "$HERE/fixture.sh"; T=$(mktemp -d); trap 'rm -rf "$T"' EXIT; bad=0
mkfix "$T"; cp "$SRC/slotpick.sh" "$T/slotpick.sh"; for x in a b; do mk "$T" worker_a $x none; done; for x in l m; do mk "$T" worker_b $x none; done
export SLOTPICK_HOST_GAP_S=0 SLOTPICK_PICK_CHARGE=0 SLOTPICK_HEAVY_SLOTS=" " SLOTPICK_HEAVY_OK=" " SCHED_V3_DECISION_LOG=off
pick() { rm -f "$T/ledger"; SLOTPICK_DB=${DB:-0} bash "$T/slotpick.sh" a b l m 2>&1 >/dev/null | tail -n 1 | sed -E 's/^slotpick: . \(score.* of queue\/deps //; s/ \[worker_c.*$//; s/=[0-9?]+\/[0-9?]+//g'; }
ok() { if [ "$2" = "$3" ]; then echo "PASS $1 ($2)"; else echo "FAIL $1 (got '$2' want '$3')"; bad=1; fi; }
ok "nothing avoided" "$(pick)" "a b l m"
echo worker_b > "$T/SLOTPICK-AVOID"; ok "hand file avoids worker_b" "$(pick)" "a b"
rm "$T/SLOTPICK-AVOID"; mkdir "$T/SLOTPICK-AVOID-DB.d"; echo worker_b > "$T/SLOTPICK-AVOID-DB.d/rampg-worker_b"
ok "DB flag, a non-DB pick (union): worker_b still offered" "$(pick)" "a b l m"
ok "DB flag, a DB pick (SLOTPICK_DB=1): worker_b avoided" "$(DB=1 pick)" "a b"
echo worker_a > "$T/SLOTPICK-AVOID"; ok "hand worker_a + DB flag worker_b, DB pick -> nothing printed" "$(DB=1 pick)" "slotpick: every candidate host is in SLOTPICK-AVOID"
ok "hand worker_a + DB flag worker_b, non-DB pick -> worker_b only" "$(pick)" "l m"
rm -f "$T/SLOTPICK-AVOID" "$T"/SLOTPICK-AVOID-DB.d/*; ok "flags cleared -> all hosts back (DB pick)" "$(DB=1 pick)" "a b l m"
[ $bad = 0 ] && echo "AVOIDD-ENGINE: PASS" || echo "AVOIDD-ENGINE: FAIL"; exit $bad
