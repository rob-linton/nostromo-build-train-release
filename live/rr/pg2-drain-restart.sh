#!/bin/bash
# L6 1 Dec (XO PG-cap ruling (a)): on worker_a, wait until l6-pg2 127.0.0.2 has 0 other client sessions on two polls
# 60 s apart, then pg_ctl restart -m fast so max_connections=1000 (auto.conf) applies; read back SHOW max_connections.
set -u; RR=/var/tmp/example-lane/rr; IP=198.51.100.66
D=$(mktemp -d); K=$(grep -oE 'K=[^;]+' $RR/hostsar.sh | head -n1 | cut -d= -f2)
{ SSH_AUTH_SOCK=/nonexistent/review/disabled-agent ssh-add -L > $D/k 2>/dev/null && export SSH_AUTH_SOCK=/nonexistent/review/disabled-agent; } || python3 /nonexistent/review/credential-helper-disabled get /example/disabled --out $D/k >/dev/null; chmod 600 $D/k
S(){ ssh -i $D/k -o UserKnownHostsFile=$K -o StrictHostKeyChecking=yes -o BatchMode=yes builder@$IP "$@"; }
trap 'rm -rf $D' EXIT
z=0
for i in $(seq 1 110); do
  n=$(S 'psql -h 127.0.0.2 -d postgres -Atc "select count(*) from pg_stat_activity where backend_type = \$\$client backend\$\$ and pid <> pg_backend_pid()"' 2>&1 | tail -n 1)
  echo "$(date -u +%TZ) clients=$n"
  if [ "$n" = 0 ]; then z=$((z+1)); else z=0; fi
  if [ $z -ge 2 ]; then
    S '/usr/lib/postgresql/16/bin/pg_ctl -D /home/builduser/l6-pg2/data -l /home/builduser/l6-pg2/pg.log -m fast -w restart </dev/null >/home/builduser/l6-pg2/pgctl.out 2>&1; echo pgctl-rc=$?; tail -n 2 /home/builduser/l6-pg2/pgctl.out; psql -h 127.0.0.2 -d postgres -Atc "show max_connections"'
    echo "$(date -u +%TZ) RESTART-DONE"; exit 0
  fi
  sleep 60
done; echo TIMEOUT-NOT-DRAINED; exit 5
