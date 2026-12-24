#!/bin/bash
# ec2-cancel-queued.sh <tag>: TERM the ONE queue waiter whose fd1 is ~/review_lane/detached/<tag>.log, only while the
# log has no "REMOTE-RUN START" (a running job keeps the lock: never kill it this way). Exact pid, ppid!=1, printed first.
set -eu; tag=$1
# L6 12 Dec (optimiser ask 05:5xZ): the started-check ran only BEFORE the TERM, so a waiter that took its lock in between
# (l6nr16242-50297347-w, 05:44:42Z) got a false NOT-RUN stamp and the script said success; slot-mover then kept a twin.
# Now, after the TERM, it polls every 1 s for up to 30 s: REMOTE-RUN START in the log -> REFUSE, exit 1, no stamp (the
# mover's _finish then cancels the COPY); the waiter gone with no START -> stamp NOT-RUN, exit 0; still alive at 30 s ->
# KILL it, re-check START once (none -> stamp, exit 0; START -> REFUSE, exit 1). In plain English: it waits to see whether
# the stopped row really stopped or had already started, and says which.
# L6 2 Dec (XO: a row that never ran is NOT-RUN, never red): after the TERM, stamp the job's own log with a NOT-RUN line
# (reason from L6_CANCEL_REASON, e.g. "moved-to-<newtag>"), so any reader of a DETACHED-END rc=1 with 0 steps sees why.
R=$(printf %s "${L6_CANCEL_REASON:-cancelled}" | tr -cd 'a-zA-Z0-9._:-')
case "${tag##*-}" in 3[a-x]) echo "REFUSE worker_c (i-00000000000000000) is TERMINATED by Captain order 2 Dec 21:36 AEDT: no row is queued, moved, started or read there; no third build machine unless the Captain directs it" >&2; exit 3;; h|i|j|k|p|q|r|s|x|y|z|a|b|c|d|e|f|g|1b|1c|1d|1e) HOST=contact-317ae6@example.invalid; KH=/var/tmp/build-train/ec2/known_hosts-interim;; l|m|n|o|t|u|v|w|2|3|4|5|6|7|8|9|0|1|2b|2c|2d|2e|2f|2g|2h|2i|2j|2k|2l|2m|2n|2o|2p|2q|2r|2s|2t|2u|2v|2w|2x|2y|2z|4a|4b|4c|4d|4e|4f|4g|4h|4i|4j|4k|4l|4m|4n|4o|4p|4q|4r|4s|4t|4u|26a|26b|26c|26d|26e|26f|26g|26h|26i|26j) HOST=contact-90ba78@example.invalid; KH=/var/tmp/build-train/ec2/known_hosts-interim;; *) HOST=contact-5fb022@example.invalid; KH=/var/tmp/build-train/ec2/known_hosts;; esac
l6lo=/var/tmp/example-lane/rr/$tag.launch.out; if [ "$HOST" = contact-90ba78@example.invalid ] && [ -r "$l6lo" ] && grep -qF "requesting contact-90ba78@example.invalid " "$l6lo"; then HOST=contact-90ba78@example.invalid; echo "OLD-BOX $tag (launch.out names 198.51.100.14)" >&2; fi   # L6 16 Dec CUTOVER: a row launched before the switch is still on the old worker_b box
D=$(mktemp -d -p /dev/shm); trap 'find "$D" -type f -exec shred -u {} +; rmdir "$D"' EXIT
{ SSH_AUTH_SOCK=/nonexistent/review/disabled-agent ssh-add -L > $D/k 2>/dev/null && export SSH_AUTH_SOCK=/nonexistent/review/disabled-agent; } || python3 /nonexistent/review/credential-helper-disabled get /example/disabled --out $D/k >/dev/null
timeout 90 ssh -i $D/k -o UserKnownHostsFile=$KH -o StrictHostKeyChecking=yes -o BatchMode=yes -o ConnectTimeout=15 $HOST "set -u; L=\$HOME/review_lane/detached/$tag.log
grep -q 'REMOTE-RUN START' \$L && { echo 'REFUSE: $tag already started'; exit 1; }
p=''; for f in /proc/[0-9]*/fd/1; do [ \"\$(readlink \$f 2>/dev/null)\" = \"\$L\" ] || continue; q=\${f#/proc/}; q=\${q%%/*}; pp=\$(awk '{print \$4}' /proc/\$q/stat); a=\$(tr '\0' ' ' < /proc/\$q/cmdline | cut -c1-90); echo \"cand \$q ppid=\$pp \$a\"; case \"\$a\" in *build-vm-queue*) [ \"\$pp\" != 1 ] && p=\"\$p \$q\";; esac; done
set -- \$p; [ \$# -eq 1 ] || { echo \"REFUSE: \$# queue candidates\"; exit 1; }
kill -TERM \$1; i=0; while [ \$i -lt 30 ]; do grep -q 'REMOTE-RUN START' \$L && { echo \"REFUSE: $tag started during cancel (REMOTE-RUN START after the TERM): no NOT-RUN stamp\"; exit 1; }; kill -0 \$1 2>/dev/null || break; sleep 1; i=\$((i+1)); done; kill -0 \$1 2>/dev/null && { kill -KILL \$1; sleep 1; echo \"KILLed \$1 (alive 30 s after TERM)\"; }; grep -q 'REMOTE-RUN START' \$L && { echo \"REFUSE: $tag started during cancel (REMOTE-RUN START after the TERM): no NOT-RUN stamp\"; exit 1; }; echo \"NOT-RUN cancelled-while-queued utc=\$(date -u +%FT%TZ) reason=$R\" >> \$L; echo \"TERMed \$1\"; tail -n 3 \$L | cut -c1-150"
