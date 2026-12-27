#!/bin/bash
# fixture.sh <launcher>: builds the gate steps with the launcher's own loop, launches nothing. Needs: GL=<real 8.30.1>, WT=<checkout of #90827's head>
set -u; L=$(readlink -f "$1"); GL=$(readlink -f "$GL"); WT=$(readlink -f "$WT"); D=$(dirname "$(readlink -f "$0")"); T=$(mktemp -d); ok=0; bad=0
t(){ if [ "$2" = "$3" ]; then ok=$((ok+1)); echo "ok   $1"; else bad=$((bad+1)); echo "BAD  $1: got [$2] want [$3]"; fi; }
steps(){ ( cd $T; G=$2 H=0f268df11eff487980f66f4f87e573f58e53fe23 TP=fx L6NB_PRE= L6NB_POST= l6tlb= l6tlc= l6se= pw=; l6se=; export L6_GATE_MAIN_COPY=0 L6_RCC_GH=/bin/false; . <(sed -n '/^A=(); for g in \$G; do/,/^done$/p' "$1"); printf '%s\n' "${A[@]}" ) 2>$T/err; }
O="scripts/check-tests-lane.sh scripts/check-tests-lane.sh+--self-test scripts/check-vector-wire-conformance.sh scripts/check-sampleci-mcp-confinement.sh scripts/test-monitoring-vector-targets.sh scripts/check-security-scan.sh scripts/test-build-update-iso.sh scripts/train-host-ec2.sh+--self-test scripts/check-day1-model-pack.sh scripts/check-audit-writes-counted.py deploy/x/test-secrets-gate.sh scripts/test-secrets-gate-other.sh"
steps $D/base.sh "$O" >$T/o1; steps $L "$O" >$T/o2; t "the harness built every other step" "$(grep -c '^T:' $T/o1)" 12
t "every other gate's step text is byte-identical" "$(cmp $T/o1 $T/o2 >/dev/null && echo same)" same
S=$(steps $L scripts/test-secrets-gate.sh); S=${S#*|}; t "the command is the one literal form" "$(grep -oE 'PATH=/home/builduser/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin bash \.\./scripts/test-secrets-gate\.sh > ' <<<"$S" | wc -l)" 1
run(){ mkdir -p $T/$1/home $T/$1/r/backend $T/$1/r/scripts; printf 'echo USED $(command -v gitleaks)\necho ran > %s/ran\nexit 0\n' $T/$1 > $T/$1/r/scripts/test-secrets-gate.sh; ( cd $T/$1/r/backend; HOME=$T/$1/home bash -c "${S//\/home\/builder\/bin/$T/$1/bin}" ) > $T/$1/out 2>&1; echo $?; }
mkdir -p $T/{a,b,c,d}/bin; cp $GL $T/a/bin/gitleaks; cp $GL $T/b/bin/gitleaks; printf x >> $T/b/bin/gitleaks; printf '#!/bin/sh\necho 8.30.1\n' > $T/d/bin/gitleaks; chmod +x $T/*/bin/gitleaks
t "the pinned program: rc 0" "$(run a)" 0; t "  the gate used it" "$(grep -c "USED $T/a/bin/gitleaks" $T/a/out)" 1; t "  path, version, sha256 printed before the gate" "$(grep -nE 'L6-GITLEAKS-BIN path=.* version=8.30.1 sha256=5b734c3c.* match|USED' $T/a/out | cut -d: -f2 | cut -c1-4 | tr '\n' ' ')" "L6-G USED "
t "one byte more: the step is red" "$(run b)" 1; t "  and the gate did not run" "$([ -e $T/b/ran ] || echo no)" no
t "no program there: red, no fallback" "$(run c)" 1; t "  and the gate did not run" "$([ -e $T/c/ran ] || echo no)" no
t "another program that says 8.30.1: red" "$(run d)" 1; t "  and it says RED with its sha256" "$(grep -c 'L6-GITLEAKS-BIN RED .*version=not asked' $T/d/out)" 1
mkdir -p $T/e/home $T/e/bin; cp $GL $T/e/bin/gitleaks; ( cd $WT/backend; HOME=$T/e/home timeout 100 bash -c "${S//\/home\/builder\/bin/$T/e/bin}" ) > $T/e/out 2>&1; t "the real gate at #90827's head with the real program: rc" "$?" 0; grep -E 'SECRETS-GATE-TEST|EXAMPLE|GATEEV-VERDICT|GATEEV-STRICT' $T/e/out | cut -c1-200
echo "FIXTURE ok=$ok bad=$bad"; rm -rf "${T:?}"; [ $bad = 0 ]
