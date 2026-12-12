#!/bin/bash
# ec2-cancel-queued.sh <tag>: TERM the ONE queue waiter whose fd1 is ~/review_lane/detached/<tag>.log, only while the
# log has no "REMOTE-RUN START" (a running job keeps the lock: never kill it this way). Exact pid, ppid!=1, printed first.
set -eu; tag=$1
# L6 2 Dec (XO: a row that never ran is NOT-RUN, never red): after the TERM, stamp the job's own log with a NOT-RUN line
# (reason from L6_CANCEL_REASON, e.g. "moved-to-<newtag>"), so any reader of a DETACHED-END rc=1 with 0 steps sees why.
R=$(printf %s "${L6_CANCEL_REASON:-cancelled}" | tr -cd 'a-zA-Z0-9._:-')
case "${tag##*-}" in 3[a-x]) echo "REFUSE worker_c (i-00000000000000000) is TERMINATED by Captain order 2 Dec 21:36 AEDT: no row is queued, moved, started or read there; no third build machine unless the Captain directs it" >&2; exit 3;; h|i|j|k|p|q|r|s|x|y|z|a|b|c|d|e|f|g|1b|1c|1d|1e) HOST=contact-317ae6@example.invalid; KH=/var/tmp/build-train/ec2/known_hosts-interim;; l|m|n|o|t|u|v|w|2|3|4|5|6|7|8|9|0|1|2b|2c|2d|2e|2f|2g|2h|2i|2j|2k|2l|2m|2n|2o) HOST=contact-218424@example.invalid; KH=/var/tmp/build-train/ec2/known_hosts-interim;; *) HOST=contact-5fb022@example.invalid; KH=/var/tmp/build-train/ec2/known_hosts;; esac
D=$(mktemp -d -p /dev/shm); trap 'find "$D" -type f -exec shred -u {} +; rmdir "$D"' EXIT
{ SSH_AUTH_SOCK=/nonexistent/review/disabled-agent ssh-add -L > $D/k 2>/dev/null && export SSH_AUTH_SOCK=/nonexistent/review/disabled-agent; } || python3 /nonexistent/review/credential-helper-disabled get /example/disabled --out $D/k >/dev/null
timeout 90 ssh -i $D/k -o UserKnownHostsFile=$KH -o StrictHostKeyChecking=yes -o BatchMode=yes -o ConnectTimeout=15 $HOST "set -u; L=\$HOME/review_lane/detached/$tag.log
grep -q 'REMOTE-RUN START' \$L && { echo 'REFUSE: $tag already started'; exit 1; }
p=''; for f in /proc/[0-9]*/fd/1; do [ \"\$(readlink \$f 2>/dev/null)\" = \"\$L\" ] || continue; q=\${f#/proc/}; q=\${q%%/*}; pp=\$(awk '{print \$4}' /proc/\$q/stat); a=\$(tr '\0' ' ' < /proc/\$q/cmdline | cut -c1-90); echo \"cand \$q ppid=\$pp \$a\"; case \"\$a\" in *build-vm-queue*) [ \"\$pp\" != 1 ] && p=\"\$p \$q\";; esac; done
set -- \$p; [ \$# -eq 1 ] || { echo \"REFUSE: \$# queue candidates\"; exit 1; }
kill -TERM \$1 && sleep 3; echo \"NOT-RUN cancelled-while-queued utc=\$(date -u +%FT%TZ) reason=$R\" >> \$L; echo \"TERMed \$1\"; tail -n 3 \$L | cut -c1-150"
