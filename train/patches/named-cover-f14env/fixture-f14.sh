#!/bin/bash
# fixture for named-cover.py's W1 tripwire F14 feature set (L6 13 Dec, XO INT RED #20). usage: fixture-f14.sh <named-cover.py under test> <reference named-cover.py>
N=$1; R=$2; C=/home/reviewer/src/sample_project6; pass=0; fail=0; ok(){ echo "PASS $1"; pass=$((pass+1)); }; no(){ echo "FAIL $1 :: $2"; fail=$((fail+1)); }
W=a80a7473488c92c99d901e922824a862bcb53ec9
s=$(python3 -I $N 16058 $W origin/main --clone $C 2>/dev/null | grep '^T:sample_project-api-w1-tripwire-f14-named|')
[ -n "$s" ] && ok "f1 W1 c7692a97 has a tripwire-f14-named step" || no f1 "no step"
f=$(grep -oE -- '--features [^ ]+' <<<"$s" | cut -d' ' -f2 | tr ',' '\n' | sort | tr '\n' ',')
want=$(printf '%s\n' s3 azure iceberg s3-api datalake-engine block_compression_zstd test-license-injection dev-mock-storage monoio-storage provenance-topology test-hooks e2e-test-aids test-harness cluster-mode | sort | tr '\n' ',')
[ "$f" = "$want" ] && ok "f2 features = ci.yml job FEATURES (13) + cluster-mode" || no f2 "got $f"
grep -q -- '--test pr_2026_12_08_w1_off_is_main_tripwire_tests' <<<"$s" && ok "f3 same --test" || no f3 "$s"
for x in "16468 645ef4a6bada2b2f49f72d24c18de2689ccb7d22 refs/l2sim/int-now" "15478 b243d95896f1 refs/l2sim/int-now" "16448 053bf103e7c77d8a814606ff7e9ecb3762aee37b origin/main"; do set -- $x; H=$(git -C $C rev-parse $2 2>/dev/null)
  [ "$(python3 -I $N $1 $H $3 --clone $C 2>/dev/null)" = "$(python3 -I $R $1 $H $3 --clone $C 2>/dev/null)" ] && ok "r$1 output identical to reference" || no "r$1" "differs"; done
echo "FIXTURE pass=$pass fail=$fail"
