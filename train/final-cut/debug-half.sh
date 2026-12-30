# the debug half of full-surface, whole, on the build machine (the fallback of 3 January when GitHub does not start; optimiser, 30 Dec 2026).
# The lane's own switch --debug-only leaves the release half out, so its best word is PARTIAL, exit 2; the last line here says what that means.
set -u; cd .. || exit 2; H=$(git rev-parse HEAD); D=$HOME/review_lane/raw/named; mkdir -p "$D"; R=$D/${H:0:8}-dbghalf.out; K=$D/dbghalf-${H:0:8}; W=$(mktemp -d) || exit 2
export CARGO_BUILD_JOBS=${DBG_JOBS:-24} FSL_SLOTS=${DBG_SLOTS:-12} FSL_LANE_LOCK="$HOME/locks/fsl-dbghalf.lock" FSL_DB_PREFIX=sample_project_fsl_dbgh FSL_EVIDENCE_FILE="$W/evidence.txt" FSL_KEEP_LOGS="$K"
t0=$(date +%s); echo "START $(date -u +%FT%TZ) head=$H slots=$FSL_SLOTS jobs=$CARGO_BUILD_JOBS processors=$(nproc)"
bash scripts/full-surface-classification-lane.sh --debug-only 2>&1 | while IFS= read -r l; do printf '%s %s\n' "$(date -u +%H:%M:%S)" "$l"; done > "$R"
echo "WALL $(( $(date +%s) - t0 ))s RAW=$R LOGS=$K"
grep -aE 'BUILD FAILED| error(\[|:)|could not compile' "$R" | cut -c1-240 | sort -u | head -n 40
grep -aE 'FLOOR |TOTALS |VACUOUS|HARNESS' "$R" | cut -c1-600 | tail -n 12
dbghalf_end() { # <raw file> <RUN file>: 0 = the debug half passed, 1 = it failed, 2 = no result. Never "the whole job passed".
  local v h d; v=$(grep -aoE 'FULL-SURFACE VERDICT=.*' "$1" 2>/dev/null | tail -n 1); h=$(sed -n 's/^head=\([0-9a-f]\{12\}\).*/\1/p' "$2" 2>/dev/null | head -n 1); d=$(sed -n 's/^dirty_paths=//p' "$2" 2>/dev/null | head -n 1)
  f() { printf '%s\n' "$v" | grep -oE " $1=[^ ]*" | head -n 1 | cut -d= -f2-; }
  local t="commit ${h:-unknown}, dirty_paths=${d:-unknown}, $(f executed_binaries) files run of $(f targets), $(f executed_tests) tests, failed=$(f failed_targets); the release half is NOT in this row"
  case "$v" in
    *"VERDICT=PARTIAL arms=debug:pass,release:skipped"*) [ -n "$h" ] && [ "$d" = 0 ] && [ "$(f executed_binaries)" = "$(f targets)" ] && [ "$(f failed_targets)" = "[]" ] && { echo "DEBUG-HALF-ONLY: PASSED, $t"; return 0; }
      echo "DEBUG-HALF-ONLY: NO RESULT, the lane says pass but the commit, the tree or the count doesn't fit: $t"; return 2 ;;
    *"arms=debug:red"*) echo "DEBUG-HALF-ONLY: FAILED, $(printf '%s' "$v" | sed -n 's/.* reason=/reason=/p' | cut -c1-600); $t"; return 1 ;;
    *) echo "DEBUG-HALF-ONLY: NO RESULT, the lane gave no word on the debug half: $(printf '%s' "$v" | cut -c1-300); $t"; return 2 ;;
  esac; }
dbghalf_end "$R" "$K/RUN"; exit $?
