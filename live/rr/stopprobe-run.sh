#!/bin/bash
# L6 2 Dec: XO item (i) proof. Wait until <tag>'s nextest-lanes run (pid on host <h>, cwd under review_lane-<slot>) has its lane
# databases on a PG (127.0.0.12 or 127.0.0.2), stop the row with ec2-stop-started.sh, wait 60 s, count its databases again.
# Step output is only printed when a step ends, so the lanes are found on the host itself, not in the log. args: <tag> <host>.
set -u; cd /var/tmp/example-lane/rr; T=$1; HOST=$2; slot=${T##*-}
look() { bash ssh-interim.sh $HOST <<EOS 2>/dev/null | grep -E '^(RUN|NONE)'
f=; for p in \$(pgrep -f '^bash \.\./scripts/nextest-lanes\.sh --slots 4'); do case \$(readlink /proc/\$p/cwd) in *review_lane-$slot/*) f=\$p;; esac; done
pr=${PR:-}; [ -n "\$pr" ] || pr=\$( [ -n "\$f" ] && printf %07d \$f); [ -n "\$pr" ] || { echo NONE; exit 0; }
for h in 127.0.0.12 127.0.0.2; do n=\$(psql -h \$h -U builder -d postgres -XAtq -c "select count(*) from pg_database where datname like 'sample_project_test_l9\${pr}%'" 2>/dev/null); echo "RUN pid=\${f:-gone} prefix=\$pr host=\$h dbs=\${n:-?} lanesproc=\$(pgrep -fc '^bash \.\./scripts/nextest-lanes\.sh --slots 4')"; done
EOS
}
for i in $(seq 1 90); do
  o=$(look); pr=$(echo "$o" | grep -oE 'prefix=[0-9]+' | head -1 | cut -d= -f2)
  if [ -n "$pr" ] && echo "$o" | grep -qE 'dbs=([5-9]|[1-9][0-9])'; then break; fi
  bash poll-detached.sh $T 3 2>/dev/null | grep -q "^DETACHED-END" && { echo "PROBE ENDED BEFORE LANES"; exit 2; }
  sleep 10
done
[ -n "${pr:-}" ] || { echo "PROBE NO LANES in 15 min"; exit 3; }
echo "$(date -u +%TZ) BEFORE-STOP:"; echo "$o"
L6_STOP_RACED=1 bash ec2-stop-started.sh $T "XO-RAMPG-proof:stop-a-row-mid-run" 2>&1 | tail -n 2
sleep 60
echo "$(date -u +%TZ) 60s-AFTER-STOP:"; PR=$pr look
bash poll-detached.sh $T 400 2>/dev/null | grep -v '^QUEUE' | grep -aE "Terminated|Killed|dropped|nextest-lanes:|DETACHED-END|== rc|NOT-RUN" | tail -n 8
