# lp-pick.ordered.new.sh (L6 5 Dec 20:4xZ, STAGED with the ordered picker; design /var/tmp/lane_six/PICKER-DESIGN.md): source it AFTER
# /tmp/lane_six/lp.sh in a NEW launcher; it replaces pick(). Running launchers keep the pick() bash already read.
# Flag OFF (no rr/PICKER-ORDERED): exactly lp.sh's pick (480 tries, the autocover yield, okhead after the pick, "" after 4 h).
# Flag ON: one waiter per row (SLOTPICK_WAITER_ID=<launcher>:<tag>, so every retry keeps its first enqueue time); no 480 bound and
# no yield (covers are waiters too); the PR head is re-checked every 10th try (okhead prints "SKIP #N tag: head now ..." and
# pick returns ""); a 24 h ceiling prints STALLED-24H (graded NO DATA), never "no pick"; HOLD-FASTPOLL (this row is the head and
# PACE holds) re-polls in LP_FAST_S (5) s, any other HOLD in LP_SLEEP_S (30) s.
pick() { local s i
  if [ ! -e "${SLOTPICK_ORDERED_FLAG:-/var/tmp/example-lane/rr/PICKER-ORDERED}" ]; then
    for i in $(seq 1 480); do
      if [ -n "$(find "${LP_WAITDIR:-/var/tmp/example-lane/rr/launch}" -maxdepth 1 -name '.autocover-wait-*' -mmin -20 2>/dev/null | head -n 1)" ]; then sleep "${LP_YIELD_S:-30}"; continue; fi
      s=$(SLOTPICK_TAGHINT="$1 #$2" SLOTPICK_DB=$3 SLOTPICK_HOLD_OK=1 bash slotpick.sh </dev/null 2>/dev/null)
      if [ -n "$s" ] && [ "$s" != HOLD ]; then
        if [ -n "${H:-}" ] && [[ "$2" =~ ^[0-9]+$ ]] && ! okhead "$2" "$H" "$1" >&2; then echo ""; return; fi
        echo "$s"; return; fi; sleep 30; done; echo ""; return; fi
  local wid t0 ceil; wid="${LP_UNIT:-$(basename "$0" .sh)}:$1"; t0=$(date +%s); ceil=${LP_CEIL_S:-86400}
  for ((i = 1; ; i++)); do
    if [ $(( $(date +%s) - t0 )) -ge "$ceil" ]; then echo "STALLED-24H #$2 $1: no slot in $(( ceil / 3600 )) h of ordered waiting (NO DATA; re-queue)" >&2; echo ""; return; fi
    if [ $(( i % 10 )) = 0 ] && [ -n "${H:-}" ] && [[ "$2" =~ ^[0-9]+$ ]] && ! okhead "$2" "$H" "$1" >&2; then echo ""; return; fi
    s=$(SLOTPICK_WAITER_ID="$wid" SLOTPICK_FASTPOLL_OK=1 SLOTPICK_TAGHINT="$1 #$2" SLOTPICK_DB=$3 SLOTPICK_HOLD_OK=1 bash slotpick.sh </dev/null 2>/dev/null)
    case "$s" in
      HOLD-FASTPOLL) sleep "${LP_FAST_S:-5}";;
      ""|HOLD|PAUSED) sleep "${LP_SLEEP_S:-30}";;
      *) if [ -n "${H:-}" ] && [[ "$2" =~ ^[0-9]+$ ]] && ! okhead "$2" "$H" "$1" >&2; then echo ""; return; fi
         echo "$s"; return;;
    esac; done; }
