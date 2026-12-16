#!/bin/bash
# sqlc-capture.sh TAG WORKTREE SUITE_OUT: L6 30 Nov (XO rule 21:3xZ). Runs on ec2-buildnode_a inside a chat-suite job after
# check-chat-tests. If the newest check-chat-tests flutter-test.log carries the sqlite3 hook's
# "Hash of downloaded file" refusal, keep every libsqlcipher* file under the job worktree (the hook
# writes <name>.tmp then renames) in $HOME/review_lane/raw/sqlc-<TAG>, with size, sha256, `file`, the first
# 64 bytes as hex, and one re-fetch of the same release URL (HTTP status, final URL, size, sha256).
# Prints SQLC-MISMATCH=0 (nothing to keep) or SQLC-MISMATCH=1 plus the capture lines.
set -u
TAG=$1; WT=$2; OUT=$3
D=$(grep -oE "logs in /var/tmp/check-chat-tests\.[A-Za-z0-9_]+" "$OUT" 2>/dev/null | head -n 1 | cut -d" " -f3)   # this job's own log dir, never another slot's
LOG=${D:+$D/flutter-test.log}
# XO 1 Dec ~22:00Z: pdfium_dart hook "Failed to download PDFium: <url>" (non-200, the hook logs no status) -> one in-job re-fetch of that URL with status, final URL, size, sha256.
if [ -n "$LOG" ] && grep -q 'Failed to download PDFium' "$LOG"; then
  PU=$(grep -m1 -oE 'Failed to download PDFium: https://[^ ]+' "$LOG" | cut -d' ' -f5)
  PE=$HOME/review_lane/raw/pdfium-$TAG-$(date -u +%H%M%S); mkdir -p "$PE"; cp "$LOG" "$PE/flutter-test.log"
  echo "PDFIUM-FAIL=1 evidence=$PE url=$PU"
  curl -sSL --max-time 180 -o "$PE/refetch.tgz" -D "$PE/refetch.headers" -w 'PDFIUM-REFETCH http=%{http_code} size=%{size_download} url=%{url_effective} num_redirects=%{num_redirects}\n' "$PU" 2>&1 | cut -c1-220
  echo "PDFIUM-REFETCH sha256=$(sha256sum < "$PE/refetch.tgz" | cut -d' ' -f1) file=$(file -b "$PE/refetch.tgz" | cut -c1-80)"
  grep -iE '^HTTP/|^retry-after|^x-ratelimit|^x-github-request-id|^content-length' "$PE/refetch.headers" | tr -d '\r' | head -n 12 | sed 's/^/PDFIUM-HDR /'
else echo "PDFIUM-FAIL=0"; fi
if [ -z "$LOG" ] || ! grep -q 'Hash of downloaded file' "$LOG"; then echo "SQLC-MISMATCH=0"; exit 0; fi
E=$HOME/review_lane/raw/sqlc-$TAG; mkdir -p "$E"; cp "$LOG" "$E/flutter-test.log"
echo "SQLC-MISMATCH=1 evidence=$E"
grep -m 3 'Hash of downloaded file' "$LOG" | cut -c1-260
n=0
while IFS= read -r f; do
  n=$((n+1)); c="$E/kept-$n-$(basename "$f")"; cp -p "$f" "$c"
  echo "SQLC-KEPT path=$f size=$(stat -c %s "$c") mtime=$(stat -c %y "$c")"
  echo "SQLC-KEPT sha256=$(sha256sum < "$c" | cut -d' ' -f1)"
  echo "SQLC-KEPT file=$(file -b "$c" | cut -c1-120)"
  echo "SQLC-KEPT head64=$(head -c 64 "$c" | od -An -tx1 | tr -d ' \n')"
done < <(find "$WT" -name 'libsqlcipher*' 2>/dev/null | sort -u)   # the worktree is fresh per job: any copy here is this job's
echo "SQLC-KEPT count=$n"
U=https://github.com/simolus3/sqlite3.dart/releases/download/sqlite3-3.3.3/libsqlcipher.x64.linux.so
curl -sSL --max-time 180 -o "$E/refetch.bin" -w 'SQLC-REFETCH http=%{http_code} size=%{size_download} url=%{url_effective}\n' "$U" 2>&1 | cut -c1-200
echo "SQLC-REFETCH sha256=$(sha256sum < "$E/refetch.bin" | cut -d' ' -f1) pin=0000000000000000000000000000000000000000000000000000000000000000"
echo "SQLC-REFETCH head64=$(head -c 64 "$E/refetch.bin" | od -An -tx1 | tr -d ' \n')"
exit 0
