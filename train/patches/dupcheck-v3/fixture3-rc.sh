#!/bin/bash
# fixture for dupcheck v2: L9's 7 review observations (corrected outcomes) + v1 cases + follow-up. Scratch only, reads nothing live.
# Usage: fixture3.sh <dupcheck.py> <slotdefault.sh> <dupcheck-follow.sh> <dupcheck-spawn.sh> <dupcheck-rescan.sh>  (uses real transient user units dupfollow-coverH*)
D=${1:?}; SD=${2:?}; F=${3:?}; SP=${4:?}; RS=${5:?}; T=$(mktemp -d); trap 'pkill -f "$T/rr/dupcheck-follow.sh" 2>/dev/null; systemctl --user stop "dupfollow-coverH*" >/dev/null 2>&1; rm -rf "$T"' EXIT; pass=0; fail=0
H=87d64c82700704d308332964b1d99e488ee5f29d; O=bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb
mkdir -p "$T/launch" "$T/rr"; printf '# c\tl\tcmd\nhaos-gss\thaos-gss[test-support]\tcargo test -p sampleci-gss --features test-support\nhaos-agent\thaos-agent[runner]\tcargo test -p sampleci-agent --features runner\n' > "$T/gated.tsv"
export DUPCHECK_DB=$T/db DUPCHECK_LAUNCH=$T/launch DUPCHECK_GATED_TSV=$T/gated.tsv DUPCHECK_RR=$T/rr DUPCHECK_LOG=$T/dc.log DUPCHECK_FOLLOW_OUT=$T/follow.out DUPCHECK_PENDING_DIR=$T/pending
python3 -c "import sqlite3,sys; c=sqlite3.connect(sys.argv[1]); c.execute('create table rows(tag text, state text, steps text, sha text, rc integer default 0)'); c.commit()" "$T/db"
row() { python3 -c "import sqlite3,sys; c=sqlite3.connect(sys.argv[1]); c.execute('delete from rows where tag=?',(sys.argv[2],)); c.execute('insert into rows(tag,state,steps,sha) values(?,?,?,?)',(sys.argv[2],sys.argv[3],sys.argv[4],sys.argv[5])); c.commit()" "$T/db" "$@"; }
rec() { local tag=$1 head=$2; shift 2; python3 -c 'import json,sys,shlex; json.dump({"args":" ".join(shlex.quote(a) for a in sys.argv[2:]), "env": "L6_TAGSFX=x"},open(sys.argv[1],"w"))' "$T/launch/$tag.json" "$tag" "$head" "$@"; }
recg() { python3 -c 'import json,sys,shlex; json.dump({"args":sys.argv[2]+" "+sys.argv[3], "env": "L6_GATED_ONLY="+shlex.quote(sys.argv[4])+" L6_TAGSFX=g"},open(sys.argv[1],"w"))' "$T/launch/$1.json" "$2" "$O" "$3"; }
dc() { python3 -I "$D" "$@" 2>&1 | tr '\n' ' '; }
ck() { if [[ "$3" =~ $2 ]]; then pass=$((pass+1)); echo "ok   $1"; else fail=$((fail+1)); echo "FAIL $1: want /$2/ got [$3]"; fi; }
ckn() { if [[ "$3" =~ $2 ]]; then fail=$((fail+1)); echo "FAIL $1: must not match /$2/ got [$3]"; else pass=$((pass+1)); echo "ok   $1"; fi; }
# ---- L9 observation 1a/1b/1c (stall shapes)
rec R $H 'T:sampleci-gss[test-support]|( cargo test -p sampleci-gss --features test-support )'; row R running '[]' $H
o=$(dc queue-X-gated-nx.sh gatedG '^T:sampleci-gss\[test-support\]$' $H $O); ck "L1a gated launch while R runs the same test: held back WITH a follow-up" 'FOLLOW -1 R .*SKIPALL' "$o"
o=$(dc --settled R queue-X-gated-nx.sh gatedG '^T:sampleci-gss\[test-support\]$' $H $O); ck "L1a settled while R still runs: PENDING" '^PENDING' "$o"
row R ended '[]' $H
o=$(dc --settled R queue-X-gated-nx.sh gatedG '^T:sampleci-gss\[test-support\]$' $H $O); ck "L1b R died with no step: the follow-up relaunches it" '^KEEPIDX 0 1' "$o"
o=$(dc queue-X-gated-nx.sh gatedG '^T:sampleci-gss\[test-support\]$' $H $O); ck "L1b a new launch after R died runs" '^KEEPIDX 0 1' "$o"
rec S $H 'T:api-full|recipe-v1' 'T:doc|d'; row S running '[[94,"T:api-full"]]' $H
o=$(dc queue-X-l1-rows-run.sh x '' l6wa $H 'T:api-full|recipe-v2'); ck "L1c running row whose T:api-full already ended RED: a fixed re-place (v2) runs" '^KEEPIDX 0 1 2 $' "$o"
o=$(dc queue-X-l1-rows-run.sh x '' l6wb $H 'T:api-full|recipe-v1'); ck "L1c ... and even the identical command is not covered by a red step" '^KEEPIDX 0 1 2 $' "$o"
# ---- L9 observation 2a-2d (evidence shapes)
rec l5hs $H 'T:sample_project-api-named|cargo test -p sample_project-api --test chat_turns_tests'; row l5hs ended '[[0,"T:sample_project-api-named"]]' $H
o=$(dc queue-X-l1-rows-run.sh x '' l5hr $H 'T:sample_project-api-named|cargo test -p sample_project-api --test s1412_batch_api_tests'); ck "L2a family label, different --test list: runs" '^KEEPIDX 0 1 2 $' "$o"
o=$(dc queue-X-l1-rows-run.sh x '' l5hq $H 'T:sample_project-api-named|(  cargo test  -p sample_project-api --test chat_turns_tests )'); ck "L2a control: same test (spaces/parens differ) is dropped" 'DROP T:sample_project-api-named ended-green:l5hs.*SKIPALL' "$o"
rec bvm $H 'T:test-build-vm-queue|env -C .. bash scripts/test-build-vm-queue.sh'; row bvm ended '[[0,"T:test-build-vm-queue"]]' $H
o=$(dc queue-X-l1-rows-run.sh x '' c1 $H 'T:test-build-vm-queue|env -C .. bash scripts/test-build-vm-queue.sh --mutants'); ck "L2b args key: a --mutants run is not dropped by a bare green" '^KEEPIDX 0 1 2 $' "$o"
o=$(dc queue-X-l1-rows-run.sh x '' c2 $H 'T:test-build-vm-queue+self-test|bash x --self-test'); ck "L2c self-test label distinct: runs" '^KEEPIDX 0 1 2 $' "$o"
rec l6oneG $H 'T:sampleci-agent[runner]|env N=1 cargo test -p sampleci-agent --features runner'; row l6oneG ended '[[0,"T:sampleci-agent[runner]"]]' $H
o=$(dc queue-X-gated-nx.sh gatedG2 '^T:sampleci-agent\[runner\]$' $H $O); ck "L2d gated vs lane green under a gated-rows label: dropped (signer credits G: by label)" '^DROP T:sampleci-agent\[runner\] ended-green:l6oneG SKIPALL' "$o"
# ---- v1 cases that must still hold
rec l7xw $H 'T:rustfmt|cargo fmt --all -- --check' 'T:sa-named|cargo test -p sa'; row l7xw ended '[[0,"T:rustfmt"],[0,"T:sa-named"]]' $H
o=$(dc queue-X-l1-rows-run.sh x '' cover1g1281 $H 'T:hc-lib|( cargo test -p hc --lib )' 'T:sa-named|( cargo test -p sa )'); ck "V1 ended green, same test: dropped, the rest kept (g1281 vs l7xw)" 'DROP T:sa-named ended-green:l7xw KEEPIDX 0 1 2 $' "$o"
rec l7xv $H 'T:hc-lib|cargo test -p hc --lib'; row l7xv running '[]' $H
o=$(dc queue-X-l1-rows-run.sh x '' cover2g1281 $H 'T:hc-lib|( cargo test -p hc --lib )'); ck "V2 running, same test, not yet reached: held back with follow-up (g1281 vs running l7xv)" 'DROP T:hc-lib running:l7xv FOLLOW 2 l7xv SKIPALL' "$o"
recg gatedq $H '^T:sampleci-gss\[test-support\]'; row gatedq running '[]' $H
o=$(dc queue-X-l1-rows-run.sh x '' l6one1 $H 'T:sampleci-gss[test-support]|( cargo test -p sampleci-gss --features test-support )' 'T:flutter-analyze|f'); ck "V3 running gated row holds auto-one's gated label (mirror case)" 'running:.*gatedq.*FOLLOW 2 .*KEEPIDX 0 1 3 $' "$o"
o=$(L6_DUPCHECK_FOLLOWUP=1 dc queue-X-l1-rows-run.sh x '' l6one1 $H 'T:hc-lib|( cargo test -p hc --lib )'); ck "V4 a follow-up relaunch is never held back by a running row" '^KEEPIDX 0 1 2 $' "$o"
o=$(dc queue-X-l1-rows-run.sh x '' coverZ $O 'T:sa-named|( cargo test -p sa )'); ck "V5 green at ANOTHER head does not cover" '^KEEPIDX 0 1 2 $' "$o"
o=$(dc queue-X-l1-rows-run.sh x '' crschedi $H 'T:sa-named|( cargo test -p sa )'); ck "V6 cut/scheduled stem untouched" '^KEEPIDX 0 1 2 $' "$o"
o=$(DUPCHECK_DB=$T/none dc queue-X-l1-rows-run.sh x '' coverE $H 'T:sa-named|x'); ckn "V7 unreadable store: no KEEPIDX/SKIPALL (caller launches as given)" '(KEEPIDX|SKIPALL)' "$o"
o=$(dc queue-X-gated-nx.sh gatedN '^T:not-a-gated-label$' $H $O); ck "V8 a gated launch outside gated-rows.tsv keeps all" '^KEEPIDX 0 1' "$o"
o=$(dc queue-X-gated-nx.sh gatedN '^T:(a|b)' $H $O); ck "V9 non-literal regex keeps all" '^KEEPIDX 0 1' "$o"
row RR2 ended '[[1,"T:hc2"]]' $H; rec RR2 $H 'T:hc2|z'
o=$(dc --settled RR2 queue-X-l1-rows-run.sh x '' c $H 'T:hc2|z'); ck "S1 settled: the covering row RAN the step red: nothing relaunched (red stands)" '^SKIPALL' "$o"
# ---- hook + follow-up end to end (stub queue script, L6_SLOT preset, docsonly stubbed)
cp "$SD" "$T/rr/slotdefault.sh"; cp "$D" "$T/rr/dupcheck.py"; cp "$F" "$T/rr/dupcheck-follow.sh"; cp "$SP" "$T/rr/dupcheck-spawn.sh"; cp "$RS" "$T/rr/dupcheck-rescan.sh"; cp "$(dirname "$RS")/dupcheck-journal.sh" "$T/rr/dupcheck-journal.sh"; cp "$(dirname "$RS")/dupcheck-alive.sh" "$T/rr/dupcheck-alive.sh"; printf 'l6_docsonly(){ return 1; }\n' > "$T/rr/docsonly.sh"
printf '#!/bin/bash\n: "${L6_SLOT:=zz}"; export L6_SLOT\n. %s/rr/slotdefault.sh\necho "ARGS $#: $* FU=${L6_DUPCHECK_FOLLOWUP:-0}" | tee -a %s/stub.calls\n' "$T" "$T" > "$T/rr/queue-X-l1-rows-run.sh"
o=$(cd "$T/rr" && bash queue-X-l1-rows-run.sh coverH1 $H 'T:sa-named|( cargo test -p sa )' 'T:keep me|( k )' 2>&1); ck "H1 hook drops the green test, keeps the spaced token" 'ARGS 3: coverH1 [0-9a-f]+ T:keep me\|\( k \) FU=0' "$o"
o=$(cd "$T/rr" && bash queue-X-l1-rows-run.sh coverH2 $H 'T:sa-named|( cargo test -p sa )' 2>&1); rc=$?; ck "H2 nothing left: DUP-NOT-LAUNCHED" 'DUP-NOT-LAUNCHED coverH2 49448be2' "$o"; [ $rc = 3 ] && { pass=$((pass+1)); echo "ok   H2 exit 3"; } || { fail=$((fail+1)); echo "FAIL H2 exit $rc"; }
o=$(cd "$T/rr" && touch DUPCHECK-OFF && bash queue-X-l1-rows-run.sh coverH3 $H 'T:sa-named|( cargo test -p sa )' 2>&1; rm -f DUPCHECK-OFF); ck "H3 rr/DUPCHECK-OFF: launches unchanged" 'ARGS 3:' "$o"
o=$(cd "$T/rr" && DUPCHECK_DB=$T/none bash queue-X-l1-rows-run.sh coverH4 $H 'T:sa-named|x' 2>&1); ck "H4 read error launches unchanged" 'ARGS 3:' "$o"
: > "$T/stub.calls"; rec RF $H 'T:rf-test|cargo test -p rf'; row RF running '[]' $H
o=$(cd "$T/rr" && DUPCHECK_POLL_S=1 bash queue-X-l1-rows-run.sh coverH6 $H 'T:rf-test|( cargo test -p rf )' 'T:other|o' 2>&1); ck "H6 running cover: launch goes ahead without it" 'ARGS 3: coverH6 [0-9a-f]+ T:other\|o FU=0' "$o"
sleep 3; ckn "H6 follow-up waits while RF runs" 'FU=1' "$(cat $T/stub.calls)"
row RF ended '[]' $H   # RF dies before the step
for i in $(seq 1 30); do grep -q 'FU=1' "$T/stub.calls" && break; sleep 1; done
ck "H6 RF ended with no step: follow-up relaunches ONLY the held-back test" 'ARGS 3: coverH6 [0-9a-f]+ T:rf-test\|\( cargo test -p rf \) FU=1' "$(cat $T/stub.calls)"
: > "$T/stub.calls"; rec RG $H 'T:rg-test|cargo test -p rg'; row RG running '[]' $H
o=$(cd "$T/rr" && DUPCHECK_POLL_S=1 bash queue-X-l1-rows-run.sh coverH7 $H 'T:rg-test|( cargo test -p rg )' 2>&1); ck "H7 only test running elsewhere: DUP-NOT-LAUNCHED" 'DUP-NOT-LAUNCHED coverH7' "$o"
row RG ended '[[0,"T:rg-test"]]' $H
for i in $(seq 1 30); do grep -q 'FOLLOW-DONE coverH7' "$T/dc.log" && break; sleep 1; done
ck "H7 RG ran it green: follow-up relaunches nothing" 'FOLLOW-DONE coverH7' "$(cat $T/dc.log)"; ckn "H7 no relaunch" 'coverH7' "$(cat $T/stub.calls)"
ck "H8 log has PARTIAL and SKIPALL lines" 'coverH1 49448be2 PARTIAL T:sa-named ended-green:l7xw' "$(cat $T/dc.log)"

ck "H6b the follower ran as its own user unit" 'follow-up dupfollow-coverH6' "$(cat $T/dc.log)"
ckn "H6c its pending entry is gone after FOLLOW-RELAUNCH" 'coverH6' "$(ls $T/pending 2>/dev/null)"
# ---- H9: kill the follower mid-wait; the re-scan starts it again from the journal and the step still runs
: > "$T/stub.calls"; rec RK $H 'T:rk-test|cargo test -p rk'; row RK running '[]' $H
o=$(cd "$T/rr" && DUPCHECK_POLL_S=1 bash queue-X-l1-rows-run.sh coverH9 $H 'T:rk-test|( cargo test -p rk )' 2>&1); ck "H9 held back (only test running elsewhere)" 'DUP-NOT-LAUNCHED coverH9' "$o"
pf=$(ls $T/pending/coverH9-*.pending 2>/dev/null | head -1); ck "H9 journal entry written" 'coverH9-49448be2-' "$pf"
u=$(sed -n 's/^DCP_UNIT=//p' "$pf"); sleep 2; systemctl --user is-active --quiet "$u" && { pass=$((pass+1)); echo "ok   H9 follower unit $u active"; } || { fail=$((fail+1)); echo "FAIL H9 unit $u not active"; }
systemctl --user kill -s KILL "$u" >/dev/null 2>&1; sleep 2
systemctl --user is-active --quiet "$u" && { fail=$((fail+1)); echo "FAIL H9 unit survived the kill"; } || { pass=$((pass+1)); echo "ok   H9 follower killed"; }
[ -e "$pf" ] && { pass=$((pass+1)); echo "ok   H9 journal entry survives the kill"; } || { fail=$((fail+1)); echo "FAIL H9 entry gone after kill"; }
row RK ended '[]' $H   # the covering row then dies before the step
sleep 3; ckn "H9 nothing relaunched without a re-scan (the follower is dead)" 'coverH9' "$(cat $T/stub.calls)"
DUPCHECK_POLL_S=1 bash "$T/rr/dupcheck-rescan.sh"
ck "H9 re-scan respawns the dead follower" "RESCAN-RESPAWN $(basename "$pf")" "$(cat $T/dc.log)"
for i in $(seq 1 30); do grep -q 'coverH9.*FU=1' "$T/stub.calls" && break; sleep 1; done
ck "H9 ... and the held step is relaunched" 'ARGS 3: coverH9 [0-9a-f]+ T:rk-test\|\( cargo test -p rk \) FU=1' "$(cat $T/stub.calls)"
ckn "H9 journal entry removed" 'coverH9' "$(ls $T/pending 2>/dev/null)"
# ---- H10: an entry older than the orphan age is reported on every scan
mkdir -p $T/pending; printf 'DCP_UNIT=dupfollow-coverH10-x\n' > $T/pending/coverH10-old.pending; touch -d '-5 hours' $T/pending/coverH10-old.pending
DUPCHECK_ORPHAN_S=16200 bash "$T/rr/dupcheck-rescan.sh"; ck "H10 PENDING-OLD logged for a 5 h entry" 'PENDING-OLD coverH10-old.pending' "$(cat $T/dc.log)"
systemctl --user stop dupfollow-coverH10-x >/dev/null 2>&1; rm -f $T/pending/coverH10-old.pending

# ---- H11: a v2 hook (legacy follower call) is journaled and made durable
: > "$T/stub.calls"; rec RL $H 'T:rl-test|cargo test -p rl'; row RL running '[]' $H
( cd "$T/rr" && DUPCHECK_POLL_S=1 bash "$T/rr/dupcheck-follow.sh" RL "$T/rr/queue-X-l1-rows-run.sh" "$T/rr" coverH11 $H 'T:rl-test|( cargo test -p rl )' )
ck "H11 legacy call journaled" 'LEGACY-FOLLOW journaled coverH11-49448be2-' "$(cat $T/dc.log)"
row RL ended '[]' $H
for i in $(seq 1 30); do grep -q 'coverH11.*FU=1' "$T/stub.calls" && break; sleep 1; done
ck "H11 ... and its step is relaunched when RL dies without it" 'ARGS 3: coverH11 [0-9a-f]+ T:rl-test\|\( cargo test -p rl \) FU=1' "$(cat $T/stub.calls)"

# ---- H12: systemd-run fails -> setsid fallback journals DCP_PID/DCP_PSTART; a live fallback is left alone; killed -> re-scan relaunches
: > "$T/stub.calls"; rec RM $H 'T:rm-test|cargo test -p rm'; row RM running '[]' $H
o=$(cd "$T/rr" && DUPCHECK_SYSTEMD_RUN=/bin/false DUPCHECK_POLL_S=1 bash queue-X-l1-rows-run.sh coverH12 $H 'T:rm-test|( cargo test -p rm )' 2>&1); ck "H12 held back" 'DUP-NOT-LAUNCHED coverH12' "$o"
pf=$(ls $T/pending/coverH12-*.pending 2>/dev/null | head -1); ck "H12 fallback logged" 'SPAWN-FALLBACK dupfollow-coverH12' "$(cat $T/dc.log)"
fp=$(sed -n 's/^DCP_PID=//p' "$pf" | tail -1); fs=$(sed -n 's/^DCP_PSTART=//p' "$pf" | tail -1); ck "H12 DCP_PID and DCP_PSTART journaled" '^[0-9]+ [0-9]+$' "$fp $fs"
n0=$(grep -c RESCAN-RESPAWN "$T/dc.log"); DUPCHECK_SYSTEMD_RUN=/bin/false bash "$T/rr/dupcheck-rescan.sh"; n1=$(grep -c RESCAN-RESPAWN "$T/dc.log")
[ "$n0" = "$n1" ] && { pass=$((pass+1)); echo "ok   H12 a live fallback follower is NOT respawned"; } || { fail=$((fail+1)); echo "FAIL H12 live fallback respawned"; }
kill -KILL "$fp" 2>/dev/null; sleep 1; row RM ended '[]' $H
bash "$T/rr/dupcheck-rescan.sh"; ck "H12 dead fallback: re-scan respawns" "RESCAN-RESPAWN $(basename "$pf")" "$(cat $T/dc.log)"
for i in $(seq 1 30); do grep -q 'coverH12.*FU=1' "$T/stub.calls" && break; sleep 1; done
ck "H12 ... and the held step is relaunched" 'ARGS 3: coverH12 [0-9a-f]+ T:rm-test\|\( cargo test -p rm \) FU=1' "$(cat $T/stub.calls)"
# ---- H13: a pid reused by another process never counts as the follower
mkdir -p $T/pending; printf 'DCP_UNIT=dupfollow-coverH13-none\nDCP_PID=%s\nDCP_PSTART=1\n' "$$" > $T/pending/coverH13.pending
( . "$T/rr/dupcheck-alive.sh"; dc_follower_alive $T/pending/coverH13.pending ) && { fail=$((fail+1)); echo "FAIL H13 reused pid counted alive"; } || { pass=$((pass+1)); echo "ok   H13 reused pid (start time differs) is an orphan"; }
printf 'DCP_X=1\n' > $T/pending/coverH13b.pending; ( . "$T/rr/dupcheck-alive.sh"; dc_follower_alive $T/pending/coverH13b.pending ) && { fail=$((fail+1)); echo "FAIL H13 entry with neither counted alive"; } || { pass=$((pass+1)); echo "ok   H13 entry with neither unit nor pid is an orphan"; }
rm -f $T/pending/coverH13*.pending
# ---- H14: two followers on one entry: exactly one relaunch
: > "$T/stub.calls"; rec RN $H 'T:rn-test|cargo test -p rn'; row RN ended '[]' $H
pf=$(cd "$T/rr" && DCP_T0=$(date +%s) bash "$T/rr/dupcheck-journal.sh" RN "$T/rr/queue-X-l1-rows-run.sh" "$T/rr" coverH14 $H 'T:rn-test|( cargo test -p rn )')
( bash "$T/rr/dupcheck-follow.sh" --pending "$pf" & bash "$T/rr/dupcheck-follow.sh" --pending "$pf" & wait ) 2>/dev/null
ck "H14 exactly one relaunch" '^1$' "$(grep -c 'coverH14' $T/stub.calls)"
echo "PASS $pass FAIL $fail"; [ $fail = 0 ]
