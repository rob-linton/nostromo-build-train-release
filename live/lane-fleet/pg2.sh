#!/bin/bash
# pg2.sh (L9, L6's steps 01:5xZ): start builder's l6-pg2 cluster on 127.0.0.2 with max_connections 300. Runs as builder.
d=/home/builduser/l6-pg2/data
if [ -f $d/postmaster.pid ]; then p=$(head -n1 $d/postmaster.pid); c=$(ps -o comm= -p "$p" 2>/dev/null)
  echo "stale pid $p -> '${c:-none}'"; [ -n "$c" ] && [ "$c" != postgres ] && mv $d/postmaster.pid $d/postmaster.pid.ec2b1-snapshot && echo "moved postmaster.pid aside"; fi
grep -q "^max_connections = '300'" $d/postgresql.auto.conf || echo "max_connections = '300'" >> $d/postgresql.auto.conf
/usr/lib/postgresql/16/bin/pg_ctl -D $d -l /home/builduser/l6-pg2/pg.log -w start </dev/null >/home/builduser/l6-pg2/pgctl.out 2>&1; echo "pg_ctl rc=$?"; tail -2 /home/builduser/l6-pg2/pgctl.out
ss -ltn | grep 127.0.0.2:5432
echo "max_connections=$(psql -h 127.0.0.2 -d postgres -Atc 'show max_connections')"
Q="select datname from pg_database where datname ~ '^sample_project_test_l' and datname not in (select datname from pg_stat_activity where datname is not null)"
echo "before: $(psql -h 127.0.0.2 -d postgres -Atc 'select datname from pg_database order by 1' | tr '\n' ' ')"
for db in $(psql -h 127.0.0.2 -d postgres -Atc "$Q"); do psql -h 127.0.0.2 -d postgres -qc "DROP DATABASE \"$db\"" && echo "dropped $db"; done
echo "after: $(psql -h 127.0.0.2 -d postgres -Atc 'select datname from pg_database order by 1' | tr '\n' ' ')"
