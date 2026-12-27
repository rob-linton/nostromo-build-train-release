#!/bin/bash
# fixture.sh <launcher>: builds the steps with the launcher's own loop, launches nothing. CC=<folder made by install-cloud-cli.sh>, WT=<checkout of #90962's head>
set -u; L=$(readlink -f "$1"); CC=$(readlink -f "$CC"); WT=$(readlink -f "$WT"); D=$(dirname "$(readlink -f "$0")"); T=$(mktemp -d); ok=0; bad=0; N=cloud-cli-aws2.31.35-az2.90.0
t(){ if [ "$2" = "$3" ]; then ok=$((ok+1)); echo "ok   $1"; else bad=$((bad+1)); echo "BAD  $1: got [$2] want [$3]"; fi; }
steps(){ ( cd $T; G=$2 H=b3840a0fff8397ed300923d44c671460f7aa87ae TP=fx L6NB_PRE= L6NB_POST= l6tlb= l6tlc= l6se= pw=; export L6_GATE_MAIN_COPY=0 L6_RCC_GH=/bin/false; . <(sed -n '/^A=(); for g in \$G; do/,/^done$/p' "$1"); printf '%s\n' "${A[@]}" ) 2>$T/err; }
O="scripts/check-tests-lane.sh scripts/check-vector-wire-conformance.sh scripts/check-sampleci-mcp-confinement.sh scripts/test-monitoring-vector-targets.sh scripts/check-security-scan.sh scripts/test-build-update-iso.sh scripts/train-host-ec2.sh+--self-test scripts/check-day1-model-pack.sh scripts/test-secrets-gate.sh deploy/cloudformation/tests/release-source-test.sh deploy/cloudformation/tests/userdata-fetch-optional-test.sh deploy/azure/tests/server-count-test.py"
steps $D/base.sh "$O" >$T/o1; steps $L "$O" >$T/o2; t "the harness built every other step" "$(grep -c '^T:' $T/o1)" 12; t "every other gate's step text is byte-identical" "$(cmp $T/o1 $T/o2 >/dev/null && echo same)" same
r(){ # <case> <gate>: run the step's own text with /home/builduser/opt replaced by $T/<case>
  local S Y=$T/sys; [ $1 = shadow ] && Y=$T/sysaws; S=$(steps $L $2); S=${S#*|}; S=${S//\/usr\/local\/sbin:\/usr\/local\/bin:\/usr\/sbin:\/usr\/bin:\/sbin:\/bin/$Y}; S=${S//\/usr\/local\/sbin \/usr\/local\/bin \/usr\/sbin \/usr\/bin \/sbin \/bin/$Y}; mkdir -p $T/h; ( cd $3/backend; HOME=$T/h bash -c "${S//\/home\/builder\/opt/$T/$1}" ) >$T/$1.out 2>&1; echo $?; }
# the build machine has no aws or az of its own; this machine may: a system folder without them ($T/sys), and one with a foreign aws ($T/sysaws)
mkdir $T/sys; for d in /usr/bin /usr/sbin; do for f in $d/*; do b=${f##*/}; case $b in aws|az) ;; *) [ -e $T/sys/$b ] || ln -s $f $T/sys/$b;; esac; done; done; cp -a $T/sys $T/sysaws; ln -s /usr/bin/true $T/sysaws/aws
mkdir -p $T/stub/backend; for k in cloudformation azure; do mkdir -p $T/stub/deploy/$k/tests; printf 'echo "USED $(command -v aws) $(command -v az) $(command -v strace)"\n' > $T/stub/deploy/$k/tests/deploy-lane-refusal-test.sh; done
mkdir $T/good; cp -a $CC $T/good/$N; mkdir $T/byte; cp -a $CC $T/byte/$N; chmod u+w $T/byte/$N/aws-dist/awscli/data/ac.index; printf x >> $T/byte/$N/aws-dist/awscli/data/ac.index
mkdir $T/link; cp -a $CC $T/link/$N; chmod u+w $T/link/$N/bin; ln -sfn /usr/bin/true $T/link/$N/bin/aws; mkdir $T/extra; cp -a $CC $T/extra/$N; chmod u+w $T/extra/$N/bin; printf '#!/bin/sh\n' > $T/extra/$N/bin/strace; chmod +x $T/extra/$N/bin/strace; mkdir $T/none
for k in cloudformation azure; do g=deploy/$k/tests/deploy-lane-refusal-test.sh
  t "$k: the command is the one literal form" "$(steps $L $g | grep -oF "PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin:/home/builduser/opt/$N/bin bash ../$g > " | wc -l)" 1
  t "$k: the word PATH stands once, in the command (the signer refuses it anywhere else)" "$(steps $L $g | grep -oE '\bPATH\b' | wc -l) $(steps $L $g | grep -cE 'REAL_AWS|REAL_AZ|STUB_|TD_CONFIRM|SAMPLECI_EVX_HOOK')" "1 0"
  t "$k: the pinned folder: rc 0" "$(r good $g $T/stub)" 0; t "$k:   both names resolve to it" "$(grep -c "USED $T/good/$N/bin/aws $T/good/$N/bin/az $T/sys/strace" $T/good.out)" 1
  for c in byte link extra none; do t "$k: $c: the step is red" "$(r $c $g $T/stub)" 1; t "$k:   $c: the test did not run, and it says RED" "$(grep -c USED $T/$c.out) $(grep -c 'L6-CLOUD-CLI RED' $T/$c.out)" "0 1"; done; done
for k in cloudformation azure; do g=deploy/$k/tests/deploy-lane-refusal-test.sh; mkdir -p $T/shadow; [ -e $T/shadow/$N ] || cp -a $CC $T/shadow/$N
  t "$k: a system aws in front: red though the folder is right" "$(r shadow $g $T/stub) $(grep -c 'RED .*sha256=db1b93f8.*system-copy=.*/sysaws/aws:' $T/shadow.out)" "1 1"
  t "$k: the REAL test at #90962's head: rc" "$(r good $g $WT)" 0; t "$k:   its real-program lines (the signer wants 2)" "$(grep -E '^ +ok +REAL CLI: ' $T/good.out | sort -u | wc -l)" 2
  grep -E "L6-CLOUD-CLI|^deploy-lane|GATEEV-VERDICT|SKIP" $T/good.out | cut -c1-200; done
for c in byte link extra; do t "$c was red for its hash alone (the names were right)" "$(grep -cE "RED .*sha256=[0-9a-f]{64} system-copy=none" $T/$c.out)" 1; done
echo "FIXTURE ok=$ok bad=$bad"; chmod -R u+w "$T"; rm -rf "${T:?}"; [ $bad = 0 ]
