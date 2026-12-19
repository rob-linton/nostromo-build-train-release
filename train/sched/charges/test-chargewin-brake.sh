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
  local got; got=$(CHARGEWIN_RR=$T/rr CHARGEWIN_STATE=$T/st python3 -B "$B" --once | tail -n 1)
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
echo "$pass passed, $fail failed"; [ $fail = 0 ]
