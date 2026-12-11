#!/usr/bin/env bash
# Auto-classification false-positive CALIBRATION runner + report (doc 12 §3.4).
#
# Generates the labelled calibration corpus (gen-calibration-corpus.py), runs the
# sample_project-classify calibration integration test against it, and emits the confusion
# matrix + per-detector precision/recall table as a dated markdown report. The GA floors
# (doc 12 §3.3) are enforced as assertions inside the test; this script wraps it, adds the
# non-vacuity floor (files evaluated == manifest rows), and files the evidence report.
#
# The ORACLE is the hand-authored template table in gen-calibration-corpus.py, projected
# to golden-manifest.jsonl and never derived from detector output (CLAUDE.md §33).
#
# ## Oracle-integrity pre-steps (MANDATORY, run BEFORE any work)
# An oracle that has drifted grades the engine against the wrong answers, so `--run` refuses to
# start until BOTH guards are green:
#   * gen-calibration-corpus.py --self-test  — the committed golden still matches the templates.
#     (Templates were edited without `--emit-golden` in #7644 and #7648; nothing noticed for days
#     because nothing ran this.)
#   * reconcile-registry.py                  — every id/tag in the oracle is one the engine can
#     actually emit, checked against the detector-bank crate source (a DIFFERENT edit).
# Drift in either is exit 3, NEVER folded into the floor-miss code — oracle drift reported as a
# floor miss sends an engineer hunting a detector regression that never happened.
#
# Exit codes (fail-closed, the scripts/*.py convention):
#   0  calibration ran and every GA floor met
#   1  THE INSTRUMENT LOOKED AND THE ANSWER WAS BAD — a GA floor missed, OR the test failed to
#      compile / panicked / was killed, OR it reported success having evaluated nothing or only
#      part of the corpus. All of these mean the gated property is unproven AND something is
#      broken, so none of them may share an exit code with "could not look".
#   2  COULD-NOT-LOOK — a precondition is absent BEFORE cargo is ever invoked: the
#      sample_project-classify crate, tests/calibration.rs, cargo, or python3. Nothing was learned
#      about the product. NEVER folded into 1, and never used for a run that actually started.
#   3  ORACLE DRIFT — the answer key itself is wrong (see the pre-steps above).
#   64 usage error (EX_USAGE). Deliberately NOT 2: a caller's typo must never read as
#      "the engine has not landed".
#
# Usage:
#   run-calibration.sh --self-test        # both oracle guards; no cargo, runnable anywhere
#   run-calibration.sh --run              # oracle guards, then the full calibration
#   run-calibration.sh --run --release    # the same in the release profile (no LTO; the full-surface lane's release
#                                         # arm, SG.3-3); its report is classification-calibration-<date>-release.md
set -uo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="$(cd "$HERE/../.." && pwd)"
GEN="$HERE/gen-calibration-corpus.py"
RECONCILE="$HERE/reconcile-registry.py"
CRATE="$REPO/backend/crates/sample_project-classify"
CAL_TEST="$CRATE/tests/calibration.rs"
EVID_DIR="$REPO/Documentation/verification/evidence"

held() { echo "CALIBRATION: HELD (could-not-look) — $1" >&2; exit 2; }
ran_and_failed() { echo "CALIBRATION: FAILED (ran, answer bad) — $1" >&2; exit 1; }
oracle_drift() { echo "CALIBRATION: ORACLE-DRIFT — $1" >&2; exit 3; }

# ---- oracle-integrity guards, shared by --self-test and --run -----------------------------------
# Sequential, never `exec` — chaining a second guard after an exec'd first is impossible, which is
# how the reconciler came to sit on no trigger at all.
run_oracle_guards() {
  command -v python3 >/dev/null 2>&1 || held "python3 not on PATH (cannot run the oracle guards)"
  [ -f "$GEN" ]       || held "gen-calibration-corpus.py absent"
  [ -f "$RECONCILE" ] || held "reconcile-registry.py absent"

  python3 "$GEN" --self-test >&2
  case $? in
    0) ;;
    *) oracle_drift "golden-manifest.jsonl no longer matches the templates — regenerate with 'gen-calibration-corpus.py --emit-golden' and review the diff" ;;
  esac

  python3 "$RECONCILE" >&2
  case $? in
    0) ;;
    2) held "reconcile-registry could not look (detector-bank crate source absent)" ;;
    *) oracle_drift "an id or tag in the oracle is not one the engine can emit (reconcile-registry reported drift)" ;;
  esac
}

case "${1:---run}" in
  --self-test)
    run_oracle_guards
    echo "CALIBRATION: oracle guards PASS (golden currency + registry reconciliation)" >&2
    exit 0
    ;;
  --run) : ;;
  *) echo "usage: run-calibration.sh [--self-test|--run [--release]]" >&2; exit 64 ;;
esac
PROFILE_ARGS=(); PROFILE_SUFFIX=""
case "${2:-}" in
  "") ;;
  --release) PROFILE_ARGS=(--release); PROFILE_SUFFIX="-release"; export CARGO_PROFILE_RELEASE_LTO=off ;;
  *) echo "usage: run-calibration.sh [--self-test|--run [--release]]" >&2; exit 64 ;;
esac

# ---- fail-closed gate: the engine + its calibration test must have landed
[ -d "$CRATE" ]     || held "backend/crates/sample_project-classify absent — the engine (Stages 1-3) has not landed"
[ -f "$CAL_TEST" ]  || held "tests/calibration.rs absent — the Stage-8 calibration harness has not been written"
command -v cargo >/dev/null 2>&1 || held "cargo not on PATH"

# ---- oracle integrity BEFORE any expensive work
run_oracle_guards

# ---- materialise the full 2500-file corpus into the crate fixtures dir
FIXTURES="$CRATE/tests/fixtures/calibration"
echo "CALIBRATION: generating corpus into $FIXTURES ..." >&2
python3 "$GEN" --out "$FIXTURES" --scale 1.0 >&2 || ran_and_failed "corpus generation ran and raised"
# NOTE: no `|| echo 0` here. `grep -c` PRINTS 0 and EXITS 1 on no match, so under `pipefail` the
# fallback APPENDS, yielding the two-line string $'0\n0' — which then fails every numeric test in a
# way that reads like a parse bug. Substitute the default explicitly instead.
MANIFEST_ROWS="$(grep -c . "$FIXTURES/manifest.jsonl" 2>/dev/null)"
MANIFEST_ROWS="${MANIFEST_ROWS:-0}"
[ "$MANIFEST_ROWS" -gt 0 ] || held "manifest empty (non-vacuity floor)"

# ---- run the calibration integration test in an isolated lane (CLAUDE.md §Running Tests)
DATE="$(date -u +%Y-%m-%d)"
mkdir -p "$EVID_DIR"
REPORT="$EVID_DIR/classification-calibration-${DATE}${PROFILE_SUFFIX}.md"
LOG="$(mktemp)"
# A red run keeps its log next to the report (release 34, main-tip tie-breaker 4 Dec: the log of the red that needed
# explaining was deleted with the run). A green run's log is in the report itself, so it is removed.
KEEP_LOG=0
RED_LOG="$EVID_DIR/classification-calibration-${DATE}${PROFILE_SUFFIX}-red.log"
keep_or_remove_log() {
  if [ "$KEEP_LOG" = 1 ] && cp "$LOG" "$RED_LOG" 2>/dev/null; then
    echo "CALIBRATION: the run's log is kept at $RED_LOG" >&2
  fi
  rm -f "$LOG"
}
trap keep_or_remove_log EXIT
ran_and_failed() { KEEP_LOG=1; echo "CALIBRATION: FAILED (ran, answer bad) — $1" >&2; exit 1; }

echo "CALIBRATION: running sample_project-classify calibration test ($MANIFEST_ROWS fixtures)..." >&2
# MUST run from backend/ — cargo cannot resolve the workspace from the repo root (no root
# Cargo.toml), so a bare `cargo test` here errors `could not find Cargo.toml`, emits no
# `evaluated=` line, and the non-vacuity gate below reads evaluated=0 → a false HELD that never
# actually ran the test. Subshell the cd so the absolute $GEN/$FIXTURES/$REPORT paths are unaffected.
if ( cd "$REPO/backend" && "$REPO/scripts/test-lane.sh" cargo test ${PROFILE_ARGS[@]+"${PROFILE_ARGS[@]}"} -p sample_project-classify --test calibration -- --nocapture ) >"$LOG" 2>&1; then
  RESULT="PASS"; rc=0
else
  RESULT="FAIL"; rc=1
fi

# ---- ORDER IS THE WHOLE FIX: judge the run BEFORE judging its coverage.
# A non-zero cargo means the test did not compile, panicked, or asserted. That is RAN-AND-FAILED,
# and no value of `evaluated` may excuse it. Previously the vacuity check below ran first and
# routed every such red through held() → exit 2, which the full-surface lane then recorded as a
# benign note and still printed VERDICT=PASS.
if [ "$rc" -ne 0 ]; then
  echo "CALIBRATION: cargo exited non-zero — see the report for the captured output" >&2
  tail -30 "$LOG" >&2
  ran_and_failed "the calibration test did not pass (compile error, panic, or a GA floor missed)"
fi

# ---- non-vacuity: a GREEN run must also have evaluated the WHOLE corpus.
# Read with a SINGLE process and no pipe. The old `grep -oE … | head -1 | cut …` inverted under
# `pipefail`: once the match count grew past the pipe buffer, `head` exited first, grep took
# SIGPIPE (141), the `|| echo 0` fallback fired and APPENDED to an otherwise-correct value.
# Not anchored to the line start: libtest writes "test <name> ... " and its "ok" in separate writes, so with tests
# running in parallel under --nocapture the line can land after another test's "test <name> ... " (hypothesis for the
# 4 Dec main-tip red, whose log was not kept). The first `evaluated=<digits>` anywhere in the log is the count.
EVALUATED="$(awk 'match($0, /evaluated=[0-9]+/) {print substr($0, RSTART + 10, RLENGTH - 10); exit}' "$LOG")"
if [ -z "$EVALUATED" ]; then
  ran_and_failed "the test reported success but never printed an 'evaluated=' line (vacuous green)"
fi
if [ "$EVALUATED" != "$MANIFEST_ROWS" ]; then
  ran_and_failed "partial run: evaluated=$EVALUATED != manifest=$MANIFEST_ROWS (a partial calibration must not report a pass)"
fi

{
  echo "# Classification calibration report — $DATE${PROFILE_SUFFIX:+ (release profile)}"
  echo
  echo "- Corpus: $MANIFEST_ROWS fixtures (gen-calibration-corpus.py --scale 1.0)"
  echo "- Oracle: golden template table (hand-authored, §33 independent oracle)"
  echo "- Oracle guards: gen-calibration-corpus.py --self-test + reconcile-registry.py (both green)"
  echo "- Result: **$RESULT** (GA floors doc 12 §3.3 enforced as test assertions)"
  echo "- Evaluated: $EVALUATED (non-vacuity: == manifest rows)"
  echo
  echo '```'
  cat "$LOG"
  echo '```'
} > "$REPORT"
echo "CALIBRATION: report → $REPORT" >&2
exit "$rc"
