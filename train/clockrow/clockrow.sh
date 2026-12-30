#!/bin/bash
# clockrow.sh "2027-01-01 10:57" ["2027-01-01 12:00" ...]: named backend tests with program, database and Redis on another day. From a checkout's backend folder (a build row).
# In plain English: builds with today's clock; then runs the same tests twice on a PostgreSQL of its own: once today (the control), once on the given day.
# Nothing is installed and nobody's clock changes: only processes started here with wallclock.so see the other day. All of it is removed at the end.
set -u
[ $# -ge 1 ] || { echo "give one or more days and hours, our local time"; exit 2; }; WHENS=("$@"); HERE=$(cd "$(dirname "$0")" && pwd); H=$(git rev-parse HEAD) || exit 2
O=$HOME/review_lane/raw/named/clock3-${H:0:8}; mkdir -p "$O"; W=$(mktemp -d "$HOME/optclock.XXXXXX") || exit 2; PGB=$(ls -d /usr/lib/postgresql/*/bin | sort -V | tail -n 1)
stop_pg() { [ -s "$W/pg/postmaster.pid" ] && "$PGB/pg_ctl" -D "$W/pg" -m immediate stop >/dev/null 2>&1; return 0; }
trap 'stop_pg; rm -rf "$W"' EXIT
gcc -O2 -shared -fPIC -o "$W/wallclock.so" "$HERE/wallclock.c" -ldl || { echo "CLOCK NO RESULT: the clock library did not build"; exit 2; }
echo "START $(date -u +%FT%TZ) head=$H"
# 1. everything is compiled with the ordinary clock
while IFS=$'\t' read -r g args expr lane; do
  a=(cargo nextest run --no-run --locked); read -ra x <<< "$args"; a+=("${x[@]}")
  "${a[@]}" > "$O/$g.build" 2>&1 || { echo "BUILD FAILED $g"; grep -aE '^error' -A6 "$O/$g.build" | head -30; exit 2; }
  echo "BUILT $g $(date -u +%T)"
done < "$HERE/groups.tsv"
# 2. each test program gets the clock in the slot wrapper of THIS checkout; the Redis servers through the PATH
sed -i 's|^exec "\$@"$|exec env WALL_OFFSET="${OPT_WALL:-0}" LD_PRELOAD="$OPT_SO" "$@"|' ../scripts/nextest-slot-wrapper.sh; grep -q 'OPT_SO' ../scripts/nextest-slot-wrapper.sh || { echo "CLOCK NO RESULT: the wrapper has another form"; exit 2; }
mkdir -p "$W/bin"; printf '#!/bin/bash\nexec env WALL_OFFSET="${OPT_WALL:-0}" LD_PRELOAD="$OPT_SO" /usr/bin/redis-server "$@"\n' > "$W/bin/redis-server"; chmod +x "$W/bin/redis-server"
export OPT_SO="$W/wallclock.so" PATH="$W/bin:$PATH" SAMPLECI_TEST_PG_HOST=127.0.0.1 PGPORT=$(python3 -c 'import socket; s=socket.socket(); s.bind(("127.0.0.1",0)); print(s.getsockname()[1])'); unset DATABASE_URL REDIS_URL
bad=0
for n in 0 $(seq 1 ${#WHENS[@]}); do
  run=moved$n; [ $n = 0 ] && run=today; WHEN=${WHENS[$((n>0?n-1:0))]}
  OPT_WALL=0; [ "$run" = today ] || OPT_WALL=$(( $(TZ=Australia/Melbourne date -d "$WHEN" +%s) - $(date +%s) )); export OPT_WALL
  stop_pg; rm -rf "$W/pg"; "$PGB/initdb" -D "$W/pg" -A trust -E UTF8 --locale=C.UTF-8 > "$O/initdb.log" 2>&1 || { echo "CLOCK NO RESULT: initdb"; exit 2; }
  env WALL_OFFSET="$OPT_WALL" LD_PRELOAD="$OPT_SO" "$PGB/pg_ctl" -D "$W/pg" -w -l "$O/pg-$run.log" -o "-p $PGPORT -c listen_addresses=127.0.0.1 -c unix_socket_directories=$W -c max_connections=1000 -c fsync=off -c shared_buffers=512MB" start >/dev/null || { echo "CLOCK NO RESULT: PostgreSQL did not start"; tail -5 "$O/pg-$run.log"; exit 2; }
  echo "CLOCK $run: database $(psql -h 127.0.0.1 -d postgres -Atc "select to_char(now() at time zone 'UTC','YYYY-MM-DD HH24:MI') || ' UTC'"), a program $(env WALL_OFFSET="$OPT_WALL" LD_PRELOAD="$OPT_SO" date -u '+%F %R UTC'), the machine $(date -u '+%F %R UTC')"
  while IFS=$'\t' read -r g args expr lane; do
    [ "$expr" = - ] && expr=; read -ra x <<< "$args"; e=(); [ -n "$expr" ] && e=(-E "$expr")
    ../scripts/nextest-lanes.sh --slots 12 $lane --fresh test -- --locked --no-fail-fast --success-output immediate "${x[@]}" "${e[@]}" > "$O/$run-$g.out" 2>&1; rc=$?
    echo "RUN $run $g rc=$rc |$(grep -aE '^ *Summary \[' "$O/$run-$g.out" | tail -n 1)| lines dated today $(grep -ac "$(date -u +%F)T" "$O/$run-$g.out"), dated the other day $(grep -acE "$(env WALL_OFFSET="$OPT_WALL" LD_PRELOAD="$OPT_SO" date -u +%F)T" "$O/$run-$g.out")"
    [ -n "$(grep -aE '^ *Summary \[' "$O/$run-$g.out")" ] && ! grep -aqE "Summary.* 0 tests run" "$O/$run-$g.out" || { echo "CLOCK NO RESULT for $run $g"; grep -aE 'NO DATA|^error' "$O/$run-$g.out" | head -5; bad=2; }
    grep -aE '^ *(FAIL|TIMEOUT|SIGABRT|SIGSEGV) \[' "$O/$run-$g.out" | sed -E 's/^ *(FAIL|TIMEOUT|SIGABRT|SIGSEGV) \[[^]]*\] *(\([^)]*\))? */\1 /' | sort -u > "$O/$run-$g.red"
  done < "$HERE/groups.tsv"
done
# 3. what fell only at the other hours
for n in $(seq 1 ${#WHENS[@]}); do for f in "$O"/moved$n-*.red; do g=$(basename "$f" .red); g=${g#moved$n-}; only=$(comm -13 "$O/today-$g.red" "$f"); echo "== ${WHENS[$((n-1))]} $g: red today $(wc -l < "$O/today-$g.red"), red then $(wc -l < "$f"); ONLY then:"; printf '%s\n' "$only" | cut -c1-220; [ -z "$only" ] || [ "$bad" = 2 ] || bad=1; done; done
echo "CLOCK-ROW $([ $bad = 0 ] && echo 'NOTHING FELL ONLY AT THE OTHER HOURS' || { [ $bad = 1 ] && echo 'SOME FELL ONLY AT THE OTHER HOURS' || echo 'NO RESULT for a part'; }), commit $H, raw in $O"
exit $bad
