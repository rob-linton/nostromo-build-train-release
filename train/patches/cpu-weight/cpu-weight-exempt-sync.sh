#!/bin/bash
# cpu-weight-exempt-sync.sh: keep worker_b's /home/builduser/locks/CPU-WEIGHT-EXEMPT in step with the rows that must never
# be lowered (the observer, 22 Dec 2026: crit rows and cut builds). Runs on the fleet box every minute (user timer
# train-cpu-weight-exempt.timer). L6 (through the XO, 22 Dec 23:5xZ): CRIT rows carry the word CRIT on the picker's
# answer line, not a fixed tag prefix, so the picker's own marks are the source:
#   - cut rows: ^(crall|cut|l6cut)-                                      (L6's patterns)
#   - L6's standing CRIT stems: ^(l6cbf|l6mcb|l8zl|l6swr|l2ex|l2s3rp)-   (L6's patterns)
#   - every stem the picker answered with CRIT in the last CW_CRIT_H hours (rr/slotpick-answers.log: "<epoch> <stem> #<pr> CRIT ...")
#   - every running row whose PR has an unexpired line in rr/crit-prs.txt ("<pr> crit=... until=<epoch> ...")
# The file is written whole (tmp then mv) and only when its content changes. --print shows it and writes nothing.
set -u
RR=${CW_RR:-/var/tmp/example-lane/rr}
DB=${CW_DB:-$HOME/train-v3/state.db}
H=${CW_CRIT_H:-6}
NOW=${CW_NOW:-$EPOCHSECONDS}
build() {
  echo "# written by cpu-weight-exempt-sync.sh on the fleet box at $(date -u -d "@$NOW" +%Y-%m-%dT%H:%M:%SZ); never lowered"
  echo '^(crall|cut|l6cut)-'
  echo '^(l6cbf|l6mcb|l8zl|l6swr|l2ex|l2s3rp)-'
  awk -v since=$((NOW - H * 3600)) '$1 >= since && $4 == "CRIT" && $2 ~ /^[A-Za-z0-9_]+$/ {print "^" $2 "-"}' "$RR/slotpick-answers.log" 2>/dev/null | sort -u
  prs=$(awk -v now="$NOW" '$1 ~ /^[0-9]+$/ { for (i = 2; i <= NF; i++) if ($i ~ /^until=[0-9]+$/) { split($i, a, "="); if (a[2] + 0 > now) print $1 } }' "$RR/crit-prs.txt" 2>/dev/null | sort -u | paste -sd, -)
  [ -n "$prs" ] && python3 - "$DB" "$prs" <<'E'
import sqlite3, sys, re
c = sqlite3.connect('file:%s?mode=ro' % sys.argv[1], uri=True, timeout=5)
prs = [int(x) for x in sys.argv[2].split(',') if x.isdigit()]
q = "select tag from rows where state='running' and pr in (%s)" % ','.join('?' * len(prs))
for (t,) in c.execute(q, prs):
    print('^' + re.escape(t) + '$')
E
}
body=$(build)
if [ "${1:-}" = --print ]; then printf '%s\n' "$body"; exit 0; fi
sum=$(printf '%s\n' "$body" | grep -v '^#' | sha256sum | cut -c1-16)
last=$(cat "$HOME/train-v3/cpu-weight-exempt.last" 2>/dev/null)
[ "$sum" = "$last" ] && exit 0
printf '%s\n' "$body" | timeout 60 bash "$RR/bh-train.sh" worker_b run 'cat > /home/builduser/locks/CPU-WEIGHT-EXEMPT.tmp && mv /home/builduser/locks/CPU-WEIGHT-EXEMPT.tmp /home/builduser/locks/CPU-WEIGHT-EXEMPT && echo EXEMPT-OK' | grep -q EXEMPT-OK \
  && echo "$sum" > "$HOME/train-v3/cpu-weight-exempt.last" \
  || { echo "$(date -u +%FT%TZ) exempt sync: write to worker_b failed" >&2; exit 1; }
