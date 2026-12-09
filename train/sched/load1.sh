#!/bin/bash
# load1.sh observe '<who gave the minute>' [window <s>] | on '<who>' [window <s>] | window <s> '<why>' | off '<why>' | status
# The 1-minute start: rr/SCHED-V3-LOAD1 (docs/LOAD1-RULE.md). `observe`: every answer is as without the file and each
# decision records, for each host, what the rule would have answered. `on`: a host takes a start when its 1-MINUTE load plus
# the charges of its starts in the window (seconds, 30 to 300; without a number the picker's charge window, 300) is at or
# under the hold; the 5-minute load over the hold still shuts the host and the start gap stands. `on` only from observe;
# `window` changes the number in either mode; `observe` from absent or from on (the undo of on). `off` sets the file aside.
# The engine sets the file aside by itself while it is on and a host's 5-minute load passes revert-over (92). The file is
# read by the PINNED engine, which must know the rule. Each change writes one CHANGES line.
set -u; RR=${LOAD1_RR:-/var/tmp/example-lane/rr}; F=$RR/SCHED-V3-LOAD1; E=${LOAD1_ENGINE:-$HOME/train-v3/sched/pick.py}
say() { echo "$(date -u +%TZ) $*"; }; chg() { echo "$(date -u +%FT%TZ) v3 (session -54) $*" >> "$RR/CHANGES.md"; }
cmd=${1:-status}; shift || true
knows() { grep -q "SCHED-V3-LOAD1" "$E" 2>/dev/null && grep -q "def load1_params" "$E" 2>/dev/null; }
mode() { [ -e "$F" ] && awk '$1 == "mode" && ($2 == "observe" || $2 == "on") { m = $2 } END { print (m == "" ? "observe" : m) }' "$F" || echo absent; }
win() { [ -e "$F" ] && awk '$1 == "window" && $2 ~ /^[0-9]+$/ && $2 >= 30 && $2 <= 300 { n = $2 } END { print (n == "" ? "default" : n) }' "$F" || echo default; }
write() { ( umask 113; { printf 'mode %s\n' "$1"; [ "$2" = default ] || printf 'window %s\n' "$2"; printf 'revert-over 92\n# rr/SCHED-V3-LOAD1: the 1-minute start (ExampleOrg/build-train docs/LOAD1-RULE.md). observe = every answer is as without this file, and each decision records what the rule would answer on each host. on = a host takes a start when its 1-minute load + the charges of its starts in the window is at or under the hold (rr/LOAD-HOLD); the 5-minute load over the hold still shuts the host. While on, the engine sets this file aside when a host'"'"'s 5-minute load passes revert-over. Written by train/sched/load1.sh.\n'; } > "$F.tmp-54" && mv "$F.tmp-54" "$F" ); }
okw() { [[ "${1:-}" =~ ^[0-9]+$ ]] && [ "$1" -ge 30 ] && [ "$1" -le 300 ]; }
case "$cmd" in
  status) say "rule file: $(mode)$([ -e "$F" ] && echo "; window $(win); sha256 $(sha256sum "$F" | cut -c1-12); since $(date -u -d @"$(stat -c %Y "$F")" +%TZ)")"
          say "engine decides: $([ -e "$RR/SCHED-V3-ON" ] && echo yes || echo 'no (bash picker: the hold reads the 5-minute load)'); pinned engine $(sha256sum "$E" 2>/dev/null | cut -c1-12) knows the rule: $(knows && echo yes || echo NO)";;
  observe) WHO=${1:?say who gave the minute}; was=$(mode); w=$(win)
      if [ "${2:-}" = window ]; then okw "${3:-}" || { say "REFUSE: window must be 30 to 300"; exit 2; }; w=$3; fi
      knows || { say "REFUSE: the pinned engine ($E) does not know the rule: install the engine first"; exit 1; }
      [ "$was" != observe ] || { say "REFUSE: the rule file is already in observe"; exit 1; }
      write observe "$w" || { say "REFUSE: could not write $F"; exit 1; }
      chg "SCHED-V3 LOAD1 OBSERVE ($WHO): rr/SCHED-V3-LOAD1 mode observe, window $w (was $was), sha256 $(sha256sum "$F" | cut -c1-12); no answer changes; each decision records what the 1-minute start would answer on each host"
      say "LOAD1 observe (was $was), window $w";;
  on) WHO=${1:?say who gave the minute}; w=$(win)
      if [ "${2:-}" = window ]; then okw "${3:-}" || { say "REFUSE: window must be 30 to 300"; exit 2; }; w=$3; fi
      knows || { say "REFUSE: the pinned engine does not know the rule"; exit 1; }
      [ -e "$RR/SCHED-V3-ON" ] || { say "REFUSE: rr/SCHED-V3-ON is absent: the bash picker decides and never reads this file"; exit 1; }
      [ "$(mode)" = observe ] && [ -e "$F" ] || { say "REFUSE: the rule goes on only from observe mode (file absent or already on)"; exit 1; }
      write on "$w" || { say "REFUSE: could not write $F"; exit 1; }
      chg "SCHED-V3 LOAD1 ON ($WHO): rr/SCHED-V3-LOAD1 mode on, window $w, sha256 $(sha256sum "$F" | cut -c1-12); the hold reads each host's 1-minute load + the charges of its starts in the window; the 5-minute load over the hold still shuts a host; undo: load1.sh observe"
      say "LOAD1 on, window $w";;
  window) okw "${1:-}" || { say "REFUSE: window must be 30 to 300"; exit 2; }; WHY=${2:?why}; was=$(win); m=$(mode)
      [ "$m" != absent ] || { say "REFUSE: no rule file (use observe ... window <s>)"; exit 1; }
      [ "$was" != "$1" ] || { say "window is already $1"; exit 0; }
      write "$m" "$1" || { say "REFUSE: could not write $F"; exit 1; }
      chg "SCHED-V3 LOAD1 WINDOW $was -> $1 ($WHY): rr/SCHED-V3-LOAD1 mode $m, sha256 $(sha256sum "$F" | cut -c1-12)"
      say "LOAD1 window $was -> $1 (mode $m)";;
  off) WHY=${1:?why}; [ -e "$F" ] || { say "no rule file"; exit 0; }
      mv "$F" "$F.off-$(date -u +%Y%m%dT%H%M%SZ)" && chg "SCHED-V3 LOAD1 OFF ($WHY): rr/SCHED-V3-LOAD1 set aside; the hold reads the 5-minute load, as the bash picker does" && say "LOAD1 off";;
  *) sed -n 2,9p "$0"; exit 2;;
esac
