#!/bin/bash
# host-pgsample.sh <api.out path> <out prefix>: L6 2 Dec (XO): read-only. Wait for nextest's "Starting N tests" in the pre-proof's
# api.out, then sample pg_stat_activity on 127.0.0.12 once a second over ONE psql connection (\watch 1) until "Summary [" appears
# (cap 7200 s), with /proc/loadavg once a second beside it. No setting, reload or restart; no queue or loop script touched.
set -u; f=$1; o=$2; end=$(( $(date +%s) + 7200 ))
until grep -qE 'Starting [0-9]+ tests?' "$f" 2>/dev/null; do [ $(date +%s) -ge $end ] && { echo "# never started" > "$o.txt"; exit 0; }; sleep 5; done
echo "# start $(date -u +%FT%TZ) file=$f nproc=$(nproc)" > "$o.txt"
Q="select to_char(clock_timestamp(),'HH24:MI:SS') t, coalesce(wait_event_type,'none') wt, coalesce(wait_event,'-') we, state, count(*) n from pg_stat_activity where state <> 'idle' and backend_type = 'client backend' and pid <> pg_backend_pid() group by 2,3,4 order by 5 desc;"
printf '%s\n\\watch 1\n' "$Q" | psql -h 127.0.0.12 -U builder -d postgres -XAt -F'|' -v ON_ERROR_STOP=1 >> "$o.txt" 2>&1 &
pp=$!
while ! grep -q 'Summary \[' "$f" 2>/dev/null && [ $(date +%s) -lt $end ]; do echo "$(date -u +%T) $(cut -d' ' -f1-3 /proc/loadavg)"; sleep 1; done > "$o.load"
kill $pp 2>/dev/null; echo "# end $(date -u +%FT%TZ)" >> "$o.txt"
