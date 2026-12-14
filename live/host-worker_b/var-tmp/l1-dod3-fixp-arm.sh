#!/usr/bin/env bash
set -u
RB="$1"; VB="$2"; PRE="$3"; TAG="$4"
echo "[$TAG] lane=${DATABASE_URL##*/} pre=$PRE vb=$(basename "$VB")"
case "$PRE" in
  rederive) "$RB" --test-threads=1 > "/var/tmp/l1-dod3-fixp-$TAG-rederive.log" 2>&1; echo "[$TAG] rederive $(grep -E '^test result:' "/var/tmp/l1-dod3-fixp-$TAG-rederive.log" | tail -1)";;
  seedusers) U="leak-${RANDOM}${RANDOM}"; psql "$DATABASE_URL" -c "INSERT INTO users (username,password_hash,password_salt,email_hash) VALUES ('$U','\\x00'::bytea,'\\x00'::bytea,sha256(convert_to('$U','UTF8')))" 2>&1 | sed "s/^/[$TAG] seed /";;
  none) echo "[$TAG] no pre-residue";;
esac
echo "[$TAG] BEFORE embed: $(psql "$DATABASE_URL" -At -c "SELECT 'total='||count(*)||' default='||count(*) FILTER (WHERE is_default)||' s084b4='||count(*) FILTER (WHERE model_id LIKE 's084b4%') FROM embedding_models")"
echo "[$TAG] BEFORE users: $(psql "$DATABASE_URL" -At -c "SELECT 'total='||count(*)||' is_initialized='||count(*) FILTER (WHERE auth_provider IS DISTINCT FROM 'service_account' AND username <> 'vector-rag-reader') FROM users")"
"$VB" --test-threads=1 > "/var/tmp/l1-dod3-fixp-$TAG-vector.log" 2>&1; vr=$?
echo "[$TAG] vector rc=$vr $(grep -E '^test result:' "/var/tmp/l1-dod3-fixp-$TAG-vector.log" | tail -1)"
grep -E 'a_new_version_replaces_the_old_point \.\.\. (ok|FAILED)' "/var/tmp/l1-dod3-fixp-$TAG-vector.log" | sed "s/^/[$TAG] ANV /"
echo "[$TAG] AFTER embed: $(psql "$DATABASE_URL" -At -c "SELECT 'total='||count(*)||' default='||count(*) FILTER (WHERE is_default)||' s084b4='||count(*) FILTER (WHERE model_id LIKE 's084b4%') FROM embedding_models")"
