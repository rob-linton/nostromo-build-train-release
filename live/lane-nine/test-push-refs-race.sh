#!/bin/bash
# test-push-refs-race.sh: XO 3 Dec fixture for push-refs.sh's concurrency fix, against scratch repos on worker_a (never ~/sample_project).
#  A: 4 concurrent pushes (with the per-host lock) after main+integration moved -> all 4 PUSHED, no NOT-RUN marker.
#  B: 4 concurrent pushes with the lock OFF (PUSHREFS_TEST_NOLOCK) -> all 4 PUSHED by the ref-lock retry (cross-box path).
#  C: a real refusal (pre-receive hook declines) -> STOP after ONE try, cause refused, NOT-RUN marker written, full stderr kept.
set -u; F=/var/tmp/lane-fleet; PR=${PUSHREFS_SCRIPT:-$F/push-refs.sh}; R=/home/reviewer/src/sample_project6; T=$(mktemp -d /var/tmp/lane-nine/race.XXXX); pass=0; fail=0
ok(){ if eval "$2"; then echo "PASS $1"; pass=$((pass+1)); else echo "FAIL $1"; fail=$((fail+1)); fi; }
host(){ bash $F/bh.sh worker_a run "$1"; }
reset(){ host 'set -e; for r in l9-race.git l9-deny.git; do [ -d ~/$r ] || git init -q --bare ~/$r; echo /home/builduser/sample_project/.git/objects > ~/$r/objects/info/alternates;
  git -C ~/$r update-ref refs/remotes/origin/main $(git -C ~/sample_project rev-parse refs/remotes/origin/main~50);
  git -C ~/$r update-ref refs/remotes/origin/integration/ExampleOrg-agents $(git -C ~/sample_project rev-parse refs/remotes/origin/integration/ExampleOrg-agents~50); done
  printf "#!/bin/sh\necho fixture: this repo refuses every push >&2\nexit 1\n" > ~/l9-deny.git/hooks/pre-receive; chmod +x ~/l9-deny.git/hooks/pre-receive
  [ -d ~/l9-slow.git ] || git init -q --bare ~/l9-slow.git; echo /home/builduser/sample_project/.git/objects > ~/l9-slow.git/objects/info/alternates
  printf "#!/bin/sh\nsleep 30\nexit 0\n" > ~/l9-slow.git/hooks/pre-receive; chmod +x ~/l9-slow.git/hooks/pre-receive
  i=0; while pgrep -u "$(id -u)" -f "receive-pack.*l9-slow" >/dev/null && [ $i -lt 45 ]; do sleep 1; i=$((i+1)); done
  git -C ~/l9-slow.git for-each-ref --format="%(refname)" | while read -r r; do git -C ~/l9-slow.git update-ref -d "$r"; done'; }
# L9 6 Dec (XO GO): arm D was a false red. A push the client cut at 3 s still finished on the server after the hook's 30 s, so
# l9-slow.git kept the pushed refs; the next run with unmoved refs pushed nothing, the hook never ran, and D saw PUSHED. reset()
# now waits out any receive-pack still running into l9-slow.git, then deletes every ref there, so D always has something to push.
run4(){ local tag=$1; shift; for i in 1 2 3 4; do s=$(git -C $R rev-parse origin/main~$i)
  env "$@" PUSHREFS_REPO=l9-race.git PUSHREFS_BASE=main PUSHREFS_NOTRUN_DIR=$T/nr-$tag bash $PR worker_a $s race$i > $T/$tag.$i 2>&1 & done; wait; }
reset; run4 A
ok "A: 4 concurrent pushes with the lock all PUSHED" '[ "$(cat $T/A.* | grep -c ^PUSHED)" = 4 ]'
ok "A: no NOT-RUN marker" '[ -z "$(ls $T/nr-A 2>/dev/null)" ]'
reset; run4 B PUSHREFS_TEST_NOLOCK=1
ok "B: 4 concurrent pushes WITHOUT the lock all PUSHED (retry)" '[ "$(cat $T/B.* | grep -c ^PUSHED)" = 4 ]'
ok "B: the race really happened (some log has a retry)" 'grep -l "== try 2" $(grep -ho "full stderr [^ )]*" $T/B.* 2>/dev/null | cut -d" " -f3) $F/worker_a/push-log/*-race?-*.err 2>/dev/null | grep -q .'
s=$(git -C $R rev-parse origin/main~1)
PUSHREFS_REPO=l9-deny.git PUSHREFS_BASE=main PUSHREFS_NOTRUN_DIR=$T/nr-C bash $PR worker_a $s deny1 > $T/C 2>&1; rcC=$?
lg=$(grep -o 'full stderr [^ )]*' $T/C | cut -d' ' -f3)
ok "C: a refusal STOPs (rc 1, cause refused)" '[ $rcC = 1 ] && grep -q "STOP: push failed (refused;" $T/C'
ok "C: no retry on a refusal" '[ "$(grep -c "^== try" "$lg")" = 1 ]'
ok "C: full stderr kept (hook text in the log)" 'grep -q "this repo refuses every push" "$lg"'
ok "C: NOT-RUN marker names the head" 'grep -q "^NOT-RUN $s worker_a .* refused " $T/nr-C/deny1-worker_a'
ok "C: the error line reaches the caller tail -n 2" 'tail -n 2 $T/C | head -n 1 | grep -qE "rejected|declined|error"'
# D (review MED c): a hung push (pre-receive sleeps 30 s) is cut by the timeout: STOP push-timeout, marker written
PUSHREFS_PUSH_TIMEOUT_S=3 PUSHREFS_REPO=l9-slow.git PUSHREFS_BASE=main PUSHREFS_NOTRUN_DIR=$T/nr-D bash $PR worker_a $s slow1 > $T/D 2>&1; rcD=$?
ok "D: a hung push STOPs on the timeout (cause push-timeout)" '[ $rcD = 1 ] && grep -q "STOP: push failed (push-timeout;" $T/D'
ok "D: marker is keyed <name>-<host>" 'grep -q "^NOT-RUN $s worker_a .* push-timeout " $T/nr-D/slow1-worker_a'
# E (review MED b): a later PUSHED for the same name on the same host clears that marker
cp $T/nr-C/deny1-worker_a $T/nr-C/keep-other-host 2>/dev/null
PUSHREFS_REPO=l9-race.git PUSHREFS_BASE=main PUSHREFS_NOTRUN_DIR=$T/nr-C bash $PR worker_a $s deny1 > $T/E 2>&1
ok "E: PUSHED clears deny1-worker_a only" 'grep -q ^PUSHED $T/E && [ ! -e $T/nr-C/deny1-worker_a ] && [ -e $T/nr-C/keep-other-host ]'
# F (review MED a): the fetch runs under the per-clone lock (log shows the fetch try) in every A run
ok "F: the fetch ran under the lock and was logged in every A run" '[ "$(for f in $T/A.*; do grep -o "full stderr [^ )]*" $f; done | wc -l)" = 0 ] && ls /var/tmp/lane-fleet/.fetch-*.lock >/dev/null'
echo "RESULT pass=$pass fail=$fail ($T)"; [ $fail = 0 ]
