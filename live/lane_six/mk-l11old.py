H="05a054b9a433310b41b6cb9dba405453a6651228"; K="8e62ec5e30f134d77d1d8e4c38464d297c46dda5"
E="s16_2_a_turn_starts_at_the_level_its_history_raised_it_to"
def st(label,stem,sha,t,after):
    return (f"T:{label}|( D=$HOME/review_lane/raw/named; mkdir -p $D; R=$D/{stem}-{t}-{sha[:8]}.out; @TL@ cargo test --locked --no-fail-fast -p sampleci-agent --features runner,pg --test {t} -- s16_2_ --test-threads=1 > $R 2>&1; r=$?; echo \"RAW=$R rc=$r\"; "
     "grep -aE '^ *Running |^test .*(ok|FAILED|ignored)$|^test result:|^error|^ *--> |SELF-SKIP|OPT-IN' $R | cut -c1-220 | head -n 50; grep -aE -A8 'panicked at' $R | cut -c1-320 | head -n 60; "
     "p=$(grep -acE '^test .*\\.\\.\\. ok$' $R); f=$(grep -acE '^test .*\\.\\.\\. FAILED$' $R); echo \"PASSED=$p FAILED=$f\"; "+after+" )")
open("/tmp/lane_six/s-llog.txt","w").write("\n".join(["T:rustfmt|cargo fmt --all -- --check",
  st("sampleci-agent-control-pg-s162","llog",H,"control_pg","[ $r = 0 ] && [ $p = 13 ]"),
  st("sampleci-agent-engine-s162","llog",H,"engine",f"[ $r = 0 ] && [ $p = 1 ] && grep -aqE '^test {E} \\.\\.\\. ok$' $R")])+"\n")
open("/tmp/lane_six/s-llor.txt","w").write("\n".join([
  st("control-pg-red-expected","llor",K,"control_pg","[ $p = 7 ] && [ $f = 5 ] && { echo EXPECTED-RED-SEEN; exit 0; }; echo EXPECTED-RED-DIFFERS; exit 1"),
  st("engine-red-expected","llor",K,"engine","[ $f = 1 ] && [ $p = 0 ] && { echo EXPECTED-RED-SEEN; exit 0; }; echo EXPECTED-RED-DIFFERS; exit 1")])+"\n")
