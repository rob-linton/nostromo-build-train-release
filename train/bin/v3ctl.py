#!/usr/bin/env python3
"""v3ctl.py: small read-only views over the v3 state store.

  v3ctl.py reaper-list [hours]   rows the reaper would end / has ended, with the evidence for each (for review)
  v3ctl.py gate [hours]          the one-host drain gate (plan WP6): would one build host have carried the last N hours?
  v3ctl.py admission [hours]     picks against HOLD answers and launchers waiting before dispatch
  v3ctl.py slots a,b [hours]     rows on the named slots against the other slots of the same host, by kind (a slot trial)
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
    # slot time handed back: for each row ended while running, its kind's usual (median) run minus what it had already run
    med = {}
    for r in c.execute("SELECT kind, secs FROM rows WHERE state='ended' AND secs IS NOT NULL AND ended_at>=?", (T.now() - 72 * 3600,)):
        med.setdefault(r["kind"], []).append(r["secs"])
    med = {k: pct(v, 0.5) for k, v in med.items() if len(v) >= 20}
    spent = saved = k = 0
    for e in events(c, "reaper.ended", since):
        if e.get("row_state") != "running":
            continue
        k += 1
        spent += e.get("elapsed") or 0
        saved += max(0, (med.get(e.get("row_kind")) or 0) - (e.get("elapsed") or 0))
    if k:
        print(f"started rows ended: {k}; slot-minutes they had already used {round(spent / 60)}; slot-minutes handed back, estimated from each "
              f"kind's median run {round(saved / 60)} (a full test-suite cover runs far longer than a median cover, so this is a floor)")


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
        ("full test-suite rows waiting on a host now", tl_wait, "= 0", tl_wait == 0),
        # since 4 Dec work waits before dispatch, in launchers polling the picker: a host cannot be given up while they queue
        ("launchers waiting before dispatch, mean", mean(lw) if lw else None, "<= 10", bool(lw) and mean(lw) <= 10),
    ]
    print(f"one-host drain gate over the last {hours} h: {len(both)} minutes sampled, {len(waits)} rows started")
    ok = True
    for name, val, want, good in checks:
        ok = ok and bool(good)
        print(f"  {'PASS' if good else 'FAIL'}  {name}: {val if val is None else round(val, 1)}   want {want}")
    print(f"  INFO  rows queued on hosts, mean {round(mean(que), 1)}")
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
    tl = [x["tl_cover_launchers_waiting"] for x in a if x.get("tl_cover_launchers_waiting") is not None]
    tll = [x.get("tl_cover_longest_s") or 0 for x in a if x.get("tl_cover_launchers_waiting") is not None]
    if tl:
        print(f"full test-suite cover launchers waiting: mean {round(sum(tl) / len(tl), 1)}, max {max(tl)}; longest wait seen {round(max(tll) / 60)} min"
              f" (latest sample: {tl[-1]} waiting, longest {round(tll[-1] / 60)} min)")
    op = [x["ordered_picker"] for x in a if x.get("ordered_picker")]
    if op:
        o = op[-1]
        print(f"ordered picker's waiter list (latest): {o['waiters']} waiters by class {o['by_class']}; full test-suite rows {o['tl_waiting']}, "
              f"longest {round(o['tl_longest_s'] / 60)} min; longest wait of any {round(o['longest_s'] / 60)} min")
    hs = {}
    for e in events(c, "host.sample", since):
        hs.setdefault(e["subject"], []).append(e.get("load5") or 0)
    print("load5 by host: " + "; ".join(f"{h} mean {round(sum(v) / len(v), 1)}, max {round(max(v), 1)}" for h, v in sorted(hs.items())))
    mn = (T.now() - since) / 60
    print(f"rate: {round(picks / mn, 2)} picks a minute; {round(sum(holds.values()) / mn, 1)} hold answers a minute")


def slots(c, names, hours):
    """Compare rows on the named slots with rows on every other slot of the same host, by kind (the kept-worktree trial)."""
    since = T.now() - int(hours * 3600)
    names = set(names.split(","))
    hosts = {r["host"] for r in c.execute("SELECT DISTINCT host FROM rows WHERE slot IN (%s) AND ended_at>=?" % ",".join("?" * len(names)),
                                          (*names, since))}
    print(f"rows ended in the last {hours} h on host(s) {sorted(h for h in hosts if h) or 'none yet'}: slots {sorted(names)} against the other slots")
    print("kind\tgroup\trows\tmedian s\tp90 s\tred rows\trows on a commit already run on that slot")
    groups = {}
    seen = {}
    for r in c.execute("SELECT tag, host, slot, kind, sha8, secs, rc, steps, started_at FROM rows WHERE state='ended' AND ended_at>=? "
                       "AND secs IS NOT NULL ORDER BY started_at", (since,)):
        if hosts and r["host"] not in hosts:
            continue
        g = "trial" if r["slot"] in names else "other"
        red = (r["rc"] or 0) != 0 or any(st[0] != 0 for st in json.loads(r["steps"] or "[]"))
        again = (r["slot"], r["sha8"]) in seen
        seen[(r["slot"], r["sha8"])] = 1
        groups.setdefault((r["kind"], g), []).append((r["secs"], red, again))
    for (kind, g), v in sorted(groups.items()):
        secs = [x[0] for x in v]
        print(f"{kind}\t{g}\t{len(v)}\t{round(pct(secs, 0.5))}\t{round(pct(secs, 0.9))}\t{sum(1 for x in v if x[1])}\t{sum(1 for x in v if x[2])}")
    if not groups:
        print("no rows yet")


def batches(c, hours):
    """Batch unions against single unions: what one union row covered, how long it waited to start, how long it ran.

    A batch is a union row whose tail tree's PASS credits earlier members as "PASS-BATCH <tag> of <tail> (prefix i of N)".
    Per union row: changes covered, first asked (the chain's first launch attempt for that tree), started, verdict, run
    seconds. The comparison is with the single unions (one change each) of the same branch in the same window.
    """
    import re as _re
    since = T.now() - hours * 3600
    f = lambda x: time.strftime("%H:%M:%SZ", time.gmtime(x)) if x else "-"
    asked, branch = {}, {}
    for e in c.execute("select t, data from events where kind='union.launch' and t>=? order by t", (since - 6 * 3600,)):
        d = json.loads(e["data"]); tr = (d.get("tree") or "")[:12]
        if tr:
            asked.setdefault(tr, e["t"]); branch[tr] = d.get("branch")
    members = {}
    verdict = {}
    for e in c.execute("select t, subject, data from events where kind='union.status' and t>=? order by t", (since,)):
        d = json.loads(e["data"]); line = d.get("line") or ""
        m = _re.match(r"PASS-BATCH (\S+) of (\w+) \(prefix (\d+) of (\d+)\) for=#(\d+)", line)
        if m:
            mb = members.setdefault(m.group(1), {"tail": m.group(2), "n": 1, "prs": []})
            mb["n"] = max(mb["n"], int(m.group(4))); mb["tail"] = m.group(2); mb["prs"].append(int(m.group(5)))
            verdict.setdefault(m.group(1), e["t"])
        elif d.get("status") in ("PASS", "FAIL") and d.get("tag"):
            verdict.setdefault(d["tag"], e["t"]); branch.setdefault("tag:" + d["tag"], None)
            members.setdefault(d["tag"], {"tail": e["subject"][:12], "n": 1, "prs": [], "status": d["status"]})
    out = {"batch": [], "single": []}
    for tag, mb in members.items():
        r = c.execute("select host, started_at, ended_at, secs, rc from rows where tag=?", (tag,)).fetchone()
        if not r:
            continue
        a = asked.get(mb["tail"]); br = branch.get(mb["tail"]) or "?"
        rec = dict(tag=tag, branch=br, n=mb["n"], prs=mb["prs"], host=r["host"], asked=a, started=r["started_at"], verdict=verdict[tag],
                   secs=r["secs"], rc=r["rc"], wait=(r["started_at"] - a) if a and r["started_at"] else None,
                   total=(verdict[tag] - a) if a else None, status=mb.get("status", "PASS"))
        out["batch" if mb["n"] > 1 else "single"].append(rec)
    med = lambda v: (sorted(v)[len(v) // 2] if v else None)
    print(f"Union rows with a verdict in the last {hours:g} h (asked = the chain's first launch attempt for that tree)")
    for kind in ("batch", "single"):
        by = {}
        for x in out[kind]:
            by.setdefault(x["branch"], []).append(x)
        for br, xs in sorted(by.items()):
            ch = sum(x["n"] for x in xs); run = sum(x["secs"] or 0 for x in xs)
            print(f"\n{kind} unions on {br}: {len(xs)} rows covering {ch} changes ({ch / len(xs):.1f} a row); run seconds a change {run / max(1, ch):.0f};"
                  f" median wait to start {med([x['wait'] for x in xs if x['wait'] is not None])} s, median asked-to-verdict {med([x['total'] for x in xs if x['total'] is not None])} s;"
                  f" red {sum(1 for x in xs if x['status'] != 'PASS' or (x['rc'] or 0) != 0)}")
            if kind == "batch":
                for x in sorted(xs, key=lambda x: x["verdict"]):
                    print(f"  {x['tag']:30s} {x['host']:9s} of {x['n']}: asked {f(x['asked'])} started {f(x['started'])} verdict {f(x['verdict'])} ran {x['secs']} s; also credits {' '.join('#%d' % p for p in x['prs'])}")
    return 0


def main():
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "slots":
        return slots(T.db(readonly=True), sys.argv[2], float(sys.argv[3]) if len(sys.argv) > 3 else 6.0)
    hours = float(sys.argv[2]) if len(sys.argv) > 2 else 2.0
    c = T.db(readonly=True)
    if cmd == "reaper-list":
        return reaper_list(c, hours)
    if cmd == "gate":
        return gate(c, hours)
    if cmd == "batches":
        return batches(c, hours)
    if cmd == "admission":
        return admission(c, hours)
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main() or 0)
