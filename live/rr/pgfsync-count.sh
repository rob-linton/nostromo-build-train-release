n=0; for p in $(pgrep -f "scripts/nextest-lanes.sh"); do tr '\0' '\n' < /proc/$p/environ 2>/dev/null | grep -qx "SAMPLECI_TEST_PG_HOST=127.0.0.1" && n=$((n+1)); done
w=$(psql -h 127.0.0.1 -p 5432 -U builder -d postgres -Atc "select count(*) from pg_stat_activity where wait_event like 'Checkpoint%'")
echo "NX127=$n CKPTWAIT=$w FSYNC=$(psql -h 127.0.0.1 -p 5432 -U builder -d postgres -Atc 'show fsync') $(date -u +%H:%M:%SZ)"
