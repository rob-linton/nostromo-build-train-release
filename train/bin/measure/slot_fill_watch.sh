#!/bin/bash
# slot_fill_watch.sh: one line a minute on how full worker_b's slots are and how loaded its CPU is (read-only; the Captain,
# 23 Dec 2026: "filling 100% of the slots and minitoring cpu load"). Appends to ~/train-v3/slot-fill.tsv:
#   utc  running  kept_slots  free  picker_waiters  load1  load5  cpu_some_avg10  rustc_sem_waiters  weight_state
# running, load1/5 from the event store (read-only); kept slots from rr/SLOTS-RETIRED against the picker's 32; picker waiters from
# rr/slotpick-waiters.tsv (seen in the last 180 s); cpu pressure, rustc-sem waiters and the cpu-weight state from the newest line
# of worker_b ~/locks/cpu-weight.tsv (read through L6's bh-train.sh). Run by the fleet-box user timer train-slot-fill-watch.timer.
set -u
RR=${SFW_RR:-/var/tmp/example-lane/rr}
OUT=${SFW_OUT:-$HOME/train-v3/slot-fill.tsv}
now=$(date +%s)
read -r running l1 l5 < <(python3 - <<'E'
import sqlite3, os
c = sqlite3.connect('file:%s?mode=ro' % os.path.expanduser('~/train-v3/state.db'), uri=True, timeout=10)
n = c.execute("select count(*) from rows where state='running' and host='worker_b'").fetchone()[0]
l = c.execute("select load1, load5 from hosts where host='worker_b'").fetchone() or (0, 0)
print(n, l[0], l[1])
E
)
ret=$(sed 's/#.*//' "$RR/SLOTS-RETIRED" 2>/dev/null | wc -w)
kept=$((32 - ret))
w=$(awk -v n="$now" '{split($0, a, "|"); split(a[2], f, "\t"); if (n - f[4] <= 180) c++} END {print c + 0}' "$RR/slotpick-waiters.tsv" 2>/dev/null)
tsv=$(timeout 40 bash "$RR/bh-train.sh" worker_b run 'tail -1 /home/builduser/locks/cpu-weight.tsv' 2>/dev/null | tail -1)
IFS=$'\t' read -r _t wstate _r _c _lo semw psi _a _b <<< "$tsv"
free=$((kept - running)); [ "$free" -lt 0 ] && free=0
printf '%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\n' "$(date -u -d "@$now" +%FT%TZ)" "$running" "$kept" "$free" "${w:-0}" "$l1" "$l5" "${psi:--}" "${semw:--}" "${wstate:--}" >> "$OUT"
