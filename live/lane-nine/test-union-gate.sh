#!/bin/bash
# test-union-gate.sh: union-status.sh + union-post-poll.sh against a fake row poller. Exit 0 = PASS.
set -u; D=$(cd "$(dirname "$0")" && pwd); T=$(mktemp -d); trap 'rm -rf "$T"' EXIT; bad=0
cat > $T/poll.sh <<'P'
#!/bin/bash
case "$1" in run*) echo "REMOTE-RUN START";; cwtmiss*) printf '== rc=0 T:union-chat\nDETACHED-END rc=0\n';; cwtred*) printf '== rc=0 T:union-chat\n== rc=2 T:check-consumer-workspaces-test\nDETACHED-END rc=2\n';; cwtok*) printf '== rc=0 T:union-chat\n== rc=0 T:check-consumer-workspaces-test\nDETACHED-END rc=0\n';; cgfull*) printf '== rc=0 T:union-chat\n== rc=0 T:union-frontend\n== rc=0 T:check-integration-targets-compile\n== rc=0 T:check-consumer-workspaces-compile\nDETACHED-END rc=0\n';; green*) printf '== rc=0 T:union-cargo-check\n== rc=0 T:union-chat\nDETACHED-END rc=0\n';;
  red*) printf '== rc=0 T:union-cargo-check\n== rc=1 T:union-chat\nDETACHED-END rc=1\n';; norun*) printf 'DETACHED-END rc=93\n';;
  died*) printf '== rc=0 T:union-cargo-check\nDETACHED-END rc=137\n';; short*) printf '== rc=0 T:union-cargo-check\nDETACHED-END rc=0\n';;
  ws1*) printf '== rc=0 T:union-cargo-check-workspace\n== rc=0 T:union-chat\nDETACHED-END rc=0\n';;
  ws3*) printf '== rc=0 T:union-cargo-check-workspace\n== rc=0 T:union-cargo-check-workspace-allfeat\n== rc=0 T:union-chat\nDETACHED-END rc=0\n';;
  ctlred*) printf '== rc=0 T:union-cargo-check-workspace\n== rc=101 T:union-feat-x[y]\nDETACHED-END rc=101\n';;
  wsred*) printf '== rc=0 T:union-cargo-check-workspace\n== rc=101 T:union-cargo-check-workspace-allfeat\nDETACHED-END rc=101\n';; esac
P
export UNION_DIR=$T/u UNION_POLL=$T/poll.sh UNION_HOLD=$T/HOLD; mkdir -p $T/u
ok() { if eval "$2"; then echo "PASS $1"; else echo "FAIL $1 (got: $3)"; bad=1; fi; }
s=$(bash $D/union-status.sh t0); ok "no status -> NONE (runner launches)" '[ "$s" = NONE ]' "$s"
echo "PENDING run-1 m" > $T/u/t1; s=$(bash $D/union-status.sh t1); ok "row still running -> PENDING (refuse)" '[ "${s%% *}" = PENDING ]' "$s"
echo "PENDING green-1 m" > $T/u/t2; s=$(bash $D/union-status.sh t2); ok "all union steps rc 0 -> PASS (merge allowed)" '[ "${s%% *}" = PASS ] && grep -q ^PASS $T/u/t2' "$s"
echo "PENDING red-1 m" > $T/u/t3; s=$(bash $D/union-status.sh t3); ok "a red union step -> refused (FAIL, or HOLD while its control is not green) and named" 'case "${s%% *}" in FAIL|HOLD) echo "$s" | grep -q union-chat;; *) false;; esac' "$s"
echo "PENDING norun-1 m" > $T/u/t4; s=$(bash $D/union-status.sh t4); ok "ended with no step -> NONE, status cleared (re-launch)" '[ "$s" = NONE ] && [ ! -e $T/u/t4 ]' "$s"
echo "PENDING red-2 m" > $T/u/t5; echo "PENDING green-2 m" > $T/u/t6; printf 'tipR t5 900 a b\ntipG t6 901 a b\n' > $T/u/post-int.txt
o=$(bash $D/union-post-poll.sh); ok "post-merge red tip -> HOLD-INTEGRATION written" '[ -s $T/HOLD ] && grep -q "#900" $T/HOLD' "$o"
ok "post-merge green tip -> retired, no hold for it" '! grep -q "#901" $T/HOLD && [ ! -s $T/u/post-int.txt ]' "$o"
rm -f $T/HOLD; echo "PENDING green-3 m" > $T/u/t7; printf 'tipG2 t7 902 a b\n' > $T/u/post-int.txt; o=$(bash $D/union-post-poll.sh)
ok "an all-green tip writes no hold" '[ ! -e $T/HOLD ]' "$o"
# review HIGH 1: a row that died partway, or ended short of its plan, is never a PASS
echo "PENDING died-1 m crates=[a b] tools=[] chat=1: fe=0:" > $T/u/t8; s=$(bash $D/union-status.sh t8)
ok "row killed after 1 of 2 steps (rc 137) -> NONE, cleared (no PASS)" '[ "${s%% *}" = NONE ] && [ ! -e $T/u/t8 ]' "$s"
echo "PENDING short-1 m crates=[a] tools=[keyservice] chat=1: fe=0:" > $T/u/t9; s=$(bash $D/union-status.sh t9)
ok "end rc 0 but 1 of 3 planned steps -> NONE (no PASS)" '[ "${s%% *}" = NONE ] && [ ! -e $T/u/t9 ]' "$s"
echo "PENDING green-4 m crates=[] tools=[] chat=1:x fe=1:" > $T/u/t10; s=$(bash $D/union-status.sh t10)
ok "all 2 planned steps rc 0, end rc 0 -> PASS" '[ "${s%% *}" = PASS ]' "$s"
# XO 23:4xZ: the two compile gates are planned steps (cg=2): a row that ran only the other 2 steps is not a PASS; all 4 is
echo "PENDING green-5 m crates=[] tools=[] chat=1:x fe=1: cg=2" > $T/u/t10b; s=$(bash $D/union-status.sh t10b)
ok "cg=2 planned but the two compile gates never printed -> NONE (no PASS)" '[ "${s%% *}" = NONE ] && [ ! -e $T/u/t10b ]' "$s"
echo "PENDING cgfull-1 m crates=[] tools=[] chat=1:x fe=1: cg=2" > $T/u/t10c; s=$(bash $D/union-status.sh t10c)
ok "cg=2 and all 4 steps rc 0 (both compile gates by name) -> PASS" '[ "${s%% *}" = PASS ]' "$s"
# review HIGH 2: the classifier on a fixture repo
R=$T/repo; git init -q $R; cd $R; git config user.email t@t; git config user.name t
mkdir -p backend/crates/x backend/vendor/v backend/migrations packages/p chat/lib keyservice/crates/k docs
printf '[workspace]\n' > backend/Cargo.toml; printf '[package]\nname = "xc"\n' > backend/crates/x/Cargo.toml
printf '[workspace]\n' > keyservice/Cargo.toml; printf '[package]\nname="k"\n' > keyservice/crates/k/Cargo.toml
for f in backend/vendor/v/a.rs backend/migrations/1.sql packages/p/a.dart keyservice/crates/k/a.rs docs/a.md backend/crates/x/a.rs; do echo 0 > $f; done
git add -A; git commit -qm base; B0=$(git rev-parse HEAD)
cls() { echo 1 >> "$1"; git add -A; git commit -qm "$1"; UNION_G=$R UNION_DRY=1 bash $D/union-check.sh HEAD $B0 HEAD 2>&1 | tail -n 1; git reset -q --hard $B0; }
o=$(cls backend/vendor/v/a.rs); ok "backend/vendor change -> whole workspace" 'echo "$o" | grep -q "crates=\[__ALL__\]"' "$o"
o=$(cls backend/migrations/1.sql); ok "backend/migrations change -> whole workspace" 'echo "$o" | grep -q "crates=\[__ALL__\]"' "$o"
o=$(cls packages/p/a.dart); ok "packages/ change -> chat AND frontend analyzed" 'echo "$o" | grep -q "chat=1" && echo "$o" | grep -q "fe=1"' "$o"
o=$(cls keyservice/crates/k/a.rs); ok "keyservice change -> its workspace checked" 'echo "$o" | grep -q "tools=\[keyservice\]"' "$o"
o=$(cls backend/crates/x/a.rs); ok "a crate change checks the whole workspace (reverse deps)" 'echo "$o" | grep -q "crates=\[__ALL__\]"' "$o"
o=$(cls docs/a.md); ok "docs-only -> nothing to compile" 'echo "$o" | grep -q UNION-NOTHING' "$o"
cd $D
# review HIGH 3: the runner's merge block writes the HOLD when the landed tree is unchecked
blk=$(sed -n '/^HF=\$RR\/HOLD-INTEGRATION/,/AUTOMERGED-TREE-DIFF/p' /var/tmp/example-lane/rr/automerge-l9.sh)
hrun() { ( RR=$T/rr; mkdir -p $RR; rm -f $RR/HOLD-*; P=9; H=hhhhhhhh; BF=bbbb; CT=$4; T=$1; m=$2; o=x; say() { :; }
  NT=$3 MTV=$5; git() { case "$1" in ls-remote) printf '%s\trefs/heads/x\n' "$NT";; rev-parse) echo "$MTV";; *) :;; esac; }
  eval "$blk" ) ; ls $T/rr/ 2>/dev/null | tr '\n' ' '; }
o=$(hrun integration/x "" movd ct ""); ok "merge step stopped after integration moved -> HOLD-INTEGRATION" '[ "$o" = "HOLD-INTEGRATION " ]' "$o"
o=$(hrun integration/x "" bbbb ct ""); ok "merge step stopped, integration unmoved -> no hold" '[ -z "$o" ]' "$o"
o=$(hrun integration/x mmmm bbbb ct othertree); ok "landed tree != checked tree -> HOLD-INTEGRATION" '[ "$o" = "HOLD-INTEGRATION " ]' "$o"
o=$(hrun main mmmm bbbb ct othertree); ok "landed tree != checked tree on main -> HOLD-MAIN" '[ "$o" = "HOLD-MAIN " ]' "$o"
o=$(hrun integration/x mmmm bbbb ct ct); ok "landed tree = checked tree -> no hold" '[ -z "$o" ]' "$o"
# XO 2 Dec: Rust = workspace with default AND --all-features; the all-features step is required and its red refuses
echo "PENDING ws1-1 m crates=[__ALL__] tools=[] chat=1: fe=0:" > $T/u/t11; s=$(bash $D/union-status.sh t11)
ok "workspace default-features only, all-features step missing -> NONE (no PASS)" '[ "${s%% *}" = NONE ]' "$s"
echo "PENDING ws3-1 m crates=[__ALL__] tools=[] chat=1: fe=0:" > $T/u/t12; s=$(bash $D/union-status.sh t12)
ok "workspace default + all-features + chat green -> PASS" '[ "${s%% *}" = PASS ]' "$s"
echo "PENDING wsred-1 m crates=[__ALL__] tools=[] chat=0: fe=0:" > $T/u/t13; s=$(bash $D/union-status.sh t13)
ok "a dependent-crate break (rc 101) -> refused (FAIL/HOLD), never PASS" 'case "${s%% *}" in FAIL|HOLD) echo "$s" | grep -q allfeat;; *) false;; esac' "$s"
q=$(awk '/^X=\(\)/,/^\[ \$\{#X/' /var/tmp/example-lane/rr/queue-X-l9union.sh | grep -v '^\[ \${#X'); X=(); FL=x; U_CRATES=__ALL__; U_GATED='sampleci-inference[inference-engine,test-license-injection]'; U_CHAT=1; U_CHAT_TESTS='test/a_test.dart integration_test/b_test.dart'; U_FE=1; eval "$q" 2>/dev/null
ok "queue: no --all-features anywhere (sample_storage-s3 legacy-sigv2 is a deliberate compile_error)" '! printf "%s\n" "${X[@]}" | grep -q -- --all-features' "${X[*]}"
ok "queue: Rust = default workspace + sample_project-api with CI APIF" 'printf "%s\n" "${X[@]}" | grep -q -- "--tests --workspace$" && printf "%s\n" "${X[@]}" | grep -q -- "-p sample_project-api --features s3,azure,iceberg"' "${X[*]}"
ok "queue: the selected gated set becomes a feature check (E0063 probe set)" 'printf "%s\n" "${X[@]}" | grep -q "^T:union-feat-sampleci-inference\[inference-engine,test-license-injection\]|cargo check --tests --locked -p sampleci-inference --features inference-engine,test-license-injection$"' "${X[*]}"
ok "queue: chat unit tests run; integration_test files are NOT RUN (no desktop toolchain), never run or passed" 'printf "%s\n" "${X[@]}" | grep -q "flutter test test/a_test.dart .*UNION-CHAT-INTEG NOT RUN (no desktop toolchain): integration_test/b_test.dart" && ! printf "%s\n" "${X[@]}" | grep -q "flutter test integration_test"' "${X[*]}"
ok "queue: frontend analyze is the required check (--no-fatal-infos)" 'printf "%s\n" "${X[@]}" | grep -q "flutter analyze --no-fatal-infos"' "${X[*]}"
echo "PENDING ws3-2 m crates=[__ALL__] gated=[a[x];b[y]] tools=[] chat=1: fe=0:" > $T/u/t14; s=$(bash $D/union-status.sh t14)
ok "plan with 2 gated sets: 3 steps ran of 5 -> NONE (no PASS)" '[ "${s%% *}" = NONE ]' "$s"
# the FULL row tag is recorded (the launcher's tag= field is truncated); a control-pending marker refuses PR launches
cat > $T/stubq.sh <<'Q'
#!/bin/bash
echo "slotdefault: L6_SLOT unset -> picker chose 2c (heavy=1)"; echo "${U_TAG}-${1:0:8}-2c DETACHED-LAUNCH rc=0 tag=${U_TAG}-${1:0:3}"
Q
cd $R; echo 1 >> backend/crates/x/a.rs; git add -A; git commit -qm c; MC=$(git rev-parse HEAD); mkdir -p $T/u2
o=$(UNION_G=$R UNION_DIR=$T/u2 UNION_QUEUE=$T/stubq.sh bash $D/union-check.sh $MC $B0 $MC lab 2>&1 | tail -n 1); TR=$(git rev-parse HEAD^{tree})
ok "union-check records the FULL tag (l9unionlab-<h8>-2c), not the truncated tag= field" 'grep -q "^PENDING l9unionlab-${MC:0:8}-2c " $T/u2/$TR' "$o $(cat $T/u2/$TR 2>/dev/null)"
echo "control" > $T/u2/CONTROL-PENDING; rm -f $T/u2/$TR
o=$(UNION_G=$R UNION_DIR=$T/u2 UNION_QUEUE=$T/stubq.sh bash $D/union-check.sh $MC $B0 $MC lab 2>&1 | tail -n 1)
ok "06:24: no global CONTROL-PENDING flag any more (a union launches; branch recorded)" 'grep -q "^PENDING .* branch=" $T/u2/$TR' "$o $(cat $T/u2/$TR 2>/dev/null)"
# XO 09:3x: a queue that prints NOTHING (the #85120 E2BIG: the launcher traceback is filtered out) -> the UNION-ERROR quotes
# the row's own launch output instead of an empty reason
printf '#!/bin/bash\nexit 0\n' > $T/silentq.sh; mkdir -p $T/lo; echo 1 >> backend/crates/x/b.rs 2>/dev/null || { mkdir -p backend/crates/x; echo 1 > backend/crates/x/b.rs; }; git add -A; git commit -qm e2big; ME=$(git rev-parse HEAD)
printf 'Traceback (most recent call last):\n                        ^^^^^^^^^^\nOSError: [Errno 7] Argument list too long: %sssh%s\n' "'" "'" > $T/lo/l9unionlab2-${ME:0:8}-p.launch.out
o=$(UNION_G=$R UNION_DIR=$T/u2 UNION_QUEUE=$T/silentq.sh UNION_LAUNCH_DIR=$T/lo bash ${UC:-$D/union-check.sh} $ME $B0 $ME labnode_b 2>&1 | tail -n 1)
ok "an empty queue output -> UNION-ERROR names the launcher cause (Argument list too long), never an empty reason" 'grep -q "UNION-ERROR launch: .*Argument list too long" <<< "$o"' "$o"
git reset -q --hard $B0; cd $D
# XO/Captain 06:24: per-branch, per-step controls. Proven step red = FAIL; unproven step red = HOLD (never PASS).
printf 'integration\tT:union-feat-x[y]\tGREEN\tctl-1\tt\n' > $T/u/controls.tsv
echo "PENDING ctlred-1 m branch=integration crates=[__ALL__] gated=[x[y]] tools=[] chat=0: fe=0:" > $T/u/t20; s=$(bash $D/union-status.sh t20)
ok "red step whose control is GREEN on the branch -> FAIL (the change)" '[ "${s%% *}" = FAIL ]' "$s"
echo "PENDING ctlred-2 m branch=main crates=[__ALL__] gated=[x[y]] tools=[] chat=0: fe=0:" > $T/u/t21; s=$(bash $D/union-status.sh t21)
ok "same red, control NOT green on that branch -> HOLD (held, never passed)" '[ "${s%% *}" = HOLD ] && echo "$s" | grep -q "x\[y\](NONE)"' "$s"
printf 'integration\tT:union-feat-x[y]\tRED\tctl-2\tt\n' >> $T/u/controls.tsv
UNION_DIR=$T/u bash $D/union-ctl.sh state integration 'T:union-feat-x[y]' > $T/st1
ok "ledger: the latest row for a branch+step wins" '[ "$(cat $T/st1)" = RED ]' "$(cat $T/st1)"
cat > $T/poll2.sh <<'P'
#!/bin/bash
printf '== rc=101 T:union-feat-z[w]\nDETACHED-END rc=101\n'
P
printf 'main\tT:union-feat-z[w]\tGREEN\tctl-0\tt\n' >> $T/u/controls.tsv
UNION_DIR=$T/u UNION_POLL=$T/poll2.sh bash $D/union-ctl.sh record main ctl-9 > /dev/null
ok "a step GREEN on a bare tip that goes RED on a later one comes back OUT (until explained)" '[ "$(UNION_DIR=$T/u bash $D/union-ctl.sh state main "T:union-feat-z[w]")" = OUT ]' "x"
# XO 11:28 local (route B): check-consumer-workspaces-test is a planned step (cwt=1): missing refuses, rc 2 refuses, rc 0 passes
echo "PENDING cwtmiss-1 m crates=[] tools=[] chat=1:x fe=0: cwt=1" > $T/u/c1; s=$(bash $D/union-status.sh c1)
ok "CWT: planned but missing -> NONE (never PASS)" '[ "${s%% *}" = NONE ]' "$s"
echo "PENDING cwtred-1 m crates=[] tools=[] chat=1:x fe=0: cwt=1" > $T/u/c2; s=$(bash $D/union-status.sh c2)
ok "CWT: rc 2 (could not look / CANNOT-TELL) -> refused (FAIL or HOLD), named" 'case "${s%% *}" in FAIL|HOLD) echo "$s" | grep -q check-consumer-workspaces-test;; *) false;; esac' "$s"
echo "PENDING cwtok-1 m crates=[] tools=[] chat=1:x fe=0: cwt=1" > $T/u/c3; s=$(bash $D/union-status.sh c3)
ok "CWT: rc 0 with the step present -> PASS" '[ "${s%% *}" = PASS ]' "$s"
# activation: main-target union where Rust moved gets cwt=1 only once #85195 is MERGED (then CWT-ON-main is written); never integration
cd $R; echo 1 >> backend/crates/x/c.rs 2>/dev/null || { mkdir -p backend/crates/x; echo 1 > backend/crates/x/c.rs; }; git add -A; git commit -qm cwt; MW=$(git rev-parse HEAD); TW=$(git rev-parse HEAD^{tree}); mkdir -p $T/u3
cw() { rm -f $T/u3/$TW; UNION_G=$R UNION_DIR=$T/u3 UNION_QUEUE=$T/stubq.sh UNION_BRANCH=$1 UNION_CWT_STATE=$2 bash $D/union-check.sh $MW $B0 $MW cw >/dev/null 2>&1; grep -oE 'cwt=[01]' $T/u3/$TW; }
ok "CWT: main union while #85195 is OPEN -> cwt=0, no switch file" '[ "$(cw main OPEN)" = cwt=0 ] && [ ! -e $T/u3/CWT-ON-main ]' ""
ok "CWT: main union once #85195 is MERGED -> cwt=1 and CWT-ON-main written" '[ "$(cw main MERGED)" = cwt=1 ] && [ -e $T/u3/CWT-ON-main ]' ""
ok "CWT: an integration union reads its OWN switch (CWT-ON-integration), never main's" 'rm -f $T/u3/CWT-ON-integration; [ "$(cw integration OPEN)" = cwt=0 ] && [ ! -e $T/u3/CWT-ON-integration ]' ""
# XO 3 Dec 05:5xZ: #85195 OR #85212 MERGED with its merge commit an ancestor of the branch tip; per-branch switch; both ways
cw2() { rm -f $T/u3/$TW $T/u3/CWT-ON-$1; UNION_G=$R UNION_DIR=$T/u3 UNION_QUEUE=$T/stubq.sh UNION_BRANCH=$1 UNION_CWT_INFO="$2" UNION_CWT_TIP=$3 bash $D/union-check.sh $MW $B0 $MW cw >/dev/null 2>&1; grep -oE 'cwt=[01]' $T/u3/$TW; }
NA=$(git -C $R commit-tree $(git -C $R rev-parse HEAD^{tree}) -m not-an-ancestor)
ok "CWT2: #85195 OPEN, #85212 MERGED at an ancestor of the main tip -> cwt=1, CWT-ON-main names #85212" '[ "$(cw2 main "15195:OPEN: 15212:MERGED:$B0" $MW)" = cwt=1 ] && grep -q "#85212 merged" $T/u3/CWT-ON-main' ""
ok "CWT2: #85212 MERGED but its commit is NOT an ancestor of the tip -> cwt=0, no switch, logged CWT-NOT-YET" '[ "$(cw2 main "15195:OPEN: 15212:MERGED:$NA" $MW)" = cwt=0 ] && [ ! -e $T/u3/CWT-ON-main ] && grep -q CWT-NOT-YET $T/u3/cwt.log' ""
ok "CWT2: integration after the sync (#85212 commit an ancestor of the integration tip) -> cwt=1, CWT-ON-integration" '[ "$(cw2 integration "15195:OPEN: 15212:MERGED:$B0" $MW)" = cwt=1 ] && [ -e $T/u3/CWT-ON-integration ]' ""
ok "CWT2: integration before the sync (not an ancestor) -> cwt=0, no switch" '[ "$(cw2 integration "15195:OPEN: 15212:MERGED:$NA" $MW)" = cwt=0 ] && [ ! -e $T/u3/CWT-ON-integration ]' ""
ok "CWT2: both OPEN -> cwt=0 on either branch" '[ "$(cw2 main "15195:OPEN: 15212:OPEN:" $MW)" = cwt=0 ] && [ "$(cw2 integration "15195:OPEN: 15212:OPEN:" $MW)" = cwt=0 ]' ""
ok "CWT2: #85195 MERGED at an ancestor still switches it on (old path kept)" '[ "$(cw2 main "15195:MERGED:$B0 15212:OPEN:" $MW)" = cwt=1 ]' ""
# XO GO (review MED 5): a gh read that hangs is cut at the timeout: state UNKNOWN -> cwt=0, logged, no switch file; next union re-reads
rm -f $T/u3/CWT-ON-main $T/u3/$TW; printf '#!/bin/bash\nsleep 30\n' > $T/ghhang; chmod +x $T/ghhang
t0=$(date +%s); UNION_G=$R UNION_DIR=$T/u3 UNION_QUEUE=$T/stubq.sh UNION_BRANCH=main UNION_GH=$T/ghhang UNION_GH_TIMEOUT=2 bash $D/union-check.sh $MW $B0 $MW cw >/dev/null 2>&1; t1=$(date +%s)
ok "CWT: a hanging gh read is cut at its timeout (under 15 s here), cwt=0, logged, no switch file" '[ $((t1 - t0)) -lt 15 ] && grep -q "cwt=0" $T/u3/$TW && grep -q CWT-STATE-UNKNOWN $T/u3/cwt.log && [ ! -e $T/u3/CWT-ON-main ]' "secs=$((t1 - t0))"
[ $bad = 0 ] && echo TEST-UNION-GATE PASS || echo TEST-UNION-GATE FAIL; exit $bad
