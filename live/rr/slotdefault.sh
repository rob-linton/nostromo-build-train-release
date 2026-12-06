# slotdefault.sh (L9 2 Dec, XO 02:56): SOURCED at the top of every queue-X file. When L6_SLOT is unset or empty it picks
# the slot through slotpick.sh (SLOTPICK_HEAVY=1 for heavy rows: cut pre-proofs and gated --all runs), never a fixed
# letter. No pick (PAUSED, every host unreadable or avoided) means NO launch: it exits 3 with the reason on stderr.
# A dryq.sh dry copy (/tmp/l6-dryq.*) never picks (a dry run must not count as a launch): it uses slot j's file, prints only.
if [ -z "${L6_SLOT:-}" ]; then
  case "$0" in
    */l6-dryq.*) L6_SLOT=j ;;
    *) _sd_heavy=${SLOTPICK_HEAVY:-0}
       case "$(basename "$0")" in queue-X-cut*pp*.sh) _sd_heavy=1 ;; esac
       [ "${L6_GATED_MODE:-}" = --all ] && _sd_heavy=1
       # L9 2 Dec 23:1xZ (XO GO): every row is assumed to have a test-DB step unless proven DB-free, so the picker honours
       # rr/SLOTPICK-AVOID-DB(.d) for it (SLOTPICK_DB=1); only the union queue (cargo check + Flutter, no DB) is exempt.
       # L9 4 Dec (XO, release 34: #85563 rows paced ~12 min): the launch's tag hint for slotpick's PRIO-PRS test (PACE only)
       _sd_hint="${SLOTPICK_TAGHINT:-$(basename "$0") $* ${L6_TAGSFX:-} ${U_TAG:-} ${L6_NX_TAGPFX:-}}"
       _sd_db=${SLOTPICK_DB:-1}; case "$(basename "$0")" in queue-X-l9union.sh) _sd_db=0 ;; esac
       L6_SLOT=$(SLOTPICK_TAGHINT="$_sd_hint" SLOTPICK_HOLD_OK=1 SLOTPICK_DB=$_sd_db SLOTPICK_HEAVY=$_sd_heavy bash "$(dirname "${BASH_SOURCE[0]}")/slotpick.sh" </dev/null || true)
       # L6 3 Dec (XO): slotpick prints HOLD when every host is over rr/LOAD-HOLD. The row never vanishes and never STARTS on a
       # host over the hold: nothing is queued while slotpick says HOLD (a row queued on a slot lock starts the moment that
       # slot frees, whatever the load, and the runner is not changed mid-cut). The launcher waits SLOTPICK_HOLD_SLEEP_S (60)
       # and re-picks until slotpick gives a slot (only hosts under the hold), up to SLOTPICK_HOLD_WAIT_S (14400 = 4 h); past
       # that it prints ONE fixed line, HELD-NOT-LAUNCHED <script> <args>, and exits 4 (relaunch it; never NOT-RUN).
       _sd_w=0
       while [ "$L6_SLOT" = HOLD ] && [ "$_sd_w" -lt "${SLOTPICK_HOLD_WAIT_S:-14400}" ]; do
         echo "slotdefault: slotpick HOLD (every host over rr/LOAD-HOLD); nothing queued; waiting 60 s, then re-pick (waited ${_sd_w} s)" >&2
         sleep "${SLOTPICK_HOLD_SLEEP_S:-60}"; _sd_w=$((_sd_w + 60))
         L6_SLOT=$(SLOTPICK_TAGHINT="$_sd_hint" SLOTPICK_HOLD_OK=1 SLOTPICK_DB=$_sd_db SLOTPICK_HEAVY=$_sd_heavy bash "$(dirname "${BASH_SOURCE[0]}")/slotpick.sh" </dev/null || true)
       done
       [ "$L6_SLOT" = HOLD ] && { echo "HELD-NOT-LAUNCHED $(basename "$0") $* : every host stayed over rr/LOAD-HOLD for ${_sd_w} s; nothing queued; relaunch it" >&2; exit 4; }
       case "$L6_SLOT" in ''|PAUSED) echo "ERROR: slotpick gave no slot (${L6_SLOT:-none}); not launching (no fixed-letter fallback)" >&2; exit 3 ;; esac
       echo "slotdefault: L6_SLOT unset -> picker chose $L6_SLOT (heavy=$_sd_heavy)" >&2 ;;
  esac
  export L6_SLOT
fi
# L9 2 Dec 23:3xZ (XO): a slot in rr/SLOT-EXCLUSIVE runs its owner row ALONE; any other launch pinned to it is refused (exit 3)
# instead of queueing behind it. Its owner launches with SLOT_EXCLUSIVE_OWNER=<slot>.
if [ -n "${L6_SLOT:-}" ] && [ "${SLOT_EXCLUSIVE_OWNER:-}" != "$L6_SLOT" ] && awk -v s="$L6_SLOT" 'NF && $1 == s {f=1} END {exit !f}' "$(dirname "${BASH_SOURCE[0]}")/SLOT-EXCLUSIVE" 2>/dev/null; then
  echo "ERROR: slot $L6_SLOT is exclusive ($(awk -v s="$L6_SLOT" '$1 == s {$1=""; print; exit}' "$(dirname "${BASH_SOURCE[0]}")/SLOT-EXCLUSIVE")); not launching behind it: unset L6_SLOT to let the picker choose" >&2; exit 3
fi
# L6 2 Dec 17:xxZ (XO 03:52, Captain): record how this row was launched, so slot-mover.py can relaunch a row that waits
# over 5 min behind a busy slot onto an empty slot of its kind. detached-rr.py writes it beside the tag (rr/launch/<tag>.json).
# L6 3 Dec 04:5xZ (L9/XO MINOR: union l9unionc15214 sat 74 min, the mover skipped l9 rows): U_* (union-chain env) is kept too,
# and L6_ENV_U=1 marks a record that has it, so slot-mover.py may move an l9 row whose record carries the marker.
# Heavy is decided here for every launch (also when L6_SLOT is set) so a move keeps heavy rows on heavy slots.
case "$0" in */l6-dryq.*|*/l6-dryp.*) ;; *)
  _lr_h=${SLOTPICK_HEAVY:-0}; case "$(basename "$0")" in queue-X-cut*pp*.sh) _lr_h=1 ;; esac; [ "${L6_GATED_MODE:-}" = --all ] && _lr_h=1
  L6_LAUNCH_SCRIPT="$(cd "$(dirname "$0")" && pwd)/$(basename "$0")"; L6_LAUNCH_ARGS=$(printf '%q ' "$@")
  L6_LAUNCH_ENV=$(for _lr_v in $(compgen -e | grep -E '^(L6_|SLOTPICK_|U_)' | grep -vE '^(L6_SLOT|L6_LAUNCH_|L6_ENV_U)'); do printf '%s=%q ' "$_lr_v" "${!_lr_v}"; done; printf 'L6_ENV_U=1 ')
  L6_LAUNCH_HEAVY=$_lr_h; L6_LAUNCH_ID="$$-$(date +%s%N)"
  export L6_LAUNCH_SCRIPT L6_LAUNCH_ARGS L6_LAUNCH_ENV L6_LAUNCH_HEAVY L6_LAUNCH_ID ;;
esac
