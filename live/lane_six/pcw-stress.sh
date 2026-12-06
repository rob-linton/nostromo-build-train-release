BIN=$(cargo test --locked -p sampleci-inference --features inference-engine,test-license-injection --test pr_2026_10_06_cbr_prompt_classifier_tests --no-run --message-format=json 2>/dev/null | jq -r 'select(.executable != null and .target.name == "pr_2026_10_06_cbr_prompt_classifier_tests") | .executable' | tail -n 1)
C=$(taskset -pc $$ | sed 's/.*: //' | cut -d, -f1 | cut -d- -f1)
echo "STRESS core=$C bin=$BIN"
for i in 1 2 3 4 5 6 7; do timeout 240 taskset -c "$C" sh -c 'while :; do :; done' & done
timeout 600 taskset -c "$C" "$BIN" --test-threads=1; rc=$?
wait; echo "PCW-STRESS rc=$rc"; exit $rc
