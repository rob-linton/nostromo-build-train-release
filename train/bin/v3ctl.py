#!/usr/bin/env python3
"""v3ctl.py: small read-only views over the v3 state store.

  v3ctl.py reaper-list [hours]   rows the reaper would end / has ended, with the evidence for each (for review)
  v3ctl.py gate [hours]          the one-host drain gate (plan WP6): would one build host have carried the last N hours?
  v3ctl.py admission [hours]     picks against HOLD answers and launchers waiting before dispatch
"""
import json
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "lib"))
import trainlib as T   # noqa: E402

HOLD = 90            # rr/LOAD-HOLD
CORES = 96
GATE_LOAD = 0.75 * CORES     # combined load5 of both hosts must fit under this on one host
GATE_SLOTS = 18
GATE_WAIT_P90_S = 600


def pct(v, q):
    if not v:
        return None
    v = sorted(v)
    k = (len(v) - 1) * q
    lo = int(k)
    hi = min(lo + 1, len(v) - 1)
    return v[lo] + (v[hi] - v[lo]) * (k - lo)


def events(c, kind, since):
    for r in c.execute("SELECT t, subject, data FROM events WHERE kind=? AND t>=? ORDER BY t", (kind, since)):
        d = json.loads(r["data"])
        d.update(t=r["t"], subject=r["subject"])
        yield d


def reaper_list(c, hours):
    since = T.now() - int(hours * 3600)
    print(f"reaper mode: {T.kv_get(c, 'reaper.mode')}   last: {T.kv_get(c, 'reaper.last')}   window: last {hours} h")
    print("when(UTC)\tevent\trow\tstate\thost\tchange\trow commit\tcurrent head\twhy\twas-head\ttwin\telapsed-min")
    n = {}
    for kind in ("reaper.would_end", "reaper.ended", "reaper.refused", "reaper.unconfirmed"):
        for e in events(c, kind, since):
            n[kind] = n.get(kind, 0) + 1
            print("\t".join(str(x) for x in (
                time.strftime("%d %H:%M:%S", time.gmtime(e["t"])), kind.split(".")[1], e["subject"], e.get("row_state"), e.get("host"),
                f"#{e.get('pr')} {e.get('change_state')}", str(e.get("row_sha"))[:10], str(e.get("head"))[:10], e.get("why"),
                e.get("was_head"), e.get("twin"), round((e.get("elapsed") or 0) / 60))))
    live = c.execute("SELECT state, COUNT(*) n FROM rows WHERE state IN ('queued','running') GROUP BY state").fetchall()
    print("counts:", n or "none", "| live rows now:", {r["state"]: r["n"] for r in live})


def gate(c, hours):
    since = T.now() - int(hours * 3600)
    by_t = {}
    for e in events(c, "host.sample", since):
        by_t.setdefault(e["t"] // 60, {})[e["subject"]] = e
    both = [m for m in by_t.values() if len(m) == len(T.HOSTS)]
    if len(both) < 10:
        print(f"GATE no data yet: {len(both)} minutes with both hosts sampled in the last {hours} h (need 10)")
        return 2
    load = [sum(h.get("load5") or 0 for h in m.values()) for m in both]
    run = [sum(h.get("running") or 0 for h in m.values()) for m in both]
    que = [sum(h.get("queued") or 0 for h in m.values()) for m in both]
    waits = [r["started_at"] - r["queued_at"] for r in c.execute(
        "SELECT started_at, queued_at FROM rows WHERE started_at>=? AND queued_at IS NOT NULL", (since,)) if r["started_at"] >= r["queued_at"]]
    tl_wait = c.execute("SELECT COUNT(*) FROM rows WHERE state='queued' AND kind='tests-lane'").fetchone()[0]
    adm = list(events(c, "admission.sample", since))
    lw = [a["launchers_waiting"] for a in adm if a.get("launchers_waiting") is not None]
    mean = lambda v: sum(v) / len(v) if v else None   # noqa: E731
    checks = [
        ("combined load5 of both hosts, mean", mean(load), f"<= {GATE_LOAD:.0f} (75% of one host's cores)", mean(load) <= GATE_LOAD),
        ("combined load5, 90th percentile", pct(load, 0.9), f"<= {HOLD} (one host's load hold)", pct(load, 0.9) <= HOLD),
        ("rows running on both hosts, mean", mean(run), f"<= {GATE_SLOTS}", mean(run) <= GATE_SLOTS),
        ("row wait on a host before start, p90 s", pct(waits, 0.9), f"< {GATE_WAIT_P90_S}", (pct(waits, 0.9) or 0) < GATE_WAIT_P90_S),
        ("full test-suite rows waiting now", tl_wait, "= 0", tl_wait == 0),
    ]
    print(f"one-host drain gate over the last {hours} h: {len(both)} minutes sampled, {len(waits)} rows started")
    ok = True
    for name, val, want, good in checks:
        ok = ok and bool(good)
        print(f"  {'PASS' if good else 'FAIL'}  {name}: {val if val is None else round(val, 1)}   want {want}")
    print(f"  INFO  rows queued on hosts, mean {round(mean(que), 1)}; launchers waiting before dispatch, mean "
          f"{round(mean(lw), 1) if lw else 'no data'} (these wait on the picker's pacing, not on slots)")
    print("GATE " + ("MET: one host would have carried this window" if ok else "NOT MET: do not drain a host on these numbers"))
    return 0 if ok else 1


def admission(c, hours):
    since = T.now() - int(hours * 3600)
    a = list(events(c, "admission.sample", since))
    if not a:
        print("no admission samples yet")
        return
    picks = sum(x.get("picks", 0) for x in a)
    holds = {}
    for x in a:
        for k, v in (x.get("holds") or {}).items():
            holds[k] = holds.get(k, 0) + v
    lw = [x["launchers_waiting"] for x in a if x.get("launchers_waiting") is not None]
    print(f"last {hours} h, {len(a)} samples: {picks} picks; HOLD answers {holds or 0}; launchers waiting mean "
          f"{round(sum(lw) / len(lw), 1) if lw else 'n/a'}, max {max(lw) if lw else 'n/a'}")


def main():
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    hours = float(sys.argv[2]) if len(sys.argv) > 2 else 2.0
    c = T.db(readonly=True)
    if cmd == "reaper-list":
        return reaper_list(c, hours)
    if cmd == "gate":
        return gate(c, hours)
    if cmd == "admission":
        return admission(c, hours)
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main() or 0)
