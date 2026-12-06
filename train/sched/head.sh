#!/bin/bash
# head.sh observe '<who gave the minute>' | on '<who>' [asking <n>] | off '<why>' | status
# The asking-head rule: rr/SCHED-V3-HEAD (docs/HEAD-RULE.md). `observe`: every answer stays the bash picker's rule (only
# the best-ranked waiter may start) and each log line carries what the rule would have done. `on`: a better-ranked waiter
# that is not asking, or is a full test-suite row while every host is at the cap, no longer stops the waiters behind it
# (only when the engine decides: with rr/SCHED-V3-ON absent the bash picker decides and the file is read by the shadow
# alone). The file is read by the PINNED engine, which must be a version that knows the rule. Each change writes one
# CHANGES line. Removing the file (or `off`) is the undo.
set -u; RR=${HEAD_RR:-/var/tmp/example-lane/rr}; F=$RR/SCHED-V3-HEAD; E=${HEAD_ENGINE:-$HOME/train-v3/sched/pick.py}
say() { echo "$(date -u +%TZ) $*"; }; chg() { echo "$(date -u +%FT%TZ) v3 (session -54) $*" >> "$RR/CHANGES.md"; }
cmd=${1:-status}; shift || true
knows() { grep -q "SCHED-V3-HEAD" "$E" 2>/dev/null && grep -q "def head_effective" "$E" 2>/dev/null; }
write() { printf 'mode %s\n%s# rr/SCHED-V3-HEAD: the asking-head rule of the v3 engine. Remove this file to go back to the bash picker'"'"'s rule (only the best-ranked waiter may start).\n' "$1" "${2:-}" > "$F.new.$$" && mv "$F.new.$$" "$F"; }
case "$cmd" in
  status) if [ -e "$F" ]; then say "rule file present: $(grep -v '^#' "$F" | tr '\n' ';'); since $(date -u -d @"$(stat -c %Y "$F")" +%TZ)"; else say "no rule file (only the best-ranked waiter may start, as the bash picker rules)"; fi
          say "engine decides: $([ -e "$RR/SCHED-V3-ON" ] && echo yes || echo 'no (bash picker)'); shadow: $([ -e "$RR/SCHED-V3-SHADOW" ] && echo on || echo off); pinned engine $(sha256sum "$E" 2>/dev/null | cut -c1-12) knows the rule: $(knows && echo yes || echo NO)";;
  observe) WHO=${1:?say who gave the minute}
      knows || { say "REFUSE: the pinned engine ($E) does not know the rule: install the engine first"; exit 1; }
      [ ! -e "$RR/SCHED-V3-TESTMODE" ] || { say "REFUSE: rr/SCHED-V3-TESTMODE exists"; exit 1; }
      [ ! -e "$F" ] || { say "REFUSE: the rule file exists ($(head -n 1 "$F")): use off first"; exit 1; }
      write observe || { say "REFUSE: could not write $F"; exit 1; }
      chg "SCHED-V3 HEAD OBSERVE ($WHO): rr/SCHED-V3-HEAD created with mode observe; every answer stays as the bash picker rules; the $([ -e "$RR/SCHED-V3-ON" ] && echo decision || echo shadow) log lines carry what the rule would have done (read: python3 train/bin/v3ctl.py head 1); undo: rm rr/SCHED-V3-HEAD"
      say "HEAD observe";;
  on) WHO=${1:?say who gave the minute}; extra=
      if [ "${2:-}" = asking ]; then [[ "${3:-}" =~ ^[0-9]{2,3}$ ]] && [ "$3" -ge 60 ] && [ "$3" -le 119 ] || { say "REFUSE: asking must be 60 to 119"; exit 2; }; extra="asking $3"$'\n'; fi
      knows || { say "REFUSE: the pinned engine does not know the rule"; exit 1; }
      [ -e "$RR/SCHED-V3-ON" ] || { say "REFUSE: rr/SCHED-V3-ON is absent: the bash picker decides, so 'on' would change nothing but the shadow's comparison (which would then differ by design)"; exit 1; }
      [ -e "$F" ] && [ "$(head -n 1 "$F")" = "mode observe" ] || { say "REFUSE: the rule goes on only from observe mode (file absent or not in observe mode)"; exit 1; }
      write on "$extra" || { say "REFUSE: could not write $F"; exit 1; }
      chg "SCHED-V3 HEAD ON ($WHO): rr/SCHED-V3-HEAD mode on${extra:+, $(echo $extra)}; a better-ranked waiter that is not asking, or is a full test-suite row with every host at the cap, no longer stops the waiters behind it; undo: rm rr/SCHED-V3-HEAD"
      say "HEAD on ${extra}";;
  off) WHY=${1:?why}; [ -e "$F" ] || { say "no rule file"; exit 0; }
      mv "$F" "$F.off-$(date -u +%Y%m%dT%H%M%SZ)" && chg "SCHED-V3 HEAD OFF ($WHY): rr/SCHED-V3-HEAD set aside; only the best-ranked waiter may start again" && say "HEAD off";;
  *) sed -n 2,8p "$0"; exit 2;;
esac
