# the release half of full-surface, whole (the observer and the XO, 28 Dec 18:15): the lane's own script; its debug half is
# skipped through the script's seams, so only the "release:" part of the verdict line counts.
set -u; cd .. || exit 2; REPO=$PWD; H=$(git rev-parse HEAD); D=$HOME/review_lane/raw/named; mkdir -p "$D"; R=$D/${H:0:8}-relhalf.out; K=$D/relhalf-${H:0:8}
W=$(mktemp -d) || exit 2
for p in "runner scripts/ci-isolated-test-runner.sh" "lane scripts/test-lane.sh" "cal scripts/classification-bench/run-calibration.sh"; do set -- $p
printf '#!/usr/bin/env bash\ncase " $* " in *" --release "*) exec bash %s/%s "$@" ;; *) exit 0 ;; esac\n' "$REPO" "$2" > "$W/$1"; chmod +x "$W/$1"; done
export CARGO_BUILD_JOBS=24 FSL_SLOTS=12 FSL_RUNNER="$W/runner" FSL_TEST_LANE="$W/lane" FSL_RUN_CALIBRATION="$W/cal" FSL_LANE_LOCK="$HOME/locks/fsl-relhalf.lock" FSL_DB_PREFIX=sample_project_fsl_relh FSL_EVIDENCE_FILE="$W/evidence.txt" FSL_KEEP_LOGS="$K"
t0=$(date +%s); echo "START $(date -u +%FT%TZ) head=$H slots=$FSL_SLOTS"; bash scripts/full-surface-classification-lane.sh 2>&1 | while IFS= read -r l; do printf '%s %s\n' "$(date -u +%H:%M:%S)" "$l"; done > "$R"
echo "WALL $(( $(date +%s) - t0 ))s RAW=$R LOGS=$K"
grep -aE 'release arm|\[release\] group' "$R" | cut -c1-240
grep -aE 'BUILD FAILED| error(\[|:)|could not compile' "$R" | cut -c1-240 | sort -u | head -n 40
grep -aE 'FLOOR |TOTALS |VACUOUS|HARNESS' "$R" | cut -c1-600 | tail -n 12
echo "the lane script's own line stands in $R; its word on the debug half means nothing here"
# relhalf_end <raw file of the lane's own script> <its results' RUN file>: the last line of a row that runs ONLY the release half of
# full-surface. The lane's own verdict line says FAIL there, because the debug half is left out on purpose; it is not printed, only where it
# stands. 0 = the release half passed; 1 = it failed; 2 = no result (no verdict line, held, no commit known). Never "the whole job passed".
# The script counts its own first checks (coverage, OCR tools, licence) to the debug half, so every reason that is not one of the three that
# come from leaving the debug half out (missing-target=, vacuous-target=, vacuous-run) is a failure here too (L9, 29 Dec).
relhalf_end() {
  local v bad h d t run want tests ft dbg
  t="the debug half is NOT in this row, on purpose; this is not the whole full-surface job"
  v=$(grep -aoE 'FULL-SURFACE VERDICT=.*' "$1" 2>/dev/null | tail -n 1)
  f() { printf '%s\n' "$v" | grep -oE " $1=[^ ]*" | head -n 1 | cut -d= -f2-; }
  h=$(sed -n 's/^head=\([0-9a-f]\{12\}\).*/\1/p' "$2" 2>/dev/null | head -n 1); d=$(sed -n 's/^dirty_paths=//p' "$2" 2>/dev/null | head -n 1)
  run=$(f release_executed_binaries); want=$(f release_targets); tests=$(f release_executed_tests); ft=$(f release_failed_targets); dbg=$(f executed_binaries)
  case "$v" in *" arms="*,release:pass*|*" arms="*,release:red*) ;; *) echo "RELEASE-HALF-ONLY: NO RESULT, commit ${h:-unknown}: the lane's script gave no word on the release half; $t"; return 2 ;; esac
  t="commit ${h:-unknown}, dirty_paths=${d:-unknown}, ${run:-?} files run of $(f scanned) files in the half, $(( $(f scanned) - ${want:-0} )) left out by the script's own list, ${tests:-?} tests, failed=${ft:-?}; $t"
  bad=$(printf '%s\n' "$v" | sed -n 's/.* reason=//p' | tr ',' '\n' | grep -vE '^(missing-target=[^ ]*|vacuous-target=[^ ]*|vacuous-run)$' | sort -u | paste -sd, -)
  case "$v" in *" reason="*) ;; *) bad="no-reason-field${bad:+,$bad}" ;; esac
  case "$v" in *,release:pass*) ;; *) bad="release-red${bad:+,$bad}" ;; esac
  [ "$ft" = "[]" ] || bad="${bad:+$bad,}failed-files"
  { [ "${run:-0}" -gt 0 ] && [ "$run" = "$want" ] && [ "${tests:-0}" -gt 0 ]; } 2>/dev/null || bad="${bad:+$bad,}files-run-${run:-none}-of-${want:-none}-with-${tests:-no}-tests"
  [ "$dbg" = 0 ] || bad="${bad:+$bad,}the-debug-half-ran-${dbg:-unknown}"
  [ "$d" = 0 ] || [ -z "$d" ] || bad="${bad:+$bad,}dirty-tree-$d"
  [ -z "$bad" ] || { echo "RELEASE-HALF-ONLY: FAILED, because: $(printf '%s' "$bad" | cut -c1-700); $t"; return 1; }
  { [ -n "$h" ] && [ -n "$d" ]; } || { echo "RELEASE-HALF-ONLY: NO RESULT, the commit it ran on is not known; $t"; return 2; }
  echo "RELEASE-HALF-ONLY: PASSED, $t"
}
relhalf_end "$R" "$K/RUN"; exit $?
