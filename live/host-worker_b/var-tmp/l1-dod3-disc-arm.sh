#!/usr/bin/env bash
set -u
RB="$1"; VB="$2"; FILT="$3"; TAG="$4"
echo "[$TAG] lane=${DATABASE_URL##*/} filter='$FILT'"
"$RB" "$FILT" --test-threads=1 > "/var/tmp/l1-dod3-disc-$TAG-rederive.log" 2>&1; rr=$?
echo "[$TAG] rederive rc=$rr $(grep -E '^test result:' "/var/tmp/l1-dod3-disc-$TAG-rederive.log" | tail -1)"
psql "$DATABASE_URL" -q -c "ANALYZE" >/dev/null 2>&1
echo "[$TAG] RESIDUE $(psql "$DATABASE_URL" -At -c "SELECT relname||'='||n_live_tup FROM pg_stat_user_tables WHERE n_live_tup>0 ORDER BY relname" 2>&1 | paste -sd' ')"
"$VB" --test-threads=1 > "/var/tmp/l1-dod3-disc-$TAG-vector.log" 2>&1; vr=$?
echo "[$TAG] vector rc=$vr $(grep -E '^test result:' "/var/tmp/l1-dod3-disc-$TAG-vector.log" | tail -1)"
grep -E 'a_new_version_replaces_the_old_point \.\.\. (ok|FAILED)' "/var/tmp/l1-dod3-disc-$TAG-vector.log" | sed "s/^/[$TAG] ANV /"
