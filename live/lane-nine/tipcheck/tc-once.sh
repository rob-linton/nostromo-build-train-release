#!/bin/bash
# L9: one tip-check pass for a systemd timer (replaces the 2 h shell loops). $1 = main | int | node_a.
D=/var/tmp/lane-nine/tipcheck; L="$D/loop-$1.log"; t(){ date -u +%H:%M:%SZ; }
# One pass at a time per name (the unit is oneshot too); each checker call is capped so a hung ssh never blocks the timer.
exec 9>"$D/.lock-tc-$1"; flock -n 9 || { echo "$(t) $1 SKIP: previous pass still running" >> "$L"; exit 0; }
TO=3000
case "$1" in
  main)  out=$(TC_BR=main timeout $TO bash "$D/tc.sh" 2>&1); rc=$?; echo "$(t) main rc=$rc $(printf '%s' "$out" | tail -n 1 | cut -c1-240)" >> "$L"; [ $rc = 1 ] && echo "$(t) TC-MAIN-RED" >> "$L";;
  int)   out=$(timeout $TO bash "$D/tc.sh" 2>&1); rc=$?; echo "$(t) int rc=$rc $(printf '%s' "$out" | tail -n 1 | cut -c1-240)" >> "$L"; [ $rc = 1 ] && echo "$(t) TC-INT-RED" >> "$L";;
  # L9 15 Dec (observer, train manager, 12:44 AEDT): int-fast, then main-fast (each runs only when its tip moved: tc2.sh's
  # same-tip check); the slow tier runs only when BOTH fast tips are checked (each fast mode's last-run = its fetched tip),
  # and is the first to drop.
  node_a) G=/var/tmp/lane-nine/dryG.git
    for m in int main slow; do
      if [ "$m" = slow ]; then ok=1
        for fm in int main; do [ "$(git -C "$G" rev-parse -q --verify "refs/l9/tc2/$fm" 2>/dev/null)" = "$(cut -c1-40 "$D/last-run-node_a-$fm" 2>/dev/null)" ] || ok=; done
        [ -n "$ok" ] || { echo "$(t) node_a slow SKIP: a fast tier's tip is not yet checked (int-fast and main-fast go first)" >> "$L"; continue; }
      fi
      out=$(timeout 5700 bash "$D/tc2.sh" $m 2>&1); rc=$?; line="$(t) node_a $m rc=$rc $(printf '%s' "$out" | tail -n 2 | tr '\n' ' ' | cut -c1-260)"; echo "$line" >> "$L"; [ $rc = 1 ] && { echo "$(t) TC2-$m-RED (recorded, continuing)" >> "$L"; echo "$line" >> "$D/red.log"; }
    done;;
  *) echo "usage: $0 main|int|node_a" >&2; exit 2;;
esac
exit 0
