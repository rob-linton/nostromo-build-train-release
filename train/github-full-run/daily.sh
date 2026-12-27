#!/usr/bin/env bash
# The daily full run of one branch on GitHub (the Captain, 16 Dec 2026 about 12:36 AEDT: "run each branch once a day, make sure
# you compile with debug symbols off"). Started by train-fullrun-daily-<main|int>.timer; docs/FULL-RUNS.md, "The schedule".
# It fetches the branch's tip into the product clone and starts the two runs a hand run starts: `fullrun.py tests --swap --fresh-db` (a fresh database per API test file: docs/FULL-RUNS.md, the test-order reds) and
# `fullrun.py rest`, Ubuntu 26.04 (the Captain, 17 Dec 2026: both daily runs on 26.04, the system build 44 ships on), on throwaway branches full-run/<branch>-daily-<date> and -daily-<date>r (our date, not UTC's, since 28 Dec 2026).
# fullrun.py's own spend stop applies (it refuses at the month's limit, or when the cost cannot be read).
# FULLRUN_DAILY_DRY=1 builds both commits and pushes nothing.
set -u
b=${1:-}; case $b in main) ref=main;; int) ref=integration/ExampleOrg-agents;; *) echo "usage: daily.sh <main|int>" >&2; exit 2;; esac
here=$(cd "$(dirname "$0")" && pwd); repo=${FULLRUN_PRODUCT_REPO:-/home/reviewer/src/sample_project6}
# A run that did not start is said aloud (the XO, 28 Dec 2026: the skip of that morning stood only in the service's log): a page for lane 9 and the XO, for main only (integration is
# dead since 23 Dec 2026, so it is skipped as unmoved every evening).
tell() { echo "DAILY $b $*"; [ "${FULLRUN_DAILY_DRY:-}" = 1 ] || [ "$b" != main ] && return 0
  local o=${FULLRUN_TELL_DIR:-/var/tmp/xo-handoff}; local f; f=$o/opt-TO-L9-XO-the-daily-full-run-of-$b-DID-NOT-START-$(TZ=Australia/Melbourne date +%d%b-%H%M).md
  printf '# The daily full run of %s did not start, %s\n\n%s\n\nBy hand: `FULLRUN_DAILY_FORCE=1 bash %s/daily.sh %s`\n' "$b" "$(TZ=Australia/Melbourne date '+%d %b %H:%M %Z')" "$*" "$here" "$b" > "$f" || true; }
git -C "$repo" fetch -q origin "$ref" || { tell "fetch of $ref failed" >&2; exit 3; }
sha=$(git -C "$repo" rev-parse FETCH_HEAD); [[ $sha =~ ^[0-9a-f]{40}$ ]] || { tell "no tip sha" >&2; exit 3; }
d=$(TZ=Australia/Melbourne date +%Y%m%d); dry=(); [ "${FULLRUN_DAILY_DRY:-}" = 1 ] && dry=(--dry)
echo "DAILY $b $ref tip=$sha at $(date -u +%FT%TZ)"
# The Captain, /blockers 18 Dec 2026 10:2x AEDT ("Skip when unmoved"): a tip its last daily pair already ran on gets no run.
# FULLRUN_DAILY_FORCE=1 runs anyway. An unreadable last pair runs (fullrun.py last-daily prints nothing).
last=$(python3 "$here/fullrun.py" last-daily "$b" 2>/dev/null)
if [ "$last" = "$sha" ] && [ "${FULLRUN_DAILY_FORCE:-}" != 1 ]; then
  tell "SKIPPED-UNMOVED: $ref is still $sha, which its last daily full run already tested; nothing run"; exit 0; fi
# Not twice within 12 hours (the XO, 28 Dec 2026; until then one pair per UTC date, 26 Dec): a pair started by hand in the evening takes the place of
# the next 05:17 AEDT run, one started 18 hours before does not. Only a whole pair counts; an unreadable answer runs. FULLRUN_DAILY_FORCE=1 runs anyway.
near=$(python3 "$here/fullrun.py" recent-pair "$b" --hours 12 2>/dev/null)
if [ "${FULLRUN_DAILY_FORCE:-}" != 1 ] && [ -n "$near" ]; then
  tell "SKIPPED-HAS-RUN: $near; nothing run"; exit 0; fi
rc=0
python3 "$here/fullrun.py" tests "$b" "$sha" "daily-$d" --os 26.04 --swap --fresh-db "${dry[@]}" || rc=$?
python3 "$here/fullrun.py" rest "$b" "$sha" "daily-${d}r" --os 26.04 "${dry[@]}" || rc=$?
[ "$rc" = 0 ] || tell "ended with code $rc: at least one of its two runs may not have started; look with gh run list"
exit $rc
