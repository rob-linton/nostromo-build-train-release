#!/bin/bash
# test-union-dead.sh [script]: union-dead.sh verdicts against a fake two-host fleet (L9 2 Dec, XO MAJOR: a live union on a
# two-letter worker_a slot was read NOLOG on worker_b and stopped). Each host is its own HOME; the fake bh.sh runs the host
# command locally with that HOME. --mutants: each protection removed must turn an arm red.
S=${1:-/var/tmp/lane-nine/union-dead.sh}
if [ "${1:-}" = --mutants ]; then
  S=${UD_MUT_BASE:-/var/tmp/lane-nine/union-dead.sh}; bash "$0" "$S" >/dev/null || { echo "base suite red"; exit 1; }; M=$(mktemp -d); bad=0
  mut() { python3 - "$S" "$M/$1.sh" "$2" "$3" <<'PY' || { echo "MUTANT $1: could not apply"; exit 2; }
import sys
s = open(sys.argv[1]).read(); assert s.count(sys.argv[3]) == 1, sys.argv[3]; open(sys.argv[2], "w").write(s.replace(sys.argv[3], sys.argv[4]))
PY
    if TQ=1 bash "$0" "$M/$1.sh" >/dev/null 2>&1; then echo "MUTANT $1: PASSED (vacuous)"; bad=1; else echo "mutant $1: caught"; fi; }
  mut old-host-map 'g|1b|1c|1d|1e) H=worker_a' 'g) H=worker_a'
  mut no-growth-check '-lt $Q ] && { echo LIVE; exit 0; }' '-lt 0 ] && { echo LIVE; exit 0; }'
  mut no-fd-check '= \"\$L\" ] && { echo LIVE; exit 0; }; done' '= \"\$L.x\" ] && { echo LIVE; exit 0; }; done'
  mut unknown-to-worker_b '*) echo UNKNOWN; exit 0;; esac' '*) H=worker_b;; esac'
  rm -rf "$M"; [ $bad = 0 ] && echo "mutants: all caught"; exit $bad
fi
T=$(mktemp -d /var/tmp/l9-udt.XXXXXX); trap 'kill $(jobs -p) 2>/dev/null; rm -rf "$T"' EXIT
mkdir -p "$T/worker_a/review_lane/detached" "$T/worker_b/review_lane/detached"
cat > "$T/bh.sh" <<EOF
#!/bin/bash
h=\$1; shift; [ "\$1" = run ] && shift; HOME="$T/\$h" bash -c "\$1"
EOF
export UNION_BH="$T/bh.sh"; fail=0; n=0
check() { n=$((n + 1)); if [ "$1" = "$2" ]; then [ -n "${TQ:-}" ] || echo "  ok   $3"; else echo "  FAIL $3: got [$1] want [$2]"; fail=$((fail + 1)); fi; }
D1=$T/worker_a/review_lane/detached; D2=$T/worker_b/review_lane/detached
# 1: a running union on slot 1c (worker_a): a process holds its log as fd1
sleep 300 > "$D1/u15300-f210fc86-1c.log" &
check "$(bash "$S" u15300-f210fc86-1c)" LIVE "1c (worker_a) with a live writer is LIVE (was NOLOG on worker_b)"
# 1b: a long quiet step (a 20-min cargo build prints nothing): the writer alone keeps it LIVE
sleep 300 > "$D1/u-quiet000-1c.log" & sleep 0.2; touch -d '-20 min' "$D1/u-quiet000-1c.log"
check "$(bash "$S" u-quiet000-1c)" LIVE "a writer on a log quiet for 20 min is LIVE (the fd check, not growth)"
# 2: same slot family 1b/1d/1e resolve to worker_a
for s in 1b 1d 1e; do echo x > "$D1/u-aaaaaaaa-$s.log"; check "$(bash "$S" u-aaaaaaaa-$s)" LIVE "$s resolves to worker_a (fresh log, no writer: LIVE by growth)"; done
# 3: no writer, log quiet for 20 min: DEAD (positive proof)
echo x > "$D1/u-bbbbbbbb-1c.log"; touch -d '-20 min' "$D1/u-bbbbbbbb-1c.log"
check "$(bash "$S" u-bbbbbbbb-1c)" DEAD "no writer and 20 min quiet: DEAD"
# 4: no writer, log written 1 min ago: LIVE (growth), never DEAD
echo x > "$D1/u-cccccccc-p.log"; touch -d '-1 min' "$D1/u-cccccccc-p.log"
check "$(bash "$S" u-cccccccc-p)" LIVE "no writer but grew 1 min ago: LIVE"
# 5: ended
printf 'x\nDETACHED-END rc=0\n' > "$D2/u-dddddddd-2c.log"; touch -d '-30 min' "$D2/u-dddddddd-2c.log"
check "$(bash "$S" u-dddddddd-2c)" ENDED "2c (worker_b) ended: ENDED"
# 6: worker_b single letters and digits
echo x > "$D2/u-eeeeeeee-l.log"; touch -d '-20 min' "$D2/u-eeeeeeee-l.log"
check "$(bash "$S" u-eeeeeeee-l)" DEAD "l resolves to worker_b"
# 7: a log only on the OTHER host reads NOLOG (callers never relaunch on it)
check "$(bash "$S" u-ffffffff-1c)" NOLOG "no log on the row's host: NOLOG"
# 8: an unknown suffix is UNKNOWN, never a guessed host
echo x > "$D2/u-99999999-zz.log"; touch -d '-20 min' "$D2/u-99999999-zz.log"
check "$(bash "$S" u-99999999-zz)" UNKNOWN "unknown slot suffix: UNKNOWN (never guessed onto worker_b)"
echo "test-union-dead: $((n - fail)) passed, $fail failed"; [ $fail = 0 ]
