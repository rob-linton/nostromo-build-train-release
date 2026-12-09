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
# L6 10 Dec (XO 14:06Z; measured: rows were killed by the 4 h outer timeouts while still in line): the wait is WALL-CLOCK,
# L6_PICK_WAIT_S (14400) from the first ask; the 30 s retry is LP_SLEEP_S. Its give-up writes the countable WAIT-EXPIRED line.
# L6 9 Dec (XO 14:5xZ MAJOR, release 39: covers started at signed heads voided #86105 and #86149): l6_signed <PR> <head40> is true when the
# signer's live-sign list (L9's writer, /var/tmp/lane-nine/live-signs.tsv: "# written <epoch> ..." then "PR<TAB>head40<TAB>base<TAB>epoch")
# names that PR at exactly that head. A missing, unreadable or stale list (older than L6_SIGNS_MAX_AGE_S, 600 s) is UNKNOWN and reads
# false, so a row still launches (XO: fail toward launching; a stale file never strands a row).
l6_signed() { local f=${L6_SIGNS:-/var/tmp/lane-nine/live-signs.tsv} w; [ -r "$f" ] || return 1
  w=$(head -n 1 "$f" | awk '$1=="#" && $2=="written" {print $3}'); [[ "$w" =~ ^[0-9]+$ ]] || return 1
  [ $(( $(date +%s) - w )) -le "${L6_SIGNS_MAX_AGE_S:-600}" ] || return 1
  awk -F'\t' -v p="$1" -v h="$2" 'NR > 1 && $1 == p && $2 == h {f = 1} END {exit !f}' "$f"; }
l6_signed_skip() { echo "SIGNED-HEAD $1 #$2 ${3:0:8}: the head holds a live sign (live-signs.tsv); not started" >&2
  echo "$(date -u +%FT%TZ) SIGNED-HEAD $1-${3:0:8} pr=$2 head=${3:0:8}" >> "${L6_SIGNED_LOG:-/var/tmp/example-lane/rr/signed-head-skips.log}"; }
pick() { local s i=0 f=0 t0; t0=$(date +%s); while [ $(( $(date +%s) - t0 )) -lt "${L6_PICK_WAIT_S:-14400}" ]; do
  if [ -n "$(find "${LP_WAITDIR:-/var/tmp/example-lane/rr/launch}" -maxdepth 1 -name '.autocover-wait-*' -mmin -20 2>/dev/null | head -n 1)" ]; then sleep "${LP_YIELD_S:-30}"; i=$((i + 1)); continue; fi
  if [ -n "${H:-}" ] && [[ "$2" =~ ^[0-9]+$ ]] && l6_signed "$2" "$H"; then l6_signed_skip "$1" "$2" "$H"; echo ""; return; fi
  s=$(SLOTPICK_FASTPOLL_OK=1 SLOTPICK_TAGHINT="$1 #$2" SLOTPICK_DB=$3 SLOTPICK_HOLD_OK=1 bash slotpick.sh </dev/null 2>/dev/null)
  if [ "$s" = HOLD-FASTPOLL ]; then f=$((f + 1)); [ $((f % 6)) = 0 ] && i=$((i + 1)); sleep "${LP_FAST_S:-5}"; continue; fi
  if [ -n "$s" ] && [ "$s" != HOLD ]; then
    if [ -n "${H:-}" ] && [[ "$2" =~ ^[0-9]+$ ]] && ! okhead "$2" "$H" "$1" >&2; then echo ""; return; fi
    echo "$s"; return; fi; i=$((i + 1)); sleep "${LP_SLEEP_S:-30}"; done; echo ""; }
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
# L6 8 Dec (XO 15:18 AEDT, observer; with -54; CANDIDATE): every placement ends in exactly ONE line in rr/placements.log (rr/placed.sh).
# okhead and pick keep their bodies and gain a NOT-LAUNCHED line on their refusals (head-moved, no-pick); okhead also exports
# L6_PLACE_PR/L6_PLACE_HEAD for layer 1 (detached-rr.py). res() is the backstop: when no line for <tag>-<h8> was written in the
# last 300 s (layer 1 writes LAUNCHED or refused for every call that reaches it), it writes NOT-LAUNCHED with the why word and the
# first refusing line of the output it was given; and with no DETACHED-LAUNCH line it prints the output WHOLE (one line).
# Tag in res(): the caller's TP (gate/rowsr/rows/rq/chat), else gated<sfx> (gated()), by bash dynamic scope.
. "${L6_PLACED_SH:-/var/tmp/example-lane/rr/placed.sh}"
# Fix 1 (XO 16:06): wrap only when the saved body does not exist yet, so a second `. lp.sh` never makes a wrapper call itself.
declare -F lp_okhead_body >/dev/null || eval "lp_okhead_body() $(declare -f okhead | tail -n +2)"
okhead() { local o r; export L6_PLACE_PR="$1" L6_PLACE_HEAD="$2"; o=$(lp_okhead_body "$@"); r=$?; [ -n "$o" ] && echo "$o"
  [ $r = 0 ] || [ "${3:-}" = arm ] || l6_placed NOT-LAUNCHED "${3:-row}-${2:0:8}" "$1" "$2" head-moved "$o" > /dev/null; return $r; }
# pick is NOT wrapped (XO 8 Dec, observer 16:35 AEDT): it keeps its own body under its own name, so every launcher edit of the form
# eval "$(declare -f pick | sed ...)" (tests-lane hint on/off, #0 class hint, l6-run2 yield, slot list, pick0 rename) still reaches the
# SLOTPICK_TAGHINT and `bash slotpick.sh` text. The give-up path (480 tries ran out) gets ONE call to l6_pick_gaveup, injected just before
# pick's last `echo ""`; an edited copy carries the call with it. Injected once per definition (a second `. lp.sh` re-defines pick, then
# injects again); a pick() with no final `echo ""` is left as it is, with one LP-PICK-INJECT-FAIL line on stderr (loud, never silent).
# l6_wx <tag> <PR> <head40> <text> (L6 10 Dec, XO 14:06Z): one countable line "<iso> WAIT-EXPIRED <tag> <head8> pr=<PR> <text>" in
# rr/wait-expired.log (L6_WX_LOG), and, when the helper that waited is known (L6_CALL, set by the header's wrappers), the re-place
# record rr/wait-expired/<tag>-<head8>.call (L6_WX_DIR) holding that call; the re-placer relaunches it at the PR's current head.
l6_wx() { local d=${L6_WX_DIR:-/var/tmp/example-lane/rr/wait-expired} l=${L6_WX_LOG:-/var/tmp/example-lane/rr/wait-expired.log} k="$1-${3:0:8}"
  echo "$(date -u +%FT%TZ) WAIT-EXPIRED $1 ${3:0:8} pr=$2 $4" >> "$l" 2>/dev/null
  if [ -n "${L6_CALL:-}" ]; then mkdir -p "$d" 2>/dev/null && printf '%s\n' "$L6_CALL" > "$d/.$k.tmp" && mv -f "$d/.$k.tmp" "$d/$k.call"; fi; }
l6_pick_gaveup() { local w="WAIT-EXPIRED $1 ${H:0:8}: pick waited ${L6_PICK_WAIT_S:-14400} s (wall clock) for a slot; re-placed at the current head by the re-placer"
  l6_wx "$1" "$2" "${H:-}" "pick"; l6_placed_recent "$1-${H:0:8}" || l6_placed NOT-LAUNCHED "$1-${H:0:8}" "$2" "${H:-}" no-pick "$w" > /dev/null; }
if ! declare -f pick | grep -q l6_pick_gaveup; then
  lp_pick_new=$(declare -f pick | awk '{L[NR]=$0} END {k=0; for (i=NR;i>0;i--) if (L[i] ~ /^    echo ""$/) {k=i; break}; for (i=1;i<=NR;i++) {if (i==k) print "    l6_pick_gaveup \"$@\";"; print L[i]}}')
  if grep -q l6_pick_gaveup <<< "$lp_pick_new"; then eval "$lp_pick_new"; else echo "LP-PICK-INJECT-FAIL: pick() has no final echo \"\" line; this launcher writes no no-pick placement line" >&2; fi
  unset lp_pick_new
fi
declare -F lp_res_body >/dev/null || eval "lp_res_body() $(declare -f res | tail -n +2)"
res() { local o=$1 r tg; r=$(lp_res_body "$o"); tg="${TP:-gated${sfx:-}}-${H:0:8}"
  grep -qa 'DETACHED-LAUNCH' <<< "$o" || r="$r WHOLE: $(tr '\n\t' '  ' <<< "$o" | cut -c1-3000)"
  if ! grep -qa 'DETACHED-LAUNCH rc=0' <<< "$o" && ! l6_placed_recent "$tg"; then l6_placed NOT-LAUNCHED "$tg" "${p:-}" "${H:-}" "$(l6_why "$o")" "$(l6_first "$o")" > /dev/null; r="$r NOT-LAUNCHED($(l6_why "$o"))"; fi
  echo "$r"; }
# Optional (XO 16:06): rawgate places no PR row, so it clears L6_PLACE_PR to "-" (else a layer-1 line could carry the last okhead's PR).
declare -F lp_rawgate_body >/dev/null || eval "lp_rawgate_body() $(declare -f rawgate | tail -n +2)"
rawgate() { export L6_PLACE_PR=- L6_PLACE_HEAD="${2:-}"; lp_rawgate_body "$@"; }
