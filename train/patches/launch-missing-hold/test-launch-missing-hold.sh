#!/bin/bash
# test-launch-missing-hold.sh [launch-missing.sh]: fixture for the hold handling (patched copy beside this file by default).
# Same scaffold as lane 9's test-launch-missing-author.sh: stub signer log, stub gh, stub queue-X-gated.sh, scratch repo.
set -u; LM=${1:-$(cd "$(dirname "$0")" && pwd)/launch-missing.sh}; T=$(mktemp -d); trap 'rm -rf "$T"' EXIT; bad=0
ok() { if eval "$2"; then echo "PASS $1"; else echo "FAIL $1 (out: $(tr '\n' '|' <<< "$out"))"; bad=1; fi; }
R=$T/repo; mkdir -p $R $T/rr $T/bin; git -C $R init -q; git -C $R config user.email t@t; git -C $R config user.name t
echo a > $R/a; git -C $R add a; git -C $R commit -qm base; B=$(git -C $R rev-parse HEAD); git -C $R update-ref refs/remotes/origin/main $B
echo b >> $R/a; git -C $R commit -qam head; H=$(git -C $R rev-parse HEAD); h8=${H:0:8}
printf '#!/bin/bash\necho "OPEN false main %s demo-maintainer"\n' "$H" > $T/bin/gh; chmod +x $T/bin/gh
# the stub row launcher. STUB_MODE=held: what slotdefault prints when the picker holds past the wait. held-first: only its
# first call is held. It records the hold wait it was given, and leaves a launch record when it launches.
cat > $T/rr/queue-X-gated.sh <<'STUB'
#!/bin/bash
echo "$L6_TAGSFX wait=${SLOTPICK_HOLD_WAIT_S:-unset} sleep=${SLOTPICK_HOLD_SLEEP_S:-unset}" >> "$LM_TRACE"
if [ "${STUB_MODE:-ok}" = held-first ] && [ ! -e "$(dirname "$0")/.first" ]; then : > "$(dirname "$0")/.first"; STUB_MODE=held; fi
if [ "${STUB_MODE:-ok}" = held ]; then echo "HELD-NOT-LAUNCHED queue-X-gated.sh : every host stayed over rr/LOAD-HOLD for 60 s; nothing queued; relaunch it" >&2; exit 4; fi
echo "DETACHED-LAUNCH rc=0 tag=gated$L6_TAGSFX-${1:0:8}-x"
: > "$(dirname "$0")/gated$L6_TAGSFX-${1:0:8}-x.launch.out"
STUB
log() { { echo "== 6 Dec round 9 ready"; for p in "$@"; do echo "#$p $h8 base=main REFUSE"; for l in a b c; do echo "   G: gated row T:label-$l has no rc-0 step at this head (missing)"; done; done; } > $T/log; }
run() { : > $T/trace; rm -f $T/rr/.first; out=$(PATH=$T/bin:$PATH LM_LOG=$T/log LM_RR=$T/rr LM_G=$R LM_TRACE=$T/trace "$@" bash "$LM" ${CAP:-} 2>&1); }
fresh() { rm -f $T/rr/*.launch.out; }
log 101; run env STUB_MODE=ok
ok 'free picker: all three missing labels launch, as before' '[ "$(wc -l < $T/trace)" = 3 ] && [ "$(grep -c "^LAUNCH #101" <<< "$out")" = 3 ]'
ok 'the launcher is given a short hold wait (45 s, re-pick after 15 s: two tries), not the 4 h default' 'grep -q "wait=45 sleep=15" $T/trace'
fresh; log 101; run env STUB_MODE=held
ok 'picker holding: EVERY label is still tried (3 attempts); each prints one HELD line, none a LAUNCH line' '[ "$(wc -l < $T/trace)" = 3 ] && [ "$(grep -c "^HELD #101" <<< "$out")" = 3 ] && ! grep -q "^LAUNCH" <<< "$out"'
fresh; log 101; run env STUB_MODE=held-first
ok 'one label held, the next two free: the loop goes on and launches the two (a held label never blocks a later one)' '[ "$(grep -c "^HELD #101" <<< "$out")" = 1 ] && [ "$(grep -c "^LAUNCH #101" <<< "$out")" = 2 ]'
fresh; log 101; CAP=2 run env STUB_MODE=held
ok 'held labels count toward the cap (cap 2: two attempts, then CAP)' '[ "$(wc -l < $T/trace)" = 2 ] && grep -q "^CAP 2 reached" <<< "$out"'
fresh; log 101; run env STUB_MODE=held LM_HOLD_WAIT_S=5 LM_HOLD_SLEEP_S=3
ok 'LM_HOLD_WAIT_S and LM_HOLD_SLEEP_S override the wait' 'grep -q "wait=5 sleep=3" $T/trace'
fresh; log 101; run env STUB_MODE=held; run env STUB_MODE=ok
ok 'a held label has no launch record, so the next round launches it and the others' '[ "$(grep -c "^LAUNCH #101" <<< "$out")" = 3 ]'
run env STUB_MODE=ok
ok 'a launched label has a launch record, so a later round does not launch it again' '[ ! -s $T/trace ]'
[ $bad = 0 ] && echo "TEST-LAUNCH-MISSING-HOLD PASS" || echo "TEST-LAUNCH-MISSING-HOLD FAIL"; exit $bad
