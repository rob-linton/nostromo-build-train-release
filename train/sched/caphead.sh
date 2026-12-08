#!/bin/bash
# caphead.sh observe '<who gave the minute>' | on '<who>' | off '<why>' | status
# The confined head of the v3 engine: rr/SCHED-V3-CAPHEAD (docs/CAPHEAD-RULE.md). `observe`: every answer is as without the
# file and each ordered decision records whether the caller is confined to hosts at their whole-crate cap and would go.
# `on`: an ordinary row whose only open hosts are at that cap may start there when no better-ranked ordinary row is
# asking; the whole-crate head keeps its place for the host it can use. The rule has no numbers. `on` only from observe
# and only with the asking-head rule on; `observe` from absent or from on (the undo of on). `off` sets the file aside.
# The file is read by the PINNED engine, which must know the rule. Each change writes one CHANGES line.
set -u; RR=${CAPHEAD_RR:-/var/tmp/example-lane/rr}; F=$RR/SCHED-V3-CAPHEAD; E=${CAPHEAD_ENGINE:-$HOME/train-v3/sched/pick.py}
say() { echo "$(date -u +%TZ) $*"; }; chg() { echo "$(date -u +%FT%TZ) v3 (session -54) $*" >> "$RR/CHANGES.md"; }
cmd=${1:-status}; shift || true
knows() { grep -q "SCHED-V3-CAPHEAD" "$E" 2>/dev/null && grep -q "def caphead_params" "$E" 2>/dev/null; }
mode() { [ -e "$F" ] && awk '$1 == "mode" && ($2 == "observe" || $2 == "on") { m = $2 } END { print (m == "" ? "observe" : m) }' "$F" || echo absent; }
headmode() { [ -e "$RR/SCHED-V3-HEAD" ] && awk '$1 == "mode" && ($2 == "observe" || $2 == "on") { m = $2 } END { print (m == "" ? "observe" : m) }' "$RR/SCHED-V3-HEAD" || echo absent; }
write() { ( umask 113; printf 'mode %s\n# rr/SCHED-V3-CAPHEAD: the confined head of the v3 engine (ExampleOrg/build-train docs/CAPHEAD-RULE.md). observe = every answer is as without this file, and each ordered decision records whether the caller would go. on = an ordinary row whose only open hosts are at their whole-crate cap may start there when no better-ranked ordinary row is asking. Undo of on: caphead.sh observe. Remove this file to switch the rule off.\n' "$1" > "$F.new.$$" ) && mv "$F.new.$$" "$F"; }
case "$cmd" in
  status) say "rule file: $(mode)$([ -e "$F" ] && echo "; sha256 $(sha256sum "$F" | cut -c1-12); since $(date -u -d @"$(stat -c %Y "$F")" +%TZ)"); the asking-head rule: $(headmode)"
          say "engine decides: $([ -e "$RR/SCHED-V3-ON" ] && echo yes || echo 'no (bash picker: the rule does nothing)'); pinned engine $(sha256sum "$E" 2>/dev/null | cut -c1-12) knows the rule: $(knows && echo yes || echo NO)"
          say "starts by the rule in the ledger (it keeps 30 minutes): $(grep -c 'CAPHEAD: ' "$RR/slotpick-recent.txt" 2>/dev/null || echo 0)";;
  observe) WHO=${1:?say who gave the minute}; was=$(mode)
      knows || { say "REFUSE: the pinned engine ($E) does not know the rule: install the engine first"; exit 1; }
      [ "$was" != observe ] || { say "REFUSE: the rule file is already in observe"; exit 1; }
      write observe || { say "REFUSE: could not write $F"; exit 1; }
      chg "SCHED-V3 CAPHEAD OBSERVE ($WHO): rr/SCHED-V3-CAPHEAD mode observe (was $was), sha256 $(sha256sum "$F" | cut -c1-12); no answer changes; each ordered decision records whether the caller is confined and would go"
      say "CAPHEAD observe (was $was)";;
  on) WHO=${1:?say who gave the minute}
      knows || { say "REFUSE: the pinned engine does not know the rule"; exit 1; }
      [ -e "$RR/SCHED-V3-ON" ] || { say "REFUSE: rr/SCHED-V3-ON is absent: the bash picker decides and has no such rule"; exit 1; }
      [ "$(headmode)" = on ] || { say "REFUSE: the asking-head rule is $(headmode), not on: this rule acts only with it"; exit 1; }
      [ "$(mode)" = observe ] && [ -e "$F" ] || { say "REFUSE: the rule goes on only from observe mode (file absent or already on)"; exit 1; }
      write on || { say "REFUSE: could not write $F"; exit 1; }
      chg "SCHED-V3 CAPHEAD ON ($WHO): rr/SCHED-V3-CAPHEAD mode on, sha256 $(sha256sum "$F" | cut -c1-12); an ordinary row whose only open hosts are at their whole-crate cap may start there; the whole-crate head keeps its place; undo: caphead.sh observe"
      say "CAPHEAD on";;
  off) WHY=${1:?why}; [ -e "$F" ] || { say "no rule file"; exit 0; }
      mv "$F" "$F.off-$(date -u +%Y%m%dT%H%M%SZ)" && chg "SCHED-V3 CAPHEAD OFF ($WHY): rr/SCHED-V3-CAPHEAD set aside; a host at its whole-crate cap waits for the head as before" && say "CAPHEAD off";;
  *) sed -n 2,8p "$0"; exit 2;;
esac
