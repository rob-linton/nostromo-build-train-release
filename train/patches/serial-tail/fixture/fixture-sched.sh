#!/bin/bash
# fixture-sched.sh <sched-api4h.sh or sched-a5int.sh file>: L6 13 Dec (XO YES, serial tail; L6 decision Q1). Runs the scheduler in
# API4H_DRY=1 (decide only: no slot, no launch, no file written) against a fake read-only state.db, one case per row shape at the
# sha. A sha is green (SKIP green) only when T:api-full rc 0 AND T:api-full-serial-tail (when the row has one) rc 0; a row with
# no tail step is judged as before. Expected: FAIL on the live and API-ONE base files (case tailred), PASS on the .new files.
set -u
F=$(readlink -f "$1"); T=$(mktemp -d /tmp/lane_six/serialtail-stage/fxs.XXXXXX); mkdir -p $T/rr/lintcut/state
SHA=3fbdbe6969d1bfd0a98bb689e9e8d1d7de2d8281
case "$(basename "$F")" in sched-a5int*) PFX=cra5int;; *) PFX=crapi4h;; esac
pass=0; fail=0
one() {  # one <case> <steps json> <want SKIP|RUN>
  local db=$T/$1.db
  python3 -I - "$db" "$PFX-${SHA:0:8}-x" "$SHA" "$2" <<'PY'
import sqlite3, sys, json, time
db, tag, sha, steps = sys.argv[1:5]
c = sqlite3.connect(db)
c.execute("create table rows (tag text, state text, steps text, secs int, sha text, launched_at real)")
c.execute("create table events (kind text, data text, t real)")
c.execute("insert into rows values (?, 'ended', ?, 100, ?, ?)", (tag, steps, sha, time.time()))
c.execute("insert into events values ('host.sample', ?, ?)", (json.dumps({"disk_free_gb": 5000}), time.time()))
c.commit()
PY
  local out; out=$(env L6_SCHED_GO=fixture API4H_DRY=1 API4H_SHA=$SHA API4H_DB=$db API4H_RR=$T/rr API4H_MIN_FREE_GB=1500 bash "$F" 2>&1)
  local got; got=$(grep -oE '(API4H|A5INT)-(SKIP|RUN)' <<< "$out" | head -n 1 | sed -E 's/.*-//')
  local why; why=$(grep -E '(API4H|A5INT)-(SKIP|RUN)' <<< "$out" | head -n 1 | cut -d' ' -f2- | cut -c1-120)
  if [ "$got" = "$3" ]; then echo "PASS $1: want $3, got $got ($why)"; pass=$((pass+1)); else echo "FAIL $1: want $3, got ${got:-nothing} ($why)"; fail=$((fail+1)); fi
}
echo "FIXTURE-SCHED file=$F tag=$PFX root=$T"
one api-and-tail-green  '[[0, "T:api-full"], [0, "T:api-full-serial-tail"], [0, "T:sampleci-nx"]]' SKIP
one tailred             '[[0, "T:api-full"], [1, "T:api-full-serial-tail"], [0, "T:sampleci-nx"]]' RUN
one tailred-100         '[[0, "T:api-full"], [100, "T:api-full-serial-tail"]]' RUN
one no-tail-step-green  '[[0, "T:api-full"], [0, "T:sampleci-nx"]]' SKIP
one apired-tailgreen    '[[100, "T:api-full"], [0, "T:api-full-serial-tail"]]' RUN
one no-tail-step-apired '[[100, "T:api-full"], [0, "T:sampleci-nx"]]' RUN
echo "FIXTURE-COUNTS pass=$pass fail=$fail total=$((pass+fail))"; [ $fail = 0 ]
