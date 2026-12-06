#!/bin/bash
# shadow.sh on [N] '<who gave the minute>' | share <N> '<why>' | off '<why>' | status
# The scheduler's shadow: rr/SCHED-V3-SHADOW (first line = N: one picker call in N is also put to the pinned engine, in
# the background, after the bash picker has answered; decide only; one line per compared call in
# ~/train-v3/sched-shadow.jsonl). The bash picker decides every call. Refuses to start unless the live picker carries the
# hand-over lines, the pinned engine exists, and rr/SCHED-V3-ON is absent. Each change writes one CHANGES line.
set -u; RR=${SHADOW_RR:-/var/tmp/example-lane/rr}; F=$RR/SCHED-V3-SHADOW; E=${SHADOW_ENGINE:-$HOME/train-v3/sched/pick.py}
say() { echo "$(date -u +%TZ) $*"; }; chg() { echo "$(date -u +%FT%TZ) v3 (session -54) $*" >> "$RR/CHANGES.md"; }
cmd=${1:-status}; shift || true
valid() { [[ "$1" =~ ^[0-9]{1,5}$ ]] && [ "$1" -ge 1 ]; }
write() { printf '%s\n# first line: one picker call in N is compared with the v3 engine (decide only). Remove this file to stop.\n' "$1" > "$F.new.$$" && mv "$F.new.$$" "$F"; }
case "$cmd" in
  status) if [ -e "$F" ]; then say "shadow ON, share 1 in $(head -n 1 "$F" | awk '{print $1}'); file since $(date -u -d @"$(stat -c %Y "$F")" +%TZ)"; else say "shadow off"; fi
          [ -e "$RR/SCHED-V3-ON" ] && say "NOTE rr/SCHED-V3-ON exists: the engine is deciding, the shadow file is not read"
          say "live picker $(sha256sum "$RR/slotpick.sh" | cut -c1-12); pinned engine $(sha256sum "$E" 2>/dev/null | cut -c1-12); log lines $(wc -l < "$HOME/train-v3/sched-shadow.jsonl" 2>/dev/null || echo 0)";;
  on) N=${1:-5}; WHO=${2:?say who gave the minute}; valid "$N" || { say "REFUSE: N must be a whole number of 1 or more"; exit 2; }
      grep -q 'SCHED-V3-SHADOW' "$RR/slotpick.sh" || { say "REFUSE: the live picker does not carry the hand-over lines"; exit 1; }
      [ -s "$E" ] || { say "REFUSE: no pinned engine at $E"; exit 1; }
      [ ! -e "$RR/SCHED-V3-ON" ] || { say "REFUSE: rr/SCHED-V3-ON exists (the engine is deciding)"; exit 1; }
      [ ! -e "$RR/SCHED-V3-TESTMODE" ] || { say "REFUSE: rr/SCHED-V3-TESTMODE exists"; exit 1; }
      [ ! -e "$F" ] || { say "REFUSE: the shadow is already on (use: share <N>)"; exit 1; }
      write "$N" || { say "REFUSE: could not write $F"; exit 1; }
      chg "SCHEDULER SHADOW ON ($WHO): rr/SCHED-V3-SHADOW created, share 1 in $N; the bash picker (rr/slotpick.sh $(sha256sum "$RR/slotpick.sh" | cut -c1-12)) decides every call; the pinned engine $(sha256sum "$E" | cut -c1-12) is asked in the background after the answer, decide only, log ~/train-v3/sched-shadow.jsonl; undo: rm rr/SCHED-V3-SHADOW"
      say "SHADOW ON share 1 in $N";;
  share) N=${1:?N}; WHY=${2:?why}; valid "$N" || { say "REFUSE: N must be a whole number of 1 or more"; exit 2; }
      [ -e "$F" ] || { say "REFUSE: the shadow is off"; exit 1; }; old=$(head -n 1 "$F" | awk '{print $1}')
      write "$N" || { say "REFUSE: could not write $F"; exit 1; }
      chg "SCHEDULER SHADOW SHARE 1 in $old -> 1 in $N ($WHY); undo: bash train/sched/shadow.sh share $old"
      say "SHADOW share 1 in $old -> 1 in $N";;
  off) WHY=${1:?why}; [ -e "$F" ] || { say "shadow already off"; exit 0; }
      mv "$F" "$F.off-$(date -u +%Y%m%dT%H%M%SZ)" && chg "SCHEDULER SHADOW OFF ($WHY): rr/SCHED-V3-SHADOW set aside" && say "SHADOW OFF";;
  *) sed -n 2,6p "$0"; exit 2;;
esac
