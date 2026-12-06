# lp.sh (L6 5 Dec 02:2xZ): sourced by postcut launchers after their header. Long pick (4 h, not 30 min) and a chat()
# that picks the slot itself: queue-X-chatfull.sh with no L6_SLOT runs slotpick once and, on HOLD, launches NOTHING
# and prints no line the res() filter keeps (l3c15216 / l3c14941 vanished that way).
# L6 5 Dec 04:1xZ: re-check the PR head AFTER the pick (the caller's local H, by bash dynamic scope): a pick can wait 4 h and the
# head can move meanwhile (l1md15759 passed okhead at 795b87c4, then #85759 moved to d282abde). A moved head = no slot (SKIP).
# L6 5 Dec (XO, autocover (b)): yield while an autocover cover waits for a slot (a fresh rr/launch/.autocover-wait-* file, under
# 20 min old), so the cover wins the next PACE window instead of losing every one to this 30 s loop.
pick() { local s i; for i in $(seq 1 480); do
  if [ -n "$(find "${LP_WAITDIR:-/var/tmp/example-lane/rr/launch}" -maxdepth 1 -name '.autocover-wait-*' -mmin -20 2>/dev/null | head -n 1)" ]; then sleep "${LP_YIELD_S:-30}"; continue; fi
  s=$(SLOTPICK_TAGHINT="$1 #$2" SLOTPICK_DB=$3 SLOTPICK_HOLD_OK=1 bash slotpick.sh </dev/null 2>/dev/null)
  if [ -n "$s" ] && [ "$s" != HOLD ]; then
    if [ -n "${H:-}" ] && [[ "$2" =~ ^[0-9]+$ ]] && ! okhead "$2" "$H" "$1" >&2; then echo ""; return; fi
    echo "$s"; return; fi; sleep 30; done; echo ""; }
chat() { local p=$1 H=$2 TP=$3 s o; okhead $p $H $TP || return; s=$(pick $TP $p 0); [ -n "$s" ] || { echo "SKIP #$p $TP: no pick"; return; }
  o=$(L6_SLOT=$s L6_CHATTAG=$TP L6_ENV_U=1 timeout 600 bash queue-X-chatfull.sh $H 2>&1)
  echo "#$p $TP-${H:0:8}-$s :: $(res "$o")$(echo "$o" | grep -ac DETACHED-LAUNCH | sed 's/^0$/ NO-LAUNCH-LINE/;s/^[1-9].*$//')"; }
