#!/bin/bash
# L6 1 Dec (XO interims-hot order 1): cut-33 pre-proof at a main tip. The full sample_project-api suite (CI's full feature set)
# through nextest-lanes --slots 80 --fresh test (file_copy clone strategy from #85094's scripts) on RAM PG 127.0.0.12,
# then every backend sampleci-* crate the same way (sampleci-inference serial: L6_NX_EXCLUDE ruling), plus sampleci-* doctests.
# Full logs stay on the host in ~/review_lane/raw/cut33pp/<sha8>-<step>.out; the step prints the sorted FAIL lines + Summary.
# L6 2 Dec 18:3xZ: a step ends with (exit $l6r), never exit: the RAM-PG cap wrapper runs a capped step in a { } group,
# so a bare exit ended the whole run after the api step (cut33pp-3dca208e, intpp-02f3bf03: sampleci steps NOT RUN). L6_PP_SKIP_API=1
# runs the sampleci steps only (a follow-up at a sha whose api leg already ran). Backup .bak-exit.
# L6 12 Dec (zlfloor v3; observer MUST-FIX): the sampleci-inference-serial step runs with --features inference-engine,test-license-injection
# (the gated-rows.tsv sampleci-inference row's pair): without it, tests/zero_leak_harness.rs and
# tests/pr_2026_07_05_provenance_envelope_zero_leak_e2e.rs (#![cfg(feature = "inference-engine")]) compiled to empty binaries and
# "ran 0 tests" (crapi5d7e-7a5e22c4 hinf.out); test-license-injection is what the release-profile licence signing in
# tests/common/licence.rs and pr_2026_10_15_inference_licence_gate_tests need. In plain English: run the zero-leak tests, not skip them.
# usage: L6_SLOT=<x> queue-X-cut33pp.sh SCRATCH_SHA40   (scratch = main tip + #85094's 3 harness files, nothing else)
(
set -u; cd /var/tmp/example-lane/rr
H=${1:?sha}; [ ${#H} = 40 ] || { echo NEED-FULL-SHA; exit 2; }
( . ./slot${L6_SLOT:?slot}-q.sh; P="$P|^test result|panicked|FAILED|^error|STEPSECS|Summary \\[|^ *(FAIL|SIGSEGV|SIGABRT|TIMEOUT) \\["
eval "$(declare -f q | sed 's/head -n 40/head -n 6000/; s/grep -E -A4/grep -E -A2/; s/tail -n 8/tail -n 12/')"; L6_NEED=150; L6_CAP=${L6_CAP:-320}
# L6 12 Dec (XO minute 12:2xZ, disk mid-row; STAGED): the row starts the DISK-MIDROW watcher (rr/l6-diskmid.snip) right after
# its start guard: one line in the row log when host free falls under L6_MIDROW_FLOOR (500G); it never stops the row.
eval "$(declare -f q | sed 's#after clean; exit 3; }"#after clean; exit 3; }; l6dmF=${L6_MIDROW_FLOOR:-500}; l6dmtag=$tag; $(cat /var/tmp/example-lane/rr/l6-diskmid.snip)"#')"
APIF="s3,azure,iceberg,s3-api,datalake-engine,block_compression_zstd,test-license-injection,dev-mock-storage,monoio-storage,provenance-topology,test-hooks,e2e-test-aids,test-harness"
HP=""; for c in $(git -C /home/reviewer/src/sample_project6 ls-tree --name-only $H backend/crates/ | sed "s#backend/crates/##" | grep -E "^sampleci-" | grep -vx sampleci-inference); do HP="$HP -p $c"; done; [ -n "$HP" ] || { echo "ERROR no sampleci crates at ${H:0:8}"; exit 2; }
S=${H:0:8}; D='$HOME/review_lane/raw/'${L6_PPTAG:-cut33pp}
NXR() { # label, output name, nextest args: run, keep the full log on the host, print FAIL lines + Summary
 echo "$1|mkdir -p $D; R=$D/$S-$2.out; l6t0=\$(date +%s); SAMPLECI_TEST_PG_HOST=127.0.0.12 ../scripts/nextest-lanes.sh --slots ${L6_PP_SLOTS:-80} --fresh test -- --locked $3 --no-fail-fast > \$R 2>&1; l6r=\$?; echo STEPSECS=\$(( \$(date +%s)-l6t0 )) RAW=\$R; grep -E '^ *(FAIL|SIGSEGV|SIGABRT|TIMEOUT) \\[' \$R | sed -E 's/\\[[^]]*\\]//' | sort -u; grep -E 'Summary \\[|^error' \$R | tail -n 5; (exit \$l6r)"; }
# L6 13 Dec (XO 17:4xZ #86058 FOLD, one build per head): L6_PP_EXTRA_FILE=<step file> (one "T:<label>|<cmd>" per line) appends those
# steps to this row after sampleci-doc, so R1 and a PR's other test steps share ONE row. Unset (every existing caller) = no change.
PPX=(); [ -z "${L6_PP_EXTRA_FILE:-}" ] || { [ -r "$L6_PP_EXTRA_FILE" ] && mapfile -t PPX < <(grep -E "^T:[^|]+\|" "$L6_PP_EXTRA_FILE") && [ ${#PPX[@]} -gt 0 ] || { echo "ERROR L6_PP_EXTRA_FILE $L6_PP_EXTRA_FILE unreadable or holds no T: step"; exit 2; }; PPX=("${PPX[@]//@TL@/$TL}"); }   # @TL@ = the slot lane wrapper, as rows-run expands it
# L6 13 Dec (XO ruling 3, W1 golden re-recorded under the shipped set, #86424; before window 1 carries it to main): when the
# tripwire file at THIS sha names cluster-mode in its //! header (the F14 golden), api-full leaves that one binary out (nextest
# filterset, every other binary as before) and one T:w1-tripwire-f14 step runs it under APIF plus cluster-mode. A sha with the old
# F13 golden gets exactly the old row. In plain English: the tripwire runs under the set its golden was recorded with.
TWB=pr_2026_12_08_w1_off_is_main_tripwire_tests; TWX=""; TWS=()
if git -C /home/reviewer/src/sample_project6 show "$H:backend/crates/sample_project-api/tests/$TWB.rs" 2>/dev/null | grep -qE '^//!.*cluster-mode'; then
  TWX=" -E 'not binary(=$TWB)'"
  # L6 13 Dec (L2 #86058 rc=94): at a folded sha (tests/fold/groups.tsv) the stem is a module inside an api_NN program, so nextest
  # refuses a binary() filter naming it; exclude the stem's tests by name instead (same tests ci.yml drops from the fold map).
  git -C /home/reviewer/src/sample_project6 cat-file -e "$H:backend/crates/sample_project-api/tests/fold/groups.tsv" 2>/dev/null && TWX=" -E 'not test(/^$TWB::/)'"
  TWS=("T:w1-tripwire-f14|mkdir -p $D; R=$D/$S-w1f14.out; SAMPLECI_TEST_PG_HOST=127.0.0.12 $TL cargo test --locked --no-fail-fast -p sample_project-api --features $APIF,cluster-mode --test $TWB -- --test-threads=1 > \$R 2>&1; l6r=\$?; grep -E '^test .* FAILED|^test result|panicked' \$R | head -n 60; (exit \$l6r)")
fi
API_STEP="$(NXR T:api-full api "-p sample_project-api --features $APIF$TWX")"; [ -n "${L6_PP_ONLY_API:-}" ] && { TWS=(); PPX=(); }; [ -n "${L6_PP_SKIP_API:-}" ] && { API_STEP="T:api-skipped|echo API-STEP-SKIPPED L6_PP_SKIP_API: the api leg ran in an earlier row at this sha"; TWS=(); }
. "${L6_FOLD_TX_SH:-/var/tmp/example-lane/rr/fold-translate.sh}" && l6_fold_wrap_q || { echo "ERROR: fold translator (fold-translate.sh) missing or no q(); nothing launched"; exit 2; }   # L6 13 Dec (XO ruling): q translates `cargo test -p sample_project-api --test <stem>` at a fold sha (FOLD-TX), sets L6_KEEP_X for fold markers, refuses = ERROR, no launch; pre-fold: byte-identical
OTH=( "$(NXR T:sampleci-nx sampleci "$HP")"
  "T:sampleci-inference-serial|mkdir -p $D; R=$D/$S-hinf.out; SAMPLECI_TEST_PG_HOST=127.0.0.12 $TL cargo test --locked -p sampleci-inference --features inference-engine,test-license-injection --no-fail-fast > \$R 2>&1; l6r=\$?; grep -E '^test .* FAILED|^test result|panicked' \$R | head -n 60; (exit \$l6r)"
  "T:sampleci-doc|mkdir -p $D; R=$D/$S-hdoc.out; SAMPLECI_TEST_PG_HOST=127.0.0.12 $TL cargo test --locked $HP -p sampleci-inference --doc > \$R 2>&1; l6r=\$?; grep -E 'FAILED|^test result: FAILED|^error' \$R | head -n 60; grep -c '^test result: ok' \$R; (exit \$l6r)" )
[ -n "${L6_PP_ONLY_API:-}" ] && OTH=()   # L6 13 Dec: L6_PP_ONLY_API=1 = the api-full step alone (re-place after a recipe fault; the other steps credit from the first row)
[ -z "${L6_PP_SKIP_API:-}" ] && ( f=${L6_APIFULL_STAMP:-/var/tmp/example-lane/rr/lintcut/state/apifull-starts.log}; flock 8; g=${L6_APIFULL_GAP_S:-600}; l=$(tail -n 1 "$f" 2>/dev/null | cut -d' ' -f1); w=0; [[ "$l" =~ ^[0-9]+$ ]] && w=$(( l + g - $(date +%s) )); [ $w -gt $g ] && w=$g; [ $w -gt 0 ] && sleep $w || w=0; echo "$(date +%s) $(date -u +%FT%TZ) ${L6_PPTAG:-cut33pp}${L6_TAGSFX:-}-$S waited=${w}s" >> "$f" ) 8>>"${L6_APIFULL_STAMP:-/var/tmp/example-lane/rr/lintcut/state/apifull-starts.log}"   # L6 13 Dec (XO + observer): never start two api-full rows within the same 10 minutes; the lock is held only inside this subshell (no fd reaches the detached row)
q ${L6_PPTAG:-cut33pp}${L6_TAGSFX:-}-$S-${L6_SLOT} $H \
 "$API_STEP" "${TWS[@]}" \
 "${OTH[@]}" "${PPX[@]}"
) 2>&1 | grep -E 'DETACHED-LAUNCH|ERROR|Error|^FOLD-TX'
)
