#!/usr/bin/env bash
set -u
RB="$1"; VB="$2"; CLEAR="$3"; TAG="$4"
echo "[$TAG] lane DB = ${DATABASE_URL##*/}"
echo "[$TAG] --- rederive_chunk (leaves residue) ---"
"$RB" --test-threads=1 > "/var/tmp/l1-dod3-proof-$TAG-rederive.log" 2>&1; rr=$?
echo "[$TAG] rederive rc=$rr $(grep -E '^test result:' "/var/tmp/l1-dod3-proof-$TAG-rederive.log" | tail -1)"
echo "[$TAG] --- DUMP before vector ---"
psql "$DATABASE_URL" -At -F '|' -c "SELECT 'OUTBOX', event_kind, count(*), bool_or(processed_at IS NULL) FROM vector_ingest_outbox GROUP BY event_kind" 2>&1 | sed "s/^/[$TAG] /"
psql "$DATABASE_URL" -At -c "SELECT 'OUTBOX-TOTAL='||count(*) FROM vector_ingest_outbox" 2>&1 | sed "s/^/[$TAG] /"
psql "$DATABASE_URL" -At -F '|' -c "SELECT 'BINDING-CURSOR', collection_id, cursor FROM vector_bindings" 2>&1 | sed "s/^/[$TAG] /"
psql "$DATABASE_URL" -At -c "SELECT 'EMBED default='||count(*) FILTER (WHERE is_default)||' total='||count(*) FROM embedding_models" 2>&1 | sed "s/^/[$TAG] /"
if [ "$CLEAR" = yes ]; then
  echo "[$TAG] --- CONTROL: DELETE FROM vector_ingest_outbox ---"
  psql "$DATABASE_URL" -c "DELETE FROM vector_ingest_outbox" 2>&1 | sed "s/^/[$TAG] /"
fi
echo "[$TAG] --- vector (full binary) ---"
"$VB" --test-threads=1 > "/var/tmp/l1-dod3-proof-$TAG-vector.log" 2>&1; vr=$?
echo "[$TAG] vector rc=$vr"
grep -E '^test result:' "/var/tmp/l1-dod3-proof-$TAG-vector.log" | sed "s/^/[$TAG] VEC /"
grep -E 'a_new_version_replaces_the_old_point \.\.\. (ok|FAILED)' "/var/tmp/l1-dod3-proof-$TAG-vector.log" | sed "s/^/[$TAG] VEC /"
