F="s3,azure,iceberg,s3-api,datalake-engine,block_compression_zstd,test-license-injection,dev-mock-storage,monoio-storage,provenance-topology,test-hooks,e2e-test-aids,test-harness"
S="pr_2026_12_27_a_leaver_is_switched_off_with_the_purge_tests"
def st(lab,sha8,stem,i,cmd):
    return f"T:{lab}|( D=$HOME/review_lane/raw/named; mkdir -p $D; R=$(mktemp -p $D {sha8}-{stem}-{i}-XXXXXX.out) || exit 2; ( {cmd} ) > $R 2>&1; r=$?; echo RAW=$R; grep -aE '^test .*(ok|FAILED)$|^test result|panicked at|HARNESS|FOLD-ZERO|^error' $R | cut -c1-260 | tail -n 40; (exit $r) )"
A=f'../scripts/test-lane.sh ../scripts/api-fold-ci-run.sh --features "{F}" --stems "{S}"'
C=f'../scripts/test-lane.sh cargo test -p sample_project-api --features "{F}" --test api_12 -- "{S}::the_last_local" --test-threads=1'
open('s-l9DB-6019adbf.txt','w').write("\n".join([st('api12-row-a-whole-file-in-one-lane','6019adbf','l9DB',0,A),st('api12-row-b-without-the-test-before-it','6019adbf','l9DB',1,A+' --libtest "--skip a_purge_on_a_person_who_stays_active"'),st('api12-row-c-alone','6019adbf','l9DB',2,C)])+"\n")
open('s-l9DC-bb8f1cc4.txt','w').write("\n".join([st('api12-row-d-whole-file-in-one-lane','bb8f1cc4','l9DC',0,A),st('api12-row-e-alone','bb8f1cc4','l9DC',1,C)])+"\n")
