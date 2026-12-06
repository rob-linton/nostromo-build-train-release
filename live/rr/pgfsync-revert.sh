P="psql -h 127.0.0.1 -p 5432 -U builder -d postgres -At"
[ "$($P -c 'show data_directory')" = /var/lib/postgresql/16/main ] || { echo WRONG-CLUSTER; exit 2; }
$P -c "ALTER SYSTEM RESET fsync"; $P -c "SELECT pg_reload_conf()"; sleep 3
echo "REVERTED fsync=$($P -c 'show fsync') at $(date -u +%H:%M:%SZ)"
