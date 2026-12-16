import sys
s=sys.argv[1]; g=s[:8]
def st(lab,cmd,out,bar,lane="@TL@ "):
    return "T:%s|( D=$HOME/review_lane/raw/named; mkdir -p $D; R=$D/%s-%s.out; export SAMPLECI_TEST_REQUIRE_PREREQS=1; %s%s > $R 2>&1; r=$?; echo \"RAW=$R rc=$r\"; grep -aE '^ *Running |^error|^test .*(FAILED|ignored)$|^test result:|SELF-SKIP|OPT-IN' $R | cut -c1-240 | head -n 120; grep -aE -A10 'panicked at' $R | cut -c1-400 | head -n 120; n=$(grep -aE '^test result:' $R | grep -oE '[0-9]+ passed' | awk '{s+=$1} END {print s+0}'); echo \"PASSED=$n bar=%d\"; [ \"$n\" -ge %d ] || r=1; exit $r )"%(lab,out,g,lane,cmd,bar,bar)
conv=open('/tmp/lane_six/s-llmj.txt').read().strip().replace('5b090845',g)
up=open('/tmp/lane_six/s-ll20b.txt').read().strip().split('\n')[2].replace('5b090845',g).replace('binary(=pr_2026_12_08_notification_type_check_upgrade_order_tests)','binary(/migration|upgrade/)')
A=["T:rustfmt-workspace|cargo fmt --all -- --check",
   st('sampleci-inference-whole','cargo test --locked --no-fail-fast -p sampleci-inference --features inference-engine,test-license-injection -- --test-threads=1','l11w-inf',41)]
B=[st('old-chat-migration','cargo test --locked --no-fail-fast -p sample_project-db --test pr_2026_12_16_old_chat_records_migration_tests -- --test-threads=1','l11w-mig',6), up,
   "T:lint-db-inference|( D=$HOME/review_lane/raw/named; R=$D/l11w-lint-%s.out; cargo clippy --locked --keep-going -p sample_project-db -p sampleci-inference --features sampleci-inference/inference-engine,sampleci-inference/test-license-injection --all-targets -- -D warnings > $R 2>&1; r=$?; echo \"RAW=$R rc=$r\"; grep -aE -A8 '^error' $R | cut -c1-220 | head -n 60; tail -n 2 $R | cut -c1-200; exit $r )"%g]
C=[conv]
for n,x in (('a',A),('b',B),('c',C)): open(f'/tmp/lane_six/s-l11w{n}.txt','w').write('\n'.join(x)+'\n')
print('ok',g)
