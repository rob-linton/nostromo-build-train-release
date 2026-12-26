#!/bin/bash
# test-hand-slot-ledger.sh [slotdefault.sh]: a hand row (L6_SLOT set) is seen by the REAL picker (a copy of rr/slotpick.sh) before it stands
# on the host. A stub host reads fixture lock files; ledger, waiters and logs are in a temp folder. No ssh, nothing launched. Exit 0 = pass.
set -u; HERE=$(cd "$(dirname "$0")" && pwd); SD=$(readlink -f "${1:-$HERE/slotdefault.sh}"); RR=/var/tmp/example-lane/rr
T=$(mktemp -d /var/tmp/opt-handslot.XXXX); trap 'rm -rf "${T:?}"' EXIT; ok=0; bad=0; L=$T/rr/ledger
ck() { if eval "$2"; then ok=$((ok+1)); echo "ok   $1"; else bad=$((bad+1)); echo "FAIL $1 (out='${out:-}' rc=${rc:-})"; tail -n 3 "$T/err" 2>/dev/null | cut -c1-240; fi; }
mkdir -p "$T/rr" "$T/fix"/interim{1,2}/locks; for h in worker_a worker_b; do echo "HOSTLOAD 10.0 96 2 10.0" > "$T/fix/$h/.slotpick-hostload"; done
printf '#!/bin/bash\nHOME=$FIX/$1 bash -c "$3"\n' > "$T/bh.sh"
cp "$SD" "$T/rr/slotdefault.sh"; cp "$RR/slotpick.sh" "$RR/docsonly.sh" "$T/rr/"; : > "$T/rr/SLOT-EXCLUSIVE"
printf 'set -u\n. "$(dirname "$0")/slotdefault.sh"\necho "LAUNCH slot=$L6_SLOT"\n' > "$T/rr/queue-X-hand.sh"; cp "$T/rr/queue-X-hand.sh" "$T/l6-dryq.x"
export SLOTPICK_BH=$T/bh.sh FIX=$T/fix SLOTPICK_COLD_MIN=0 SLOTPICK_COLD_MIN_WORKER_B=0 SLOTPICK_SAMPLE=0 SLOTPICK_LEDGER=$L SLOTPICK_ORDERED_FLAG=$T/none \
  SLOTPICK_WAITERS=$T/rr/w.tsv SLOTPICK_CLASS_DIR=$T/rr SLOTPICK_ANSWERS_LOG=$T/rr/ans.log SLOTPICK_FIRSTASK=$T/rr/fa.tsv SLOTPICK_CRITLIST=$T/rr/crit
slot() { mkdir -p "$T/fix/worker_a/review_lane-$1/remote-target-l6/debug/deps"; for i in $(seq "$2"); do : > "$T/fix/worker_a/review_lane-$1/remote-target-l6/debug/deps/x$i.d"; done; }
slot b 30; slot c 3                               # both free; b is the warmer one, so the picker prefers it
pick() { out=$(cd "$T/rr" && SLOTPICK_HOLD_OK=1 SLOTPICK_HOST_GAP_S=${GAP:-0} SLOTPICK_PICK_CHARGE=${CHG:-0} bash slotpick.sh b c 2>"$T/err" </dev/null); rc=$?; }
hand() { L6_SLOT=$1 bash "$T/rr/queue-X-hand.sh" "${@:2}" 2>>"$T/err"; }
new() { rm -f "$L" "$L.lock" "$T/rr/w.tsv" "$T/rr/ans.log"; : > "$T/rr/SLOT-EXCLUSIVE"; }
new; pick; P=$out; ck "no hand row: the picker places a row" '[ $rc = 0 ] && [[ "$out" =~ ^[bc]$ ]]'; O=$([ "$P" = b ] && echo c || echo b)
new; o=$(hand $P a1); ck "the hand row launches on its slot" '[ "$o" = "LAUNCH slot=$P" ]'
pick; ck "the picker sees it at once and takes the other slot" '[ $rc = 0 ] && [ "$out" = $O ]'
new; hand $P a1 >/dev/null; sed -i -E "s/\b[0-9]{10}\b/$(( $(date +%s) - 95 ))/g" "$L"; pick; ck "after 90 s the line no longer keeps the slot (the host read does)" '[ "$out" = $P ]'
new; hand $P a1 >/dev/null; echo 288 > "$T/rr/FILL-FREE"; GAP=120 CHG=500 pick; ck "as live (FILL-FREE on): a hand start holds no other row back, by gap or by charge" '[ $rc = 0 ] && [ "$out" = $O ]'
new; hand $P a1 >/dev/null; rm "$T/rr/FILL-FREE"; GAP=120 CHG=500 pick; ck "FILL-FREE off: it counts as a start, like every pick" '[ $rc = 4 ] && [ "$out" = HOLD ]'
new; printf '%s own\n' $P > "$T/rr/SLOT-EXCLUSIVE"; o=$(hand $P a1); r=$?; : > "$T/rr/SLOT-EXCLUSIVE"; pick; ck "a refused launch gives its slot back" '[ $r = 3 ] && [ -z "$o" ] && [ "$out" = $P ]'
new; echo "$P $(( $(date +%s) - 5 ))" > "$L"; hand $P a1 >/dev/null; ck "a slot the picker itself just gave gets no second line" '[ "$(grep -cE "^$P [0-9]+$" "$L")" = 1 ]'
new; ( cd "$T" && cp rr/slotdefault.sh rr/docsonly.sh . && L6_SLOT=$P bash "$T/l6-dryq.x" a1 >/dev/null 2>&1 ); ck "a dry copy writes nothing" '[ ! -s "$L" ]'
new; hand "$P;x" a1 >/dev/null; ck "a name that is no slot writes nothing" '[ ! -s "$L" ]'
new; mkdir "$L"; o=$(hand $P a1); rmdir "$L"; ck "a ledger that cannot be written stops no launch" '[ "$o" = "LAUNCH slot=$P" ]'
echo "$ok ok, $bad failed"; [ $bad = 0 ]
