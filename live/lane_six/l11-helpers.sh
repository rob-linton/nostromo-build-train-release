g () 
{ 
    printf '%s|( D=$HOME/review_lane/raw/named; mkdir -p $D; R=$D/%s-%s.out; SAMPLECI_TEST_REQUIRE_PREREQS=1 @TL@ cargo test --locked --no-fail-fast %s -- --test-threads=1 %s > $R 2>&1; r=$?; echo "RAW=$R rc=$r"; grep -aE '"'"'^ *Running |^error|^test .*FAILED$|^test result:|SELF-SKIP'"'"' $R | cut -c1-260 | sort -u | head -n 24; grep -aE -A10 '"'"'panicked at'"'"' $R | cut -c1-400 | head -n 30; n=$(grep -aE '"'"'^test result:'"'"' $R | grep -oE '"'"'[0-9]+ passed'"'"' | awk '"'"'{s+=$1} END {print s+0}'"'"'); echo "PASSED=$n bar=%s"; [ "$n" -ge %s ] || r=1; exit $r )\n' "$1" "$3" "$2" "$4" "$5" "$6" "$6"
}
lint () 
{ 
    printf '%s|( cargo clippy --locked %s --all-targets -- -D warnings > /tmp/l6cl.$$ 2>&1; r=$?; tail -n 20 /tmp/l6cl.$$; echo "-- errors"; grep -E "^(error|warning)|^ *--> " /tmp/l6cl.$$ | head -n 40; rm -f /tmp/l6cl.$$; exit $r )\n' "$1" "$2"
}
