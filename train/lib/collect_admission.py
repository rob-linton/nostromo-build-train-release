"""collect_admission: where work waits BEFORE it reaches a build host.

Since 4 Dec a row starts within seconds of being queued on a host; the waiting moved upstream, into launchers that poll
the slot picker and are answered HOLD. The picker's ledger (rr/slotpick-recent.txt) is trimmed to its last 600 lines,
so this reads it every round and counts what is new: picks, and HOLD answers by reason (PACE = the per-pick charge or
the start gap, LOAD-HOLD = a host over the load hold, TL-CAP = the limit on full test-suite rows per host). It also
counts launcher units still waiting to launch. One admission.sample event per round; nothing is changed.

The ledger can lose lines between two reads when more than 600 are written in a minute; `lost` says so when the oldest
line read is newer than the last one seen.
"""
import os
import re

import trainlib as T

LEDGER = os.environ.get("TRAIN_PICK_LEDGER", os.path.join(T.RR, "slotpick-recent.txt"))
HOLD = re.compile(r"^# (\d{10}) HOLD: ([A-Z-]+)")
PICK = re.compile(r"^([0-9a-z]{1,2}) (\d{10})$")
LOAD5 = re.compile(r"(interim\d)\(load5 ([0-9.]+)")
LAUNCHER_UNITS = ("l6-postcut-rows-*", "l6-launch-*", "l6-arm-*", "l6-armpar-*")


def collect(c, ctx):
    last = int(T.kv_get(c, "admission.last_ts", "0"))
    try:
        lines = open(LEDGER, errors="replace").read().splitlines()
    except OSError:
        return
    picks, holds, newest, oldest, loads = 0, {}, last, None, {}
    for line in lines:
        m = PICK.match(line)
        ts = None
        if m:
            ts = int(m.group(2))
            if ts > last:
                picks += 1
        else:
            m = HOLD.match(line)
            if m:
                ts = int(m.group(1))
                if ts > last:
                    holds[m.group(2)] = holds.get(m.group(2), 0) + 1
                    for h, v in LOAD5.findall(line):
                        loads[h] = float(v)
        if ts is not None:
            oldest = ts if oldest is None else min(oldest, ts)
            newest = max(newest, ts)
    waiting = None
    rc, out, _ = T.run(["systemctl", "--user", "list-units", "--state=active", "--no-legend", "--plain", *LAUNCHER_UNITS], timeout=30)
    if rc == 0:
        waiting = len([l for l in out.splitlines() if l.strip()])
    if last == 0:           # first pass: the ledger's history is not a one-minute sample
        T.kv_set(c, "admission.last_ts", newest)
        return
    T.emit(c, "admission.sample", "picker", picks=picks, holds=holds, hold_total=sum(holds.values()), launchers_waiting=waiting,
           load5_at_hold=loads, window_s=T.now() - int(T.kv_get(c, "admission.last_t", str(T.now() - 60))),
           lost=bool(oldest is not None and last and oldest > last))
    T.kv_set(c, "admission.last_ts", newest)
    T.kv_set(c, "admission.last_t", T.now())
    T.kv_set(c, "admission.launchers_waiting", waiting if waiting is not None else "")
    T.kv_set(c, "admission.last_holds", sum(holds.values()))
    T.kv_set(c, "admission.last_picks", picks)
