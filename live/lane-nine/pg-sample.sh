# pg-sample.sh (L9, S8.9 lever 3, read-only): every 5 s for N samples print time, connections on l6-pg2 (127.0.0.2),
# connections on the system PG (127.0.0.1), load1, held slot locks and lane claims in /tmp/test-lanes.
N=${1:-360}; for i in $(seq 1 $N); do
  a=$(psql -h 127.0.0.2 -d postgres -Atc "select count(*) from pg_stat_activity" 2>/dev/null); b=$(psql -h 127.0.0.1 -d postgres -Atc "select count(*) from pg_stat_activity" 2>/dev/null)
  h=0; for f in ~/locks/BUILD-VM-IN-USE-*.lock; do grep -q "^HOLDER" "$f" && h=$((h+1)); done
  echo "$(date -u +%T) pg2=$a pg1=$b load=$(cut -d' ' -f1 /proc/loadavg) held=$h lanes=$(ls /tmp/test-lanes 2>/dev/null | grep -c '\.claim$')"; sleep 5; done
