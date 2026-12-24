#!/usr/bin/env python3
"""v3ctl.py: small read-only views over the v3 state store.

  v3ctl.py reaper-list [hours]   rows the reaper would end / has ended, with the evidence for each (for review)
  v3ctl.py gate [hours]          the one-host drain gate (plan WP6): would one build host have carried the last N hours?
  v3ctl.py admission [hours]     picks against HOLD answers and launchers waiting before dispatch
  v3ctl.py slots a,b [hours]     rows on the named slots against the other slots of the same host, by kind (a slot trial)
  v3ctl.py shadow [hours]        the scheduler's shadow run: calls compared, differences, and whether the switch-on condition is met
  v3ctl.py shadowcost [minutes]  what the shadow costs the fleet box: runs a minute, decide time, share of one core
  v3ctl.py place [hours] [targets...]  the load-aware host choice against what the picker did (default targets 80 85)
  v3ctl.py wholecrate [hours]    option B phase 1: the record of rr/wholecrate-due.py against the XO's two conditions for `on`
                                 (one due launch per commit; none on a head then refused for another reason), failed looks,
                                 and what the questions cost (default 24 h)
"""
import collections
import re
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


GATE_BACKLOG = 10            # an hour counts as "a host was offered work all hour" when the waiter list never fell under this
GATE_MIN_HOURS = 6           # host-hours with a backlog needed before one host's rate is called measured


def one_host_demand(starts, backlog, t0, t1):
    """Pure. Could one machine carry the work? (the observer, 8 Dec 2026: the two load lines measure the level the picker
    holds, which it fills to whenever anything waits, so they cannot pass with a backlog whatever the demand.)
    starts: [(t, host)] rows started; backlog: [(t, n)] the picker's waiter list as sampled; window t0..t1.
    -> dict: demand = arrivals an hour over the window (rows started, plus the growth of the waiter list: a row that
    arrived and still waits is demand too); capacity = what ONE host starts in an hour when it is offered work all hour:
    the median, over host-hours whose every backlog sample is at or over GATE_BACKLOG, of that host's starts in the hour
    (None with fewer than GATE_MIN_HOURS such host-hours: not measured); hours = how many host-hours that is."""
    hours = max(1e-9, (t1 - t0) / 3600.0)
    bl = sorted((t, n) for t, n in backlog if t0 <= t <= t1 and n is not None)
    grow = (bl[-1][1] - bl[0][1]) if len(bl) >= 2 else 0
    inwin = [(t, h) for t, h in starts if t0 <= t <= t1]
    demand = (len(inwin) + grow) / hours
    full = []
    h0 = t0 - t0 % 3600 + (3600 if t0 % 3600 else 0)
    while h0 + 3600 <= t1:
        samples = [n for t, n in bl if h0 <= t < h0 + 3600]
        if len(samples) >= 30 and min(samples) >= GATE_BACKLOG:
            per = {}
            for t, h in inwin:
                if h0 <= t < h0 + 3600:
                    per[h] = per.get(h, 0) + 1
            full += [per.get(h, 0) for h in T.HOSTS]
        h0 += 3600
    cap = pct(full, 0.5) if len(full) >= GATE_MIN_HOURS else None
    return {"demand": demand, "capacity": cap, "hours": len(full), "starts": len(inwin), "grow": grow,
            "backlog_first": bl[0][1] if bl else None, "backlog_last": bl[-1][1] if bl else None}


def adm_all(c, since):
    return list(events(c, "admission.sample", since))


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
    dm = one_host_demand([(r["started_at"], r["host"]) for r in c.execute("SELECT started_at, host FROM rows WHERE started_at>=? AND host IS NOT NULL", (since,))],
                         [(a_["t"], sum(((a_.get("ordered_picker") or {}).get("by_class") or {}).values()) if (a_.get("ordered_picker") or {}).get("by_class") else None) for a_ in adm_all(c, since)],
                         since, T.now())
    # until 15 Dec 2026 the two load lines are still printed, marked OLD and not counted (the observer, 8 Dec)
    old = [
        ("combined load5 of both hosts, mean", mean(load), f"<= {GATE_LOAD:.0f} (75% of one host's cores)", mean(load) <= GATE_LOAD),
        ("combined load5, 90th percentile", pct(load, 0.9), f"<= {HOLD} (one host's load hold)", pct(load, 0.9) <= HOLD),
    ]
    checks = [
        ("demand, rows arriving an hour", dm["demand"],
         ("<= one host's starts an hour when offered work all hour: not measured yet (%d of %d host-hours with a backlog)" % (dm["hours"], GATE_MIN_HOURS)
          if dm["capacity"] is None else
          "<= %.1f (one host's hourly starts at the level in force); median of %d host-hours with work on offer all hour; arrivals = %d started %+d waiting"
          % (dm["capacity"], dm["hours"], dm["starts"], dm["grow"])),
         dm["capacity"] is not None and dm["demand"] <= dm["capacity"]),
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
    print("  INFO  the one-host rate is measured at the level in force, while two hosts share one queue head and a host often stands open "
          "waiting for the head's launcher. One host alone would not be starved by the other, so its real rate is probably higher: the "
          "demand line can keep a machine running that could have stopped; it cannot stop one that was needed. The proof either way is "
          "a one-host hour (the observer, 8 Dec 2026)")
    for name, val, want, good in old:
        print(f"  OLD   {name}: {val if val is None else round(val, 1)}   was: want {want}; would {'pass' if good else 'fail'} (the level the picker holds, not the demand; printed until 15 Dec, not counted)")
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
        rl = (o.get("real") or {}).get("by_class") or {}
        if rl:
            print("  listed wait against the waiting process's REAL age, by class (median minutes; lost = process over 2 min older than listed): "
                  + "; ".join(f"class {k}: {v_['n']} waiting, listed {round((v_['listed_median_s'] or 0) / 60)}, real {round((v_['real_median_s'] or 0) / 60)}, "
                              f"real max {round((v_['real_max_s'] or 0) / 60)}, lost {v_['lost_place']}" for k, v_ in sorted(rl.items())))
        rs = [e for e in events(c, "picker.waiter_reset", since)]
        if rs:
            same = sum(1 for e in rs if e.get("same_process"))
            un = sorted(e.get("unseen_s") or 0 for e in rs)
            print(f"  enqueue-time resets recorded in the window: {len(rs)} ({same} with the same waiting process); "
                  f"seconds since the picker last saw the row before the reset: median {un[len(un) // 2]}, max {un[-1]}")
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


def shadow(c, hours):
    """The shadow run: calls decided by both the live bash picker and the v3 engine (decide-only), and where they differ.

    A difference is 'timing' when the two host readings in the line differ (the engine read the hosts a moment later);
    'RULE' when the readings are equal or missing: that kind blocks the switch-on (docs/SCHEDULER.md).
    """
    path = os.environ.get("SCHED_V3_SHADOW_LOG", os.path.join(T.STATE, "sched-shadow.jsonl"))
    since = T.now() - hours * 3600
    f = lambda x: time.strftime("%H:%M:%SZ", time.gmtime(x))
    rows = []
    try:
        for line in open(path, errors="replace"):
            try:
                r = json.loads(line)
            except ValueError:
                continue
            if (r.get("t") or 0) >= since:
                rows.append(r)
    except OSError:
        print(f"no shadow log at {path}")
        return 0
    if not rows:
        print(f"no shadow lines in the last {hours:g} h")
        return 0
    kind = lambda r: ("pick" if (r.get("bash") or {}).get("rc") == 0 else "hold" if (r.get("bash") or {}).get("rc") == 4 else "other")
    diff = [r for r in rows if not r.get("same", True)]
    def cls(r):
        lb, lv = (r.get("loads") or {}).get("bash") or {}, (r.get("loads") or {}).get("v3") or {}
        return "timing" if lb and lv and lb != lv else "RULE"
    by = {}
    for r in rows:
        by[kind(r)] = by.get(kind(r), 0) + 1
    hosts = sorted({(r.get("bash") or {}).get("out", "") for r in rows if (r.get("bash") or {}).get("rc") == 0})
    span = (rows[-1]["t"] - rows[0]["t"]) / 3600
    unions = sum(1 for r in rows if "l9union" in (r.get("hint") or ""))
    tl = sum(1 for r in rows if r.get("kind") == "tests-lane" or "check-tests-lane" in (r.get("hint") or ""))
    ms = sorted((r.get("v3") or {}).get("ms") or 0 for r in rows)
    print(f"Shadow, last {hours:g} h: {len(rows)} calls compared over {span:.1f} h ({f(rows[0]['t'])} to {f(rows[-1]['t'])}); bash answered {by}")
    print(f"  union calls {unions}; full-suite calls {tl}; slots the bash picker chose: {' '.join(hosts) or '-'}; engine time median {ms[len(ms) // 2]} ms, worst {ms[-1]} ms")
    done = explained()
    nx = sum(1 for r in diff if (r.get("t"), r.get("hint")) in done)
    diff_all, diff = diff, [r for r in diff if (r.get("t"), r.get("hint")) not in done]
    nt = sum(1 for r in diff if cls(r) == "timing")
    tie_keys = set(shadowdiff(quiet=True) or ()) if (len(diff) - nt) else set()
    ties = [r for r in diff if cls(r) != "timing" and (r.get("t"), r.get("hint")) in tie_keys]
    diff = [r for r in diff if r not in ties]
    print(f"  different: {len(diff_all)} ({nt} timing, {len(diff) - nt} RULE"
          + (f", {nx} explained with evidence: the bash picker cut its ledger before the shadow read it; `v3ctl.py shadowdiff`" if nx else "")
          + (f", {len(ties)} ENQ-TIE (inferred: two launches enqueued in the same second, the shadow rebuilt one enqueue time a second late; shown, not recorded)" if ties else "") + ")")
    for r in ties:
        print(f"    {f(r['t'])} ENQ-TIE hint '{(r.get('hint') or '')[:40]}' bash started it on '{(r.get('bash') or {}).get('out')}'; the engine in shadow: {str((r.get('v3') or {}).get('reason') or '')[:90]}")
    # the engine file may have been swapped during the shadow (the log lines do not name it): split at the install time
    try:
        pin = open(os.environ.get("SCHED_V3_PINNED", os.path.join(T.STATE, "sched", "PINNED"))).read().split()
        import calendar
        t_in = calendar.timegm(time.strptime(pin[-1], "%Y-%m-%dT%H:%M:%SZ"))
        new = [r for r in rows if (r.get("t") or 0) >= t_in]
        if new and len(new) < len(rows):
            dn = [r for r in new if not r.get("same", True)]
            print(f"  on the engine file installed {pin[-1]} ({pin[0][:12]}): {len(new)} calls over {(new[-1]['t'] - new[0]['t']) / 3600:.1f} h, "
                  f"{len(dn)} different ({sum(1 for r in dn if cls(r) == 'timing')} timing); picks {sum(1 for r in new if kind(r) == 'pick')}, "
                  f"union calls {sum(1 for r in new if 'l9union' in (r.get('hint') or ''))}; before it: {len(rows) - len(new)} calls")
    except (OSError, ValueError, IndexError):
        pass
    for r in diff[-12:]:
        b, v = r.get("bash") or {}, r.get("v3") or {}
        print(f"    {f(r['t'])} {cls(r):6s} hint '{(r.get('hint') or '')[:40]}' bash rc={b.get('rc')} out='{b.get('out')}' {str(b.get('reason') or '')[:70]} | v3 rc={v.get('rc')} out='{v.get('out')}' {str(v.get('reason') or '')[:70]}")
    start, pr, need = shadow_condition(rows, pair_installed(), T.now())
    dp = [r for r in pr if not r.get("same", True)]
    print(f"  the installed pair (engine and picker as they are now), compared from {time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(start))}: "
          f"{len(pr)} calls over {(T.now() - start) / 3600:.2f} h, {len(dp)} different; "
          f"differences in this view from BEFORE that second: {len([r for r in diff_all if (r.get('t') or 0) < start])} (another engine or picker file: shown above, not judged)")
    print("SWITCH-ON CONDITION (shadow part): " + ("MET" if not need else "NOT MET: " + "; ".join(need)))
    return 0


def pair_installed():
    """Epoch at which the pair now live was complete: the later of the pinned engine's install time (the PINNED file)
    and the live picker file's change time (a rename into place sets it). None when either cannot be read."""
    try:
        import calendar
        pin = open(os.environ.get("SCHED_V3_PINNED", os.path.join(T.STATE, "sched", "PINNED"))).read().split()
        t_engine = calendar.timegm(time.strptime(pin[-1], "%Y-%m-%dT%H:%M:%SZ"))
        t_picker = os.stat(os.environ.get("SCHED_V3_PICKER", os.path.join(T.RR, "slotpick.sh"))).st_ctime
        return max(t_engine, int(t_picker))
    except (OSError, ValueError, IndexError):
        return None


def shadow_condition(rows, t_pair, now):
    """Pure. The shadow part of the switch-on condition, judged ON THE INSTALLED PAIR only (7 Dec 2026).
    Before, it judged a fixed window (6 h from install-engine.sh) whatever had been installed inside it: differences
    made by an earlier engine or picker counted against the new pair, the "2 h" test compared a window's own span with
    its length, and nothing asked for two hours on the files actually installed. Found 36 minutes before the first
    switch-on it would have judged.
    The pair's count starts at the first compared call, at or after t_pair, in which the picker handed its waiter list
    to the engine (a call that began on the previous picker file has none); with no such call, at t_pair.
    Needed: two hours since that second and a compared call in the last 5 minutes; 300 compared calls; NO difference of
    any class (the observer's bar, 7 Dec: none is explained away after the fact); a pick, a union call and a refusal at
    TL-CAP compared; a hold at the load hold compared (the one item the XO's standing ruling lets install-engine.sh
    waive, and only when it is the single missing item, so it is listed LAST and worded exactly as before).
    -> (start epoch, the pair's rows, [what is missing])."""
    if t_pair is None:
        return now, [], ["the installed pair's install time could not be read (PINNED or the live picker file)"]
    pr = [r for r in rows if (r.get("t") or 0) >= t_pair]
    handed = next((r["t"] for r in pr if r.get("enq_handed")), None)
    start = handed if handed is not None else t_pair
    pr = [r for r in pr if r["t"] >= start]
    need = []
    if now - start < 7200:
        need.append(f"2 h of shadow on the installed pair (have {(now - start) / 3600:.2f} h, since {time.strftime('%H:%M:%SZ', time.gmtime(start))})")
    if not pr or now - pr[-1]["t"] > 300:
        need.append("a compared call in the last 5 minutes (the shadow has stopped comparing)")
    if len(pr) < 300:
        need.append(f"300 compared calls on the installed pair (have {len(pr)})")
    nd = sum(1 for r in pr if not r.get("same", True))
    if nd:
        need.append(f"{nd} difference(s) on the installed pair (a difference of any class blocks)")
    if not any((r.get("bash") or {}).get("rc") == 0 for r in pr):
        need.append("at least one pick compared")
    if not any("l9union" in (r.get("hint") or "") for r in pr):
        need.append("a union call compared")
    # a hold of one kind counts when BOTH sides name it on one call: the bash reason in a log line is the newest hold
    # line in the ledger's tail, which can be another call's (hold lines do not name their caller)
    both = lambda word: any(word in str((r.get("bash") or {}).get("reason") or "") and word in str((r.get("v3") or {}).get("reason") or "") for r in pr)
    if not both("TL-CAP"):
        need.append("a refusal at TL-CAP compared")
    if not both("LOAD-HOLD"):
        need.append("a hold at the load hold compared")
    return start, pr, need


SLOT_HOSTS = {"worker_a": "h i j k p q r s x y z a b c d e f g 1b 1c 1d 1e".split(),
              "worker_b": "l m n o t u v w 2 3 4 5 6 7 8 9 0 1 2b 2c 2d 2e 2f 2g 2h 2i 2j 2k 2l 2m 2n 2o 2p 2q 2r 2s 2t 2u 2v 2w 2x 2y 2z 4a 4b 4c 4d 4e 4f 4g 4h 4i 4j 4k 4l 4m 4n 4o 4p 4q 4r 4s 4t 4u".split()}     # rr/slotpick.sh host_of()
EXPLAINED = os.environ.get("SCHED_V3_SHADOW_EXPLAINED", os.path.join(T.STATE, "sched-shadow-explained.jsonl"))


def _slot_host(x):
    for h, slots in SLOT_HOSTS.items():
        if x in slots:
            return h
    return None


def explained():
    """-> {(t, hint): record} of shadow differences that have been explained with evidence (shadowdiff --record)."""
    out = {}
    try:
        for line in open(EXPLAINED, errors="replace"):
            try:
                r = json.loads(line)
                out[(r["t"], r["hint"])] = r
            except (ValueError, KeyError):
                continue
    except OSError:
        pass
    return out


def shadowdiff(record=False, quiet=False):
    """Every differing PICK in the shadow log, read against the kept copies of the bash picker's ledger
    (~/train-v3/ledger-arch/led-HHMMSS.gz, one every 20 s).

    Why a pick can differ with no rule difference: the bash picker counts each start for 300 s from its ledger, and
    after writing a pick it cuts the ledger to its last 600 lines (rr/slotpick.sh line 380). The shadow engine runs after
    that cut. When the ledger spans less than 300 s, a start the bash decision counted is gone from what the engine
    reads (reproduced in train/sched/tests/shadow-trim.sh).

    A difference is classed LEDGER-CUT only on the bash picker's own words: its ledger line for that call says it held
    a host for charged starts ("PACE: <host>(load5 .. + N pick(s) charged .. over hold ..)"), the engine's slot is on
    that host, and the ledger after the cut did not reach back 300 s. Anything else stays RULE. --record writes the
    LEDGER-CUT ones to the explained file, which the shadow view then leaves out of its RULE count."""
    import glob
    say = (lambda *a, **k: None) if quiet else print
    import gzip
    path = os.environ.get("SCHED_V3_SHADOW_LOG", os.path.join(T.STATE, "sched-shadow.jsonl"))
    arch = sorted(glob.glob(os.path.join(os.environ.get("SCHED_V3_LEDGER_ARCH", os.path.join(T.STATE, "ledger-arch")), "led-*.gz")))
    f = lambda x: time.strftime("%H:%M:%SZ", time.gmtime(x))
    diffs = []
    for line in open(path, errors="replace"):
        try:
            r = json.loads(line)
        except ValueError:
            continue
        if not r.get("same", True):
            diffs.append(r)
    done = explained()
    say(f"{len(diffs)} differing call(s) in the shadow log; {len(arch)} kept ledger copies; {len(done)} already recorded as explained")
    ts_of = lambda ln: (re.search(r"\b(1[0-9]{9})\b", ln) or [None, None])[1]
    ties = []
    for r in diffs:
        b, v = r.get("bash") or {}, r.get("v3") or {}
        head = f"{f(r['t'])} '{(r.get('hint') or '')[:40]}' bash rc={b.get('rc')} out='{b.get('out')}' | engine rc={v.get('rc')} out='{v.get('out')}'"
        if b.get("rc") == 0 and v.get("rc") == 4 and str(v.get("reason") or "").startswith("WAIT: head is ") and not r.get("enq_handed"):
            # The bash picker started this caller as the head; the engine, in shadow, says another waiter is the head. In shadow
            # the caller's own enqueue time is REBUILT (the picker dropped its line when it picked): the picker's `now` minus the
            # head's wait it computed a moment earlier (its upsert time; rr/slotpick.sh lines 237 and 246). When those two clock
            # reads straddle a second, the rebuilt time is one second late, and the caller loses a tie with a waiter enqueued in
            # the SAME second (the picker breaks that tie by id). Classed ENQ-TIE only on the picker's own WAIT lines in the kept
            # ledger copies: before the pick they name THIS caller as head, after it they name the engine's head, and both were
            # enqueued in the same second, same class. INFERRED (the two clock reads are not logged). The observer's ruling,
            # 7 Dec: its own class, always shown, NEVER recorded away; and once the picker hands the shadow the caller's real
            # enqueue time (a line with "enq_handed": true), a difference of this shape is a RULE difference.
            m = re.match(r"WAIT: head is (.*?)\|[0-9]+ \(class (\d), waiting (\d+)s\); you are (.*?)\|[0-9]+ \(class (\d)\)", str(v.get("reason")))
            verdict = "RULE: the engine names another head and the kept ledger copies do not show a same-second tie"
            if m:
                eh, ec, me, mc = m.group(1), m.group(2), m.group(4), m.group(5)
                enq = {eh: set(), me: set()}
                hhmm = time.strftime("%H%M%S", time.gmtime(r["t"] - 150)), time.strftime("%H%M%S", time.gmtime(r["t"] + 90))
                for a in arch:
                    nm = os.path.basename(a)[4:10]
                    if not (hhmm[0] <= nm <= hhmm[1]):
                        continue
                    try:
                        txt = gzip.open(a, "rt", errors="replace").read()
                    except OSError:
                        continue
                    for mm in re.finditer(r"^# (\d{10}) WAIT: head is (.*?)\|[0-9]+ \(class (\d), waiting (\d+)s\)", txt, re.M):
                        if mm.group(2) in enq:
                            t_ = int(mm.group(1))
                            if (mm.group(2) == me and t_ <= r["t"]) or (mm.group(2) == eh and t_ >= r["t"] - 1):
                                enq[mm.group(2)].add(t_ - int(mm.group(4)))
                if enq[me] and enq[eh] and ec == mc and min(enq[me]) == min(enq[eh]):
                    verdict = (f"ENQ-TIE: the picker's own lines name '{me[:30]}' as head before the pick and '{eh[:30]}' after it, both class {ec}, "
                               f"both enqueued in the second {f(min(enq[me]))} (the logged waits put each at {sorted(enq[me])} and {sorted(enq[eh])}: "
                               f"the one-second jitter is the picker's two clock reads). The shadow rebuilt this caller's enqueue time one second late (INFERRED: the two clock reads are not logged). Shown, never recorded away.")
            if verdict.startswith("ENQ-TIE"):
                ties.append((r["t"], r.get("hint")))
            say(f"{head}\n    {verdict}")
            continue
        if b.get("rc") != 0 or v.get("rc") != 0 or not b.get("out") or not v.get("out"):
            say(f"{head}\n    RULE: not a pick on both sides; this check has nothing to say about it")
            continue
        found = None
        for a in arch:                                           # the first kept copy that holds this call's pick line
            try:
                lines = gzip.open(a, "rt", errors="replace").read().split("\n")
            except OSError:
                continue
            for dt in (0, 1, 2, 3):
                want = f"{b['out']} {r['t'] - dt}"
                if want in lines:
                    found = (a, lines, len(lines) - 1 - lines[::-1].index(want))
                    break
            if found:
                break
        if not found:
            say(f"{head}\n    RULE (unread): no kept ledger copy holds this call's pick line (copies begin {os.path.basename(arch[0])[4:10] if arch else 'never'})")
            continue
        a, lines, i = found
        pick_t = int(lines[i].split()[1])
        pace = None
        for j in range(i - 1, max(-1, i - 9), -1):               # this call's own lines sit just above its pick line, written under the lock
            ln = lines[j]
            if re.match(r"^[a-z0-9]{1,2} [0-9]{10}$", ln) or " WAIT: " in ln or " HOLD: PACE" in ln:
                break                                            # another caller's section
            m = re.match(r"^# [0-9]{10} PACE:(.*)$", ln)
            if m:
                pace = m.group(1)
                break
        held = {}
        for h, why in re.findall(r"(interim[0-9])\(([^()]*(?:\([^()]*\)[^()]*)*)\)", pace or ""):
            held[h] = why
        vh, bh = _slot_host(v["out"]), _slot_host(b["out"])
        first = next((int(t) for t in (ts_of(ln) for ln in lines) if t), None)
        span = (pick_t - first) if first else None
        charged = vh in held and ("charged" in held[vh] or "pick(s) x" in held[vh]) and "over hold" in held[vh]
        cut = span is not None and span < 300 and len(lines) >= 600
        say(head)
        say(f"    bash's own line for this call: PACE:{pace or ' (none: bash held no host)'}")
        say(f"    kept copy {os.path.basename(a)}: {len([x for x in lines if x])} lines, reaching back {span} s before the pick (the charge window is 300 s)")
        if charged and cut:
            say(f"    LEDGER-CUT: bash held {vh} for charged starts and chose {bh}; the engine, reading the ledger after the cut, chose {vh}. Not a rule difference.")
            if record and (r["t"], r.get("hint")) not in done:
                with open(EXPLAINED, "a") as fh:
                    fh.write(json.dumps({"t": r["t"], "hint": r.get("hint"), "class": "ledger-cut", "bash": b.get("out"), "engine": v.get("out"),
                                         "bash_pace_line": (pace or "")[:300], "ledger_copy": os.path.basename(a), "ledger_span_s": span,
                                         "recorded": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "by": "v3ctl shadowdiff (bash's own PACE line)"}) + "\n")
                say("    recorded as explained")
        else:
            say(f"    RULE: bash's line does not show it holding {vh} for charged starts with a ledger cut short ({'held ' + vh if vh in held else 'not held'}; span {span})")
    return ties if quiet else 0


def shadow_record_inferred(t, evidence, accepted):
    """Record ONE differing shadow line as explained by inference: no kept ledger copy shows the bash picker's own line for
    it, and the people named in `accepted` took other evidence. It must be a differing pick in the log; the class says
    'inferred' wherever it is shown."""
    path = os.environ.get("SCHED_V3_SHADOW_LOG", os.path.join(T.STATE, "sched-shadow.jsonl"))
    hit = None
    for line in open(path, errors="replace"):
        try:
            r = json.loads(line)
        except ValueError:
            continue
        if r.get("t") == t and not r.get("same", True):
            hit = r
    if not hit:
        print(f"REFUSE: no differing line with t={t} in the shadow log")
        return 1
    if (hit["t"], hit.get("hint")) in explained():
        print("already recorded")
        return 0
    if len(evidence) < 40 or len(accepted) < 10:
        print("REFUSE: say what the evidence is and who accepted it")
        return 1
    with open(EXPLAINED, "a") as fh:
        fh.write(json.dumps({"t": hit["t"], "hint": hit.get("hint"), "class": "ledger-cut (inferred: no ledger copy)", "bash": (hit.get("bash") or {}).get("out"),
                             "engine": (hit.get("v3") or {}).get("out"), "evidence": evidence[:600], "accepted": accepted[:200],
                             "recorded": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "by": "v3ctl shadowdiff --record-inferred"}) + "\n")
    print(f"recorded {time.strftime('%H:%M:%SZ', time.gmtime(hit['t']))} '{hit.get('hint')}' as explained by inference")
    return 0


def head_view(hours=1.0):
    """The asking-head rule against what the picker really did, from the log lines that carry the rule's view (shadow log
    while the bash picker decides, decision log once the engine does; rr/SCHED-V3-HEAD present, either mode).
    A call reaches the head test only after the pause, the load hold, its own cap check and the pace, so "would have gone
    on" means pacing room existed; whether a slot would then have scored is not known (slots_left says how many of the
    caller's slots were still candidates). One-step: each call is judged against what really happened before it; a launch
    that polled many times is counted once under 'launches'."""
    since = T.now() - hours * 3600
    f = lambda x: time.strftime("%H:%M:%SZ", time.gmtime(x))
    rows = []
    for name, shadow in (("sched-shadow.jsonl", True), ("sched-decisions.jsonl", False)):
        try:
            for line in open(os.path.join(T.STATE, name), errors="replace"):
                try:
                    r = json.loads(line)
                except ValueError:
                    continue
                if (r.get("t") or 0) >= since:
                    r["_shadow"] = shadow
                    rows.append(r)
        except OSError:
            continue
    rows.sort(key=lambda r: r.get("t") or 0)
    hv = [r for r in rows if r.get("head")]
    if not hv:
        print(f"no line in the last {hours:g} h carries the head rule's view (rr/SCHED-V3-HEAD absent, or the pinned engine does not know the rule)")
    else:
        go = [r for r in hv if r["head"].get("would_go_on")]
        why = {}
        for r in go:
            for _w, reason in r["head"].get("passed") or []:
                k = "not asking" if reason.startswith("not asking") else "a full test-suite row at the cap" if "cap" in reason else reason[:40]
                why[k] = why.get(k, 0) + 1
        launches = {(r.get("hint") or "")[:80] for r in go}
        mins = (hv[-1]["t"] - hv[0]["t"]) / 60 or 1
        slots0 = sum(1 for r in go if not r["head"].get("slots_left"))
        print(f"asking-head rule, {len(hv)} calls that reached the head test, {f(hv[0]['t'])} to {f(hv[-1]['t'])} ({mins:.0f} min); file mode: {hv[-1]['head'].get('mode')}, asking {hv[-1]['head'].get('asking')} s")
        print(f"  the rule would have let through: {len(go)} calls from {len(launches)} launches ({len(launches) / mins:.2f} launches a minute); "
              f"of those calls {slots0} had no candidate slot left")
        print(f"  waiters passed over in those calls, by reason: {why or 'none'}")
        minutes = {r['t'] // 60 for r in go}
        print(f"  minutes in which at least one waiting launch would have gone on: {len(minutes)} of {mins:.0f}")
    # refused heads with waiters behind them, by the reason they were refused for (every line carries waiters_ahead/behind)
    rh = {}
    seen = 0
    for r in rows:
        ah, bh = r.get("waiters_ahead"), r.get("waiters_behind")
        if ah is None or bh is None:
            continue
        seen += 1
        rc = (r.get("v3") or {}).get("rc") if r.get("_shadow") else r.get("rc")
        reason = ((r.get("v3") or {}).get("reason") if r.get("_shadow") else r.get("reason")) or ""
        if ah == 0 and rc == 4 and bh > 0:
            k = "TL-CAP" if "TL-CAP" in reason else "PACE" if "PACE" in reason else "LOAD-HOLD" if "LOAD-HOLD" in reason else reason[:30] or "other"
            g = rh.setdefault(k, [0, 0])
            g[0] += 1
            g[1] += bh
    if seen:
        print(f"refused heads with waiters behind them ({seen} lines carry the counts): " + ("; ".join(
            f"{k}: {n} calls, {tot / n:.0f} waiters behind on average" for k, (n, tot) in sorted(rh.items(), key=lambda x: -x[1][0])) or "none"))
    else:
        print("no line carries waiters_ahead and waiters_behind yet (they come with the engine that knows the head rule)")
    return 0


def step(c, label, shas):
    """Every run of one step (e.g. T:test-build-train) in the store: its own exit code (not the wrapper's), the row's
    seconds when the row has only that step, and, for each given merge commit, whether the row's commit contains it
    (git merge-base --is-ancestor in the product clone). For a before-and-after of a fix that lands through main."""
    import subprocess
    G = os.environ.get("TRAIN_PRODUCT_CLONE", os.path.expanduser("~/src/sample_project6"))
    def has(merge, sha):
        r = subprocess.run(["git", "-C", G, "merge-base", "--is-ancestor", merge, sha], capture_output=True)
        return {0: True, 1: False}.get(r.returncode)
    f = lambda x: time.strftime("%d %H:%MZ", time.gmtime(x)) if x else "-"
    groups = {}
    for r in c.execute("SELECT tag, host, sha, sha8, state, started_at, ended_at, secs, steps FROM rows WHERE steps LIKE ? ORDER BY started_at", (f"%{label}%",)):
        st = json.loads(r["steps"] or "[]")
        mine = [x[0] for x in st if x[1] == label]
        if not mine:
            continue
        src = r["sha"] or r["sha8"]
        marks = tuple(has(m, src) for m in shas)
        key = "".join("Y" if m else "n" if m is False else "?" for m in marks) or "-"
        g = groups.setdefault(key, {"n": 0, "rc": {}, "solo": []})
        g["n"] += 1; g["rc"][mine[-1]] = g["rc"].get(mine[-1], 0) + 1
        if len(st) == 1 and r["secs"]:
            g["solo"].append(r["secs"])
        print(f"{f(r['started_at'])} {r['tag']:36s} {r['host'] or '-':9s} {str(src)[:8]} step rc {mine[-1]} steps {len(st)} secs {r['secs']} contains {key}")
    print(f"\n{label}: by which of the given commits ({' '.join(x[:8] for x in shas) or 'none given'}) the row's commit contains (Y yes, n no, ? commit not in the clone)")
    for key, g in sorted(groups.items()):
        solo = sorted(g["solo"])
        print(f"  {key}: {g['n']} runs; step rc counts {dict(sorted(g['rc'].items()))}; single-step rows {len(solo)}"
              + (f", seconds min {solo[0]} median {solo[len(solo) // 2]} max {solo[-1]}" if solo else ""))
    return 0


def place_counts(pick, calls, tg):
    """One target's counts for place_view, pure. calls: (t, hint, real, pl, waiters_ahead), oldest first; real is a
    host name or "HOLD". A hold counts for the rule only when it was answered to the HEAD of the queue (waiters_ahead
    0): the picker gives the same pacing hold to rows behind the head, and the rule would not start those (8 Dec: this
    line once read 11,503 "starts where the picker held" and 228 of them were head rows). Counted as launches, since a
    row polls many times; the polls are given beside them."""
    c = {"same": 0, "other": 0, "lost": 0, "bothhold": 0, "gained": set(), "gained_polls": 0, "behind": 0, "unknown": 0,
         "would_start": set(), "peak": {"worker_a": 0.0, "worker_b": 0.0}}
    for t, hint, real, pl, ahead in calls:
        plc = {"margin": pl.get("margin", 5.0), "mingap": pl.get("mingap", 15), "target": tg}
        ph = {}
        for h, v in pl["hosts"].items():
            room = v["pl"] + pl.get("my", 10.0) <= tg and not v.get("over_hold")
            ph[h] = {"pl": v["pl"], "cand": room and not v.get("recent"), "spacing_only": bool(room and v.get("recent"))}
        w = pick.place_would(plc, ph)
        head = real != "HOLD" or ahead == 0
        if real == "HOLD" and w != "HOLD" and not head:
            c["unknown" if ahead is None else "behind"] += 1
            continue
        if w != "HOLD":
            c["would_start"].add(hint)
            for h in ([w] if w != "either" else list(ph)):
                c["peak"][h] = max(c["peak"].get(h, 0.0), ph[h]["pl"] + pl.get("my", 10.0))
        if real == "HOLD":
            if w != "HOLD":
                c["gained"].add(hint)
                c["gained_polls"] += 1
            else:
                c["bothhold"] += 1
        elif w == "HOLD":
            c["lost"] += 1
        elif w in (real, "either"):
            c["same"] += 1
        else:
            c["other"] += 1
    return c


def place_view(hours=1.0, targets=(80.0, 85.0)):
    """The placement rule against what the picker really did, from the log lines that carry the rule's view (shadow log
    while the bash picker decides, decision log once the engine does; rr/SCHED-V3-PLACE present in either mode).
    Only calls that could have started a row count: a pick, or a hold answered to the head of the queue (a WAIT answer
    means another launch is ahead; a pacing HOLD is answered to rows behind the head too, so place_counts asks the
    line's waiters_ahead). Each target is judged from the line's own figures, with the engine's own function.
    One-step: each call is judged against what really happened before it."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("pick", os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "sched", "pick.py"))
    pick = importlib.util.module_from_spec(spec)
    sys.dont_write_bytecode = True
    spec.loader.exec_module(pick)
    since = T.now() - hours * 3600
    calls = []
    for name, shadow in (("sched-shadow.jsonl", True), ("sched-decisions.jsonl", False)):
        path = os.environ.get("SCHED_V3_SHADOW_LOG" if shadow else "SCHED_V3_DECISION_LOG", os.path.join(T.STATE, name))
        try:
            fh = open(path, errors="replace")
        except OSError:
            continue
        for line in fh:
            try:
                r = json.loads(line)
            except ValueError:
                continue
            pl = r.get("place")
            if (r.get("t") or 0) < since or not pl or not pl.get("hosts"):
                continue
            if shadow:
                b = r.get("bash") or {}
                rc, out, reason = b.get("rc"), b.get("out") or "", b.get("reason") or ""
            else:
                rc, out, reason = r.get("rc"), r.get("out") or "", r.get("reason") or ""
            if rc == 0 and out and out not in ("HOLD", "HOLD-FASTPOLL", "PAUSED"):
                real = "worker_a" if out in pick.I1 else ("worker_b" if out in pick.I2 else "?")
            elif rc == 4 and reason.startswith("HOLD"):
                real = "HOLD"
            else:
                continue                      # WAIT (not the head), PAUSED, no slot: not a call that could start a row
            calls.append((r["t"], r.get("hint", ""), real, pl, r.get("waiters_ahead")))
    if not calls:
        print(f"no log line in the last {hours:g} h carries the placement rule's view (is rr/SCHED-V3-PLACE present?)")
        return 0
    calls.sort(key=lambda c: c[0])
    span = max(60.0, calls[-1][0] - calls[0][0])
    mode = calls[-1][3].get("mode")
    f = lambda x: time.strftime("%H:%M:%SZ", time.gmtime(x))
    print(f"placement rule, {len(calls)} calls that could have started a row, {f(calls[0][0])} to {f(calls[-1][0])} ({span / 60:.0f} min); file mode now: {mode}")
    started = {c[1] for c in calls if c[2] != "HOLD"}
    print(f"what happened: {sum(1 for c in calls if c[2] != 'HOLD')} picks ({len(started)} launches, {60 * len(started) / span:.2f} a minute), "
          f"{sum(1 for c in calls if c[2] == 'HOLD')} holds; picks by host: "
          + ", ".join(f"{h} {sum(1 for c in calls if c[2] == h)}" for h in ("worker_a", "worker_b")))
    for tg in targets:
        c = place_counts(pick, calls, tg)
        print(f"target {tg:g}: same host {c['same']}; the other host {c['other']}; rule holds where the picker started {c['lost']}; "
              f"rule starts where the picker held the HEAD row: {len(c['gained'])} launches ({c['gained_polls']} polls); both hold {c['bothhold']}. "
              f"Not counted: {c['behind']} polls by rows BEHIND the head (the picker answers them the same pacing hold; the rule would not start them)"
              + (f" and {c['unknown']} polls whose place in the queue the line does not carry" if c['unknown'] else "")
              + f". Launches the rule would have started: {len(c['would_start'])} ({60 * len(c['would_start']) / span:.2f} a minute, against {60 * len(started) / span:.2f}). "
              f"Highest projected load it would have admitted to: worker_a {c['peak']['worker_a']:.1f}, worker_b {c['peak']['worker_b']:.1f}")
    print("One-step comparison: each call is judged against what really happened before it; a launch counts once however often it polled.")
    return 0


def shadow_cost(minutes=10.0):
    """What the shadow costs the fleet box: decide-only engine runs a minute, their decide time, and the share of one
    core they use (decide time plus a measured interpreter start for each run). Read-only."""
    import subprocess
    path = os.environ.get("SCHED_V3_SHADOW_LOG", os.path.join(T.STATE, "sched-shadow.jsonl"))
    since = T.now() - minutes * 60
    ms = []
    try:
        for line in open(path, errors="replace"):
            try:
                r = json.loads(line)
            except ValueError:
                continue
            if (r.get("t") or 0) >= since:
                ms.append(((r.get("v3") or {}).get("ms")) or 0)
    except OSError:
        print(f"no shadow log at {path}")
        return 0
    t0 = time.monotonic()
    for _ in range(10):
        subprocess.run([sys.executable, "-I", "-S", "-c", "pass"], check=False)
    start_ms = (time.monotonic() - t0) * 100          # mean of 10 starts, in ms
    n = len(ms)
    if not n:
        print(f"no shadow lines in the last {minutes:g} min")
        return 0
    ms.sort()
    total = sum(ms) + n * start_ms
    print(f"last {minutes:g} min: {n} decide-only runs ({n / minutes:.1f} a minute); decide time median {ms[n // 2]} ms, "
          f"95th percentile {ms[min(n - 1, int(n * 0.95))]} ms, max {ms[-1]} ms; interpreter start measured now {start_ms:.0f} ms a run")
    print(f"SHADOW-COST {100 * total / (minutes * 60000):.2f}% of one core (decide time + interpreter start, over the window); "
          f"load average now {os.getloadavg()[0]:.1f}")
    return 0


def wholecrate_read(record_lines, call_lines, since, now, signed=None, moved=None, bases=None):
    """Pure. The whole-crate record (rr/wholecrate-due.py) read against the XO's two conditions for `on` (TEST-SCOPE-B,
    ruling 3) and the load question. record_lines / call_lines: parsed JSON lines; signed: {(pr, head): epoch the signer
    first said SIGN at that head}; moved: {(pr, old head): epoch the head was replaced}. -> a dict of plain figures."""
    signed, moved = signed or {}, moved or {}
    rec = [l for l in record_lines if isinstance(l, dict) and (l.get("t") or 0) >= since]
    calls = [l for l in call_lines if isinstance(l, dict) and (l.get("t") or 0) >= since]
    out = {"hours": (now - since) / 3600.0}
    asked = [c for c in calls if c.get("asked") and not c.get("reused")]
    ms = sorted(c.get("ms") or 0 for c in asked)
    out["calls"] = {"total": len(calls), "asked": len(asked), "reused": sum(1 for c in calls if c.get("reused")),
                    "no_call": sum(1 for c in calls if not c.get("asked") and not c.get("reused")),
                    "by_answer": dict(collections.Counter(c.get("a") for c in calls)),
                    "asked_ms_median": ms[len(ms) // 2] if ms else None, "asked_ms_p90": ms[min(len(ms) - 1, int(len(ms) * 0.9))] if ms else None,
                    "commits": len({(c.get("pr"), c.get("h8")) for c in calls})}
    last_hour = [c for c in calls if (c.get("t") or 0) >= now - 3600]
    out["last_hour"] = {"total": len(last_hour), "asked": sum(1 for c in last_hour if c.get("asked") and not c.get("reused")),
                        "commits": len({(c.get("pr"), c.get("h8")) for c in last_hour})}
    # condition 1: at most one due launch per commit (a retargeted base is a second key and is shown apart)
    would = collections.defaultdict(list)          # (pr, head) -> [(t, key)]
    for l in rec:
        if l.get("would_launch"):
            would[(str(l.get("pr")), l.get("head"))].append((l["t"], l.get("key")))
    multi = {k: v for k, v in would.items() if len(v) > 1}
    out["due"] = {"commits": len(would), "launches": sum(len(v) for v in would.values()),
                  "more_than_one": [{"pr": k[0], "head": k[1], "keys": [x[1] for x in v],
                                     "retargeted": len({(x[1] or "").split(":", 1)[-1] for x in v}) == len(v)} for k, v in sorted(multi.items())]}
    # condition 2: no due launch on a head the signer then refused for another reason
    after, outcome = [], collections.Counter()
    for (pr, head), v in sorted(would.items()):
        t0 = min(x[0] for x in v)
        later = [l for l in rec if str(l.get("pr")) == pr and l.get("head") == head and l["t"] > t0 and l.get("due") is False
                 and ((l.get("other") or 0) > 0 or (l.get("red") or 0) > 0 or (l.get("why") or "").startswith("DISAGREE"))]
        s, m = signed.get((pr, head)), moved.get((pr, head))
        if later:
            outcome["refused for another reason after it was due"] += 1
            after.append({"pr": pr, "head": head, "due_at": t0, "then": (later[0].get("why") or "")[:160], "at": later[0]["t"]})
        elif s and s >= t0:
            outcome["signed at that head"] += 1
        elif m and m >= t0:
            outcome["head replaced before it was signed (the run would have been wasted)"] += 1
        else:
            outcome["still waiting (not signed, not replaced)"] += 1
    out["after_due"] = {"outcome": dict(outcome), "refused_after": after}
    # failed looks, by commit
    fails = collections.defaultdict(int)
    for l in rec:
        if l.get("due") is None and l.get("fail_n"):
            fails[(str(l.get("pr")), l.get("head"))] = max(fails[(str(l.get("pr")), l.get("head"))], l["fail_n"])
    out["failed_looks"] = {"commits": len(fails), "three_or_more": sorted(({"pr": k[0], "head": k[1], "n": n} for k, n in fails.items() if n >= 3),
                                                                       key=lambda x: -x["n"])[:20]}
    # by base branch (the key is "<head40>:<base branch>"): main-based commits and chat-branch commits are counted apart,
    # so a saving on one is not read as a saving on both (observer, 7 Dec: main-based commits failed every confirm)
    # an answer given from the signer's list with no call has no key (the list carries keys only for listed commits):
    # its base then comes from the change's own record (bases: {pr: base branch}), found missing in the first hour, 7 Dec
    bases = bases or {}
    base_of = lambda l: ((l.get("key") or "").split(":", 1)[1] if ":" in (l.get("key") or "") else bases.get(str(l.get("pr")), "(base not known)"))
    by_base = collections.defaultdict(lambda: {"due_commits": set(), "failed_look_commits": set(), "answered_commits": set()})
    for l in rec:
        if l.get("event"):
            continue
        b, k = by_base[base_of(l)], (str(l.get("pr")), l.get("head"))
        b["answered_commits"].add(k)
        if l.get("would_launch"):
            b["due_commits"].add(k)
        if l.get("due") is None:
            b["failed_look_commits"].add(k)
    out["by_base"] = {b: {k: len(v) for k, v in d.items()} for b, d in sorted(by_base.items())}
    ev = collections.Counter(l.get("event") for l in rec if l.get("event"))
    out["launches"] = {"after_due": sum(1 for l in rec if l.get("event") == "launched" and l.get("after_due")),
                       "hand_or_fallback": sum(1 for l in rec if l.get("event") == "launched" and not l.get("after_due")),
                       "today_early": ev.get("launched-today", 0), "voided": ev.get("void", 0)}
    # the two definitions: how long "early" came before "due", and how many early launches would have been wasted
    first_early, lead = {}, []
    for l in rec:
        k = (str(l.get("pr")), l.get("head"))
        if l.get("early") is True and k not in first_early:
            first_early[k] = l["t"]
    for k, v in would.items():
        if k in first_early:
            lead.append(max(0, min(x[0] for x in v) - first_early[k]))
    lead.sort()
    out["early"] = {"commits_early": len(first_early), "became_due": len(lead), "lead_s_median": lead[len(lead) // 2] if lead else None,
                    "early_never_due": sum(1 for k in first_early if k not in would),
                    "early_then_replaced": sum(1 for k in first_early if k not in would and moved.get(k))}
    return out


def wholecrate_view(c, hours):
    """The record of rr/wholecrate-due.py against the XO's conditions for `on`, and what the questions cost. Read-only."""
    now = T.now()
    since = now - int(hours * 3600)
    base = os.path.expanduser("~/train-v3")
    def lines(name):
        try:
            return [json.loads(x) for x in open(os.path.join(base, name), errors="replace") if x.strip().startswith("{")]
        except (OSError, ValueError):
            return []
    rec, calls = lines("wholecrate-record.jsonl"), lines("wholecrate-calls.jsonl")
    signed, moved = {}, {}
    for pr, head, t in c.execute("select pr, head, min(first_seen) from signer_last where verdict='SIGN' group by pr, head"):
        signed[(str(pr), head)] = t
    for pr, old, t in c.execute("select pr, old_head, min(seen_at) from head_moves group by pr, old_head"):
        moved[(str(pr), old)] = t
    bases = {str(pr): b for pr, b in c.execute("select pr, base from changes where base is not null and base != ''")}
    r = wholecrate_read(rec, calls, since, now, signed, moved, bases)
    sw = "absent (today's behaviour)"
    try:
        sw = (open(os.path.join(T.RR, "WHOLECRATE-WHEN-READY")).readline().split() or ["(empty)"])[0]
    except OSError:
        pass
    ready = "no list file"
    try:
        d = json.load(open(os.environ.get("WHOLECRATE_READY", "/var/tmp/lane-nine/wholecrate-ready.json")))
        ready = (f"written {dur_s(now - d['t'])} ago, {len(d.get('ready') or {})} commit(s) in the whole-crate class, "
                 f"{len(d.get('judged') or [])} judged, round {'complete' if d.get('complete') else 'NOT complete'}")
    except (OSError, ValueError, KeyError, TypeError):
        pass
    cl = r["calls"]
    print(f"whole-crate run when ready: switch {sw}; the signer's ready list: {ready}; record read for the last {hours:g} h "
          f"({len(rec)} record lines and {len(calls)} call lines on file)")
    print(f"questions: {cl['total']} in {r['hours']:.1f} h about {cl['commits']} commit(s): {cl['no_call']} with no call to the signer (answered from its list, or the list could not be read), "
          f"{cl['reused']} reused, {cl['asked']} real questions to the signer (median {cl['asked_ms_median']} ms, 90th percentile {cl['asked_ms_p90']} ms); "
          f"answers {cl['by_answer']}. Last hour: {r['last_hour']['total']} questions, {r['last_hour']['asked']} real, "
          f"about {r['last_hour']['commits']} commit(s); at 3 to 5 GitHub GraphQL points a real question (measured 7 Dec) that is "
          f"{r['last_hour']['asked'] * 3} to {r['last_hour']['asked'] * 5} points of the hour's 5,000.")
    d = r["due"]
    print(f"CONDITION 1 (at most one due launch per commit): {d['commits']} commit(s) became due, {d['launches']} due launch(es); "
          f"{len(d['more_than_one'])} commit(s) with more than one"
          + ("" if not d["more_than_one"] else ": " + "; ".join(f"#{x['pr']} {x['head'][:8]} ({'base retargeted' if x['retargeted'] else 'SAME BASE: a fault'}: {', '.join(str(k) for k in x['keys'])})" for x in d["more_than_one"][:8])))
    a = r["after_due"]
    print(f"CONDITION 2 (no due launch on a head the signer then refused for another reason): after becoming due: {a['outcome'] or 'nothing yet'}")
    for x in a["refused_after"][:8]:
        print(f"   #{x['pr']} {x['head'][:8]} due {time.strftime('%H:%M:%SZ', time.gmtime(x['due_at']))}, then at {time.strftime('%H:%M:%SZ', time.gmtime(x['at']))}: {x['then']}")
    for b, d in r["by_base"].items():
        print(f"   base {b}: {d['answered_commits']} commit(s) with a recorded answer, {d['due_commits']} became due, {d['failed_look_commits']} had a failed look")
    f = r["failed_looks"]
    print(f"failed looks: {f['commits']} commit(s) had one; with 3 or more in a row (the fallback's bar once on): {len(f['three_or_more'])}"
          + ("" if not f["three_or_more"] else ": " + ", ".join(f"#{x['pr']} {x['head'][:8]} x{x['n']}" for x in f["three_or_more"][:10])))
    L = r["launches"]
    print(f"launches reported: {L['after_due']} after a DUE answer, {L['hand_or_fallback']} hand or fallback, {L['today_early']} by today's logic before ready (record), {L['voided']} voided")
    e = r["early"]
    print(f"the second definition (early: arm green, nothing red, other rows may run): {e['commits_early']} commit(s) were early; {e['became_due']} of them later became due, "
          f"median {dur_s(e['lead_s_median']) if e['lead_s_median'] is not None else 'n/a'} after; {e['early_never_due']} never became due in the window "
          f"({e['early_then_replaced']} of those had their head replaced: an early launch would have been wasted)")
    return 0


def dur_s(s):
    s = int(s or 0)
    return f"{s} s" if s < 120 else (f"{s // 60} min" if s < 7200 else f"{s // 3600} h {s % 3600 // 60:02d} min")


def main():
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "step":
        return step(T.db(readonly=True), sys.argv[2], sys.argv[3:])
    if cmd == "head":
        return head_view(float(sys.argv[2]) if len(sys.argv) > 2 else 1)
    if cmd == "shadowdiff":
        if "--record-ties" in sys.argv:
            print("REFUSE: an ENQ-TIE is shown in its own class and never recorded away (the observer's ruling, 7 Dec)")
            return 2
        if "--record-inferred" in sys.argv:      # a difference with no kept ledger copy, accepted on other evidence: <t> '<evidence>' '<who accepted, when>'
            i = sys.argv.index("--record-inferred")
            return shadow_record_inferred(int(sys.argv[i + 1]), sys.argv[i + 2], sys.argv[i + 3])
        return shadowdiff(record="--record" in sys.argv)
    if cmd == "slots":
        return slots(T.db(readonly=True), sys.argv[2], float(sys.argv[3]) if len(sys.argv) > 3 else 6.0)
    hours = float(sys.argv[2]) if len(sys.argv) > 2 else 2.0
    c = T.db(readonly=True)
    if cmd == "reaper-list":
        return reaper_list(c, hours)
    if cmd == "gate":
        return gate(c, hours)
    if cmd == "place":
        return place_view(float(sys.argv[2]) if len(sys.argv) > 2 else 1, [float(x) for x in sys.argv[3:]] or [80.0, 85.0])
    if cmd == "shadowcost":
        return shadow_cost(float(sys.argv[2]) if len(sys.argv) > 2 else 10)
    if cmd == "shadow":
        return shadow(c, hours)
    if cmd == "batches":
        return batches(c, hours)
    if cmd == "admission":
        return admission(c, hours)
    if cmd == "wholecrate":
        return wholecrate_view(c, float(sys.argv[2]) if len(sys.argv) > 2 else 24.0)
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main() or 0)
