#!/bin/bash
# install-engine.sh [--check | --install '<reason>' | --rollback '<reason>' | --switch-on '<reason>' | --switch-off]: install the PINNED copy of the decision engine that the hand-over lines in rr/slotpick.sh run
# (~/train-v3/sched/pick.py). The live picker never runs the working tree: a commit or an edit here changes nothing live
# until this script is run. Refuses while rr/SCHED-V3-ON exists unless --force (do not swap the engine under a live
# decision without the XO knowing the second). Writes ~/train-v3/sched/PINNED (sha256, source commit, UTC time).
set -u; HERE=$(cd "$(dirname "$0")" && pwd); D=$HOME/train-v3/sched; RR=${SCHED_RR:-/var/tmp/example-lane/rr}
src=$(sha256sum "$HERE/pick.py" | cut -d' ' -f1); cur=$(sha256sum "$D/pick.py" 2>/dev/null | cut -d' ' -f1)
if [ "${1:-}" = --check ]; then echo "source ${src:0:12} installed ${cur:0:12}$([ "$src" = "$cur" ] && echo ' (same)' || echo ' (DIFFERENT)'); pinned: $(cat "$D/PINNED" 2>/dev/null || echo none); flag: $([ -e "$RR/SCHED-V3-ON" ] && echo ON || echo off) shadow: $([ -e "$RR/SCHED-V3-SHADOW" ] && echo on || echo off)"; [ "$src" = "$cur" ]; exit; fi
if [ "${1:-}" = --switch-off ]; then rm -f "$RR/SCHED-V3-ON" && echo "SWITCHED-OFF $(date -u +%FT%TZ): rr/SCHED-V3-ON removed; the bash picker decides" && echo "$(date -u +%FT%TZ) v3 (session -54) SCHED-V3 OFF: rr/SCHED-V3-ON removed by hand; the bash picker decides" >> "$RR/CHANGES.md"; exit; fi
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
  [ -e "$RR/PICK-GAP" ] && { echo "REFUSE: rr/PICK-GAP exists (the interim pacing file): remove it first, with its CHANGES line; under the engine its revert bar would set the engine aside"; exit 1; }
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
