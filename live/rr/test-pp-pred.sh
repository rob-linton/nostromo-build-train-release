#!/bin/bash
# test-pp-pred.sh: a started pre-proof survives a tip move (no stop, no launch), the next tip launches once it ends, a
# queued one is cancelled, and pp-loop2.sh never calls ec2-stop-started.sh and holds before writing pp-loop.state.
set -u; D=$(mktemp -d); trap 'rm -rf "$D"' EXIT; H=$(cd "$(dirname "$0")" && pwd); f=0; ok(){ echo "  ok   $1"; }; bad(){ echo "  FAIL $1"; f=$((f+1)); }
printf '#!/bin/bash\n[ -e "%s/state-$1" ] || exit 1\ncat "%s/state-$1"\n' "$D" "$D" > "$D/poll"; printf '#!/bin/bash\necho "$1" >> "%s/cancel-calls"; [ "$(cat %s/state-$1)" = queued ]\n' "$D" "$D" > "$D/cancel"; chmod +x "$D/poll" "$D/cancel"
printf '#!/bin/bash\ncat "%s/alive-$1" 2>/dev/null\n' "$D" > "$D/alive"; chmod +x "$D/alive"
run(){ PP_POLL="$D/poll" PP_CANCEL="$D/cancel" PP_ALIVE="$D/alive" bash "$H/${PP_PRED:-pp-pred.sh}" "$D/last"; }
# 1 started proof, tip moved: exit 3, kept in the file, not cancelled
echo cut33pp-aaaa-x > "$D/last"; echo "REMOTE-RUN START host=h" > "$D/state-cut33pp-aaaa-x"; : > "$D/cancel-calls"
o=$(run); r=$?; [ $r = 3 ] && grep -qx cut33pp-aaaa-x "$D/last" && echo "$o" | grep -q 'PRED-RUNNING cut33pp-aaaa-x' && ok "a started proof holds the launch (exit 3) and stays recorded" || bad "started: rc=$r out=$o"
# 2 the same proof ended: exit 0, file emptied -> the next tip launches
echo "DETACHED-END rc=0" > "$D/state-cut33pp-aaaa-x"
o=$(run); r=$?; [ $r = 0 ] && [ ! -s "$D/last" ] && ok "after it ends the next round is clear to launch (exit 0, file emptied)" || bad "ended: rc=$r out=$o"
# 3 queued predecessor: cancelled, clear
echo cut33pp-bbbb-y > "$D/last"; echo queued > "$D/state-cut33pp-bbbb-y"; : > "$D/cancel-calls"
o=$(run); r=$?; [ $r = 0 ] && grep -qx cut33pp-bbbb-y "$D/cancel-calls" && ok "a queued predecessor is cancelled and the launch goes ahead" || bad "queued: rc=$r out=$o"
# 4 poll failed (no output) and the cancel refused: treated as running, never stopped
echo cut33pp-cccc-z > "$D/last"; : > "$D/state-cut33pp-cccc-z"
o=$(run); r=$?; [ $r = 3 ] && ok "a predecessor that could not be read holds the launch (fail safe)" || bad "unread: rc=$r"
# 4b a tag with no log on the host (a launch that failed) is dropped, never held for ever
echo cut33pp-dddd-q > "$D/last"; rm -f "$D/state-cut33pp-dddd-q"
o=$(run); r=$?; [ $r = 0 ] && echo "$o" | grep -q 'PRED-NOLOG cut33pp-dddd-q' && ok "a tag with no log is dropped (a failed launch never wedges the branch)" || bad "nolog: rc=$r out=$o"
# 4c dead: no END, log idle 1900 s, no live process -> dropped; idle but a live process -> held; live probe empty -> held
echo cut33pp-eeee-r > "$D/last"; echo "REMOTE-RUN START" > "$D/state-cut33pp-eeee-r"; echo "AGE 1900 LIVE 0" > "$D/alive-cut33pp-eeee-r"
o=$(run); r=$?; [ $r = 0 ] && echo "$o" | grep -q 'PRED-DEAD cut33pp-eeee-r' && ok "a dead predecessor (idle 30+ min AND no live process) is dropped" || bad "dead: rc=$r out=$o"
echo cut33pp-eeee-r > "$D/last"; echo "AGE 1900 LIVE 1" > "$D/alive-cut33pp-eeee-r"
o=$(run); r=$?; [ $r = 3 ] && ok "an idle log with a live process is still running (held)" || bad "idle-live: rc=$r"
echo "AGE 600 LIVE 0" > "$D/alive-cut33pp-eeee-r"
o=$(run); r=$?; [ $r = 3 ] && ok "no live process but idle under 30 min is held" || bad "young-dead: rc=$r"
rm -f "$D/alive-cut33pp-eeee-r"
o=$(run); r=$?; [ $r = 3 ] && ok "an alive probe that gave nothing holds (never dead on a missing reading)" || bad "noprobe: rc=$r"
# 5 the loop: no stop call, pp-pred before the scratch build, hold skips the state write
L2="$H/${PP_LOOP:-pp-loop2.sh}"
! grep -v '^#' "$L2" | grep -q 'ec2-stop-started' && ok "pp-loop2 never calls ec2-stop-started.sh" || bad "pp-loop2 still calls ec2-stop-started.sh"
grep -q 'pp-pred.sh' "$L2" && awk '/pp-pred.sh/ && !p {p=NR} /worktree add/ && !w {w=NR} END{exit !(p && w && p<w)}' "$L2" && ok "pp-loop2 settles predecessors before it builds the scratch commit" || bad "pp-pred not before the scratch build"
grep -E 'pp-pred.sh' "$L2" | grep -q 'continue' && ok "a held launch continues before the state line (the tip retries next round)" || bad "a hold does not skip the state write"
grep -q 'grep -q "DETACHED-LAUNCH rc=0" || { echo "$(date -u +%H:%MZ) LAUNCH-FAIL' "$L2" && ok "the loop records a proof tag only after DETACHED-LAUNCH rc=0" || bad "a failed launch is still recorded"
# 4d chat path: a queued backend intpp tag is never cancelled there (PP_CANCEL_ONLY) and holds; a queued chat tag is cancelled
printf 'intpp-ffff-a\nintppchat-gggg-b\n' > "$D/last"; echo queued > "$D/state-intpp-ffff-a"; echo queued > "$D/state-intppchat-gggg-b"; echo "AGE 30 LIVE 1" > "$D/alive-intpp-ffff-a"; : > "$D/cancel-calls"
o=$(PP_CANCEL_ONLY=intppchat- run); r=$?; [ $r = 3 ] && ! grep -qx intpp-ffff-a "$D/cancel-calls" && grep -qx intppchat-gggg-b "$D/cancel-calls" && ok "the chat path cancels only intppchat-* and a queued backend proof holds it" || bad "cancel-only: rc=$r calls=$(tr '\n' ' ' < "$D/cancel-calls") out=$o"
grep 'HOLD-RUNNING int-chat' "$L2" | grep -q '\-z "\$X"' && ok "the int-chat settle runs only when no backend proof launched this round (-z X guard pinned)" || bad "the -z X guard is not on the int-chat pp-pred line"
grep 'HOLD-RUNNING int-chat' "$L2" | grep -q 'continue' && ok "a held int-chat launch continues before the state line" || bad "int-chat hold does not continue"
grep -q 'pp-loop.doclinks-$kind' "$L2" && ok "a tip's doc-link launch happens once (no relaunch while a chat launch is held)" || bad "doc links relaunch each held round"
grep -q 'pp-pred.sh $RR/pp-loop.last-$kind.*int-chat' "$L2" && ok "an int-chat launch with no backend launch this round settles predecessors through pp-pred first" || bad "int-chat does not go through pp-pred"
[ $f = 0 ] && { echo "test-pp-pred: PASS (18 cases)"; exit 0; } || { echo "test-pp-pred: FAIL ($f)"; exit 1; }
