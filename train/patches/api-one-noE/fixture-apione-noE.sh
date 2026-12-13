#!/usr/bin/env bash
# fixture-apione-noE.sh [<api-one.sh>]: the APIFULL probe counts a matching nextest-lanes run only with no -E / --filter-expr.
# Default target: the installed rr/lintcut/api-one.sh. Offline (synthetic ps lines; a garbage probe for the busy case). L6 13 Dec.
set -u
S=${1:-/var/tmp/example-lane/rr/lintcut/api-one.sh}
AWKC=$(python3 - "$S" <<'PY'
import sys
s=open(sys.argv[1]).read(); q="'\"'\"'"
line=[l for l in s.splitlines() if 'APIFULL n=' in l and 'awk' in l][0]
body=line.split("awk "+q,1)[1]; end='print "APIFULL n=" n+0}'
print(body[:body.index(end)+len(end)])
PY
)
fails=0; T=$(mktemp)
ck() { local name=$1 want=$2 got; got=$(awk "$AWKC" "$T" 2>&1); if [ "$got" = "APIFULL n=$want" ]; then echo "PASS $name ($got)"; else echo "FAIL $name (got $got want n=$want)"; fails=$((fails+1)); fi; }
P='bash ../scripts/nextest-lanes.sh'
printf '%s\n' "200 1 $P --slots 1 --fresh test -- --locked -p sample_project-api --features t -E binary(=api_19) & test(/^x::/)" "201 200 $P --slots 1 --fresh test -- --locked -p sample_project-api --features t -E binary(=api_19) & test(/^x::/)" "210 1 $P --slots 4 --fresh test -- --locked -p sample_project-api --features t -E (binary(=a) & test(=b))" "220 1 $P --slots 6 --fresh test -- -p sample_project-api --features t -E binary(=c)" > $T; ck "named -E steps at slots 1/4/6, with a child" 0
printf '%s\n' "100 1 $P --slots 8 --fresh test -- --locked --no-fail-fast -p sample_project-api --features s3" "101 100 $P --slots 8 --fresh test -- --locked --no-fail-fast -p sample_project-api --features s3" > $T; ck "one unfiltered api-full at slots 8 with its child" 1
printf '%s\n' "100 1 $P --slots 40 --fresh test -- --locked -p sample_project-api --features s3" > $T; ck "one unfiltered api-full at slots 40" 1
printf '%s\n' "100 1 $P --slots 40 --fresh test -- --locked -p sample_project-api --features s3" "101 100 $P --slots 40 --fresh test -- --locked -p sample_project-api --features s3" "150 1 $P --slots 80 --fresh test -- --locked -p sample_project-api --features s3" "151 150 $P --slots 80 --fresh test -- --locked -p sample_project-api --features s3" > $T; ck "two api-fulls with children" 2
printf '%s\n' "300 1 $P --slots 12 -- --locked -p sample_project-api --features x" > $T; ck "gated-variant row" 0
printf '%s\n' "310 1 $P --slots 4 --fresh test -- --locked -p sample_project-api --features x --filter-expr binary(=a)" > $T; ck "--filter-expr step" 0
printf '%s\n' "400 1 $P --slots 6 --fresh test -- --locked -p sample_storage-api" > $T; ck "sample_storage-api run" 0
D=$(mktemp -d); out=$(API_ONE_STATE_DIR=$D/st API_ONE_LOG=$D/log API_ONE_POLL_S=1 API_ONE_CEILING_S=3 API_ONE_PROBE_CMD='echo garbage' API_ONE_DB=/nonexistent API_ONE_SETTLE_S=1 timeout 30 bash "$S" cra5int 0000000000000000000000000000000000000000 2>&1)
if echo "$out" | grep -qE 'probe failed .* read as busy'; then echo "PASS probe failure reads busy (then CEILING)"; else echo "FAIL probe failure"; fails=$((fails+1)); fi
rm -rf "$D" "$T"; echo "FIXTURE fails=$fails"; [ $fails = 0 ]
