#!/bin/bash
# l6-samplecictl-pg.sh (run from backend/ in a remote-run worktree): sampleci-ctl's suite against a THROWAWAY PostgreSQL 16 on
# 127.0.0.1:5432, because its tests hard-code postgresql://localhost/... (38 places). Owned by the job's user, trust auth,
# unix socket inside the temp dir, stopped and deleted on exit. A busy port or a failed start is NO DATA (exit 2), never a pass.
set -u -o pipefail
B=/usr/lib/postgresql/16/bin
if ss -ltn | grep -q '127.0.0.1:5432 '; then echo "PG-PORT-BUSY 127.0.0.1:5432 (NO DATA)"; exit 2; fi
mkdir -p "$HOME/review_lane/cmp"; P=$(mktemp -d "$HOME/review_lane/pgtmp.XXXXXX")
cleanup(){ "$B/pg_ctl" -D "$P/data" -m fast -w stop >/dev/null 2>&1; rm -rf "$P"; echo "PG-EPHEMERAL stopped+removed"; }
trap cleanup EXIT
"$B/initdb" -D "$P/data" -A trust -U "$(id -un)" >/dev/null 2>&1 || { echo "INITDB-FAIL (NO DATA)"; exit 2; }
"$B/pg_ctl" -D "$P/data" -o "-c listen_addresses=127.0.0.1 -c port=5432 -c unix_socket_directories=$P" -l "$P/log" -w start >/dev/null || { echo "PG-START-FAIL (NO DATA)"; tail -n 5 "$P/log"; exit 2; }
export PGHOST=127.0.0.1 PGPORT=5432 PGUSER="$(id -un)" PGDATABASE=postgres
pg_isready || { echo "PG-NOT-READY (NO DATA)"; exit 2; }
echo "PG-EPHEMERAL up 127.0.0.1:5432 $(psql -X -tAc 'show server_version') data=$P"
H=$(git rev-parse --short=8 HEAD); O="$HOME/review_lane/cmp/$H-samplecictl-pgeph.txt"
cargo test --manifest-path ../tools/sampleci-ctl/Cargo.toml --no-fail-fast -- --test-threads=1 > "$O" 2>&1; r=$?
grep -E '^test result' "$O"; echo "FAILED-COUNT $(grep -c ' FAILED$' "$O")"; grep -E '^test .* FAILED$' "$O" | head -n 60
grep -m 3 -A 3 'panicked at' "$O" | head -n 16
exit $r
