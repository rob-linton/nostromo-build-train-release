#!/bin/bash
# L6 1 Dec: read-only sar + run-queue + arm-process snapshot on both interim hosts (XO after-figure). No writes on the hosts.
set -u; K=/var/tmp/build-train/ec2/known_hosts-interim; D=$(mktemp -d /dev/shm/l6k.XXXX); chmod 700 $D; trap 'find "$D" -type f -exec shred -u {} +; rmdir "$D"' EXIT
{ SSH_AUTH_SOCK=/nonexistent/review/disabled-agent ssh-add -L > $D/k 2>/dev/null && export SSH_AUTH_SOCK=/nonexistent/review/disabled-agent; } || python3 /nonexistent/review/credential-helper-disabled get /example/disabled --out $D/k >/dev/null; chmod 600 $D/k
for h in worker_a:198.51.100.66 worker_b:198.51.100.243; do n=${h%%:*}; ip=${h#*:}
 echo "== $n $(date -u +%TZ)"
 ssh -i $D/k -o UserKnownHostsFile=$K -o StrictHostKeyChecking=yes -o BatchMode=yes builder@$ip 'sar -u 10 3 2>/dev/null | tail -n 1; echo "nproc=$(nproc) load=$(cut -d" " -f1-3 /proc/loadavg)"; echo "arms-par=$(pgrep -fc l6-docsgate-exec-par.py) arms-serial=$(pgrep -fc "l6-docsgate-exec.py") cargo=$(pgrep -c cargo) rustc=$(pgrep -c rustc)"' </dev/null
done
