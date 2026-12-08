#!/bin/bash
# next.sh observe '<who gave the minute>' | on '<who>' [rows <n>] | rows <n> '<why>' | off '<why>' | status
# The fast poll for the rows next to start: rr/SCHED-V3-NEXT (docs/NEXT-RULE.md). `observe`: every answer is as without the
# file and each decision records which rows would be told. `on`: the head and the next asking rows (4 with no number, or
# `rows` 1 to 8) are answered HOLD-FASTPOLL instead of HOLD, when they ask for it (SLOTPICK_FASTPOLL_OK=1), so their
# launchers ask again in 5 s. It never changes who may start. `on` only from observe; `rows` changes the number while on
# (the watch's step down to 2); `observe` from absent or from on (the undo of on). `off` sets the file aside. The file is
# read by the PINNED engine, which must know the rule. Each change writes one CHANGES line.
set -u; RR=${NEXT_RR:-/var/tmp/example-lane/rr}; F=$RR/SCHED-V3-NEXT; E=${NEXT_ENGINE:-$HOME/train-v3/sched/pick.py}
say() { echo "$(date -u +%TZ) $*"; }; chg() { echo "$(date -u +%FT%TZ) v3 (session -54) $*" >> "$RR/CHANGES.md"; }
cmd=${1:-status}; shift || true
knows() { grep -q "SCHED-V3-NEXT" "$E" 2>/dev/null && grep -q "def next_rows" "$E" 2>/dev/null; }
mode() { [ -e "$F" ] && awk '$1 == "mode" && ($2 == "observe" || $2 == "on") { m = $2 } END { print (m == "" ? "observe" : m) }' "$F" || echo absent; }
rows() { [ -e "$F" ] && awk '$1 == "rows" && $2 ~ /^[1-8]$/ { n = $2 } END { print (n == "" ? 4 : n) }' "$F" || echo 4; }
write() { ( umask 113; printf 'mode %s\nrows %s\n# rr/SCHED-V3-NEXT: the fast poll for the rows next to start (ExampleOrg/build-train docs/NEXT-RULE.md). observe = every answer is as without this file, and each decision records which rows would be told. on = the head and the next asking rows, %s in all, are answered HOLD-FASTPOLL when they ask for it. It never changes who may start. Undo of on: next.sh observe. Remove this file to switch the rule off.\n' "$1" "$2" "$2" > "$F.new.$$" ) && mv "$F.new.$$" "$F"; }
okn() { [[ "${1:-}" =~ ^[1-8]$ ]]; }
case "$cmd" in
  status) say "rule file: $(mode)$([ -e "$F" ] && echo "; rows $(rows); sha256 $(sha256sum "$F" | cut -c1-12); since $(date -u -d @"$(stat -c %Y "$F")" +%TZ)")"
          say "engine decides: $([ -e "$RR/SCHED-V3-ON" ] && echo yes || echo 'no (bash picker: only the head is told, as before)'); pinned engine $(sha256sum "$E" 2>/dev/null | cut -c1-12) knows the rule: $(knows && echo yes || echo NO)";;
  observe) WHO=${1:?say who gave the minute}; was=$(mode); n=$(rows)
      knows || { say "REFUSE: the pinned engine ($E) does not know the rule: install the engine first"; exit 1; }
      [ "$was" != observe ] || { say "REFUSE: the rule file is already in observe"; exit 1; }
      write observe "$n" || { say "REFUSE: could not write $F"; exit 1; }
      chg "SCHED-V3 NEXT OBSERVE ($WHO): rr/SCHED-V3-NEXT mode observe, rows $n (was $was), sha256 $(sha256sum "$F" | cut -c1-12); no answer changes; each decision records which rows would be told to poll soon"
      say "NEXT observe (was $was)";;
  on) WHO=${1:?say who gave the minute}; n=4
      if [ "${2:-}" = rows ]; then okn "${3:-}" || { say "REFUSE: rows must be 1 to 8"; exit 2; }; n=$3; fi
      knows || { say "REFUSE: the pinned engine does not know the rule"; exit 1; }
      [ -e "$RR/SCHED-V3-ON" ] || { say "REFUSE: rr/SCHED-V3-ON is absent: the bash picker decides and tells only the head"; exit 1; }
      [ "$(mode)" = observe ] && [ -e "$F" ] || { say "REFUSE: the rule goes on only from observe mode (file absent or already on)"; exit 1; }
      write on "$n" || { say "REFUSE: could not write $F"; exit 1; }
      chg "SCHED-V3 NEXT ON ($WHO): rr/SCHED-V3-NEXT mode on, rows $n, sha256 $(sha256sum "$F" | cut -c1-12); the head and the next asking rows, $n in all, are answered HOLD-FASTPOLL when they ask for it; who may start is unchanged; undo: next.sh observe"
      say "NEXT on, rows $n";;
  rows) okn "${1:-}" || { say "REFUSE: rows must be 1 to 8"; exit 2; }; WHY=${2:?why}; was=$(rows)
      [ "$(mode)" = on ] || { say "REFUSE: rows is changed only while the rule is on (use on ... rows <n>)"; exit 1; }
      [ "$was" != "$1" ] || { say "rows is already $1"; exit 0; }
      write on "$1" || { say "REFUSE: could not write $F"; exit 1; }
      chg "SCHED-V3 NEXT ROWS $was -> $1 ($WHY): rr/SCHED-V3-NEXT mode on, sha256 $(sha256sum "$F" | cut -c1-12)"
      say "NEXT rows $was -> $1";;
  off) WHY=${1:?why}; [ -e "$F" ] || { say "no rule file"; exit 0; }
      mv "$F" "$F.off-$(date -u +%Y%m%dT%H%M%SZ)" && chg "SCHED-V3 NEXT OFF ($WHY): rr/SCHED-V3-NEXT set aside; only the head is told to poll soon, as before" && say "NEXT off";;
  *) sed -n 2,8p "$0"; exit 2;;
esac
