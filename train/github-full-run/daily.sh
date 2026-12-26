#!/usr/bin/env bash
# The daily full run of one branch on GitHub (the Captain, 16 Dec 2026 about 12:36 AEDT: "run each branch once a day, make sure
# you compile with debug symbols off"). Started by train-fullrun-daily-<main|int>.timer; docs/FULL-RUNS.md, "The schedule".
# It fetches the branch's tip into the product clone and starts the two runs a hand run starts: `fullrun.py tests --swap --fresh-db` (a fresh database per API test file: docs/FULL-RUNS.md, the test-order reds) and
# `fullrun.py rest`, Ubuntu 26.04 (the Captain, 17 Dec 2026: both daily runs on 26.04, the system build 44 ships on), on throwaway branches full-run/<branch>-daily-<UTC date> and -daily-<UTC date>r.
# fullrun.py's own spend stop applies (it refuses at the month's limit, or when the cost cannot be read).
# FULLRUN_DAILY_DRY=1 builds both commits and pushes nothing.
set -u
b=${1:-}; case $b in main) ref=main;; int) ref=integration/ExampleOrg-agents;; *) echo "usage: daily.sh <main|int>" >&2; exit 2;; esac
here=$(cd "$(dirname "$0")" && pwd); repo=${FULLRUN_PRODUCT_REPO:-/home/reviewer/src/sample_project6}
git -C "$repo" fetch -q origin "$ref" || { echo "DAILY $b: fetch of $ref failed" >&2; exit 3; }
sha=$(git -C "$repo" rev-parse FETCH_HEAD); [[ $sha =~ ^[0-9a-f]{40}$ ]] || { echo "DAILY $b: no tip sha" >&2; exit 3; }
d=$(date -u +%Y%m%d); dry=(); [ "${FULLRUN_DAILY_DRY:-}" = 1 ] && dry=(--dry)
echo "DAILY $b $ref tip=$sha at $(date -u +%FT%TZ)"
# The Captain, /blockers 18 Dec 2026 10:2x AEDT ("Skip when unmoved"): a tip its last daily pair already ran on gets no run.
# FULLRUN_DAILY_FORCE=1 runs anyway. An unreadable last pair runs (fullrun.py last-daily prints nothing).
last=$(python3 "$here/fullrun.py" last-daily "$b" 2>/dev/null)
if [ "$last" = "$sha" ] && [ "${FULLRUN_DAILY_FORCE:-}" != 1 ]; then
  echo "DAILY $b SKIPPED-UNMOVED: $ref is still $sha, which its last daily full run already tested; nothing run"; exit 0; fi
# One daily pair per UTC date (the XO, 26 Dec 2026: a run started by hand in the evening takes the place of the 05:17 run of the next morning, which
# has the same UTC date and would push over its branches). Only a whole pair counts; an unreadable answer runs. FULLRUN_DAILY_FORCE=1 runs anyway.
if [ "${FULLRUN_DAILY_FORCE:-}" != 1 ] && [ "$(git -C "$repo" ls-remote origin "refs/heads/full-run/$b-daily-$d" "refs/heads/full-run/$b-daily-${d}r" 2>/dev/null | grep -c .)" = 2 ]; then
  echo "DAILY $b SKIPPED-HAS-RUN: full-run/$b-daily-$d and -${d}r exist, so today's run was started already; nothing run"; exit 0; fi
rc=0
python3 "$here/fullrun.py" tests "$b" "$sha" "daily-$d" --os 26.04 --swap --fresh-db "${dry[@]}" || rc=$?
python3 "$here/fullrun.py" rest "$b" "$sha" "daily-${d}r" --os 26.04 "${dry[@]}" || rc=$?
exit $rc
