#!/bin/bash
. /var/tmp/example-lane/rr/slotdefault.sh  # L9 2 Dec (XO): unset L6_SLOT -> slotpick.sh, never a fixed letter; no pick = no launch
# L9 2 Dec (XO merge-bar order): the compile-level UNION check of a MERGED tree. args: <sha40> (the merge commit). Steps from env:
#   U_TAG (tag stem), U_CRATES ("a b": backend workspace crates), U_TOOLS ("tools/x ...": own-workspace crates),
#   U_CHAT=1 + U_CHAT_TESTS ("test/a_test.dart ..."), U_FE=1 + U_FE_TESTS. A Rust step = cargo check --locked --tests;
#   a Dart step = pub get + flutter analyze + the touched test files. No env list = no step (nothing of that kind moved).
(
set -u; cd /var/tmp/example-lane/rr
H=${1:?sha}; [ ${#H} = 40 ] || { echo NEED-FULL-SHA; exit 2; }
# L6 3 Dec (XO MAJOR via L9): every union row queues as lane "union", so scripts/build-vm-queue.sh puts it ahead of every
# non-union waiter (FIFO among unions, never ahead of the holder). Set here, not by the caller, so a slot-mover relaunch keeps it.
case "${U_TAG:-}" in l9union*) export BUILD_TRAIN_LANE=union;; esac
( . ./slot${L6_SLOT}-q.sh; eval "$(declare -f q | sed 's/head -n 40/head -n 400/; s/tail -n 8/tail -n 60/')"
# L9 4 Dec (XO GO, #85378: its plan made a 185,673-byte remote command, over one ssh argument): the command goes to the host as
# the row's INPUT FILE (detached-rr.py --stdin-input -> ~/review_lane/detached/<tag>.in, sha256-checked) and the row runs
# `bash <that file>` in the same directory. A slot whose q() launches any other way is refused (no union row, fail closed).
qd=$(declare -f q); qo='-- "$c" > "$tag.launch.out" 2>&1 < /dev/null'
qn='--stdin-input -- "bash \"\$HOME/review_lane/detached/$tag.in\"" > "$tag.launch.out" 2>&1 <<< "$c"'
[[ "$qd" == *"$qo"* ]] || { echo "ERROR union: slot ${L6_SLOT} q() has an unknown launch line; not launched (plan-over-stdin)"; exit 2; }
eval "${qd/"$qo"/"$qn"}"
FL='export PATH=$HOME/opt/node-v24.22.3/bin:$HOME/flutter/bin:$PATH; flutter --version 2>/dev/null | head -n 1 | grep -q 3.44.2 || { echo NO-FLUTTER-3.44.2; exit 7; }'
X=()
# XO 2 Dec 05:2x (PRIORITY): --all-features can never compile here (sample_storage-s3 legacy-sigv2 is a deliberate compile_error,
# FIPS). Rust = the default workspace check + the FEATURE SETS CI and the gated rows build: sample_project-api with CI's API set
# ($APIF) and, per gated-rows.py's selection for this merged change (U_GATED, ';'-separated labels), each gated-rows.tsv
# command turned into a compile-only check (cargo test -> cargo check --tests; test args and --no-fail-fast dropped; env
# prefixes and --test filters kept).
APIF="s3,azure,iceberg,s3-api,datalake-engine,block_compression_zstd,test-license-injection,dev-mock-storage,monoio-storage,provenance-topology,test-hooks,e2e-test-aids,test-harness"
# L9 9 Dec (CRATES NARROW, union-check.sh): U_NARROW=1 -> each package in U_CRATES alone, never the workspace: lib + bins in
# the test profile, then its changed test targets (U_PKG_TESTS "pkg:stem ...") or every test target (U_PKG_ALLTESTS "pkg ...");
# sample_project-api again with CI's feature set ($APIF), the same way; U_VENDOR "name@ver ..." -> one lib check of those [patch]
# crates; U_LOCK=1 -> cargo metadata --locked. The count is union-check.sh's rsteps (one per package, +1 API set, +1 vendor,
# +1 lock). A gated row's command is narrowed the same way when it names exactly one -p and no --test of its own.
NARROW=0; [ "${U_NARROW:-0}" = 1 ] && [ "${U_CRATES:-}" != __ALL__ ] && NARROW=1
nm() { [[ "$1" =~ ^[A-Za-z0-9_.@+-]+$ ]] || { echo "ERROR union: name [$1] of unknown form; not launched" >&2; return 1; }; }
pcmd() {  # <pkg> [features]: the narrowed compile of one package
  local p=$1 f=${2:+ --features $2} c s=; c="cargo check --locked --profile test -p $p$f"
  case " ${U_PKG_ALLTESTS:-} " in *" $p "*) echo "$c && cargo check --locked --tests -p $p$f"; return;; esac
  for x in ${U_PKG_TESTS:-}; do [ "${x%%:*}" = "$p" ] && s="$s --test ${x#*:}"; done
  echo "$c${s:+ && $c$s}"; }
if [ $NARROW = 1 ]; then
  for x in ${U_CRATES:-} ${U_VENDOR:-} ${U_PKG_ALLTESTS:-}; do nm "$x" || exit 2; done
  for x in ${U_PKG_TESTS:-}; do nm "${x%%:*}" && nm "${x#*:}" || exit 2; done
  for p in ${U_CRATES:-}; do X+=("T:union-pkg-$p|$(pcmd $p)"); done
  case " ${U_CRATES:-} " in *" sample_project-api "*) X+=("T:union-cargo-check-api-apif|$(pcmd sample_project-api "$APIF")");; esac
  uv=${U_VENDOR:-}; [ -n "${uv// }" ] && { v=; for x in $uv; do v="$v -p $x"; done; X+=("T:union-vendor|cargo check --locked$v"); }
  [ "${U_LOCK:-0}" = 1 ] && X+=("T:union-cargo-metadata-locked|cargo metadata --locked --format-version 1 > /dev/null")
  [ "${U_WSLOCK:-0}" = 1 ] && X+=("T:union-cargo-check-workspace-lock|cargo check --locked --workspace")   # observer 9 Dec: backend/Cargo.lock
fi
[ $NARROW = 0 ] && [ -n "${U_CRATES:-}" ] && [ "${U_WS:-1}" = 1 ] && X+=("T:union-cargo-check-workspace|cargo check --locked --tests --workspace" "T:union-cargo-check-api-apif|cargo check --locked --tests -p sample_project-api --features $APIF")
IFS=';' read -r -a GL <<< "${U_GATED:-}"
for g in "${GL[@]}"; do [ -n "$g" ] || continue
  c=$(awk -F'\t' -v L="$g" '!/^#/ && $2 == L {print $3; exit}' /var/tmp/example-lane/rr/gated-rows.tsv)
  [ -n "$c" ] || { echo "ERROR union: gated label $g not in gated-rows.tsv"; exit 2; }
  c=${c//\$TL /}; c=${c//\$APIF/$APIF}; c=${c/cargo test/cargo check --tests}; c=${c// --no-fail-fast/}; c=${c%% -- *}
  if [ $NARROW = 1 ] && [[ "$c" != *" --test "* ]] && [ "$(grep -oE '(^| )-p [A-Za-z0-9_-]+' <<< "$c" | wc -l)" = 1 ] && [[ "$c" =~ ^(.*)cargo\ check\ --tests\ --locked\ -p\ ([A-Za-z0-9_-]+)(\ --features\ ([A-Za-z0-9_,-]+))?$ ]]; then
    c="${BASH_REMATCH[1]}$(pcmd "${BASH_REMATCH[2]}" "${BASH_REMATCH[4]}")"; fi
  X+=("T:union-feat-${g}|$c"); done
# XO 2 Dec 23:4xZ: the two train2-skipped compile gates, by name, as the real scripts (logged "== rc=N T:<script>"); U_CG=2 from union-check.
[ "${U_CG:-0}" = 2 ] && X+=("T:check-integration-targets-compile|bash ../scripts/check-integration-targets-compile.sh" "T:check-consumer-workspaces-compile|bash ../scripts/check-consumer-workspaces-compile.sh")
# XO 2 Dec 11:28 local (route B): the consumer-workspaces TEST gate, by name, as the real script (exit 1 = a test failed, 2 = could
# not look / CANNOT-TELL / zero tests: never a pass). U_CWT=1 from union-check (main-target unions after #85195).
[ "${U_CWT:-0}" = 1 ] && X+=("T:check-consumer-workspaces-test|bash ../scripts/check-consumer-workspaces-test.sh")
for t in ${U_TOOLS:-}; do X+=("T:union-check-${t##*/}|cargo check --locked --tests --workspace --manifest-path ../$t/Cargo.toml"); done
# XO (b): chat unit tests and integration_test files are SEPARATE. XO 2 Dec 05:55: the 40 chat/integration_test files cannot
# build on the build hosts (no ninja, no GTK 3 dev files) until L6 makes them run, so they are NEVER run or counted here: the
# step prints "NOT RUN (no desktop toolchain): <files>" and the gating chat step is analyze + the unit tests (test/).
# (c) frontend analyze exactly as the required check (ci.yml:300): flutter analyze --no-fatal-infos.
CU=; CI=; for x in ${U_CHAT_TESTS:-}; do case "$x" in integration_test/*|integration_test) CI="$CI $x";; *) CU="$CU $x";; esac; done
# XO 2 Dec 09:3x (URGENT, #85120): each test list used to appear TWICE per step ([ -z "list" ] || flutter test list), and the
# launcher quotes the command ~5x (detached-rr wraps build_train's run_cmd again), so #85120's 27 KB command became a 136,896-byte
# ssh argument (over MAX_ARG_STRLEN 131,072: E2BIG, an empty UNION-ERROR). Each list is now decided HERE and appears once; a
# list over U_TEST_LIST_MAX (20; was 40 until L6 22:5xZ slot wrapper pushed #85120 to 132,728 > 131,072 bytes) files runs the package's whole test/ folder instead (stricter, and its size is bounded).
tl() { [ -n "${1// }" ] || return 0; if [ "$(wc -w <<< "$1")" -gt "${U_TEST_LIST_MAX:-20}" ]; then echo " && flutter test test 2>&1 | tail -n 30"; else echo " && flutter test ${1# } 2>&1 | tail -n 30"; fi; }
CT=$(tl "$CU"); CN=; [ -n "${CI// }" ] && CN=" && echo \"UNION-CHAT-INTEG NOT RUN (no desktop toolchain):${CI}\""
[ "${U_CHAT:-0}" = 1 ] && X+=("T:union-chat|bash -o pipefail -c '$FL; cd ../chat && flutter pub get --enforce-lockfile > /dev/null && flutter analyze lib test integration_test 2>&1 | tail -n 15${CT}${CN}'")
FT=$(tl "${U_FE_TESTS:-}")
[ "${U_FE:-0}" = 1 ] && X+=("T:union-frontend|bash -o pipefail -c '$FL; cd ../frontend && flutter pub get --enforce-lockfile > /dev/null && flutter analyze --no-fatal-infos 2>&1 | tail -n 15${FT}'")
# L6 12 Dec (Captain #3/#4 via optimiser: GATES34); optimiser via XO: 225 union runs, ~13 row-hours per 26 h, and main merges no longer wait for a union
# check): while rr/UNION-STEPS-OFF exists (UNION_STEPS_OFF_FILE overrides) the per-row union steps T:union-pkg-*,
# T:union-cargo-check-api-apif and T:union-feat-* are dropped from a union row for MAIN (UNION_BRANCH=main, set by union-chain.sh).
# An integration or unknown branch keeps them (automerge-l9.sh still reads UNION-OK for integration merges) unless the switch
# file's first line is "all". One line per step in rr/union-steps-off.log ("UNION-STEP-SKIP <label> #<PR>" or "UNION-STEP-KEPT
# ..."); a row left with no step is UNION-NOTHING, as before. Absent: the row is as before.
UOF=${UNION_STEPS_OFF_FILE:-/var/tmp/example-lane/rr/UNION-STEPS-OFF}
if [ -e "$UOF" ]; then upr=$(grep -oE '[0-9]{4,6}' <<< "${U_TAG:-}" | head -n 1); usc=$(head -n 1 "$UOF" 2>/dev/null | tr -d ' \r\t'); ULOG=${UNION_STEPS_LOG:-/var/tmp/example-lane/rr/union-steps-off.log}
  X2=(); for x in "${X[@]}"; do l=${x%%|*}
    case "$l" in T:union-pkg-*|T:union-cargo-check-api-apif|T:union-feat-*)
      if [ "${UNION_BRANCH:-}" = main ] || [ "$usc" = all ]; then echo "$(date -u +%FT%TZ) UNION-STEP-SKIP $l #${upr:--} ${H:0:8} branch=${UNION_BRANCH:-unknown}" >> "$ULOG"; continue
      else echo "$(date -u +%FT%TZ) UNION-STEP-KEPT $l #${upr:--} ${H:0:8} branch=${UNION_BRANCH:-unknown} (not main; switch line '${usc}')" >> "$ULOG"; fi;; esac
    X2+=("$x"); done; X=("${X2[@]}"); fi
[ ${#X[@]} -gt 0 ] || { echo "UNION-NOTHING (no Rust crate and no Dart package moved)"; exit 0; }
q ${U_TAG:?U_TAG}-${H:0:8}-${L6_SLOT} $H "${X[@]}"
) 2>&1 | grep -E 'DETACHED-LAUNCH|ERROR|UNION-NOTHING'
)
