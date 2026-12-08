# lp.sh (L6 5 Dec 02:2xZ): sourced by postcut launchers after their header. Long pick (4 h, not 30 min) and a chat()
# that picks the slot itself: queue-X-chatfull.sh with no L6_SLOT runs slotpick once and, on HOLD, launches NOTHING
# and prints no line the res() filter keeps (l3c15216 / l3c14941 vanished that way).
# L6 5 Dec 04:1xZ: re-check the PR head AFTER the pick (the caller's local H, by bash dynamic scope): a pick can wait 4 h and the
# head can move meanwhile (l1md15759 passed okhead at 795b87c4, then #85759 moved to d282abde). A moved head = no slot (SKIP).
# L6 5 Dec (XO, autocover (b)): yield while an autocover cover waits for a slot (a fresh rr/launch/.autocover-wait-* file, under
# 20 min old), so the cover wins the next PACE window instead of losing every one to this 30 s loop.
# 8 Dec (observer 14:06 AEDT; proposed by the build-train session): the head's fast poll. The call asks with
# SLOTPICK_FASTPOLL_OK=1; the answer HOLD-FASTPOLL means "this row is the head and only pacing holds it": ask again in
# LP_FAST_S (5) s instead of 30. It is never a slot. Six fast asks count as one of the 480, so a head held for hours
# still gives up after about the same time as before (480 x 34 s; now also 2,880 x 9 s at the most).
pick() { local s i=0 f=0; while [ $i -lt 480 ]; do
  if [ -n "$(find "${LP_WAITDIR:-/var/tmp/example-lane/rr/launch}" -maxdepth 1 -name '.autocover-wait-*' -mmin -20 2>/dev/null | head -n 1)" ]; then sleep "${LP_YIELD_S:-30}"; i=$((i + 1)); continue; fi
  s=$(SLOTPICK_FASTPOLL_OK=1 SLOTPICK_TAGHINT="$1 #$2" SLOTPICK_DB=$3 SLOTPICK_HOLD_OK=1 bash slotpick.sh </dev/null 2>/dev/null)
  if [ "$s" = HOLD-FASTPOLL ]; then f=$((f + 1)); [ $((f % 6)) = 0 ] && i=$((i + 1)); sleep "${LP_FAST_S:-5}"; continue; fi
  if [ -n "$s" ] && [ "$s" != HOLD ]; then
    if [ -n "${H:-}" ] && [[ "$2" =~ ^[0-9]+$ ]] && ! okhead "$2" "$H" "$1" >&2; then echo ""; return; fi
    echo "$s"; return; fi; i=$((i + 1)); sleep 30; done; echo ""; }
chat() { local p=$1 H=$2 TP=$3 s o; okhead $p $H $TP || return; s=$(pick $TP $p 0); [ -n "$s" ] || { echo "SKIP #$p $TP: no pick"; return; }
  o=$(L6_SLOT=$s L6_CHATTAG=$TP L6_ENV_U=1 timeout 600 bash queue-X-chatfull.sh $H 2>&1)
  echo "#$p $TP-${H:0:8}-$s :: $(res "$o")$(echo "$o" | grep -ac DETACHED-LAUNCH | sed 's/^0$/ NO-LAUNCH-LINE/;s/^[1-9].*$//')"; }
# L6 6 Dec 02:0xZ (XO + observer 12:46/12:48; launch-kind fix): a gate row whose gate list holds the exact token scripts/check-tests-lane.sh
# (or scripts/check-tests-lane.sh+<args>) is a full-suite row, but its pick hint ("<tag> #<PR>", "<tag> #int") names no check-tests-lane
# and its tag need not be l<N>tl<PR>, so rr/TL-CAP never saw it (l4g62x15499/15522 on worker_b at 01:45Z). gate() and rawgate() now pick
# with SLOTPICK_KIND=tests-lane for such a list, and with no kind otherwise. slotpick's regex is NOT widened. These definitions replace the
# header's gate() and any later rawgate() a launcher defines must be dropped (lp.sh is sourced after the header).
lp_tlkind() { local w; for w in $1; do case "$w" in scripts/check-tests-lane.sh|scripts/check-tests-lane.sh+*) echo tests-lane; return;; esac; done; }
lp_kpick() { local k; k=$(lp_tlkind "$4"); if [ -n "$k" ]; then SLOTPICK_KIND=$k pick "$1" "$2" "$3"; else pick "$1" "$2" "$3"; fi; }
gate() { local p=$1 H=$2 TP=$3 db=$4 G=$5; okhead $p $H $TP || return; local s; s=$(lp_kpick $TP $p $db "$G"); [ -n "$s" ] || { echo "SKIP #$p $TP: no pick"; return; }
  echo "#$p $TP-${H:0:8}-$s :: $(res "$(L6_SLOT=$s SLOTPICK_DB=$db L6_ENV_U=1 timeout 200 bash queue-X-gaterow.sh $H $TP "$G" 2>&1)")"; }
rawgate() { local TP=$1 H=$2 db=$3 G=$4; local s; s=$(lp_kpick $TP int $db "$G"); [ -n "$s" ] || { echo "SKIP $TP: no pick"; return; }
  echo "int $TP-${H:0:8}-$s :: $(res "$(L6_SLOT=$s SLOTPICK_DB=$db L6_ENV_U=1 SLOTPICK_TAGHINT="$TP int $G" timeout 200 bash queue-X-gaterow.sh $H $TP "$G" 2>&1)")"; }
