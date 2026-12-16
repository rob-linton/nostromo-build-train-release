import sys
R=sys.argv[1]; H="191ca86221ddec7e591f75ae5170175c553d286c"; G="5d1176f091f6ae905187395374053d4966666f95"; K="0ffcfac962d5624164796686ff2d6cbe07adae29"
SHOW=r'''grep -aE '^ *Running |^test .*(FAILED|ignored)$|^test result:|^error|^ *--> |SELF-SKIP|OPT-IN' $R | cut -c1-240 | head -n 60; grep -aE -A8 'panicked at' $R | cut -c1-320 | head -n 60; '''
def step(label,stem,sha,cmd,after): return f"T:{label}|( D=$HOME/review_lane/raw/named; mkdir -p $D; R=$D/{stem}-{label}-{sha[:8]}.out; {cmd} > $R 2>&1; r=$?; echo \"RAW=$R rc=$r\"; {SHOW}{after} )"
def ok(names): return "".join(f"grep -aqE '^test ([a-z0-9_]+::)*{n} \\.\\.\\. ok$' $R || {{ echo MISSING={n}; r=1; }}; " for n in names)
def red(names): return "m=0; "+"".join(f"grep -aqE '^test ([a-z0-9_]+::)*{n} \\.\\.\\. FAILED$' $R || {{ echo NOT-RED={n}; m=1; }}; " for n in names)+"echo \"PASSED=$(grep -acE '^test .*\\.\\.\\. ok$' $R) FAILED=$(grep -acE '^test .*\\.\\.\\. FAILED$' $R)\"; "
def cnt(n): return f"n=$(grep -aE '^test result:' $R | grep -oE '[0-9]+ passed' | awk '{{s+=$1}} END {{print s+0}}'); echo \"PASSED=$n bar={n}\"; [ \"$n\" -ge {n} ] || r=1; "
clip=lambda c,f: f"cargo clippy --locked --no-deps -p {c} --features {f} --all-targets -- -D warnings"
t3=["a_failed_lookup_leaves_the_rule_as_it_was","a_name_that_never_resolved_opens_nothing_until_it_does","a_failed_lookup_does_not_hold_back_another_engine"]
sr=["a_turn_the_built_in_engine_finds_too_long_is_asked_once_more_sized_for_it","a_second_refusal_ends_the_turn_and_says_why","a_turn_only_the_built_in_engine_serves_is_small_from_its_first_call","an_agent_run_is_never_shortened_for_the_built_in_engine","a_level_whose_built_in_engine_is_not_running_says_the_assistant_is_not_set_up"]
r16="r16_a_conversation_turn_falls_back_to_the_built_in_engine_and_a_work_or_agent_run_never_does"
ig="@TL@ cargo test --locked --no-fail-fast -p sample_project-api --lib -- inference_egress:: --test-threads=1"
dt="@TL@ cargo test --locked --no-fail-fast -p sampleci-inference --features inference-engine --test pr_2026_10_08_delegated_token_refused_tests -- --test-threads=1"
w=lambda f,l: open("/tmp/lane_six/"+f,"w").write("\n".join(l)+"\n")
w("s-l4ig.txt",["T:rustfmt|cargo fmt --all -- --check",step("sample_project-api-inference-egress","l4ig",G,ig,cnt(11)+ok(t3)+"exit $r")])
w("s-l4ir.txt",[step("inference-egress-red-expected","l4ir",K,ig,red(t3)+"[ $m = 0 ] && { echo EXPECTED-RED-SEEN; exit 0; }; echo EXPECTED-RED-MISSING; exit 1")])
w("s-l3fb.txt",["T:rustfmt|cargo fmt --all -- --check",
 step("sampleci-agent-clippy","l3fb",H,clip("sampleci-agent","runner,pg"),"exit $r"),
 step("sampleci-inference-clippy","l3fb",H,clip("sampleci-inference","inference-engine"),"exit $r"),
 step("sampleci-agent-fallback","l3fb",H,"@TL@ cargo test --locked --no-fail-fast -p sampleci-agent --features runner --lib --test small_round_drift --test pr_2026_12_16_chat_turn_small_round_tests -- --test-threads=1",cnt(200)+ok(sr+["the_word_lists_are_the_browsers","the_budget_is_the_engines"])+"s=$(grep -acE '^test small_round::.*\\.\\.\\. ok$' $R); echo \"SMALL-ROUND-LIB=$s bar=7\"; [ $s = 7 ] || r=1; exit $r"),
 step("sampleci-inference-delegated","l3fb",H,dt,cnt(25)+ok([r16])+"exit $r")])
w("s-l3fr.txt",[step("agent-small-round-red","l3fr",R,"@TL@ cargo test --locked --no-fail-fast -p sampleci-agent --features runner --test pr_2026_12_16_chat_turn_small_round_tests -- --test-threads=1","grep -aqE '^test a_turn_the_built_in_engine_finds_too_long.*FAILED$' $R && { echo EXPECTED-RED-SEEN; exit 0; }; echo EXPECTED-RED-MISSING; exit 1"),
 step("inference-delegated-red","l3fr",R,dt,red([r16])+"[ $m = 0 ] && { echo EXPECTED-RED-SEEN; exit 0; }; echo EXPECTED-RED-MISSING; exit 1")])
