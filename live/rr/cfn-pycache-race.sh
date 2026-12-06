#!/bin/bash
# race.sh <with|without>: run the cfn gate and test-cluster-software.sh concurrently in one tree, as the train2 gate step does.
cd "$(dirname "$0")/repo" || exit 9
rm -rf deploy/cloudformation/tests/__pycache__
if [ "$1" = with ]; then export PYTHONDONTWRITEBYTECODE=1; else unset PYTHONDONTWRITEBYTECODE; fi
( timeout 280 bash scripts/check-cfn-template-tests.sh > ../cfn-$1.log 2>&1; echo "cfn_rc=$?" > ../cfn-$1.rc ) &
c=$!
sleep 3   # the cfn gate has set its stamp; cluster-software now runs inside its window
for i in 1 2 3; do bash scripts/test-cluster-software.sh > ../cs-$1-$i.log 2>&1; echo "cs_run_$i rc=$?"; done
wait $c; cat ../cfn-$1.rc; grep "CFN-TESTS VERDICT" ../cfn-$1.log | cut -c1-260
echo "pycache_after: $(ls deploy/cloudformation/tests/__pycache__ 2>/dev/null | tr '\n' ' ')"
