#!/bin/bash
# slotpick.sh (L9, S8.9 lever 5, XO GO 1 Dec): print the slot letter with the SHORTEST queue right now, for
#   L6_SLOT=$(bash slotpick.sh [letters...]) bash queue-X-<kind>.sh $H
# instead of a slot letter fixed in the command file. Read-only: it reads each slot's lock file on its build host
# (HOLDER + WAITING lines, the build-vm-queue.sh format) and takes no lock; the row then queues through L6's own
# slot<x>-q.sh / q() exactly as before, so the lane (/tmp/test-lanes) and build-lock conventions are unchanged.
# Letters: default every slot (letters, digits, 2-char ids). Vec rows and milvus rows are no longer pinned (XO 1 Dec
# ~12:40Z: each vec leg has its own test lane, each milvus run its own server on an ephemeral port), nor chat/Flutter
# rows (L6 ~12:50Z: both hosts have Flutter 3.44.2 + node v24.22.3; queue-X-fe/chatfull fail loudly, exit 7, without
# them). Pass letters per call only to pin a kind. A pick made in the last 90 s counts as one more waiter on that slot until its WAITING
# line shows up, so a burst of launches spreads out instead of piling on one slot.
# Score in minutes = (holder + waiting + recent picks) x SLOTPICK_JOB_MIN (default 15, L6/XO 1 Dec; was 6; the XO's measured median job is
# 4.2 min) + SLOTPICK_COLD_MIN (default 30, L6: a cold api build is 25-40 min) when the slot's cargo target is cold
# (< 1000 files in remote-target-l6/debug/deps). SLOTPICK_COLD_MIN=0 for rows that build nothing (chat, lint).
# worker_b uses SLOTPICK_COLD_MIN_WORKER_B (default 0, XO 1 Dec ~13:0xZ: fill its empty cold slots now; 1.7 TB free),
# so an empty cold worker_b slot beats any slot that already holds a job. worker_a keeps SLOTPICK_COLD_MIN.
# On any read failure it prints the FIRST valid letter given (the old pinned behaviour) and says why on stderr; exit 0.
# A letter that is not a known slot (see host_of) is dropped with a warning; if none is left it prints NOTHING, so the
# queue-X script's own ${L6_SLOT:-<x>} default (the old pinned slot) applies. stdin is never read (a waiter's
# `while read` loop over its command file must keep its remaining lines).
set -uo pipefail
exec </dev/null
host_of() { case $1 in h|i|j|k|p|q|r|s|x|y|z|a|b|c|d|e|f|g) echo worker_a;; l|m|n|o|t|u|v|w|2|3|4|5|6|7|8|9|0|1|2b|2c|2d|2e|2f|2g) echo worker_b;; *) echo "";; esac; }
L=(); for a in "$@"; do for x in $a; do
  if [ -n "$(host_of "$x")" ]; then L+=("$x"); else echo "slotpick: ignoring unknown slot letter '$x'" >&2; fi; done; done
[ $# -gt 0 ] || L=(b c d e f g h i j k l m n o p q r s t u v w x y z a 2 3 4 5 6 7 8 9 0 1 2b 2c 2d 2e 2f 2g)
[ ${#L[@]} -gt 0 ] || { echo "slotpick: no known slot letter in: $*; printing nothing (queue-X default applies)" >&2; exit 0; }
BH=/var/tmp/lane-fleet/bh.sh; LED=${SLOTPICK_LEDGER:-/var/tmp/example-lane/rr/slotpick-recent.txt}; now=$(date +%s)
declare -A N W; JM=${SLOTPICK_JOB_MIN:-15}; CM=${SLOTPICK_COLD_MIN:-30}
[[ "$JM" =~ ^[0-9]+$ ]] || JM=15; [[ "$CM" =~ ^[0-9]+$ ]] || CM=30
CM2=${SLOTPICK_COLD_MIN_WORKER_B:-0}; [[ "$CM2" =~ ^[0-9]+$ ]] || CM2=0
for host in worker_a worker_b; do
  mine=(); for x in "${L[@]}"; do [ "$(host_of "$x")" = "$host" ] && mine+=("$x"); done
  [ ${#mine[@]} -gt 0 ] || continue
  out=$(timeout 40 bash "$BH" "$host" run "for x in ${mine[*]}; do f=~/locks/BUILD-VM-IN-USE-\${x^^}.lock; [ -e \$f ] && echo \$x \$(grep -cE '^(HOLDER|WAITING)' \$f) \$(ls ~/review_lane-\$x/remote-target-l6/debug/deps 2>/dev/null | wc -l); done" 2>/dev/null) || true
  while read -r x c w; do [[ "$x" =~ ^[a-z0-9]{1,2}$ && "$c" =~ ^[0-9]+$ ]] && { N[$x]=$c; W[$x]=${w:-0}; }; done <<< "$out"
done
best=; bestn=
for x in "${L[@]}"; do
  [ -n "${N[$x]:-}" ] || continue
  r=$(awk -v x="$x" -v t=$((now - 90)) '$1 == x && $2 > t' "$LED" 2>/dev/null | wc -l)
  cm=$CM; [ "$(host_of "$x")" = worker_b ] && cm=$CM2
  n=$(( (N[$x] + r) * JM )); [ "${W[$x]:-0}" -ge 1000 ] || n=$(( n + cm ))
  if [ -z "$best" ] || [ "$n" -lt "$bestn" ]; then best=$x; bestn=$n; fi
done
if [ -z "$best" ]; then echo "slotpick: could not read any queue for: ${L[*]}; using ${L[0]}" >&2; echo "${L[0]}"; exit 0; fi
echo "$best $now" >> "$LED"
tail -n 200 "$LED" > "$LED.tmp" 2>/dev/null && mv "$LED.tmp" "$LED"
summary=""; for x in "${L[@]}"; do summary+="$x=${N[$x]:-?}/${W[$x]:-?} "; done
echo "slotpick: $best (score ${bestn} min) of queue/deps ${summary% }" >&2
echo "$best"
