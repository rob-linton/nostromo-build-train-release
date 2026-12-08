#!/bin/bash
# place.sh observe '<who gave the minute>' | redirect '<who>' | on '<who>' [target <n>] | off '<why>' | status
# The load-aware host choice: rr/SCHED-V3-PLACE (docs/SCHEDULER.md). `observe`: every answer stays the bash picker's and
# each log line carries where the rule would have sent the start. `redirect` (8 Dec 2026, the form the observer ruled
# for): the picker decides as always, and the start is moved to the other host only when that host is open under every
# one of the picker's own rules, has a slot no worse, and is lighter by more than the margin; it never holds or delays
# a start. `observe` from redirect is its undo. `on` is the rule as first built: it also HOLDS starts and does not ask
# the start gap (in 9.3 hours of observe it would have held 27% of starts), so it is refused unless PLACE_ON_RULED=1
# is set by whoever carries a ruling for it. `on`: the rule chooses the host (only when the engine
# decides: with rr/SCHED-V3-ON absent the bash picker decides and the file is only read by the shadow). The file is read
# by the PINNED engine, which must be a version that knows the rule. Each change writes one CHANGES line. Removing the
# file (or `off`) is the undo; the engine also sets the file aside itself when a host's 5-minute load passes revert-over.
set -u; RR=${PLACE_RR:-/var/tmp/example-lane/rr}; F=$RR/SCHED-V3-PLACE; E=${PLACE_ENGINE:-$HOME/train-v3/sched/pick.py}
say() { echo "$(date -u +%TZ) $*"; }; chg() { echo "$(date -u +%FT%TZ) v3 (session -54) $*" >> "$RR/CHANGES.md"; }
cmd=${1:-status}; shift || true
knows() { grep -q "SCHED-V3-PLACE" "$E" 2>/dev/null && grep -q "def place_would" "$E" 2>/dev/null; }
knows_redirect() { knows && grep -q "PLACE-REDIRECT" "$E" 2>/dev/null; }
mode() { [ -e "$F" ] && awk '$1 == "mode" && ($2 == "observe" || $2 == "on" || $2 == "redirect") { m = $2 } END { print (m == "" ? "observe" : m) }' "$F" || echo absent; }
write() { printf 'mode %s\n%s# rr/SCHED-V3-PLACE: the load-aware host choice of the v3 engine. Remove this file to go back to the bash picker'"'"'s host choice.\n' "$1" "${2:-}" > "$F.new.$$" && mv "$F.new.$$" "$F"; }
case "$cmd" in
  status) if [ -e "$F" ]; then say "rule file present: $(grep -v '^#' "$F" | tr '\n' ';'); since $(date -u -d @"$(stat -c %Y "$F")" +%TZ)"; else say "no rule file (hosts are chosen as the bash picker chooses them)"; fi
          say "engine decides: $([ -e "$RR/SCHED-V3-ON" ] && echo yes || echo 'no (bash picker)'); shadow: $([ -e "$RR/SCHED-V3-SHADOW" ] && echo on || echo off); pinned engine $(sha256sum "$E" 2>/dev/null | cut -c1-12) knows the rule: $(knows && echo yes || echo NO)"
          ls "$RR"/SCHED-V3-PLACE.reverted-* 2>/dev/null | sed 's/^/  set aside by the engine: /';;
  observe) WHO=${1:?say who gave the minute}
      knows || { say "REFUSE: the pinned engine ($E) does not know the rule: install the engine first"; exit 1; }
      [ ! -e "$RR/SCHED-V3-TESTMODE" ] || { say "REFUSE: rr/SCHED-V3-TESTMODE exists"; exit 1; }
      if [ "$(mode)" = redirect ]; then     # the undo of redirect: back to recording only
        write observe || { say "REFUSE: could not write $F"; exit 1; }
        chg "SCHED-V3 PLACE OBSERVE ($WHO): rr/SCHED-V3-PLACE mode observe (was redirect); every answer is the picker's own again; the decision log still records what redirect would do"
        say "PLACE observe (was redirect)"; exit 0; fi
      [ ! -e "$F" ] || { say "REFUSE: the rule file exists ($(head -n 1 "$F")): use off first"; exit 1; }
      write observe || { say "REFUSE: could not write $F"; exit 1; }
      chg "SCHED-V3 PLACE OBSERVE ($WHO): rr/SCHED-V3-PLACE created with mode observe; every answer stays the bash picker's; the $([ -e "$RR/SCHED-V3-ON" ] && echo decision || echo shadow) log lines carry where the rule would have sent each start (read: python3 train/bin/v3ctl.py place 1 80 85); undo: rm rr/SCHED-V3-PLACE"
      say "PLACE observe";;
  redirect) WHO=${1:?say who gave the minute}
      knows_redirect || { say "REFUSE: the pinned engine ($(sha256sum "$E" 2>/dev/null | cut -c1-12)) does not know mode redirect: install the engine first"; exit 1; }
      [ -e "$RR/SCHED-V3-ON" ] || { say "REFUSE: rr/SCHED-V3-ON is absent: the bash picker decides, so redirect would change nothing"; exit 1; }
      [ "$(mode)" = observe ] || { say "REFUSE: redirect goes on only from observe mode (the file is $(mode))"; exit 1; }
      write redirect || { say "REFUSE: could not write $F"; exit 1; }
      chg "SCHED-V3 PLACE REDIRECT ($WHO): rr/SCHED-V3-PLACE mode redirect; the picker decides as always and a start is moved to the other host only when that host is open under the picker's own rules, has a slot no worse and is lighter by more than 5 projected points; it never holds a start; undo: bash train/sched/place.sh observe '<why>'"
      say "PLACE redirect";;
  on) WHO=${1:?say who gave the minute}; extra=
      [ "${PLACE_ON_RULED:-0}" = 1 ] || { say "REFUSE: mode on is the rule as first built: it HOLDS starts and does not ask the start gap; the observer ruled on 8 Dec 2026 that it does not go on (use redirect). Set PLACE_ON_RULED=1 only with a ruling for it"; exit 1; }
      if [ "${2:-}" = target ]; then [[ "${3:-}" =~ ^[0-9]{2}$ ]] && [ "$3" -ge 40 ] && [ "$3" -le 90 ] || { say "REFUSE: target must be 40 to 90"; exit 2; }; extra="target $3"$'\n'; fi
      knows || { say "REFUSE: the pinned engine does not know the rule"; exit 1; }
      [ -e "$RR/SCHED-V3-ON" ] || { say "REFUSE: rr/SCHED-V3-ON is absent: the bash picker decides, so 'on' would change nothing but the shadow's comparison (which would then differ by design)"; exit 1; }
      [ -e "$F" ] && [ "$(head -n 1 "$F")" = "mode observe" ] || { say "REFUSE: the rule goes on only from observe mode (file absent or not in observe mode)"; exit 1; }
      write on "$extra" || { say "REFUSE: could not write $F"; exit 1; }
      chg "SCHED-V3 PLACE ON ($WHO): rr/SCHED-V3-PLACE mode on${extra:+, $(echo $extra)}; the v3 engine chooses the host by projected load; undo: rm rr/SCHED-V3-PLACE (the engine also sets it aside itself when a host's 5-minute load passes 92)"
      say "PLACE on ${extra}";;
  off) WHY=${1:?why}; [ -e "$F" ] || { say "no rule file"; exit 0; }
      mv "$F" "$F.off-$(date -u +%Y%m%dT%H%M%SZ)" && chg "SCHED-V3 PLACE OFF ($WHY): rr/SCHED-V3-PLACE set aside; hosts are chosen as the bash picker chooses them" && say "PLACE off";;
  *) sed -n 2,7p "$0"; exit 2;;
esac
