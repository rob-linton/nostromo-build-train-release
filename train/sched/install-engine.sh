#!/bin/bash
# install-engine.sh [--check | --install '<reason>' | --rollback '<reason>' | --switch-on '<reason>' | --switch-off | --swap-equal '<reason>']: install the PINNED copy of the decision engine that the hand-over lines in rr/slotpick.sh run
# (~/train-v3/sched/pick.py). The live picker never runs the working tree: a commit or an edit here changes nothing live
# until this script is run. Refuses while rr/SCHED-V3-ON exists unless --force (do not swap the engine under a live
# decision without the XO knowing the second). Writes ~/train-v3/sched/PINNED (sha256, source commit, UTC time).
set -u; HERE=$(cd "$(dirname "$0")" && pwd); D=$HOME/train-v3/sched; RR=${SCHED_RR:-/var/tmp/example-lane/rr}
src=$(sha256sum "$HERE/pick.py" | cut -d' ' -f1); cur=$(sha256sum "$D/pick.py" 2>/dev/null | cut -d' ' -f1)
# A caller of the picker that had already seen rr/SCHED-V3-ON when the flag was taken away reads no engine name (or the
# old one beside a new file), takes the picker's mismatch branch, APPENDS a line to rr/sched-v3-fallback.log and tries to
# move the flag aside (rr/slotpick.sh, the hand-over lines; found by the observer reading them, 7 Dec 2026). With the
# flag gone its move does nothing, and the line is the only trace. flag_off_lines <stamp of the flag-off, YYYYmmddTHHMMSSZ>:
# prints "<lines of that kind stamped at or after the flag-off> <every other line>" for the fallback log (0 0 = no log).
flag_off_lines() { [ -e "$RR/sched-v3-fallback.log" ] || { echo "0 0"; return; }
  awk -v t="$1" '{ if ($1 >= t && $2 == "exit=112" && $0 ~ /reason=rr\/SCHED-V3-ON names engine .[0-9a-f]*. but the installed engine is .[0-9a-f]*. hint=/) r++; else o++ } END { print r + 0, o + 0 }' "$RR/sched-v3-fallback.log"; }
# set_race_lines_aside <stamp>: when the fallback log holds ONLY such lines, it is renamed (kept as a record) so that no
# tool or person reads it as the engine having stepped aside. Prints what it did.
set_race_lines_aside() { local n; read -r r o <<< "$(flag_off_lines "$1")"
  if [ "$r" -gt 0 ] && [ "$o" = 0 ]; then mv "$RR/sched-v3-fallback.log" "$RR/sched-v3-fallback.log.flag-off-$1" && echo "$r caller(s) were inside the picker's hand-over lines when the flag went off and each wrote a mismatch line; the lines are kept in rr/sched-v3-fallback.log.flag-off-$1 (expected at any flag-off; no engine fault)"
  elif [ "$o" -gt 0 ]; then echo "rr/sched-v3-fallback.log holds $o line(s) that are NOT the flag-off kind ($r that are): left in place, READ THEM"; return 1
  else echo "no caller was caught inside the hand-over lines by the flag-off (no fallback line)"; fi; }
if [ "${1:-}" = --check ]; then echo "source ${src:0:12} installed ${cur:0:12}$([ "$src" = "$cur" ] && echo ' (same)' || echo ' (DIFFERENT)'); pinned: $(cat "$D/PINNED" 2>/dev/null || echo none); flag: $([ -e "$RR/SCHED-V3-ON" ] && echo ON || echo off) shadow: $([ -e "$RR/SCHED-V3-SHADOW" ] && echo on || echo off)"; [ "$src" = "$cur" ]; exit; fi
if [ "${1:-}" = --switch-off ]; then st=$(date -u +%Y%m%dT%H%M%SZ); rm -f "$RR/SCHED-V3-ON" && echo "SWITCHED-OFF $(date -u +%FT%TZ): rr/SCHED-V3-ON removed; the bash picker decides" && echo "$(date -u +%FT%TZ) v3 (session -54) SCHED-V3 OFF: rr/SCHED-V3-ON removed by hand; the bash picker decides" >> "$RR/CHANGES.md"
  sleep "${SWITCH_OFF_SETTLE_S:-3}"; echo "after the flag-off: $(set_race_lines_aside "$st")"; exit 0; fi
if [ "${1:-}" = --switch-on ]; then
  # Switch the engine on: the flag's first word is the sha256 of the pinned engine, so the hand-over lines run exactly the
  # version that was installed and compared in shadow, or nothing. Refuses unless every condition below holds.
  why=${2:?--switch-on needs a reason in quotes (who gave the GO and when)}
  [ "$src" = "$cur" ] || { echo "REFUSE: the pinned engine (${cur:0:12}) is not the committed source (${src:0:12}): install first"; exit 1; }
  grep -q 'SCHED-V3-ON' "$RR/slotpick.sh" || { echo "REFUSE: rr/slotpick.sh does not carry the hand-over lines"; exit 1; }
  grep -q '/home/reviewer/train-v3/sched/pick.py' "$RR/slotpick.sh" || { echo "REFUSE: the hand-over lines do not name the pinned engine path"; exit 1; }
  # 6 Dec: the first hand-over lines (picker 598d9a4ecd1a) accept the engine's slot only from the call's arguments, and the
  # launchers give none: the engine would be set aside at the first pick. The fixed lines check the engine's slot against
  # the picker's own candidate list for the call (SLOTPICK_V3_LIST).
  grep -q 'SLOTPICK_V3_LIST=1 bash "$0" "$@"' "$RR/slotpick.sh" && grep -q '^\[ "${SLOTPICK_V3_LIST:-}" = 1 \] && { printf' "$RR/slotpick.sh" || { echo "REFUSE: the live picker's hand-over lines are the first version, which accepts the engine's slot only from a call's arguments (every launcher gives none): lane 6 installs train/sched/handover.diff first"; exit 1; }
  [ -e "$RR/SCHED-V3-TESTMODE" ] && { echo "REFUSE: rr/SCHED-V3-TESTMODE exists in the live folder (it must only ever exist in test fixtures)"; exit 1; }
  [ "$(systemctl --user is-active train-sched-guard 2>/dev/null)" = active ] || { echo "REFUSE: the guard (train-sched-guard) is not running"; exit 1; }
  [ -e "$HOME/train-v3/SCHED-GUARD-OFF" ] && { echo "REFUSE: ~/train-v3/SCHED-GUARD-OFF exists (the guard would not act)"; exit 1; }
  # The interim pacing file of 7 Dec (rr/PICK-GAP: gap 60 between load5 48 and 60) must be gone before the engine decides:
  # with the engine deciding, a pacing file passing its own revert bar sets the ENGINE aside (pick.py: "SCHED-V3 overload").
  # The observer and the XO put this on the switch-on's run sheet; here it is a refusal, so it cannot be forgotten.
  # 9 Dec 2026: the check asks for the LINE, not the file. Only a "revert-over" line in rr/PICK-GAP can set the engine aside
  # (pick.py: a host's 5-minute load over it is a fault); the file in use since 8 Dec has none, on purpose, and only shortens
  # the start gap. Refusing on the file's mere presence would have cost a host its 30 s gap for nothing.
  grep -q -E '^[[:space:]]*revert-over[[:space:]]+[0-9]' "$RR/PICK-GAP" 2>/dev/null && { echo "REFUSE: rr/PICK-GAP carries a revert-over line: under the engine that bar would set the ENGINE aside on an overload. Remove the line first (or the file), with its CHANGES line"; exit 1; }
  [ -e "$RR/SCHED-V3-ON" ] && { echo "REFUSE: already on"; exit 1; }
  # The shadow part must say MET. One exception, by the XO's standing ruling (6 Dec): the item "a hold at the load hold
  # compared" may be missing when it is the ONLY missing item (the hosts rarely pass the hold; the differential's LOAD-HOLD
  # scenarios and the planted over-the-hold fault stand in for it), and only with --shadow-not-met-ok given.
  sh=$(python3 "$HERE/../bin/v3ctl.py" shadow 6 2>&1 | grep 'SWITCH-ON CONDITION (shadow part)' | tail -n 1)
  case "$sh" in
    *"SWITCH-ON CONDITION (shadow part): MET"*) ;;
    "SWITCH-ON CONDITION (shadow part): NOT MET: a hold at the load hold compared") [ "${3:-}" = --shadow-not-met-ok ] || { echo "REFUSE: $sh (the load-hold item alone may be waived with --shadow-not-met-ok)"; exit 1; } ;;
    *) echo "REFUSE: $sh"; [ "${3:-}" = --shadow-not-met-ok ] && echo "REFUSE: --shadow-not-met-ok waives only the load-hold item when it is the single missing one"; exit 1 ;;
  esac
  echo "$cur" > "$RR/.SCHED-V3-ON.new" && mv "$RR/.SCHED-V3-ON.new" "$RR/SCHED-V3-ON" || { echo "REFUSE: could not write the flag"; exit 1; }
  echo "$(date -u +%FT%TZ) v3 (session -54) SCHED-V3 ON: rr/SCHED-V3-ON created (engine ${cur:0:12}; $why); the v3 engine decides row starts; undo: rm rr/SCHED-V3-ON (or train/sched/install-engine.sh --switch-off); it also sets itself aside on any fault (rr/sched-v3-fallback.log)" >> "$RR/CHANGES.md"
  echo "SWITCHED-ON $(date -u +%FT%TZ) engine ${cur:0:12}; shadow: $sh"; exit 0
fi
if [ "${1:-}" = --swap-equal ]; then
  # Replace the engine WHILE IT DECIDES with one that decides the same (7 Dec 2026, docs/HOST-READ.md). The shadow gate
  # cannot serve here: in shadow the engine makes no host read of its own, and two hours of shadow are two hours without
  # the engine and its head rule. This path is for an engine whose diff the OBSERVER HAS READ and whose minute the XO HAS
  # NAMED; the tool cannot check either, the run sheet does. What the tool does check, itself, every time:
  #   the engine being replaced is the one rr/SCHED-V3-ON names; no fallback log and no tripped flag; the guard is up;
  #   and the differential, run here and now between the two engine files under the v3 settings files that are live
  #   (rr/SCHED-V3-HEAD, -PLACE, -FLOOR, -CAPHEAD, -NEXT and -READ, each on both sides), finds
  #   NO difference on 300 scenarios. Then: flag off, install, flag on with the new hash, in that order (the bash picker
  #   decides for those seconds), one CHANGES line naming both hashes, and the read-backs.
  why=${2:?--swap-equal needs a reason in quotes (who read the diff, who gave the minute)}
  flag=$RR/SCHED-V3-ON; ref() { echo "REFUSE: $* (nothing was changed)"; exit 1; }
  [ -e "$flag" ] || ref "rr/SCHED-V3-ON is absent: the engine is not deciding; use --install and the shadow gate"
  read -r want _ < "$flag"; [ "$want" = "$cur" ] || ref "rr/SCHED-V3-ON names engine '${want:0:12}' but the pinned engine is '${cur:0:12}'"
  [ "$src" != "$cur" ] || { echo "NOTHING-TO-DO: the pinned engine is already ${src:0:12}"; exit 0; }
  python3 -I -S -m py_compile "$HERE/pick.py" || ref "pick.py does not compile"
  [ -z "$(git -C "$HERE" status --porcelain -- pick.py 2>/dev/null)" ] || ref "pick.py has uncommitted changes: commit first, so the pinned copy is a recorded version"
  grep -q 'SLOTPICK_V3_LIST=1 bash "$0" "$@"' "$RR/slotpick.sh" && grep -qF "$D/pick.py" "$RR/slotpick.sh" || ref "rr/slotpick.sh does not carry the current hand-over lines for the engine at $D/pick.py"
  [ ! -e "$RR/SCHED-V3-TESTMODE" ] || ref "rr/SCHED-V3-TESTMODE exists"
  [ "$(systemctl --user is-active train-sched-guard 2>/dev/null)" = active ] || ref "the guard (train-sched-guard) is not running"
  [ ! -e "$HOME/train-v3/SCHED-GUARD-OFF" ] || ref "~/train-v3/SCHED-GUARD-OFF exists (the guard would not act)"
  [ ! -e "$RR/sched-v3-fallback.log" ] || ref "rr/sched-v3-fallback.log exists: the engine has stepped aside at least once; read it first"
  ls "$RR" | grep -q '^SCHED-V3-ON\.tripped' && ref "a tripped flag (rr/SCHED-V3-ON.tripped-*) exists: read it and move it away first"
  n=300; [ "$RR" != /var/tmp/example-lane/rr ] && n=${SWAP_EQUAL_TEST_N:-300}       # only a test folder may ask for fewer
  flat() { grep -v '^#' "$1" | sed '/^[[:space:]]*$/d' | awk 'NR > 1 {printf "\\n"} {printf "%s", $0}'; }
  dargs=(--n "$n" --seed "$(date +%s)" --engine "$HERE/pick.py" --ref-engine "$D/pick.py"); live=
  [ -r "$RR/SCHED-V3-HEAD" ] && { dargs+=(--head "$(flat "$RR/SCHED-V3-HEAD")"); live="$live HEAD[$(flat "$RR/SCHED-V3-HEAD" | sed 's/\\n/; /g')]"; }
  [ -r "$RR/SCHED-V3-PLACE" ] && { dargs+=(--place "$(flat "$RR/SCHED-V3-PLACE")"); live="$live PLACE[$(flat "$RR/SCHED-V3-PLACE" | sed 's/\\n/; /g')]"; }
  [ -r "$RR/SCHED-V3-FLOOR" ] && { dargs+=(--floor "$(flat "$RR/SCHED-V3-FLOOR")"); live="$live FLOOR[$(flat "$RR/SCHED-V3-FLOOR" | sed 's/\\n/; /g')]"; }
  [ -r "$RR/SCHED-V3-CAPHEAD" ] && { dargs+=(--caphead "$(flat "$RR/SCHED-V3-CAPHEAD")"); live="$live CAPHEAD[$(flat "$RR/SCHED-V3-CAPHEAD" | sed 's/\\n/; /g')]"; }
  [ -r "$RR/SCHED-V3-NEXT" ] && { dargs+=(--next "$(flat "$RR/SCHED-V3-NEXT")"); live="$live NEXT[$(flat "$RR/SCHED-V3-NEXT" | sed 's/\\n/; /g')]"; }
  # rr/SCHED-V3-LOAD1 (the 1-minute start, 9 Dec 2026): on both sides like the others. An engine that does not know the
  # file decides without it, so with the file ON the differential refuses a swap to or from such an engine, as it should.
  [ -r "$RR/SCHED-V3-TLNAME" ] && { dargs+=(--tlname "$(flat "$RR/SCHED-V3-TLNAME")"); live="$live TLNAME[$(flat "$RR/SCHED-V3-TLNAME" | sed 's/\\n/; /g')]"; }
  [ -r "$RR/SCHED-V3-HINTNUM" ] && { dargs+=(--hintnum "$(flat "$RR/SCHED-V3-HINTNUM")"); live="$live HINTNUM[$(flat "$RR/SCHED-V3-HINTNUM" | sed 's/\\n/; /g')]"; }
  [ -r "$RR/SCHED-V3-LOAD1" ] && { dargs+=(--load1 "$(flat "$RR/SCHED-V3-LOAD1")"); live="$live LOAD1[$(flat "$RR/SCHED-V3-LOAD1" | sed 's/\\n/; /g')]"; }
  # rr/SCHED-V3-READ (the lean host read, live since 09:05Z on 7 Dec): on 7 Dec the swap refused while this file existed,
  # because the engine coming in was the first to know it. Both engines know it now, so it goes on both sides like the
  # other three (8 Dec; the observer read this change). An engine that does not know the file would decide differently
  # under it and the differential would refuse the swap.
  [ -r "$RR/SCHED-V3-READ" ] && { dargs+=(--read "$(flat "$RR/SCHED-V3-READ")"); live="$live READ[$(flat "$RR/SCHED-V3-READ" | sed 's/\\n/; /g')]"; }
  [ -n "$live" ] && dargs+=(--settings-both)
  setsum() { for f in SCHED-V3-HEAD SCHED-V3-PLACE SCHED-V3-FLOOR SCHED-V3-CAPHEAD SCHED-V3-NEXT SCHED-V3-LOAD1 SCHED-V3-TLNAME SCHED-V3-HINTNUM SCHED-V3-READ; do echo "$f $(sha256sum "$RR/$f" 2>/dev/null | cut -d' ' -f1)"; done; }
  set0=$(setsum)       # the four settings files as the differential is given them: none may change while it runs
  echo "differential: ${cur:0:12} (deciding) against ${src:0:12} (to install), $n scenarios, v3 settings on both sides:${live:- none}; started $(date -u +%FT%TZ)"
  dout=$(python3 -B "$HERE/tests/diff-test.py" "${dargs[@]}" 2>&1); dlast=$(tail -n 1 <<< "$dout")
  case "$dlast" in
    "DIFF-TEST seed="*" scenarios=$n equal=$n diverging=0") ;;
    *) tail -n 6 <<< "$dout"; ref "the two engines do NOT decide the same on $n scenarios (last line: ${dlast:0:120})" ;;
  esac
  echo "differential: $dlast; ended $(date -u +%FT%TZ)"
  # nothing may have moved while the differential ran
  read -r want2 _ < "$flag" 2>/dev/null; [ "${want2:-}" = "$cur" ] && [ "$(sha256sum "$D/pick.py" | cut -d' ' -f1)" = "$cur" ] && [ "$(sha256sum "$HERE/pick.py" | cut -d' ' -f1)" = "$src" ] && [ ! -e "$RR/sched-v3-fallback.log" ] && [ "$(setsum)" = "$set0" ] || ref "the flag, an engine file, the fallback log or a v3 settings file (rr/SCHED-V3-HEAD, -PLACE, -FLOOR, -READ) changed while the differential ran"
  headsum=$(sha256sum "$RR/SCHED-V3-HEAD" 2>/dev/null | cut -d' ' -f1); g0=$(systemctl --user show train-sched-guard -p ActiveEnterTimestamp --value 2>/dev/null)
  # off (the bash picker decides), install, on
  # THE OFF WINDOW (the observer's race, 7 Dec). A caller already past the picker's test for the flag must be allowed to
  # finish before a new flag exists, or its move would set the NEW flag aside: (a) a caller that sees no engine name, or
  # the old name beside the new file, is done within milliseconds: wait OFF_MIN_S (3 s); (b) a caller already running
  # the OLD engine (a decision takes 9 to 40 s, its host reads) would move the flag aside only if that run failed:
  # wait until no engine process started before the flag-off is left, at most OFF_MAX_S (90 s). The bash picker
  # decides throughout. Only a test folder may shorten the waits.
  offmin=3; offmax=90; [ "$RR" != /var/tmp/example-lane/rr ] && { offmin=${SWAP_EQUAL_TEST_OFF_MIN_S:-3}; offmax=${SWAP_EQUAL_TEST_OFF_MAX_S:-90}; }
  stoff=$(date -u +%Y%m%dT%H%M%SZ); mv "$flag" "$RR/.SCHED-V3-ON.swap.$$" || ref "could not set the flag aside"
  Toff=$(date -u +%FT%TZ); t0=$(date +%s)
  old_running() { ps -eo etimes=,args= | awk -v e="$D/pick.py" -v lim="$(( $(date +%s) - t0 ))" '$2 ~ /python3$/ && $3 == "-I" && $4 == "-S" && $5 == e && $1 >= lim {n++} END {print n + 0}'; }
  sleep "$offmin"; left=$(old_running)
  while [ "$left" -gt 0 ] && [ $(( $(date +%s) - t0 )) -lt "$offmax" ]; do sleep 1; left=$(old_running); done
  echo "off window: flag off $Toff; waited $(( $(date +%s) - t0 )) s; engine processes started before the flag-off and still running: $left"
  if cp -p "$D/pick.py" "$D/pick.py.prev" && { cp -p "$D/PINNED" "$D/PINNED.prev" 2>/dev/null; true; } && cp "$HERE/pick.py" "$D/pick.py.new" && mv "$D/pick.py.new" "$D/pick.py" && [ "$(sha256sum "$D/pick.py" | cut -d' ' -f1)" = "$src" ]; then
    echo "$src commit $(git -C "$HERE" log -1 --format=%h -- pick.py 2>/dev/null) installed $(date -u +%FT%TZ)" > "$D/PINNED"
    race=$(set_race_lines_aside "$stoff") || { rm -f "$RR/.SCHED-V3-ON.swap.$$"; echo "FAILED after the install: $race. The new engine ${src:0:12} is pinned and the flag is OFF: THE BASH PICKER DECIDES. A real fault was logged while the flag was off; read it, then --switch-on (the shadow gate applies)"; exit 3; }
    echo "off window: $race"
    echo "$src" > "$RR/.SCHED-V3-ON.new" && mv "$RR/.SCHED-V3-ON.new" "$flag" || { echo "FAILED after the install: the new engine ${src:0:12} is pinned but the flag could not be written; THE BASH PICKER DECIDES. To finish: bash install-engine.sh --switch-on (the shadow gate applies)"; exit 3; }
    rm -f "$RR/.SCHED-V3-ON.swap.$$"; Ton=$(date -u +%FT%TZ); t1=$(date +%s)
  else
    cp -p "$D/pick.py.prev" "$D/pick.py" 2>/dev/null; mv "$RR/.SCHED-V3-ON.swap.$$" "$flag"
    echo "FAILED: the install did not complete; the previous engine ${cur:0:12} and its flag were put back (check: $(sha256sum "$D/pick.py" | cut -c1-12), flag $(cut -c1-12 "$flag" 2>/dev/null))"; exit 3
  fi
  echo "$Ton v3 (session -54) SCHED-V3 ENGINE SWAPPED WHILE DECIDING: ${cur:0:12} -> ${src:0:12} (flag off $Toff, on $Ton; the bash picker decided in between). Equal decisions shown by this tool's own differential just before: $dlast, v3 settings on both sides:${live:- none}. $why. Undo: bash train/sched/install-engine.sh --switch-off, then --rollback (the previous engine is kept as pick.py.prev), then --switch-on" >> "$RR/CHANGES.md"
  echo "SWAPPED $Ton: engine ${cur:0:12} -> ${src:0:12}; flag off $Toff, on $Ton"
  sleep 2      # a caller that tripped the new flag would have done it by now
  if [ ! -e "$flag" ] || ls "$RR" | grep -q '^SCHED-V3-ON\.tripped' || [ -e "$RR/sched-v3-fallback.log" ]; then
    echo "PROBLEM AFTER THE SWAP: flag $([ -e "$flag" ] && echo present || echo GONE); tripped flag(s): $(ls "$RR" | grep -c '^SCHED-V3-ON\.tripped'); fallback log: $([ -e "$RR/sched-v3-fallback.log" ] && tail -n 1 "$RR/sched-v3-fallback.log" | cut -c1-200 || echo absent). The bash picker decides if the flag is gone."; exit 4; fi
  # read-backs
  echo "read-back: flag names $(cut -c1-12 "$flag"); pinned engine $(sha256sum "$D/pick.py" | cut -c1-12); previous kept $(sha256sum "$D/pick.py.prev" | cut -c1-12); PINNED: $(cat "$D/PINNED")"
  if [ -n "$headsum" ]; then [ "$(sha256sum "$RR/SCHED-V3-HEAD" 2>/dev/null | cut -d' ' -f1)" = "$headsum" ] && echo "read-back: rr/SCHED-V3-HEAD is present and unchanged: $(flat "$RR/SCHED-V3-HEAD" | sed 's/\\n/; /g')" || echo "READ-BACK PROBLEM: rr/SCHED-V3-HEAD changed or is gone since before the swap"; else echo "read-back: rr/SCHED-V3-HEAD was absent before and is $([ -e "$RR/SCHED-V3-HEAD" ] && echo PRESENT || echo absent) now"; fi
  g1=$(systemctl --user show train-sched-guard -p ActiveEnterTimestamp --value 2>/dev/null)
  echo "read-back: the guard is $(systemctl --user is-active train-sched-guard 2>/dev/null), running since ${g1:-?}$([ "$g0" = "$g1" ] && echo ' (not restarted by the swap)' || echo " (it was running since ${g0:-?} before: RESTARTED during the swap)"); fallback log: $([ -e "$RR/sched-v3-fallback.log" ] && echo PRESENT || echo absent); tripped flag: $(ls "$RR" | grep -c '^SCHED-V3-ON\.tripped')"
  wait_s=90; [ "$RR" != /var/tmp/example-lane/rr ] && wait_s=${SWAP_EQUAL_TEST_WAIT:-0}
  DL=$HOME/train-v3/sched-decisions.jsonl; seen=
  for _ in $(seq 1 $((wait_s / 3 + 1))); do
    seen=$(python3 - "$DL" "$t0" "$t1" <<'PY'
import json, sys
# counted from the flag-OFF: a decision logged after it may have started on the OLD engine before it (7 Dec: the first
# wording said "by the new engine"). A decision that STARTED after the flag-on (its end time minus its own duration) is the new engine's.
n = new = head = 0; modes = set()
try:
    for l in open(sys.argv[1], errors='replace').read().split('\n')[-600:]:
        try: r = json.loads(l)
        except ValueError: continue
        if r.get('t', 0) >= int(sys.argv[2]):
            n += 1
            if r['t'] - (r.get('ms') or 0) / 1000.0 >= int(sys.argv[3]): new += 1
            if r.get('head'): head += 1; modes.add(str(r['head'].get('mode')) + (' asking ' + str(r['head'].get('asking')) if r['head'].get('asking') else ''))
except OSError: pass
if n >= 5: print('%d decisions logged since the flag-off, %d of them started after the flag-on (the new engine); %d reached the ordered stage and carry the head rule (%s)' % (n, new, head, ', '.join(sorted(modes)) or 'none yet'))
PY
)
    [ -n "$seen" ] && break; [ "$wait_s" -gt 0 ] && sleep 3
  done
  [ -n "$seen" ] || seen="no five decisions in the decision log within $wait_s s of the swap (read ~/train-v3/sched-decisions.jsonl by hand)"
  echo "read-back: $seen"
  # The watches of the acting rules (8 Dec 2026: this step's three seconds with the flag off ended the charge watch, and
  # the person swapping learned it from being woken). Printed here so it is read with the swap; nothing is restarted.
  python3 -B - "$RR" "$HERE" <<'PY' 2>/dev/null || echo "read-back: THE RULE WATCHES COULD NOT BE READ here: check each by hand (charge-tripwire.beat, floor-watch.py, caphead-watch.py, next-watch.py)"
import os, sys, time
sys.path.insert(0, os.path.join(sys.argv[2], "..", "bin"))
import watchdog as W
ws = W.rule_watch_facts(sys.argv[1], time.time())
if not ws:
    print("read-back: no rule file that has a watch is acting")
for w in ws:
    print("read-back: the watch of rr/%s (%s) is %s" % (w["file"], w["watch"], "ALIVE" if not w["dead"] else
          "DEAD (%s). NOW: %s" % ("no process is running it" if not w["running"] else "its heartbeat is old or unread", w["step"])))
PY
  exit 0
fi
case "${1:-}" in ''|--install|--force|--rollback) ;; *) echo "REFUSE: unknown argument '$1' (nothing was changed)"; exit 2;; esac
[ -e "$RR/SCHED-V3-ON" ] && [ "${1:-}" != --force ] && { echo "REFUSE: rr/SCHED-V3-ON exists (the engine is deciding); --force to swap anyway"; exit 1; }
if [ "${1:-}" = --rollback ]; then
  [ -s "$D/pick.py.prev" ] || { echo "REFUSE: no $D/pick.py.prev to go back to"; exit 1; }
  prev=$(sha256sum "$D/pick.py.prev" | cut -d' ' -f1); cp -p "$D/pick.py.prev" "$D/pick.py.new" && mv "$D/pick.py.new" "$D/pick.py" || { echo "REFUSE: copy failed"; exit 1; }
  [ -e "$D/PINNED.prev" ] && cp -p "$D/PINNED.prev" "$D/PINNED" || echo "$prev rolled back $(date -u +%FT%TZ)" > "$D/PINNED"
  echo "$(date -u +%FT%TZ) v3 (session -54) SCHED-V3 ENGINE ROLLED BACK: pinned engine ${cur:0:12} -> ${prev:0:12} (${2:-no reason given})" >> "$RR/CHANGES.md"
  echo "ROLLED-BACK to ${prev:0:12}: $(cat "$D/PINNED")"; exit 0
fi
python3 -I -S -m py_compile "$HERE/pick.py" || { echo "REFUSE: pick.py does not compile"; exit 1; }
[ -z "$(git -C "$HERE" status --porcelain -- pick.py)" ] || { echo "REFUSE: pick.py has uncommitted changes: commit first, so the pinned copy is a recorded version"; exit 1; }
[ "$src" = "$cur" ] && { echo "NOTHING-TO-DO: the pinned engine is already ${src:0:12}"; exit 0; }
# the engine being replaced is kept beside it (pick.py.prev, PINNED.prev): --rollback puts it back in one move
mkdir -p "$D" || { echo "REFUSE: no $D"; exit 1; }
if [ -e "$D/pick.py" ]; then cp -p "$D/pick.py" "$D/pick.py.prev" && cp -p "$D/PINNED" "$D/PINNED.prev" 2>/dev/null; fi
cp "$HERE/pick.py" "$D/pick.py.new" && mv "$D/pick.py.new" "$D/pick.py" || { echo "REFUSE: copy failed"; exit 1; }
echo "$src commit $(git -C "$HERE" log -1 --format=%h -- pick.py) installed $(date -u +%FT%TZ)" > "$D/PINNED"; echo "INSTALLED $(cat "$D/PINNED")"
echo "$(date -u +%FT%TZ) v3 (session -54) SCHED-V3 ENGINE INSTALLED: pinned engine ${cur:0:12} -> ${src:0:12} (${2:-no reason given}); the bash picker still decides$([ -e "$RR/SCHED-V3-SHADOW" ] && echo '; the shadow now compares the new file'); undo: bash train/sched/install-engine.sh --rollback" >> "$RR/CHANGES.md"
