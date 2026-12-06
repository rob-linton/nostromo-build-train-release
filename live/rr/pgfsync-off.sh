P="psql -h 127.0.0.1 -p 5432 -U builder -d postgres -At -F |"
w(){ echo "$1 $(date -u +%H:%M:%SZ) $($P -c "select string_agg(wait_event||'='||n||'/max'||mx||'s', ' ') from (select wait_event, count(*) n, max(round(extract(epoch from now()-query_start))) mx from pg_stat_activity where wait_event like 'Checkpoint%' group by 1) s") req=$($P -c 'select checkpoints_req from pg_stat_bgwriter')"; }
[ "$($P -c 'show data_directory')" = /var/lib/postgresql/16/main ] || { echo WRONG-CLUSTER; exit 2; }
w BEFORE
$P -c "show fsync"
$P -c "ALTER SYSTEM SET fsync = off"
$P -c "SELECT pg_reload_conf()"
sleep 3
echo "fsync now: $($P -c 'show fsync') at $(date -u +%H:%M:%SZ)"
sleep 30; w AFTER30s
sleep 60; w AFTER90s
