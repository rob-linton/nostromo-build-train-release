#!/bin/bash
# harness6.sh <launch-out-file> <tagprefix>: wait for the row's START, then at minute 6 grep its live step output for "HARNESS:" (read-only)
set -u; cd /var/tmp/example-lane/rr; o=$1 pf=$2; end=$(( $(date +%s) + 7000 ))
while [ $(date +%s) -lt $end ]; do t=$(grep -oE "$pf-[0-9a-f]{8}-[a-z0-9]+" $o 2>/dev/null | head -n 1); [ -n "$t" ] && break; sleep 20; done
while [ $(date +%s) -lt $end ]; do r=$(timeout 60 bash poll-detached.sh $t 400000 </dev/null 2>&1); n=$(echo "$r" | grep -oE 'MOVED-TO [^ ]+' | tail -n1 | cut -d' ' -f2); [ -n "$n" ] && { t=$n; continue; }
  s=$(echo "$r" | grep -m1 'REMOTE-RUN START'); [ -n "$s" ] && break; sleep 20; done
host=$(echo "$s" | grep -oE 'host=[^ ]+' | cut -d= -f2); st=$(echo "$s" | grep -oE 'utc=[0-9T:-]+Z'); echo "START $t $host $st $(echo "$s" | grep -oE 'load=[0-9.]+')"
sleep 360; case $host in *worker_a) ip=198.51.100.66;; *) ip=198.51.100.15;; esac
SSH_AUTH_SOCK=/nonexistent/review/disabled-agent timeout 90 ssh -o UserKnownHostsFile=/var/tmp/build-train/ec2/known_hosts-interim -o StrictHostKeyChecking=yes -o BatchMode=yes builder@$ip "L=/home/builduser/review_lane/detached/$t.log; root=; for p in /proc/[0-9]*; do [ \"\$(readlink \$p/fd/1 2>/dev/null)\" = \"\$L\" ] && { root=\${p#/proc/}; break; }; done; [ -n \"\$root\" ] || { echo NO-PROC; exit 0; }; q=\$root; all=; while [ -n \"\$q\" ]; do n=; for p in \$q; do all=\"\$all \$p\"; n=\"\$n \$(ps -o pid= --ppid \$p | tr '\n' ' ')\"; done; q=\$(echo \$n); done; for f in \$(for p in \$all; do readlink /proc/\$p/fd/1 2>/dev/null; done | grep -E '^/tmp/' | sort -u); do echo \"MIN6 \$f HARNESS=\$(grep -c 'HARNESS:' \$f)\"; grep -m2 'HARNESS:' \$f | cut -c1-200; done; echo pgid=\$(ps -o pgid= -p \$root | tr -d ' ')"
