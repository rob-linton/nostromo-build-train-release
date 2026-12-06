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
# first call is held. STUB_HELD_RE: a label (it arrives in L6_GATED_ONLY as "^T:<label>") matching this ERE is held.
# It records the label and the hold wait it was given, and leaves a launch record when it launches.
cat > $T/rr/queue-X-gated.sh <<'STUB'
#!/bin/bash
echo "$L6_TAGSFX ${L6_GATED_ONLY#^T:} wait=${SLOTPICK_HOLD_WAIT_S:-unset} sleep=${SLOTPICK_HOLD_SLEEP_S:-unset}" >> "$LM_TRACE"
if [ "${STUB_MODE:-ok}" = held-first ] && [ ! -e "$(dirname "$0")/.first" ]; then : > "$(dirname "$0")/.first"; STUB_MODE=held; fi
if [ -n "${STUB_HELD_RE:-}" ] && [[ "${L6_GATED_ONLY#^T:}" =~ $STUB_HELD_RE ]]; then STUB_MODE=held; fi
if [ "${STUB_MODE:-ok}" = held ]; then echo "HELD-NOT-LAUNCHED queue-X-gated.sh : every host stayed over rr/LOAD-HOLD for 60 s; nothing queued; relaunch it" >&2; exit 4; fi
echo "DETACHED-LAUNCH rc=0 tag=gated$L6_TAGSFX-${1:0:8}-x"
: > "$(dirname "$0")/gated$L6_TAGSFX-${1:0:8}-x.launch.out"
STUB
# log <round> <labels...>: one PR (101) whose missing labels are the given names, in a round with that number
log() { local r=$1; shift; { echo "== 2026-12-06T00:00:00Z round $r ready: 101"; echo "#101 $h8 base=main REFUSE"; for l in "$@"; do echo "   G: gated row $l has no rc-0 step at this head (missing)"; done; } > $T/log; }
run() { : > $T/trace; rm -f $T/rr/.first; out=$(PATH=$T/bin:$PATH LM_LOG=$T/log LM_RR=$T/rr LM_G=$R LM_TRACE=$T/trace "$@" bash "$LM" ${CAP:-} 2>&1); }
fresh() { rm -f $T/rr/*.launch.out; }
nl() { grep -c "^LAUNCH #101" <<< "$out"; }; nh() { grep -c "^HELD #101" <<< "$out"; }
log 0 a b c; run env STUB_MODE=ok
ok 'free picker: all three missing labels launch, as before' '[ "$(wc -l < $T/trace)" = 3 ] && [ "$(nl)" = 3 ]'
ok 'the launcher is given a short hold wait (45 s, re-pick after 15 s: two tries), not the 4 h default' 'grep -q "wait=45 sleep=15" $T/trace'
fresh; log 0 a b c; run env STUB_MODE=held
ok 'picker holding: EVERY label is still tried (3 attempts); each prints one HELD line, none a LAUNCH line' '[ "$(wc -l < $T/trace)" = 3 ] && [ "$(nh)" = 3 ] && [ "$(nl)" = 0 ]'
fresh; log 0 a b c; run env STUB_MODE=held-first
ok 'one label held, the next two free: the loop goes on and launches the two (a held label never blocks a later one)' '[ "$(nh)" = 1 ] && [ "$(nl)" = 2 ]'
# XO, 6 Dec: only a real launch costs a cap slot. Both ways.
fresh; log 0 h1 h2 h3 h4 h5 h6 h7 h8 z9; CAP=8 run env STUB_HELD_RE='^h'
ok 'XO case 1: 8 held labels + 1 launchable, cap 8 -> the launchable one launches (holds cost no cap slot)' '[ "$(nh)" = 8 ] && [ "$(nl)" = 1 ] && grep -q "^LAUNCH #101 .* z9:" <<< "$out"'
fresh; log 0 a1 a2 a3 a4 a5 a6 a7 a8 a9; CAP=8 run env STUB_MODE=ok
ok 'XO case 2: 9 launchable, cap 8 -> stops at 8 launches with the CAP line' '[ "$(nl)" = 8 ] && grep -q "^CAP 8 reached" <<< "$out"'
# the tries limit keeps a round short when everything is held; the rotating start reaches the labels behind a held front
fresh; log 0 h01 h02 h03 h04 h05 h06 h07 h08 h09 h10; CAP=2 run env STUB_MODE=held
ok 'tries limit (3 x cap = 6): 10 held labels, cap 2 -> 6 tries, then the TRIES line' '[ "$(wc -l < $T/trace)" = 6 ] && grep -q "^TRIES 6 reached (0 launched)" <<< "$out"'
fresh; log 0 h01 h02 h03 h04 h05 h06 z07 z08; CAP=2 run env STUB_HELD_RE='^h' LM_MAX_TRIES=6
ok 'round 0, six held in front: the two behind are not reached this round (0 launches)' '[ "$(nl)" = 0 ] && [ "$(wc -l < $T/trace)" = 6 ]'
fresh; log 1 h01 h02 h03 h04 h05 h06 z07 z08; CAP=2 run env STUB_HELD_RE='^h' LM_MAX_TRIES=6
ok 'round 1 starts further on (rotated by the round number): the two behind launch' '[ "$(nl)" = 2 ] && grep -q "z07:" <<< "$out" && grep -q "z08:" <<< "$out"'
fresh; log 7 a b c; run env STUB_MODE=ok
ok 'rotation never drops or repeats a label: three labels in round 7 -> each launched once' '[ "$(nl)" = 3 ] && [ "$(sort -u $T/trace | wc -l)" = 3 ]'
fresh; log 0 a b c; run env STUB_MODE=held LM_HOLD_WAIT_S=5 LM_HOLD_SLEEP_S=3
ok 'LM_HOLD_WAIT_S and LM_HOLD_SLEEP_S override the wait' 'grep -q "wait=5 sleep=3" $T/trace'
fresh; log 0 a b c; run env STUB_MODE=held; run env STUB_MODE=ok
ok 'a held label has no launch record, so the next round launches it and the others' '[ "$(nl)" = 3 ]'
run env STUB_MODE=ok
ok 'a launched label has a launch record, so a later round does not launch it again' '[ ! -s $T/trace ]'
[ $bad = 0 ] && echo "TEST-LAUNCH-MISSING-HOLD PASS" || echo "TEST-LAUNCH-MISSING-HOLD FAIL"; exit $bad
