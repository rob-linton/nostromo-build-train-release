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
# L6 13 Dec (observer ruling, Captain-delegated, via XO 19:1xZ; install-first): the four scheduled suites (L6_PPTAG
# crapi4h|crapisched|crapischedi|cra5int) run nextest at --slots 40; PR, W1, sync and hand api-full rows stay at 80. An explicit
# L6_PP_SLOTS in the caller still wins. In plain English: the timed whole-suite runs take half the test lanes, so PR rows keep room.
# L6 14 Dec (optimiser via XO, observer YES; install-first): EVERY api-full tag now defaults to --slots 40 (PR, W1, sync, hand
# and the four scheduled suites alike). An explicit L6_PP_SLOTS in the caller still wins; the serial tail stays --slots 1 with its
# count check. Revert to 80 if the bars break. No 32-lane trial until the next 4 api-full rows at 40 are read.
: "${L6_PP_SLOTS:=40}"   # PP-SLOTS-40 (was PP-SLOTS-SCHED: 40 only for crapi4h|crapisched|crapischedi|cra5int)
NXR() { # label, output name, nextest args: run, keep the full log on the host, print FAIL lines + Summary
 echo "$1|mkdir -p $D; R=$D/$S-$2.out; l6t0=\$(date +%s); SAMPLECI_TEST_PG_HOST=127.0.0.12 ../scripts/nextest-lanes.sh --slots ${L6_PP_SLOTS:-80} --fresh test -- --locked $3 --no-fail-fast > \$R 2>&1; l6r=\$?; echo STEPSECS=\$(( \$(date +%s)-l6t0 )) RAW=\$R; grep -E '^ *(FAIL|SIGSEGV|SIGABRT|TIMEOUT) \\[' \$R | sed -E 's/\\[[^]]*\\]//' | sort -u; grep -E 'Summary \\[|^error' \$R | tail -n 5; (exit \$l6r)"; }
# L6 13 Dec (XO 17:4xZ #86058 FOLD, one build per head): L6_PP_EXTRA_FILE=<step file> (one "T:<label>|<cmd>" per line) appends those
# steps to this row after sampleci-doc, so R1 and a PR's other test steps share ONE row. Unset (every existing caller) = no change.
PPX=(); [ -z "${L6_PP_EXTRA_FILE:-}" ] || { [ -r "$L6_PP_EXTRA_FILE" ] && mapfile -t PPX < <(grep -E "^T:[^|]+\|" "$L6_PP_EXTRA_FILE") && [ ${#PPX[@]} -gt 0 ] || { echo "ERROR L6_PP_EXTRA_FILE $L6_PP_EXTRA_FILE unreadable or holds no T: step"; exit 2; }; l6pp=(); for l6s in "${PPX[@]}"; do case "$l6s" in *api-fold-ci-run.sh*) l6pp+=("${l6s//@TL@/env FOLD_FRESH_DB=1 $TL}");; *) l6pp+=("${l6s//@TL@/$TL}");; esac; done; PPX=("${l6pp[@]}"); }   # @TL@ = the slot lane wrapper, as rows-run expands it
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
  # L6 15 Dec (fold audit): the extract carries ^ *Running so the translator adds ^=== fold stem | and its marker reaches the row log at a fold sha (was FOLD-TX-NOMARK: no signer credit).
  TWS=("T:w1-tripwire-f14|mkdir -p $D; R=$D/$S-w1f14.out; SAMPLECI_TEST_PG_HOST=127.0.0.12 $TL cargo test --locked --no-fail-fast -p sample_project-api --features $APIF,cluster-mode --test $TWB -- --test-threads=1 > \$R 2>&1; l6r=\$?; grep -E '^ *Running |^test .* FAILED|^test result|panicked' \$R | head -n 60; (exit \$l6r)")
fi
API_STEP="$(NXR T:api-full api "-p sample_project-api --features $APIF$TWX")"; [ -n "${L6_PP_ONLY_API:-}" ] && { TWS=(); PPX=(); }; [ -n "${L6_PP_SKIP_API:-}" ] && { API_STEP="T:api-skipped|echo API-STEP-SKIPPED L6_PP_SKIP_API: the api leg ran in an earlier row at this sha"; TWS=(); }
# >>> SERIAL-TAIL. L6 13 Dec (XO YES, serial tail; install-first, observer reviews after).
# rr/serial-tail-tests.txt (L6_SERIAL_TAIL_LIST overrides) names sample_project-api tests that go red under the parallel api-full
# pass and pass alone (wall-clock bars; evidence per line in the file). It is read HERE, on the dev box, when the row is built:
# the row runs on the build host from a command string, and rr/ is not on that host, so the names go into the string (and so into
# the row's launch record). When the list holds tests: T:api-full leaves them out with a nextest filterset (combined with the
# tripwire filter above, if any, in ONE -E, because two -E options are OR-ed), and the step T:api-full-serial-tail runs right
# after it: those tests once, serially (nextest-lanes --slots 1 --fresh test), whatever the parallel pass did. The tail then
# checks with `cargo nextest list` (the step's full filter) that parallel + tail = every test, that the tail ran exactly the
# listed tests, and that each listed name exists; any miss, a red tail or a tail of 0 tests makes the tail step non-zero, with
# one SERIAL-TAIL line saying why. A red parallel pass stays on T:api-full only (L6 decision Q3; the tail prints an informational
# PARALLEL-RED line). Its full log is raw/<tag>/<sha8>-api-serial-tail.out, which the graders' raw/<tag>/<sha8>-*.out read
# (baseline grade, zero-leak floor) picks up with the api log. Last line: "SERIAL-TAIL n=<tests run> secs=<tail wall> rc=<tail rc>"
# (the 24 h tail-minutes count). A malformed list line = one "SERIAL-TAIL LIST-MALFORMED <file>:<line> <text> (ERROR ...)" line,
# nothing launched (L6 decision Q4: fail-closed). An empty or missing list = the old row, byte for byte (STS stays empty, P and API_STEP are untouched).
# In plain English: a few timing-sensitive tests run alone at the end of the api suite, once, and still count.
STL=${L6_SERIAL_TAIL_LIST:-/var/tmp/example-lane/rr/serial-tail-tests.txt}; STN=(); STS=()
if [ -r "$STL" ]; then
  l6ln=0; while IFS= read -r lane_six || [ -n "$lane_six" ]; do l6ln=$((l6ln+1)); read -r l6n l6h l6f l6p l6b <<< "$lane_six"
    case "$l6n" in ''|'#'*) continue;; esac
    # L6 13 Dec (L6 decision Q4): fail-closed, with one line naming the file, line number and text (it carries "ERROR", so the
    # launchers' DETACHED-LAUNCH|ERROR filter shows it)
    [[ "$l6n" =~ ^api_[a-z0-9_]+::[a-z0-9_]+::[a-z0-9_]+$ ]] && [[ "$l6h" =~ ^[0-9a-f]{40}$ ]] && [ -n "$l6f" ] && [ -n "$l6p" ] && [ -n "$l6b" ] \
      || { echo "SERIAL-TAIL LIST-MALFORMED $STL:$l6ln ${lane_six:0:160} (ERROR: want <api_NN>::<stem>::<test> <sha40> <load-fail row> <serial-pass row> <bar>; nothing launched)"; exit 2; }
    case " ${STN[*]} " in *" $l6n "*) ;; *) STN+=("$l6n");; esac
  done < "$STL"
fi
if [ ${#STN[@]} -gt 0 ] && [ -z "${L6_PP_SKIP_API:-}" ]; then
  # at a fold sha nextest names a test "<stem>::<test>" inside program api_NN (matched by name, so a regrouped stem still runs);
  # before the fold the stem is its own binary
  l6sf=0; git -C /home/reviewer/src/sample_project6 cat-file -e "$H:backend/crates/sample_project-api/tests/fold/groups.tsv" 2>/dev/null && l6sf=1
  STE=""; STK=""
  for l6n in "${STN[@]}"; do l6g=${l6n%%::*}; l6sx=${l6n#*::}; l6st=${l6sx%%::*}; l6t=${l6sx#*::}
    if [ $l6sf = 1 ]; then STE="${STE:+$STE | }test(=$l6st::$l6t)"; STK="$STK '$l6g||$l6st::$l6t'"
    else STE="${STE:+$STE | }(binary(=$l6st) & test(=$l6t))"; STK="$STK '$l6g|$l6st|$l6t'"; fi
  done
  BX=""; if [ -n "$TWX" ]; then BX=${TWX#" -E '"}; BX=${BX%"'"}; [ " -E '$BX'" = "$TWX" ] || { echo "ERROR serial-tail: tripwire filter '$TWX' is not one -E '<expr>'; nothing launched"; exit 2; }; fi
  if [ -n "$BX" ]; then PXE="($BX) & not ($STE)"; TXE="($BX) & ($STE)"; LXE=" -E '$BX'"; else PXE="not ($STE)"; TXE="$STE"; LXE=""; fi
  API_STEP="$(NXR T:api-full api "-p sample_project-api --features $APIF -E '$PXE'")"
  P="$P|^SERIAL-TAIL"
  # The tail step as it runs on the host (one line: the template lines are joined with a space). @X@ = filled in here.
  read -r -d '' STT <<'L6ST'
mkdir -p @D@; l6sR=@D@/@contact-67358d@example.invalid; l6sJ=@D@/@contact-33a2fa@example.invalid; l6sA=@D@/@contact-a5e8c9@example.invalid; l6st0=$(date +%s);
SAMPLECI_TEST_PG_HOST=127.0.0.12 ../scripts/nextest-lanes.sh --slots 1 --fresh test -- --locked -p sample_project-api --features @APIF@ -E '@TXE@' --no-fail-fast > $l6sR 2>&1; l6sr=$?; l6ss=$(( $(date +%s)-l6st0 ));
cargo nextest list --profile lanes --locked -p sample_project-api --features @APIF@@LXE@ --message-format json > $l6sJ 2> $l6sJ.err; l6sl=$?;
python3 -I -c 'import json,sys; d=json.load(open(sys.argv[1])); m=[(s.get("binary-name",""),t) for s in d["rust-suites"].values() for t,c in s["testcases"].items() if c["filter-match"]["status"]=="matches"]; print("L", len(m)); ks=[k.split("|") for k in sys.argv[2:]]; [print("MISSING", "::".join([g,b,t] if b else [g,t])) for g,b,t in ks if not any(x==t and b in ("",y) for y,x in m)]; [print("MOVED", g+"::"+t, "is in", y) for g,b,t in ks for y,x in m if x==t and not b and y!=g]' $l6sJ@KEYS@ > $l6sJ.chk 2>&1; l6sc=$?;
grep -E '^ *(FAIL|SIGSEGV|SIGABRT|TIMEOUT) \[' $l6sR | sed -E 's/\[[^]]*\]//' | sort -u;
grep -E '^ *(PASS|FAIL|SIGSEGV|SIGABRT|TIMEOUT) \[' $l6sR | sed -E 's/^ */SERIAL-TAIL RESULT /';
grep -E 'Summary \[|^error' $l6sR | tail -n 5;
l6sT=$(sed -nE 's/.*Summary \[[^]]*\] +([0-9]+)(\/[0-9]+)? tests? run.*/\1/p' $l6sR | tail -n 1);
l6sP=$(sed -nE 's/.*Summary \[[^]]*\] +([0-9]+)(\/[0-9]+)? tests? run.*/\1/p' $l6sA 2>/dev/null | tail -n 1);
l6sPR=$(sed -nE 's/^nextest-lanes: cargo nextest exit=([0-9]+).*/\1/p' $l6sA 2>/dev/null | tail -n 1);
l6sL=$(sed -n 's/^L //p' $l6sJ.chk); l6sm=$(grep -c '^MISSING ' $l6sJ.chk); l6sn=@N@; l6se=$(( l6sn - l6sm )); l6sbad=0;
echo "STEPSECS=$(( $(date +%s)-l6st0 )) RAW=$l6sR";
if [ "$l6sl" != 0 ] || [ "$l6sc" != 0 ] || [ -z "$l6sL" ]; then echo "SERIAL-TAIL COUNT NOT-CHECKED: cargo nextest list rc=$l6sl check rc=$l6sc ($(tail -q -n 2 $l6sJ.err $l6sJ.chk 2>/dev/null | tr '\n' ' ' | cut -c1-300))"; l6sbad=1; fi;
sed -n 's#^MISSING \(.*\)#SERIAL-TAIL NAME-MISSING \1 matches no test in cargo nextest list at @S8@: fix or remove its line in rr/serial-tail-tests.txt#p' $l6sJ.chk; [ "$l6sm" = 0 ] || l6sbad=1;
sed -n 's#^MOVED #SERIAL-TAIL GROUP-MOVED #p' $l6sJ.chk;
if [ -z "$l6sT" ] || [ "$l6sT" = 0 ]; then echo "SERIAL-TAIL NOT-RUN ran=${l6sT:-none} rc=$l6sr: the serial tail ran no test, so this step proves nothing (the signer refuses it)"; l6sbad=1; fi;
[ "$l6sr" = 0 ] || l6sbad=1;
[ "${l6sPR:-none}" = 0 ] || echo "SERIAL-TAIL PARALLEL-RED par_rc=${l6sPR:-none}: informational, the parallel T:api-full step carries that red (this step grades only the tail)";
if [ -n "$l6sL" ] && [ -n "$l6sP" ] && [ -n "$l6sT" ] && [ $(( l6sP + l6sT )) = "$l6sL" ] && [ "$l6sT" = "$l6se" ]; then echo "SERIAL-TAIL COUNT OK par=$l6sP tail=$l6sT list=$l6sL listed=$l6sn"; else echo "SERIAL-TAIL COUNT MISMATCH par=${l6sP:-none} tail=${l6sT:-none} list=${l6sL:-none} listed=$l6sn found=$l6se: parallel + tail must equal cargo nextest list, and the tail must run exactly the listed tests found"; l6sbad=1; fi;
echo "SERIAL-TAIL n=${l6sT:-0} secs=$l6ss rc=$l6sr";
(exit $(( l6sbad == 0 ? 0 : (l6sr != 0 ? l6sr : 1) )))
L6ST
  STT=${STT//$'\n'/ }; STT=${STT//@D@/"$D"}; STT=${STT//@S8@/"${H:0:8}"}; STT=${STT//@S@/"$S"}; STT=${STT//@APIF@/"$APIF"}; STT=${STT//@TXE@/"$TXE"}
  STT=${STT//@LXE@/"$LXE"}; STT=${STT//@KEYS@/"$STK"}; STT=${STT//@N@/"${#STN[@]}"}
  case "$STT" in *@[A-Z]*@*) echo "ERROR serial-tail: unfilled placeholder in the tail step; nothing launched"; exit 2;; esac
  STS=("T:api-full-serial-tail|$STT")
fi
# <<< SERIAL-TAIL
. "${L6_FOLD_TX_SH:-/var/tmp/example-lane/rr/fold-translate.sh}" && l6_fold_wrap_q || { echo "ERROR: fold translator (fold-translate.sh) missing or no q(); nothing launched"; exit 2; }   # L6 13 Dec (XO ruling): q translates `cargo test -p sample_project-api --test <stem>` at a fold sha (FOLD-TX), sets L6_KEEP_X for fold markers, refuses = ERROR, no launch; pre-fold: byte-identical
OTH=( "$(NXR T:sampleci-nx sampleci "$HP")"
  "T:sampleci-inference-serial|mkdir -p $D; R=$D/$S-hinf.out; SAMPLECI_TEST_PG_HOST=127.0.0.12 $TL cargo test --locked -p sampleci-inference --features inference-engine,test-license-injection --no-fail-fast > \$R 2>&1; l6r=\$?; grep -E '^test .* FAILED|^test result|panicked' \$R | head -n 60; (exit \$l6r)"
  "T:sampleci-doc|mkdir -p $D; R=$D/$S-hdoc.out; SAMPLECI_TEST_PG_HOST=127.0.0.12 $TL cargo test --locked $HP -p sampleci-inference --doc > \$R 2>&1; l6r=\$?; grep -E 'FAILED|^test result: FAILED|^error' \$R | head -n 60; grep -c '^test result: ok' \$R; (exit \$l6r)" )
[ -n "${L6_PP_ONLY_API:-}" ] && OTH=()   # L6 13 Dec: L6_PP_ONLY_API=1 = the api-full step alone (re-place after a recipe fault; the other steps credit from the first row)
# >>> APIFULL-GAP. Optimiser spec 13 Dec 2026 (observer YES), staged by L6, with the XO + observer ruling on item 3: the 10-min gap
# below stays as the floor for NON-scheduled full-suite rows (hand, W1, sync, any other L6_PPTAG, the default cut33pp). It is skipped
# entirely for the four scheduled suites (L6_PPTAG crapi4h|crapisched|crapischedi|cra5int: rr/lintcut/api-one.sh gates them, one at a
# time, in order, 45-min ceiling) and for L6_PP_SKIP_API (no api leg). A CRIT row (SLOTPICK_CRIT=1, or its PR listed in
# rr/crit-prs.txt, "<PR> # note") never waits but still stamps, so a later non-crit row still spaces from it. Its PR comes from
# L6_PPTAG (letters then the PR number, an optional l<N> lane prefix allowed: l6wf16058 -> 16058), else from the sha through
# rr/pr-heads.tsv (PR<TAB>head40, open PRs). Each hold writes exactly one "APIFULL-GAP HOLD <tag> <secs>" line to the sibling log
# state/apifull-gap.log (L6_APIFULL_GAP_LOG); the stamp log keeps one line per start, field 1 = epoch, as its reader expects.
# In plain English: hand and PR full suites still start 10 min apart; red-fix rows skip the wait; the scheduled ones take turns.
l6gap_crit() { local p="" t=${L6_PPTAG:-cut33pp}; [ "${SLOTPICK_CRIT:-0}" = 1 ] && { echo SLOTPICK_CRIT=1; return 0; }
  [[ "$t" =~ ^(l[0-9])?[a-z]+([0-9]{4,6})([^0-9]|$) ]] && p=${BASH_REMATCH[2]}
  [ -n "$p" ] || p=$(awk -F'\t' -v h="$H" '$2 == h {print $1; exit}' "${L6_PR_HEADS:-/var/tmp/example-lane/rr/pr-heads.tsv}" 2>/dev/null)
  [[ "$p" =~ ^[0-9]+$ ]] && grep -qE "^$p([^0-9]|$)" "${L6_CRIT_PRS:-/var/tmp/example-lane/rr/crit-prs.txt}" 2>/dev/null && echo "crit-prs:$p"; return 0; }
case "${L6_PPTAG:-cut33pp}" in crapi4h|crapisched|crapischedi|cra5int) L6GS=1;; *) L6GS=0;; esac
[ -z "${L6_PP_SKIP_API:-}" ] && [ $L6GS = 0 ] && ( f=${L6_APIFULL_STAMP:-/var/tmp/example-lane/rr/lintcut/state/apifull-starts.log}; flock 8; g=${L6_APIFULL_GAP_S:-600}; c=$(l6gap_crit); w=0
  if [ -z "$c" ]; then l=$(tail -n 1 "$f" 2>/dev/null | cut -d' ' -f1); [[ "$l" =~ ^[0-9]+$ ]] && w=$(( l + g - $(date +%s) )); [ $w -gt $g ] && w=$g; [ $w -gt 0 ] || w=0
    [ $w -gt 0 ] && { echo "APIFULL-GAP HOLD ${L6_PPTAG:-cut33pp}${L6_TAGSFX:-}-$S $w" >> "${L6_APIFULL_GAP_LOG:-/var/tmp/example-lane/rr/lintcut/state/apifull-gap.log}"; sleep $w; }; fi
  echo "$(date +%s) $(date -u +%FT%TZ) ${L6_PPTAG:-cut33pp}${L6_TAGSFX:-}-$S waited=${w}s${c:+ crit=$c}" >> "$f" ) 8>>"${L6_APIFULL_STAMP:-/var/tmp/example-lane/rr/lintcut/state/apifull-starts.log}"   # L6 13 Dec (XO + observer): never start two api-full rows within the same 10 minutes; the lock is held only inside this subshell (no fd reaches the detached row)
# <<< APIFULL-GAP
# L6 13 Dec (XO YES, serial tail; install-first, observer reviews after): "${STS[@]}" = the T:api-full-serial-tail step right after api-full (empty list: nothing)
q ${L6_PPTAG:-cut33pp}${L6_TAGSFX:-}-$S-${L6_SLOT} $H \
 "$API_STEP" "${STS[@]}" "${TWS[@]}" \
 "${OTH[@]}" "${PPX[@]}"
) 2>&1 | grep -E 'DETACHED-LAUNCH|ERROR|Error|^FOLD-TX'
)
