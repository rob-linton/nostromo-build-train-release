#!/bin/bash
# test-cancel-race.sh <ec2-cancel-queued.sh>: runs the script's remote body LOCALLY through a fake ssh (HOME = a temp dir).
# Case A (plain queued): waiter dies on TERM -> exit 0, log gets NOT-RUN.
# Case B (race): waiter writes REMOTE-RUN START when TERMed and keeps running -> must exit 1, no NOT-RUN line.
# Case C (slow-to-die): alive 5 s after TERM, then exits, no START -> rc 0 + 1 stamp.
# Case D (TERM-ignoring, never starts): KILLed at 30 s -> rc 0 + 1 stamp.
S=$1; T=$(mktemp -d); trap 'pkill -f "$T/w" 2>/dev/null; rm -rf "$T"' EXIT
mkdir -p $T/bin $T/home/demo/detached
printf '#!/bin/bash\nexec env HOME=%s/home bash -c "${@: -1}"\n' "$T" > $T/bin/ssh
printf '#!/bin/bash\necho ssh-0720c8b AAAAfake test\n' > $T/bin/ssh-add; chmod +x $T/bin/*
pass=0; fail=0
run() { # $1 tag, $2 waiter mode
  local tag=$1 L=$T/home/demo/detached/$1.log; : > $L
  case $2 in
    plain)  printf 'trap "exit 0" TERM; while :; do sleep 0.2; done\n' > $T/w-$tag;;
    race)   printf 'trap "echo REMOTE-RUN START host=x >> %s" TERM; while :; do sleep 0.2; done\n' "$L" > $T/w-$tag;;
    slow)   printf 'trap "sleep 5; exit 0" TERM; while :; do sleep 0.2; done\n' > $T/w-$tag;;
    ignore) printf 'trap "" TERM; while :; do sleep 0.2; done\n' > $T/w-$tag;;
  esac
  ( exec -a build-vm-queue-fake bash $T/w-$tag ) >> $L 2>&1 &
  sleep 0.5; out=$(PATH=$T/bin:$PATH KH=/dev/null bash $S $tag 2>&1); rc=$?
  nr=$(grep -c '^NOT-RUN' $L); echo "$tag mode=$2 rc=$rc notrun=$nr :: $(echo "$out" | grep -E 'REFUSE|TERMed' | tail -n 1 | cut -c1-110)"
}
run l6tst-deadbeef-2b plain; [ "$rc" = 0 ] && [ "$nr" = 1 ] && pass=$((pass+1)) || { fail=$((fail+1)); echo FAIL plain; }
run l6tst-cafebabe-2c race;  [ "$rc" = 1 ] && [ "$nr" = 0 ] && pass=$((pass+1)) || { fail=$((fail+1)); echo FAIL race; }
run l6tst-edf997fb-2d slow;  [ "$rc" = 0 ] && [ "$nr" = 1 ] && pass=$((pass+1)) || { fail=$((fail+1)); echo FAIL slow-to-die; }
run l6tst-8d850ed2-2e ignore; [ "$rc" = 0 ] && [ "$nr" = 1 ] && pass=$((pass+1)) || { fail=$((fail+1)); echo FAIL term-ignoring; }
echo "RESULT pass=$pass fail=$fail"; [ $fail = 0 ]
