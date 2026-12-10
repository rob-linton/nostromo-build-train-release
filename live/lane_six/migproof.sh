#!/bin/bash
# L6 migproof (L9 ask, XO fold ruling option c): main's two migrations apply OUT OF ORDER on int, through the product's
# own migrator (`sample_project-api migrate` = `sampleci migrate`). Runs in backend/ of a worktree at B (= int A + the 2 files).
# A-binary: built with the 2 files removed (sample_project-db/build.rs reruns on ../../migrations). B-binary: the tree as is.
# Scratch DBs: two fresh databases created next to the lane DB, dropped on exit. Never a shared or lab DB.
set -u
M1=migrations/20261208083500_sessions_oauth_family_id.sql
M2=migrations/20261209093616_user_external_tokens_connected_account.sql
T=$(mktemp -d /tmp/l6mig-XXXXXX)
[ -f "$M1" ] && [ -f "$M2" ] || { echo "MIGPROOF-REFUSED: the 2 migration files are not in this tree"; exit 2; }
[ -n "${DATABASE_URL:-}" ] || { echo "MIGPROOF-REFUSED: no DATABASE_URL (run under the test-lane wrapper)"; exit 2; }
unset SKIP_MIGRATIONS
cp "$M1" "$M2" "$T/"
exe() { python3 -c 'import json,sys
p=""
for l in open(sys.argv[1]):
  try: d=json.loads(l)
  except Exception: continue
  if d.get("reason")=="compiler-artifact" and d.get("target",{}).get("name")=="sample_project-api" and d.get("executable"): p=d["executable"]
print(p)' "$1"; }
# A build: the 2 files removed
rm -f "$M1" "$M2"
cargo build --locked -p sample_project-api --bin sample_project-api --message-format=json > "$T/a.json" 2> "$T/a.err"; ra=$?
cp "$T/$(basename $M1)" "$T/$(basename $M2)" migrations/
[ $ra = 0 ] || { tail -n 20 "$T/a.err"; echo "MIGPROOF-BUILD-A rc=$ra"; exit 10; }
cp "$(exe $T/a.json)" "$T/a-bin" || { echo "MIGPROOF: no A executable"; exit 10; }
# B build: the tree as is
cargo build --locked -p sample_project-api --bin sample_project-api --message-format=json > "$T/b.json" 2> "$T/b.err"; rb=$?
[ $rb = 0 ] || { tail -n 20 "$T/b.err"; echo "MIGPROOF-BUILD-B rc=$rb"; exit 11; }
cp "$(exe $T/b.json)" "$T/b-bin" || { echo "MIGPROOF: no B executable"; exit 11; }
ea=$(grep -a -c 'sessions oauth family id' "$T/a-bin"); eb=$(grep -a -c 'sessions oauth family id' "$T/b-bin")
echo "MIGPROOF-BINARIES a=$(sha256sum < $T/a-bin | cut -c1-12) b=$(sha256sum < $T/b-bin | cut -c1-12) embeds_M1 a=$ea b=$eb"
[ "$ea" = 0 ] && [ "$eb" != 0 ] || { echo "MIGPROOF-REFUSED: the A/B binaries do not differ by the migration set"; exit 12; }
# scratch DBs
url() { python3 -c 'import sys,urllib.parse as u
p=u.urlsplit(sys.argv[1]); print(u.urlunsplit(p._replace(path="/"+sys.argv[2])))' "$DATABASE_URL" "$1"; }
D1="l6migp_$$_1"; D2="l6migp_$$_2"; U1=$(url $D1); U2=$(url $D2)
trap 'psql -q "$DATABASE_URL" -c "DROP DATABASE IF EXISTS $D1" -c "DROP DATABASE IF EXISTS $D2" >/dev/null 2>&1; rm -rf "$T"' EXIT
psql -q -v ON_ERROR_STOP=1 "$DATABASE_URL" -c "CREATE DATABASE $D1" -c "CREATE DATABASE $D2" || { echo "MIGPROOF-REFUSED: cannot create scratch databases"; exit 3; }
q() { psql -At -F ' ' "$1" -c "$2"; }
nfiles=$(ls migrations/*.sql | grep -v '\.down\.sql$' | wc -l)
# Step 1: fresh DB1, A migrate, then B migrate
DATABASE_URL=$U1 "$T/a-bin" migrate > "$T/s1a.log" 2>&1; r1a=$?
n1a=$(q $U1 "SELECT count(*) FROM _sqlx_migrations WHERE success")
DATABASE_URL=$U1 "$T/b-bin" migrate > "$T/s1b.log" 2>&1; r1b=$?
n1b=$(q $U1 "SELECT count(*) FROM _sqlx_migrations WHERE success")
g=$(q $U1 "SELECT string_agg(version::text||':'||success::text, ',' ORDER BY version) FROM _sqlx_migrations WHERE version IN (20261208083500,20261209093616)")
echo "MIGPROOF-STEP1 a_rc=$r1a b_rc=$r1b rows_after_a=$n1a rows_after_b=$n1b gained=[$g]"
[ $r1a = 0 ] || tail -n 15 "$T/s1a.log"; [ $r1b = 0 ] || tail -n 15 "$T/s1b.log"
echo "MIGPROOF-STEP1 last5:"; q $U1 "SELECT version, success FROM _sqlx_migrations ORDER BY installed_on DESC LIMIT 5"
# Step 2: fresh DB2, B migrate
DATABASE_URL=$U2 "$T/b-bin" migrate > "$T/s2.log" 2>&1; r2=$?
n2=$(q $U2 "SELECT count(*) FROM _sqlx_migrations WHERE success")
echo "MIGPROOF-STEP2 b_rc=$r2 rows=$n2 files=$nfiles"
[ $r2 = 0 ] || tail -n 15 "$T/s2.log"
echo "MIGPROOF-STEP2 last5:"; q $U2 "SELECT version, success FROM _sqlx_migrations ORDER BY installed_on DESC LIMIT 5"
ok=1
[ $r1a = 0 ] && [ $r1b = 0 ] && [ "$g" = "20261208083500:true,20261209093616:true" ] && [ $((n1b - n1a)) = 2 ] || ok=0
[ $r2 = 0 ] && [ "$n2" = "$nfiles" ] || ok=0
echo "MIGPROOF-VERDICT $([ $ok = 1 ] && echo PASS || echo FAIL)"
[ $ok = 1 ]
