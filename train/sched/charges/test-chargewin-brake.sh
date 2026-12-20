#!/bin/bash
# test-chargewin-brake.sh: the brake on rr/PICK-CHARGE-WINDOW against planted sampler logs. Exit 0 = every case passes.
set -u; H=$(cd "$(dirname "$0")" && pwd); B=$H/chargewin-brake.py; pass=0; fail=0
T=$(mktemp -d); trap 'rm -rf $T' EXIT
case_() {   # name, expect (watching|reverted|idle), file-in (1/0), sampler lines (relative seconds:load1 ...)
  local name=$1 want=$2 fin=$3; shift 3
  rm -rf $T/rr $T/st; mkdir -p $T/rr $T/st; : > $T/rr/CHANGES
  local now; now=$(date +%s)
  [ "$fin" = 1 ] && { echo "window 150" > $T/rr/PICK-CHARGE-WINDOW; touch -d @$((now - 600)) $T/rr/PICK-CHARGE-WINDOW; }
  for s in "$@"; do
    local off=${s%%:*} l1=${s##*:}
    echo "$(date -u -d @$((now + off)) +%FT%TZ) worker_b LOAD $l1 30.00 30.00 PSI 1 1 CPU busy=50%" >> $T/st/load-spikes.log
  done
  local got; got=$(CHARGEWIN_RR=$T/rr CHARGEWIN_STATE=$T/st python3 -B "$B" --once | tail -n 1 | cut -d" " -f1)
  local ok=1; [ "$got" = "$want" ] || ok=
  if [ "$want" = reverted ]; then
    [ ! -e $T/rr/PICK-CHARGE-WINDOW ] && ls $T/rr | grep -q '^PICK-CHARGE-WINDOW\.reverted-' && grep -q 'OPTIMISER BRAKE' $T/rr/CHANGES || ok=
  elif [ "$fin" = 1 ]; then
    [ -e $T/rr/PICK-CHARGE-WINDOW ] && [ ! -s $T/rr/CHANGES ] || ok=
  fi
  if [ -n "$ok" ]; then pass=$((pass + 1)); echo "PASS $name"; else fail=$((fail + 1)); echo "FAIL $name: got $got"; fi
}
case_ "no file: idle"                         idle      0 -60:99 -30:99
case_ "loads under the bars: watching"        watching  1 -90:50 -60:71 -30:70
case_ "one sample over 72: watching"          watching  1 -90:50 -60:80 -30:60
case_ "two samples in a row over 72: out"     reverted  1 -90:50 -60:73 -30:75
case_ "one sample over 96: out"               reverted  1 -90:50 -60:97 -30:40
case_ "over 72 then under then over: watching" watching 1 -90:73 -60:60 -30:73
case_ "readings before the file went in do not count" watching 1 -900:99 -890:99 -30:40
case_ "sampler silent 200 s: out (fails closed)" reverted 1 -200:40
# the second watch, rr/SLOTPICK-MAX-QUEUED (the depth-cap trial): its pure verdict and one live pass on planted files
out=$(CHARGEWIN_RR=$T/rr CHARGEWIN_STATE=$T/st python3 -B - "$B" <<'PY'
import importlib.util, os, sys, time
spec = importlib.util.spec_from_file_location("b", sys.argv[1]); b = importlib.util.module_from_spec(spec); spec.loader.exec_module(b)
now = 2_000_000_000; W = b.MAXQ_WINDOW_S; ok = []
v = b.maxq_verdict
ok.append(v(now - 600, now, 5, [], None) == (None, None))                       # in under 30 min: no judgement yet
b.MAXQ_MIN_STARTS = None; b.starts_30 = lambda t: 26; ok.append(b.maxq_bar(now) == 22)   # the bar: 85% of the half hour before
ok.append(v(now - 4000, now, 25, [], None) == (None, None))                      # at or over the bar: fine
ok.append(v(now - 4000, now, 10, [], None) == (None, now))                       # first pass under: the clock starts
ok.append(v(now - 4000, now, 10, [], now - W + 10)[0] is None)                  # under for 29.8 min: not yet
ok.append(v(now - 4000, now, 10, [], now - W)[0] is not None)                   # under for 30 min: out
ok.append(v(now - 4000, now, 30, [], now - W) == (None, None))                   # back over the bar: the clock resets
ok.append(v(now - 60, now, None, ["x NOT-LAUNCHED t pr=1 head=abc why=error :: boom"], None)[0] is not None)   # a launcher error: out at once
ok.append(v(now - 700, now, None, [], None, 22, 0, 9, 2)[0] is not None)       # no start for 10 min, 9 waiting, 2 slots free: out
ok.append(v(now - 700, now, None, [], None, 22, 0, 45, 0)[0] is None)          # 20 Dec 02:30Z: no start, 45 waiting, all slots running: the machine is full, not a stall
ok.append(v(now - 700, now, None, [], None, 22, 0, 3)[0] is None)              # no start, but only 3 waiting: not a stall
ok.append(v(now - 300, now, None, [], None, 22, 0, 9)[0] is None)              # in under 10 min: not judged yet
ok.append(v(now - 700, now, None, [], None, 22, 2, 9)[0] is None)              # starts are happening: not a stall
rr = os.environ["CHARGEWIN_RR"]; os.makedirs(rr, exist_ok=True); open(os.path.join(rr, "CHANGES"), "w").close()
ok.append(b.maxq_pass(now, 5, 3, 9, 0) == "idle")                                          # no file: idle
open(b.MQ, "w").write("max 1\n"); os.utime(b.MQ, (now - 600, now - 600))
open(b.PLACEMENTS, "w").write(time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now - 30)) + " NOT-LAUNCHED x-cc61c6f5 pr=1 head=cc61c6f5 why=error :: slotpick failed\n")
ok.append(b.maxq_pass(now, 30, 3, 9, 0) == "reverted" and not os.path.exists(b.MQ) and "SLOTPICK-MAX-QUEUED taken out" in open(os.path.join(rr, "CHANGES")).read())
print(" ".join("1" if x else "0" for x in ok))
PY
)
out=$(echo "$out" | tail -n 1)
if [ "$out" = "1 1 1 1 1 1 1 1 1 1 1 1 1 1 1" ]; then pass=$((pass + 1)); echo "PASS SLOTPICK-MAX-QUEUED watch (15 checks)"; else fail=$((fail + 1)); echo "FAIL SLOTPICK-MAX-QUEUED watch: $out"; fi
echo "$pass passed, $fail failed"; [ $fail = 0 ]
