#!/usr/bin/env bash
#
# test-lane.sh — run backend tests in an ISOLATED, session-unique database + Redis lane.
#
# ## In plain English
#
# Several people (and several Claude sessions) run the backend tests on this one box at the same
# time. Until now they all pointed at the SAME PostgreSQL database and the SAME Redis database, and
# the test harness starts each test by wiping shared state — `DELETE FROM sampleci_appliances` and a
# Redis `FLUSHDB`. So one person's test run deletes the rows another person's run is in the middle
# of using. The victim sees weird, unrelated failures (missing appliances, 403s, 404s) that look
# exactly like a real bug in whatever they happen to be working on.
#
# This script gives each run its own private database and its own private Redis slot, so those wipes
# can only ever hit that run's own data. You use it by putting it in front of the command you would
# have run anyway:
#
#     ./scripts/test-lane.sh cargo test -p sample_project-api --test my_tests -- --test-threads=1
#
# It picks a free lane, points the tests at it, runs them, and then deletes ONLY its own lane.
#
# ## Why this works without editing 580+ test files
#
# Every test file's `init_test_env()` sets the connection strings **only if they are not already
# set**:
#
#     if std::env::var("DATABASE_URL").is_err() { std::env::set_var("DATABASE_URL", "…/sample_project"); }
#
# So exporting `DATABASE_URL` / `REDIS_URL` before the process starts wins in all of them. No test
# file has to change, and no new test file has to remember anything.
#
# The Redis `FLUSHDB` calls become safe for the same reason: `FLUSHDB` clears the *currently selected
# logical database* only, and `REDIS_URL=redis://host:6379/<N>` selects lane N. A run can still wipe
# its own Redis state between tests (which the harness relies on) without touching anyone else's.
#
# ## Lane budget
#
# Redis ships with 16 logical databases and that is NOT raisable without restarting the server, so
# lanes are a genuinely scarce resource. Dev instances take the low numbers (each repo's
# `backend/.env.dev` picks one), so test lanes are allocated from the HIGH end — 10-15 by default,
# six concurrent runs. If every lane is busy the script WAITS rather than silently sharing one,
# because silently sharing is the bug this exists to prevent.
#
# ## Start and teardown
#
# On start the lane's Postgres database is dropped and re-created EMPTY, so the command always finds one (a
# failed create stops the run before the command). On exit — including Ctrl-C and failure — the lane is torn down: the Postgres database is dropped
# and the Redis logical database is flushed. Both are scoped by name to this lane and nothing else;
# the drop refuses outright to run against any database whose name is not of the generated
# `sample_project_test_l<N>` form, so a mis-set variable can never take out a dev database.
#
# Measured cost of that teardown: re-creating the database and replaying all 221 migrations on the
# next run costs about 1.5 s (23.8 s fresh vs 22.3 s warm for the same suite). That is cheap enough
# that a clean lane every run is the right default rather than a reusable one.
#
# ## `--aof-redis`: a private Redis with AOF on, for one run (opt-in)
#
# sample_storage's async-WAL path needs a Redis that persists (`appendonly yes`; Critical Gotcha 13a). At boot
# sample_storage checks it and, when AOF is off, DEGRADES async PUTs to synchronous commits, so the async-WAL suites
# (`s3_wal_durability_tests` and its siblings) stop with "COULD NOT LOOK" on a shared Redis that runs
# `appendonly no` (S0.WAL-RED, measured by c73). `--aof-redis` starts a throwaway
# `redis-server --appendonly yes --save ""` on a free 127.0.0.1 port, with its data under
# `mktemp -d ${TMPDIR:-/tmp}/sampleci-test-lane-aof.XXXXXX`, points the lane at it (REDIS_URL and every FLUSHDB), and
# exports its dir as SAMPLECI_TEST_LANE_AOF_DIR. It checks `CONFIG GET appendonly` = yes before the command runs. On
# every exit (including Ctrl-C and TERM) it stops that server (`shutdown nosave`; then, only if still alive, a
# TERM to the PID this script started after checking `/proc/<pid>/cmdline`) and removes the dir. The shared Redis
# is never touched, and without the flag nothing changes.
#
# If `redis-server` or `python3` is missing, or the server does not come up with AOF on, the run is NO DATA:
# exit 2, and the command never runs. `--keep` cannot be combined with it (a kept lane's Redis data would die with
# the private server): exit 2.
#
# ## Usage
#
#   ./scripts/test-lane.sh <command…>     Run <command…> inside a fresh lane
#   ./scripts/test-lane.sh --keep <cmd…>  Same, but leave the lane behind (for post-mortem)
#   ./scripts/test-lane.sh --aof-redis <cmd…>
#                                         Same, but on a PRIVATE Redis with AOF on (see below)
#   ./scripts/test-lane.sh --status       Show lane occupancy
#   ./scripts/test-lane.sh --cleanup      Drop stale lanes whose owner process is gone
#
# Env overrides:
#   SAMPLECI_TEST_LANES     lane range, default "10-15"
#   SAMPLECI_TEST_PG_HOST   postgres host portion, default "localhost"
#   SAMPLECI_TEST_REDIS     redis host:port, default "localhost:6379"
#   SAMPLECI_TEST_LANE_WAIT seconds to wait for a free lane, default 600
#   SAMPLECI_TEST_LANE_EMPTY_DB   1 = leave the lane database EMPTY (no migration); for a test that needs a fresh,
#                       unmigrated database. Default: migrated before the command (see "Migrate the lane database").
#   SAMPLECI_TEST_LANE_MIGRATOR   the migration command (default: `cargo run -p sample_project-db --bin lane_migrate`);
#                       scripts/test-lane-empty-db-test.sh sets a stand-in.
#   SAMPLECI_TEST_LANE_LOCK_ROOT  lane-lock directory, default /tmp/test-lanes. NOT derived from TMPDIR: every
#                       run on a host must share one root, or two runs can take the same lane. If you set it,
#                       set the same value for every run on that host.
#
# NIST SA-11 (developer testing), CM-6 (configuration settings).

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

LANES="${SAMPLECI_TEST_LANES:-10-15}"
PG_HOST="${SAMPLECI_TEST_PG_HOST:-localhost}"
REDIS_HOSTPORT="${SAMPLECI_TEST_REDIS:-localhost:6379}"
LANE_WAIT="${SAMPLECI_TEST_LANE_WAIT:-600}"
# ONE lock root for every run on the box, whatever TMPDIR says. It used to be `${TMPDIR:-/tmp}/…`, so a run with
# TMPDIR=/var/tmp and a run without it kept their lane locks in two different folders, both took the same lane,
# and one run's teardown dropped the other run's database mid-test (2026-09-29: PG 57P01 + login 401s in a
# re-run sharing lane 10 with a build train). Override only with SAMPLECI_TEST_LANE_LOCK_ROOT, and then set the
# same value for EVERY run on that host. Test: scripts/test-lane-lock-root-test.sh.
LOCK_ROOT="${SAMPLECI_TEST_LANE_LOCK_ROOT:-/tmp/test-lanes}"

REDIS_HOST="${REDIS_HOSTPORT%%:*}"
REDIS_PORT="${REDIS_HOSTPORT##*:}"

LANE_LO="${LANES%%-*}"
LANE_HI="${LANES##*-}"

ACQUIRED_LANE=""
KEEP_LANE=0
AOF_REDIS=0
AOF_PORT=""
AOF_PID=""
AOF_DIR=""

log() { printf '[test-lane] %s\n' "$*" >&2; }
die() { printf '[test-lane] ERROR: %s\n' "$*" >&2; exit 1; }

db_name_for() { printf 'sample_project_test_l%s' "$1"; }

# A lane's Postgres database may ONLY be dropped if its name matches the exact generated form. This
# is the guard that makes teardown safe: no matter what DATABASE_URL happens to hold, a drop that is
# not against a `sample_project_test_l<digits>` database is refused rather than attempted.
assert_droppable() {
    case "$1" in
        sample_project_test_l[0-9]|sample_project_test_l[0-9][0-9])
            return 0 ;;
        *)
            die "refusing to drop database '$1' — not a generated test lane (sample_project_test_l<N>)" ;;
    esac
}

lock_dir_for() { printf '%s/%s.lock' "$LOCK_ROOT" "$1"; }
claim_file_for() { printf '%s/%s.claim' "$LOCK_ROOT" "$1"; }

# Claim a lane by creating "<lane>.claim" with bash's own exclusive create (`set -C`: O_CREAT|O_EXCL in the kernel)
# holding this run's pid. It used to be `mkdir "<lane>.lock"`, but on a host whose /usr/bin/mkdir is uutils coreutils
# (0.8.0 on Ubuntu 26.04) two concurrent `mkdir`s of one path can BOTH succeed (measured 2026-10-07: 20 of 100
# contended rounds; GNU mkdir and `set -C` 0 of 100), so two runs took one lane and dropped each other's database.
# `flock` is not used because flock(1) does not exist on macOS. The "<lane>.lock" directory and its `pid` stay as the
# visible marker (--status, --cleanup, an older test-lane.sh). Test: scripts/test-lane-claim-race-test.sh.
excl_create() { ( set -C; printf '%s' "$$" > "$1" ) 2>/dev/null; }

# The owner a lane's claim names: the claim's pid, else (no claim: an older test-lane.sh) the directory's pid.
lane_owner() {
    local claim lock
    claim="$(claim_file_for "$1")"; lock="$(lock_dir_for "$1")"
    if [ -e "$claim" ]; then cat "$claim" 2>/dev/null || true; else cat "$lock/pid" 2>/dev/null || true; fi
}

# Holding the claim: make the marker directory with a PLAIN mkdir so a live older run that already holds it is seen.
take_marker() {
    local lane="$1" claim lock owner
    claim="$(claim_file_for "$lane")"; lock="$(lock_dir_for "$lane")"
    if ! mkdir "$lock" 2>/dev/null; then
        owner="$(cat "$lock/pid" 2>/dev/null || true)"
        if [ -n "$owner" ] && [ "$owner" != "$$" ] && kill -0 "$owner" 2>/dev/null; then
            rm -f "$claim"          # an older test-lane.sh (mkdir only) holds this lane: leave it
            return 1
        fi
        rm -rf "$lock"; mkdir -p "$lock" 2>/dev/null    # a dead run's leftover marker
    fi
    # A marker that cannot be written (a lock root another user owns) gives the claim back rather than leaving it held.
    printf '%s' "$$" > "$lock/pid" 2>/dev/null || { rm -f "$claim"; return 1; }
}

try_claim() {
    local lane="$1" claim owner again
    claim="$(claim_file_for "$lane")"
    if excl_create "$claim"; then
        take_marker "$lane"
        return
    fi
    owner="$(cat "$claim" 2>/dev/null || true)"
    if [ -z "$owner" ]; then
        # Created but its pid not yet written: a claim in progress, never stolen. Stale only once a minute old (a
        # claimer killed between the create and the write). `find -mmin` works on GNU and BSD alike.
        [ -n "$(find "$claim" -mmin +1 2>/dev/null)" ] || return 1
    elif kill -0 "$owner" 2>/dev/null; then
        return 1
    fi
    # Owned by a run that died without tearing down. Re-read just before removing it, so a claim another run took over
    # in the meantime is not removed (this narrows the window; it does not close it).
    again="$(cat "$claim" 2>/dev/null || true)"
    [ "$again" = "$owner" ] || return 1
    log "lane $lane held by dead pid ${owner:-unknown} — reclaiming"
    rm -rf "$(lock_dir_for "$lane")"
    rm -f "$claim"
    if excl_create "$claim"; then
        take_marker "$lane"
        return
    fi
    return 1
}

acquire_lane() {
    mkdir -p "$LOCK_ROOT"
    local waited=0 lane
    while :; do
        for lane in $(seq "$LANE_LO" "$LANE_HI"); do
            if try_claim "$lane"; then
                ACQUIRED_LANE="$lane"
                return 0
            fi
        done
        [ "$waited" -ge "$LANE_WAIT" ] && die "no free lane in range $LANES after ${LANE_WAIT}s (raise SAMPLECI_TEST_LANES or wait)"
        [ "$waited" -eq 0 ] && log "all lanes in $LANES busy — waiting for one to free up…"
        sleep 5
        waited=$((waited + 5))
    done
}

# `--aof-redis` (see the header). The PID is the one this script started (`$!`), and it is signalled only after
# `/proc/<pid>/cmdline` shows that same redis-server on that same port: never a searched or computed PID.
aof_no_data() {
    log "NO DATA: --aof-redis could not start a Redis with appendonly=yes ($1); the command did not run"
    exit 2
}

stop_aof() {
    [ -n "$AOF_PORT" ] && redis-cli -h 127.0.0.1 -p "$AOF_PORT" shutdown nosave >/dev/null 2>&1 || true
    if [ -n "$AOF_PID" ]; then
        local cmd
        for _ in 1 2 3 4 5 6; do kill -0 "$AOF_PID" 2>/dev/null || break; sleep 0.5; done
        if kill -0 "$AOF_PID" 2>/dev/null; then
            cmd="$(tr '\0' ' ' < "/proc/$AOF_PID/cmdline" 2>/dev/null || true)"
            case "$cmd" in
                *redis-server*":$AOF_PORT"*|*redis-server*" --port $AOF_PORT "*)
                    kill -TERM "$AOF_PID" 2>/dev/null || true
                    for _ in 1 2 3 4; do kill -0 "$AOF_PID" 2>/dev/null || break; sleep 0.5; done
                    kill -0 "$AOF_PID" 2>/dev/null && kill -KILL "$AOF_PID" 2>/dev/null || true ;;
            esac
        fi
    fi
    case "$AOF_DIR" in "${TMPDIR:-/tmp}"/sampleci-test-lane-aof.*) rm -rf "$AOF_DIR" ;; esac
    AOF_PORT=""; AOF_PID=""; AOF_DIR=""
}

start_aof() {
    command -v redis-server >/dev/null 2>&1 || aof_no_data "redis-server is not installed"
    command -v python3 >/dev/null 2>&1 || aof_no_data "python3 is not installed (it picks the free port)"
    AOF_DIR="$(mktemp -d "${TMPDIR:-/tmp}/sampleci-test-lane-aof.XXXXXX")" || aof_no_data "mktemp failed"
    local dbs=$((LANE_HI + 1))
    [ "$dbs" -lt 16 ] && dbs=16
    for _ in 1 2 3; do
        AOF_PORT="$(python3 -c 'import socket; s=socket.socket(); s.bind(("127.0.0.1", 0)); print(s.getsockname()[1]); s.close()')" \
            || aof_no_data "could not pick a free port"
        redis-server --bind 127.0.0.1 --port "$AOF_PORT" --appendonly yes --appendfsync everysec --dir "$AOF_DIR" \
            --save "" --daemonize no --databases "$dbs" --logfile "$AOF_DIR/redis.log" >/dev/null 2>&1 &
        AOF_PID=$!
        for _ in $(seq 1 40); do
            [ "$(redis-cli -h 127.0.0.1 -p "$AOF_PORT" PING 2>/dev/null)" = PONG ] && break
            kill -0 "$AOF_PID" 2>/dev/null || break
            sleep 0.25
        done
        [ "$(redis-cli -h 127.0.0.1 -p "$AOF_PORT" PING 2>/dev/null)" = PONG ] && break
        # Did not come up (for example the port was taken in the race): stop it and try a fresh port.
        kill -0 "$AOF_PID" 2>/dev/null && kill -TERM "$AOF_PID" 2>/dev/null || true
        AOF_PID=""; AOF_PORT=""
    done
    [ -n "$AOF_PORT" ] || aof_no_data "the server did not answer PING on 3 fresh ports (its log, $AOF_DIR/redis.log, is removed on exit)"
    local aof
    aof="$(redis-cli -h 127.0.0.1 -p "$AOF_PORT" CONFIG GET appendonly 2>/dev/null | tail -1 | tr -d '\r')"
    [ "$aof" = yes ] || aof_no_data "CONFIG GET appendonly = '${aof:-?}', want yes"
    REDIS_HOSTPORT="127.0.0.1:$AOF_PORT"
    REDIS_HOST="127.0.0.1"
    REDIS_PORT="$AOF_PORT"
    export SAMPLECI_TEST_LANE_AOF_DIR="$AOF_DIR"
    log "--aof-redis: private Redis on 127.0.0.1:$AOF_PORT (pid $AOF_PID, appendonly=yes, dir $AOF_DIR)"
}

teardown() {
    local rc=$?
    if [ -z "$ACQUIRED_LANE" ]; then
        stop_aof
        exit "$rc"
    fi
    local db lock
    db="$(db_name_for "$ACQUIRED_LANE")"
    lock="$(lock_dir_for "$ACQUIRED_LANE")"
    if [ "$KEEP_LANE" -eq 1 ]; then
        # Leave BOTH the data and the lock. Keeping the lock is the point: it keeps the lane marked
        # (as STALE, since this pid is about to exit) so `--status` shows why the database is still
        # there and `--cleanup` can reclaim it deliberately. Note a later run that finds this lock
        # stale WILL reclaim the lane and wipe the data — `--keep` buys inspection time, not a
        # permanent reservation.
        log "--keep: leaving lane $ACQUIRED_LANE in place (db=$db redis=$ACQUIRED_LANE); reclaim with --cleanup"
        exit "$rc"
    else
        assert_droppable "$db"
        redis-cli -h "$REDIS_HOST" -p "$REDIS_PORT" -n "$ACQUIRED_LANE" FLUSHDB >/dev/null 2>&1 || true
        # Terminate stragglers first, or DROP DATABASE fails with "is being accessed by other users".
        psql -h "$PG_HOST" -d postgres -q -c \
            "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = '$db' AND pid <> pg_backend_pid()" \
            >/dev/null 2>&1 || true
        psql -h "$PG_HOST" -d postgres -q -c "DROP DATABASE IF EXISTS $db" >/dev/null 2>&1 \
            || log "warning: could not drop $db (left behind; ./scripts/test-lane.sh --cleanup will retry)"
        log "lane $ACQUIRED_LANE torn down (dropped $db, flushed redis db $ACQUIRED_LANE)"
    fi
    rm -rf "$lock"
    rm -f "$(claim_file_for "$ACQUIRED_LANE")"
    stop_aof
    exit "$rc"
}

cmd_status() {
    mkdir -p "$LOCK_ROOT"
    printf 'lane  state    owner-pid  postgres-db\n'
    local lane lock owner state
    for lane in $(seq "$LANE_LO" "$LANE_HI"); do
        lock="$(lock_dir_for "$lane")"
        if [ -d "$lock" ] || [ -e "$(claim_file_for "$lane")" ]; then
            owner="$(lane_owner "$lane")"; owner="${owner:-?}"
            if kill -0 "$owner" 2>/dev/null; then state="BUSY"; else state="STALE"; fi
        else
            owner="-"; state="free"
        fi
        printf '%-5s %-8s %-10s %s\n' "$lane" "$state" "$owner" "$(db_name_for "$lane")"
    done
}

cmd_cleanup() {
    mkdir -p "$LOCK_ROOT"
    local lane lock owner dir_owner db cleaned=0
    for lane in $(seq "$LANE_LO" "$LANE_HI"); do
        lock="$(lock_dir_for "$lane")"
        [ -d "$lock" ] || [ -e "$(claim_file_for "$lane")" ] || continue
        owner="$(lane_owner "$lane")"
        if [ -n "$owner" ] && kill -0 "$owner" 2>/dev/null; then
            log "lane $lane still BUSY (pid $owner) — leaving alone"
            continue
        fi
        # Stale only when NEITHER pid is alive: a dead claim can sit beside a lock directory whose pid is a live older
        # test-lane.sh that reclaimed the lane by mkdir (it never writes a claim). Test: test-lane-claim-race-test.sh C6/C7.
        dir_owner="$(cat "$lock/pid" 2>/dev/null || true)"
        if [ -n "$dir_owner" ] && [ "$dir_owner" != "$owner" ] && kill -0 "$dir_owner" 2>/dev/null; then
            log "lane $lane still BUSY (lock directory pid $dir_owner) — leaving alone"
            continue
        fi
        if [ -z "$owner" ] && [ -e "$(claim_file_for "$lane")" ] \
            && [ -z "$(find "$(claim_file_for "$lane")" -mmin +1 2>/dev/null)" ]; then
            log "lane $lane is being claimed right now; leaving alone"
            continue
        fi
        db="$(db_name_for "$lane")"
        assert_droppable "$db"
        redis-cli -h "$REDIS_HOST" -p "$REDIS_PORT" -n "$lane" FLUSHDB >/dev/null 2>&1 || true
        psql -h "$PG_HOST" -d postgres -q -c "DROP DATABASE IF EXISTS $db" >/dev/null 2>&1 || true
        rm -rf "$lock"
        rm -f "$(claim_file_for "$lane")"
        log "cleaned stale lane $lane"
        cleaned=$((cleaned + 1))
    done
    log "cleanup done ($cleaned stale lane(s))"
}

case "${1:-}" in
    --status)  cmd_status; exit 0 ;;
    --cleanup) cmd_cleanup; exit 0 ;;
    -h|--help) sed -n '3,/^# NIST/p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
esac
# Leading run flags, in any order.
while [ "$#" -gt 0 ]; do
    case "$1" in
        --keep)      KEEP_LANE=1; shift ;;
        --aof-redis) AOF_REDIS=1; shift ;;
        *)           break ;;
    esac
done
if [ "$AOF_REDIS" -eq 1 ] && [ "$KEEP_LANE" -eq 1 ]; then
    log "NO DATA: --keep cannot be combined with --aof-redis (a kept lane's Redis data would die with the private server); the command did not run"
    exit 2
fi

[ "$#" -gt 0 ] || die "no command given (try: ./scripts/test-lane.sh cargo test -p sample_project-api)"

command -v psql      >/dev/null || die "psql not found — needed to create/drop the lane database"
command -v redis-cli >/dev/null || die "redis-cli not found — needed to flush the lane Redis db"

trap teardown EXIT INT TERM
[ "$AOF_REDIS" -eq 1 ] && start_aof
acquire_lane

LANE_DB="$(db_name_for "$ACQUIRED_LANE")"
export DATABASE_URL="postgresql://${PG_HOST}/${LANE_DB}"
export REDIS_URL="redis://${REDIS_HOSTPORT}/${ACQUIRED_LANE}"
# Local lanes are plaintext loopback; the harness sets this too, but exporting it keeps the lane
# self-describing for anything that reads the environment before `init_test_env` runs.
export DB_REQUIRE_TLS=false
# Deterministic test-only KMS KEK (#kms-deterministic-test-key): matches the CI rest shard so a
# multi-crate lane run reproduces CI behaviour; a co-tenant reseeding kms_keys stays harmless (the
# KEK is fixed rather than per-row random). Release builds fail closed. Harmless for single-crate
# lanes (a lane already isolates the DB); the both-halves determinism test toggles it at runtime.
#
# RELEASE builds REFUSE a fixed KMS KEK (sample_project-crypto kms/postgres/mod.rs — a fixed key is
# catastrophic in production). A `cargo test --release` (the verification program's release-build
# evidence RUN) would therefore panic at AppState::new before any assertion runs. So auto-skip the
# fixed KEK when this lane runs a `--release` command — the release RUN uses real KMS derivation
# (slower, but the KEK cache amortises). Debug lanes are unchanged. `$@` still holds the passed
# command here (only this script's own flags were shift-consumed above). (2026-08-29)
case " $* " in
    *" --release "*) : ;;                    # release RUN: leave KMS_TEST_FIXED_KEK unset (real KMS)
    *) export KMS_TEST_FIXED_KEK=1 ;;         # debug lane: fixed KEK for speed/determinism
esac

# Start from a genuinely clean lane. The database is dropped rather than truncated so a schema left
# over from another branch's migrations can never leak into this run, then re-created EMPTY here, so the
# command always finds a lane database (and then migrated below, unless SAMPLECI_TEST_LANE_EMPTY_DB=1). Leaving the
# re-creation to the connector was not enough: a test that opens its own `PgPool::connect(DATABASE_URL)`
# (14 of the 16 `pool()` helpers in sample_project-arrow-flight/tests) died at connect with 3D000 before any
# assertion, which a train graded as a failure, even "inherited", when it was NO DATA (SL.6's c4b step, 2026-10-09).
# A create that fails (no CREATEDB right, or a drop that failed and left the old database) stops the run here,
# before the command, so it can never be read as a test result. Test: scripts/test-lane-empty-db-test.sh.
assert_droppable "$LANE_DB"
psql -h "$PG_HOST" -d postgres -q -c \
    "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = '$LANE_DB' AND pid <> pg_backend_pid()" \
    >/dev/null 2>&1 || true
psql -h "$PG_HOST" -d postgres -q -c "DROP DATABASE IF EXISTS $LANE_DB" >/dev/null 2>&1 || true
redis-cli -h "$REDIS_HOST" -p "$REDIS_PORT" -n "$ACQUIRED_LANE" FLUSHDB >/dev/null 2>&1 || true
create_err="$(psql -h "$PG_HOST" -d postgres -q -c "CREATE DATABASE $LANE_DB" 2>&1 >/dev/null)" \
    || die "could not create an empty lane database $LANE_DB on $PG_HOST for lane $ACQUIRED_LANE (NO DATA, the command did not run): ${create_err:-psql failed}"

# Migrate the lane database (XO ruling, 2026-10-29). Not every test goes through the harness: a test file that opens
# its own pool on DATABASE_URL and never migrates died with 42P01 ("relation ... does not exist") whenever it ran
# first in a lane (train-20261029T035405Z-s2: six such files, each alone in a fresh lane). So the empty database is
# migrated here, through the product's own path (`lane_migrate` calls sample_project_db::create_pool, which runs every
# migration under the migration lock with the index checks). The harness's own migrate on connect then finds nothing
# to do. A run that needs the empty database sets SAMPLECI_TEST_LANE_EMPTY_DB=1. A migration that fails stops the run
# here, before the command, so it can never be read as a test result.
if [ "${SAMPLECI_TEST_LANE_EMPTY_DB:-0}" = 1 ]; then
    log "lane $ACQUIRED_LANE — SAMPLECI_TEST_LANE_EMPTY_DB=1: the lane database is left EMPTY (no migration)"
else
    if [ -n "${SAMPLECI_TEST_LANE_MIGRATOR:-}" ]; then
        migrate_cmd=("$SAMPLECI_TEST_LANE_MIGRATOR")
    else
        migrate_cmd=(cargo run --quiet --manifest-path "$SCRIPT_DIR/../backend/Cargo.toml" -p sample_project-db --bin lane_migrate)
    fi
    migrate_out="$(env -u SKIP_MIGRATIONS "${migrate_cmd[@]}" 2>&1)" \
        || die "could not migrate the lane database $LANE_DB for lane $ACQUIRED_LANE (NO DATA, the command did not run): $(printf '%s' "$migrate_out" | tail -3 | tr '\n' ' ')"
    log "lane $ACQUIRED_LANE — $(printf '%s' "$migrate_out" | tail -1)"
fi

log "lane $ACQUIRED_LANE — DATABASE_URL=$DATABASE_URL REDIS_URL=$REDIS_URL"
"$@"
