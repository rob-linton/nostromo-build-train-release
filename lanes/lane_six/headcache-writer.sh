#!/bin/bash
# headcache-writer.sh (L6 9 Dec, XO (b) 16:16Z, observer ruling): one shared PR-head cache for the fleet's head checks.
# Every HEADCACHE_INTERVAL_S (60) one `gh pr list` (open PRs: number + head sha) is written ATOMICALLY (temp file in the same
# dir, then mv) to rr/pr-heads.tsv. Line 1: "# written <epoch> <ISO> n=<count>", then "<PR>\t<head40>" per open PR.
# The epoch is taken BEFORE the gh call, so the age a reader computes is never too young.
# A failed or malformed fetch leaves the previous file in place (readers see it age out at 180 s and fall back to ls-remote).
# Env for tests: HEADCACHE_OUT, HEADCACHE_GH_CMD (a command line run by bash -c), HEADCACHE_ONCE=1 (one write, then exit).
set -u
OUT=${HEADCACHE_OUT:-/var/tmp/example-lane/rr/pr-heads.tsv}; INT=${HEADCACHE_INTERVAL_S:-60}
fetch() {
  if [ -n "${HEADCACHE_GH_CMD:-}" ]; then bash -c "$HEADCACHE_GH_CMD"
  else gh pr list -R ExampleOrg/sample_project --state open --limit 1000 --json number,headRefOid -q '.[]|"\(.number)\t\(.headRefOid)"'; fi; }
once() {
  local d t e n all; d=$(dirname "$OUT"); t=$(mktemp "$d/.pr-heads.XXXXXX") || return 1
  e=$(date -u +%s)
  if fetch > "$t.body" 2>/dev/null; then
    all=$(wc -l < "$t.body")
    n=$(awk -F'\t' 'NF==2 && $1 ~ /^[0-9]+$/ && length($2)==40 && $2 ~ /^[0-9a-f]+$/' "$t.body" | wc -l)
    if [ "$n" -gt 0 ] && [ "$n" = "$all" ]; then
      { echo "# written $e $(date -u -d @"$e" +%FT%TZ) n=$n"; cat "$t.body"; } > "$t" && chmod 0644 "$t" && mv -f "$t" "$OUT"
      rm -f "$t.body"; [ -f "$t" ] && rm -f "$t"; return 0
    fi
    echo "HEADCACHE-MALFORMED $(date -u +%TZ) lines=$all valid=$n (old file kept)" >&2
  else echo "HEADCACHE-FETCH-FAILED $(date -u +%TZ) (old file kept)" >&2; fi
  rm -f "$t" "$t.body"; return 1; }
while :; do
  once
  [ "${HEADCACHE_ONCE:-0}" = 1 ] && exit 0
  sleep "$INT"
done
