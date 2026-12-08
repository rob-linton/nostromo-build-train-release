#!/bin/bash
# floor.sh observe '<who gave the minute>' | on '<who>' | off '<why>' | status
# The class floor of the v3 engine: rr/SCHED-V3-FLOOR (docs/FLOOR-RULE.md). `observe`: every answer is as without the file
# and each ordered decision records what the floor would do. `on`: of every three starts one goes to the oldest asking row
# that has waited over two hours, never while a class 0 or class 1 row waits (built defaults; this tool writes no other
# numbers: anything above a built default is the Captain's). `on` only from observe; `observe` from absent or from on
# (the undo of on). `off` sets the file aside. The file is read by the PINNED engine, which must know the rule; the rule
# acts only while rr/SCHED-V3-ON is present. Each change writes one CHANGES line.
set -u; RR=${FLOOR_RR:-/var/tmp/example-lane/rr}; F=$RR/SCHED-V3-FLOOR; E=${FLOOR_ENGINE:-$HOME/train-v3/sched/pick.py}
say() { echo "$(date -u +%TZ) $*"; }; chg() { echo "$(date -u +%FT%TZ) v3 (session -54) $*" >> "$RR/CHANGES.md"; }
cmd=${1:-status}; shift || true
knows() { grep -q "SCHED-V3-FLOOR" "$E" 2>/dev/null && grep -q "def floor_row" "$E" 2>/dev/null; }
mode() { [ -e "$F" ] && awk '$1 == "mode" && ($2 == "observe" || $2 == "on") { m = $2 } END { print (m == "" ? "observe" : m) }' "$F" || echo absent; }
write() { ( umask 113; printf 'mode %s\n# rr/SCHED-V3-FLOOR: the class floor of the v3 engine (ExampleOrg/build-train docs/FLOOR-RULE.md). observe = every answer is as without this file, and each ordered decision records what the floor would do. on = one start in three goes to the oldest asking row waiting over 120 minutes, never while a class 0 or 1 row waits. Built defaults apply. Undo of on: floor.sh observe. Remove this file to switch the rule off.\n' "$1" > "$F.new.$$" ) && mv "$F.new.$$" "$F"; }
case "$cmd" in
  status) say "rule file: $(mode)$([ -e "$F" ] && echo "; sha256 $(sha256sum "$F" | cut -c1-12); since $(date -u -d @"$(stat -c %Y "$F")" +%TZ)")"
          say "engine decides: $([ -e "$RR/SCHED-V3-ON" ] && echo yes || echo 'no (bash picker: the floor does nothing)'); pinned engine $(sha256sum "$E" 2>/dev/null | cut -c1-12) knows the rule: $(knows && echo yes || echo NO)"
          say "floor starts marked in the ledger (it keeps 30 minutes): $(grep -c '^# [0-9]* FLOOR ' "$RR/slotpick-recent.txt" 2>/dev/null || echo 0)";;
  observe) WHO=${1:?say who gave the minute}; was=$(mode)
      knows || { say "REFUSE: the pinned engine ($E) does not know the rule: install the engine first"; exit 1; }
      [ "$was" != observe ] || { say "REFUSE: the rule file is already in observe"; exit 1; }
      write observe || { say "REFUSE: could not write $F"; exit 1; }
      chg "SCHED-V3 FLOOR OBSERVE ($WHO): rr/SCHED-V3-FLOOR mode observe (was $was), sha256 $(sha256sum "$F" | cut -c1-12); no answer changes; each ordered decision records what the floor would do"
      say "FLOOR observe (was $was)";;
  on) WHO=${1:?say who gave the minute}
      knows || { say "REFUSE: the pinned engine does not know the rule"; exit 1; }
      [ -e "$RR/SCHED-V3-ON" ] || { say "REFUSE: rr/SCHED-V3-ON is absent: the bash picker decides and has no floor"; exit 1; }
      [ "$(mode)" = observe ] && [ -e "$F" ] || { say "REFUSE: the rule goes on only from observe mode (file absent or already on)"; exit 1; }
      [ -z "$(grep -v '^#' "$F" | awk '$1 == "every" || $1 == "over"')" ] || { say "REFUSE: the file carries its own numbers; this tool turns on the built defaults only"; exit 1; }
      write on || { say "REFUSE: could not write $F"; exit 1; }
      chg "SCHED-V3 FLOOR ON ($WHO): rr/SCHED-V3-FLOOR mode on, sha256 $(sha256sum "$F" | cut -c1-12); built defaults (one start in three to the oldest asking row waiting over 120 minutes; never while a class 0 or 1 row waits); undo: floor.sh observe"
      say "FLOOR on";;
  off) WHY=${1:?why}; [ -e "$F" ] || { say "no rule file"; exit 0; }
      mv "$F" "$F.off-$(date -u +%Y%m%dT%H%M%SZ)" && chg "SCHED-V3 FLOOR OFF ($WHY): rr/SCHED-V3-FLOOR set aside; the start order is the head's alone" && say "FLOOR off";;
  *) sed -n 2,8p "$0"; exit 2;;
esac
