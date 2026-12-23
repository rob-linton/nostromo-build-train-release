#!/usr/bin/env bash
# check-tests-lane.sh — the LOCAL execution lane for the backend unit (`--lib`) + integration
# (`crates/*/tests/*.rs`) test classes, diff-scoped, against the dev PostgreSQL + Redis.
#
# WHY THIS EXISTS. The 13-job `ci-nightly.yml` that used to run the backend tests was deleted on
# 2026-08-20 (#5800; operator directive: it had grown into a fragile, full-stack overnight suite that
# required a live environment). It was re-created STATIC-ONLY on 2026-08-25 (#6261) and runs no tests.
# Unit + integration tests were always meant to run LOCALLY as part of the standard ship flow; this
# script is where they now run.
#
# IGNORED TESTS (WS-09 G071). `#[ignore]` means "never run by default". The integration pass runs
# NON-ignored tests only (`--test-args ""`, matching .claude/commands/check-tests.md: default =
# unit + non-ignored integration; never a scope-wide --include-ignored). Then ONE reviewed, by-name
# `--ignored` pass runs the binaries listed in scripts/lane-ignored-tests.tsv — the ignored suites that
# need nothing but the lane's own PostgreSQL + Redis — with every VECTORDROP_M8_* variable unset. An
# ignored test that is not listed (a 30-minute live harness, a designed-RED repro, a load proof, a
# bench, anything needing an external service) NEVER runs here: it runs by exact name through its own
# runner or the operator (scripts/check-no-ignore-allowlist.sh names each executor). A listed file that
# no longer exists, or a list the lane cannot parse, is could-not-look (exit 2). It is the creditable lane that `scripts/check-test-lane-coverage.py` maps
# the `rust unit (LIB…)` and `rust integration` classes to — it substring-searches THIS file for
# the two command signatures below, so keep them literal.
#
# SCOPE. Backend lib + integration ONLY (the ~709 + ~671 files ci-nightly used to run and that
# nothing else now executes). Adjacent classes already have lanes: BIN-target units run in
# check-bin-target-tests.sh; non-backend workspaces in check-consumer-workspaces-test.sh; the
# Playwright suites run SEPARATELY in e2e/ (E2ETesting skill), not here (operator directive
# 2026-08-20).
#
# INFRA. Dev PostgreSQL + Redis ONLY — NO .deb, NO full-stack bring-up. Each run gets a
# session-isolated DB+Redis lane via scripts/test-lane.sh (unit) and a per-binary cloned DB via
# scripts/ci-isolated-test-runner.sh (integration).
#
# FEATURES. `s3,azure` is the production feature set, but it is defined by only a few crates
# (sample_project-api, sample_project-storage[-construction], sample_storage-api). `cargo test -p <crate>
# --features s3,azure` ERRORS for any crate that does not define them, so a scoped run detects each
# crate's features from its Cargo.toml and applies s3,azure ONLY where defined.
#
# FULL TEST SURFACE (2026-10-03, [S6.6] #9049). The lane also turns on SURFACE_FEATURES, every one a crate
# defines (scoped: `<feature>`; whole-backend: `<crate>/<feature>`). Without them 18 binaries failed on every
# run and 30 test files compiled to nothing (`#![cfg(feature = "test-license-injection")]`), so a lane run
# never saw that surface. The first two are test-only and change nothing else:
#   test-license-injection  lets a test verify a licence it signed with its own key: one env read inside
#                           #[cfg(feature)] (sample_project-auth/src/license.rs); with the env unset the
#                           embedded key is used. Release builds never pass the feature.
#   dev-mock-storage        the in-memory sampleci-storaged client. build.rs already forces it on for every macOS
#                           build; no test asserts the daemon is absent.
# The other two are each one crate's WHOLE shipped surface (2026-10-03, S2.12): the crate's lib is
# `default = []` and its [[bin]] has `required-features`, so without the feature `-p <crate>` compiles its
# gated test files to empty binaries (22 of 23 in sampleci-inference, 45 of 46 in sampleci-mcp) and the lane
# reported them green having run nothing. With the feature the lane builds the crate the way it ships:
#   inference-engine        sampleci-inference only. Nothing depends on sampleci-inference, so `--all` changes no
#                           other crate.
#   mcp-server              sampleci-mcp only. A workspace build already had it on (sample_project-api's dev-dependency
#                           on sampleci-mcp), so `--all` is unchanged; the scoped `-p sampleci-mcp` run was not.
# And one more test-only switch (2026-10-28, #81021; XO directive 3: no gated-off component during verification):
#   test-harness            sample_project-api only. Builds the test-only `dlm-gateway-probe` bin (`required-features`)
#                           and turns on `pr_2026_07_22_nas_dlm_two_gateway_tests.rs`; the stress test spawns the
#                           same bin. Without it the probe did not exist, so one file compiled to nothing and the
#                           other failed `NotFound`. No release build passes it.
# W1 TRIPWIRE (XO 13 Dec, W1 golden #86424). sample_project-api's pr_2026_12_08_w1_off_is_main_tripwire_tests compares
# response bodies with a golden recorded under ci.yml's 13 sample_project-api features plus cluster-mode, so it only means
# something under exactly that set. Every run that would include it (--all, a sample_project-api crate-wide run, a narrow
# or reader pick) leaves it out, and the lane runs it once more, alone, under W1_TRIPWIRE_FEATURES; that step is graded
# like any other. Every other binary keeps the features above, and cluster-mode stays off for them (POLICY_NEVER_FEATURES).
# `--print-features <crate>|--workspace` prints the list the lane uses, so a verification recipe that drives
# the runner directly takes the same features instead of a copy that can drift.
#
# WHOLE-BACKEND RUN = CI's API FEATURES (12 Dec 2026, precut-whole-run-missing-ci-api-features). `--all` (the
# release pre-cut run) also gives sample_project-api every feature in ci.yml's sample_project-api test step (its
# `FEATURES="..."` line, or since main's fold runner (#86374) the `FEATURES:` env key of the job holding that step,
# read at run time by ci_api_features, so the two cannot drift). Without them the pre-cut
# run compiled 7 api test files to empty binaries that reported passed=0: six behind `test-hooks` (among them
# pr_2026_11_22_au1_purge_honours_object_lock_tests) and one behind `provenance-topology`. ci.yml also turns on
# `monoio-storage` and `e2e-test-aids`; both are test or Linux-only build switches CI already runs with. A scoped
# run is unchanged: it still uses SURFACE_FEATURES plus each picked reader's own gate (reader_gate_features).
# If ci.yml has neither, `--all` stops with exit 2 rather than run with fewer features than CI.
#
# KMIP TEST SERVER (S19.7, 15 Dec 2026). Three sample_project-crypto suites talk to a real KMIP key server, Cosmian KMS
# (pr_2026_12_14_s19_1_kmip_interop_tests, pr_2026_12_15_s19_6a_kmip_cosmian_switch_tests and
# pr_2026_12_15_s19_7_kmip_shared_server_tests). They are opt-in: with KMIP_INTEROP_ADDR and KMIP_INTEROP_PKI unset
# each prints `OPT-IN:` and returns, which a grader counts as NOT RUN. When sample_project-crypto's integration tests are
# in scope (always under --all, the pre-cut run), the lane asks scripts/kmip-test-server/start.sh `check` whether this
# host's test server answers. If it does, the lane exports `start.sh env` for the runners, so the three suites run
# against it. CHECK_TESTS_LANE_KMIP picks what happens otherwise:
#   auto     (default) say so in one line and go on; the three suites then report OPT-IN, NOT RUN. The run's last
#            lines then say so again, counted: "check-tests-lane: NO DATA: <N> KMIP interop suite(s) NOT RUN (<names>):
#            <reason>". Under an explicit --all (the pre-cut run; a change whose scope widens to the whole
#            backend is not one) that is never a pass: the run exits 2 (could not look) and its
#            verdict line is "check-tests-lane: NO-DATA kmip-not-run=<N>" unless a test also failed (then FAIL, exit
#            1). A scoped run says the same line and keeps its exit code, so a change's own rows are unchanged
#   require  could not look (exit 2) with the server's own COULD-NOT-LOOK reason: set it where a run must include the
#            KMIP suites, such as the pre-cut run on a host that has the server (`start.sh fetch` at bring-up, then `start.sh start`)
#   off      no check; the last lines say "check-tests-lane: NOT RUN by choice: <N> KMIP interop suite(s) ..." and the
#            exit code is unchanged (leaving them out of a run on purpose is the caller's call, said out loud)
# A caller's own KMIP_INTEROP_ADDR and KMIP_INTEROP_PKI are kept as given and said out loud; the server is not checked.
# Only one of the two set (no suite can use half) is could-not-look under require, and NO DATA for the suites under auto.
# GitHub's scheduled full runs have no server, so there the three suites stay NOT RUN.
#
# COMMAND SIGNATURES (the coverage checker credits this lane by finding these literal strings; the
# real invocations below run exactly these):
#   unit        : cargo test --lib --all      (run scoped as `--lib -p <crate>`; whole-diff = --all)
#   integration : --test '*'                  (crates/*/tests/*.rs, via ci-isolated-test-runner.sh)
#
# NARROW SCOPE (the default; the Captain, 12 Dec 2026: "Prefer narrow tests. Prioritise narrow tests. We are running
# the full test twice a day anyway."). Whole-suite coverage comes from GitHub's twice-daily scheduled full runs and
# the release pre-cut run (`--all`). Per change, the auto-detected scope is:
#   - every crate with a changed file runs its `--lib` unit tests;
#   - its integration binaries run ONLY where the change touches them: a changed backend/crates/<c>/tests/<name>.rs
#     (or a file under tests/<name>/ when that is a binary's own module directory or main.rs) runs binary <name>; a
#     changed shared helper under tests/<dir>/ (common/, support/, ...) runs the binaries that include that directory
#     (`mod <dir>;`, or `#[path = ".../<dir>/..."]`) AND name the changed module, or a sibling module that names it
#     (`common::license`, `license::`). A changed `mod.rs` (or a sibling it re-uses) runs every binary that includes
#     the directory. A changed non-Rust file under tests/ (a fixture) runs the binaries, or the binaries of the helper
#     modules, whose source names the file; if none does, the binaries that name its directory (`fixtures/`).
#     Full-line `//` comments never select. A helper reached only through ANOTHER helper directory is not followed.
#   - a src/ (or the crate's own Cargo.toml, build.rs, ...) change with no test-file change runs the lib tests only.
#     When that lib step executes no test and no binary was picked, the crate widens to its whole integration set,
#     so a real code change is never "nothing to run".
#   - backend/Cargo.toml or backend/Cargo.lock: no longer the whole backend. Nothing extra runs for them (said out
#     loud: "covered by the twice-daily full run"); a lockfile-only change is NOTHING-TO-RUN (exit 3).
#   - backend/migrations/** or any *.sql outside a crate: sample_project-db's `--lib` tests (plus any changed test files).
#   - a reader-table row (scripts/check-tests-lane-readers.tsv) naming a binary runs that binary; a `*` row runs the
#     crate's whole integration set, as before.
# `--crate-wide` restores the earlier default: every changed crate runs ALL its integration binaries, the workspace
# manifest or lockfile widens to --all, and a migration runs the 6-crate DB set. `-p` and `--all` are unchanged.
#
# USAGE
#   scripts/check-tests-lane.sh                            # auto-detect changed backend files, NARROW scope (above)
#                  (scope = committed since merge-base(HEAD, origin/main) + working tree + index +
#                   untracked; the base SHA is printed; no fetch — a stale origin/main widens it)
#   scripts/check-tests-lane.sh --crate-wide               # auto-detect, but each changed crate runs whole (the
#                  pre-12-Dec-2026 default); combines with --plan
#   CHECK_TESTS_LANE_BASE=<branch> scripts/check-tests-lane.sh   # the same, measured from the pull request's OWN base
#                  branch (origin/<branch>: main, integration/<name> or PR/<name>). Meant for the build train's
#                  launcher, never by hand; not wired yet; unset = main. See "THE BASE BRANCH" at the scope block.
#   scripts/check-tests-lane.sh --all                      # whole backend lib + integration (heavy): the --workspace
#                  integration run leaves out sample_project-api's W1 tripwire, which then runs once alone under
#                  W1_TRIPWIRE_FEATURES (see "W1 TRIPWIRE" above)
#   scripts/check-tests-lane.sh -p sample_project-api -p sample_project-iceberg   # explicit crates
#   scripts/check-tests-lane.sh --self-test                # stub-runner self-test (scripts/test-check-tests-lane.sh)
#   scripts/check-tests-lane.sh --print-features sample_project-api   # the features the lane uses (or --workspace)
#   scripts/check-tests-lane.sh --plan [--files F...|-p C|--all]   # dry run: the crates the lane WOULD run, each with
#                  the reason it was added and its features; no cargo call (G040). With no --files/-p/--all it plans
#                  the auto-detected branch scope. In the narrow default each crate's integration selection is one
#                  "PLAN integration crate=<c> ..." line, and each picked binary one "PLAN binary crate=<c> name=<b>
#                  reason=..." line. With --crate-wide, `backend/migrations/**` or any `*.sql` adds the 6-crate DB set
#                  (check-tests.md "Changed path" table), in the plan AND in a real scoped run (one mapping, #7440).
#   scripts/check-tests-lane.sh --check-feature-policy   # every crate-level `#![cfg(feature = "x")]` gate in
#                  backend/crates/*/tests/*.rs needs a scripts/test-feature-policy.tsv row whose decision matches
#                  the lane (enable = SURFACE_FEATURES turns it on, default = the crate's default features, exclude
#                  = neither: those files compile to nothing here). 0 ok · 1 a gate with no row / a row that lies ·
#                  2 the tsv is missing or malformed, or no gate was found (could not look).
#
# EXIT: 0 everything in scope ran and passed, with at least one test executed · 1 a test FAILED · 3 NOTHING-TO-RUN:
# a scoped run with no backend change, or whose crates executed no test ("check-tests-lane: NOTHING-TO-RUN scope=...",
# XO 2 Dec: never a pass) · 2
# could-not-look / vacuous (e.g. --all selected zero binaries — a broken detector — the runner
# REFUSED to run a crate's integration tests, or the auto-detect merge-base could not be computed:
# never a pass).
# A bin-only crate (no lib target) skips the `--lib` step; a crate with no integration test targets
# is "nothing to run" (runner exit 4) — both legitimate, both said out loud. In the reviewed --ignored
# pass a runner exit 4 is NOT ok: the listed files were checked to exist, so selecting none of them
# means the pass could not look (exit 2).
#
# NIST CM-3, SA-11.
set -uo pipefail

# ── Signer verdict (XO, 2 Dec 2026) ──────────────────────────────────────────────────────────────
# The LAST line of a gate run is "check-tests-lane: PASS" only when the run ends on its success path with exit 0
# (and, where the success line carries a count, that count is at least 1). Every other end prints "check-tests-lane: FAIL";
# a HUP, INT or TERM prints "check-tests-lane: FAIL signal=<NAME>". A scoped run with nothing in scope prints "check-tests-lane: NOTHING-TO-RUN scope=<crates|none>" and exits 3, never PASS. Exit codes are unchanged. Modes whose output a caller
# reads (a list, a plan, a self-test, help) print no verdict. The gate runs as a child in its own process group: on a
# signal the parent prints the verdict, forwards the signal to that group (cargo included, at once, never waiting for a
# step) and re-raises it on itself, so a caller still sees death by the signal. Proved by scripts/test-gate-verdict-lines.sh.
VERDICT_STEM="check-tests-lane"; VERDICT_OK=0; VERDICT_SIG=""; VERDICT_NTR=""; VERDICT_NODATA=""; KMIP_NOT_RUN_WHY=""
verdict_line() {
    [ -n "$VERDICT_STEM" ] && [ -z "${VERDICT_DONE:-}" ] || return 0
    VERDICT_DONE=1  # one verdict per process: nothing after it can bury it (XO 2 Dec)
    # A FAIL starts a new line: a run killed mid-printf must not glue the verdict onto its last row.
    if [ -n "$VERDICT_SIG" ]; then printf '\n%s: FAIL signal=%s\n' "$VERDICT_STEM" "$VERDICT_SIG"
    elif [ "$1" = 3 ] && [ -n "$VERDICT_NTR" ]; then echo "$VERDICT_STEM: NOTHING-TO-RUN scope=$VERDICT_NTR"
    elif [ "$1" = 2 ] && [ -n "$VERDICT_NODATA" ]; then echo "$VERDICT_STEM: NO-DATA $VERDICT_NODATA"
    elif [ "$1" = 0 ] && [ "$VERDICT_OK" = 1 ]; then echo "$VERDICT_STEM: PASS"
    else printf '\n%s: FAIL\n' "$VERDICT_STEM"; fi
}
if [ -z "${VERDICT_CHILD_RUN:-}" ]; then
    set -m; VERDICT_CHILD_RUN=1 bash "${BASH_SOURCE[0]}" "$@" <&0 & VERDICT_CHILD=$!; set +m
    verdict_forward() {  # <SIGNAL>: the verdict, the signal to the gate's whole process group, then to ourselves
        trap - "$1"; VERDICT_SIG="$1"; verdict_line 1
        kill -"$1" -- "-$VERDICT_CHILD" 2>/dev/null
        kill -"$1" "$$"
    }
    trap 'verdict_forward HUP' HUP; trap 'verdict_forward INT' INT; trap 'verdict_forward TERM' TERM
    wait "$VERDICT_CHILD"; exit $?
fi
unset VERDICT_CHILD_RUN
trap 'verdict_line "$?"' EXIT
trap 'VERDICT_SIG=HUP; trap - HUP; kill -HUP $$' HUP
trap 'VERDICT_SIG=INT; trap - INT; kill -INT $$' INT
trap 'VERDICT_SIG=TERM; trap - TERM; kill -TERM $$' TERM

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO" || { echo "check-tests-lane: cannot cd to $REPO" >&2; exit 2; }

# The integration harness hard-requires these; default them without clobbering a caller's values.
export KMS_PASSPHRASE="${KMS_PASSPHRASE:-test-passphrase-for-integration}"
export DB_REQUIRE_TLS="${DB_REQUIRE_TLS:-false}"
# REQUIRE_REDIS is not defaulted. ci.yml runs these suites with it unset, the harnesses set it themselves for the arms
# that need it, and the single-node suites (the four revocation-error-denies suites and the refresh pivot's dev arm)
# refuse to run when it is set from outside. Defaulted to `true` here, every whole-backend run failed them. A caller's
# own value is still inherited, and said out loud.
[ -z "${REQUIRE_REDIS+x}" ] || echo "check-tests-lane: REQUIRE_REDIS=${REQUIRE_REDIS} is inherited from the caller; the single-node suites refuse to run with it set" >&2
export DATABASE_URL="${DATABASE_URL:-postgresql://localhost/sample_project}"
CTL_REDIS_URL_SET="${REDIS_URL:+1}"; export REDIS_URL="${REDIS_URL:-redis://localhost:6379}"  # default: read only with CHECK_TESTS_LANE_REDIS_PER_SLOT=0 and REDIS_URL set (see "run")

rc=0

# Disk-bounded integration builds (DoD-3 / OD-08, 2026-10-28). ci-isolated-test-runner.sh builds, runs and deletes
# CHECK_TESTS_LANE_BATCH binaries at a time (default 25; 0 = link every binary before the first runs, the old way).
# Linking them all at once, a sample_project-api lane added over 73 GB on a 290 GB build VM and was stopped at 91%. The
# tests that run and their verdicts do not change.
LANE_BATCH="${CHECK_TESTS_LANE_BATCH:-25}"
case "$LANE_BATCH" in
  ''|*[!0-9]*) echo "check-tests-lane: CHECK_TESTS_LANE_BATCH must be a whole number (0 = build all first), got '$LANE_BATCH'" >&2; exit 2 ;;
esac
LANE_BATCH=$((10#$LANE_BATCH))
BATCH_ARGS=()
if [ "$LANE_BATCH" -gt 0 ]; then BATCH_ARGS=(--batch "$LANE_BATCH"); fi

# One test at a time inside each test binary, unit and integration, as ci.yml runs them (`--lib` and `--tests`, both
# with `-- --test-threads=1`). The tests of one binary share that binary's database and Redis db, and many change a
# shared setting (the password policy, an auth toggle). libtest's default is one thread per CPU, so on a 96-CPU build
# host they all ran at once and failed on each other's state: "Password is too short (minimum 21 characters)" from a
# neighbour's policy, an audit count of 4 for 1. The unit pass failed the same way in 7 of 13 lane runs (2 Dec 2026):
# "Too many open files" in sample_project-storage (96 tests at once under a 1024 open-file limit), a log-capture test in
# sample_project-inference that read a neighbour's line, three stream-scanner tests in sample_project-api.
# CHECK_TESTS_LANE_TEST_THREADS overrides it. It is passed as RUST_TEST_THREADS, which libtest reads when no
# --test-threads is given, so the runner's argv (`--test-args ""`, non-ignored only) and the unit pass's cargo line
# are unchanged, and a caller's own RUST_TEST_THREADS decides neither. The integration binaries still run K at a
# time, each in its own database. The reviewed --ignored pass is left as it was.
LANE_TEST_THREADS="${CHECK_TESTS_LANE_TEST_THREADS:-1}"
case "$LANE_TEST_THREADS" in
  ''|*[!0-9]*) echo "check-tests-lane: CHECK_TESTS_LANE_TEST_THREADS must be a whole number, 1 or more, got '$LANE_TEST_THREADS'" >&2; exit 2 ;;
esac
LANE_TEST_THREADS=$((10#$LANE_TEST_THREADS))
if [ "$LANE_TEST_THREADS" -lt 1 ]; then echo "check-tests-lane: CHECK_TESTS_LANE_TEST_THREADS must be a whole number, 1 or more, got '0'" >&2; exit 2; fi

# A Redis server per slot, so a binary hears only its own PUBLISHes, as under ci.yml where one binary runs at a time.
# A Redis logical database separates keys, not PUBLISH/SUBSCRIBE: on one shared server the settings-invalidate wire
# test read "storage" from the storage-settings binary in the next slot (2 of 8 whole-backend runs, 2 Dec 2026). The
# runner starts and stops the servers itself and needs redis-server on PATH. CHECK_TESTS_LANE_REDIS_PER_SLOT=0 goes
# back to the caller's Redis.
LANE_REDIS_PER_SLOT="${CHECK_TESTS_LANE_REDIS_PER_SLOT:-1}"
case "$LANE_REDIS_PER_SLOT" in
  0|1) ;;
  *) echo "check-tests-lane: CHECK_TESTS_LANE_REDIS_PER_SLOT must be 0 or 1, got '$LANE_REDIS_PER_SLOT'" >&2; exit 2 ;;
esac
REDIS_ARGS=()
if [ "$LANE_REDIS_PER_SLOT" = 1 ]; then REDIS_ARGS=(--redis-per-slot); fi

# The tck_NN tests of sample_project-iceberg's tck_conformance need a live Lakekeeper + sampleci-iceberg stack, which the
# hosts this lane runs on do not have. ci.yml's Iceberg job leaves them out with `-- --skip tck_` and says why in its
# header; the lane does the same for that one binary (its other tests run) and says so in its output. Without this
# the binary failed in every whole-backend run: the TCK fails, never skips, when its stack is absent (ICE-S0-3).
# CHECK_TESTS_LANE_RUN_TCK=1 runs them, for a host where the stack is up.
LANE_RUN_TCK="${CHECK_TESTS_LANE_RUN_TCK:-0}"
case "$LANE_RUN_TCK" in
  0|1) ;;
  *) echo "check-tests-lane: CHECK_TESTS_LANE_RUN_TCK must be 0 or 1, got '$LANE_RUN_TCK'" >&2; exit 2 ;;
esac
TCK_ARGS=()
if [ "$LANE_RUN_TCK" = 0 ]; then TCK_ARGS=(--bin-test-args "tck_conformance=--skip tck_"); fi
# kmip_interop_env: before the runs, give the S19 KMIP interop suites this host's KMIP test server (S19.7; see "KMIP
# TEST SERVER" above). Returns 2 only when CHECK_TESTS_LANE_KMIP=require and the server does not answer, or the switch
# holds a value it does not know.
kmip_interop_env() {
    local mode="${CHECK_TESTS_LANE_KMIP:-auto}" srv="$REPO/scripts/kmip-test-server/start.sh" out last
    case "$mode" in
      auto|require) ;;
      off) KMIP_NOT_RUN_WHY="CHECK_TESTS_LANE_KMIP=off"; return 0 ;;
      *) echo "check-tests-lane: CHECK_TESTS_LANE_KMIP must be auto, require or off (got '$mode')" >&2; return 2 ;;
    esac
    if [ -n "${KMIP_INTEROP_ADDR:-}" ] && [ -n "${KMIP_INTEROP_PKI:-}" ]; then
      echo "check-tests-lane: KMIP interop: KMIP_INTEROP_ADDR='${KMIP_INTEROP_ADDR}' KMIP_INTEROP_PKI='${KMIP_INTEROP_PKI}' inherited from the caller; the test server is not checked"
      return 0
    fi
    # One of the two set is the caller's choice too, but a half that no suite can use (each needs both): require
    # refuses it and auto counts the suites as NO DATA (S19.7d). The server is not asked: the caller's value wins.
    if [ -n "${KMIP_INTEROP_ADDR:-}${KMIP_INTEROP_PKI:-}" ]; then
      if [ -n "${KMIP_INTEROP_ADDR:-}" ]; then last="only KMIP_INTEROP_ADDR is set (KMIP_INTEROP_PKI is empty)"
      else last="only KMIP_INTEROP_PKI is set (KMIP_INTEROP_ADDR is empty)"; fi
      if [ "$mode" = require ]; then
        echo "check-tests-lane: KMIP interop: COULD NOT LOOK: CHECK_TESTS_LANE_KMIP=require but $last; the suites need both; no test ran" >&2
        return 2
      fi
      echo "check-tests-lane: KMIP interop: $last, inherited from the caller; the S19 KMIP interop suites report OPT-IN, NOT RUN"
      KMIP_NOT_RUN_WHY="$last"
      return 0
    fi
    if [ -f "$srv" ]; then
      out="$(bash "$srv" check 2>&1)" && out="$out"$'\n'"$(bash "$srv" env 2>&1)" && {
        last="$(grep -m1 '^KMIP-TEST-SERVER OK' <<<"$out")"
        eval "$(grep -E '^export KMIP_INTEROP_(ADDR|PKI)=[A-Za-z0-9/._:-]+$' <<<"$out")"
        if [ -n "${KMIP_INTEROP_ADDR:-}" ] && [ -n "${KMIP_INTEROP_PKI:-}" ]; then
          export KMIP_INTEROP_ADDR KMIP_INTEROP_PKI
          echo "check-tests-lane: KMIP interop: ${last:-test server OK}; the S19 KMIP interop suites run against it"
          return 0
        fi
        out="start.sh env printed no usable KMIP_INTEROP_ADDR and KMIP_INTEROP_PKI"
      }
      last="$(grep -m1 '^COULD-NOT-LOOK' <<<"$out")"; last="${last:-$(tail -n 1 <<<"$out")}"
    else
      last="no scripts/kmip-test-server/start.sh in this tree"
    fi
    if [ "$mode" = require ]; then
      echo "check-tests-lane: KMIP interop: COULD NOT LOOK: CHECK_TESTS_LANE_KMIP=require but the KMIP test server does not answer ($last); no test ran" >&2
      return 2
    fi
    echo "check-tests-lane: KMIP interop: no KMIP test server on this host ($last); the S19 KMIP interop suites report OPT-IN, NOT RUN (start one: scripts/kmip-test-server/start.sh fetch at bring-up, then start)"
    KMIP_NOT_RUN_WHY="no KMIP test server on this host ($last)"
    return 0
}
# kmip_suites: the integration-test files that opt in on KMIP_INTEROP_ADDR (the S19 KMIP interop suites), one stem per
# line, read from the tree so a new suite is counted without an edit here.
kmip_suites() {
    grep -l -E 'opt_in\([^)]*"KMIP_INTEROP_ADDR"' "$REPO"/backend/crates/*/tests/*.rs 2>/dev/null \
      | sed -E 's#.*/##; s#\.rs$##' | sort
}
# kmip_not_run_tail: the run's last lines when the KMIP suites did not run (S19.7, observer ruling 15 Dec): how many, which
# and why. Under an explicit --all (not a scope that widened to all) with CHECK_TESTS_LANE_KMIP=auto a clean run becomes could-not-look (rc 2, verdict NO-DATA), never
# a pass; a scoped run and an `off` run keep their exit code. Prints nothing when the suites had their server.
kmip_not_run_tail() {
    [ -n "$KMIP_NOT_RUN_WHY" ] || return 0
    local names n
    names="$(kmip_suites | paste -sd, -)"; n="$(kmip_suites | grep -c .)"
    if [ "$KMIP_NOT_RUN_WHY" = "CHECK_TESTS_LANE_KMIP=off" ]; then
      echo "check-tests-lane: NOT RUN by choice: $n KMIP interop suite(s) (${names:-none found}): CHECK_TESTS_LANE_KMIP=off"
      return 0
    fi
    [ "$n" -gt 0 ] || return 0
    echo "check-tests-lane: NO DATA: $n KMIP interop suite(s) NOT RUN (${names}): ${KMIP_NOT_RUN_WHY}; never a pass (start the server: scripts/kmip-test-server/start.sh fetch at bring-up, then start; or set CHECK_TESTS_LANE_KMIP=require to stop before any test)"
    if [ "$ALL_FLAG" = 1 ] && [ "$rc" -eq 0 ]; then
      rc=2; VERDICT_NODATA="kmip-not-run=$n"
    fi
}

tck_note() { # tck_note <crate|all>: say once, where the TCK's crate is in scope, that its stack-only tests were left out
  if [ "$LANE_RUN_TCK" = 0 ] && { [ "$1" = all ] || [ "$1" = sample_project-iceberg ]; }; then
    echo "check-tests-lane: NOT RUN: the tck_NN tests of tck_conformance (sample_project-iceberg) need a live Lakekeeper + sampleci-iceberg stack; ci.yml leaves them out the same way (--skip tck_). The binary's other tests run. CHECK_TESTS_LANE_RUN_TCK=1 runs them."
  fi
}

# The test surface every run builds (see FEATURES above). A crate gets each entry it defines.
# `engine` (PR-7 #9515, XO 9 Oct): sample_project-arrow-flight's DataFusion engine, behind which its Flight server and the
# decision-stream proofs (resolver suite d1b, the Flight acknowledgement test) live. Only that crate defines it, so the
# heavy compile is paid only when a change touches it (or on --all).
SURFACE_FEATURES=(test-license-injection dev-mock-storage inference-engine mcp-server engine test-harness)

# ── the W1 off-is-main tripwire runs alone, under the shipped feature set (XO 13 Dec, W1 golden #86424) ──────────────
# sample_project-api's pr_2026_12_08_w1_off_is_main_tripwire_tests compares every response body with a golden recorded under
# ONE feature set: ci.yml's 13 sample_project-api features plus cluster-mode. Some bodies are compile-time constants (GET
# /api/v1/admin/cluster/state carries cluster_mode_feature_compiled), so under any other set the binary differs from
# the golden by construction. So wherever a run would include it (the --all workspace run, a sample_project-api crate-wide
# run, a narrow or reader pick of the file, a reviewed --ignored list), the lane leaves it OUT of that run (`--exclude`,
# or dropped from the `--only` list) and runs it ONCE more, on its own, under W1_TRIPWIRE_FEATURES (run_w1_tripwire).
# That step counts in the verdict like any other step, and a run that executed no test in it is never a pass. It is the
# one place the lane builds cluster-mode: POLICY_NEVER_FEATURES (below) still binds every other binary. A tree without
# the file (main before the window merges) has nothing to exclude and no extra step.
# In plain English: one test checks answers that depend on how the server was compiled, so it gets its own run with
# the exact compile switches its recorded answers came from; every other test keeps the lane's usual switches.
W1_TRIPWIRE_CRATE=sample_project-api
W1_TRIPWIRE_BIN=pr_2026_12_08_w1_off_is_main_tripwire_tests
W1_TRIPWIRE_FEATURES="s3,azure,iceberg,s3-api,datalake-engine,block_compression_zstd,test-license-injection,dev-mock-storage,monoio-storage,provenance-topology,test-hooks,e2e-test-aids,test-harness,cluster-mode"
W1_TRIPWIRE_DUE=0; W1_TRIPWIRE_WHY=""
w1_tripwire_present() { [ -f "backend/crates/$W1_TRIPWIRE_CRATE/tests/$W1_TRIPWIRE_BIN.rs" ]; }
w1_due() { # w1_due <the run it was left out of>: the extra F14 step is owed (once, however many runs left it out)
  W1_TRIPWIRE_DUE=1
  case "; $W1_TRIPWIRE_WHY; " in *"; $1; "*) ;; *) W1_TRIPWIRE_WHY="${W1_TRIPWIRE_WHY:+$W1_TRIPWIRE_WHY; }$1" ;; esac
}

# The DB set a migration or any SQL change runs (.claude/commands/check-tests.md, "Changed path" table; G040).
DB_CRATES=(sample_project-db sample_project-api sample_storage-api vectordrop-api sample_project-audit sample_project-policy)

# scope_from_files — read changed paths on stdin; add to CRATES (with a reason in CRATE_WHY) or set MODE=all. The ONE
# mapping both a real scoped run and --plan use, so the plan cannot disagree with the run.
# NARROW (see "NARROW SCOPE" in the header): 1 = the default, 0 = --crate-wide or -p. TEST_PATHS[c] collects the
# changed paths under backend/crates/<c>/tests/ (relative to tests/, one per line) for narrow_resolve; WS_ONLY the
# workspace manifest/lockfile paths that no longer widen the run; CRATE_WIDE[c]=1 a crate that runs its whole
# integration set even in the narrow default (a `*` reader row); NARROW_BINS[c] the picked binaries, each with its
# reason in BIN_WHY[<c>/<b>]; NARROW_NOTES[c] what the selection said about a changed test file it ran nothing for.
NARROW=1
declare -a WS_ONLY=()
declare -A TEST_PATHS=() CRATE_WIDE=() NARROW_BINS=() BIN_WHY=() NARROW_NOTES=()
declare -A CRATE_WHY=()
declare -a MANIFEST_FILES=()
scope_from_files() {
  local f c
  while IFS= read -r f; do
    [ -n "$f" ] || continue
    case "$f" in
      backend/Cargo.toml|backend/Cargo.lock)
        if [ "$NARROW" = 1 ]; then WS_ONLY+=("$f"); else MANIFEST_FILES+=("$f"); fi ;;   # --crate-wide: resolved by manifest_scope
      backend/crates/*/*) c="${f#backend/crates/}"; c="${c%%/*}"; CRATES+=("$c"); CRATE_WHY[$c]="${CRATE_WHY[$c]:-$f}"
        case "$f" in backend/crates/"$c"/tests/?*) TEST_PATHS[$c]="${TEST_PATHS[$c]:-}${f#backend/crates/"$c"/tests/}"$'\n' ;; esac ;;
      backend/migrations/*|*.sql)
        if [ "$NARROW" = 1 ]; then
          CRATES+=(sample_project-db); CRATE_WHY[sample_project-db]="${CRATE_WHY[sample_project-db]:-$f (migration: sample_project-db lib)}"
        else
          for c in "${DB_CRATES[@]}"; do CRATES+=("$c"); CRATE_WHY[$c]="${CRATE_WHY[$c]:-$f (DB set)}"; done
        fi ;;
    esac
    case "$f" in backend/*) ;; *) OUTSIDE_PATHS+=("$f") ;; esac
  done
}

# manifest_scope <base>: a change to backend/Cargo.toml or backend/Cargo.lock (MANIFEST_FILES) runs the crates whose
# dependencies changed and their dependants, from scripts/tests-lane-deps.py (observer route 2, 6 Dec 2026). Before,
# either file meant the whole backend; on the chat branches the lock changes in most heads. Fail-wide: when the
# dependency diff cannot be computed, or the change is one the helper does not model ([profile], [patch], members), the
# lane runs --all and the reason says why. With no base (--plan --files) a manifest file stays --all.
manifest_scope() {
  local base="$1" out rc kind c why n=0
  [ ${#MANIFEST_FILES[@]} -gt 0 ] || return 0
  out="$(python3 "$REPO/scripts/tests-lane-deps.py" --base "$base" 2>/dev/null)"; rc=$?
  if [ "$rc" != 0 ] || ! grep -qE $'^(ALL|END)\t' <<<"$out"; then
    MODE="all"; ALL_WHY="${MANIFEST_FILES[-1]} (dependency diff could not be computed: helper rc=$rc)"; return 0
  fi
  if grep -q $'^ALL\t' <<<"$out"; then
    MODE="all"; ALL_WHY="${MANIFEST_FILES[-1]} ($(grep -m1 $'^ALL\t' <<<"$out" | cut -f2-))"; return 0
  fi
  while IFS=$'\t' read -r kind c why; do
    [ "$kind" = CRATE ] && [ -n "$c" ] || continue
    CRATES+=("$c"); CRATE_WHY[$c]="${CRATE_WHY[$c]:-$why}"; n=$((n + 1))
  done <<<"$out"
  echo "check-tests-lane: ${MANIFEST_FILES[*]} changed: $n crate(s) from the dependency diff (scripts/tests-lane-deps.py)"
}

# NARROW_PY: the narrow selection for ONE crate. argv[1] = backend/crates/<c>/tests; stdin = the changed paths
# relative to it. Prints "BIN<TAB><binary><TAB><reason>" per picked binary and "NOTE<TAB>-<TAB><text>" for a changed
# file that picks nothing. Rules: the header's "NARROW SCOPE". Reads only files; no cargo call.
NARROW_PY="$(cat <<'PY'
import os, re, sys
root = sys.argv[1]
changed = [l.rstrip("\n") for l in sys.stdin if l.strip()]
W = r'(?<![A-Za-z0-9_])%s(?![A-Za-z0-9_])'
def strip(t):  # full-line comments (//, ///, //!) never select a binary
    return "\n".join(l for l in t.splitlines() if not l.lstrip().startswith("//"))
def read(p):
    try:
        with open(p, encoding="utf-8", errors="replace") as fh:
            return strip(fh.read())
    except OSError:
        return ""
def rs_under(d):
    out = []
    for dp, dns, fns in os.walk(d):
        dns.sort()
        out += [os.path.join(dp, f) for f in sorted(fns) if f.endswith(".rs")]
    return out
bins = {}
if os.path.isdir(root):
    for n in sorted(os.listdir(root)):
        p = os.path.join(root, n)
        if n.endswith(".rs") and os.path.isfile(p):
            b = n[:-3]
            bins[b] = [p] + (rs_under(os.path.join(root, b)) if os.path.isdir(os.path.join(root, b)) else [])
        elif os.path.isdir(p) and os.path.isfile(os.path.join(p, "main.rs")) and not os.path.isfile(p + ".rs"):
            bins[n] = rs_under(p)
src = {b: "\n".join(read(f) for f in fs) for b, fs in bins.items()}
sel, notes = {}, []
def add(b, why):
    if b in bins and b not in sel:
        sel[b] = why
def mentions(text, word):
    return re.search(W % re.escape(word), text) is not None
def mod_decl(m):
    return re.compile(r'(?m)^\s*(?:pub(?:\([^)]*\))?\s+)?mod\s+%s\s*;' % re.escape(m))
ANY_MOD = re.compile(r'^\s*(?:pub(?:\([^)]*\))?\s+)?mod\s+[A-Za-z0-9_]+\s*;\s*$')
def path_attr(rel):
    return re.compile(r'#\[path\s*=\s*"(?:[^"]*/)?%s"\s*\]' % re.escape(rel))
def helper(d, sub, why):
    """A changed module <sub> of helper directory tests/<d>/ ("mod" = its mod.rs)."""
    ddir = os.path.join(root, d)
    sibs = {}
    if os.path.isdir(ddir):
        for f in sorted(os.listdir(ddir)):
            fp = os.path.join(ddir, f)
            if f.endswith(".rs") and os.path.isfile(fp):
                sibs[f[:-3]] = read(fp)
            elif os.path.isdir(fp):
                sibs[f] = "\n".join(read(x) for x in rs_under(fp))
    if sub == "mod":
        aff, whole = {"mod"}, True
    else:
        aff, grew = {sub}, True
        while grew:  # the sibling modules that name a changed one use it: they changed too
            grew = False
            for n, t in sibs.items():
                if n != "mod" and n not in aff and any(mentions(t, a) for a in aff):
                    aff.add(n); grew = True
        modtxt = "\n".join(l for l in sibs.get("mod", "").splitlines() if not ANY_MOD.match(l))
        whole = any(mentions(modtxt, a) for a in aff)  # mod.rs itself uses (re-exports) a changed module
    inc_mod, inc_path = mod_decl(d), path_attr(d + "/mod.rs")
    for b in sorted(bins):
        s = src[b]
        if inc_mod.search(s) or inc_path.search(s):
            if whole:
                add(b, "%s; it includes tests/%s/" % (why, d))
            else:
                hit = sorted(a for a in aff if mentions(s, a))
                if hit:
                    add(b, "%s; it includes tests/%s/ and names %s" % (why, d, ",".join(hit)))
        for a in sorted(aff):
            if a != "mod" and path_attr("%s/%s.rs" % (d, a)).search(s):
                add(b, "%s; it includes tests/%s/%s.rs by #[path]" % (why, d, a))
def data_file(rel, why):
    base, n0 = os.path.basename(rel), len(sel)
    for b in sorted(bins):
        if base in src[b]:
            add(b, "%s; it names %s" % (why, base))
    for hd in sorted(os.listdir(root)) if os.path.isdir(root) else []:
        hp = os.path.join(root, hd)
        if hd in bins or not os.path.isdir(hp):
            continue
        for f in rs_under(hp):
            if base in read(f):
                sub = os.path.relpath(f, hp).split(os.sep)[0]
                sub = sub[:-3] if sub.endswith(".rs") else sub
                helper(hd, sub, "%s; tests/%s/%s names %s" % (why, hd, os.path.relpath(f, hp), base))
    parts = rel.split("/")
    if len(sel) == n0 and len(parts) > 1 and not base.endswith(".md") and not base.startswith("."):
        for b in sorted(bins):
            if parts[0] + "/" in src[b]:
                add(b, "%s; no test names %s, and it names %s/" % (why, base, parts[0]))
    if len(sel) == n0:
        notes.append("tests/%s: no test names it: nothing run for it" % rel)
for rel in changed:
    why = "tests/%s changed" % rel
    parts = rel.split("/")
    n0 = len(sel)
    if len(parts) == 1:
        f = parts[0]
        if not f.endswith(".rs"):
            data_file(rel, why); continue
        b = f[:-3]
        add(b, why)
        for o in sorted(bins):  # a top-level file another binary includes as a module (`mod <b>;`, #[path = "<b>.rs"])
            if o != b and (mod_decl(b).search(src[o]) or path_attr(f).search(src[o])):
                add(o, "%s; it includes %s as a module" % (why, f))
        if len(sel) == n0 and b not in sel:
            notes.append("tests/%s: no such binary now (removed) and nothing includes it: nothing run for it" % rel)
        continue
    d = parts[0]
    if d in bins:  # tests/<d>.rs's own module directory, or tests/<d>/main.rs
        add(d, why)
    if not rel.endswith(".rs"):
        data_file(rel, why); continue
    sub = parts[1][:-3] if len(parts) == 2 else parts[1]
    if not (d in bins and sub == "main"):
        helper(d, sub, why)
    if len(sel) == n0 and d not in sel:
        notes.append("tests/%s: no binary includes it: nothing run for it" % rel)
for b in sorted(sel):
    print("BIN\t%s\t%s" % (b, sel[b]))
for n in notes:
    print("NOTE\t-\t%s" % n)
PY
)"

# narrow_resolve: fill NARROW_BINS/BIN_WHY/NARROW_NOTES for every crate in CRATES (narrow default only). Run once,
# after CRATES is sorted, by both a real scoped run and --plan (one mapping). A selection that cannot be computed is
# could-not-look (exit 2), never "lib only".
narrow_resolve() {
  [ "$NARROW" = 1 ] && [ "$MODE" != "all" ] || return 0
  local c out kind b why
  for c in ${CRATES[@]+"${CRATES[@]}"}; do
    [ -z "${CRATE_WIDE[$c]:-}" ] || continue
    [ -n "${TEST_PATHS[$c]:-}" ] || continue
    if ! out="$(printf '%s' "${TEST_PATHS[$c]}" | python3 -c "$NARROW_PY" "backend/crates/$c/tests")"; then
      echo "check-tests-lane: could not compute the narrow test selection for $c: could not look." >&2
      exit 2
    fi
    while IFS=$'\t' read -r kind b why; do
      case "$kind" in
        BIN) NARROW_BINS[$c]="${NARROW_BINS[$c]:-}${NARROW_BINS[$c]:+ }$b"; BIN_WHY[$c/$b]="$why" ;;
        NOTE) NARROW_NOTES[$c]="${NARROW_NOTES[$c]:-}${why}"$'\n' ;;
      esac
    done <<< "$out"
  done
}

# ws_only_note: say out loud that the workspace manifest / lockfile no longer widens the narrow run.
ws_only_note() {
  [ "$NARROW" = 1 ] && [ ${#WS_ONLY[@]} -gt 0 ] || return 0
  local f
  for f in "${WS_ONLY[@]}"; do
    case "$f" in
      backend/Cargo.lock) echo "check-tests-lane: $f changed: lockfile only: covered by the twice-daily full run (narrow scope runs nothing extra for it; --crate-wide widens it to --all)" ;;
      *) echo "check-tests-lane: $f changed: workspace manifest: covered by the twice-daily full run (narrow scope runs nothing extra for it; a crate whose own Cargo.toml changed runs its lib tests; --crate-wide widens it to --all)" ;;
    esac
  done
}

# readers_from_paths: a changed file OUTSIDE backend/ that a backend test reads selects that test
# (scripts/check-tests-lane-readers.tsv; observer ruling 5 Dec 2026). A row naming a binary runs just that binary
# (READER_BINS); a `*` row runs the whole crate. An unreadable table is could-not-look (exit 2), never "nothing".
declare -a OUTSIDE_PATHS=()
declare -A READER_BINS=() READER_WHY=()
readers_from_paths() {
  [ ${#OUTSIDE_PATHS[@]} -gt 0 ] || return 0
  local out line _r c b f
  if ! out="$(printf '%s\n' "${OUTSIDE_PATHS[@]}" | python3 "$REPO/scripts/check-tests-lane-readers.py" --select)"; then
    echo "check-tests-lane: could not read scripts/check-tests-lane-readers.tsv: could not look." >&2
    printf '%s\n' "$out" >&2
    exit 2
  fi
  while IFS=' ' read -r _r c b f; do
    [ "$_r" = READ ] || continue
    if [ "$b" = "*" ]; then
      # Which binary reads it is not recorded, so even the narrow default runs the crate's whole integration set.
      CRATES+=("$c"); CRATE_WHY[$c]="${CRATE_WHY[$c]:-$f (a test of this crate reads it)}"; CRATE_WIDE[$c]=1
    else
      case " ${READER_BINS[$c]:-} " in *" $b "*) ;; *) READER_BINS[$c]="${READER_BINS[$c]:-}${READER_BINS[$c]:+ }$b" ;; esac
      READER_WHY[$c]="${READER_WHY[$c]:-$f}"
    fi
  done <<< "$out"
}

# floor_ran <log>: N from the runner's "[floor] per-binary: N ran >=1 test" line (scripts/lane-binary-floor.py),
# 0 when the line is absent. A runner exit 0 proves no test ran: a binary compiled out by a feature the lane does not
# turn on, or holding only #[ignore] tests, is NOT-COVERED and still exits 0. Only N >= 1 counts as executed.
floor_ran() {
  local n
  n="$(sed -nE 's/^\[floor\] per-binary: ([0-9]+) ran .*/\1/p' "$1" 2>/dev/null | tail -n 1)"
  echo "${n:-0}"
}

# Features a reader is never built with, whatever its gate says (observer ruling 10 Dec, recorded in MASTER_PLAN §2):
# the Captain's single-server order ("EXAMPLEORG IS A ONE SERVER PRODUCT INITIALLY", 24 Nov) binds test rows, so a
# cluster-mode reader is never compiled. It is listed as "not run by policy" and counted, never dropped in silence.
# The one ruled exception is the W1 tripwire step (run_w1_tripwire; XO 13 Dec, W1 golden #86424): that single binary,
# alone, under W1_TRIPWIRE_FEATURES. This list still binds every other binary.
POLICY_NEVER_FEATURES="${CTL_POLICY_NEVER_FEATURES:-cluster-mode}"
policy_never() { case " $POLICY_NEVER_FEATURES " in *" $1 "*) return 0 ;; esac; return 1; }

# reader_policy_bins <crate>: the crate's picked reader binaries whose crate-level `#![cfg(...)]` gate names a
# POLICY_NEVER feature (a not(...) gate does not count: it compiles WITHOUT the feature). One per line.
reader_policy_bins() {
  local c="$1" b f line x
  for b in ${READER_BINS[$c]}; do
    for f in "backend/crates/$c/tests/$b.rs" "backend/crates/$c/tests/$b/main.rs"; do
      [ -f "$f" ] || continue
      while IFS= read -r line; do
        case "$line" in *"not("*) continue ;; esac
        for x in $(grep -oE 'feature[[:space:]]*=[[:space:]]*"[^"]+"' <<< "$line" | sed -E 's/.*"([^"]+)"/\1/'); do
          policy_never "$x" && { echo "$b $x"; break 2; }
        done
      done < <(grep -E '^[[:space:]]*#!\[cfg\(' "$f")
    done
  done
}

# reader_gate_features <crate>: the features named by a crate-level `#![cfg(...)]` gate in the crate's picked reader
# files, comma-separated, each only if the crate defines it. A reader picked by the table runs with its own gate's
# feature even when the lane leaves that feature off for a whole-crate run: without it the file compiles to an empty
# binary and the run is NOT-COVERED (#85934, #85858). A POLICY_NEVER feature is never added (reader_policy_bins lists
# those readers instead). A gate with not(...) adds nothing (turning a named feature on could compile the file OUT),
# and a feature the crate does not define is reported; both keep the binary NOT-COVERED, which the floor still
# refuses. Notes go to stderr; stdout is the list alone.
reader_gate_features() {
  local c="$1" b f line x out=()
  for b in ${READER_BINS[$c]}; do
    for f in "backend/crates/$c/tests/$b.rs" "backend/crates/$c/tests/$b/main.rs"; do
      [ -f "$f" ] || continue
      while IFS= read -r line; do
        case "$line" in *"not("*) echo "  readers($c): $b gate '$line' has not(...): no feature added" >&2; continue ;; esac
        for x in $(grep -oE 'feature[[:space:]]*=[[:space:]]*"[^"]+"' <<< "$line" | sed -E 's/.*"([^"]+)"/\1/'); do
          policy_never "$x" && continue
          if crate_defines "$c" "$x"; then
            case " ${out[*]:-} " in *" $x "*) ;; *) out+=("$x") ;; esac
          else echo "  readers($c): $b is gated on feature '$x', which $c does not define: it stays compiled out" >&2; fi
        done
      done < <(grep -E '^[[:space:]]*#!\[cfg\(' "$f")
    done
  done
  local IFS=,
  echo "${out[*]:-}"
}

# run_readers: the reader binaries of a crate (integration only: no lib step, since no source of the crate changed).
# A crate already in CRATES that runs whole needs nothing here; in the narrow default a crate in CRATES runs its readers
# here too, less the binaries its own narrow selection already runs.
run_readers() {
  local c="$1" feats gate x re irc flog nran b pb pf run=()
  # Readers gated on a POLICY_NEVER feature: listed and counted, never built.
  declare -A pol=()
  while read -r pb pf; do
    [ -n "$pb" ] || continue
    pol[$pb]=1; LANE_POLICY_NOT_RUN=$((LANE_POLICY_NOT_RUN + 1))
    echo "  readers($c): $pb not run by policy (single-server order: gated on $pf, which test rows never build); counted, not executed"
  done < <(reader_policy_bins "$c")
  local w1=0
  for b in ${READER_BINS[$c]}; do
    [ -z "${pol[$b]:-}" ] || continue
    case " ${NARROW_BINS[$c]:-} " in *" $b "*) echo "  readers($c): $b already runs in the narrow selection of $c"; continue ;; esac
    if [ "$c" = "$W1_TRIPWIRE_CRATE" ] && [ "$b" = "$W1_TRIPWIRE_BIN" ]; then
      echo "  readers($c): $b left out of this run: it runs alone under the W1 feature set (w1-tripwire step below)"
      w1_due "the reader run of $c"; w1=1; continue
    fi
    run+=("$b")
  done
  if [ ${#run[@]} -eq 0 ] && { [ -n "${NARROW_BINS[$c]:-}" ] || [ "$w1" = 1 ]; }; then return 0; fi
  if [ ${#run[@]} -eq 0 ]; then
    echo "  readers($c): every picked reader is not run by policy; nothing executed for $c (not counted as executed)"
    return 0
  fi
  feats="$(crate_features "$c")"
  gate="$(reader_gate_features "$c")"
  for x in ${gate//,/ }; do
    case ",$feats," in *",$x,"*) ;; *) feats="${feats:+$feats,}$x" ;; esac
  done
  re="^($(IFS='|'; echo "${run[*]}"))\$"
  echo "-- readers: $c ${run[*]} (they read ${READER_WHY[$c]}; features: ${feats:-none}${gate:+; added for the reader cfg gates: $gate}) --"
  flog="$(mktemp)"
  RUST_TEST_THREADS="$LANE_TEST_THREADS" scripts/ci-isolated-test-runner.sh --select "-p $c" --features "$feats" --only "$re" --test-args "" ${BATCH_ARGS[@]+"${BATCH_ARGS[@]}"} ${REDIS_ARGS[@]+"${REDIS_ARGS[@]}"} ${TCK_ARGS[@]+"${TCK_ARGS[@]}"} | tee "$flog"
  irc=${PIPESTATUS[0]}
  nran="$(floor_ran "$flog")"; rm -f "$flog"
  case "$irc" in
    0) if [ "$nran" -ge 1 ]; then echo "  readers($c): ok ($nran binary(ies) ran a test)"; LANE_EXECUTED=$((LANE_EXECUTED + 1))
       else echo "  readers($c): no test ran (runner exit 0, floor: 0 binaries ran a test; NOT-COVERED above); not counted as executed"; fi ;;
    1) echo "  readers($c): FAILED"; rc=1 ;;
    2|4) echo "  readers($c): COULD NOT RUN or VACUOUS (runner exit $irc: the table names a binary the runner did not find or that ran no test); never scored as a pass"
       [ "$rc" -eq 1 ] || rc=2 ;;
    3) echo "  readers($c): BUILD FAILED"; rc=1 ;;
    *) echo "  readers($c): unexpected exit $irc"; rc=1 ;;
  esac
}

# reader_only_crates: the crates READER_BINS names whose readers need their own run, one per line: those not in
# CRATES, and (narrow default) those in CRATES that do not run their whole integration set.
reader_only_crates() {
  local c
  for c in "${!READER_BINS[@]}"; do
    case " ${CRATES[*]:-} " in
      *" $c "*) [ "$NARROW" = 1 ] && [ -z "${CRATE_WIDE[$c]:-}" ] && echo "$c" ;;
      *) echo "$c" ;;
    esac
  done | sort
}

# run_w1_tripwire: the one extra step the W1 block above owes, when a run left the tripwire out (W1_TRIPWIRE_DUE=1).
# `-p sample_project-api --features <W1_TRIPWIRE_FEATURES> --only ^<tripwire>$`: exactly that binary, by name, under the
# golden's feature set. Graded like every other step; runner exit 0 with the floor at 0 binaries run is could-not-look
# (rc 2), never a pass: the file carries no feature gate, so under these features it must run.
run_w1_tripwire() {
  [ "$W1_TRIPWIRE_DUE" = 1 ] || return 0
  local irc flog nran
  echo "-- w1-tripwire: $W1_TRIPWIRE_CRATE $W1_TRIPWIRE_BIN alone (left out of: $W1_TRIPWIRE_WHY; features: $W1_TRIPWIRE_FEATURES; XO 13 Dec, W1 golden #86424) --"
  flog="$(mktemp)"
  RUST_TEST_THREADS="$LANE_TEST_THREADS" scripts/ci-isolated-test-runner.sh --select "-p $W1_TRIPWIRE_CRATE" --features "$W1_TRIPWIRE_FEATURES" --only "^${W1_TRIPWIRE_BIN}\$" --test-args "" ${BATCH_ARGS[@]+"${BATCH_ARGS[@]}"} ${REDIS_ARGS[@]+"${REDIS_ARGS[@]}"} | tee "$flog"
  irc=${PIPESTATUS[0]}
  nran="$(floor_ran "$flog")"; rm -f "$flog"
  case "$irc" in
    0) if [ "$nran" -ge 1 ]; then echo "  w1-tripwire: ok ($nran binary ran a test)"; LANE_EXECUTED=$((LANE_EXECUTED + 1))
       else echo "  w1-tripwire: no test ran (runner exit 0, floor: 0 binaries ran a test); could not look, never a pass"; [ "$rc" -eq 1 ] || rc=2; fi ;;
    1) echo "  w1-tripwire: FAILED"; rc=1 ;;
    2|4) echo "  w1-tripwire: COULD NOT RUN or VACUOUS (runner exit $irc; its reason is above); never scored as a pass"
       [ "$rc" -eq 1 ] || rc=2 ;;
    3) echo "  w1-tripwire: BUILD FAILED"; rc=1 ;;
    *) echo "  w1-tripwire: unexpected exit $irc"; rc=1 ;;
  esac
}

# w1_plan_why: for --plan, the runs that would leave the tripwire out (the same rules run_crate, run_crate_narrow,
# run_readers and the --all branch apply), "; "-joined; empty when none would. A narrow crate whose lib step executes
# no test widens at run time; the plan cannot know that and says so on its integration line.
w1_plan_why() {
  w1_tripwire_present || return 0
  local c="$W1_TRIPWIRE_CRATE" out=()
  if [ "$MODE" = all ]; then echo "the --workspace integration run"; return 0; fi
  case " ${CRATES[*]:-} " in
    *" $c "*)
      if [ "$NARROW" = 0 ] || [ -n "${CRATE_WIDE[$c]:-}" ]; then out+=("the crate-wide run of $c")
      else case " ${NARROW_BINS[$c]:-} " in *" $W1_TRIPWIRE_BIN "*) out+=("the narrow run of $c") ;; esac; fi ;;
  esac
  case " ${READER_BINS[$c]:-} " in
    *" $W1_TRIPWIRE_BIN "*) case " ${NARROW_BINS[$c]:-} " in *" $W1_TRIPWIRE_BIN "*) ;; *)
      grep -qx "$c" < <(reader_only_crates) && out+=("the reader run of $c") ;; esac ;;
  esac
  local IFS=';'; local s="${out[*]:-}"; echo "${s//;/; }"
}

# check_feature_policy — the census behind --check-feature-policy (G040 step 5). The oracle is the test authors' own
# gates and each crate's Cargo.toml, not the tsv.
check_feature_policy() {
  python3 - "${CTL_FEATURE_POLICY:-scripts/test-feature-policy.tsv}" "${SURFACE_FEATURES[*]}" <<'PY'
import glob, os, re, sys

tsv, surface = sys.argv[1], set(sys.argv[2].split())
HEADER = ["crate", "feature", "decision", "reason"]
try:
    lines = [l.rstrip("\n") for l in open(tsv, encoding="utf-8")]
except OSError as e:
    print("FEATURE-POLICY COULD NOT LOOK: cannot read %s (%s)" % (tsv, e)); sys.exit(2)
rows = [l for l in lines if l.strip() and not l.startswith("#")]
if not rows or rows[0].split("\t") != HEADER:
    print("FEATURE-POLICY COULD NOT LOOK: %s has no header %s" % (tsv, "\t".join(HEADER))); sys.exit(2)
policy = {}
for n, r in enumerate(rows[1:], start=2):
    f = r.split("\t")
    if len(f) != 4 or f[2] not in ("enable", "default", "exclude") or not f[3].strip():
        print("FEATURE-POLICY COULD NOT LOOK: %s row %d is not crate<TAB>feature<TAB>enable|default|exclude<TAB>reason: %r"
              % (tsv, n, r[:100])); sys.exit(2)
    policy[(f[0], f[1])] = f[2]

def features(crate):
    keys, default, sect, buf = set(), set(), "", None
    try:
        text = open("backend/crates/%s/Cargo.toml" % crate, encoding="utf-8").read()
    except OSError:
        return keys, default
    for line in text.splitlines():
        t = line.split("#", 1)[0].strip()
        if buf is not None:
            buf += t
            if "]" in t:
                default.update(re.findall(r'"([^"]+)"', buf)); buf = None
            continue
        if t.startswith("["):
            sect = t; continue
        m = re.match(r'"?([A-Za-z0-9_-]+)"?\s*=', t)
        if sect == "[features]" and m:
            keys.add(m.group(1))
            if m.group(1) == "default":
                buf = t.split("=", 1)[1]
                if "]" in buf:
                    default.update(re.findall(r'"([^"]+)"', buf)); buf = None
    return keys, default

gates = {}
for path in sorted(glob.glob("backend/crates/*/tests/*.rs") + glob.glob("backend/crates/*/tests/*/main.rs")):
    crate = path.split("/")[2]
    for line in open(path, encoding="utf-8", errors="replace"):
        if re.match(r"\s*#!\[cfg\(", line):
            for feat in re.findall(r'feature\s*=\s*"([^"]+)"', line):
                gates.setdefault((crate, feat), []).append(path)
if not gates:
    print("FEATURE-POLICY COULD NOT LOOK: no crate-level feature gate found under backend/crates/*/tests (wrong cwd?)")
    sys.exit(2)
bad = []
for (crate, feat), files in sorted(gates.items()):
    d = policy.get((crate, feat))
    if d is None:
        bad.append("NO ROW   %s %s: %d gated file(s), e.g. %s" % (crate, feat, len(files), files[0])); continue
    keys, default = features(crate)
    want = "enable" if feat in surface and feat in keys else ("default" if feat in default else "exclude")
    if d != want:
        bad.append("WRONG    %s %s: the row says %s, the lane does %s (%d file(s), e.g. %s)"
                   % (crate, feat, d, want, len(files), files[0]))
for (crate, feat) in sorted(set(policy) - set(gates)):
    print("FEATURE-POLICY WARN stale row %s %s: no test file is gated on it any more" % (crate, feat))
for (crate, feat), files in sorted(gates.items()):
    if policy.get((crate, feat)) == "exclude":
        print("FEATURE-POLICY NOT-COVERED %s %s: %d file(s) compile to nothing in the lane" % (crate, feat, len(files)))
for b in bad:
    print("FEATURE-POLICY FAIL " + b)
print("FEATURE-POLICY %s: %d gate(s) in %d file(s), %d row(s)"
      % ("FAIL" if bad else "ok", len(gates), len({f for v in gates.values() for f in v}), len(policy)))
sys.exit(1 if bad else 0)
PY
}

# crate_defines <crate> <feature> — 0 if backend/crates/<crate>/Cargo.toml's [features] table has a key
# named <feature>, else 1.
crate_defines() {
  local toml="backend/crates/$1/Cargo.toml"
  [ -f "$toml" ] || return 1
  awk -v want="$2" '
      /^\[features\]/ {f=1; next}
      /^\[/           {f=0}
      f && /=/ { k=$0; sub(/=.*/, "", k); gsub(/[[:space:]"]/, "", k); if (k == want) found=1 }
      END {exit !found}' "$toml"
}

# crate_features <crate> -> "s3,azure" if the crate defines BOTH, plus every SURFACE_FEATURES entry it
# defines; "" (default features) if none. Prevents the `does not contain these features` error.
crate_features() {
  local c="$1" f out=()
  if crate_defines "$c" s3 && crate_defines "$c" azure; then out+=(s3 azure); fi
  for f in "${SURFACE_FEATURES[@]}"; do crate_defines "$c" "$f" && out+=("$f"); done
  local IFS=,
  echo "${out[*]}"
}

# workspace_features -> "s3,azure" plus "<crate>/<feature>" for every workspace member that defines a
# SURFACE_FEATURES entry (cargo accepts package-qualified features with --workspace; measured 2026-10-03).
workspace_features() {
  local d c f api out=(s3 azure)
  api="$(ci_api_features)" || return 1
  for d in backend/crates/*/; do
    c="$(basename "$d")"
    grep -q "\"crates/$c\"" backend/Cargo.toml 2>/dev/null || continue
    for f in "${SURFACE_FEATURES[@]}"; do crate_defines "$c" "$f" && out+=("$c/$f"); done
  done
  # sample_project-api: every feature of ci.yml's api test step too (header: WHOLE-BACKEND RUN = CI's API FEATURES).
  for f in ${api//,/ }; do
    case " ${out[*]} " in *" sample_project-api/$f "*) ;; *) out+=("sample_project-api/$f") ;; esac
  done
  local IFS=,
  echo "${out[*]}"
}

# ci_api_features -> the comma list of FEATURES for ci.yml's `cargo test -p sample_project-api` step: the step's own value
# (a shell `FEATURES="..."` line in its run, or a `FEATURES:` key in its env) or else the `FEATURES:` env key of the job
# that holds the step (main's fold runner, #86374, sets it there). Another job's or another step's value is never read.
# Exit 1, with the reason on stderr, when the step or the value is missing or names a feature sample_project-api does
# not define: the whole-backend run never quietly falls back to fewer features than CI.
ci_api_features() {
  local yml="${CTL_CI_YML:-.github/workflows/ci.yml}" line f
  # No sample_project-api member (a scratch workspace, the lane's own self-test): nothing to add, nothing to read.
  grep -q '"crates/sample_project-api"' backend/Cargo.toml 2>/dev/null || return 0
  line="$(awk '
    function val(t) {   # a shell FEATURES="a,b" line, or a YAML FEATURES: a,b key (quotes and a trailing comment dropped)
      if (match(t, /FEATURES="[^"]*"/)) return substr(t, RSTART + 10, RLENGTH - 11)
      sub(/^[[:space:]]*FEATURES:[[:space:]]*/, "", t); sub(/[[:space:]]+#.*$/, "", t); gsub(/["\047]/, "", t)
      sub(/[[:space:]]+$/, "", t); return t
    }
    /^[A-Za-z]/ { injobs = ($0 ~ /^jobs:/); next }
    injobs && /^  [^[:space:]#][^:]*:[[:space:]]*$/ { if (found) exit; jobv = ""; steps = 0; instep = 0; next }
    injobs && /^    steps:/ { steps = 1; next }
    injobs && !steps && /^[[:space:]]+FEATURES:/ { if (jobv == "") jobv = val($0); next }
    steps && /^[[:space:]]*- name: cargo test -p sample_project-api / { instep = 1; found = 1; match($0, /^[[:space:]]*/); ind = RLENGTH; next }
    instep && /^[[:space:]]*- [A-Za-z_-]+:/ { match($0, /^[[:space:]]*/); if (RLENGTH <= ind) instep = 0 }
    instep && (/^[[:space:]]*FEATURES="[^"]*"/ || /^[[:space:]]*FEATURES:/) { if (stepv == "") stepv = val($0) }
    END { if (found) print (stepv != "" ? stepv : jobv) }' "$yml" 2>/dev/null)"
  if [ -z "$line" ]; then
    echo "check-tests-lane: COULD NOT LOOK: no FEATURES value (a FEATURES=\"...\" line in the step, or the FEATURES: env key of its job) for the 'cargo test -p sample_project-api' step of $yml" >&2
    return 1
  fi
  for f in ${line//,/ }; do
    crate_defines sample_project-api "$f" || { echo "check-tests-lane: COULD NOT LOOK: $yml names api feature '$f', which backend/crates/sample_project-api/Cargo.toml does not define" >&2; return 1; }
  done
  echo "$line"
}

# crate_has_lib <crate> — return 0 if the package has a LIBRARY target, 1 if it has none (a bin-only
# crate: `cargo test --lib` on it is a hard "no library targets found" error, exit 101), 2 if
# `cargo metadata` could not be read. On 2 the caller RUNS the lib step anyway — "could not look" is
# never taken as "nothing there".
crate_has_lib() {
  local out
  out="$( (cd backend && cargo metadata --no-deps --format-version 1) 2>/dev/null | C="$1" python3 -c '
import json, os, sys
m = json.load(sys.stdin)
p = [p for p in m["packages"] if p["name"] == os.environ["C"]]
lib = {"lib", "rlib", "dylib", "cdylib", "staticlib", "proc-macro"}
print("?" if not p else ("yes" if any(set(t["kind"]) & lib for t in p[0]["targets"]) else "no"))
' 2>/dev/null)" || out=""
  case "$out" in
    yes) return 0 ;;
    no) return 1 ;;
    *) return 2 ;;
  esac
}

# run_crate <crate> — unit (--lib) + integration for ONE crate, feature-aware. Sets rc=1 on a real
# failure; a crate with no lib target / no integration targets is legitimate, not a failure; a
# runner that REFUSED to run the crate is could-not-look (rc 2), never a pass. In the narrow default
# (NARROW=1, not CRATE_WIDE) the integration step runs only the crate's NARROW_BINS (run_crate_narrow).
run_crate() {
  local c="$1" feats featarg log urc ran irc flog nran lib_ran=0
  feats="$(crate_features "$c")"
  featarg=""; [ -n "$feats" ] && featarg="--features $feats"
  echo "-- crate: $c (features: ${feats:-none}) --"

  local haslib
  crate_has_lib "$c"; haslib=$?
  if [ "$haslib" -eq 1 ]; then
    echo "  unit($c): no lib target (bin-only crate) — skipped (ok)"
  else
    [ "$haslib" -eq 2 ] && echo "  unit($c): could not read cargo metadata — running the lib step anyway"
    log="$(mktemp)"
    # shellcheck disable=SC2086  # $featarg is an intentional optional `--features s3,azure`
    RUST_TEST_THREADS="$LANE_TEST_THREADS" ./scripts/test-lane.sh cargo test --lib -p "$c" $featarg --manifest-path backend/Cargo.toml 2>&1 | tee "$log"
    urc=${PIPESTATUS[0]}
    ran=$(grep -cE '^test result:' "$log" 2>/dev/null); ran=${ran:-0}
    rm -f "$log"
    if [ "$urc" -ne 0 ]; then echo "  unit($c): FAILED (cargo exit $urc)"; rc=1
    elif [ "$ran" -eq 0 ]; then echo "  unit($c): no lib tests (ok)"
    else echo "  unit($c): ok ($ran 'test result:' line(s))"; LANE_EXECUTED=$((LANE_EXECUTED + 1)); lib_ran=1; fi
  fi

  if [ "$NARROW" = 1 ] && [ -z "${CRATE_WIDE[$c]:-}" ]; then
    local note
    while IFS= read -r note; do [ -z "$note" ] || echo "  integration($c): note: $note"; done <<< "${NARROW_NOTES[$c]:-}"
    if [ -n "${NARROW_BINS[$c]:-}" ]; then run_crate_narrow "$c" "$feats"; return; fi
    if [ "$lib_ran" = 1 ] || [ "${urc:-0}" -ne 0 ]; then
      echo "  integration($c): lib only: no integration test file of $c changed (narrow scope; the twice-daily full run and the pre-cut --all run cover the rest; --crate-wide runs them all)"
      return
    fi
    echo "  integration($c): the lib step executed no test and no test file of $c changed: widened to the crate's whole integration set, so this change is tested"
  fi

  # --test-args "" : non-ignored tests only (check-tests.md: default = unit + non-ignored integration;
  # never a scope-wide --include-ignored). The reviewed ignored binaries run in run_ignored_pass below.
  tck_note "$c"
  # The W1 tripwire (XO 13 Dec, W1 golden #86424): out of the crate-wide run, then once alone under its own features.
  local w1x=()
  if [ "$c" = "$W1_TRIPWIRE_CRATE" ] && w1_tripwire_present; then
    w1x=(--exclude "^${W1_TRIPWIRE_BIN}\$"); w1_due "the crate-wide run of $c"
    echo "  integration($c): $W1_TRIPWIRE_BIN left out of this run: it runs alone under the W1 feature set (w1-tripwire step below)"
  fi
  flog="$(mktemp)"
  RUST_TEST_THREADS="$LANE_TEST_THREADS" scripts/ci-isolated-test-runner.sh --select "-p $c" --features "$feats" --test-args "" ${BATCH_ARGS[@]+"${BATCH_ARGS[@]}"} ${REDIS_ARGS[@]+"${REDIS_ARGS[@]}"} ${TCK_ARGS[@]+"${TCK_ARGS[@]}"} ${w1x[@]+"${w1x[@]}"} | tee "$flog"
  irc=${PIPESTATUS[0]}
  nran="$(floor_ran "$flog")"; rm -f "$flog"
  case "$irc" in
    0) if [ "$nran" -ge 1 ]; then echo "  integration($c): ok ($nran binary(ies) ran a test)"; LANE_EXECUTED=$((LANE_EXECUTED + 1))
       else echo "  integration($c): no test ran (runner exit 0, floor: 0 binaries ran a test; NOT-COVERED above); not counted as executed"; fi ;;
    1) echo "  integration($c): FAILED"; rc=1 ;;
    2) echo "  integration($c): COULD NOT RUN or VACUOUS — the runner refused, or a binary ran no test (its reason is above); never scored as a pass"
       [ "$rc" -eq 1 ] || rc=2 ;;
    3) echo "  integration($c): BUILD FAILED"; rc=1 ;;
    4) echo "  integration($c): no integration targets in this crate (ok)" ;;
    *) echo "  integration($c): unexpected exit $irc"; rc=1 ;;
  esac

  local listed
  listed="$(listed_bins_for "$c")"
  # shellcheck disable=SC2086  # $listed is a space-separated list of binary names
  [ -z "$listed" ] || run_ignored_pass "$c" "-p $c" "$feats" $listed
}

# run_crate_narrow <crate> <features> — the integration step of the narrow default: ONLY the picked binaries
# (NARROW_BINS), by name (--only). Their source files exist (narrow_resolve read them), so a runner that selects none
# of them (exit 4) could not look (rc 2), never "no targets (ok)". The reviewed --ignored pass runs only for listed
# binaries that were picked.
run_crate_narrow() {
  local c="$1" feats="$2" re irc flog nran b listed=() picks=()
  echo "  integration($c): narrow: ${NARROW_BINS[$c]} (the binaries this change touches; --crate-wide runs them all)"
  # The W1 tripwire (XO 13 Dec, W1 golden #86424): dropped from this run's --only list, then run once alone.
  for b in ${NARROW_BINS[$c]}; do
    if [ "$c" = "$W1_TRIPWIRE_CRATE" ] && [ "$b" = "$W1_TRIPWIRE_BIN" ]; then
      echo "  integration($c): $b left out of this run: it runs alone under the W1 feature set (w1-tripwire step below)"
      w1_due "the narrow run of $c"; continue
    fi
    picks+=("$b")
  done
  if [ ${#picks[@]} -eq 0 ]; then
    echo "  integration($c): narrow: no other binary picked; nothing more for $c here"
    return 0
  fi
  re="^($(IFS='|'; echo "${picks[*]}"))\$"
  tck_note "$c"
  flog="$(mktemp)"
  RUST_TEST_THREADS="$LANE_TEST_THREADS" scripts/ci-isolated-test-runner.sh --select "-p $c" --features "$feats" --test-args "" ${BATCH_ARGS[@]+"${BATCH_ARGS[@]}"} ${REDIS_ARGS[@]+"${REDIS_ARGS[@]}"} ${TCK_ARGS[@]+"${TCK_ARGS[@]}"} --only "$re" | tee "$flog"
  irc=${PIPESTATUS[0]}
  nran="$(floor_ran "$flog")"; rm -f "$flog"
  case "$irc" in
    0) if [ "$nran" -ge 1 ]; then echo "  integration($c): ok ($nran binary(ies) ran a test)"; LANE_EXECUTED=$((LANE_EXECUTED + 1))
       else echo "  integration($c): no test ran (runner exit 0, floor: 0 binaries ran a test; NOT-COVERED above); not counted as executed"; fi ;;
    1) echo "  integration($c): FAILED"; rc=1 ;;
    2|4) echo "  integration($c): COULD NOT RUN or VACUOUS (runner exit $irc: a picked binary was not found, the runner refused, or a binary ran no test; its reason is above); never scored as a pass"
       [ "$rc" -eq 1 ] || rc=2 ;;
    3) echo "  integration($c): BUILD FAILED"; rc=1 ;;
    *) echo "  integration($c): unexpected exit $irc"; rc=1 ;;
  esac
  for b in $(listed_bins_for "$c"); do
    case " ${NARROW_BINS[$c]} " in *" $b "*) listed+=("$b") ;; esac
  done
  [ ${#listed[@]} -eq 0 ] || run_ignored_pass "$c" "-p $c" "$feats" "${listed[@]}"
}

# ── the reviewed --ignored pass (WS-09 G071) ─────────────────────────────────────────────────
IGNORED_TSV="scripts/lane-ignored-tests.tsv"
declare -a IGN_CRATE=() IGN_BIN=()
# load_ignored_list — parse the reviewed list once. Could-not-look (exit 2) on a missing/malformed
# file or a listed binary whose source file is gone: a list the lane cannot trust must not silently
# shrink what runs.
load_ignored_list() {
  local n=0 line crate bin owner reason extra
  [ -r "$IGNORED_TSV" ] || { echo "check-tests-lane: cannot read $IGNORED_TSV — could not look (exit 2)" >&2; exit 2; }
  while IFS= read -r line || [ -n "$line" ]; do
    n=$((n + 1))
    case "$line" in ''|'#'*) continue ;; esac
    IFS=$'\t' read -r crate bin owner reason extra <<<"$line"
    if [ -z "$crate" ] || [ -z "$bin" ] || [ -z "$owner" ] || [ -z "$reason" ] || [ -n "$extra" ]; then
      echo "check-tests-lane: $IGNORED_TSV:$n is malformed (want 4 TAB-separated columns: crate, binary, owner, reason) — could not look (exit 2)" >&2
      exit 2
    fi
    if [ ! -f "backend/crates/$crate/tests/$bin.rs" ]; then
      echo "check-tests-lane: stale lane-ignored list — $IGNORED_TSV:$n names backend/crates/$crate/tests/$bin.rs, which does not exist (exit 2)" >&2
      exit 2
    fi
    IGN_CRATE+=("$crate"); IGN_BIN+=("$bin")
  done < "$IGNORED_TSV"
}

# run_ignored_pass <label> <select> <features> <bin...> — ONE runner call over the named binaries with
# --ignored, VECTORDROP_M8_* unset (so grpc_deployed_conformance_tests takes its LOCAL-SPAWN legs).
run_ignored_pass() {
  local label="$1" select="$2" feats="$3" re irc v flog nran x keep=(); shift 3
  # The W1 tripwire (XO 13 Dec, W1 golden #86424) never runs under the lane's features, even if it is ever listed.
  for x in "$@"; do
    if [ "$x" = "$W1_TRIPWIRE_BIN" ]; then w1_due "the reviewed --ignored pass ($label)"; continue; fi
    keep+=("$x")
  done
  set -- ${keep[@]+"${keep[@]}"}
  [ $# -gt 0 ] || return 0
  re="^($(IFS='|'; echo "$*"))\$"
  local -a unset_m8=()
  for v in $(compgen -e); do case "$v" in VECTORDROP_M8_*) unset_m8+=(-u "$v") ;; esac; done
  echo "  ignored($label): reviewed --ignored pass over $* (scripts/lane-ignored-tests.tsv)"
  flog="$(mktemp)"
  env "${unset_m8[@]}" scripts/ci-isolated-test-runner.sh --select "$select" --features "$feats" \
      --only "$re" --test-args "--ignored" ${BATCH_ARGS[@]+"${BATCH_ARGS[@]}"} ${REDIS_ARGS[@]+"${REDIS_ARGS[@]}"} | tee "$flog"
  irc=${PIPESTATUS[0]}
  nran="$(floor_ran "$flog")"; rm -f "$flog"
  case "$irc" in
    0) if [ "$nran" -ge 1 ]; then echo "  ignored($label): ok ($nran binary(ies) ran a test)"; LANE_EXECUTED=$((LANE_EXECUTED + 1))
       else echo "  ignored($label): no test ran (runner exit 0, floor: 0 binaries ran a test; NOT-COVERED above); not counted as executed"; fi ;;
    1) echo "  ignored($label): FAILED"; rc=1 ;;
    3) echo "  ignored($label): BUILD FAILED"; rc=1 ;;
    2|4) echo "  ignored($label): COULD NOT RUN (runner exit $irc) — the listed binaries exist but were not run, or one ran no test (reason above); never scored as a pass"
         [ "$rc" -eq 1 ] || rc=2 ;;
    *) echo "  ignored($label): unexpected exit $irc"; rc=1 ;;
  esac
}

# listed_bins_for <crate> — the reviewed binaries of one crate, space-separated.
listed_bins_for() {
  local i out=()
  for i in "${!IGN_CRATE[@]}"; do [ "${IGN_CRATE[$i]}" = "$1" ] && out+=("${IGN_BIN[$i]}"); done
  echo "${out[*]}"
}

# ── scope selection ─────────────────────────────────────────────────────────────────────────
MODE="scoped"
PLAN=0
LANE_EXECUTED=0
LANE_POLICY_NOT_RUN=0
ALL_WHY="--all"
ALL_FLAG=0   # --all given on the command line (the pre-cut run), not a scope that widened to all
P_GIVEN=""
declare -a CRATES=() FILES=()
while [ $# -gt 0 ]; do
  case "$1" in
    --all) MODE="all"; ALL_FLAG=1 ;;
    --crate-wide) NARROW=0 ;;
    --plan) PLAN=1; VERDICT_STEM="" ;;
    --files)
      shift
      while [ $# -gt 0 ] && [ "${1#--}" = "$1" ] && [ "$1" != -p ]; do FILES+=("$1"); shift; done
      [ ${#FILES[@]} -gt 0 ] || { echo "check-tests-lane: --files needs at least one path" >&2; exit 2; }
      continue ;;
    --check-feature-policy) VERDICT_STEM=""; check_feature_policy; exit $? ;;
    -p) shift; [ $# -gt 0 ] || { echo "check-tests-lane: -p needs a crate name" >&2; exit 2; }; CRATES+=("$1"); P_GIVEN=1 ;;
    --self-test) exec bash "$REPO/scripts/test-check-tests-lane.sh" ;;
    --print-features)
      VERDICT_STEM=""; shift; [ $# -gt 0 ] || { echo "check-tests-lane: --print-features needs a crate name or --workspace" >&2; exit 2; }
      if [ "$1" = "--workspace" ]; then workspace_features || exit 2; exit 0; fi
      [ -f "backend/crates/$1/Cargo.toml" ] || { echo "check-tests-lane: no crate '$1' (backend/crates/$1/Cargo.toml)" >&2; exit 2; }
      crate_features "$1"; exit 0 ;;
    -h|--help) VERDICT_STEM=""; sed -n '2,/^set -uo pipefail/p' "$0" | sed '$d'; exit 0 ;;
    *) echo "check-tests-lane: unknown arg '$1' (see --help)" >&2; exit 2 ;;
  esac
  shift
done
# -p names crates to run whole: the narrow selection applies only to an auto-detected (or --files) scope.
[ -z "$P_GIVEN" ] || NARROW=0
if [ ${#FILES[@]} -gt 0 ]; then
  [ "$PLAN" = 1 ] || { echo "check-tests-lane: --files is a --plan input (use --plan --files ...)" >&2; exit 2; }
  scope_from_files < <(printf '%s\n' "${FILES[@]}")
  # No base to diff against here, so a manifest file is still the whole backend (fail-wide).
  [ ${#MANIFEST_FILES[@]} -gt 0 ] && { MODE="all"; ALL_WHY="${MANIFEST_FILES[-1]}"; }
  [ "$MODE" = "all" ] || readers_from_paths
  [ ${#CRATES[@]} -gt 0 ] && mapfile -t CRATES < <(printf '%s\n' "${CRATES[@]}" | sort -u)
  narrow_resolve
  ws_only_note
  if [ "$MODE" != "all" ] && [ ${#CRATES[@]} -eq 0 ] && [ ${#READER_BINS[@]} -eq 0 ]; then
    if [ ${#WS_ONLY[@]} -gt 0 ]; then
      echo "check-tests-lane: PLAN mode=scoped crates=none: nothing in scope: only the workspace manifest/lockfile" \
           "(${WS_ONLY[*]}) of the backend changed in --files; narrow scope runs nothing for it (twice-daily full run)"
    else
      echo "check-tests-lane: PLAN mode=scoped crates=none: no backend crate, migration, SQL or workspace manifest in" \
           "--files, so the lib/integration lane has nothing to run"
    fi
    exit 0
  fi
fi

if [ "$MODE" = "scoped" ] && [ ${#CRATES[@]} -eq 0 ] && [ ${#FILES[@]} -eq 0 ]; then
  # (--plan --files is the scope of the files given and nothing else: when they name only readers, CRATES is empty
  # here, and before this guard the block measured the branch diff and added its crates to the plan; #85937.)
  # Map the branch's diff → backend crate names: everything committed since the branch left
  # its base branch (merge-base..HEAD; origin/main unless CHECK_TESTS_LANE_BASE names another) PLUS the working tree, the index and untracked files — the same
  # three-way union /check-tests Step 1 uses. Before G008 this saw the working tree only, so once the
  # ship flow had committed, a branch full of Rust changes read "nothing to run" and exited 0.
  # THE BASE BRANCH. The scope is measured from the branch the change is going INTO. By default that is
  # origin/main. A pull request that targets another branch names it in CHECK_TESTS_LANE_BASE (the value
  # GitHub gives as baseRefName: main, integration/<name> or PR/<name>), resolved as origin/<name>.
  # Why (operator ruling 5 Dec 2026: a change is tested on what IT changed; found 6 Dec 2026): measured
  # from main, a change that targets integration/ExampleOrg-agents carried that whole branch's difference
  # from main, the workspace manifest included, so it widened to --all: 77 of 90 such train rows in one
  # day ran the WHOLE backend (about 105 minutes each) for changes that touched one crate or none.
  # The safety case the old FIXED base made, kept: a caller-settable base such as HEAD would empty the
  # committed scope and forge the vacuous pass of CLAUDE.md §33. So the variable is not free:
  #   - only main, integration/<name> or PR/<name> is accepted, and only as the REMOTE ref origin/<name>
  #     (never a sha, a local branch, HEAD or a tag);
  #   - a ref that does not resolve is could-not-look (exit 2), never "nothing to run";
  #   - when the variable is set, a base ref that already CONTAINS HEAD is refused (exit 2): against such
  #     a base the committed scope is empty by construction;
  #   - the base name, the ref's sha and the merge-base are printed on one fixed line
  #     (CHECK-TESTS-LANE-BASE ...), so a receipt can carry it.
  # NOT WIRED YET (7 Dec 2026): no signer compares that line with the pull request's base on GitHub, and no
  # launcher sets the variable. That comparison is the safety case: a valid but WRONG base (a sibling PR/<name>
  # branch that shares some of the head's commits) narrows the scope, and "the base contains HEAD" does not
  # catch it. So the signer's check must land before any launcher sets the variable; a person never sets it.
  # Unset or empty is origin/main, line for line as before. The lane does not fetch; a stale base ref
  # only moves the base earlier, which widens the scope (over-run, never under-run).
  # A change to the workspace manifest or lock: the narrow default only says so (ws_only_note: the twice-daily full
  # run covers it); with --crate-wide it runs the crates its dependency diff reaches (manifest_scope), and widens to
  # --all when that cannot be computed (safer to over-run than to under-run).
  base_branch="${CHECK_TESTS_LANE_BASE:-main}"
  base_src="default"; [ -n "${CHECK_TESTS_LANE_BASE:-}" ] && base_src="CHECK_TESTS_LANE_BASE"
  case "$base_branch" in
    *..*|*//*|*[!A-Za-z0-9._/-]*|/*|*/|-*) base_ok=0 ;;
    main|integration/?*|PR/?*) base_ok=1 ;;
    *) base_ok=0 ;;
  esac
  if [ "$base_ok" != 1 ]; then
    echo "check-tests-lane: CHECK_TESTS_LANE_BASE='$base_branch' is not main, integration/<name> or PR/<name>" >&2
    echo "                  could not look, never scored as 'nothing to run'." >&2
    exit 2
  fi
  base_ref="origin/$base_branch"
  if ! base_tip="$(git rev-parse --verify -q "refs/remotes/$base_ref^{commit}" 2>/dev/null)" || [ -z "$base_tip" ]; then
    if [ "$base_src" = default ]; then   # no variable: the message is the one this lane always gave
      echo "check-tests-lane: could not compute the merge-base of HEAD and origin/main (missing ref or" >&2
      echo "                  unrelated history): could not look, never scored as 'nothing to run'." >&2
      echo "                  Fix: git fetch origin main, or pass the crates explicitly with -p." >&2
      exit 2
    fi
    echo "check-tests-lane: the base ref $base_ref does not resolve here (missing ref): could not look," >&2
    echo "                  never scored as 'nothing to run'. Fix: git fetch origin $base_branch, or pass the" >&2
    echo "                  crates explicitly with -p." >&2
    exit 2
  fi
  if [ "$base_src" != default ] && git merge-base --is-ancestor HEAD "$base_tip" 2>/dev/null; then
    echo "check-tests-lane: the base ref $base_ref already contains HEAD ($(git rev-parse --short HEAD)): against" >&2
    echo "                  that base the committed scope is empty by construction: could not look, never" >&2
    echo "                  scored as 'nothing to run'." >&2
    exit 2
  fi
  if ! base="$(git merge-base HEAD "$base_tip" 2>/dev/null)" || [ -z "$base" ]; then
    echo "check-tests-lane: could not compute the merge-base of HEAD and $base_ref (missing ref or" >&2
    echo "                  unrelated history) — could not look, never scored as 'nothing to run'." >&2
    echo "                  Fix: git fetch origin $base_branch, or pass the crates explicitly with -p." >&2
    exit 2
  fi
  # The ref's own sha is printed too, so a train row's log can be matched against remote-run's
  # "REMOTE-RUN base refs shipped: main=<sha10>" line (observer 08:00, 5 Dec).
  echo "check-tests-lane: diff base $(git rev-parse --short "$base") (merge-base of HEAD and $base_ref;" \
       "$base_ref=$(git rev-parse --short=10 "$base_tip" 2>/dev/null); fetch first if it is stale)"
  echo "CHECK-TESTS-LANE-BASE branch=$base_branch ref=$base_ref ref_sha=$base_tip merge_base=$base head=$(git rev-parse HEAD) source=$base_src"
  if ! committed="$(git diff --name-only "$base"..HEAD 2>/dev/null)"; then
    echo "check-tests-lane: git diff $base..HEAD failed — could not look." >&2
    exit 2
  fi
  changed="$( { printf '%s\n' "$committed"; git diff --name-only HEAD; git diff --name-only --cached; \
                git ls-files --others --exclude-standard; } 2>/dev/null | sort -u )"
  scope_from_files <<< "$changed"
  [ "$MODE" = "all" ] || manifest_scope "$base"
  [ "$MODE" = "all" ] || readers_from_paths
  if [ ${#CRATES[@]} -gt 0 ]; then
    mapfile -t CRATES < <(printf '%s\n' "${CRATES[@]}" | sort -u)
  fi
  narrow_resolve
  ws_only_note
  if [ "$MODE" != "all" ] && [ ${#CRATES[@]} -eq 0 ] && [ ${#READER_BINS[@]} -eq 0 ]; then
    if [ ${#WS_ONLY[@]} -gt 0 ]; then
      echo "check-tests-lane: nothing in scope: of the backend only the workspace manifest/lockfile (${WS_ONLY[*]})"
      echo "                  changed; the narrow scope runs nothing for it (covered by the twice-daily full run;"
      echo "                  --crate-wide widens it to --all). The lib/integration lane has nothing to run."
    else
      echo "check-tests-lane: no backend/crates/* or workspace change on this branch or in the working"
      echo "                  tree — the lib/integration lane has nothing to run. (BIN units, consumer"
      echo "                  workspaces and Playwright are separate lanes.)"
    fi
    VERDICT_NTR=none  # XO 2 Dec: zero executed tests is never a PASS
    exit 3
  fi
fi

# ── --plan: what the lane WOULD run, from the same scope as a real run; no cargo call ─────────────────────────────
if [ "$PLAN" = 1 ]; then
  if [ "$MODE" = "all" ]; then
    wsf="$(workspace_features)" || exit 2
    echo "check-tests-lane: PLAN mode=all reason=$ALL_WHY features=$wsf"
  else
    echo "check-tests-lane: PLAN mode=scoped crates=${#CRATES[@]}"
    if [ "$NARROW" = 1 ]; then echo "check-tests-lane: PLAN scope=narrow (each crate's lib tests + only the integration binaries the change touches; --crate-wide runs each crate whole)"
    else echo "check-tests-lane: PLAN scope=crate-wide (each crate's lib tests + all its integration binaries)"; fi
    nb_total=0
    for c in ${CRATES[@]+"${CRATES[@]}"}; do
      echo "check-tests-lane: PLAN crate=$c reason=${CRATE_WHY[$c]:--p} features=$(crate_features "$c")"
      if [ "$NARROW" = 1 ] && [ -z "${CRATE_WIDE[$c]:-}" ]; then
        if [ -n "${NARROW_BINS[$c]:-}" ]; then
          set -- ${NARROW_BINS[$c]}
          nb_total=$((nb_total + $#))
          echo "check-tests-lane: PLAN integration crate=$c binaries=$# (narrow)"
          for b in "$@"; do
            w1n=""; [ "$c" = "$W1_TRIPWIRE_CRATE" ] && [ "$b" = "$W1_TRIPWIRE_BIN" ] && w1n=" (runs alone in the w1-tripwire step, not in this crate's run)"
            echo "check-tests-lane: PLAN binary crate=$c name=$b reason=${BIN_WHY[$c/$b]}$w1n"
          done
        else
          echo "check-tests-lane: PLAN integration crate=$c binaries=0 (lib only: no integration test file of $c changed; if its lib step executes no test, the crate widens to all its binaries)"
        fi
        while IFS= read -r x; do [ -z "$x" ] || echo "check-tests-lane: PLAN note crate=$c $x"; done <<< "${NARROW_NOTES[$c]:-}"
      else
        echo "check-tests-lane: PLAN integration crate=$c binaries=all ($(ls "backend/crates/$c/tests/"*.rs 2>/dev/null | wc -l) tests/*.rs file(s); crate-wide)"
      fi
    done
    [ "$NARROW" = 1 ] && echo "check-tests-lane: PLAN narrow binaries=$nb_total (plus readers below, if any)"
    while IFS= read -r c; do
      [ -n "$c" ] || continue
      gf="$(reader_gate_features "$c" 2>/dev/null)"
      echo "check-tests-lane: PLAN readers crate=$c binaries=${READER_BINS[$c]// /,} reason=${READER_WHY[$c]}${gf:+ gate-features=$gf}"
    done < <(reader_only_crates)
  fi
  # The W1 tripwire (XO 13 Dec, W1 golden #86424): which runs leave it out, and the one extra step under its features.
  w1why="$(w1_plan_why)"
  if [ -n "$w1why" ]; then
    echo "check-tests-lane: PLAN w1-tripwire exclude crate=$W1_TRIPWIRE_CRATE binary=$W1_TRIPWIRE_BIN from=$w1why"
    echo "check-tests-lane: PLAN w1-tripwire step crate=$W1_TRIPWIRE_CRATE binary=$W1_TRIPWIRE_BIN features=$W1_TRIPWIRE_FEATURES (runs once, alone; counted in the verdict)"
  fi
  exit 0
fi

# ── leave the tree as found ─────────────────────────────────────────────────────────────────
# Some full-surface suites write evidence into TRACKED files on every run (mcp_dod2_live_cosign_tests and
# mcp_dod6a_two_harness_cosign_tests rewrite reports/mcp/dod{2,6a}-cosign-evidence.md with fresh ports and ids;
# measured 2026-10-03). A lane run must not leave those changes behind: /commit-pull-push stages with
# `git add -A`, so they would ride into an unrelated PR. On exit, a tracked file under reports/ that was clean
# before the run and is modified now is restored and named. Any other tracked file a test modified is NAMED
# only, never touched (it may be the developer's own concurrent edit). Running such a suite directly still
# writes its evidence. Outside a git work tree (e.g. an extracted build tree) this guard does nothing.
TREE_GUARD=0; PRE_DIRTY=""
if git -C "$REPO" rev-parse --is-inside-work-tree >/dev/null 2>&1; then
  TREE_GUARD=1; PRE_DIRTY="$(git -C "$REPO" diff --name-only HEAD 2>/dev/null)"
fi
restore_tree() {
  [ "$TREE_GUARD" = 1 ] || return 0
  local f
  while IFS= read -r f; do
    [ -n "$f" ] || continue
    grep -qxF -- "$f" <<<"$PRE_DIRTY" && continue
    case "$f" in
      reports/*) git -C "$REPO" checkout -q -- "$f" \
                   && echo "check-tests-lane: restored $f (a test rewrote this tracked file during the run)" ;;
      *) echo "check-tests-lane: NOTE $f changed during the run and was clean before it; left as is" ;;
    esac
  done < <(git -C "$REPO" diff --name-only HEAD 2>/dev/null)
}
trap '_vrc=$?; restore_tree; verdict_line "$_vrc"' EXIT  # the verdict stays the last line

# ── run ─────────────────────────────────────────────────────────────────────────────────────
# An unset REDIS_URL never means the shared localhost:6379 (observer 12 Dec): its logical databases are test-lane.sh's
# lanes, and the runner's slot pool would run on top of them. Per-slot servers (the default) never read it; with them
# off the caller must name the Redis, or nothing runs (2).
if [ "$LANE_REDIS_PER_SLOT" = 0 ] && [ -z "$CTL_REDIS_URL_SET" ]; then
  echo "check-tests-lane: COULD NOT LOOK: CHECK_TESTS_LANE_REDIS_PER_SLOT=0 needs REDIS_URL set (never the shared localhost:6379 by default); no test ran" >&2
  exit 2
fi
# S19.7: the KMIP test server for the S19 KMIP interop suites, when sample_project-crypto's integration tests are in scope.
case " $MODE ${CRATES[*]:-} " in
  " all "*|*" sample_project-crypto "*) kmip_interop_env || exit 2 ;;
esac
load_ignored_list
if [ "$MODE" = "all" ]; then
  WS_FEATURES="$(workspace_features)" || { echo "check-tests-lane: NOT RUN: the whole-backend run needs ci.yml's api features (reason above)"; exit 2; }
  echo "check-tests-lane: WHOLE-backend lib + integration (heavy). features: $WS_FEATURES"
  UNIT_LOG="$(mktemp -t ctl-unit-all.XXXXXX)"
  echo "== unit (--lib) =="
  # Literal `cargo test --lib --all` kept CONTIGUOUS so the coverage checker credits this as a real
  # invocation, not merely the header comment above.
  # --no-fail-fast (observer 08:09, 5 Dec): without it cargo stops at the first lib crate whose tests
  # fail, so every later crate (alphabetical) runs nothing in that row; cover15617/15661 stopped at
  # sampleci-inference, the 8th of 71, and 63 crates' lib tests never ran. The exit stays non-zero on any
  # failure, so the verdict below is unchanged; only the crates after the first failure now run.
  RUST_TEST_THREADS="$LANE_TEST_THREADS" ./scripts/test-lane.sh cargo test --lib --all --features "$WS_FEATURES" --no-fail-fast \
      --manifest-path backend/Cargo.toml 2>&1 | tee "$UNIT_LOG"
  urc=${PIPESTATUS[0]}
  ran=$(grep -cE '^test result:' "$UNIT_LOG" 2>/dev/null); ran=${ran:-0}
  rm -f "$UNIT_LOG"
  if [ "$urc" -ne 0 ]; then echo "unit: FAILED (cargo exit $urc)"; rc=1
  elif [ "$ran" -eq 0 ]; then echo "unit: VACUOUS — 0 'test result:' lines (the run did not reach a test)"; [ "$rc" -eq 0 ] && rc=2
  else echo "unit: ok ($ran 'test result:' line(s))"; fi

  echo "== integration: crates/*/tests/*.rs, the cargo test --test '*' targets (K-way isolated) =="
  # --test-args "" : non-ignored only; the reviewed ignored binaries follow in run_ignored_pass.
  tck_note all
  # The W1 tripwire (XO 13 Dec, W1 golden #86424): out of the workspace run, then once alone (run_w1_tripwire below).
  W1X=()
  if w1_tripwire_present; then
    W1X=(--exclude "^${W1_TRIPWIRE_BIN}\$"); w1_due "the --workspace integration run"
    echo "integration: $W1_TRIPWIRE_BIN ($W1_TRIPWIRE_CRATE) left out of this run: it runs alone under the W1 feature set (w1-tripwire step below)"
  fi
  RUST_TEST_THREADS="$LANE_TEST_THREADS" scripts/ci-isolated-test-runner.sh --select "--workspace" --features "$WS_FEATURES" --test-args "" ${BATCH_ARGS[@]+"${BATCH_ARGS[@]}"} ${REDIS_ARGS[@]+"${REDIS_ARGS[@]}"} ${TCK_ARGS[@]+"${TCK_ARGS[@]}"} ${W1X[@]+"${W1X[@]}"}
  irc=$?
  case "$irc" in
    0) echo "integration: ok" ;;
    1) echo "integration: FAILED"; rc=1 ;;
    2) echo "integration: VACUOUS or COULD NOT RUN (runner exit 2: a binary ran no test, 0 binaries were selected, or the runner refused — its reason is above)"; [ "$rc" -eq 0 ] && rc=2 ;;
    4) echo "integration: VACUOUS (--all found 0 integration targets — broken detector)"; [ "$rc" -eq 0 ] && rc=2 ;;
    3) echo "integration: BUILD FAILED"; rc=1 ;;
    *) echo "integration: unexpected exit $irc"; rc=1 ;;
  esac
  run_ignored_pass "all" "--workspace" "$WS_FEATURES" "${IGN_BIN[@]}"
  run_w1_tripwire
else
  echo "check-tests-lane: scoped to changed backend crate(s): ${CRATES[*]:-none}"
  if [ "$NARROW" = 1 ]; then echo "check-tests-lane: narrow scope: lib tests + only the integration binaries the change touches (the twice-daily full run and the pre-cut --all run cover the rest; --crate-wide runs each crate whole)"; fi
  for c in ${CRATES[@]+"${CRATES[@]}"}; do run_crate "$c"; done
  while IFS= read -r c; do
    [ -n "$c" ] && run_readers "$c"
  done < <(reader_only_crates)
  run_w1_tripwire   # once, if any run above left the W1 tripwire out (XO 13 Dec, W1 golden #86424)
  # XO 2 Dec: a scoped run whose crates executed no test (no lib tests, runner exit 4) is NOTHING-TO-RUN, never PASS.
  # Reader runs that passed count as executed (run_readers), so a reader-only scope is not NOTHING-TO-RUN.
  [ "$LANE_POLICY_NOT_RUN" -eq 0 ] || echo "check-tests-lane: $LANE_POLICY_NOT_RUN reader binary(ies) not run by policy (single-server order)"
  if [ "$rc" -eq 0 ] && [ "$LANE_EXECUTED" -eq 0 ]; then
    VERDICT_NTR="$(IFS=,; echo "${CRATES[*]:-none}")"; rc=3
    echo "check-tests-lane: no test executed in scope (${CRATES[*]:-none}): nothing to run"
  fi
fi

kmip_not_run_tail
[ "$rc" = 0 ] && VERDICT_OK=1
echo "check-tests-lane: overall exit=$rc"
exit "$rc"
