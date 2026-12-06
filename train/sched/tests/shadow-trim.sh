#!/bin/bash
# shadow-trim.sh: does the shadow see the ledger the bash picker decided on, when that pick trims the ledger?
# The bash picker counts every start in the last 300 s (the charge window) from its ledger, and after writing a pick it
# cuts the ledger to its last 600 lines (rr/slotpick.sh line 380). The shadow engine runs after that. Case A: the four
# starts that put worker_b over the hold are the OLDEST lines of a ledger longer than 600 lines; bash takes worker_a.
# Case B (control): the same starts in a short ledger, nothing trimmed. Prints what each side answered. Exit 0 when the
# shadow agrees with bash in both cases. Everything lives in a temp dir.
# AS OF 6 DEC THIS IS RED IN CASE A, and that is the reproduction of the shadow differences of 13:32Z, 13:43Z and
# 13:55Z: the shadow reads the ledger after the bash picker's own cut. It goes green when the picker hands the shadow
# the lines it cuts (a change to lane 6's file, proposed for after the release 37 cut). It is not a test of the engine
# deciding: then the engine reads the ledger under the lock before any cut, as bash does.
set -u; HERE=$(cd "$(dirname "$0")" && pwd); . "$HERE/fixture.sh"; T=$(mktemp -d); trap 'rm -rf "$T"' EXIT; bad=0
REF=$HERE/../slotpick.sh.handover-on-97b3c0d2     # the bash picker with the hand-over lines
if [ "${1:-}" = --patched ]; then    # the same picker with the two-line hand-off of the cut lines (train/patches/shadow-cut)
  python3 "$HERE/../../patches/shadow-cut/make-patched.py" "$REF" "$T/ref-patched.sh" || exit 2; REF=$T/ref-patched.sh
elif [ -n "${1:-}" ]; then REF=$1; fi
mkfix "$T"; cp "$REF" "$T/slotpick.sh"; : > "$T/SCHED-V3-TESTMODE"; export SCHED_V3_ENGINE="${SCHED_V3_ENGINE:-$HERE/../pick.py}"
mk "$T" worker_a b 1; mk "$T" worker_a c 1; mk "$T" worker_b 9 none; mk "$T" worker_b 4 none      # worker_b has the better (empty) slots
hl "$T" worker_a 60.0; hl "$T" worker_b 60.0; echo 1 > "$T/SCHED-V3-SHADOW"
export SLOTPICK_HEAVY_SLOTS=" " SLOTPICK_HEAVY_OK=" " SLOTPICK_HOLD_OK=1 SLOTPICK_TAGHINT='gated1 #555'
run() { local fill=$1 now; now=$(date +%s); : > "$T/shadow.jsonl"
  { for x in 9 4 9 4; do echo "$x $((now - 200))"; done; for i in $(seq 1 "$fill"); do echo "# $((now - 100)) filler line $i"; done; } > "$T/ledger"
  out=$(bash "$T/slotpick.sh" b c 9 4 2> "$T/err"); rc=$?; sleep 2
  v3=$(tail -n 1 "$T/shadow.jsonl" | grep -o '"v3": {"out": "[^"]*"' | cut -d'"' -f6); same=$(tail -n 1 "$T/shadow.jsonl" | grep -o '"same": [a-z]*' | cut -d' ' -f2)
  echo "  ledger of $((fill + 4)) lines before the call, $(wc -l < "$T/ledger") after; bash answered '$out' (exit $rc: $(grep -o 'PACE:.*' "$T/err" | head -n 1 | cut -c1-90)); shadow engine answered '$v3'; same=$same"; }
echo "A. the four starts on worker_b are the oldest lines of a 704-line ledger (the pick trims them away)"; run 700
[ "$same" = true ] && [ "$out" = "$v3" ] || { echo "  DIFFERENT: the shadow did not see the ledger bash decided on"; bad=1; }
echo "B. control: the same four starts in a 104-line ledger (nothing is trimmed)"; run 100
[ "$same" = true ] && [ "$out" = "$v3" ] || { echo "  DIFFERENT in the control"; bad=1; }
echo "  hand-off files left beside the ledger: $(ls "$T" | grep -c v3cut)"; ls "$T" | grep -q v3cut && bad=1
# C. the engine DECIDING (its shim in the picker's place, no shadow): the same 704-line ledger. It reads the ledger under
# the lock before any cut, so it must answer as bash did in case A, and leave the ledger cut as bash leaves it.
rm -f "$T/SCHED-V3-SHADOW"; cp "$HERE/../slotpick.sh" "$T/slotpick.sh"; now=$(date +%s)
{ for x in 9 4 9 4; do echo "$x $((now - 200))"; done; for i in $(seq 1 700); do echo "# $((now - 100)) filler line $i"; done; } > "$T/ledger"
eout=$(bash "$T/slotpick.sh" b c 9 4 2> "$T/err"); erc=$?
echo "C. the engine deciding on the 704-line ledger: answered '$eout' (exit $erc: $(grep -o 'PACE:.*' "$T/err" | head -n 1 | cut -c1-90)); ledger $(wc -l < "$T/ledger") lines after"
cbad=0; [ "$eout" = b ] && [ $erc = 0 ] && grep -q "PACE: worker_b(load5 60.0 + 4 pick(s) x 10 = 100.00 over hold 90)" "$T/err" && [ "$(wc -l < "$T/ledger")" = 601 ] || { echo "  DIFFERENT: the deciding engine did not count the old starts, or did not cut the ledger as bash does"; cbad=1; }
[ $cbad = 0 ] && echo "SHADOW-TRIM-DECIDING: PASS" || echo "SHADOW-TRIM-DECIDING: FAIL"
[ $bad = 0 ] && echo "SHADOW-TRIM: PASS" || echo "SHADOW-TRIM: FAIL"; [ $cbad = 0 ] || bad=1; exit $bad
