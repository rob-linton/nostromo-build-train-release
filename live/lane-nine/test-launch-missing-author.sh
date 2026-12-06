#!/bin/bash
# test-launch-missing-author.sh [launch-missing.sh]: L9 4 Dec (XO, Program C interim). launch-missing.sh against a stub signer log,
# a stub gh (canned author per PR), a stub queue-X-gated.sh (records launches) and a scratch git repo. Both ways: a fleet PR
# (demo-maintainer) still gets its missing gated row; a non-fleet author's PR, or one whose author is unreadable, gets nothing. Exit 0 = PASS.
set -u; LM=${1:-/var/tmp/lane-nine/launch-missing.sh}; T=$(mktemp -d); trap 'rm -rf "$T"' EXIT; bad=0
ok() { if eval "$2"; then echo "PASS $1"; else echo "FAIL $1 (out: $(tr '\n' '|' <<< "$out"))"; bad=1; fi; }
R=$T/repo; mkdir -p $R $T/rr $T/bin; git -C $R init -q; git -C $R config user.email t@t; git -C $R config user.name t
echo a > $R/a; git -C $R add a; git -C $R commit -qm base; B=$(git -C $R rev-parse HEAD); git -C $R update-ref refs/remotes/origin/main $B
echo b >> $R/a; git -C $R commit -qam head; H=$(git -C $R rev-parse HEAD); h8=${H:0:8}
# the stub gh answers the -q query's output shape: "<state> <draft> <base> <head40> <author>"
cat > $T/bin/gh <<EOF
#!/bin/bash
case "\$3" in 101) echo "OPEN false main $H demo-maintainer";; 102) echo "OPEN false main $H guest-contributor-SampleCompany";; 103) echo "OPEN false main $H";;
  104) echo "OPEN false main $H someone-else";; *) exit 1;; esac
EOF
chmod +x $T/bin/gh
cat > $T/rr/queue-X-gated.sh <<'EOF'
#!/bin/bash
echo "$L6_TAGSFX $1" >> "$LM_TRACE"; echo "DETACHED-LAUNCH rc=0 tag=gated$L6_TAGSFX-${1:0:8}-x"
EOF
log() { { echo "== 4 Dec round 9 ready"; for p in "$@"; do echo "#$p $h8 base=main REFUSE"; echo "   G: gated row T:fake-label has no rc-0 step at this head (missing)"; done; } > $T/log; }
run() { : > $T/trace; out=$(PATH=$T/bin:$PATH LM_LOG=$T/log LM_RR=$T/rr LM_G=$R LM_TRACE=$T/trace bash "$LM" 2>&1); }
log 101; run
ok 'FLEET: a demo-maintainer PR still gets its missing gated row (one launch)' '[ "$(wc -l < $T/trace)" = 1 ] && grep -q "^101g" $T/trace && grep -q "LAUNCH #101" <<< "$out"'
log 102; run
ok 'GUEST: guest-contributor-SampleCompany PR launches NOTHING, and says why' '[ ! -s $T/trace ] && grep -q "SKIP #102 author guest-contributor-SampleCompany is not the fleet login" <<< "$out"'
log 103; run
ok 'UNREADABLE author: launches nothing (fail closed)' '[ ! -s $T/trace ] && grep -q "SKIP #103 author unreadable" <<< "$out"'
log 102 101 104; run
ok 'MIXED round: only the fleet PR launches (101), the two others are skipped' '[ "$(wc -l < $T/trace)" = 1 ] && grep -q "^101g" $T/trace && grep -q "SKIP #102" <<< "$out" && grep -q "SKIP #104" <<< "$out"'
[ $bad = 0 ] && echo "TEST-LAUNCH-MISSING-AUTHOR PASS" || echo "TEST-LAUNCH-MISSING-AUTHOR FAIL"; exit $bad
