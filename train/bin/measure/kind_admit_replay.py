#!/usr/bin/env python3
"""Admit-by-step-kind on worker_b: what the rule would have done, replayed on the record (read-only).

The observer's ruling of 22 Dec 2026 18:29 AEDT: plain extra slots are closed (a replay put 36 slots under the 20 G
memory floor in 60% of busy samples); "admit by step kind" may be OBSERVED first, changing nothing on the train.
L8's split (/var/tmp/l8-mem, 22 Dec): clippy rows peak about 16 G, API test-program builds about 11 G (at the
link), cargo-check-with-tests about 12 to 15 G; the rest a median 3.5 G. The rule replayed here: a HEAVY row
(any clippy step, or an API build or check step) starts only while fewer than HEAVY_MAX (2) heavy rows run;
otherwise it waits, first come first served, for one to end. Light rows keep their recorded times.

For each row started in the window it records what the rule would have done (admitted, or held and for how long).
It replays the host's 32 slots in 10 s steps: no row starts before its recorded start; waiting rows go in order of
recorded start, a light row may pass a held heavy row. The same replay with no cap is the baseline, so a row counts
as HELD only for the time the cap adds. It prints the observer's three numbers:
  1. rows held, and for how long (count, total, median, longest);
  2. the lowest memory headroom the rule would have produced (avail_eff: MemAvailable minus the 32 G shm reserve,
     from ~/train-v3/mem-samples.log HOST lines, adjusted by each moved row's own recorded anon memory, taken at
     the same point of its run);
  3. how many light rows could have used a freed slot (a row that was waiting for a slot, by the store's queued_at
     to started_at, while a held heavy row's slot stood empty), and the freed slot-minutes.
Limits: a held row's memory profile is assumed to move with it unchanged; rows started before the window keep
their times and count against the cap; the replay drift line says how far the no-cap replay already moves rows.

Usage: kind_admit_replay.py FROM TO [--heavy-max N] [--extra-slots K [--gate-g G]] [--rows]   (UTC, e.g. 2026-12-22T08:00Z 2026-12-22T20:00Z)
       kind_admit_replay.py --self-test
Opens ~/train-v3/state.db read-only (TRAIN_V3_STATE moves it) and reads mem-samples.log; writes nothing.
"""
import bisect
import calendar
import json
import os
import re
import sqlite3
import statistics
import sys
import time

HEAVY_MAX = 2
SLOTS = 32       # worker_b at full size (rr/SLOTS-RETIRED, 20 Dec 2026)
STEP = 10        # seconds per replay step
NO_CAP = 10 ** 6
LIGHT_G = 4.0     # a light row's reserve (L8: light rows median 3.5 G)
HOST = "worker_b"
# L8's kinds.py (22 Dec 2026), cut to the two heavy kinds of the proposal.
CLIPPY_RE = re.compile(r"clippy")
API_RE = re.compile(
    r"^(check-(workspace|test-features|sample_project-api|api-only-build-tests)|sample_project-api-tests-compile|"
    r"check-sampleci-package-manifest|check-test-only|api-check-no-default|check-vector-security|check-full-surface|"
    r"api|api\d+|sample_project-api|pw-sample_project-api|fcra?-|governance-safety|s24-api|s82-bench|api11|api30)")


def kind(labels):
    """'clippy', 'api' or 'light' for a row's step labels (T: prefix optional)."""
    names = [l[2:] if l.startswith("T:") else l for l in labels]
    if any(CLIPPY_RE.search(n) for n in names):
        return "clippy"
    if any(API_RE.search(n) for n in names):
        return "api"
    return "light"


def step_labels(steps_json):
    try:
        steps = json.loads(steps_json or "[]")
    except ValueError:
        return []
    return [s[1] for s in steps if isinstance(s, list) and len(s) == 2 and isinstance(s[1], str)]


def replay(rows, heavy_max=HEAVY_MAX, slots=SLOTS, step=STEP):
    """rows: dicts with tag, kind, start, end (epoch s), and fixed=True for a row that started before the window
    (it keeps its times and holds its slot). Returns {tag: sim_start} for every row.

    A time-stepped replay of the host's slots: no row starts before its recorded start; at each step the waiting
    rows are taken in order of recorded start, and one starts if a slot is free and, when it is heavy, fewer than
    heavy_max heavy rows run. A row may pass a held heavy row. With no cap, a row is delayed only where the
    recorded starts overfilled the slots (the replay's drift, printed beside the result)."""
    sim, running = {}, []  # running: (end, heavy)
    pend = []
    for r in sorted(rows, key=lambda r: (r["start"], r["tag"])):
        if r.get("fixed"):
            sim[r["tag"]] = r["start"]
            running.append((r["end"], r["kind"] != "light"))
        else:
            pend.append(r)
    if not pend:
        return sim
    t = pend[0]["start"]
    while pend:
        running = [x for x in running if x[0] > t]
        heavy = sum(1 for x in running if x[1])
        left = []
        for r in pend:
            if r["start"] > t:
                left.append(r)
                continue
            hv = r["kind"] != "light"
            if len(running) < slots and (not hv or heavy < heavy_max):
                sim[r["tag"]] = t
                running.append((t + r["end"] - r["start"], hv))
                heavy += hv
            else:
                left.append(r)
        pend = left
        t += step
    return sim


def parse_t(s):
    s = s.rstrip("Z")
    fmt = "%Y-%m-%dT%H:%M:%S" if s.count(":") == 2 else "%Y-%m-%dT%H:%M"
    return calendar.timegm(time.strptime(s, fmt))


def read_mem(path, t0, t1):
    """HOST samples [(t, avail_eff_g)] and ROW series {tag: ([t...], [anon_g...])} within [t0, t1]."""
    lo = time.strftime("%Y-%m-%dT%H:%M", time.gmtime(t0))
    hi = time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(t1 + 60))
    host, series = [], {}
    with open(path, errors="replace") as fh:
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
            elif " ROW " in line and d.get("tag") and d.get("cg_anon_kb", "").isdigit():
                ts, vs = series.setdefault(d["tag"], ([], []))
                ts.append(t)
                vs.append(int(d["cg_anon_kb"]) / 1048576.0)
    return host, series


def mem_at(series, tag, t):
    """The row's anon G at time t of its own recorded run (nearest earlier sample), 0 if none."""
    if tag not in series:
        return 0.0
    ts, vs = series[tag]
    i = bisect.bisect_right(ts, t) - 1
    return vs[i] if i >= 0 else 0.0


def headroom(host, series, rows, sim):
    """Lowest recorded and replayed avail_eff, with their times."""
    moved = [r for r in rows if sim[r["tag"]] != r["start"]]
    worst_rec = worst_sim = None
    for t, eff in host:
        adj = 0.0
        for r in moved:
            d, s = r["end"] - r["start"], sim[r["tag"]]
            if r["start"] <= t < r["end"]:
                adj += mem_at(series, r["tag"], t)            # it ran then; in the replay it had not
            if s <= t < s + d:
                adj -= mem_at(series, r["tag"], r["start"] + (t - s))  # in the replay it runs then
        if worst_rec is None or eff < worst_rec[1]:
            worst_rec = (t, eff)
        if worst_sim is None or eff + adj < worst_sim[1]:
            worst_sim = (t, eff + adj)
    return worst_rec, worst_sim


def extra_slots(rows, waits, host, series, k, gate_g, light_g=LIGHT_G, step=STEP):
    """The Captain's idea of 22 Dec 2026 19:1x AEDT, observed only: k extra slots that take a waiting LIGHT row only
    when the host's headroom (avail_eff, less the light rows already moved into extra slots, plus light_g for the
    new one) stays at or above gate_g. Returns (started early [(tag, minutes earlier)], lowest headroom (t, G))."""
    if not host:
        return [], None
    ht = [h[0] for h in host]
    byt = {r["tag"]: r for r in rows}
    cand = sorted(((q, s, tag) for tag, (q, s) in waits.items() if s - q > step), key=lambda x: x[0])
    t, t_end = min(h[0] for h in host), max(h[0] for h in host)
    early, extra, worst = [], [], None  # extra: (tag, early start, duration)
    while t <= t_end:
        i = bisect.bisect_right(ht, t) - 1
        eff = host[i][1] if i >= 0 else host[0][1]
        extra = [x for x in extra if x[1] + x[2] > t]
        adj = 0.0
        for tag, es, d in extra:
            r = byt[tag]
            if r["start"] <= t < r["end"]:
                adj += mem_at(series, tag, t)
            adj -= mem_at(series, tag, r["start"] + (t - es))
        for q, st, tag in cand:
            if len(extra) >= k:
                break
            if q <= t < st and tag not in {x[0] for x in extra} and tag not in {e[0] for e in early} \
                    and eff + adj - light_g >= gate_g:
                r = byt[tag]
                extra.append((tag, t, r["end"] - r["start"]))
                early.append((tag, (st - t) / 60.0))
                adj -= light_g
        if worst is None or eff + adj < worst[1]:
            worst = (t, eff + adj)
        t += step
    return early, worst


def freed(rows, sim, waits, nocap=None):
    """Light rows waiting for a slot while a held heavy row's slot stood empty, and the freed slot-minutes.
    A hold runs from where the row starts with no cap (nocap; its recorded start when not given) to its start."""
    nocap = nocap or {r["tag"]: r["start"] for r in rows}
    holds = [(nocap[r["tag"]], sim[r["tag"]]) for r in rows if sim[r["tag"]] - nocap[r["tag"]] > STEP]
    users = set()
    for tag, (q, s) in waits.items():
        for a, b in holds:
            if q < b and s > a:
                users.add(tag)
                break
    return users, sum(b - a for a, b in holds) / 60.0


def fmt_t(t):
    return time.strftime("%H:%MZ", time.gmtime(t))


def main(argv):
    if argv[1:] == ["--self-test"]:
        return self_test()
    if len(argv) < 3:
        print(__doc__.strip().splitlines()[-4])
        return 2
    t0, t1 = parse_t(argv[1]), parse_t(argv[2])
    hmax = int(argv[argv.index("--heavy-max") + 1]) if "--heavy-max" in argv else HEAVY_MAX
    base = os.environ.get("TRAIN_V3_STATE", os.path.expanduser("~/train-v3"))
    con = sqlite3.connect("file:%s/state.db?mode=ro" % base, uri=True)
    rows, waits = [], {}
    now = int(time.time())
    # every row that ran in the window, so the cap sees rows started before it and rows still running at its end
    for tag, q, st, en, steps in con.execute(
            "select tag, queued_at, started_at, ended_at, steps from rows where host = ? and started_at is not null "
            "and started_at < ? and (ended_at is null or ended_at > ?)", (HOST, t1, t0)):
        k = kind(step_labels(steps))
        rows.append(dict(tag=tag, kind=k, start=st, end=en or now, fixed=st < t0))
        if k == "light" and q and st > q:
            waits[tag] = (q, st)
    sim = replay(rows, hmax)
    nocap = replay(rows, NO_CAP)
    drift = [sim_b - r["start"] for r in rows for sim_b in [nocap[r["tag"]]] if sim_b > r["start"]]
    # held = delayed by the cap beyond where the same replay with no cap starts the row (drift and step left out)
    held = sorted(((sim[r["tag"]] - nocap[r["tag"]]) / 60.0, r["tag"]) for r in rows
                  if sim[r["tag"]] - nocap[r["tag"]] > STEP)
    rows_in = [r for r in rows if not r.get("fixed")]
    host, series = read_mem(os.path.join(base, "mem-samples.log"), t0, t1)
    worst_rec, worst_sim = headroom(host, series, rows, sim) if host else (None, None)
    users, slot_min = freed(rows, sim, waits, nocap)
    conc = []
    for r in rows_in:
        if r["kind"] != "light":
            conc.append(sum(1 for o in rows if o["kind"] != "light" and o["start"] <= r["start"] < o["end"]))
    n = {k: sum(1 for r in rows_in if r["kind"] == k) for k in ("clippy", "api", "light")}
    print("KIND-ADMIT REPLAY %s to %s on %s (heavy max %d): %d rows (clippy %d, api %d, light %d); %d HOST samples"
          % (argv[1], argv[2], HOST, hmax, len(rows_in), n["clippy"], n["api"], n["light"], len(host)))
    if conc:
        conc.sort()
        print("  recorded heavy rows running at a heavy row's start: median %d, p90 %d, max %d"
              % (conc[len(conc) // 2], conc[int(len(conc) * 0.9)], conc[-1]))
    print("  replay drift (no cap; rows delayed only because the recorded starts overfilled %d slots): %d rows, %.0f min"
          % (SLOTS, len(drift), sum(drift) / 60.0))
    if held:
        mins = [h[0] for h in held]
        print("1 HELD: %d rows, %.0f min in all, median %.1f min, longest %.1f min (%s)"
              % (len(held), sum(mins), statistics.median(mins), mins[-1], held[-1][1]))
    else:
        print("1 HELD: 0 rows")
    if worst_sim:
        print("2 LOWEST HEADROOM (avail_eff, floor 20 G): replayed %.0f G at %s; recorded %.0f G at %s"
              % (worst_sim[1], fmt_t(worst_sim[0]), worst_rec[1], fmt_t(worst_rec[0])))
    else:
        print("2 LOWEST HEADROOM: no HOST samples in the window")
    print("3 FREED SLOTS: %d light rows were waiting while a held row's slot stood empty; %.0f freed slot-minutes"
          % (len(users), slot_min))
    if "--extra-slots" in argv:
        k = int(argv[argv.index("--extra-slots") + 1])
        gate = float(argv[argv.index("--gate-g") + 1]) if "--gate-g" in argv else 30.0
        early, worst = extra_slots(rows, waits, host, series, k, gate)
        mins = [e[1] for e in early]
        print("EXTRA SLOTS (observed only; %d light-only slots, each starting a waiting light row only at %.0f G or more): "
              "%d rows started early, %.0f row-min sooner in all%s; lowest headroom %s"
              % (k, gate, len(early), sum(mins), ", median %.1f min" % statistics.median(mins) if mins else "",
                 "%.0f G at %s" % (worst[1], fmt_t(worst[0])) if worst else "no HOST samples"))
    if "--rows" in argv:
        for r in sorted(rows, key=lambda r: r["start"]):
            h = (sim[r["tag"]] - r["start"]) / 60.0
            print("ROW %s %s %s %s" % (fmt_t(r["start"]), r["tag"], r["kind"], "held %.1f min" % h if h else "admitted"))
    return 0


def self_test():
    cases = []

    def check(name, got, want):
        cases.append((name, got == want, got, want))

    check("clippy step is clippy", kind(["T:rustfmt", "T:clippy-p-backend"]), "clippy")
    check("api named step is api", kind(["T:sample_project-api-named"]), "api")
    check("api fold step is api", kind(["T:api-sweep_oldchat-nx"]), "api")
    check("i18n row is light", kind(["T:i18n-chat-de", "T:rustfmt"]), "light")
    rows = [dict(tag="a", kind="api", start=0, end=600), dict(tag="b", kind="clippy", start=60, end=660),
            dict(tag="c", kind="api", start=120, end=420), dict(tag="d", kind="light", start=130, end=200)]
    sim = replay(rows)
    check("third heavy row held until the first heavy ends", sim["c"], 600)
    check("light row never held", sim["d"], 130)
    check("two heavy rows admitted", (sim["a"], sim["b"]), (0, 60))
    pre = [dict(tag="p", kind="api", start=-100, end=500, fixed=True), dict(tag="q", kind="clippy", start=-50,
           end=400, fixed=True), dict(tag="r", kind="api", start=10, end=100)]
    check("a row from before the window counts against the cap", replay(pre)["r"], 400)
    two = [dict(tag="x", kind="light", start=0, end=100), dict(tag="y", kind="light", start=50, end=80)]
    check("a full host delays a light row to the first free slot", replay(two, slots=1)["y"], 100)
    check("a light row passes a held heavy row", replay(rows + [dict(tag="z", kind="light", start=125, end=140)],
                                                        slots=4)["z"], 130)
    series = {"a": ([0, 300], [10.0, 10.0]), "b": ([60], [16.0]), "c": ([120, 300], [11.0, 11.0])}
    host = [(130, 30), (650, 40)]
    _, ws = headroom(host, series, rows, sim)
    check("holding c raises headroom while it waits", ws, (650, 29.0))
    users, slot_min = freed(rows, sim, {"d": (125, 130), "e": (700, 760)})
    check("a light row waiting in the hold is counted", (sorted(users), slot_min), (["d"], 8.0))
    wt = {"d": (100, 400)}
    hs = [(100, 50), (200, 50), (300, 50), (400, 50)]
    ser = {"d": ([130], [3.0])}
    rr = [dict(tag="d", kind="light", start=400, end=500)]
    e, w = extra_slots(rr, wt, hs, ser, 1, 30.0)
    check("an extra slot starts a waiting light row when memory allows", [(x[0], round(x[1])) for x in e], [("d", 5)])
    e, w = extra_slots(rr, wt, [(100, 30), (400, 30)], ser, 1, 30.0)
    check("an extra slot waits when memory is under the gate", e, [])
    failed = [c for c in cases if not c[1]]
    for name, ok, got, want in failed:
        print("FAIL %s: got %r want %r" % (name, got, want))
    print("kind_admit_replay.py --self-test: passed=%d failed=%d" % (len(cases) - len(failed), len(failed)))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
