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
# L6 12 Dec (optimiser; PR-hour cut): a row whose EVERY step is one of the signer-pinned CI literals (rr file L6_CI_PINNED,
# /tmp/lane_six/ci-pinned-steps.txt: the exact T:rustfmt and T:flutter-analyze lines) may start on a signed head: the merge poster needs
# that step AT the signed head, and a red one only makes the poster refuse. The launcher exports L6_CI_ONLY_STEPS (the row's steps,
# one per line); queue-X-l1-rows-run.sh refuses (CI-ONLY-MISMATCH) when its real steps differ from that variable.
l6_ci_only_ok() { local v=${L6_CI_ONLY_STEPS:-} pf=${L6_CI_PINNED:-/tmp/lane_six/ci-pinned-steps.txt} l n=0; [ -n "$v" ] && [ -r "$pf" ] || return 1
  while IFS= read -r l; do [ -z "$l" ] && continue; grep -qxF -- "$l" "$pf" || return 1; n=$((n + 1)); done <<< "$v"; [ $n -gt 0 ]; }
l6_signed_skip() { echo "SIGNED-HEAD $1 #$2 ${3:0:8}: the head holds a live sign (live-signs.tsv); not started" >&2
  echo "$(date -u +%FT%TZ) SIGNED-HEAD $1-${3:0:8} pr=$2 head=${3:0:8}" >> "${L6_SIGNED_LOG:-/var/tmp/example-lane/rr/signed-head-skips.log}"; }
# L6 10 Dec (XO order; staged, not installed): HEAD RECHECK AFTER THE PICK, WITH THE SLOT GIVEN BACK. lp_postpick <tag> <PR> <slot>
# runs right after slotpick answered a slot (pick() below; the header's lpick() calls it too) and prints the slot (launch as today)
# or nothing (the helper prints its SKIP "no pick" line). It compares the PR against the H in scope (the helper's local H, or the
# H= given on the pick call itself: the RED-proof form "s=$(H=<prhead> pick ...)" checks the PR head it was keyed on).
#  1. no H, or a non-PR row (rawgate's "int"): the slot, no check (as before).
#  2. a FRESH head cache (rr/pr-heads.tsv, headcache-writer.sh: "# written <epoch>" then PR<TAB>head40 for OPEN PRs; fresh = at most
#     L6_PP_CACHE_MAX_AGE_S, 180 s, old; 0 = never use it) that lists the PR at exactly H: the slot, no gh call. Any other cache
#     answer (stale, missing, PR unlisted, another head) proves nothing (the cache may be older than H) and gh decides.
#  3. gh (the launcher's cur): "H OPEN" -> the slot. No answer twice (L6_PP_RETRY_S, 5 s, apart) -> UNKNOWN: the slot, and one
#     HEAD-UNKNOWN-AFTER-PICK line (fail toward launching; L6_PP_ON_UNKNOWN=skip restores the old skip). Any other answer ->
#     okhead (today's SKIP line on stderr and NOT-LAUNCHED head-moved placement), and if it refuses: the slot is given back
#     (lp_slot_release), one line "<iso> HEAD-MOVED-AFTER-PICK <tag> #<PR> want <h8> now <h8> state <STATE> slot <s> release=<r>"
#     goes to L6_PP_LOG (rr/head-moved-after-pick.log), and nothing is printed.
# lp_slot_release <slot> <tag> <PR>: slotpick keeps NO reservation except its ledger line "<slot> <epoch>" (and, with
# rr/PICK-CHARGE-BY-KIND, a "# <epoch> CHARGE <slot> <c>" line just before it). That line is the whole cost of an unused pick: for
# 90 s it counts as one more job queued on that slot, for the host's start gap (20/30/120 s) no other row starts on that host, and
# for SLOTPICK_CHARGE_S (300 s) it adds its charge to the host's load against LOAD-HOLD; fill-read and the watchdog count it as a
# start. Releasing = deleting exactly that line (and its CHARGE line) under the ledger's own lock ($LED.lock, fd 9, the picker's
# flock). Our line is the LAST "<slot> <epoch>" line at or before the epoch of this row's answer in slotpick-answers.log (the
# picker writes the ledger line and then the answer while it holds the lock, so no other pick of that slot can fall between);
# with no answer line (the v3 engine writes none) the bound is now. Prints released@<epoch>, no-line, lock-busy or no-ledger.
lp_pp_cached() { local f=${L6_PP_HEADCACHE:-/var/tmp/example-lane/rr/pr-heads.tsv} m=${L6_PP_CACHE_MAX_AGE_S:-180} w
  [[ "$m" =~ ^[0-9]+$ ]] && [ "$m" -gt 0 ] && [ -r "$f" ] || return 1
  w=$(head -n 1 "$f" | awk '$1=="#" && $2=="written" {print $3}'); [[ "$w" =~ ^[0-9]+$ ]] || return 1
  [ $(( $(date +%s) - w )) -le "$m" ] || return 1
  awk -F'\t' -v p="$1" -v h="$2" 'NR > 1 && $1 == p && $2 == h {f = 1} END {exit !f}' "$f"; }
lp_slot_release() { local s=$1 led=${L6_PP_LEDGER:-${SLOTPICK_LEDGER:-/var/tmp/example-lane/rr/slotpick-recent.txt}} al hi
  al=${L6_PP_ANSWERS:-${SLOTPICK_ANSWERS_LOG:-$(dirname "$led")/slotpick-answers.log}}; [ -f "$led" ] || { echo no-ledger; return 1; }
  hi=$(tail -n "${L6_PP_ANSWERS_TAIL:-4000}" "$al" 2>/dev/null | awk -v s="$s" -v k=" $2 #$3 " '$NF == s && index(" " $0 " ", k) {t = $1} END {print t}')
  [[ "$hi" =~ ^[0-9]+$ ]] || hi=$(date +%s)
  ( exec 9>>"$led.lock"; flock -w "${L6_PP_LOCK_WAIT_S:-30}" 9 || { echo lock-busy; exit 1; }
    read -r ln lt cl < <(awk -v s="$s" -v hi="$hi" -v lo=$((hi - ${L6_PP_RELEASE_WIN_S:-300})) '$1 == "#" && $3 == "CHARGE" && $4 == s {c[$2] = NR; next}
      NF == 2 && $1 == s && $2 ~ /^[0-9]+$/ && $2 >= lo && $2 <= hi {n = NR; t = $2; k = c[$2] + 0} END {print n + 0, t + 0, k + 0}' "$led")
    [ "${ln:-0}" -gt 0 ] || { echo no-line; exit 1; }
    tf="$led.pprel.$BASHPID"; awk -v a="$ln" -v b="$cl" 'NR != a && NR != b' "$led" > "$tf" && mv -f "$tf" "$led" && echo "released@$lt" ); }   # tf set first: $BASHPID in a redirection is the child's
lp_postpick() { local t=$1 p=$2 s=$3 c= o r n
  if [ -z "${H:-}" ] || ! [[ "$p" =~ ^[0-9]+$ ]] || lp_pp_cached "$p" "$H"; then echo "$s"; return 0; fi
  if declare -F cur >/dev/null; then c=$(cur "$p" 2>/dev/null); [ -n "$c" ] || { sleep "${L6_PP_RETRY_S:-5}"; c=$(cur "$p" 2>/dev/null); }
    [ "${c%% *}" = "$H" ] && [ "${c##* }" = OPEN ] && { echo "$s"; return 0; }
    if [ -z "$c" ] && [ "${L6_PP_ON_UNKNOWN:-launch}" != skip ]; then
      echo "$(date -u +%FT%TZ) HEAD-UNKNOWN-AFTER-PICK $t #$p want ${H:0:8} slot $s: no head from gh twice; launched" >> "${L6_PP_LOG:-/var/tmp/example-lane/rr/head-moved-after-pick.log}" 2>/dev/null
      echo "$s"; return 0; fi; fi
  o=$(okhead "$p" "$H" "$t"); r=$?; [ -n "$o" ] && echo "$o" >&2; [ $r = 0 ] && { echo "$s"; return 0; }
  n=$(sed -n "s/.*head now '\([^']*\)'.*/\1/p" <<< "$o" | head -n 1); [ -n "$n" ] || n=$c; [[ "$n" == *" "* ]] || n="${n:--} -"
  r=$(lp_slot_release "$s" "$t" "$p" 2>/dev/null)
  echo "$(date -u +%FT%TZ) HEAD-MOVED-AFTER-PICK $t #$p want ${H:0:8} now $(c=${n%% *}; echo "${c:0:8}") state ${n##* } slot $s release=${r:-failed}" >> "${L6_PP_LOG:-/var/tmp/example-lane/rr/head-moved-after-pick.log}" 2>/dev/null
  echo ""; }
pick() { local s i=0 f=0 t0; t0=$(date +%s); while [ $(( $(date +%s) - t0 )) -lt "${L6_PICK_WAIT_S:-14400}" ]; do
  if [ -n "$(find "${LP_WAITDIR:-/var/tmp/example-lane/rr/launch}" -maxdepth 1 -name '.autocover-wait-*' -mmin -20 2>/dev/null | head -n 1)" ]; then sleep "${LP_YIELD_S:-30}"; i=$((i + 1)); continue; fi
  if [ -n "${H:-}" ] && [[ "$2" =~ ^[0-9]+$ ]] && l6_signed "$2" "$H"; then if l6_ci_only_ok; then [ -n "${_ciok:-}" ] || { echo "SIGNED-HEAD-CI-ALLOWED $1 #$2 ${H:0:8}: only the signer-pinned T:rustfmt/T:flutter-analyze steps (optimiser 12 Dec)" >&2; _ciok=1; }; else l6_signed_skip "$1" "$2" "$H"; echo ""; return; fi; fi
  s=$(SLOTPICK_FASTPOLL_OK=1 SLOTPICK_TAGHINT="$1 #$2" SLOTPICK_DB=$3 SLOTPICK_HOLD_OK=1 bash slotpick.sh </dev/null 2>/dev/null)
  if [ "$s" = HOLD-FASTPOLL ]; then f=$((f + 1)); [ $((f % 6)) = 0 ] && i=$((i + 1)); sleep "${LP_FAST_S:-5}"; continue; fi
  if [ -n "$s" ] && [ "$s" != HOLD ]; then
    lp_postpick "$1" "$2" "$s"; return; fi; i=$((i + 1)); sleep "${LP_SLEEP_S:-30}"; done; echo ""; }
chat() { local p=$1 H=$2 TP=$3 s o; okhead $p $H $TP || return; s=$(pick $TP $p 0); [ -n "$s" ] || { echo "SKIP #$p $TP: no pick"; return; }
  o=$(L6_SLOT=$s L6_CHATTAG=$TP L6_ENV_U=1 timeout 600 bash queue-X-chatfull.sh $H 2>&1)
  echo "#$p $TP-${H:0:8}-$s :: $(res "$o")$(echo "$o" | grep -ac DETACHED-LAUNCH | sed 's/^0$/ NO-LAUNCH-LINE/;s/^[1-9].*$//')"; }
# L6 6 Dec 02:0xZ (XO + observer 12:46/12:48; launch-kind fix): a gate row whose gate list holds the exact token scripts/check-tests-lane.sh
# (or scripts/check-tests-lane.sh+<args>) is a full-suite row, but its pick hint ("<tag> #<PR>", "<tag> #int") names no check-tests-lane
# and its tag need not be l<N>tl<PR>, so rr/TL-CAP never saw it (l4g62x15499/15522 on worker_b at 01:45Z). gate() and rawgate() now pick
# with SLOTPICK_KIND=tests-lane for such a list, and with no kind otherwise. slotpick's regex is NOT widened. These definitions replace the
# header's gate() and any later rawgate() a launcher defines must be dropped (lp.sh is sourced after the header).
lp_tlkind() { local w; for w in $1; do case "$w" in scripts/check-tests-lane.sh|scripts/check-tests-lane.sh+*) echo tests-lane; return;; esac; done; }
# lp-tlhint (build-train session 10 Dec, observer YES; the 08:46Z stall: l8gx15256 asked with SLOTPICK_KIND=tests-lane and hint
# "l8gx15256 #85256", so the picker's TL-CAP capped it while rule 1 (rr/ORDERED-K), which sees only the recorded hint, counted it
# as the first non-tests-lane waiter and held every other row behind it). A tests-lane-kind pick now also says so in its hint:
# lp_tlpick is a copy of pick AS IT IS AT THE CALL (a launcher's own `eval "$(declare -f pick | sed ...)"` edits included) whose
# SLOTPICK_TAGHINT="..." gets " check-tests-lane" appended unless that text already holds it (a launcher that already turned the
# tests-lane hint on is left exactly as it is). pick() itself and every call without the tests-lane kind are unchanged. If the
# copy cannot be made, the old call runs (fail toward today's behaviour, one LP-TLHINT-FAIL line on stderr).
lp_tlpick_def() { local d; d=$(declare -f pick | sed -e '1s/^pick ()/lp_tlpick ()/' -e '/check-tests-lane/!s/SLOTPICK_TAGHINT="\([^"]*\)"/SLOTPICK_TAGHINT="\1 check-tests-lane"/')
  [[ "$d" == "lp_tlpick ()"* ]] && [[ "$d" == *'check-tests-lane"'* ]] && eval "$d"; }
lp_kpick() { local k; k=$(lp_tlkind "$4"); if [ -n "$k" ]; then
    if lp_tlpick_def; then SLOTPICK_KIND=$k lp_tlpick "$1" "$2" "$3"; else echo "LP-TLHINT-FAIL: no tests-lane hint copy of pick; asking as before" >&2; SLOTPICK_KIND=$k pick "$1" "$2" "$3"; fi
  else pick "$1" "$2" "$3"; fi; }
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
# HEADGATE slot give-back (L6 12 Dec; ships with rr/headgate.sh, the runners' pre-launch head check). When the runner's output holds
# a "HEADGATE-REFUSED <tag> <sha8> #<PR>: ..." line and no DETACHED-LAUNCH, the slot this helper picked is given back with lp_slot_release,
# keyed as the pick was (pick "$TP" "$p": hint "<TP> #<p>"): slot = the helper's $s, tag = $TP, PR = $p (bash dynamic scope; each falls
# back to the refusal line's own tag/PR; no slot-like $s = no release). One line in rr/headgate.log (L6_HEADGATE_LOG):
# "<UTC> HEADGATE-SLOT-RELEASE pr=<PR> tag=<tag> slot=<s> release=<released@epoch|no-line|lock-busy|no-ledger|failed|no-slot>".
# Prints "SLOT-RELEASE=<word>" for res() to append. Output with no HEADGATE-REFUSED line never reaches it (res() unchanged for it).
lp_hg_release() { local l t q sl rel _x
  l=$(grep -a -m1 '^HEADGATE-REFUSED ' <<< "$1"); read -r _x t _x q _x <<< "$l"; q=${q#\#}; q=${q%:}
  [ -n "${TP:-}" ] && t=$TP; [ -n "${p:-}" ] && q=$p; sl=${s:-}
  if [[ "$sl" =~ ^[0-9a-z]{1,3}$ ]]; then rel=$(lp_slot_release "$sl" "$t" "$q" 2>/dev/null); rel=${rel:-failed}; else rel=no-slot; fi
  echo "$(date -u +%FT%TZ) HEADGATE-SLOT-RELEASE pr=$q tag=$t slot=${sl:--} release=$rel" >> "${L6_HEADGATE_LOG:-/var/tmp/example-lane/rr/headgate.log}" 2>/dev/null
  echo "SLOT-RELEASE=$rel"; }
# DRAFT ONE-ROW / STRIP AT CUT slot give-back (L6 12 Dec (Captain 08:09Z (a) / optimiser (A)); STRIP AT CUT: Captain via the optimiser): the
# same give-back for a "REFUSE-DRAFT <tag> #<PR> <head8>: <why>" or "STRIPPED-AT-CUT EMPTY <tag> #<PR> ..." line (rr/headgate.sh, printed by a
# runner before or after its own pick; either way this helper's pick $s is unused). One line "<UTC> DRAFTONE-SLOT-RELEASE ..." in
# rr/draft-one.log (L6_DRAFTONE_LOG) or "<UTC> STRIP-SLOT-RELEASE ..." in rr/strip-at-cut.log (L6_SAC_LOG). Prints "SLOT-RELEASE=<word>".
lp_dr_release() { local l t q sl rel _x w=DRAFTONE-SLOT-RELEASE lg=${L6_DRAFTONE_LOG:-/var/tmp/example-lane/rr/draft-one.log}
  l=$(grep -a -m1 -E '^REFUSE-DRAFT |^STRIPPED-AT-CUT EMPTY ' <<< "$1")
  case "$l" in STRIPPED-AT-CUT*) read -r _x _x t q _x <<< "$l"; w=STRIP-SLOT-RELEASE; lg=${L6_SAC_LOG:-/var/tmp/example-lane/rr/strip-at-cut.log};; *) read -r _x t q _x <<< "$l";; esac; q=${q#\#}
  [ -n "${TP:-}" ] && t=$TP; [ -n "${p:-}" ] && q=$p; sl=${s:-}
  if [[ "$sl" =~ ^[0-9a-z]{1,3}$ ]]; then rel=$(lp_slot_release "$sl" "$t" "$q" 2>/dev/null); rel=${rel:-failed}; else rel=no-slot; fi
  echo "$(date -u +%FT%TZ) $w pr=$q tag=$t slot=${sl:--} release=$rel" >> "$lg" 2>/dev/null
  echo "SLOT-RELEASE=$rel"; }
declare -F lp_res_body >/dev/null || eval "lp_res_body() $(declare -f res | tail -n +2)"
res() { local o=$1 r tg; r=$(lp_res_body "$o"); tg="${TP:-gated${sfx:-}}-${H:0:8}"
  grep -qa '^HEADGATE-REFUSED ' <<< "$o" && ! grep -qa 'DETACHED-LAUNCH' <<< "$o" && r="$r $(lp_hg_release "$o")"   # HEADGATE give-back (lp_hg_release above)
  grep -qaE '^REFUSE-DRAFT |^STRIPPED-AT-CUT EMPTY ' <<< "$o" && ! grep -qaE '^HEADGATE-REFUSED |DETACHED-LAUNCH' <<< "$o" && r="$r $(lp_dr_release "$o")"   # DRAFT ONE-ROW / STRIP AT CUT give-back (lp_dr_release above)
  grep -qa 'DETACHED-LAUNCH' <<< "$o" || r="$r WHOLE: $(tr '\n\t' '  ' <<< "$o" | cut -c1-3000)"
  if ! grep -qa 'DETACHED-LAUNCH rc=0' <<< "$o" && ! l6_placed_recent "$tg"; then l6_placed NOT-LAUNCHED "$tg" "${p:-}" "${H:-}" "$(l6_why "$o")" "$(l6_first "$o")" > /dev/null; r="$r NOT-LAUNCHED($(l6_why "$o"))"; fi
  echo "$r"; }
# Optional (XO 16:06): rawgate places no PR row, so it clears L6_PLACE_PR to "-" (else a layer-1 line could carry the last okhead's PR).
declare -F lp_rawgate_body >/dev/null || eval "lp_rawgate_body() $(declare -f rawgate | tail -n +2)"
rawgate() { export L6_PLACE_PR=- L6_PLACE_HEAD="${2:-}"; lp_rawgate_body "$@"; }
