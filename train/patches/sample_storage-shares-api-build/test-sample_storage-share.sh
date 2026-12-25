#!/bin/bash
# Fixture (A269): bash test-sample_storage-share.sh   A scratch git repo stands for the product; the signer half reads the live autosign-l9.py (read-only).
D=$(cd "$(dirname "$0")" && pwd); T=$(mktemp -d); trap 'rm -rf "$T"' EXIT; ok=0; bad=0
chk() { if [ "$2" = "$3" ]; then ok=$((ok+1)); echo "ok   $1"; else bad=$((bad+1)); echo "FAIL $1"; echo "  got  $2"; echo "  want $3"; fi; }
git init -q "$T/g"; cd "$T/g" || exit 2; mkdir -p backend/crates/{sample_storage-api,sample_project-api}/tests; A=backend/crates/sample_project-api
touch backend/crates/sample_storage-api/tests/{s3_one_tests,s3_two_tests,both_tests,prog_tests,dir_tests}.rs $A/tests/{api_one_tests,both_tests}.rs; mkdir $A/tests/dir_tests; touch $A/tests/dir_tests/main.rs
printf '[package]\nname = "sample_project-api"\n[[test]]\nname = "prog_tests"\n' > $A/Cargo.toml
git add -A; git -c user.name=t -c user.email=t@t commit -qm t; H=$(git rev-parse HEAD); git rm -q $A/Cargo.toml; git -c user.name=t -c user.email=t@t commit -qm t2; H2=$(git rev-parse HEAD)
export L6_FOLD_GIT=$T/g L6_SDS_OFF=$T/off; . "$D/sample_storage-share.sh"
API='T:sample_project-api-named|( ../scripts/nextest-lanes.sh --slots 1 -- --locked -p sample_project-api --test api_01 --no-fail-fast )'
S() { echo "T:sample_storage-api-named|( @TL@ --aof-redis cargo test --locked --no-fail-fast -p sample_storage-api $1 -- --test-threads=1 )"; }
run() { l6_sample_storage_share "$@" 2> /dev/null; echo "$L6_SDS_STEP"; }
s=$(S '--test s3_one_tests --test s3_two_tests'); w=${s/ -p sample_storage-api / -p sample_project-api -p sample_storage-api }
chk "beside the API step: both packages named" "$(run $H "$s" "$API" "$s")" "$w"
chk "without --aof-redis too" "$(run $H "${s/ --aof-redis/}" "$API" "$s")" "${w/ --aof-redis/}"
chk "no API step in the row: unchanged" "$(run $H "$s" "$s" 'T:rustfmt|cargo fmt')" "$s"
chk "the API step has features: unchanged" "$(run $H "$s" "${API/ --test/ --features s3 --test}" "$s")" "$s"
chk "only sample_project-api-verify beside: unchanged" "$(run $H "$s" "${API/sample_project-api --test/sample_project-api-verify --test}" "$s")" "$s"
for c in both_tests:'a file of both crates' prog_tests:'a program of sample_project-api' dir_tests:'a folder test of sample_project-api' nowhere:'a file that does not exist'; do x=$(S "--test s3_one_tests --test ${c%%:*}"); chk "${c#*:}: unchanged" "$(run $H "$x" "$API" "$x")" "$x"; done
x="${s/ --test/ --features test-hooks --test}"; chk "sample_storage features: unchanged" "$(run $H "$x" "$API" "$x")" "$x"
x="${s/ -- --test-threads=1/ -- some_filter --test-threads=1}"; chk "any other shape: unchanged" "$(run $H "$x" "$API" "$x")" "$x"
x="${s/ )/ && true )}"; chk "a second command: unchanged" "$(run $H "$x" "$API" "$x")" "$x"
chk "Cargo.toml cannot be read: unchanged" "$(run $H2 "$s" "$API" "$s")" "$s"
chk "unknown commit: unchanged" "$(run 0000000000000000000000000000000000000000 "$s" "$API" "$s")" "$s"
touch "$T/off"; chk "SAMPLE_STORAGE-SHARE-OFF: unchanged" "$(run $H "$s" "$API" "$s")" "$s"
chk "the launcher calls it once, after the fold translator" "$(grep -c 'l6_sample_storage_share "\$H" "\$s" "\$@"; s=\$L6_SDS_STEP' "$D/queue-X-l1-rows-run.sh")" 1
# the signer: old and new command must read the same for sample_storage-api and give sample_project-api nothing
out=$(cd "$T" && OLD="${s#*|}" NEW="${w#*|}" timeout 100 python3 - <<'P' 2>&1
import importlib.util,os,sys
sys.argv=['x']; sys.dont_write_bytecode=True
sp=importlib.util.spec_from_file_location('sg',os.environ.get('SIGNER','/var/tmp/lane-nine/autosign-l9.py')); m=importlib.util.module_from_spec(sp); sp.loader.exec_module(m)
o,n=os.environ['OLD'],os.environ['NEW']; U='backend/crates/sample_storage-api'
print('named same', m.named_tests(o)==m.named_tests(n))
def ft(c): return [(m.fg_targets(d,U,'sample_storage-api') is not None, d['tests'], d['feats'], d['bad'], d['anytest'], d['nodef']) for d in m.fg_invocations(c)]
print('features read same', ft(o)==ft(n) and len(ft(n))==1)
new={'T:sample_storage-api-named':(0,'r.log',0)}; logs={'r.log':{'steps':[('T:sample_storage-api-named',0)],'tc':{'T:sample_storage-api-named':{'keys':{'tests/s3_one_tests.rs':3,'tests/s3_two_tests.rs':2},'tot':5}},'ub':{'T:sample_storage-api-named':{'tests/s3_one_tests.rs':3}}}}
for c in (o,n): print('named test credited', m.docs_reader_credit([('sample_storage-api','s3_one_tests')],new,logs,lambda f,l:c)[0]==[])
print('API test not credited', m.docs_reader_credit([('sample_project-api','api_one_tests')],new,logs,lambda f,l:n)[1]==[])
b2u={m._tnorm('tests/s3_one_tests.rs'):{U}}
print('unit sample_storage-api credited', m.t_unit_tested(U,'crate',logs,b2u,{})[0]); print('unit sample_project-api not credited', not m.t_unit_tested('backend/crates/sample_project-api','crate',logs,b2u,{})[0])
P
); while read -r l; do chk "signer: ${l% *}" "${l##* }" True; done <<< "$out"
echo "$ok ok, $bad failed"; [ $bad = 0 ]
