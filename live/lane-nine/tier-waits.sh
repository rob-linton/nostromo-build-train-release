#!/bin/bash
# tier-waits.sh: per tier, the waiting rows on every interim slot and how long each has waited (XO check after slot tiers:
# main rows' waits under ~15 min). Read-only (bh.sh). One summary line per host, then the prio/union waiters.
for h in worker_a worker_b; do
  bash /var/tmp/lane-fleet/bh.sh $h run 'now=$(date -u +%s); for f in ~/locks/BUILD-VM-IN-USE-*.lock /tmp/BUILD-VM-IN-USE*.lock; do [ -s "$f" ] || continue
    s=${f##*IN-USE-}; s=${s%.lock}; grep -E "^WAITING" "$f" | while read -r _ j; do
      l=$(grep -o "\"lane\":\"[^\"]*" <<< "$j" | cut -d\" -f4); t=$(grep -o "\"since_utc\":\"[^\"]*" <<< "$j" | cut -d\" -f4)
      p=$(grep -o "\"purpose\":\"[^\"]*" <<< "$j" | cut -d\" -f4 | grep -oE "[0-9a-f]{8}" | head -1)
      echo "$s $l $(( (now - $(date -u -d "$t" +%s)) / 60 )) $p"; done; done' 2>/dev/null | sort -u > /tmp/.l9tw.$h
  awk -v h=$h -v ts="$(date -u +%TZ)" '{n[$2]++; if ($3>m[$2]) m[$2]=$3; s[$2]+=$3} END {printf "%s %s", ts, h; for (k in n) printf "  %s: %d waiting, max %d min, mean %d", k, n[k], m[k], s[k]/n[k]; print ""}' /tmp/.l9tw.$h
  awk '$2=="prio" || $2=="union" {print "   " $0}' /tmp/.l9tw.$h; rm -f /tmp/.l9tw.$h
done
