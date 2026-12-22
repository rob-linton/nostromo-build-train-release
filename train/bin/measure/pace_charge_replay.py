#!/usr/bin/env python3
"""pace_charge_replay.py FROM TO [CHARGE ...]: the picker's start charge replayed at other values (read-only).

The observer's ask of 22 Dec 2026 20:58 AEDT: before anyone touches SLOTPICK_PICK_CHARGE (3 since 20 Dec; rr/slotpick.sh
line ~738), replay tonight's bursts with the charge at 2 and 2.5 against 3, the load hold (rr/LOAD-HOLD, 90) unchanged.
The pace gate: a host's effective load = load5 + CHARGE x (picks on it in the last 300 s); over the hold = "HOLD: PACE".

Sources (all read-only): rr/slotpick-answers.log (every ask: "<epoch> <hint> <first word of the answer>", a slot letter
for a pick), ~/train-v3/state.db (per-minute host.sample load5 for worker_b; rows for each pick's row, its run time and
its slot), ~/train-v3/mem-samples.log (each row's cgroup cpu_usec and anon memory every ~30 s; HOST avail_eff).

What a row adds to load5: each row's cgroup cores (cpu_usec deltas) run through the 5-minute load's exponential average
(tau 300 s); its peak, and its value 5 minutes after its start, per started row. A floor: the shared test PostgreSQL and
the API suite's helper processes are in no row's cgroup.

The replay, in 10 s steps for each charge: a launch whose latest answer was HOLD (pace) may start at a step when
load5' + CHARGE x picks' (last 300 s) <= the hold, fewer than 2 starts' in the last 20 s (rr/PICK-GAP, PICK-GAP-N)
and fewer than 32 rows run'. load5' is the recorded load5 plus, for
each moved row, its load profile at its new start minus at its recorded one; picks' and rows' running likewise. At most
one extra start a step. Recorded picks keep their times unless their launch moved
earlier, so nothing starts later than it did. At the recorded charge (3) the replay still moves some launches (load5 is per minute, the picker reads it at
the ask): compare each charge with the replay at 3, not with the record; the record is printed beside it.
Prints per charge: (a) launches started sooner, the median and worst wait from first ask to start; (b) 10-second steps
with memory headroom (avail_eff, each moved row's own memory moved with it) under the 20 G floor and under 0; (c) the
highest load5 the replay reaches.

Usage: pace_charge_replay.py 2026-12-22T08:00Z 2026-12-22T10:00Z 3 2.5 2      --self-test
"""
import bisect
import calendar
import collections
import json
import math
import os
import sqlite3
import statistics
import sys
import time

HOST = "worker_b"
HOLD = 90.0
SLOTS = 32
WIN = 300
STEP = 10
TAU = 300.0
FLOOR_G = 20
GAP_S, GAP_N = 20, 2   # rr/PICK-GAP 20 s and rr/PICK-GAP-N 2 on 22 Dec 2026: at most 2 starts in 20 s
RR = os.environ.get("TRAIN_RR", "/var/tmp/example-lane/rr")
STATE = os.environ.get("TRAIN_V3_STATE", os.path.expanduser("~/train-v3"))


def parse_t(s):
    s = s.rstrip("Z")
    return calendar.timegm(time.strptime(s, "%Y-%m-%dT%H:%M:%S" if s.count(":") == 2 else "%Y-%m-%dT%H:%M"))


def stem_of(hint_words):
    w = hint_words[0]
    if w.endswith(".sh") and len(hint_words) > 3:
        return hint_words[3]
    return w


def read_answers(path, t0, t1):
    """[(t, key, stem, answer)] in [t0 - 1800, t1]; key = the hint, answer = HOLD / WAIT... or a slot letter."""
    out = []
    lo = t0 - 1800
    with open(path, errors="replace") as fh:
        fh.seek(max(0, os.path.getsize(path) - 40 * 1024 * 1024))
        fh.readline()
        for line in fh:
            p = line.split()
            if len(p) < 3 or not p[0].isdigit():
                continue
            t = int(p[0])
            if t < lo or t > t1:
                continue
            out.append((t, " ".join(p[1:-1]), stem_of(p[1:-1]), p[-1]))
    return out


def is_pick(ans):
    return not ans.endswith(":")


def ema_profile(series_t, series_cpu, start):
    """{offset_s: ema cores} on STEP offsets from a row's cumulative cpu samples (usec), starting at start."""
    if len(series_t) < 2:
        return {}
    prof, ema, k = {}, 0.0, 0
    end = series_t[-1]
    off = 0
    while start + off <= end + STEP:
        t = start + off
        i = bisect.bisect_right(series_t, t) - 1
        if 0 <= i < len(series_t) - 1:
            dt = series_t[i + 1] - series_t[i]
            cores = (series_cpu[i + 1] - series_cpu[i]) / 1e6 / dt if dt > 0 else 0.0
        else:
            cores = 0.0
        ema += (max(0.0, cores) - ema) * (1 - math.exp(-STEP / TAU))
        prof[off] = ema
        off += STEP
    # tail: the average decays after the row ends
    for j in range(1, 90):
        ema *= math.exp(-STEP / TAU)
        prof[off] = ema
        off += STEP
    return prof


def read_mem(path, t0, t1):
    lo = time.strftime("%Y-%m-%dT%H:%M", time.gmtime(t0 - 3600))
    hi = time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(t1 + 1800))
    host, rows = [], collections.defaultdict(lambda: ([], [], []))
    with open(path, errors="replace") as fh:
        fh.seek(max(0, os.path.getsize(path) - 60 * 1024 * 1024))
        fh.readline()
        for line in fh:
            if line[:16] < lo or line[:19] > hi or (" %s " % HOST) not in line:
                continue
            d = dict(x.split("=", 1) for x in line.split() if "=" in x)
            try:
                t = parse_t(line.split()[0])
            except ValueError:
                continue
            if " HOST " in line and d.get("avail_eff_g", "").lstrip("-").isdigit():
                host.append((t, int(d["avail_eff_g"])))
            elif " ROW " in line and d.get("tag") and d.get("cg_cpu_usec", "").isdigit():
                ts, cpu, anon = rows[d["tag"]]
                ts.append(t)
                cpu.append(int(d["cg_cpu_usec"]))
                anon.append(int(d.get("cg_anon_kb") or 0) / 1048576.0)
    return host, rows


def at(ts, vs, t, default=0.0):
    i = bisect.bisect_right(ts, t) - 1
    return vs[i] if i >= 0 else default


def replay(launches, picks_rec, load5, running_rec, prof, charge, t0, t1, hold=HOLD, slots=SLOTS):
    """launches: {key: dict(first=ask start, pick=recorded pick t, holds=[t of HOLD answers], dur=row secs, tag)}.
    picks_rec: sorted recorded pick times (all launches). load5: (ts, vs). running_rec: (ts, vs).
    Returns {key: sim pick t} for launches moved earlier, and the replay's load5 maximum."""
    moved = {}
    lt, lv = load5
    rt, rv = running_rec
    cand = sorted((v["first"], k) for k, v in launches.items() if v["holds"])
    t = t0
    max_l5 = 0.0

    def load_adj(t):
        a = 0.0
        for k, s in moved.items():
            p, r = prof.get(launches[k]["tag"], {}), launches[k]["pick"]
            a += p.get((t - s) // STEP * STEP, 0.0) if t >= s else 0.0
            a -= p.get((t - r) // STEP * STEP, 0.0) if t >= r else 0.0
        return a

    while t <= t1:
        l5 = at(lt, lv, t) + load_adj(t)
        max_l5 = max(max_l5, l5)
        recent = sum(1 for x in picks_rec if t - WIN < x <= t)
        for k, s in moved.items():
            r = launches[k]["pick"]
            recent += (t - WIN < s <= t) - (t - WIN < r <= t)
        gap_n = sum(1 for x in picks_rec if t - GAP_S < x <= t)
        for k, s in moved.items():
            r = launches[k]["pick"]
            gap_n += (t - GAP_S < s <= t) - (t - GAP_S < r <= t)
        run = at(rt, rv, t)
        for k, s in moved.items():
            d, r = launches[k]["dur"], launches[k]["pick"]
            run += (s <= t < s + d) - (r <= t < r + d)
        for first, k in cand:
            v = launches[k]
            if k in moved or not (first <= t < v["pick"]):
                continue
            held_now = [h for h in v["holds"] if h <= t]
            last_ans = max([h for h in v["asks"] if h <= t], default=None)
            if not held_now or last_ans not in v["holds"]:
                continue  # its latest answer was not a pace hold (no slot unlocked, ordering): not ours to move
            if l5 + charge * recent <= hold + 1e-9 and run < slots and gap_n < GAP_N:
                moved[k] = t
            break  # at most one extra start a step, first come first served
        t += STEP
    return moved, max_l5


def main(argv):
    if argv[1:] == ["--self-test"]:
        return self_test()
    t0, t1 = parse_t(argv[1]), parse_t(argv[2])
    charges = [float(x) for x in argv[3:]] or [3.0, 2.5, 2.0]
    con = sqlite3.connect("file:%s/state.db?mode=ro" % STATE, uri=True)
    ans = read_answers(os.path.join(RR, "slotpick-answers.log"), t0, t1)
    # launches: an ask run ending in a pick inside the window
    open_ = collections.defaultdict(list)
    launches = {}
    picks_rec = []
    for t, key, stem, a in sorted(ans):
        if is_pick(a):
            picks_rec.append(t)
            asks = open_.pop(key, [])
            if t0 <= t <= t1:
                launches["%s@%d" % (key, t)] = dict(first=min([x[0] for x in asks] + [t]), pick=t, stem=stem, slot=a,
                                                     asks=[x[0] for x in asks], holds=[x[0] for x in asks if x[1] == "HOLD:"])
        else:
            open_[key].append((t, a))
    picks_rec.sort()
    # rows for picks: stem + slot, started within 15 min of the pick
    rowsby = collections.defaultdict(list)
    for tag, stem, slot, st, en in con.execute(
            "select tag, stem, slot, started_at, ended_at from rows where host = ? and started_at between ? and ?",
            (HOST, t0 - 900, t1 + 900)):
        rowsby[(stem, slot)].append((st, en, tag))
    now = int(time.time())
    for k, v in launches.items():
        best = min(rowsby.get((v["stem"], v["slot"]), []), key=lambda r: abs(r[0] - v["pick"]), default=None)
        if best and abs(best[0] - v["pick"]) < 900:
            v["tag"], v["dur"] = best[2], (best[1] or now) - best[0]
        else:
            v["tag"], v["dur"] = None, 1800
    l5 = [(t, json.loads(d).get("load5")) for t, d in con.execute(
        "select t, data from events where kind = 'host.sample' and subject = ? and t between ? and ? order by t",
        (HOST, t0 - 600, t1 + 600))]
    l5 = [(t, x) for t, x in l5 if x is not None]
    run = [(t, json.loads(d).get("running")) for t, d in con.execute(
        "select t, data from events where kind = 'host.sample' and subject = ? and t between ? and ? order by t",
        (HOST, t0 - 600, t1 + 600))]
    run = [(t, x) for t, x in run if x is not None]
    host, mrows = read_mem(os.path.join(STATE, "mem-samples.log"), t0, t1)
    prof = {}
    for v in launches.values():
        tag = v["tag"]
        if tag and tag in mrows:
            ts, cpu, _ = mrows[tag]
            st = v["pick"]
            prof[tag] = ema_profile(ts, cpu, st)
    # what a row adds to load5
    peaks = [max(p.values()) for p in prof.values() if p]
    at5 = [p.get(300, 0.0) for p in prof.values() if p]
    held = sum(1 for v in launches.values() if v["holds"])
    waits = [(v["pick"] - v["first"]) / 60.0 for v in launches.values()]
    print("PACE CHARGE REPLAY %s to %s on %s, hold %.0f, %d slots: %d launches picked (%d had a pace hold), %d load5 "
          "samples, %d rows with a cpu profile" % (argv[1], argv[2], HOST, HOLD, SLOTS, len(launches), held, len(l5),
                                                  len(prof)))
    if peaks:
        q = lambda xs, f: sorted(xs)[min(len(xs) - 1, int(len(xs) * f))]
        print("ROW LOAD: what a started row adds to load5 (its cgroup cores through the 5-min average; a floor): "
              "peak median %.1f, p90 %.1f; at 5 min median %.1f, p90 %.1f (n=%d)"
              % (statistics.median(peaks), q(peaks, 0.9), statistics.median(at5), q(at5, 0.9), len(peaks)))
    lt, lv = [x[0] for x in l5], [x[1] for x in l5]
    rt, rv = [x[0] for x in run], [x[1] for x in run]
    ht, hv = [h[0] for h in host], [h[1] for h in host]
    for c in charges:
        moved, mx = replay(launches, picks_rec, (lt, lv), (rt, rv), prof, c, t0, t1)
        w = []
        for k, v in launches.items():
            w.append(((moved.get(k, v["pick"])) - v["first"]) / 60.0)
        under20 = under0 = 0
        t = t0
        while t <= t1 and ht:
            e = at(ht, hv, t, hv[0])
            for k, s in moved.items():
                v = launches[k]
                tag, r, d = v["tag"], v["pick"], v["dur"]
                if not tag or tag not in mrows:
                    continue
                ts, _, an = mrows[tag]
                if r <= t < r + d:
                    e += at(ts, an, t)
                if s <= t < s + d:
                    e -= at(ts, an, r + (t - s))
            under20 += e < FLOOR_G
            under0 += e < 0
            t += STEP
        sooner = [(v["pick"] - moved[k]) / 60.0 for k, v in launches.items() if k in moved]
        print("CHARGE %.1f: (a) %d launches sooner (by median %.1f, most %.1f min); wait first ask to start median %.1f, "
              "worst %.1f min; (b) 10-s steps under %d G: %d, under 0: %d; (c) highest load5 %.1f"
              % (c, len(sooner), statistics.median(sooner) if sooner else 0, max(sooner) if sooner else 0,
                 statistics.median(w) if w else 0, max(w) if w else 0, FLOOR_G, under20, under0, mx))
    u20 = u0 = 0
    t = t0
    while t <= t1 and ht:
        e = at(ht, hv, t, hv[0])
        u20 += e < FLOOR_G
        u0 += e < 0
        t += STEP
    print("  recorded: 10-s steps under %d G: %d, under 0: %d" % (FLOOR_G, u20, u0))
    print("  recorded: wait median %.1f, worst %.1f min; recorded highest load5 %.1f"
          % (statistics.median(waits) if waits else 0, max(waits) if waits else 0, max(lv) if lv else 0))
    return 0


def self_test():
    cases = []

    def check(name, got, want):
        cases.append((name, got == want, got, want))

    check("a gate row's stem is its 4th word", stem_of(["queue-X-gaterow.sh", "abc", "cover1one", "x"]), "x")
    check("a lane hint's stem is its first word", stem_of(["l6one18686", "#88686"]), "l6one18686")
    check("a slot letter is a pick", (is_pick("2k"), is_pick("HOLD:"), is_pick("WAIT-UNLOCKED:")), (True, False, False))
    prof = ema_profile([0, 60, 120], [0, 60e6, 120e6], 0)
    check("one core for two minutes climbs the 5-min average under 1", 0.3 < prof[120] < 0.4, True)
    L = {"a": dict(first=0, pick=600, holds=[0, 60], asks=[0, 60], tag="ra", dur=300)}
    moved, _ = replay(L, [600], ([0], [50.0]), ([0], [10]), {}, 3.0, 0, 700)
    check("a pace-held launch under the hold starts at its first step", moved, {"a": 0})
    moved, _ = replay(L, [600], ([0], [91.0]), ([0], [10]), {}, 3.0, 0, 700)
    check("over the hold it keeps its recorded start", moved, {})
    moved, _ = replay(L, [-5, 600], ([0], [87.5]), ([0], [10]), {}, 3.0, 0, 250)
    check("one recent pick at charge 3 holds it", moved, {})
    moved, _ = replay(L, [-5, 600], ([0], [87.5]), ([0], [10]), {}, 2.0, 0, 250)
    check("the same pick at charge 2 lets it start", moved, {"a": 0})
    moved, _ = replay(L, [600], ([0], [50.0]), ([0], [32]), {}, 2.0, 0, 700)
    check("no free slot, no start", moved, {})
    W = {"b": dict(first=0, pick=600, holds=[], asks=[0, 60], tag="rb", dur=300)}
    moved, _ = replay(W, [600], ([0], [10.0]), ([0], [1]), {}, 2.0, 0, 700)
    check("a launch held for another reason is not moved", moved, {})
    failed = [c for c in cases if not c[1]]
    for name, ok, got, want in failed:
        print("FAIL %s: got %r want %r" % (name, got, want))
    print("pace_charge_replay.py --self-test: passed=%d failed=%d" % (len(cases) - len(failed), len(failed)))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
