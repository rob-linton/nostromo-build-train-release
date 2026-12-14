W=~/gatearm/wt-l9-embedwarm; S=/tmp/l9-prove3-sel.json; cd $W || exit 2
printf '%s' '{"gates":[{"key":"scripts/check-sampleci-embed-tests.sh","script":"scripts/check-sampleci-embed-tests.sh","args":[]},{"key":"scripts/test-monitoring-vector-targets.sh","script":"scripts/test-monitoring-vector-targets.sh","args":[]},{"key":"scripts/check-cfn-template-tests.sh","script":"scripts/check-cfn-template-tests.sh","args":[]}]}' > $S
export NOSTROMO_CARGO_LOCK=/tmp/l9-prove3-cargo.lock
python3 /var/tmp/l6-docsgate-exec-par.py $W $S ~/l9-prove3-par.json > ~/l9-prove3-par.out 2>&1
python3 /var/tmp/l6-docsgate-exec.py $W $S ~/l9-prove3-ser.json > ~/l9-prove3-ser.out 2>&1
echo DONE >> ~/l9-prove3-ser.out
