#!/usr/bin/env python3
"""window.py <UTC switch time, YYYY-MM-DDTHH:MM:SS> [minutes=30] [name-regex]: the same figures for the N minutes before and
after one live change, from the event store. Read-only.

Per window: picks and rows started a minute (by kind), HOLD answers, launchers waiting (mean, first, last) and the arrival
rate that implies (change in waiting + picks, a minute: if starts rise and waiting does not fall, the queue is being
refilled as fast as it drains), full test-suite cover launchers waiting, load5 per host (mean, max, samples over 90 and
96), rows ended and red per 100 with each red named, control-file changes and reaper acts in the span. With a name regex,
lane rows started are also split into matching and not (for a charge-table line).
The switch time is converted with calendar.timegm and printed back, so a wrong epoch shows.
"""
import calendar, json, os, re, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "lib"))
import trainlib as T

f = lambda x: time.strftime("%H:%M:%SZ", time.gmtime(x)) if x else "-"


def win(c, name, a, b, rx):
    ev = [json.loads(r["data"]) for r in c.execute("select data from events where kind='admission.sample' and t>=? and t<?", (a, b))]
    picks = sum(e.get("picks", 0) for e in ev); holds = {}
    for e in ev:
        for k, v in (e.get("holds") or {}).items():
            holds[k] = holds.get(k, 0) + v
    lw = [e["launchers_waiting"] for e in ev if e.get("launchers_waiting") is not None]
    tl = [e["tl_cover_launchers_waiting"] for e in ev if e.get("tl_cover_launchers_waiting") is not None]
    tll = [x for x in (e.get("tl_cover_longest_s") or 0 for e in ev) if x < 7 * 86400]   # drop absurd elapsed times
    hs = {}
    for r in c.execute("select subject, data from events where kind='host.sample' and t>=? and t<?", (a, b)):
        hs.setdefault(r["subject"], []).append(json.loads(r["data"]).get("load5") or 0)
    kinds, hit, miss = {}, 0, 0
    for r in c.execute("select kind, stem from rows where started_at>=? and started_at<?", (a, b)):
        kinds[r["kind"]] = kinds.get(r["kind"], 0) + 1
        if rx and r["kind"] == "lane":
            if rx.match(r["stem"] or ""):
                hit += 1
            else:
                miss += 1
    started = sum(kinds.values()); mn = (b - a) / 60
    ended, reds = 0, []
    for r in c.execute("select tag, host, rc, steps, ended_at, started_at, load_end from rows where state='ended' and ended_at>=? and ended_at<?", (a, b)):
        ended += 1; st = json.loads(r["steps"] or "[]")
        bad = [s[1][:50] for s in st if s[0] != 0]
        if (r["rc"] or 0) != 0 or bad:
            reds.append((r["tag"], r["host"], f(r["started_at"]), f(r["ended_at"]), r["load_end"], bad[:2]))
    print(f"{name} {f(a)}-{f(b)}: samples {len(ev)}; picks {picks} ({picks / mn:.2f}/min); rows started {started} ({started / mn:.2f}/min) {kinds}")
    if rx:
        print(f"  lane rows started: {hit} matching the name line, {miss} not")
    arr = ((lw[-1] - lw[0] + picks) / mn) if lw else None
    print(f"  holds {holds}; launchers waiting mean {sum(lw) / max(1, len(lw)):.0f} (first {lw[0] if lw else '-'}, last {lw[-1] if lw else '-'});"
          f" implied arrivals {arr:.2f}/min against {picks / mn:.2f}/min picked" if arr is not None else "  no admission samples")
    print(f"  full-suite cover launchers waiting mean {sum(tl) / max(1, len(tl)):.1f}, longest {max(tll or [0]) / 60:.0f} min")
    print("  load5 " + "; ".join(f"{h} mean {sum(v) / len(v):.1f} max {max(v):.1f} over90 {sum(1 for x in v if x > 90)} over96 {sum(1 for x in v if x > 96)}" for h, v in sorted(hs.items())))
    print(f"  rows ended {ended}, red {len(reds)} ({100 * len(reds) / max(1, ended):.0f} per 100)")
    for r in reds:
        print("    RED", *r)


def main():
    on = calendar.timegm(time.strptime(sys.argv[1], "%Y-%m-%dT%H:%M:%S"))
    mins = float(sys.argv[2]) if len(sys.argv) > 2 else 30.0
    rx = re.compile(sys.argv[3]) if len(sys.argv) > 3 else None
    c = T.db(readonly=True)
    print(f"switch {time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(on))} (epoch {on}); now {f(T.now())}; after-window {'complete' if T.now() >= on + mins * 60 else 'NOT complete'}")
    win(c, "BEFORE", on - mins * 60, on, rx); win(c, "AFTER ", on, on + mins * 60, rx)
    for r in c.execute("select t, subject, data from events where kind in ('control.changed','control.state') and t>=? and t<? order by t", (on - mins * 60, on + mins * 60)):
        print("  control", f(r["t"]), r["subject"], r["data"][:90])
    n = c.execute("select count(*) from events where kind='reaper.ended' and t>=? and t<?", (on - mins * 60, on)).fetchone()[0]
    m = c.execute("select count(*) from events where kind='reaper.ended' and t>=? and t<?", (on, on + mins * 60)).fetchone()[0]
    print(f"  reaper ended rows: {n} before, {m} after")


if __name__ == "__main__":
    main()
