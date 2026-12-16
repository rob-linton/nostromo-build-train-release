#!/bin/bash
# azure-gated-row.sh (L6, 8 Dec 2026; DRAFT for the observer: the hard-fail harness of the gated row
# sample_project-storage[azurite-test-endpoint]; l6azr-run.sh 3c2d74b8 plus one change: it runs the cargo command it is GIVEN
# (so the row keeps its literal `cargo test ... --features ... --test ...` for the signer's FEATURE-GATE and vacuity reads);
# with no arguments it runs the same built-in command as l6azr-run.sh). Run from backend/ inside a train row.
# Stands up Azurite 3.37.0 (user space, ~/opt/azurite-3.37.0) over HTTPS with --oauth basic and a loopback Entra token
# stand-in, both on 127.0.0.1 only and on ports checked free first; runs the two sample_project-storage Azure test binaries
# with --nocapture; stops both processes and shows their PIDs gone. RED when: the emulator is not installed, a listener
# does not answer, any test opts out ("OPT-IN:" or the azure_integration skip line), 0 tests ran, or cargo fails.
# The OPT-IN count excludes prereq.rs's own unit test, which opts in on the sentinel SAMPLECI_PREREQ_UNIT_TEST_* on purpose
# (l6azr2-d242226b-c false positive, 7 Dec 23:30Z). The step ENDS with the kept evidence (the row runner keeps only the
# last 40 lines): AZR start/bind/container lines, every test line of both binaries, Azurite's non-2xx request lines.
set -u
AZ=$HOME/opt/azurite-3.37.0; TLS=$HOME/opt/azurite-tls; NODEBIN=$HOME/opt/node-v24.22.3/bin
SI=$HOME/opt/azurite-standin/token-standin.py
TENANT=00000000-0000-4000-8000-146478052498
# Union compile path (queue-X-l9union.sh:33 turns the row's `cargo test` into `cargo check --tests`): compile only, so no
# emulator and no endpoint are needed; run it straight through (pilot review HIGH, 8 Dec).
if [ "${1:-}" = cargo ] && [ "${2:-}" = check ]; then echo "AZR-PASSTHROUGH compile-only: $*"; exec "$@"; fi
echo "AZR-HOST $(hostname) $(date -u +%TZ) cwd=$(pwd)"
for f in "$AZ/node_modules/.bin/azurite-blob" "$TLS/ca.pem" "$TLS/cert.pem" "$TLS/key.pem" "$SI" "$NODEBIN/node"; do
  [ -e "$f" ] || { echo "AZURITE-NOT-INSTALLED missing $f"; exit 1; }; done
echo "AZR-LOCK $(sha256sum "$AZ/package-lock.json" | cut -c1-64)"
free_port() { local p; for p in $(seq "$1" "$2"); do ss -ltnH "( sport = :$p )" | grep -q . || { echo "$p"; return 0; }; done; return 1; }
P1=$(free_port 10500 10549) || { echo "AZR-NO-FREE-PORT 10500-10549"; exit 1; }
P2=$(free_port 10550 10599) || { echo "AZR-NO-FREE-PORT 10550-10599"; exit 1; }
W=$(mktemp -d "$HOME/opt/azurite-standin/run.XXXXXX"); chmod 700 "$W"
APID=; TPID=; EV=()
ev() { echo "$1"; EV+=("$1"); }
stop_all() {
  local p
  for p in $APID $TPID; do kill -TERM "$p" 2>/dev/null; done
  for _ in 1 2 3 4 5 6 7 8 9 10; do kill -0 $APID $TPID 2>/dev/null || break; sleep 1; done
  for p in $APID $TPID; do kill -0 "$p" 2>/dev/null && kill -KILL "$p" 2>/dev/null; done
  sleep 1
  for p in $APID $TPID; do kill -0 "$p" 2>/dev/null && echo "AZR-PID-STILL-ALIVE $p" || echo "AZR-PID-GONE $p"; done
  ss -ltnH "( sport = :$P1 or sport = :$P2 )" | grep -q . && echo "AZR-PORT-STILL-BOUND $P1/$P2" || echo "AZR-PORTS-FREED $P1 $P2"
  rm -rf "$W"
}
trap stop_all EXIT
# No --location: Azurite 3.37.0 refuses it with --inMemoryPersistence (l6azr-d242226b-y, 7 Dec 23:22Z); it runs from $W instead.
( cd "$W" && PATH=$NODEBIN:$PATH exec "$AZ/node_modules/.bin/azurite-blob" --blobHost 127.0.0.1 --blobPort "$P1" --oauth basic \
  --cert "$TLS/cert.pem" --key "$TLS/key.pem" --skipApiVersionCheck --loose --inMemoryPersistence --extentMemoryLimit 1024 ) \
  > "$W/azurite.log" 2>&1 &
APID=$!
python3 -I "$SI" "$P2" "$TLS/cert.pem" "$TLS/key.pem" > "$W/standin.log" 2>&1 &
TPID=$!
ev "AZR-STARTED azurite pid=$APID port=$P1 standin pid=$TPID port=$P2"
ok=0; for _ in $(seq 1 30); do
  a=$(curl -s -m 15 -o /dev/null -w '%{http_code}' --cacert "$TLS/ca.pem" "https://127.0.0.1:$P1/devstoreaccount1?comp=list")
  t=$(curl -s -m 15 -o /dev/null -w '%{http_code}' --cacert "$TLS/ca.pem" "https://127.0.0.1:$P2/")
  [ "$a" != 000 ] && [ "$t" != 000 ] && { ok=1; break; }; sleep 1; done
[ $ok = 1 ] || { echo "AZR-LISTENER-DOWN azurite=$a standin=$t"; tail -n 5 "$W/azurite.log" "$W/standin.log"; exit 1; }
ev "AZR-LISTENING azurite=$a (no token) standin=$t (GET)"
while read -r b; do ev "AZR-BIND $b"; done < <(ss -ltnpH "( sport = :$P1 or sport = :$P2 )" | awk '{print $4}')
TOK=$(curl -s -m 15 --cacert "$TLS/ca.pem" -d grant_type=client_credentials -d client_id=dummy-client \
  --data-urlencode scope=https://storage.azure.com/.default -d client_secret=dummy-secret \
  "https://127.0.0.1:$P2/$TENANT/oauth2/v2.0/token" | python3 -I -c 'import json,sys; print(json.load(sys.stdin)["access_token"])')
for c in sampleci-node-files sample_project-azure-it; do
  ev "AZR-CONTAINER $c http=$(curl -s -m 15 -o /dev/null -w '%{http_code}' --cacert "$TLS/ca.pem" -X PUT \
    -H "Authorization: Bearer $TOK" -H 'x-ms-version: 2025-01-05' "https://127.0.0.1:$P1/devstoreaccount1/$c?restype=container")"
done
unset TOK
OUT=$W/cargo.out
if [ $# -gt 0 ]; then CMD=("$@"); else CMD=(cargo test --locked -p sample_project-storage --features azurite-test-endpoint \
  --test pr_2026_11_09_azurite_oauth_primary_ops_tests --test azure_integration --no-fail-fast); fi
[ "${CMD[0]}" = cargo ] && [ "${CMD[1]:-}" = test ] || { echo "AZR-REFUSE: the given command is not cargo test: ${CMD[*]}"; exit 1; }
TAIL=(-- --test-threads=1 --nocapture); for x in "${CMD[@]}"; do [ "$x" = -- ] && TAIL=(--nocapture); done
ev "AZR-CMD ${CMD[*]} ${TAIL[*]}"
env TEST_AZURITE_BLOB_ENDPOINT="https://127.0.0.1:$P1/devstoreaccount1" \
    TEST_AZURE_BLOB_ENDPOINT="https://127.0.0.1:$P1/devstoreaccount1" \
    AZURE_TENANT_ID=$TENANT AZURE_CLIENT_ID=dummy-client AZURE_CLIENT_SECRET=dummy-secret \
    AZURE_AUTHORITY_HOST="https://127.0.0.1:$P2" SSL_CERT_FILE="$TLS/ca.pem" \
  timeout 2400 "${CMD[@]}" "${TAIL[@]}" 2>&1 | tee "$OUT"
rc=${PIPESTATUS[0]}
optin=$(grep 'OPT-IN:' "$OUT" | grep -vc 'SAMPLECI_PREREQ_UNIT_TEST_'); skip=$(grep -c 'skipping Azure integration test' "$OUT")
ran=$(grep -E '^test result:' "$OUT" | awk '{s+=$4} END{print s+0}')
awk '/^test result:/{print "AZR-TEST " $0; next} /^test /{if (t!="") print "AZR-TEST " t; t=$0; if ($NF=="ok"||$NF=="FAILED"||$NF=="ignored") {print "AZR-TEST " t; t=""}; next} t!="" && ($0=="ok"||$0=="FAILED") {print "AZR-TEST " t " => " $0; t=""} END{if (t!="") print "AZR-TEST " t}' "$OUT" > "$W/tests.txt"
# Green needs each named LIVE test's own "ok" (XO 8 Dec: a green with 0 Azure tests is the failure this row exists to stop).
REQ=(); for x in "${CMD[@]}"; do case "$x" in
  azure_integration) REQ+=(test_azure_get_chunk_stream_roundtrip test_azure_list_chunks test_azure_delete_version
    test_azure_blob_not_found_maps_to_chunk_not_found test_azure_large_chunk test_azure_concurrent_operations);;
  pr_2026_11_09_azurite_oauth_primary_ops_tests) REQ+=(every_primary_store_call_works_through_the_azure_adapter_over_https_oauth
    a_token_for_another_audience_gets_no_read_and_no_write);; esac; done
MISS=(); for n in "${REQ[@]}"; do grep -qE "^AZR-TEST test $n \.\.\. (.* => )?ok$" "$W/tests.txt" || MISS+=("$n"); done; missing=${#MISS[@]}
echo "==== AZR-EVIDENCE (kept tail) ===="
for l in "${EV[@]}"; do echo "$l"; done
grep -v "prereq::tests::" "$W/tests.txt" | cut -c1-230
grep -E '" [3-5][0-9][0-9] ' "$W/azurite.log" | sed -E 's/^127\.0\.0\.1 - - \[[^]]*\] //; s#/devstoreaccount1/([a-z-]+)/[^ ]*#/\1/<key>#' | sort | uniq -c | sed 's/^ */AZR-NON2XX x/' | head -n 12
for n in "${MISS[@]}"; do echo "AZURE-LIVE-TEST-MISSING $n"; done
echo "AZR-STANDIN-ISSUED $(grep -c 'TOKEN-STANDIN issued' "$W/standin.log") refused=$(grep -c 'TOKEN-STANDIN refused' "$W/standin.log")"
echo "AZR-SUMMARY cargo_rc=$rc passed_total=$ran optin_lines=$optin skip_lines=$skip live_required=${#REQ[@]} live_missing=$missing"
[ "$rc" = 0 ] && [ "$optin" = 0 ] && [ "$skip" = 0 ] && [ "$ran" -gt 0 ] && [ "${#REQ[@]}" -gt 0 ] && [ "$missing" = 0 ] && { echo "AZR-GREEN"; exit 0; }
echo "AZR-RED"; exit 1
