#!/bin/bash
# L6 1 Dec (XO lever 3b): RAM, fsync-off PostgreSQL 16 for slot test rows, on 127.0.0.12:5432, data in /dev/shm/l6-rampg.
# Mirrors l6-pg2's pg_hba (builder/postgres trust, others scram) and the observer's pg-settings.txt. Idempotent: refuses if running.
set -u; B=/usr/lib/postgresql/18/bin; R=/dev/shm/l6-rampg; DD=$R/data
if [ -s $DD/postmaster.pid ] && $B/pg_ctl -D $DD status >/dev/null 2>&1; then echo "RAMPG-ALREADY-RUNNING"; exit 0; fi
mkdir -p $R/sock; chmod 700 $R
[ -s $DD/PG_VERSION ] || $B/initdb -D $DD -U postgres --auth-local=trust --auth-host=scram-sha-256 -E UTF8 > $R/initdb.log 2>&1 || { echo "INITDB-FAIL"; tail -n 5 $R/initdb.log; exit 3; }
cat > $DD/pg_hba.conf <<'H'
local all builder trust
local all postgres trust
host all builder 127.0.0.0/8 trust
host all postgres 127.0.0.0/8 trust
host all all 127.0.0.0/8 scram-sha-256
H
cat >> $DD/postgresql.conf <<C
# L6 RAM PG (lever 3b)
listen_addresses = '127.0.0.12'
port = 5432
unix_socket_directories = '$R/sock'
max_connections = 3000
shared_buffers = 1GB   # XO 2 Dec 02:15Z: 16GB made every checkpoint (DROP DATABASE, wal recycle) flush GBs; measured on worker_b, 16 workers: wal_log create+drop 44/s at 16GB vs 58/s at 1GB, file_copy 73/s vs 177/s
fsync = off
synchronous_commit = off
full_page_writes = off
wal_level = minimal
max_wal_senders = 0
checkpoint_timeout = 5min
max_wal_size = 1GB
min_wal_size = 80MB
archive_mode = off
io_workers = 16   # L6 27 Dec (observer): 3 -> 16, a fresh test database 2.42 s -> 0.35 s on average. Undo: delete this line; live: ALTER SYSTEM RESET io_workers; SELECT pg_reload_conf();
jit = off   # as the package sets it for its role; copies of the template lose it (observer 29 Dec 00:59). Undo: delete this line; live: ALTER SYSTEM RESET jit; SELECT pg_reload_conf();
timezone = 'Etc/UTC'
C
$B/pg_ctl -D $DD -l $R/pg.log -w -t 60 start </dev/null > $R/pgctl.out 2>&1; rc=$?
echo "PGCTL rc=$rc"; tail -n 3 $R/pgctl.out
psql -h 127.0.0.12 -U postgres -At postgres <<'S'
DO $$BEGIN IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='builder') THEN CREATE ROLE builder SUPERUSER LOGIN; END IF; END$$;
SELECT 'RAMPG-OK '||version();
SHOW max_connections; SHOW fsync; SHOW shared_buffers; SHOW data_directory;
S
