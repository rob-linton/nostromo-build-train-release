def step(n,cmd,bar,raw,red=None):
    t=(f'echo "PASSED=$n bar={bar}"; [ "$n" -ge {bar} ] || r=1; exit $r )' if red is None else f'f=$(grep -aE "^test result:" $R | grep -oE "[0-9]+ failed" | awk "{{s+=\\$1}} END {{print s+0}}"); echo "RED-EXPECTED passed=$n failed=$f want {bar}/{red}"; [ "$n" = {bar} ] && [ "$f" = {red} ] )')
    return (f'T:{n}|( D=$HOME/review_lane/raw/named; mkdir -p $D; R=$D/{raw}.out; @TL@ {cmd} > $R 2>&1; r=$?; echo "RAW=$R rc=$r"; '
 "grep -aE '^ *Running |^test result:|^error|SELF-SKIP|OPT-IN|^test .*(FAILED|ignored)$|^    [a-z0-9_:]+$' $R | cut -c1-200 | sort -u | head -n 80; grep -aE -A8 'panicked at' $R | cut -c1-320 | head -n 90; n=$(grep -aE '^test result:' $R | grep -oE '[0-9]+ passed' | awk '{s+=$1} END {print s+0}'); "+t)
P='cargo test --locked --no-fail-fast'; E='-- --test-threads=1'
fmt='T:rustfmt|( cargo fmt --check -p sample_storage-api -p sample_project-db -p sample_project-storage )'
g=[fmt,step('s3-public-bucket',f'{P} -p sample_storage-api --test pr_2026_12_16_s3_anon_lake_material_tests {E}',7,'ls3g-anon-37bfe859'),
 step('s3-raw-column-label',f'{P} -p sample_storage-api --test pr_2026_11_07_raw_lake_column_label_anon_tests {E}',1,'ls3g-raw-37bfe859'),
 step('s3-events-recheck',f'{P} -p sample_storage-api --test pr_2026_10_12_secfix_s3_events_recheck_tests {E}',7,'ls3g-events-37bfe859'),
 step('s3-metrics',f'{P} -p sample_storage-api --lib metrics {E}',1,'ls3g-metrics-37bfe859'),
 step('lake-lib',f'{P} -p sample_project-db -p sample_project-storage --lib lake_ {E}',2,'ls3g-lake-37bfe859')]
open('/tmp/lane_six/s-ls3g.txt','w').write('\n'.join(g)+'\n')
open('/tmp/lane_six/s-ls3r.txt','w').write(step('s3-public-bucket-red-expected',f'{P} -p sample_storage-api --test pr_2026_12_16_s3_anon_lake_material_tests {E}',0,'ls3r-anon-7869d2aa',7)+'\n')
