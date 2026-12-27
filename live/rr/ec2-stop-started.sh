#!/bin/bash
# ec2-stop-started.sh <tag> <reason>: stop a STARTED slot row (XO order) by TERMing its own `timeout` process group: the one
# `timeout` whose ancestor chain holds a process with fd1 == ~/review_lane/detached/<tag>.log. Refuses unless exactly one
# matches. Stamps the log "NOT-RUN stopped-superseded reason=<reason>" (the row's verdict is void, never red).
set -u; tag=$1; R=$(printf %s "${2:-superseded}" | tr -cd 'a-zA-Z0-9._:=-')
# L6 2 Dec 18:2xZ (XO ruling 05:17: a STARTED release pre-proof runs to its end): refuse any tag in rr/pp-protect.txt.
grep -qxF "$tag" /var/tmp/example-lane/rr/pp-protect.txt 2>/dev/null && { echo "REFUSE $tag is protected (rr/pp-protect.txt, XO: a started pre-proof runs to its end)" >&2; exit 4; }
case "${tag##*-}" in 3[a-x]) echo "REFUSE worker_c (i-00000000000000000) is TERMINATED by Captain order 2 Dec 21:36 AEDT: no row is queued, moved, started or read there; no third build machine unless the Captain directs it" >&2; exit 3;; h|i|j|k|p|q|r|s|x|y|z|a|b|c|d|e|f|g|1b|1c|1d|1e) H=worker_a;; *) H=worker_b;; esac
# XO 2 Dec H2 (L9): L6_STOP_RACED=1 = the cancel tool stamped 'NOT-RUN cancelled-while-queued' but the job started anyway
# (l9unionc15120-b8a26f94-s: START 21:01:21Z, stamp 21:01:22Z, ran on). Then only DETACHED-END or any OTHER NOT-RUN line refuses;
# the live-process scan below (exactly one timeout owning the log, its own group leader) still proves it is running.
# STOP_SH (fixture only) replaces the ssh hop with a local shell.
RACED=${L6_STOP_RACED:-0}
DRY=${L6_STOP_DRY:-0}      # 1 = say which guard would be stopped, and stop nothing
# L6 3 Dec (XO): TERM the job group, WAIT up to STOP_GRACE (180) s for it to exit so its EXIT traps finish (nextest-lanes drops its lane
# DBs there; a 5 s stamp left 75-81 orphan DBs), then KILL what is left. The STOPPED line says EXITED or KILLED. ssh cap 300 s.
GRACE=${STOP_GRACE:-180}
cat <<EOS | ${STOP_SH:-timeout 300 bash /var/tmp/example-lane/rr/ssh-interim.sh $H}
L=\$HOME/review_lane/detached/$tag.log; [ -f \$L ] || { echo "REFUSE no log"; exit 1; }
grep -q 'REMOTE-RUN START' \$L || { echo "REFUSE not started (use ec2-cancel-queued.sh)"; exit 1; }
if [ "$RACED" = 1 ]; then grep -q '^DETACHED-END' \$L && { echo "REFUSE already ended"; exit 1; }; grep -E '^NOT-RUN' \$L | grep -vq '^NOT-RUN cancelled-while-queued' && { echo "REFUSE already ended (a NOT-RUN other than cancelled-while-queued)"; exit 1; }
else grep -qE '^DETACHED-END|^NOT-RUN' \$L && { echo "REFUSE already ended"; exit 1; }; fi
own=" "; for f in /proc/[0-9]*/fd/1; do [ "\$(readlink \$f 2>/dev/null)" = "\$L" ] && { q=\${f#/proc/}; own="\$own\${q%%/*} "; }; done
# 28 Dec 2026 (optimiser): the row's guard is "gnutimeout" on this machine, "timeout" before; a step may hold a timeout of its own. Taken is the
# OUTERMOST one: on the way up from it to the row's log no other of the two names stands. Not exactly one: nothing is stopped.
m=""; for t in \$(pgrep -x 'timeout|gnutimeout'); do p=\$(awk '{print \$4}' /proc/\$t/stat 2>/dev/null || echo 1); case "\$own" in *" \$t "*) hit=1;; *) hit=0;; esac; up=0
while [ "\$p" -gt 1 ] 2>/dev/null; do case "\$own" in *" \$p "*) hit=1;; esac; case "\$(cat /proc/\$p/comm 2>/dev/null)" in timeout|gnutimeout) up=1;; esac; p=\$(awk '{print \$4}' /proc/\$p/stat 2>/dev/null || echo 1); done
[ \$hit = 1 ] && [ \$up = 0 ] && m="\$m \$t"; done
set -- \$m; [ \$# -eq 1 ] || { echo "REFUSE \$# timeout candidates:\$m"; exit 1; }
g=\$(ps -o pgid= -p \$1 | tr -d ' '); [ "\$g" = "\$1" ] || { echo "REFUSE timeout \$1 is not its own group leader (pgid \$g)"; exit 1; }
echo "STOP $tag timeout=\$1 pgid=\$g: \$(tr '\0' ' ' < /proc/\$1/cmdline | cut -c1-80)"
[ "$DRY" = 1 ] && { echo "DRY nothing stopped, nothing written"; exit 0; }
kill -TERM -- -\$g; w=0; while kill -0 -- -\$g 2>/dev/null && [ \$w -lt $GRACE ]; do sleep 1; w=\$((w+1)); done
if kill -0 -- -\$g 2>/dev/null; then kill -KILL -- -\$g; how="KILLED after \${w}s: cleanup did not finish in the ${GRACE}s grace"; else how="EXITED after \${w}s: cleanup finished"; fi
echo "NOT-RUN stopped-superseded utc=\$(date -u +%FT%TZ) reason=$R stop=\${how%%:*}" >> \$L; echo "STOPPED pgid=\$g \$how"
EOS
