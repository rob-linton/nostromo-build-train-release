"""collect_admission: where work waits BEFORE it reaches a build host.

Since 4 Dec a row starts within seconds of being queued on a host; the waiting moved upstream, into launchers that poll
the slot picker and are answered HOLD. The picker's ledger (rr/slotpick-recent.txt) is trimmed to its last 600 lines,
so this reads it every round and counts what is new: picks, and HOLD answers by reason (PACE = the per-pick charge or
the start gap, LOAD-HOLD = a host over the load hold, TL-CAP = the limit on full test-suite rows per host). It also
counts launcher units still waiting to launch. One admission.sample event per round; nothing is changed.

The ledger can lose lines between two reads when more than 600 are written in a minute; `lost` says so when the oldest
line read is newer than the last one seen.
"""
import json
import os
import re

import trainlib as T

LEDGER = os.environ.get("TRAIN_PICK_LEDGER", os.path.join(T.RR, "slotpick-recent.txt"))
HOLD = re.compile(r"^# (\d{10}) HOLD: ([A-Z-]+)")
PICK = re.compile(r"^([0-9a-z]{1,2}) (\d{10})$")
LOAD5 = re.compile(r"(interim\d)\(load5 ([0-9.]+)")
LAUNCHER_UNITS = ("l6-postcut-rows-*", "l6-launch-*", "l6-arm-*", "l6-armpar-*")


def _etimes(pid):
    """seconds since the process started, or None when it is gone."""
    try:
        st = open("/proc/%s/stat" % pid).read()
        start = int(st[st.rindex(")") + 2:].split()[19])
        up = float(open("/proc/uptime").read().split()[0])
        return max(0, int(up - start / os.sysconf("SC_CLK_TCK")))
    except (OSError, ValueError, IndexError):
        return None


def waiter_ages(c, wf=None, now=None):
    """The ordered picker's waiter list against the waiting processes themselves (observer and XO, 6 Dec: top-class rows
    were losing their place about every five minutes and the listed wait hid it). For each waiter seen in the last 3
    minutes: the LISTED wait (now - its enqueue time) and the REAL wait (the age of the waiting process the line names).
    A waiter whose process is over 2 minutes older than its listed wait has lost its place at least once. Each change of
    a row's enqueue time since the last round is recorded as one picker.waiter_reset event (the row, both times, how long
    since the picker last saw it, whether the waiting process changed). Read-only on the train. -> summary by class."""
    wf = wf or os.path.join(T.RR, "slotpick-waiters.tsv")
    now = now or T.now()
    try:
        lines = open(wf, errors="replace").read().splitlines()
    except OSError:
        return None
    try:
        prev = json.loads(T.kv_get(c, "admission.waiters_prev", "{}"))
    except ValueError:
        prev = {}
    cur, by = {}, {}
    for l in lines:
        f = l.split("\t")
        if len(f) < 7 or not f[2].isdigit() or not f[3].isdigit() or now - int(f[3]) > 180:
            continue
        key = f[6] or f[0]                       # the row (its launch hint), whatever process waits for it
        enq, seen, pid, cls = int(f[2]), int(f[3]), f[4], f[1]
        cur[key] = [enq, seen, pid, cls]
        listed = now - enq
        age = _etimes(pid)
        b = by.setdefault(cls, {"n": 0, "listed": [], "real": [], "lost_place": 0})
        b["n"] += 1
        b["listed"].append(listed)
        if age is not None:
            b["real"].append(age)
            if age - listed > 120:
                b["lost_place"] += 1
    resets = 0
    for key, (enq, seen, pid, cls) in cur.items():
        p = prev.get(key)
        if p and p[0] != enq and enq > p[0]:
            resets += 1
            if resets <= 30:
                T.emit(c, "picker.waiter_reset", key[:120], cls=cls, enq_was=p[0], enq_now=enq, lost_s=enq - p[0],
                       unseen_s=enq - p[1], same_process=(p[2] == pid), process_age_s=_etimes(pid))
    T.kv_set(c, "admission.waiters_prev", json.dumps(cur))
    med = lambda v: sorted(v)[len(v) // 2] if v else None
    return {"resets_this_round": resets,
            "by_class": {k: {"n": b["n"], "listed_median_s": med(b["listed"]), "listed_max_s": max(b["listed"]) if b["listed"] else None,
                             "real_median_s": med(b["real"]), "real_max_s": max(b["real"]) if b["real"] else None,
                             "lost_place": b["lost_place"]} for k, b in sorted(by.items())}}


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
    # Full test-suite rows waiting to be dispatched, and the longest wait: (1) cover launchers that carry check-tests-lane in
    # their own command line (always available); (2) the ordered picker's waiter list, when rr/PICKER-ORDERED is on (every
    # waiter with its class, first-asked time and hint).
    tl_wait, tl_longest = 0, 0
    rc, out, _ = T.run(["ps", "-eo", "etimes=,args="], timeout=30)
    if rc == 0:
        for line in out.splitlines():
            m = re.match(r"\s*(\d+)\s+(.*)", line)
            if m and "queue-X-gaterow.sh" in m.group(2) and "check-tests-lane" in m.group(2) and m.group(2).lstrip().startswith(("bash", "/bin/bash", "/usr/bin/bash")):
                tl_wait += 1
                if int(m.group(1)) < 7 * 86400:   # ps can report an absurd elapsed time for a process it caught mid-exec
                    tl_longest = max(tl_longest, int(m.group(1)))
    ordered = None
    try:
        wf = os.path.join(T.RR, "slotpick-waiters.tsv")
        if os.path.exists(os.path.join(T.RR, "PICKER-ORDERED")) and T.now() - os.path.getmtime(wf) < 300:
            ordered = {"waiters": 0, "by_class": {}, "tl_waiting": 0, "tl_longest_s": 0, "longest_s": 0}
            for l in open(wf, errors="replace"):
                f = l.rstrip("\n").split("\t")
                if len(f) < 7 or not f[2].isdigit() or not f[3].isdigit() or T.now() - int(f[3]) > 180:
                    continue        # a waiter not seen for 3 minutes has gone
                w = T.now() - int(f[2])
                ordered["waiters"] += 1
                ordered["by_class"][f[1]] = ordered["by_class"].get(f[1], 0) + 1
                ordered["longest_s"] = max(ordered["longest_s"], w)
                if re.search(r"check-tests-lane|(^|\s)l\dtl\d", f[6]):
                    ordered["tl_waiting"] += 1
                    ordered["tl_longest_s"] = max(ordered["tl_longest_s"], w)
    except OSError:
        ordered = None
    real = waiter_ages(c)
    if ordered is not None and real is not None:
        ordered["real"] = real
    if last == 0:           # first pass: the ledger's history is not a one-minute sample
        T.kv_set(c, "admission.last_ts", newest)
        return
    T.emit(c, "admission.sample", "picker", picks=picks, holds=holds, hold_total=sum(holds.values()), launchers_waiting=waiting,
           load5_at_hold=loads, window_s=T.now() - int(T.kv_get(c, "admission.last_t", str(T.now() - 60))),
           lost=bool(oldest is not None and last and oldest > last),
           tl_cover_launchers_waiting=tl_wait, tl_cover_longest_s=tl_longest, ordered_picker=ordered)
    T.kv_set(c, "admission.last_ts", newest)
    T.kv_set(c, "admission.last_t", T.now())
    T.kv_set(c, "admission.launchers_waiting", waiting if waiting is not None else "")
    # Rows waiting AT THE PICKER: its own waiter list, each waiter seen in the last 3 minutes. The stall rule counts THESE
    # since 9 Dec 2026: the launcher-unit count above includes lane 6's arm units waiting at the arm lock, which never
    # ask the picker (8 Dec 22:57Z: 21 such units and no row at the picker raised a false SCHED-V3-STALL page). Empty =
    # not known (no waiter list, or it has not been written for 5 minutes): the stall rule then does not fire.
    T.kv_set(c, "admission.picker_waiting", ordered["waiters"] if ordered is not None else "")
    T.kv_set(c, "admission.last_holds", sum(holds.values()))
    T.kv_set(c, "admission.last_picks", picks)
