# slotdefault.sh (L9 2 Dec, XO 02:56): SOURCED at the top of every queue-X file. When L6_SLOT is unset or empty it picks
# the slot through slotpick.sh (SLOTPICK_HEAVY=1 for heavy rows: cut pre-proofs and gated --all runs), never a fixed
# letter. No pick (PAUSED, every host unreadable or avoided) means NO launch: it exits 3 with the reason on stderr.
# A dryq.sh dry copy (/tmp/l6-dryq.*) never picks (a dry run must not count as a launch): it uses slot j's file, prints only.
# L6 9 Dec (Captain order via XO; observer scope and review 14:44 AEDT): a row for a documentation-only change launches nothing.
# The head is the first 40-hex argument of the queue-X script; the PR number, when the hint names one (#NNNN), gives the real
# base. rr/docs_no_rows.py decides (it never skips a commit already on main or an integration branch, nor a cut row tag).
. "$(dirname "${BASH_SOURCE[0]}")/docsonly.sh"
# L6 24 Dec (XO ruling 9; observer YES before install): a row whose steps are ALL T:reader-* steps still launches at a
# docs-only head, so the signer's READERS-OWN-T need (a test that reads the changed doc) can be met. One non-reader step, or
# no step-shaped argument at all, keeps the docs-only rule exactly as before.
_do_ns=0; _do_rdr=1; for _do_s in "$@"; do [[ "$_do_s" =~ ^T:[A-Za-z0-9_.:-]+\| ]] || continue; _do_ns=$((_do_ns + 1)); [[ "$_do_s" == T:reader-* ]] || _do_rdr=0; done
[ "$_do_ns" -gt 0 ] || _do_rdr=0
[ -e "$(dirname "${BASH_SOURCE[0]}")/DOCS-READER-OFF" ] && _do_rdr=0   # off switch: touch rr/DOCS-READER-OFF (observer 24 Dec)
for _do_a in "$@"; do if [[ "$_do_a" =~ ^[0-9a-f]{40}$ ]]; then
  _do_p=$(grep -oE '#[0-9]{4,6}' <<< "${SLOTPICK_TAGHINT:-}" | head -n 1 | tr -d '#')
  if [ "$_do_rdr" = 1 ]; then echo "DOCS-READER-ROW ${_do_a:0:8} $(basename "$0"): $_do_ns reader step(s) only; launches even at a docs-only head (XO ruling 9, 24 Dec)" >&2; break; fi
  if l6_docsonly "$_do_a" "$_do_p" "$* ${SLOTPICK_TAGHINT:-} ${L6_FETAG:-} ${L6_CHATTAG:-} ${L6_TAGSFX:-}"; then
    echo "DOCS-ONLY-NO-ROW ${_do_a:0:8} $(basename "$0"): ${L6_DOCSONLY_WHY:-} (Captain order 9 Dec); nothing launched"; exit 0; fi; break; fi; done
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
       # L6 23 Dec (A214 push-first, Captain "go" 10:42Z via optimiser + XO): a hand row run through queue-X-l1-rows-run.sh gives
       # the picker its head (SLOTPICK_SHA = the first 40-hex argument), so slotpick.sh's push-first guard judges it; a refusal
       # (REFUSED-PUSHFIRST) launches nothing and exits 5 with the reason. Every other queue-X script passes no sha: not judged.
       if [ "$(basename "$0")" = queue-X-l1-rows-run.sh ] && [ -z "${SLOTPICK_SHA:-}" ]; then for _sd_a in "$@"; do [[ "$_sd_a" =~ ^[0-9a-f]{40}$ ]] && { export SLOTPICK_SHA=$_sd_a; break; }; done; fi
       # L6 23 Dec (optimiser's rank fault A): _sd_unpick withdraws THIS launch's pick when the launch is then refused, so a
       # pick that queued nothing stops charging its slot in slotpick's 90 s count (prc, the fill read). One comment line in the
       # ledger: "# <now> UNPICK <slot> <pick-epoch> <why>"; the pick is the first ledger line for the slot at or after the call.
       _sd_unpick() { [ -n "${_sd_pick_slot:-}" ] || return 0; local _ul=${SLOTPICK_LEDGER:-/var/tmp/example-lane/rr/slotpick-recent.txt} _up
         _up=$(awk -v s="$_sd_pick_slot" -v t="${_sd_pick_t0:-0}" '$1 == "#" && $3 == "UNPICK" && $4 == s {u[$5] = 1; next} $1 == s && $2 ~ /^[0-9]+$/ && $2 + 0 >= t && !($2 in u) {p[++n] = $2} END {for (i = 1; i <= n; i++) if (!(p[i] in u)) {print p[i]; exit}}' "$_ul" 2>/dev/null)   # L6 23 Dec: skip a pick another refused caller already withdrew (two same-slot picks 1-4 s apart)
         [ -n "$_up" ] && echo "# $(date +%s) UNPICK $_sd_pick_slot $_up ${1:-refused}" >> "$_ul" 2>/dev/null; _sd_pick_slot=; }
       # L6 23 Dec (observer ruling (c) via the XO): DUPCHECK BEFORE THE PICK. A lane-row or gated launch whose every test is
       # already GREEN at this head (dupcheck.py SKIPALL with no FOLLOW line, i.e. nothing is waiting on a running row) is
       # refused here, before slotpick, so it never writes a ledger pick, never charges a slot and never waits in the ordered
       # picker's queue (the l6one...r rows: 43 refusals in 30 min on 23 Dec, each a pick). Same message and exit 3 as the
       # after-pick check below, which stays as it was for everything else (SKIPALL held for a running row keeps its follower
       # there). dupcheck.py is read-only. Off: rr/DUPCHECK-PREPICK-OFF or L6_DUPCHECK_PREPICK=0 (rr/DUPCHECK-OFF, L6_DUPCHECK=0
       # turn both off). Any error or no answer = go on to the pick, as before.
       case "$(basename "$0")" in queue-X-l1-rows-run.sh|queue-X-gated*.sh)
         _pp_rr=$(dirname "${BASH_SOURCE[0]}")
         if [ "${L6_DUPCHECK:-1}" = 1 ] && [ "${L6_DUPCHECK_PREPICK:-1}" = 1 ] && [ ! -e "$_pp_rr/DUPCHECK-OFF" ] && [ ! -e "$_pp_rr/DUPCHECK-PREPICK-OFF" ] && [ -r "$_pp_rr/dupcheck.py" ]; then
           _pp_out=$(timeout 30 python3 -I "$_pp_rr/dupcheck.py" "$(basename "$0")" "${L6_NX_TAGPFX:-gated}${L6_TAGSFX:-}" "${L6_GATED_ONLY:-}" "$@" 2>/dev/null </dev/null)
           if grep -qx SKIPALL <<< "$_pp_out" && ! grep -q '^FOLLOW ' <<< "$_pp_out"; then
             _pp_tag="${1:-}"; case "$(basename "$0")" in queue-X-gated*) _pp_tag="${L6_NX_TAGPFX:-gated}${L6_TAGSFX:-}";; esac
             _pp_h=; for _pp_a in "$@"; do [[ "$_pp_a" =~ ^[0-9a-f]{40}$ ]] && { _pp_h=${_pp_a:0:8}; break; }; done
             _pp_drops=$(grep '^DROP ' <<< "$_pp_out" | cut -d' ' -f2- | tr '\n' ';')
             echo "$(date -u +%FT%TZ) $_pp_tag ${_pp_h:-nohead} SKIPALL PREPICK $_pp_drops" >> "${DUPCHECK_LOG:-$_pp_rr/dupcheck.log}" 2>/dev/null
             echo "DUP-NOT-LAUNCHED $_pp_tag ${_pp_h:-nohead}: every test is already green at this head ($_pp_drops); checked before the pick, no slot charged; nothing queued" | tee /dev/stderr; exit 3
           fi
         fi ;;
       esac
       _sd_pick_t0=$(date +%s)
       L6_SLOT=$(SLOTPICK_TAGHINT="$_sd_hint" SLOTPICK_HOLD_OK=1 SLOTPICK_FASTPOLL_OK=1 SLOTPICK_DB=$_sd_db SLOTPICK_HEAVY=$_sd_heavy bash "$(dirname "${BASH_SOURCE[0]}")/slotpick.sh" </dev/null || true)
       # L6 3 Dec (XO): slotpick prints HOLD when every host is over rr/LOAD-HOLD. The row never vanishes and never STARTS on a
       # host over the hold: nothing is queued while slotpick says HOLD (a row queued on a slot lock starts the moment that
       # slot frees, whatever the load, and the runner is not changed mid-cut). The launcher waits SLOTPICK_HOLD_SLEEP_S (60)
       # and re-picks until slotpick gives a slot (only hosts under the hold), up to SLOTPICK_HOLD_WAIT_S (14400 = 4 h); past
       # that it prints ONE fixed line, HELD-NOT-LAUNCHED <script> <args>, and exits 4 (relaunch it; never NOT-RUN).
       # L6 10 Dec (XO 14:06Z; measured cause: launchers' outer `timeout 14400` killed rows still waiting in line, because this count
       # summed only the sleeps): the wait is WALL-CLOCK from the first pick. On expiry it prints one countable line,
       # "WAIT-EXPIRED <tag> <head8> waited <s> s" (stdout and stderr), and appends it to rr/wait-expired.log (SLOTPICK_WX_LOG).
       _sd_w=0; _sd_t0=$(date +%s)
       # 8 Dec (observer 14:06 AEDT; proposed by the build-train session): the picker is asked with SLOTPICK_FASTPOLL_OK=1 and may
       # answer HOLD-FASTPOLL: this row is the head and only pacing holds it. It is a HOLD, never a slot: wait
       # SLOTPICK_FAST_SLEEP_S (5) and re-pick; each such round counts 10 s towards the same four-hour limit.
       while { [ "$L6_SLOT" = HOLD ] || [ "$L6_SLOT" = HOLD-FASTPOLL ]; } && [ "$_sd_w" -lt "${SLOTPICK_HOLD_WAIT_S:-14400}" ]; do
         if [ "$L6_SLOT" = HOLD-FASTPOLL ]; then sleep "${SLOTPICK_FAST_SLEEP_S:-5}"; _sd_w=$(( $(date +%s) - _sd_t0 )); else
         echo "slotdefault: slotpick HOLD (every host over rr/LOAD-HOLD); nothing queued; waiting 60 s, then re-pick (waited ${_sd_w} s)" >&2
         sleep "${SLOTPICK_HOLD_SLEEP_S:-60}"; _sd_w=$(( $(date +%s) - _sd_t0 )); fi
         _sd_pick_t0=$(date +%s); L6_SLOT=$(SLOTPICK_TAGHINT="$_sd_hint" SLOTPICK_HOLD_OK=1 SLOTPICK_FASTPOLL_OK=1 SLOTPICK_DB=$_sd_db SLOTPICK_HEAVY=$_sd_heavy bash "$(dirname "${BASH_SOURCE[0]}")/slotpick.sh" </dev/null || true)
       done
       { [ "$L6_SLOT" = HOLD ] || [ "$L6_SLOT" = HOLD-FASTPOLL ]; } && { _sd_w=$(( $(date +%s) - _sd_t0 ))
         _sd_tag=${SLOTPICK_TAGHINT:-${L6_CHATTAG:-${L6_FETAG:-$(basename "$0")}}}; _sd_tag=${_sd_tag%% *}; _sd_h=; for _sd_a in "$@"; do [[ "$_sd_a" =~ ^[0-9a-f]{40}$ ]] && { _sd_h=${_sd_a:0:8}; break; }; done
         echo "WAIT-EXPIRED ${_sd_tag} ${_sd_h:-nohead} waited ${_sd_w} s" | tee -a "${SLOTPICK_WX_LOG:-$(dirname "${BASH_SOURCE[0]}")/wait-expired.log}" >&2 2>/dev/null; echo "WAIT-EXPIRED ${_sd_tag} ${_sd_h:-nohead} waited ${_sd_w} s"
         # observer condition 1 (14:16Z): no row is lost because its wait got shorter. A caller with no helper record of its own (L6_CALL
         # unset: autocover covers, guest rows, hand rows, fe rows) gets rr/wait-expired/<tag>-<head8>.qx = its cwd, its L6_*/SLOTPICK_*/U_*
         # environment and its exact script + args; wx-replace.sh re-runs it at the same head unless the row was launched elsewhere since.
         _sd_k="${_sd_tag}-${_sd_h:-nohead}-$(printf '%s ' "$0" "$@" | md5sum | cut -c1-6)"   # one record per distinct call
         if [ -z "${L6_CALL:-}" ] && [ "${SLOTPICK_WX_RECORD:-1}" = 1 ]; then _sd_d=${SLOTPICK_WX_DIR:-$(dirname "${BASH_SOURCE[0]}")/wait-expired}
           ( umask 022; mkdir -p "$_sd_d" && { echo "cwd=$PWD"; printf 'env'; env | grep -E '^(L6_|SLOTPICK_|U_)[A-Za-z0-9_]*=' | grep -vE '^(L6_SLOT|SLOTPICK_WX_[A-Z_]*)=' | while IFS= read -r _sd_kv; do printf ' %q' "$_sd_kv"; done
             printf ' bash %q' "$(cd "$(dirname "$0")" && pwd)/$(basename "$0")"; printf ' %q' "$@"; echo; } > "$_sd_d/.$_sd_k.tmp" \
             && mv -f "$_sd_d/.$_sd_k.tmp" "$_sd_d/$_sd_k.qx" ) 2>/dev/null; fi
         echo "HELD-NOT-LAUNCHED $(basename "$0") $* : every host stayed over rr/LOAD-HOLD for ${_sd_w} s; nothing queued; relaunch it" >&2; exit 4; }
       [ "$L6_SLOT" = REFUSED-PUSHFIRST ] && { echo "PUSHFIRST-REFUSED-NOT-LAUNCHED $(basename "$0") ${SLOTPICK_SHA:0:8}: not an open PR head: push it, or tag PREPUSH-OK:<a|b|c> <reason>, or tag RED-OF:#<PR> for the failing-test commit (rr/pushfirst-refusals.log)" | tee /dev/stderr; exit 5; }
       case "$L6_SLOT" in ''|PAUSED) echo "ERROR: slotpick gave no slot (${L6_SLOT:-none}); not launching (no fixed-letter fallback)" >&2; exit 3 ;; esac
       echo "slotdefault: L6_SLOT unset -> picker chose $L6_SLOT (heavy=$_sd_heavy)" >&2; _sd_pick_slot=$L6_SLOT
       # v3 6 Dec (operator's order; placement by L6): a launcher that waited above launches the head it was GIVEN, and rows were
       # starting on heads replaced half an hour earlier (cover15853g8372-be9690e9-j started 00:59Z; #85853 had moved before
       # 00:32Z). Opt-in: the caller exports L6_HEADCHECK="<PR> <head40>". On the got-a-slot path, before anything is queued,
       # re-read the PR: same head and OPEN -> go on; head moved, or the PR merged or closed -> ONE fixed line on stdout and
       # stderr and exit 6, nothing launched; unreadable -> HEAD-UNREAD and launch (a GitHub blip never stops rows).
       # L6_HEADCHECK_CMD (fixture only) replaces the gh call; it prints "<STATE> <head40>".
       if [ -n "${L6_HEADCHECK:-}" ]; then
         read -r _hc_pr _hc_h _hc_x <<< "$L6_HEADCHECK"
         if [[ "$_hc_pr" =~ ^[0-9]{1,6}$ ]] && [[ "$_hc_h" =~ ^[0-9a-f]{40}$ ]] && [ -z "${_hc_x:-}" ]; then
           _hc_now=$(${L6_HEADCHECK_CMD:-timeout 30 gh pr view "$_hc_pr" -R ExampleOrg/sample_project --json state,headRefOid -q '.state+" "+.headRefOid'} 2>/dev/null </dev/null | head -n 1)
           if [[ "$_hc_now" =~ ^(OPEN|MERGED|CLOSED)\ [0-9a-f]{40}$ ]]; then
             if [ "$_hc_now" != "OPEN $_hc_h" ]; then
               _hc_to=${_hc_now#* }; _hc_to=${_hc_to:0:8}; [ "${_hc_now%% *}" = OPEN ] || _hc_to=${_hc_now%% *}
               echo "HEAD-MOVED-NOT-LAUNCHED #$_hc_pr ${_hc_h:0:8} -> $_hc_to : the change left this head while the launch waited for a slot; nothing queued" | tee /dev/stderr
               _sd_unpick head-moved; exit 6
             fi
           else echo "HEAD-UNREAD #$_hc_pr ${_hc_h:0:8}: could not re-read the PR head (${_hc_now:-no answer}); launching as given" >&2; fi
         else echo "HEAD-CHECK-SKIPPED: L6_HEADCHECK is not '<PR> <head40>' (${L6_HEADCHECK:0:60}); launching as given" >&2; fi
       fi ;;
  esac
  export L6_SLOT
# Optimiser 26 Dec 2026 (observer yes 11:13 AEDT): a launch that comes WITH its slot (a hand row) enters it in the picker's ledger at once.
# The picker sees a hand row only when it stands on the host, some seconds later, and gave its slot away in between: 6 picker rows in 24 h
# waited 149 min behind one. The line keeps the slot for 90 s and counts as a start, as a pick does; withdrawn when the launch is refused below.
elif [[ "$L6_SLOT" =~ ^[0-9a-z]{1,3}$ && "$0" != */l6-dryq.* && "$0" != */l6-dryp.* ]]; then
  _sd_l=${SLOTPICK_LEDGER:-$(dirname "${BASH_SOURCE[0]}")/slotpick-recent.txt}; _sd_e=$(date +%s)
  _sd_unpick() { [ -n "${_sd_e:-}" ] && echo "# $(date +%s) UNPICK $L6_SLOT $_sd_e ${1:-refused}" >> "$_sd_l" 2>/dev/null; _sd_e=; }
  # a pick of this slot in the last 90 s is there already (a caller that asked the picker itself): no second line
  if [ ! -f "$_sd_l" ] || awk -v s="$L6_SLOT" -v t=$((_sd_e - 90)) '$1 == "#" && $3 == "UNPICK" && $4 == s {u[$5] = 1; next} $1 == s && $2 ~ /^[0-9]+$/ && $2 > t {p[$2] = 1} END {for (k in p) if (!(k in u)) exit 1}' "$_sd_l"; then
    ( flock -w 5 9; echo "$L6_SLOT $_sd_e" >> "$_sd_l" ) 9>> "$_sd_l.lock" 2>/dev/null || true
  else _sd_e=; fi
fi
# DUPCHECK v2/v3 (optimiser 13 Dec 2026; v1 Captain "get the duplicate test fix installed now"; v2 narrowing on the observer's
# direction 21:41 AEDT after L9's review; install first): at the moment a lane-row or gated launch has its slot, rr/dupcheck.py
# drops a test step only when THE SAME TEST (label + normalised command; a gated-rows.tsv label by label) already ended green, or
# is running and not yet reached, in another row at the SAME head. A step held back for a RUNNING row is handed to
# rr/dupcheck-follow.sh (detached), which relaunches it if the running row ends without running it. A launch left with nothing
# prints DUP-NOT-LAUNCHED and exits 3. Any error or no answer = launch as given. Cut/scheduled stems are never touched.
# Off: rr/DUPCHECK-OFF or L6_DUPCHECK=0. Log: rr/dupcheck.log (DUPCHECK_LOG).
case "$(basename "$0")" in queue-X-l1-rows-run.sh|queue-X-gated*.sh)
  _dc_rr=$(dirname "${BASH_SOURCE[0]}")
  if [ "${L6_DUPCHECK:-1}" = 1 ] && [ ! -e "$_dc_rr/DUPCHECK-OFF" ] && [ -r "$_dc_rr/dupcheck.py" ]; then
    _dc_out=$(timeout 30 python3 -I "$_dc_rr/dupcheck.py" "$(basename "$0")" "${L6_NX_TAGPFX:-gated}${L6_TAGSFX:-}" "${L6_GATED_ONLY:-}" "$@" 2>/dev/null </dev/null)
    _dc_tag="${1:-}"; case "$(basename "$0")" in queue-X-gated*) _dc_tag="${L6_NX_TAGPFX:-gated}${L6_TAGSFX:-}";; esac
    _dc_h=; for _dc_a in "$@"; do [[ "$_dc_a" =~ ^[0-9a-f]{40}$ ]] && { _dc_h=${_dc_a:0:8}; break; }; done
    _dc_drops=$(grep '^DROP ' <<< "$_dc_out" | cut -d' ' -f2- | tr '\n' ';')
    if grep -qE '^(KEEPIDX|SKIPALL)' <<< "$_dc_out" && grep -q '^FOLLOW ' <<< "$_dc_out"; then
      _dc_ft=$(grep '^FOLLOW ' <<< "$_dc_out" | cut -d' ' -f3 | tr ',' '\n' | sort -u | paste -sd, -)
      case "$(basename "$0")" in queue-X-gated*) _dc_fa=("$@");;
        *) _dc_fa=("${1:-}" "${2:-}"); for _dc_i in $(grep '^FOLLOW ' <<< "$_dc_out" | cut -d' ' -f2); do _dc_fa+=("${@:$((_dc_i + 1)):1}"); done;; esac
      # v3 (observer review 21:5x AEDT): journal the held steps (tags, script, cwd, args, this launch's L6_/SLOTPICK_/U_/DUPCHECK_
      # environment and PATH) to rr/dupcheck-pending/<id>.pending, then start the follower as its own transient user unit
      # (dupcheck-spawn.sh); rr/dupcheck-rescan.sh restarts any whose unit is gone (every 10 min, so also after a reboot).
      _dc_pd=${DUPCHECK_PENDING_DIR:-$_dc_rr/dupcheck-pending}; mkdir -p "$_dc_pd" 2>/dev/null
      _dc_id=$(printf '%s' "$_dc_tag-${_dc_h:-nohead}-$(date +%s)-$$" | tr -c 'A-Za-z0-9_.-' '_')
      { echo "DCP_UNIT=dupfollow-$_dc_id"; printf 'DCP_TAGS=%q\nDCP_SCRIPT=%q\nDCP_CWD=%q\nDCP_T0=%q\n' "$_dc_ft" "$(cd "$(dirname "$0")" && pwd)/$(basename "$0")" "$PWD" "$(date +%s)"
        printf 'DCP_ARGS=('; printf ' %q' "${_dc_fa[@]}"; printf ' )\n'; printf 'export PATH=%q\n' "$PATH"
        for _dc_v in $(compgen -e | grep -E '^(L6_|SLOTPICK_|U_|DUPCHECK_)' | grep -vE '^(L6_SLOT|L6_LAUNCH_[A-Z_]*|L6_DUPCHECK_FOLLOWUP)$'); do printf 'export %s=%q\n' "$_dc_v" "${!_dc_v}"; done
      } > "$_dc_pd/.$_dc_id.tmp" 2>/dev/null && mv -f "$_dc_pd/.$_dc_id.tmp" "$_dc_pd/$_dc_id.pending" && bash "$_dc_rr/dupcheck-spawn.sh" "$_dc_pd/$_dc_id.pending" </dev/null >/dev/null 2>&1
      if [ -e "$_dc_pd/$_dc_id.pending" ] || grep -q "FOLLOW-[A-Z]* .*${_dc_h:-nohead}" "${DUPCHECK_LOG:-$_dc_rr/dupcheck.log}" 2>/dev/null; then _dc_drops="$_dc_drops follow-up dupfollow-$_dc_id waits on $_dc_ft;"
      else echo "DUPCHECK-NO-FOLLOW $_dc_tag: could not journal the held steps; launching as given" >&2; _dc_out="KEEPIDX-NONE"; _dc_drops=; fi
    fi
    [ -n "$_dc_drops" ] && echo "$(date -u +%FT%TZ) $_dc_tag ${_dc_h:-nohead} $(grep -qx SKIPALL <<< "$_dc_out" && echo SKIPALL || echo PARTIAL) $_dc_drops" >> "${DUPCHECK_LOG:-$_dc_rr/dupcheck.log}" 2>/dev/null
    if grep -qx SKIPALL <<< "$_dc_out"; then
      echo "DUP-NOT-LAUNCHED $_dc_tag ${_dc_h:-nohead}: every test is already green or running at this head ($_dc_drops); nothing queued" | tee /dev/stderr; declare -F _sd_unpick >/dev/null && _sd_unpick dup; exit 3
    elif _dc_idx=$(grep -m1 '^KEEPIDX' <<< "$_dc_out") && [ -n "$_dc_drops" ]; then
      _dc_new=(); for _dc_i in ${_dc_idx#KEEPIDX}; do _dc_new+=("${@:$((_dc_i + 1)):1}"); done
      echo "DUP-DROPPED $_dc_tag ${_dc_h:-nohead}: $_dc_drops (already green or running at this head)" >&2
      set -- "${_dc_new[@]}"
    elif ! grep -q '^KEEPIDX' <<< "$_dc_out"; then echo "DUPCHECK-UNREAD $_dc_tag: no answer (${_dc_out:0:80}); launching as given" >&2; fi
  fi ;;
esac
# L9 2 Dec 23:3xZ (XO): a slot in rr/SLOT-EXCLUSIVE runs its owner row ALONE; any other launch pinned to it is refused (exit 3)
# instead of queueing behind it. Its owner launches with SLOT_EXCLUSIVE_OWNER=<slot>.
if [ -n "${L6_SLOT:-}" ] && [ "${SLOT_EXCLUSIVE_OWNER:-}" != "$L6_SLOT" ] && awk -v s="$L6_SLOT" 'NF && $1 == s {f=1} END {exit !f}' "$(dirname "${BASH_SOURCE[0]}")/SLOT-EXCLUSIVE" 2>/dev/null; then
  echo "ERROR: slot $L6_SLOT is exclusive ($(awk -v s="$L6_SLOT" '$1 == s {$1=""; print; exit}' "$(dirname "${BASH_SOURCE[0]}")/SLOT-EXCLUSIVE")); not launching behind it: unset L6_SLOT to let the picker choose" >&2; declare -F _sd_unpick >/dev/null && _sd_unpick exclusive; exit 3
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
