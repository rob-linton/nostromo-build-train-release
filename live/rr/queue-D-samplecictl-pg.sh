#!/bin/bash
# L6 2 Dec 09:3xZ (XO): no PGHOSTADDR/PGHOST here. The lane's DATABASE_URL (RAM PG 127.0.0.12) is the only database a
# sampleci-ctl row may use; an exported PGHOSTADDR=127.0.0.2 overrode the URL host in libpq and failed
# lakekeeper_config::tests::db_seal_on_one_node_unseal_on_another on the disk PG (hctl15212b-0709e0b1-q).
# L6 30 Nov: sampleci-ctl whole test set WITH a reachable PG (PGHOSTADDR + private TMPDIR) so the S3b/pr74 psql tests give data, not the pg_available() harness panic. For #84928 sync 2 head/base grading. Slot D. args: <sha40> <label>
(
set -u; cd /var/tmp/example-lane/rr
H=${1:?sha}; [ ${#H} = 40 ] || { echo NEED-FULL-SHA; exit 2; }
L=${2:?label}
( . ./slotd-q.sh; P="$P|^test .* \.\.\. FAILED|^test result|panicked|PGCONN|^error"
eval "$(declare -f q | sed 's/head -n 40/head -n 400/; s/tail -n 8/tail -n 30/')"
q hctlpg-$L-${H:0:8}-d $H \
  "T:pgconn-before|psql -h 127.0.0.2 -d postgres -Atc \"select 'PGCONN before ' || count(*) from pg_stat_activity where backend_type='client backend'\"" \
  "T:sampleci-ctl|bash -o pipefail -c 'l6d=\$(mktemp -d /tmp/l6hc.XXXXXX) && export TMPDIR=\$l6d && unset PGHOSTADDR PGHOST; $TL cargo test --locked --no-fail-fast --manifest-path ../tools/sampleci-ctl/Cargo.toml 2>&1; r=\$?; rm -rf \$l6d; exit \$r'" \
  "T:pgconn-after|psql -h 127.0.0.2 -d postgres -Atc \"select 'PGCONN after ' || count(*) from pg_stat_activity where backend_type='client backend'\""
) 2>&1 | grep -E 'DETACHED-LAUNCH|ERROR'
)
