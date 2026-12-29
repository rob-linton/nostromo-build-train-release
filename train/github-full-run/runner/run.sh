#!/usr/bin/env bash
# run.sh <group>: run this group's steps of the full run (labels in groups.tsv, commands in steps.txt), one result line each.
set -uo pipefail
G=$1; H=$(cd "$(dirname "$0")" && pwd); REPO=$(cd "$H/../.." && pwd); OUT=$HOME/fr-out; mkdir -p "$OUT"; RES=$OUT/res-$G.tsv; : > "$RES"
export APIF="s3,azure,iceberg,s3-api,datalake-engine,block_compression_zstd,test-license-injection,dev-mock-storage,monoio-storage,provenance-topology,test-hooks,e2e-test-aids,test-harness"
export PATH="$HOME/opt/bin:$HOME/.cargo/bin:$HOME/opt/node-v24.22.3/bin:$HOME/flutter/bin:$PATH" SAMPLECI_AGENT_TEST_NODE="$HOME/opt/node-v24.22.3/bin/node"
J=$(nproc)
# the sample_project-api test builds one compiler at a time: two at once lost the machine twice on 16 Dec 2026, with 8 GB of swap
# clippy too (25 Dec 2026): from 20 to 23 Dec it ran down to 0.2 GB free with the swap full or nearly so, and on 24 Dec 18:54Z it lost the machine
# compile too: on 24 Dec 20:00Z two compilers of 3.4 to 4.4 GB filled the swap and it lost the machine
case "$G" in api-*|clippy|clippy-api|compile) J=1 ;; esac
# memory and disk into the live log, so a lost machine still leaves its last readings
( while :; do echo "MEM $(date -u +%T) $(free -m | awk '/Mem/{printf "avail=%s ",$7} /Swap/{printf "swapused=%s/%s",$3,$2}') disk=$(df --output=avail -BG / | tail -1 | tr -dc 0-9)G top=$(ps -eo rss,comm --sort=-rss | sed -n 2p | tr -s ' ')"; sleep 60; done ) & MEMPID=$!; trap 'kill $MEMPID 2>/dev/null' EXIT
export CARGO_BUILD_JOBS=$J FSCHED_SLOTS=$(nproc) CARGO_INCREMENTAL=0 CARGO_PROFILE_DEV_DEBUG=false CARGO_PROFILE_DEV_STRIP=symbols CARGO_PROFILE_TEST_DEBUG=false CARGO_PROFILE_TEST_STRIP=symbols
export SAMPLECI_TEST_REQUIRE_PREREQS=0; unset SAMPLECI_TEST_REQUIRE_PREREQS
eval "$(cd "$REPO" && scripts/softhsm2-fixture.sh --export 2>/dev/null)" || true
fail=0
# a step's input is empty: it used to be the step list itself, so a command that read its input ate the steps after it (lane 9, 25 Dec 2026)
step() { local n=$1 c=$2 log t0 rc s; log="$OUT/$(echo "$n" | tr -c 'A-Za-z0-9_.\n-' _).log"; t0=$(date +%s); echo "::group::$n"
  ( cd "$REPO/backend" && bash -c "$c" ) > "$log" 2>&1 < /dev/null; rc=$?; s=$(( $(date +%s) - t0 )); tail -n "$([ $rc = 0 ] && echo 8 || echo 120)" "$log"; echo "::endgroup::"
  printf '%s\tT:%s\t%s\t%s\n' "$rc" "$n" "$s" "$(df --output=avail -BG / | tail -1 | tr -dc 0-9)G" | tee -a "$RES"
  [ $rc = 0 ] || { fail=1; echo "::error title=$n::exit $rc after ${s}s"; }; }
# the names of the steps this job must run: its lines of the list, and for the two crates jobs the two steps written below
must_run() { case "$G" in crates-*) printf '%s\n' "whole-unit-$G" "whole-integration-$G" ;; esac
  awk -F'\t' -v g="$G" 'FNR==NR {if ($1==g) r[++n]=$2; next} /^T:/ {l=substr($0,3); sub(/[|].*/,"",l); for (i=1;i<=n;i++) if (l ~ r[i]) print l}' "$H/groups.tsv" "$H/steps.txt"; }
# a step of the list that no job of a whole run takes, or that two take, is a red, and so is a job list that cannot be read. api-cluster runs by name only.
every_step_has_a_job() { local m; m=$(sed -n 's/^ *group: \[\(.*\)\]$/ \1 /p' "$REPO/.github/workflows/full-run-rest.yml" | tr -d ',\n')
  [ -n "${m// /}" ] || { echo "::error::the workflow's list of jobs could not be read"; return 1; }
  case "$m" in *" crates-a "*) ;; *) return 0 ;; esac   # a hand run of some groups
  awk -F'\t' -v m="$m" 'FNR==NR {g[++n]=$1; r[n]=$2; next} /^T:/ {l=substr($0,3); sub(/[|].*/,"",l); if (l=="whole" || l=="api" || l=="api-cluster") next; seen++; k=0; for (i=1;i<=n;i++) if (l ~ r[i] && index(m," " g[i] " ")) k++
    if (k!=1) {print "::error title=" l "::this step is in " k " jobs, not 1"; bad=1}} END {if (!seen) {print "::error::no step read"; bad=1}; exit bad}' "$H/groups.tsv" "$H/steps.txt"; }
case "$G" in
  crates-*) # the whole suite's other crates: everything but sample_project-api, sample_storage-api and sample_project-iceberg (the tests workflow runs those)
    cd "$REPO"; python3 -I "$H/crates.py" "$REPO" "${G#crates-}" > "$OUT/sel" || exit 1; SEL=$(sed -n 1p "$OUT/sel"); FEAT=$(sed -n 2p "$OUT/sel"); NOB=$(sed -n 3p "$OUT/sel"); echo "left to the gated group: ${NOB:-none}"; echo "selection: $SEL"; echo "features: $FEAT"
    if [ "$G" = crates-b ]; then export XDG_RUNTIME_DIR=/run/user/$(id -u); sudo loginctl enable-linger "$(id -un)"; sleep 2
      { bash scripts/kmip-test-server/start.sh fetch; bash scripts/kmip-test-server/start.sh start; } > "$OUT/kmip.log" 2>&1; tail -3 "$OUT/kmip.log"
      eval "$(bash scripts/kmip-test-server/start.sh env 2>/dev/null | grep -E '^export KMIP_INTEROP_(ADDR|PKI)=')"; echo "KMIP addr: ${KMIP_INTEROP_ADDR:-none}"; fi
    export RUST_TEST_THREADS=1
    export DATABASE_URL="postgresql://$(id -un)@localhost:5432/sample_project"
    step "whole-unit-$G" "cd .. && ./scripts/test-lane.sh cargo test --locked --lib $SEL --features '$FEAT' --no-fail-fast --manifest-path backend/Cargo.toml"
    step "whole-integration-$G" "cd .. && scripts/ci-isolated-test-runner.sh --select '$SEL' --features '$FEAT' --test-args '' ${NOB:+--exclude '$NOB'} --batch 25 --redis-per-slot --keep-logs '$OUT/iso'"
    # A252 (25 Dec 2026): the product's switched-off tests, last and in the job that has just built them (25 GB was free there on 23 Dec, 12 GB in gated)
    LI=$(sed -n 's/^T:lane-ignored|//p' "$H/steps.txt"); if [ "$G" = crates-b ] && [ -n "$LI" ]; then export SEL FEAT; step lane-ignored "$LI"; fi ;;
  *) if [ "$G" = gated ]; then bash "$H/azr/install.sh" > "$OUT/azurite-install.log" 2>&1 || { echo "azurite install failed"; tail -5 "$OUT/azurite-install.log"; }
      # the storage tests expect a migrated database, as buildnode_a's standing one is
      export DATABASE_URL="postgresql://$(id -un)@localhost:5432/sample_project"
      step "setup-migrate" "cargo run -q --locked -p sample_project-db --bin migrate_dir -- migrations"; fi
    while IFS=$'\t' read -r g re; do [ "$g" = "$G" ] || continue
      while IFS= read -r line; do lab=${line%%|*}; lab=${lab#T:}; cmd=${line#*|}; s8=$(git -C "$REPO" rev-parse --short=8 HEAD); mkdir -p "$HOME/fsched/logs/$(basename "$REPO")-$s8"; step "$lab" "${cmd//__M8__/$s8}"; done < <(grep '^T:' "$H/steps.txt" | awk -F'|' -v re="$re" '{l=substr($1,3); if (l ~ re) print}')
    done < "$H/groups.tsv"
    if [ "$G" = light ]; then every_step_has_a_job || fail=1; fi ;;
esac
# every job counts (the XO, 25 Dec 2026): a step that must run and has no result line is a red, by name
want=$(must_run | sort); lost=$(comm -23 <(printf '%s\n' "$want") <(cut -f2 "$RES" | sed 's/^T://' | sort)); nw=$(grep -c . <<< "$want"); nl=$(grep -c . <<< "$lost")
echo "steps: $((nw - nl)) of $nw ran"; [ "$nw" -gt 0 ] || { fail=1; echo "::error title=$G::this job has no step"; }
[ "$nl" = 0 ] || { fail=1; while IFS= read -r l; do echo "::error title=$l::this step of $G did not run"; done <<< "$lost"; }
# 24 Dec 2026: the full-surface check keeps its failing binaries' log tails in /var/tmp/full-surface-failures-*, outside the
# kept folder, so the 23 Dec main red (g10-sample_project-api-lib) could not be named; keep them with the logs
for d in /var/tmp/full-surface-failures-*; do [ -d "$d" ] && cp -r "$d" "$OUT/" ; done 2>/dev/null
# CodeQL's own files too: on 25 Dec 2026 three lines blocked a cut and the scanner's words for them had gone with the machine
for d in "$HOME"/review_lane/raw/buildcheck/*/codeql; do [ -d "$d" ] && mkdir -p "$OUT/codeql" && find "$d" -maxdepth 1 -type f \( -name '*.sarif' -o -name '*.tsv' \) -exec cp {} "$OUT/codeql/" \; ; done 2>/dev/null
{ echo "### $G"; echo; echo "| Exit | Step | Seconds |"; echo "|---|---|---|"; awk -F'\t' '{print "| "$1" | "substr($2,3)" | "$3" |"}' "$RES"; } >> "${GITHUB_STEP_SUMMARY:-/dev/null}"
cd "$REPO"; bash "$H/symbols.sh" backend/target tools/*/target || fail=1
# 28 Dec 2026 (the observer): this job runs one half of the check, and its green hid that. The words are the job's last line, whatever its
# result; they change no result. After a run of the other half, whoever ran it writes its day, id and result here.
if [[ $G = full-surface-* ]]; then
  NOTRUN="NOT RUN: release half (the same tests in the build we ship). No timer and no job starts it: it runs only by hand on the build machine, scripts/full-surface-classification-lane.sh without --debug-only. Last run: 28 Dec 2026, in two parts at 0ce17b36 and 27aa401b, 318 of 318 test files run, 315 green, 3 RED (test set-up: lg_authzen, share_activity, autoclass_release_real_license); unit tests of all 5 groups run, 2 of 3,990 RED (sample_project-api, the tests' own set-up)."
  printf '\n%s\n' "$NOTRUN" >> "${GITHUB_STEP_SUMMARY:-/dev/null}"; echo "$NOTRUN"
fi
exit $fail
