#!/usr/bin/env python3
"""What the placement rule (rr/SCHED-V3-PLACE, in observe) recorded against what the picker did. Read-only.

Every decision line of the engine carries the rule's own view of each host while it is in observe mode: the projected
load (the larger of the 1-minute and 5-minute loads, plus the points reserved by recent starts), whether the host
would take this start (`cand`), and why not. This prints, for a window:
  - of the starts really made, how many the rule would have refused, with each one listed when --list is given;
  - of the pacing refusals really given, in how many the rule had a host for the row (and in how many seconds);
  - the hosts' loads at the starts it would have refused against those it would have admitted.
One-step figures: each line is judged against what really happened; a start the rule would have added is not carried
forward, and a start it would have refused is not taken back out of the load that followed.

usage: place_whatif.py <from> <to> [--list] [--host worker_b]     times: HH:MM[:SS] UTC (today, or yesterday if in the future) or epochs
"""
import calendar
import json
import os
import sys
import time

STATE = os.path.expanduser(os.environ.get("TRAIN_V3_STATE", "~/train-v3"))
z = lambda t: time.strftime("%H:%M:%S", time.gmtime(t))


def when(s):
    if s.isdigit() and len(s) >= 9:
        return int(s)
    p = [int(x) for x in s.split(":")]
    now = time.time()
    d = time.gmtime(now)
    t = calendar.timegm((d.tm_year, d.tm_mon, d.tm_mday, p[0], p[1], p[2] if len(p) > 2 else 0))
    return t if t <= now + 60 else t - 86400


def seek_time(fh, size, t):
    lo, hi = 0, size
    while hi - lo > 1 << 20:
        mid = (lo + hi) // 2
        fh.seek(mid)
        fh.readline()
        try:
            tt = json.loads(fh.readline()).get("t", 0)
        except ValueError:
            tt = 0
        lo, hi = (mid, hi) if tt < t else (lo, mid)
    return lo


def load(a, b):
    rows = []
    path = os.path.join(STATE, "sched-decisions.jsonl")
    with open(path, "rb") as fh:
        fh.seek(seek_time(fh, os.path.getsize(path), a))
        fh.readline()
        for ln in fh:
            try:
                r = json.loads(ln)
            except ValueError:
                continue
            t = r.get("t", 0)
            if t < a:
                continue
            if t > b:
                break
            rows.append(r)
    return rows


def judge(rows, host=None):
    """Pure. -> dict of counts and the list of starts with the rule's view of the host each landed on."""
    out = {"decisions": len(rows), "no_record": 0, "starts": [], "pace": 0, "pace_with_host": 0, "pace_secs": set(), "host_secs": set()}
    for r in rows:
        pl = r.get("place") or {}
        hosts = pl.get("hosts") or {}
        if not hosts:
            out["no_record"] += 1
            continue
        if r.get("rc") == 0:
            h = r.get("host")
            if host and h != host:
                continue
            v = hosts.get(h) or {}
            out["starts"].append({"t": r["t"], "host": h, "class": r.get("class"), "hint": (r.get("hint") or "")[:60], "cand": v.get("cand"),
                                  "pl": v.get("pl"), "load1": v.get("load1"), "load5": v.get("load5"), "charged": v.get("charged"),
                                  "my": pl.get("my"), "target": pl.get("target"), "why": (v.get("why") or "")[:90]})
        elif "PACE" in (r.get("reason") or ""):
            out["pace"] += 1
            out["pace_secs"].add(r["t"])
            if any(v.get("cand") for k, v in hosts.items() if not host or k == host):
                out["pace_with_host"] += 1
                out["host_secs"].add(r["t"])
    return out


def med(v):
    v = sorted(x for x in v if isinstance(x, (int, float)))
    return v[len(v) // 2] if v else float("nan")


def main():
    args = [x for x in sys.argv[1:] if not x.startswith("--")]
    a, b = when(args[0]), when(args[1])
    host = sys.argv[sys.argv.index("--host") + 1] if "--host" in sys.argv else None
    o = judge(load(a, b), host)
    st = o["starts"]
    ref = [s for s in st if s["cand"] is False]
    adm = [s for s in st if s["cand"]]
    print("Placement rule what-if, %s to %s UTC%s: %d decisions (%d without the rule's record)" % (z(a), z(b), " on " + host if host else "", o["decisions"], o["no_record"]))
    print("  starts really made: %d; the rule would have ADMITTED %d and REFUSED %d (%s)" % (len(st), len(adm), len(ref), ("%.0f%%" % (100.0 * len(ref) / len(st))) if st else "-"))
    print("    at the starts it would have refused: 1-minute load median %.1f, 5-minute %.1f, points reserved %.0f, projected %.1f" % (med(s["load1"] for s in ref), med(s["load5"] for s in ref), med(s["charged"] for s in ref), med(s["pl"] for s in ref)))
    print("    at the starts it would have admitted: 1-minute load median %.1f, 5-minute %.1f, points reserved %.0f, projected %.1f" % (med(s["load1"] for s in adm), med(s["load5"] for s in adm), med(s["charged"] for s in adm), med(s["pl"] for s in adm)))
    print("  pacing refusals really given: %d in %d distinct seconds; the rule had a host for the row in %d (%s), %d of those seconds"
          % (o["pace"], len(o["pace_secs"]), o["pace_with_host"], ("%.0f%%" % (100.0 * o["pace_with_host"] / o["pace"])) if o["pace"] else "-", len(o["host_secs"])))
    if "--list" in sys.argv:
        for s in st:
            print("   %s %-8s class %s %-30s %s projected %s (1-min %s, 5-min %s, reserved %s) + this %s against %s"
                  % (z(s["t"]), s["host"], s["class"], s["hint"].split()[0][:30] if s["hint"] else "", "admit " if s["cand"] else ("REFUSE" if s["cand"] is False else "?     "),
                     s["pl"], s["load1"], s["load5"], s["charged"], s["my"], s["target"]))


if __name__ == "__main__":
    main()
