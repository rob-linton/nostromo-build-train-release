#!/bin/bash
# L6 migproof2 (= migproof1 + restrict-token strip, XO 17 Dec) (17 Dec, L3 #87192 ask): new migration(s) apply as an UPGRADE on a DB already migrated to the set without
# them, and FRESH from empty, through the product's own migrator (`sample_project-api migrate`); with pg_dump present, the two
# schemas must be equal. Args: migration basenames (no .sql). Runs in backend/ under the test-lane wrapper (DATABASE_URL).
# A-binary: built with the new files removed (sample_project-db/build.rs reruns on ../../migrations). B-binary: the tree as is.
# Scratch DBs: two fresh databases next to the lane DB, dropped on exit. Never a shared or lab DB.
set -u
[ $# -ge 1 ] || { echo "MIGPROOF-REFUSED: no migration names"; exit 2; }
T=$(mktemp -d /tmp/l6mig-XXXXXX); F=(); V=()
for m in "$@"; do f=migrations/$m.sql; [ -f "$f" ] || { echo "MIGPROOF-REFUSED: $f is not in this tree"; exit 2; }; F+=("$f"); V+=("${m%%_*}"); cp "$f" "$T/"; done
[ -n "${DATABASE_URL:-}" ] || { echo "MIGPROOF-REFUSED: no DATABASE_URL (run under the test-lane wrapper)"; exit 2; }
unset SKIP_MIGRATIONS
exe() { python3 -c 'import json,sys
p=""
for l in open(sys.argv[1]):
  try: d=json.loads(l)
  except Exception: continue
  if d.get("reason")=="compiler-artifact" and d.get("target",{}).get("name")=="sample_project-api" and d.get("executable"): p=d["executable"]
print(p)' "$1"; }
rm -f "${F[@]}"
cargo build --locked -p sample_project-api --bin sample_project-api --message-format=json > "$T/a.json" 2> "$T/a.err"; ra=$?
for f in "${F[@]}"; do cp "$T/$(basename $f)" migrations/; done
[ $ra = 0 ] || { tail -n 20 "$T/a.err"; echo "MIGPROOF-BUILD-A rc=$ra"; exit 10; }
cp "$(exe $T/a.json)" "$T/a-bin" || { echo "MIGPROOF: no A executable"; exit 10; }
cargo build --locked -p sample_project-api --bin sample_project-api --message-format=json > "$T/b.json" 2> "$T/b.err"; rb=$?
[ $rb = 0 ] || { tail -n 20 "$T/b.err"; echo "MIGPROOF-BUILD-B rc=$rb"; exit 11; }
cp "$(exe $T/b.json)" "$T/b-bin" || { echo "MIGPROOF: no B executable"; exit 11; }
desc=$(basename "${F[0]}" .sql); desc=${desc#*_}; desc=${desc//_/ }
ea=$(grep -a -c "$desc" "$T/a-bin"); eb=$(grep -a -c "$desc" "$T/b-bin")
echo "MIGPROOF-BINARIES a=$(sha256sum < $T/a-bin | cut -c1-12) b=$(sha256sum < $T/b-bin | cut -c1-12) embeds['$desc'] a=$ea b=$eb"
[ "$ea" = 0 ] && [ "$eb" != 0 ] || { echo "MIGPROOF-REFUSED: the A/B binaries do not differ by the migration set"; exit 12; }
url() { python3 -c 'import sys,urllib.parse as u
p=u.urlsplit(sys.argv[1]); print(u.urlunsplit(p._replace(path="/"+sys.argv[2])))' "$DATABASE_URL" "$1"; }
D1="l6migp_$$_1"; D2="l6migp_$$_2"; U1=$(url $D1); U2=$(url $D2)
trap 'psql -q "$DATABASE_URL" -c "DROP DATABASE IF EXISTS $D1" -c "DROP DATABASE IF EXISTS $D2" >/dev/null 2>&1; rm -rf "$T"' EXIT
psql -q -v ON_ERROR_STOP=1 "$DATABASE_URL" -c "CREATE DATABASE $D1" -c "CREATE DATABASE $D2" || { echo "MIGPROOF-REFUSED: cannot create scratch databases"; exit 3; }
q() { psql -At -F ' ' "$1" -c "$2"; }
nfiles=$(ls migrations/*.sql | grep -v '\.down\.sql$' | wc -l); vl=$(IFS=,; echo "${V[*]}"); want=$(for v in "${V[@]}"; do echo "$v:true"; done | sort | paste -sd,)
DATABASE_URL=$U1 "$T/a-bin" migrate > "$T/s1a.log" 2>&1; r1a=$?
n1a=$(q $U1 "SELECT count(*) FROM _sqlx_migrations WHERE success")
DATABASE_URL=$U1 "$T/b-bin" migrate > "$T/s1b.log" 2>&1; r1b=$?
n1b=$(q $U1 "SELECT count(*) FROM _sqlx_migrations WHERE success")
g=$(q $U1 "SELECT string_agg(version::text||':'||success::text, ',' ORDER BY version) FROM _sqlx_migrations WHERE version IN ($vl)")
echo "MIGPROOF-UPGRADE a_rc=$r1a b_rc=$r1b rows_after_a=$n1a rows_after_b=$n1b gained=[$g]"
[ $r1a = 0 ] || tail -n 15 "$T/s1a.log"; [ $r1b = 0 ] || tail -n 15 "$T/s1b.log"
DATABASE_URL=$U2 "$T/b-bin" migrate > "$T/s2.log" 2>&1; r2=$?
n2=$(q $U2 "SELECT count(*) FROM _sqlx_migrations WHERE success")
echo "MIGPROOF-FRESH b_rc=$r2 rows=$n2 files=$nfiles"
[ $r2 = 0 ] || tail -n 15 "$T/s2.log"
ok=1
[ $r1a = 0 ] && [ $r1b = 0 ] && [ "$g" = "$want" ] && [ $((n1b - n1a)) = ${#V[@]} ] || ok=0
[ $r2 = 0 ] && [ "$n2" = "$nfiles" ] || ok=0
if command -v pg_dump >/dev/null; then
  # pg_dump >= 17.6 / 16.10 writes a random per-dump token on two lines, `\restrict <tok>` and `\unrestrict <tok>` (psql
  # meta-command injection fix). Strip exactly those two forms (XO 17 Dec), count them, and nothing else.
  pg_dump -s -x -O --exclude-table=_sqlx_migrations "$U1" 2>"$T/d1.err" | grep -v '^--' > "$T/d1.raw"; pg_dump -s -x -O --exclude-table=_sqlx_migrations "$U2" 2>"$T/d2.err" | grep -v '^--' > "$T/d2.raw"
  for k in 1 2; do grep -vE '^\\(un)?restrict [A-Za-z0-9]+$' "$T/d$k.raw" | sed '/^$/d' > "$T/d$k.sql"; done
  r1=$(grep -cE '^\\(un)?restrict [A-Za-z0-9]+$' "$T/d1.raw"); r2=$(grep -cE '^\\(un)?restrict [A-Za-z0-9]+$' "$T/d2.raw"); echo "MIGPROOF-RESTRICT stripped a=$r1 b=$r2"
  case "$r1:$r2" in 0:0|2:2) ;; *) echo "MIGPROOF-RESTRICT UNEXPECTED (want 0:0 or 2:2)"; ok=0;; esac
  nl1=$(wc -l < "$T/d1.sql"); if [ "$nl1" -lt 100 ]; then echo "MIGPROOF-SCHEMA NO-DATA lines=$nl1"; head -n 3 "$T/d1.err"; ok=0
  elif cmp -s "$T/d1.sql" "$T/d2.sql"; then echo "MIGPROOF-SCHEMA EQUAL lines=$nl1"; else echo "MIGPROOF-SCHEMA DIFFER"; diff "$T/d1.sql" "$T/d2.sql" | head -n 30; ok=0; fi
else echo "MIGPROOF-SCHEMA NOT-RUN (no pg_dump on this host)"; fi
echo "MIGPROOF-VERDICT $([ $ok = 1 ] && echo PASS || echo FAIL)"
[ $ok = 1 ]
