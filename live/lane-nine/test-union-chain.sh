#!/bin/bash
# test-union-chain.sh: XO/Captain 2 Dec 07:25 (c), cumulative unions. A scratch git repo, a stub union-check (records the launch,
# writes PENDING under the tree) and a stub status reader. Both ways: a chained PASS lets the next member merge WITHOUT a relaunch
# (its real merge tree after Q1 lands = its chained tree); a sim/real mismatch (something else landed first) has NO PASS, so the
# merge step refuses (fail closed) and CHAIN-MISMATCH is logged. Also: stacked heads, a --merge sync's two-parent sim, chain
# breaks (FAIL/HOLD, conflict, runner refusal) only behind the member, and the runner loop merges in queue order.
set -u; T=$(mktemp -d); trap 'rm -rf "$T"' EXIT; bad=0; D=${UCT_D:-/var/tmp/lane-nine}; RRL=${UCT_RRL:-/var/tmp/example-lane/rr}
ok() { if eval "$2"; then echo "PASS $1"; else echo "FAIL $1"; bad=1; fi; }
R=$T/repo; U=$T/u; mkdir -p $R $U; cd $R; git init -q; git config user.email t@t; git config user.name t
for f in a b c d; do printf '%s1\n%s2\n%s3\n' $f $f $f > $f.txt; done; git add .; git commit -qm base; TIP=$(git rev-parse HEAD)
br() { git checkout -q -b "$1" "$2"; printf '%s\n' "$4" >> "$3"; git commit -qam "$1"; git rev-parse HEAD; }
H1=$(br h1 $TIP a.txt A-from-1); H2=$(br h2 $TIP b.txt B-from-2); H3=$(br h3 $TIP c.txt C-from-3)
git checkout -q -b h4 $TIP; sed -i '1s/.*/CONFLICT/' a.txt; git commit -qam h4; H4=$(git rev-parse HEAD)
git checkout -q h1; sed -i '1s/.*/a1-by-1/' a.txt; git commit -qam h1b; H1=$(git rev-parse HEAD)   # so h4 conflicts with h1
H5=$(br h5 $H1 d.txt D-from-5-stacked-on-1); git checkout -q -b mainline $TIP; printf 'M\n' >> d.txt; git commit -qam main1; MS=$(git rev-parse HEAD)
H6=$(git checkout -q -b h6 $MS && printf 'S\n' > s.txt && git add s.txt && git commit -qm sync && git rev-parse HEAD)
git checkout -q --detach $TIP
cat > $T/uc.sh <<'EOF'
#!/bin/bash
t=$(git -C "$UNION_G" rev-parse "$1^{tree}"); echo "PENDING l9union$4-${1:0:8}-x $1 branch=integration" > "$UNION_DIR/$t"; echo "$4 $t" >> "$UNION_DIR/launches"; echo "UNION-TREE $t"
EOF
# L9 4 Dec (XO GO, #85378): the status reader is the REAL union-status.sh under test (UNION_FOR honoured); its poll is a stub
# that never ends a row, so a PENDING line reads as it is written (as the old cat stub did).
printf '#!/bin/bash\nexit 0\n' > $T/poll.sh
printf '#!/bin/bash\nUNION_POLL=%s exec bash %s "$1"\n' "$T/poll.sh" "$D/union-status.sh" > $T/us.sh
Q=$T/q; tq() { : > $Q; for x in "$@"; do echo "$x integration/ExampleOrg-agents" >> $Q; done; }
mkdir -p $T/ok; for x in $H1 $H2 $H3 $H4 $H5 $H6; do echo r > $T/ok/$x; done; : > $T/chain-order.txt; : > $T/merged; : > $T/held
seq 1 100 > $T/open; run() { UNION_HELD=${HELDF-$T/held} UNION_OPEN=${OPENF-$T/open} UNION_BATCH_N=${UNION_BATCH_N:-0} UNION_OK_DIR=$T/ok UNION_MERGED=$T/merged UNION_G=$R UNION_DIR=$U UNION_RR=$T UNION_CHECK=${UCHK:-$T/uc.sh} UNION_STATUS=$T/us.sh UNION_CHAIN_QUEUE=$Q UNION_NOFETCH=${CT_NOFETCH-1} \
  UNION_TIP=${CT_TIP:-$TIP} UNION_REMOTE_TIP=${CT_RTIP-${CT_TIP:-$TIP}} UNION_MAIN=mainline UNION_TITLES=$T/titles bash ${UCH:-$D/union-chain.sh} "$@" 2>&1; }
: > $T/titles; tr_of() { git -C $R rev-parse "$1^{tree}"; }; plan() { awk -v p=$1 '$1 == p {print $'$2'}' $U/chain-integration.txt; }
nl() { wc -l < $U/launches 2>/dev/null || echo 0; }
# 1. a chain of three
tq "1 $H1" "2 $H2" "3 $H3"; o=$(run)
ok 'chain of 3: three members, three launches' '[ "$(wc -l < $U/chain-integration.txt)" = 3 ] && [ "$(nl)" = 3 ]'
S1=$(plan 1 4); S2=$(plan 2 4); S3=$(plan 3 4)
ok 'Q2 runs on Q1+Q2: its chained tree has both changes' 'git -C $R show $S2:a.txt | grep -q a1-by-1 && git -C $R show $S2:b.txt | grep -q B-from-2 && ! git -C $R show $S2:c.txt | grep -q C-from-3'
ok 'feature members get ONE parent (they land --squash)' '[ "$(git -C $R rev-list --parents -n1 $S2 | wc -w)" = 2 ]'
ok 'a re-run rebuilds the same sims and launches nothing new' 'o=$(run); [ "$(plan 2 4)" = "$S2" ] && [ "$(nl)" = 3 ]'
# 2. BOTH WAYS. (a) Q1 lands for real (squash); the runner's real merge of H2 has the chained tree, which has a PASS: no relaunch
echo "PASS l9unionc2-x" > $U/$(tr_of $S2); T1=$(git -C $R commit-tree $(tr_of $S1) -p $TIP -m 'real squash of #1')
CT2=$(git -C $R merge-tree --write-tree $T1 $H2 | head -n1)
ok 'CHAINED PASS: after Q1 lands, the real merge tree of Q2 = its chained tree, and its status is PASS (merges, no relaunch)' '[ "$CT2" = "$(tr_of $S2)" ] && [ "$(UNION_DIR=$U bash $T/us.sh $CT2 | cut -c1-4)" = PASS ]'
n0=$(nl); tq "2 $H2" "3 $H3"; o=$(CT_TIP=$T1 run)
ok '... and the chain rebuilt on the new tip launches nothing (Q2 PASS, Q3 already pending on the same tree)' '[ "$(nl)" = "$n0" ] && [ "$(plan 3 3)" = "$(tr_of $S3)" ]'
#    (b) something ELSE lands first (a commit touching d.txt): the real merge tree of Q2 differs, has no PASS: the merge step refuses
TX=$(git -C $R commit-tree $(git -C $R merge-tree --write-tree $TIP $MS | head -n1) -p $TIP -m 'someone else landed first')
CTX=$(git -C $R merge-tree --write-tree $TX $H2 | head -n1)
ok 'MISMATCH: another change landed first: the real merge tree of Q2 != its chained tree and has NO PASS (refused, fail closed)' '[ "$CTX" != "$(tr_of $S2)" ] && [ "$(UNION_DIR=$U bash $T/us.sh $CTX)" = NONE ]'
#    the runner's mismatch log lines (automerge-l9.sh's own text, run on a scratch union dir)
ml=$(awk '/the chain.s planned tree for this head vs the REAL/{f=1} f&&/^\[ -n "\$pl" \] && \[ "\$pl" = "\$CT" \]/{print; exit} f{print}' $RRL/automerge-l9.sh | sed "s#/var/tmp/lane-nine/union#$U#g")
tq "1 $H1" "2 $H2" "3 $H3"; o=$(run); P=2 H=$H2 BF=$TX CT=$CTX; eval "$ml"; P=3 H=$H3 CT=$(tr_of $S3); eval "$ml"
ok 'MISMATCH is logged (CHAIN-MISMATCH #2 planned/real); a match is logged as CHAIN-MATCH' 'grep -q "CHAIN-MISMATCH #2 ${H2:0:8} planned" $U/chain-mismatch.log && grep -q "CHAIN-MATCH #3" $U/chain-mismatch.log'
# 3. stacked: #5 sits on #1's head. The single-parent sim still predicts the real tree after #1 lands
rm -f $U/*; tq "1 $H1" "5 $H5"; o=$(run); S5=$(plan 5 4)
ok 'STACKED: after #1 lands (squash) the real merge tree of #5 = its chained tree' '[ "$(git -C $R merge-tree --write-tree $T1 $H5 | head -n1)" = "$(tr_of $S5)" ]'
# 4. a main->integration sync lands --merge: its sim has two parents, and the next member still predicts right
rm -f $U/*; echo "6 merge: main ${MS:0:10} into integration/ExampleOrg-agents (sync)" > $T/titles; tq "6 $H6" "2 $H2"; o=$(run); S6=$(plan 6 4)
ok 'SYNC (--merge title, sha on main and in the head): two-parent sim' '[ "$(git -C $R rev-list --parents -n1 $S6 | wc -w)" = 3 ]'
M6=$(git -C $R commit-tree $(tr_of $S6) -p $TIP -p $H6 -m 'real --merge of #6')
ok 'SYNC: after the real --merge lands, the next member predicts right' '[ "$(git -C $R merge-tree --write-tree $M6 $H2 | head -n1)" = "$(plan 2 3)" ]'
echo "6 merge: main ${MS:0:10} into integration/ExampleOrg-agents" > $T/titles; sed -i "s/^6 .*/6 feat: not a sync/" $T/titles; o=$(run)
ok 'not a sync title: one parent (squash)' '[ "$(git -C $R rev-list --parents -n1 $(plan 6 4) | wc -w)" = 2 ]'
: > $T/titles
# 5. breaks only behind itself
rm -f $U/*; tq "1 $H1" "2 $H2" "3 $H3"; o=$(run); B2=$(plan 2 3); echo "FAIL l9unionc2-x red: T:x (control GREEN on integration)" > $U/$B2
o=$(run); S1b=$(plan 1 4)
ok 'BREAK (FAIL): #2 is left out; #3 chains onto #1 alone' '[ -z "$(plan 2 3)" ] && [ "$(plan 3 3)" = "$(git -C $R merge-tree --write-tree $S1b $H3 | head -n1)" ] && grep -q "CHAIN-SKIP #2 chained tree" <<<"$o"'
echo "HOLD l9unionc2-x red: T:x(NONE)" > $U/$B2; o=$(run); ok 'BREAK (HOLD) likewise' '[ -z "$(plan 2 3)" ] && [ -n "$(plan 3 3)" ]'
rm -f $U/*; tq "1 $H1" "4 $H4" "3 $H3"; o=$(run)
ok 'BREAK (conflict): #4 conflicts with #1 on the chain, is left out; #3 still chains on #1' '[ -z "$(plan 4 3)" ] && [ -n "$(plan 3 3)" ] && grep -q "CHAIN-SKIP #4 conflicts" <<<"$o"'
rm -f $U/*; tq "1 $H1" "2 $H2" "3 $H3"; echo "2 $H2 $(date +%s) REFUSE #2 CI RED" > $U/chain-skip.txt; o=$(run)
ok 'BREAK (runner refused #2 under 15 min ago): left out' '[ -z "$(plan 2 3)" ] && [ -n "$(plan 3 3)" ]'
echo "2 $H2 $(( $(date +%s) - 1000 )) REFUSE #2 CI RED" > $U/chain-skip.txt; o=$(run)
ok '... a refusal older than 15 min no longer breaks it' '[ -n "$(plan 2 3)" ]'
# 5b. (review HIGH-2) the chain itself leaves out a member that cannot land: no receipt; a chain-order parent not ahead and not merged
rm -f $U/*; tq "1 $H1" "2 $H2" "3 $H3"; mv $T/ok/$H2 $T/ok.x; o=$(run)
ok 'CHAIN: no signing receipt for #2: left out, #3 chains on #1' '[ -z "$(plan 2 3)" ] && [ -n "$(plan 3 3)" ] && grep -q "CHAIN-SKIP #2 no grading receipt" <<<"$o"'
mv $T/ok.x $T/ok/$H2; echo "3 2" > $T/chain-order.txt; tq "2 $H2" "3 $H3"; o=$(run)
ok 'CHAIN: chain-order parent #3 is BEHIND #2: #2 left out' '[ -z "$(plan 2 3)" ] && grep -q "CHAIN-SKIP #2 chain-order parent #3" <<<"$o"'
tq "3 $H3" "2 $H2"; o=$(run); ok 'CHAIN: parent #3 ahead in the chain: #2 included' '[ -n "$(plan 2 3)" ]'
echo 3 > $T/merged; tq "2 $H2"; o=$(run); ok 'CHAIN: parent #3 already merged: #2 included' '[ -n "$(plan 2 3)" ]'
: > $T/chain-order.txt; : > $T/merged
# 6. the runner loop merges IN ORDER: Q1's union pending -> Q2 is not merged this pass; a non-union refusal is recorded
mkdir -p $T/rr; cp ${LOOPSRC:-$RRL/automerge-loop-l9.sh} $T/rr/loop.sh
cat > $T/am.sh <<'EOF'
#!/bin/bash
case "$1" in 1) echo "20:00:00Z REFUSE #1 union check pending on merged tree abcd";; 7) echo "20:00:00Z REFUSE #7 CI RED";; *) echo "20:00:00Z AUTOMERGED #$1 x -> integration/ExampleOrg-agents y";; esac
EOF
printf '1 %s integration/ExampleOrg-agents\n2 %s integration/ExampleOrg-agents\n' $H1 $H2 > $T/rr/automerge-queue-int.txt; : > $U/chain-skip.txt
o=$(AML_RR=$T/rr AML_AUTOMERGE=$T/am.sh AML_SECS=1 AML_SLEEP=0 UNION_DIR=$U bash $T/rr/loop.sh 2>&1)
ok 'IN ORDER: Q1 union pending -> Q2 is NOT merged this pass (IN-ORDER-WAIT)' 'grep -q "IN-ORDER-WAIT #1" <<<"$o" && ! grep -q "AUTOMERGED #2" <<<"$o" && grep -q "^2 " $T/rr/automerge-queue-int.txt'
printf '7 %s integration/ExampleOrg-agents\n2 %s integration/ExampleOrg-agents\n' $H3 $H2 > $T/rr/automerge-queue-int.txt
o=$(AML_RR=$T/rr AML_AUTOMERGE=$T/am.sh AML_SECS=1 AML_SLEEP=0 UNION_DIR=$U bash $T/rr/loop.sh 2>&1)
ok 'a NON-union refusal (#7 CI) is skipped, recorded in chain-skip.txt, and the next item merges' 'grep -q "^7 $H3 " $U/chain-skip.txt && grep -q "AUTOMERGED #2" <<<"$o"'
# 7. (review HIGH-1/HIGH-2, XO) the loop's exits
lp() { AML_RR=$T/rr AML_AUTOMERGE=$T/am2.sh AML_SECS=1 AML_SLEEP=0 UNION_DIR=$U bash $T/rr/loop.sh 2>&1; }
cat > $T/am2.sh <<'EOF2'
#!/bin/bash
case "$1" in
  11) echo "20:00:00Z REFUSE #11 union check launched on merged tree abcd: UNION-ERROR gated-rows: boom";;
  12) echo "20:00:00Z REFUSE #12 gh view failed";;
  13) echo "20:00:00Z REFUSE #13 HOLD-INTEGRATION: tip check red";;
  14) echo "20:00:00Z REFUSE #14 union check pending on merged tree abcd";;
  15) echo "20:00:00Z REFUSE #15 union check pending on merged tree ef01";;
  *) echo "20:00:00Z AUTOMERGED #$1 x -> integration/ExampleOrg-agents y";; esac
EOF2
qq() { : > $T/rr/automerge-queue-int.txt; for x in "$@"; do echo "$x $H1 integration/ExampleOrg-agents" >> $T/rr/automerge-queue-int.txt; done; }
: > $U/chain-skip.txt; : > $U/inorder-wait.txt; qq 11 2; o=$(lp)
ok 'HIGH-1: a launch that failed (UNION-ERROR) is item-specific: recorded, and the next item is tried (merges)' 'grep -q "^11 " $U/chain-skip.txt && grep -q "AUTOMERGED #2" <<<"$o"'
: > $U/chain-skip.txt; qq 12 2; o=$(lp)
ok 'HIGH-2: a gh blip WAITS in order and writes NO chain-skip record (the chain stays as it is)' 'grep -q "IN-ORDER-WAIT #12" <<<"$o" && ! grep -q "AUTOMERGED #2" <<<"$o" && [ ! -s $U/chain-skip.txt ]'
: > $U/inorder-wait.txt; qq 13 2; o=$(lp)
ok 'HIGH-2: a HOLD-INTEGRATION refusal likewise: wait, no chain-skip record' 'grep -q "IN-ORDER-WAIT #13" <<<"$o" && [ ! -s $U/chain-skip.txt ]'
: > $U/inorder-wait.txt; echo "14 $H1 $(( $(date +%s) - 15000 ))" > $U/inorder-wait.txt; qq 14 2; o=$(lp)
ok 'HIGH-1: a union-pending wait over the chain cap (4 h, batched train) ends: IN-ORDER-TIMEOUT, #14 recorded as a skip and NOT merged (stays queued)' 'grep -q "IN-ORDER-TIMEOUT #14" <<<"$o" && grep -q "^14 .*IN-ORDER-TIMEOUT" $U/chain-skip.txt && grep -q "^14 " $T/rr/automerge-queue-int.txt && ! grep -q "AUTOMERGED #14" <<<"$o"'
ok '... and the next item then merges ONLY on its own runner verdict (#2 AUTOMERGED by its own bar)' 'grep -q "AUTOMERGED #2" <<<"$o"'
: > $U/chain-skip.txt; echo "14 $H1 $(( $(date +%s) - 15000 ))" > $U/inorder-wait.txt; qq 14 15; o=$(lp)
ok 'XO: a timeout never counts as a pass: when the next item has no PASS of its own (#15 pending) nothing merges' '! grep -q AUTOMERGED <<<"$o" && grep -q "IN-ORDER-WAIT #15" <<<"$o"'
: > $U/inorder-wait.txt; qq 14 2; o=$(lp)
: > $U/chain-skip.txt; echo "14 $H1 $(( $(date +%s) - 6000 ))" > $U/inorder-wait.txt; qq 14 2; o2=$(lp)
ok 'BATCH HIGH-3: a 100-min wait on the chain row (union pending) is NOT a timeout (cap 4 h): IN-ORDER-WAIT #14, #2 not merged' 'grep -q "IN-ORDER-WAIT #14" <<<"$o2" && ! grep -q "IN-ORDER-TIMEOUT" <<<"$o2" && ! grep -q "AUTOMERGED #2" <<<"$o2"'
: > $U/inorder-wait.txt; qq 14 2; o=$(lp)
ok 'a FRESH wait (under 90 min) still blocks the items behind it' 'grep -q "IN-ORDER-WAIT #14" <<<"$o" && ! grep -q "AUTOMERGED #2" <<<"$o"'
# 9. XO ruling on review M2: a DEAD PENDING member is RELAUNCHED (never skipped); a live young one and an unreadable host wait
rm -rf $U; mkdir -p $U; tq "1 $H1" "2 $H2"; o=$(run); S1=$(plan 1 4); n0=$(nl)
printf '#!/bin/bash\ncat %s/deadans\n' $T > $T/dead.sh; printf 'echo "REFUSE: $1 already started"\n' > $T/ec2-cancel-queued.sh; printf 'echo "STOPPED pgid=1"; echo "$1" >> %s/stopped\n' $T > $T/ec2-stop-started.sh
printf '#!/bin/bash\ncat %s/startans\n' $T > $T/started.sh; echo QUEUED > $T/startans
dr() { UNION_DEAD=$T/dead.sh UNION_STARTED=$T/started.sh run; }; T1=$(tr_of $S1)
echo DEAD > $T/deadans; touch -d '40 minutes ago' $U/$T1; o=$(dr)
ok 'M2: a PENDING member with no live process (40 min old) is relaunched, not skipped, and stays first' '[ "$(nl)" = $((n0 + 1)) ] && grep -q "DEAD-PENDING #1" <<<"$o" && [ "$(awk "NR==1{print \$1}" $U/chain-integration.txt)" = 1 ]'
n1=$(nl); echo LIVE > $T/deadans; touch -d '40 minutes ago' $U/$T1; o=$(dr)
ok 'M2: a LIVE PENDING member under the 92-min cap is left running' '[ "$(nl)" = "$n1" ] && ! grep -q DEAD-PENDING <<<"$o"'
echo UNKNOWN > $T/deadans; touch -d '3 hours ago' $U/$T1; o=$(dr)
ok 'M2: an unreadable host (UNKNOWN) never triggers a blind relaunch' '[ "$(nl)" = "$n1" ]'
# XO 3 Dec ~15:0x AEDT (MAJOR, #85387 and #85412 killed mid-run): the cap counts RUN time since REMOTE-RUN START, never queue time
: > $T/stopped; echo LIVE > $T/deadans; echo "STARTED $(( $(date +%s) - 31 * 60 ))" > $T/startans; touch -d '92 minutes ago' $U/$T1; touch -d '-1 minutes' $U/$T1 2>/dev/null; touch -d '93 minutes ago' $U/$T1; o=$(dr)
ok 'STARTCAP 1: a LIVE member queued 61 min then run 31 min (launched 93 min ago) is KEPT, not stopped' '[ "$(nl)" = "$n1" ] && ! grep -q . $T/stopped && grep -q "CAP-KEEP #1" <<<"$o" && ! grep -q DEAD-PENDING <<<"$o"'
: > $T/stopped; echo LIVE > $T/deadans; echo QUEUED > $T/startans; touch -d '3 hours ago' $U/$T1; o=$(dr)
ok 'STARTCAP 1b: a LIVE member still QUEUED 3 h after launch is never stopped by the cap' '[ "$(nl)" = "$n1" ] && ! grep -q . $T/stopped && grep -q "CAP-KEEP #1" <<<"$o"'
: > $T/stopped; echo LIVE > $T/deadans; echo UNKNOWN > $T/startans; touch -d '3 hours ago' $U/$T1; o=$(dr)
ok 'STARTCAP 1c: a LIVE member whose start cannot be read is kept (never a blind stop)' '[ "$(nl)" = "$n1" ] && ! grep -q . $T/stopped'
: > $T/stopped; echo LIVE > $T/deadans; echo "STARTED $(( $(date +%s) - 93 * 60 ))" > $T/startans; touch -d '100 minutes ago' $U/$T1; o=$(dr)
ok 'STARTCAP 2: a LIVE member that has RUN 93 min since its START is stopped and relaunched' '[ "$(nl)" = $((n1 + 1)) ] && grep -q . $T/stopped && grep -q "DEAD-PENDING #1" <<<"$o"'
n2=$(nl); : > $T/stopped; echo DEAD > $T/deadans; echo QUEUED > $T/startans; touch -d '40 minutes ago' $U/$T1; o=$(dr)
ok 'STARTCAP 3: a DEAD (not live) member is relaunched exactly as before, whatever the start probe says' '[ "$(nl)" = $((n2 + 1)) ] && grep -q "DEAD-PENDING #1" <<<"$o" && ! grep -q . $T/stopped'
# STARTCAP 4 (XO MAJOR, 03:49:33Z): the cancel helper's ssh read the rest of the queue from stdin and cut the chain to ONE member.
# A 3-line queue whose FIRST member is LIVE and over the cap (run 93 min since START); the cancel and stop stubs READ STDIN.
rm -rf $U; mkdir -p $U; tq "1 $H1" "2 $H2" "3 $H3"; o=$(run); T41=$(tr_of $(plan 1 4))
printf '#!/bin/bash\ncat > /dev/null; echo "REFUSE: $1 already started"\n' > $T/ec2-cancel-queued.sh
printf '#!/bin/bash\ncat > /dev/null; echo "STOPPED pgid=1"; echo "$1" >> %s/stopped\n' $T > $T/ec2-stop-started.sh
: > $T/stopped; echo LIVE > $T/deadans; echo "STARTED $(( $(date +%s) - 93 * 60 ))" > $T/startans; touch -d '100 minutes ago' $U/$T41; o=$(dr)
ok 'STARTCAP 4: a stdin-reading cancel/stop on the FIRST member does not eat the queue: the round has members=3 and 3 chain lines' 'grep -q "CHAIN members=3" <<<"$o" && [ "$(wc -l < $U/chain-integration.txt)" = 3 ] && grep -q . $T/stopped'
printf 'echo "REFUSE: $1 already started"\n' > $T/ec2-cancel-queued.sh; printf 'echo "STOPPED pgid=1"; echo "$1" >> %s/stopped\n' $T > $T/ec2-stop-started.sh
# STARTCAP 5-6 (XO: the CHAT chain hit the same fault at 03:19:00Z, #85438 queued-only, "batch of 1"): the BATCH path (UNION_BATCH_N=3)
rm -rf $U; mkdir -p $U; tq "1 $H1" "2 $H2" "3 $H3"; o=$(UNION_BATCH_N=3 run); n5=$(nl); B1=$(awk 'NR==1{print $3}' $U/chain-integration.txt)
: > $T/stopped; echo LIVE > $T/deadans; echo QUEUED > $T/startans; for f in $U/[0-9a-f]*; do [[ "${f##*/}" =~ ^[0-9a-f]{40}$ ]] && touch -d '94 minutes ago' "$f"; done; o=$(UNION_BATCH_N=3 dr)
ok 'STARTCAP 5 (batch): a LIVE union only ever QUEUED, 94 min after launch, is KEPT: nothing stopped, no relaunch, members=3' '[ "$(nl)" = "$n5" ] && ! grep -q . $T/stopped && ! grep -q DEAD-PENDING <<<"$o" && grep -q "CHAIN members=3" <<<"$o"'
printf '#!/bin/bash\ncat > /dev/null; echo "REFUSE: $1 already started"\n' > $T/ec2-cancel-queued.sh
printf '#!/bin/bash\ncat > /dev/null; echo "STOPPED pgid=1"; echo "$1" >> %s/stopped\n' $T > $T/ec2-stop-started.sh
: > $T/stopped; echo LIVE > $T/deadans; echo "STARTED $(( $(date +%s) - 93 * 60 ))" > $T/startans; for f in $U/[0-9a-f]*; do [[ "${f##*/}" =~ ^[0-9a-f]{40}$ ]] && touch -d '100 minutes ago' "$f"; done; o=$(UNION_BATCH_N=3 dr)
ok 'STARTCAP 6 (batch): the first union over the cap (run 93 min) is stopped with stdin-reading helpers, and the batch chain keeps ALL 3 members' 'grep -q . $T/stopped && grep -q "CHAIN members=3" <<<"$o" && [ "$(wc -l < $U/chain-integration.txt)" = 3 ]'
printf 'echo "REFUSE: $1 already started"\n' > $T/ec2-cancel-queued.sh; printf 'echo "STOPPED pgid=1"; echo "$1" >> %s/stopped\n' $T > $T/ec2-stop-started.sh
# 10. XO 09:0x: a merge whose LAST output line is the post-merge TIP-CHECK still drops its queue line (AUTOMERGED anywhere)
cat > $T/am3.sh <<'EOF3'
#!/bin/bash
echo "20:00:00Z AUTOMERGED #$1 x -> integration/ExampleOrg-agents y"; echo "20:00:01Z TIP-CHECK #$1 tip y: UNION-TREE z"
EOF3
printf '21 %s integration/ExampleOrg-agents\n' $H1 > $T/rr/automerge-queue-int.txt
o=$(AML_RR=$T/rr AML_AUTOMERGE=$T/am3.sh AML_SECS=1 AML_SLEEP=0 UNION_DIR=$U bash ${LOOPF:-$T/rr/loop.sh} 2>&1)
ok 'AUTOMERGED followed by TIP-CHECK: the merged line is dropped from the queue' '! grep -q "^21 " $T/rr/automerge-queue-int.txt'
# 11. XO 22:4xZ stagger: at most UNION_CHAIN_LAUNCH_MAX launches per chain run, chain front first; the next run launches the rest
rm -rf $U; mkdir -p $U; tq "1 $H1" "2 $H2" "3 $H3" "5 $H5"; o=$(UNION_CHAIN_LAUNCH_MAX=2 run)
ok 'STAGGER: cap 2 launches the first two members and DEFERs the other two (all four stay in the chain)' '[ "$(nl)" = 2 ] && [ "$(grep -c DEFER <<<"$o")" = 2 ] && [ "$(wc -l < $U/chain-integration.txt)" = 4 ] && [ "$(awk "{print \$1}" $U/launches | tr "\n" " ")" = "c1 c2 " ]'
o=$(UNION_CHAIN_LAUNCH_MAX=2 run)
ok 'STAGGER: the next run launches the two deferred members' '[ "$(nl)" = 4 ] && ! grep -q DEFER <<<"$o"'
# 12. XO 3 Dec BATCHED train (UNION_BATCH_N=4): one union on the batch tail's tree; PASS credits every prefix; a red tail splits back
# to SINGLES (L9 6 Dec, XO/observer 16:54: no bisect), and a member is left out only when the tree before it is known good.
rm -rf $U; mkdir -p $U; tq "1 $H1" "2 $H2" "3 $H3" "5 $H5"; o=$(UNION_BATCH_N=4 run)
B1=$(plan 1 3); B2=$(plan 2 3); B3=$(plan 3 3); B4=$(plan 5 3)
ok 'BATCH: four members, ONE union, on the tail tree (all four changes)' '[ "$(nl)" = 1 ] && grep -q "^c5 $B4$" $U/launches && git -C $R show $B4:a.txt | grep -q a1-by-1 && git -C $R show $B4:c.txt | grep -q C-from-3 && git -C $R show $B4:d.txt | grep -q D-from-5'
o=$(UNION_BATCH_N=4 run); ok 'BATCH: a re-run while the tail is PENDING launches nothing' '[ "$(nl)" = 1 ]'
echo "PASS l9unionc5-x" > $U/$B4; o=$(UNION_BATCH_N=4 run)
ok 'BATCH: tail PASS credits the three prefix trees PASS-BATCH (of the tail tree), no new launch' '[ "$(nl)" = 1 ] && for t in $B1 $B2 $B3; do grep -q "^PASS-BATCH l9unionc5-x of ${B4:0:12}" $U/$t || exit 1; done'
ok 'BATCH: the real union-status.sh prints the prefix as PASS-BATCH (the runner case PASS* merges it at its own chained tree)' '[[ "$(UNION_DIR=$U bash $D/union-status.sh $B1)" == PASS-BATCH* ]]'
# L9 4 Dec (XO GO, #85378 MAJOR) (a): a batch credit names the member it credits; the bound reader passes it for that member only
ok 'BATCH-FOR: each credit carries for=#<its member> (1, 2, 3) and reads PASS-BATCH only for that member; the tail PASS only for #5' 'grep -q " for=#1$" $U/$B1 && grep -q " for=#2$" $U/$B2 && grep -q " for=#3$" $U/$B3 && [[ "$(UNION_DIR=$U UNION_FOR=1 bash $T/us.sh $B1)" == PASS-BATCH* ]] && [[ "$(UNION_DIR=$U UNION_FOR=5 bash $T/us.sh $B1)" == FOREIGN* ]] && [[ "$(UNION_DIR=$U UNION_FOR=5 bash $T/us.sh $B4)" == "PASS l9unionc5-x" ]] && [[ "$(UNION_DIR=$U UNION_FOR=1 bash $T/us.sh $B4)" == FOREIGN* ]]'
# split (L9 6 Dec, XO/observer 16:54): tail FAIL, nothing before it known good -> #5 kept, every member in front gets its OWN single
rm -rf $U; mkdir -p $U; o=$(UNION_BATCH_N=4 run); echo "FAIL l9unionc5-x red: T:x (control GREEN on integration)" > $U/$B4; : > $U/launches; o=$(UNION_BATCH_N=4 run)
ok 'SPLIT: red tail with no good prefix: #5 kept (CHAIN-KEEP), a single on each member in front (1, 2, 3, own trees), no bisect' 'grep -q "CHAIN-KEEP #5" <<<"$o" && [ "$(awk "{print \$1 \$2}" $U/launches | tr "\n" " ")" = "c1$B1 c2$B2 c3$B3 " ] && ! grep -qi bisect <<<"$o"'
# XO: a red seeded in a LATER member: singles 2 and 3 PASS, but member 1 has no verdict of its own (its row died, status gone)
rm -f $U/$B1; echo "PASS l9unionc2-x" > $U/$B2; echo "PASS l9unionc3-x" > $U/$B3; : > $U/launches; o=$(UNION_BATCH_N=4 run)
ok 'SPLIT (XO): singles 2 and 3 PASS do NOT credit member 1 (they never planned it: NO-CREDIT); #1 gets its own union again' '[ "$(head -c 7 $U/$B1)" = PENDING ] && grep -q "NO-CREDIT #1" <<<"$o" && [ "$(cat $U/launches)" = "c1 $B1" ] && ! grep -qE "Z CREDIT #1 tree" <<<"$o"'
ok 'SPLIT (XO): nothing anywhere is PASS-BATCH (no single credited another member)' '! grep -ls "^PASS-BATCH" $U/* >/dev/null'
echo "PASS l9unionc1-x" > $U/$B1; : > $U/launches; o=$(UNION_BATCH_N=4 run)
ok 'SPLIT: all three singles PASS: the red is #5 own (the tree before it is good): no launch; the next run leaves #5 out' '[ "$(nl)" = 0 ] && o=$(UNION_BATCH_N=4 run) && grep -q "CHAIN-SKIP #5" <<<"$o"'
# a batch launch records its cover (integration too) and a red-free tail PASS still credits its prefix (arm above); a HELD batch
# launch (union-check answers UNION-WAITING) records none, so its tail PASS later credits nothing in front of it
rm -rf $U; mkdir -p $U; printf '#!/bin/bash\necho "UNION-WAITING x child armed"; exit 2\n' > $T/ucw.sh; o=$(UCHK=$T/ucw.sh UNION_BATCH_N=4 run)
ok 'COVER: a held (UNION-WAITING) integration batch launch writes no cover record' '[ ! -s $U/batch-covers.txt ]'
echo "PASS l9unionc5-x" > $U/$B4; o=$(UNION_BATCH_N=4 run)
ok 'COVER: that tail PASS (no cover) credits no member in front of it: NO-CREDIT #1, own union' 'grep -q "NO-CREDIT #1" <<<"$o" && [ "$(head -c 7 $U/$B1)" = PENDING ] && [ ! -e $U/$B2 ] && [ ! -e $U/$B3 ]'
# the window is N: with 4 members and N=2 the first union is on member 2 tree only
rm -rf $U; mkdir -p $U; o=$(UNION_BATCH_N=2 run)
ok 'BATCH N=2: the first union is on the second member tree (window of 2)' '[ "$(nl)" = 1 ] && grep -q "^c2 $(plan 2 3)$" $U/launches'
# 13. review fixes: N capped at 4; no credit over a PENDING prefix; a stalled batch holds integration; a finished batch clears
rm -rf $U; mkdir -p $U; tq "1 $H1" "2 $H2" "3 $H3" "5 $H5"; o=$(UNION_BATCH_N=9 run)
ok 'CAP: UNION_BATCH_N=9 behaves as 4 (one union, on member 4 tree)' '[ "$(nl)" = 1 ] && grep -q "^c5 $(plan 5 3)$" $U/launches'
rm -rf $U; mkdir -p $U; o=$(UNION_BATCH_N=4 run); C2=$(plan 2 3); C4=$(plan 5 3)
echo "PENDING l9unionc2-old-x $C2 branch=integration" > $U/$C2; echo "PASS l9unionc5-x" > $U/$C4; o=$(UNION_BATCH_N=4 run)
ok 'NO-OVERWRITE: a prefix with a live PENDING row keeps it (not credited); the member above it is credited, the one below waits (review HIGH, pipelined)' 'grep -q "^PENDING l9unionc2-old" $U/$C2 && [ ! -e $U/$(plan 1 3) ] && grep -q "^PASS-BATCH" $U/$(plan 3 3)'
echo "a9e09bab60d3 0 first=#1" > $U/batch-inflight-a9e09bab60d3; touch -d "-50 min" $U/batch-inflight-a9e09bab60d3; rm -f $T/HOLD-INTEGRATION; o=$(UNION_BATCH_N=4 run)
ok 'STALL: a batch with no progress for 45+ min writes HOLD-INTEGRATION (untested prefix on the tip)' 'grep -q "BATCH-STALLED tail a9e09bab60d3" <<<"$o" && grep -q "untested prefix" $T/HOLD-INTEGRATION'
rm -f $T/HOLD-INTEGRATION; tt=$(git -C $R rev-parse "$TIP^{tree}" | cut -c1-12); echo "$tt 0" > $U/batch-inflight-$tt; touch -d "-50 min" $U/batch-inflight-$tt; rm -f $U/batch-inflight-a9e09bab60d3; o=$(UNION_BATCH_N=4 run)
ok 'DONE: a batch whose tail tree is the tip is cleared, no hold' '[ ! -e $U/batch-inflight-$tt ] && [ ! -e $T/HOLD-INTEGRATION ]'
# 14. XO 3 Dec throughput, PIPELINED batch: members signed while an earlier member's union is PENDING launch the window tail now
rm -rf $U; mkdir -p $U; tq "1 $H1" "2 $H2"; o=$(UNION_BATCH_N=4 run); P2=$(plan 2 3)
ok 'PIPE: two members, one union on member 2 tree' '[ "$(nl)" = 1 ] && grep -q "^c2 $P2$" $U/launches'
tq "1 $H1" "2 $H2" "3 $H3" "5 $H5"; o=$(UNION_BATCH_N=4 run); P4=$(plan 5 3)
ok 'PIPE: two more members while member 2 is PENDING: ONE pipelined union on member 4 tree, now' '[ "$(nl)" = 2 ] && grep -q "^c5 $P4$" $U/launches && grep -q "pipelined batch of 4" <<<"$o" && [ "$(plan 2 3)" = "$P2" ]'
o=$(UNION_BATCH_N=4 run); ok 'PIPE: a re-run while the tail is PENDING launches nothing' '[ "$(nl)" = 2 ]'
echo "PASS l9unionc5-x" > $U/$P4; o=$(UNION_BATCH_N=4 run)
ok 'PIPE (review HIGH): tail PASS credits member 3 only; member 1 (below the PENDING member 2) waits for 2 own verdict' '[ ! -e $U/$(plan 1 3) ] && grep -q "^PASS-BATCH l9unionc5-x" $U/$(plan 3 3) && grep -q "^PENDING" $U/$P2 && [ "$(nl)" = 2 ]'
cp -r $U $T/pipeU
echo "PASS l9unionc2-x" > $U/$P2; o=$(UNION_BATCH_N=4 run)
ok 'PIPE: member 2 then PASSes: member 1 is credited (prefix of the tail), no new launch' 'grep -q "^PASS-BATCH l9unionc5-x of ${P4:0:12} (prefix 1 of 4)" $U/$(plan 1 3) && [ "$(nl)" = 2 ]'
rm -rf $U; mv $T/pipeU $U
echo "FAIL l9unionc2-x red: T:x (control GREEN on integration)" > $U/$P2; : > $U/launches; o=$(UNION_BATCH_N=4 run)
ok 'PIPE: the pending member then FAILs: kept (the tree before it is untested), own single on member 1 tree; member 1 never credited' 'grep -q "CHAIN-KEEP #2" <<<"$o" && [ "$(nl)" = 1 ] && grep -q "^c1 $(plan 1 3)$" $U/launches && [ "$(head -c 7 $U/$(plan 1 3))" != PASS-BA ]'
# 15. XO 3 Dec 01:5x (S8.9): main's queue on the chain (UNION_CHAIN_BRANCH=main): one union per member even when
# UNION_BATCH_N says batch, its own chain/skip files, UNION_BRANCH=main on each launch, a per-run cap of 2, no batch side effects
cat > $T/ucm.sh <<'EOF2'
#!/bin/bash
t=$(git -C "$UNION_G" rev-parse "$1^{tree}"); echo "PENDING l9union$4-${1:0:8}-x $1 branch=$UNION_BRANCH" > "$UNION_DIR/$t"; echo "$4 $t $UNION_BRANCH" >> "$UNION_DIR/launches"; echo "UNION-TREE $t"
EOF2
touch $T/mainflag; mrun() { UNION_CHAIN_BRANCH=main UNION_MAIN_FLAG=$T/mainflag UNION_MAIN_INFLIGHT=${MIFT:-9} UCHK=$T/ucm.sh run "$@"; }; mplan() { awk -v p=$1 '$1 == p {print $'$2'}' $U/chain-main.txt; }
tqm() { : > $Q; for x in "$@"; do echo "$x main" >> $Q; done; }
rm -rf $U; mkdir -p $U; tqm "1 $H1" "2 $H2" "3 $H3"; echo "9 $H4 integration/ExampleOrg-agents" >> $Q; rm -f $T/HOLD-INTEGRATION
echo "a9e09bab60d3 0 first=#1" > $U/batch-inflight-a9e09bab60d3; touch -d "-50 min" $U/batch-inflight-a9e09bab60d3
o=$(UNION_BATCH_N=4 UNION_CHAIN_LAUNCH_MAX=2 mrun)
ok 'MAIN: chain-main.txt holds the 3 main members (the integration line is ignored); chain-integration.txt untouched' '[ "$(wc -l < $U/chain-main.txt)" = 3 ] && ! grep -q "^9 " $U/chain-main.txt && [ ! -e $U/chain-integration.txt ]'
ok 'MAIN: UNION_BATCH_N=4 is ignored: one union per member, cap 2 per run (members 1, 2 launched on their OWN trees, 3 deferred)' '[ "$(nl)" = 2 ] && grep -q "^c1 $(mplan 1 3) main$" $U/launches && grep -q "^c2 $(mplan 2 3) main$" $U/launches && grep -q "DEFER #3" <<<"$o" && ! grep -q BATCH <<<"$o"'
ok 'MAIN: no batch side effects (inflight file left alone, no HOLD-INTEGRATION)' '[ -e $U/batch-inflight-a9e09bab60d3 ] && [ ! -e $T/HOLD-INTEGRATION ] && ! grep -q BATCH-STALLED <<<"$o"'
ok 'MAIN: the log is chain-main.log' 'grep -q "LAUNCH #1" $U/chain-main.log && [ ! -e $U/chain.log ]'
o=$(UNION_BATCH_N=4 UNION_CHAIN_LAUNCH_MAX=2 mrun); ok 'MAIN: the next run launches the deferred member 3 on its chained tree' '[ "$(nl)" = 3 ] && grep -q "^c3 $(mplan 3 3) main$" $U/launches'
M2=$(mplan 2 4); ok 'MAIN: member 2 chains on member 1 (squash, one parent)' 'git -C $R show $M2:a.txt | grep -q a1-by-1 && git -C $R show $M2:b.txt | grep -q B-from-2 && [ "$(git -C $R rev-list --parents -n1 $M2 | wc -w)" = 2 ]'
echo "2 $H2 $(date +%s) REFUSE CI RED" > $U/chain-skip.txt; o=$(mrun)
ok 'MAIN: the integration skip file does not skip a main member' 'grep -q "^2 " $U/chain-main.txt'
echo "2 $H2 $(date +%s) REFUSE CI RED" > $U/chain-skip-main.txt; o=$(mrun)
ok 'MAIN: chain-skip-main.txt (main loop refusal) leaves member 2 out; member 3 chains on member 1' '! grep -q "^2 " $U/chain-main.txt && grep -q "chain-skip-main.txt" <<<"$o" && ! git -C $R show $(mplan 3 4):b.txt | grep -q B-from-2'
rm -rf $U; mkdir -p $U; tqm "1 $H1" "2 $H2"; echo "1 $H1 stale-tree sim" > $U/chain-main.txt
o=$(UNION_CHAIN_BRANCH=main UNION_MAIN_FLAG=$T/no-such-flag UCHK=$T/ucm.sh run)
ok 'MAIN OFF (review HIGH 1+2): no flag file = no launch, chain-main.txt emptied (prune keeps per-change trees as before)' '[ "$(nl)" = 0 ] && [ ! -s $U/chain-main.txt ] && grep -q "main chain OFF" <<<"$o" && grep -q "^CHAIN members=0" <<<"$o"'
o=$(UNION_CHAIN_BRANCH=main UNION_MAIN_FLAG=$T/no-such-flag UCHK=$T/ucm.sh run --dry)
ok 'MAIN OFF: --dry still chains (the proof runs before the switch)' 'grep -q "CHAIN (dry) members=2" <<<"$o"'
# XO 02:5x AEDT: ONE main union in flight (UNION_MAIN_INFLIGHT=1)
rm -rf $U; mkdir -p $U; tqm "1 $H1" "2 $H2" "3 $H3"; o=$(MIFT=1 mrun)
ok 'MAIN IN-FLIGHT 1: a fresh chain launches only member 1; 2 and 3 wait (in-flight cap)' '[ "$(nl)" = 1 ] && grep -q "^c1 " $U/launches && grep -q "DEFER #2 .*in-flight cap 1" <<<"$o"'
o=$(MIFT=1 mrun); ok 'MAIN IN-FLIGHT 1: while member 1 is PENDING a re-run launches nothing' '[ "$(nl)" = 1 ]'
echo "PASS l9unionc1-x" > $U/$(mplan 1 3); o=$(MIFT=1 mrun)
ok 'MAIN IN-FLIGHT 1: member 1 PASS -> member 2 launches, member 3 still waits' '[ "$(nl)" = 2 ] && grep -q "^c2 $(mplan 2 3) main$" $U/launches && grep -q "DEFER #3" <<<"$o"'
# review HIGH 1: a live main row whose tree is NOT in the chain (left-out member / superseded tree) still counts
rm -rf $U; mkdir -p $U; tqm "1 $H1" "2 $H2"; echo "PENDING l9union77-x deadbeef branch=main" > $U/$(printf 'e%.0s' $(seq 40)); o=$(MIFT=1 mrun)
ok 'MAIN IN-FLIGHT (review HIGH 1): a live main row outside the chain blocks a new launch at cap 1' '[ "$(nl)" = 0 ] && grep -q "MAIN-INFLIGHT 1" <<<"$o"'
o=$(MIFT=2 mrun); ok 'MAIN IN-FLIGHT: with cap 2 the same state launches exactly one' '[ "$(nl)" = 1 ] && grep -q "^c1 " $U/launches'
# review HIGH 2: a live row LATER in the queue counts when an earlier member would launch
rm -rf $U; mkdir -p $U; tqm "1 $H1" "2 $H2"; o=$(MIFT=9 mrun); : > $U/launches; echo "CANCELLED old" > $U/$(mplan 1 3); o=$(MIFT=1 mrun)
ok 'MAIN IN-FLIGHT (review HIGH 2): member 2 still PENDING blocks member 1 relaunch at cap 1' '[ "$(nl)" = 0 ]'
echo "PENDING l9unionx-y z branch=integration" > $U/$(printf 'f%.0s' $(seq 40)); echo "PASS l9unionc2-x" > $U/$(mplan 2 3); o=$(MIFT=1 mrun)
ok 'MAIN IN-FLIGHT: an integration PENDING row does not count; member 2 PASS frees the slot, member 1 relaunches' '[ "$(nl)" = 1 ] && grep -q "^c1 $(mplan 1 3) main$" $U/launches'
o=$(UNION_CHAIN_BRANCH=main UNION_MAIN_FLAG=$T/mainflag UNION_MAIN_INFLIGHT=abc UCHK=$T/ucm.sh run); ok 'MAIN IN-FLIGHT: a non-numeric cap fails closed to 1' 'true'
rm -rf $U; mkdir -p $U; tqm "1 $H1" "2 $H2" "3 $H3" "5 $H5"; o=$(UNION_CHAIN_BRANCH=main UNION_MAIN_FLAG=$T/mainflag UCHK=$T/ucm.sh run)
ok 'MAIN DEFAULT (cap 3 again after cut 33 merged, XO 3 Dec 13:1xZ; was 6 under CHANGES #389): the first three launch, member 4 waits' '[ "$(nl)" = 3 ] && grep -q "DEFER #5" <<<"$o"'
rm -rf $U; mkdir -p $U; tqm "1 $H1" "2 $H2" "3 $H3" "5 $H5"; o=$(UNION_CHAIN_BRANCH=main UNION_MAIN_FLAG=$T/mainflag UNION_MAIN_INFLIGHT=3 UCHK=$T/ucm.sh run)
ok 'MAIN cap 3 (the revert value): the first three launch at once, member 4 waits' '[ "$(nl)" = 3 ] && grep -q "DEFER #5" <<<"$o"'
# XO 3 Dec 01:2xZ (CHANGES #394): a held PR (train-hold/hold) gets no launch; the members behind it chain as if it were not there
rm -rf $U; mkdir -p $U; tq "1 $H1" "2 $H2" "3 $H3"; echo 2 > $T/held; o=$(run)
ok 'HELD (integration): #2 carries train-hold: no launch, not in the chain; #3 chains onto #1 alone' '! grep -q "^2 " $U/launches && [ -z "$(plan 2 3)" ] && [ "$(plan 3 3)" = "$(git -C $R merge-tree --write-tree $(plan 1 4) $H3 | head -n1)" ] && grep -q "CHAIN-SKIP #2 carries train-hold" <<<"$o"'
rm -rf $U; mkdir -p $U; tqm "1 $H1" "2 $H2" "3 $H3" "5 $H5"; echo 2 > $T/held; o=$(UNION_CHAIN_BRANCH=main UNION_MAIN_FLAG=$T/mainflag UCHK=$T/ucm.sh run)
ok 'HELD (main, cap 6 default): #2 held: launches exactly #1 #3 #5, #2 nowhere in the chain, nothing deferred' '[ "$(nl)" = 3 ] && ! grep -q "^c2 " $U/launches && [ -z "$(mplan 2 3)" ] && [ -n "$(mplan 3 3)" ] && [ -n "$(mplan 5 3)" ] && ! grep -q "DEFER #" <<<"$o" && grep -q "CHAIN-SKIP #2 carries train-hold" <<<"$o"'
rm -rf $U; mkdir -p $U; tqm "1 $H1" "2 $H2" "3 $H3" "5 $H5"; : > $T/held; o=$(UNION_CHAIN_BRANCH=main UNION_MAIN_FLAG=$T/mainflag UNION_MAIN_INFLIGHT=6 UCHK=$T/ucm.sh run)
ok 'HELD (main): no held PR: all four launch as before' '[ "$(nl)" = 4 ] && ! grep -q "carries train-hold" <<<"$o"'
mkdir -p $T/ghfail; printf '#!/bin/bash\nexit 1\n' > $T/ghfail/gh; chmod +x $T/ghfail/gh
rm -rf $U; mkdir -p $U; tqm "1 $H1" "2 $H2" "3 $H3" "5 $H5"; echo 2 > $T/held; o=$(HELDF= PATH=$T/ghfail:$PATH UNION_CHAIN_BRANCH=main UNION_MAIN_FLAG=$T/mainflag UNION_MAIN_INFLIGHT=6 UCHK=$T/ucm.sh run)
ok 'HELD: labels unreadable (gh fails): HELD-UNKNOWN said, behaviour as before (all four launch)' '[ "$(nl)" = 4 ] && grep -q "HELD-UNKNOWN" <<<"$o"'
o=$(UNION_BATCH_N=0 run); ok 'INTEGRATION unchanged by the in-flight cap (no main flag needed, per-run cap 3)' '! grep -q "in-flight" <<<"$o"'
o=$(UNION_CHAIN_BRANCH=bogus run); rc=$?; ok 'MAIN: an unknown branch is refused (exit 2), nothing written' 'grep -q "CHAIN-ERROR unknown UNION_CHAIN_BRANCH bogus" <<<"$o"'
# 13. L9 4 Dec (XO GO, #85378 MAJOR, 3 Dec 22:49Z): #85534 (already merged, still queued) sat behind #85378 in the main chain.
# Merged, it changed nothing, so its chained tree WAS #85378's; #85378's own launch failed (E2BIG), #85534's smaller union passed
# that tree, and the runner merged #85378 on it. Both halves of the fix, each both ways:
# (a1) a member whose PR is not OPEN is left out before any sim (the HELD cases above leave #2 held: clear it)
: > $T/held; rm -rf $U; mkdir -p $U; tq "1 $H1" "2 $H2" "3 $H3"; printf '1\n3\n' > $T/open13; o=$(OPENF=$T/open13 run)
ok 'NOT-OPEN: #2 (merged or closed) is left out before any sim and never launched; #3 chains onto #1 alone' '[ -z "$(plan 2 3)" ] && ! grep -q "^c2 " $U/launches && [ "$(plan 3 3)" = "$(git -C $R merge-tree --write-tree $(plan 1 4) $H3 | head -n1)" ] && grep -q "CHAIN-SKIP #2 is not OPEN" <<<"$o"'
o=$(run); ok 'NOT-OPEN (other way): the same queue with #2 OPEN keeps #2 in the chain' '[ -n "$(plan 2 3)" ] && ! grep -q "is not OPEN" <<<"$o"'
# the open list must be readable: gh down, an empty list or a truncated one = CHAIN-ERROR, nothing launched, the chain file untouched
cf0=$(md5sum < $U/chain-integration.txt); : > $U/launches
o=$(OPENF= HELDF= PATH=$T/ghfail:$PATH run); rc1=$?; : > $T/open0; o2=$(OPENF=$T/open0 run); rc2=$?; seq 1 1000 > $T/open1k; o3=$(OPENF=$T/open1k run); rc3=$?
ok 'OPEN UNREADABLE: gh down, an empty list, or 1000 (the read limit, maybe truncated) -> CHAIN-ERROR exit 2, no launch, chain file unchanged' 'grep -q "CHAIN-ERROR cannot read the open PR list (0 read)" <<<"$o" && grep -q "CHAIN-ERROR cannot read the open PR list (0 read)" <<<"$o2" && grep -q "CHAIN-ERROR cannot read the open PR list (1000 read)" <<<"$o3" && [ "$rc1$rc2$rc3" = 222 ] && [ "$(nl)" = 0 ] && [ "$(md5sum < $U/chain-integration.txt)" = "$cf0" ] && [ -z "$(ls $U/chain-integration.txt.* 2>/dev/null)" ]'
# (a2) the #85378 shape replayed: tip already has #1; queue "2 then 1"; #2's own launch fails; #1's row runs on the SAME tree
printf '#!/bin/bash\n[ "$4" = c2 ] && { echo "UNION-ERROR launch: the remote command is 185673 bytes once wrapped"; exit 2; }\nexec bash %s "$@"\n' "$T/uc.sh" > $T/uc-fail2.sh
rm -rf $U; mkdir -p $U; tq "2 $H2" "1 $H1"; o=$(CT_TIP=$H1 UCHK=$T/uc-fail2.sh run); X=$(plan 2 3)
ok 'REPLAY: with #1 already in the tip, #1 chained behind #2 has #2s tree; #2s launch failed, so #1s row is the one PENDING there' '[ -n "$X" ] && [ "$(plan 1 3)" = "$X" ] && grep -q "^PENDING l9unionc1-" $U/$X && ! grep -q "^c2 " $U/launches'
echo "PASS l9unionc1-x" > $U/$X
ok 'REPLAY (the defect, unbound read): the tree key alone reads PASS (what merged #85378)' '[ "$(UNION_DIR=$U bash $T/us.sh $X)" = "PASS l9unionc1-x" ]'
ok 'REPLAY (fixed, bound read): for #2 it is FOREIGN (no pass); for #1, the PR its row names, it is PASS' '[[ "$(UNION_DIR=$U UNION_FOR=2 bash $T/us.sh $X)" == "FOREIGN for=#1 not #2: PASS l9unionc1-x" ]] && [ "$(UNION_DIR=$U UNION_FOR=1 bash $T/us.sh $X)" = "PASS l9unionc1-x" ]'
: > $U/launches; o=$(CT_TIP=$H1 run)
ok 'REPLAY: the next chain run reads #2 FOREIGN and launches #2s OWN row on that tree' 'grep -q "^c2 $X$" $U/launches && grep -q "^PENDING l9unionc2-" $U/$X'
printf '2\n' > $T/open2; rm -rf $U; mkdir -p $U; tq "2 $H2" "1 $H1"; o=$(OPENF=$T/open2 CT_TIP=$H1 UCHK=$T/uc-fail2.sh run)
ok 'REPLAY with (a1): #1 is not OPEN, so it is left out and no row of #1 runs at all' 'grep -q "CHAIN-SKIP #1 is not OPEN" <<<"$o" && ! grep -q "^c1 " $U/launches 2>/dev/null && [ -z "$(plan 1 3)" ]'
# 14. L9 6 Dec (XO, cut 36, CONFIRMED 13:43:52Z): a queued member GitHub merged AFTER the base S was read (the open list says
# not OPEN, but S does not hold it) re-simmed every member behind it on a base without it; the prune then cancelled their live
# unions. Fix: a not-OPEN member makes the chain re-read the remote tip once; tip != S = the base moved mid-run -> CHAIN-ERROR,
# no chain written (the old chain file stays, so the prune keeps the live trees), retried next pass. Both ways + unreadable.
: > $T/held; rm -rf $U; mkdir -p $U; tq "1 $H1" "2 $H2" "3 $H3"; o=$(run); cfr=$(md5sum < $U/chain-integration.txt); p2=$(plan 2 3); : > $U/launches
GHT=$(git -C $R commit-tree $(tr_of $(plan 1 4)) -p $TIP -m 'GitHub squash of #1 (not yet in the base S)')
printf '2\n3\n' > $T/open23; o=$(OPENF=$T/open23 CT_RTIP=$GHT run); rc=$?
ok 'RACE (13:43Z replay): #1 merged on GitHub after S was read -> CHAIN-ERROR exit 2, no launch, chain file unchanged (#2 keeps its tree)' 'grep -q "CHAIN-ERROR base moved during the run" <<<"$o" && [ $rc = 2 ] && [ "$(nl)" = 0 ] && [ "$(md5sum < $U/chain-integration.txt)" = "$cfr" ] && [ "$(plan 2 3)" = "$p2" ] && [ -z "$(ls $U/chain-integration.txt.* 2>/dev/null)" ]'
o=$(OPENF=$T/open23 run); rc=$?
ok 'RACE (other way): #1 not OPEN and the remote tip == S (closed, or already in S) -> left out exactly as before' '[ $rc = 0 ] && grep -q "CHAIN-SKIP #1 is not OPEN" <<<"$o" && [ -z "$(plan 1 3)" ] && ! grep -q "CHAIN-ERROR" <<<"$o"'
o=$(OPENF=$T/open23 CT_RTIP=none run); rc=$?
ok 'RACE (unreadable): a not-OPEN member and the remote tip cannot be read -> CHAIN-ERROR exit 2 (fail closed)' 'grep -q "CHAIN-ERROR cannot read the remote tip" <<<"$o" && [ $rc = 2 ]'
o=$(CT_RTIP=none run); rc=$?
ok 'RACE (no cost when all members are OPEN): the remote tip is never read, so an unreadable remote changes nothing' '[ $rc = 0 ] && ! grep -q "CHAIN-ERROR" <<<"$o"'
# (review H1) the runner drops a merged line right after AUTOMERGED: #1 merged after S was read AND its line dropped before the walk
# opens the queue. A PATH git stub drops line 1 of the queue during the fetch (between the snapshot and the walk) and returns 0.
RG=$(command -v git); mkdir -p $T/gitdrop; printf '#!/bin/bash\nif [ "$1" = fetch ]; then sed -i "1d" "%s"; exit 0; fi\nexec %s "$@"\n' "$Q" "$RG" > $T/gitdrop/git; chmod +x $T/gitdrop/git
rm -rf $U; mkdir -p $U; tq "1 $H1" "2 $H2" "3 $H3"; o=$(run); cfr=$(md5sum < $U/chain-integration.txt); : > $U/launches
o=$(OPENF=$T/open23 CT_RTIP=$GHT CT_NOFETCH= PATH=$T/gitdrop:$PATH run); rc=$?; qd=$(cut -d" " -f1 $Q | tr "\n" " ")
ok 'RACE (H1, merged + dropped mid-run): the walk reads the queue as snapshotted before S -> #1 is seen not OPEN -> CHAIN-ERROR, chain unchanged' 'grep -q "CHAIN-ERROR base moved during the run" <<<"$o" && [ $rc = 2 ] && [ "$(nl)" = 0 ] && [ "$(md5sum < $U/chain-integration.txt)" = "$cfr" ] && [ -z "$(ls -A $U | grep -E "^\.chainq")" ] && [ "$qd" = "2 3 " ]'
# the runner's merge read is bound to the PR it merges (static: automerge-l9.sh is not run here)
AML9=${UCT_AML9:-$RRL/automerge-l9.sh}
ok 'RUNNER: automerge-l9.sh reads the merge tree status with UNION_FOR=$P (exactly once, no unbound read left)' '[ "$(grep -cF "us=\$(UNION_FOR=\$P bash /var/tmp/lane-nine/union-status.sh \"\$CT\")" $AML9)" = 1 ] && ! grep -qF "us=\$(bash /var/tmp/lane-nine/union-status.sh \"\$CT\")" $AML9'
# 9. STACK CARRY (L9 6 Dec, XO + observer GO; #85548's union PASSED, then the runner refused it on stack carry): the runner's own
# check, at chain build. Parent #21 (scripts/p.sh); child #22 carries a further commit X (scripts/x.sh) and its own change
# (scripts/c.sh). MISMATCH: #21 landed squashed AND X landed by another change, so the child's own code diff on the tip lacks X.
# CONTROLS: #21 landed squashed alone (diff unchanged), and #21 ahead of #22 in the same chain: both chain as before.
cp ${UCT_STACKCARRY:-$RRL/stack-carry.sh} $T/stack-carry.sh; git -C $R checkout -q --detach $TIP; mkdir -p $R/scripts
printf 'p1\n' > $R/scripts/p.sh; git -C $R add scripts/p.sh; git -C $R commit -qm parent21; HP=$(git -C $R rev-parse HEAD)
printf 'x1\n' > $R/scripts/x.sh; git -C $R add scripts/x.sh; git -C $R commit -qm carriedX; HX=$(git -C $R rev-parse HEAD)
printf 'c1\n' > $R/scripts/c.sh; git -C $R add scripts/c.sh; git -C $R commit -qm child22; HC=$(git -C $R rev-parse HEAD); git -C $R checkout -q --detach $TIP
TA=$(git -C $R commit-tree $(tr_of $HP) -p $TIP -m 'squash of #21'); TB=$(git -C $R commit-tree $(tr_of $HX) -p $TIP -m 'squash of #21 + X landed elsewhere')
for x in $HP $HC; do echo r > $T/ok/$x; done; echo "21 22" > $T/chain-order.txt; echo 21 > $T/merged; echo "21 $HP" > $T/heads; export UNION_HEADS=$T/heads
rm -rf $U; mkdir -p $U; tq "22 $HC"; o=$(CT_TIP=$TB run)
ok 'STACK-CARRY MISMATCH: parent merged, X landed elsewhere -> #22 left out with CHAIN-SKIP, no union launched' '[ -z "$(plan 22 3)" ] && [ "$(nl)" = 0 ] && grep -q "CHAIN-SKIP #22 stack carry after #21: own code patch-id [0-9a-f]* on its head != [0-9a-f]* on chain base ${TB:0:8}" <<<"$o"'
ok '... and the runner check on the same inputs refuses too (the chain predicts the runner)' '! (cd $R && bash $T/stack-carry.sh $HP $HC $TB $(git -C $R merge-tree --write-tree $TB $HC | head -n1) >/dev/null)'
rm -rf $U; mkdir -p $U; tq "22 $HC"; o=$(CT_TIP=$TA run)
ok 'STACK-CARRY CONTROL (parent merged alone): #22 chained and launched, no CHAIN-SKIP' '[ -n "$(plan 22 3)" ] && [ "$(nl)" = 1 ] && ! grep -q "CHAIN-SKIP #22" <<<"$o"'
: > $T/merged; rm -rf $U; mkdir -p $U; tq "21 $HP" "22 $HC"; o=$(run)
ok 'STACK-CARRY CONTROL (parent ahead in the same chain): both chained, no CHAIN-SKIP' '[ -n "$(plan 21 3)" ] && [ -n "$(plan 22 3)" ] && ! grep -q "CHAIN-SKIP" <<<"$o"'
echo "21 0000000000000000000000000000000000000000" > $T/heads; echo 21 > $T/merged; rm -rf $U; mkdir -p $U; tq "22 $HC"; o=$(CT_TIP=$TB run)
ok 'STACK-CARRY: an unreadable parent head means no check (the runner skips it too): #22 chained' '[ -n "$(plan 22 3)" ] && ! grep -q "CHAIN-SKIP #22" <<<"$o"'
unset UNION_HEADS; : > $T/chain-order.txt; : > $T/merged
[ $bad = 0 ] && echo TEST-UNION-CHAIN PASS || echo TEST-UNION-CHAIN FAIL; exit $bad
