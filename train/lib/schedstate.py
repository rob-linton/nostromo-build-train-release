"""schedstate: which engine is deciding row starts, and whether it has stopped starting rows.

The picker (rr/slotpick.sh) hands its decision to the v3 engine (train/sched/pick.py) while rr/SCHED-V3-ON exists. Absent =
the bash picker. The hand-over lines set the flag aside themselves on any engine fault (SCHED-V3-ON.tripped-<UTC>). This
module reads that state for the watchdog (alerts) and for sched_guard.py (which sets the flag aside when the engine is
healthy by its exit codes but has stopped starting rows). Read-only except trip().
"""
import json
import os
import re
import time

FLAG = "SCHED-V3-ON"
SHADOW = "SCHED-V3-SHADOW"
PICK = re.compile(r"^([0-9a-z]{1,2}) (\d{10})$")


def _mtime(p):
    try:
        return os.path.getmtime(p)
    except OSError:
        return None


def last_pick(ledger):
    """Epoch of the newest pick line in the picker's ledger, or None."""
    try:
        with open(ledger, "rb") as fh:
            fh.seek(0, 2)
            size = fh.tell()
            fh.seek(max(0, size - 262144))
            lines = fh.read().decode("utf-8", "replace").splitlines()
    except OSError:
        return None
    best = None
    for line in lines:
        m = PICK.match(line)
        if m:
            t = int(m.group(2))
            best = t if best is None or t > best else best
    return best


def shadow_explained(path=None):
    """-> {(t, hint)} of shadow differences recorded as explained with evidence (v3ctl.py shadowdiff --record)."""
    path = path or os.environ.get("SCHED_V3_SHADOW_EXPLAINED", os.path.expanduser("~/train-v3/sched-shadow-explained.jsonl"))
    out = set()
    try:
        with open(path, errors="replace") as fh:
            for line in fh:
                try:
                    r = json.loads(line)
                    out.add((r["t"], r["hint"]))
                except (ValueError, KeyError, TypeError):
                    continue
    except OSError:
        pass
    return out


def shadow_stats(path, since, explained=None):
    """Decisions compared in shadow since `since`: (compared, different and NOT explained, sample of those). A difference
    recorded as explained (the bash picker cut its ledger before the shadow read it, shown on the picker's own line) is
    counted in shadow_stats.explained, not as different."""
    n = d = 0
    sample = []
    ex = shadow_explained() if explained is None else explained
    shadow_stats.explained = 0
    try:
        with open(path, errors="replace") as fh:
            for line in fh:
                try:
                    r = json.loads(line)
                except ValueError:
                    continue
                if (r.get("t") or 0) < since:
                    continue
                n += 1
                if not r.get("same", True):
                    if (r.get("t"), r.get("hint")) in ex:
                        shadow_stats.explained += 1
                        continue
                    d += 1
                    if len(sample) < 5:
                        sample.append(r)
    except OSError:
        pass
    return n, d, sample


def facts(rr, now, ledger=None, shadow_log=None):
    ledger = ledger or os.path.join(rr, "slotpick-recent.txt")
    shadow_log = shadow_log or os.path.expanduser("~/train-v3/sched-shadow.jsonl")
    on = _mtime(os.path.join(rr, FLAG))
    sh = _mtime(os.path.join(rr, SHADOW))
    tripped = []
    try:
        for n in os.listdir(rr):
            if n.startswith(FLAG + ".tripped-"):
                tripped.append((_mtime(os.path.join(rr, n)) or 0, n))
    except OSError:
        pass
    tripped.sort()
    fb = ""
    try:
        with open(os.path.join(rr, "sched-v3-fallback.log"), errors="replace") as fh:
            fb = ([l.strip() for l in fh if l.strip()] or [""])[-1]
    except OSError:
        pass
    n, d, sample = shadow_stats(shadow_log, now - 3600) if (sh or on) else (0, 0, [])
    try:
        hold = float(open(os.path.join(rr, "LOAD-HOLD")).read().split()[0])
    except (OSError, ValueError, IndexError):
        hold = 90.0
    return {"mode": "v3" if on else ("shadow" if sh else "bash"), "on_since": on, "shadow_since": sh,
            "tripped": tripped[-1] if tripped else None, "fallback_last": fb, "last_pick": last_pick(ledger),
            "shadow_n": n, "shadow_diff": d, "shadow_explained": getattr(shadow_stats, "explained", 0) if (sh or on) else 0,
            "shadow_sample": sample, "load_hold": hold}


def stalled(s, hosts, waiting, now, stall_s=600, room=20.0, min_waiting=5, fresh_s=180):
    """Why the v3 engine counts as stalled, or None. Stalled = it is the one deciding, it has been for stall_s, no row has
    started for stall_s, at least min_waiting rows are waiting AT THE PICKER (`waiting`: the picker's own waiter list, not
    launcher units, which include arm units that never ask it), and a build host that was read in the last fresh_s has
    clear room (5-minute load at least `room` under the load hold): a state in which the bash picker starts rows.
    Any missing or stale fact means NOT stalled: the guard acts only on what it can see."""
    if s.get("mode") != "v3" or not s.get("on_since"):
        return None
    if now - s["on_since"] < stall_s:
        return None
    since = max(s["on_since"], s.get("last_pick") or 0)
    if now - since < stall_s:
        return None
    if waiting is None or waiting < min_waiting:
        return None
    free = [h for h in hosts if h.get("reachable") and h.get("load5") is not None and h.get("updated_at") is not None
            and now - h["updated_at"] <= fresh_s and h["load5"] <= s["load_hold"] - room]
    if not free:
        return None
    h = min(free, key=lambda x: x["load5"])
    return (f"no row has started for {int((now - since) // 60)} min with the v3 engine deciding, {waiting} rows waiting "
            f"at the picker and {h['host']} at load {h['load5']:.0f} (hold {s['load_hold']:.0f})")


OWN_S, OWN_MIN = 600, 3      # the engine "was adding to a host": it started this many rows there in this many seconds


def overloaded(s, hosts, now, cores=96.0, fresh_s=180, starts=None, own_min=OWN_MIN, own_s=OWN_S):
    """Why the v3 engine counts as overloading a host, or None: it is the one deciding, a build host read in the last
    fresh_s has a 5-minute load above its cores, AND the engine was adding to that host: it started own_min or more rows
    there in the last own_s seconds (`starts`: {host: that count}, from the engine's own decision log). A machine above
    its cores fails timed tests; setting the engine aside helps only when the engine is what loads it.
    9 Dec 2026 01:46Z: worker_a went over its cores on the rows it already ran (seven full test-suite rows in their heavy
    phases); the engine had started two rows there in ten minutes and eleven on the other host; the guard set the engine
    aside, which took the head rule, the floor and the next-rows rule away and changed nothing on worker_a.
    `starts` None = not known (the decision log could not be read, or is stale): then the load alone decides, as before
    that day, because a guard that cannot see must not be a guard that never acts."""
    if s.get("mode") != "v3" or not s.get("on_since"):
        return None
    over = [h for h in hosts if h.get("reachable") and h.get("load5") is not None and h.get("updated_at") is not None
            and now - h["updated_at"] <= fresh_s and h["load5"] > cores]
    if starts is not None:
        over = [h for h in over if starts.get(h["host"], 0) >= own_min]
    if not over:
        return None
    h = max(over, key=lambda x: x["load5"])
    own = "" if starts is None else f" and {starts.get(h['host'], 0)} rows started there by it in the last {own_s // 60} min"
    return f"{h['host']} is at 5-minute load {h['load5']:.0f}, above its {cores:.0f} cores, with the v3 engine deciding{own}"


def over_not_own(s, hosts, now, starts, cores=96.0, fresh_s=180, own_min=OWN_MIN, own_s=OWN_S):
    """A host is above its cores with the engine deciding and the engine was NOT adding to it (see overloaded): the text
    the guard logs once for it, or None. Nothing acts on this; the charge watch and the host alerts cover the load itself."""
    if s.get("mode") != "v3" or not s.get("on_since") or starts is None:
        return None
    over = [h for h in hosts if h.get("reachable") and h.get("load5") is not None and h.get("updated_at") is not None
            and now - h["updated_at"] <= fresh_s and h["load5"] > cores and starts.get(h["host"], 0) < own_min]
    if not over:
        return None
    h = max(over, key=lambda x: x["load5"])
    return (f"{h['host']} is at 5-minute load {h['load5']:.0f}, above its {cores:.0f} cores, and the engine started "
            f"{starts.get(h['host'], 0)} row(s) there in the last {own_s // 60} min (under {own_min}): not the engine's doing, no trip")


def trip(rr, why, now=None):
    """Set the flag aside in one rename and log why. Returns the new name, or None if the flag was already gone."""
    now = time.time() if now is None else now
    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime(now))
    new = f"{FLAG}.tripped-{stamp}-guard"
    try:
        os.rename(os.path.join(rr, FLAG), os.path.join(rr, new))
    except OSError:
        return None
    line = f"{time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(now))} GUARD-TRIP {why}"
    for name, text in (("sched-v3-fallback.log", line),
                       ("CHANGES.md", f"{line[:20]} v3 sched-guard (automatic): rr/{FLAG} set aside as {new}: {why}; the bash picker decides again; to switch the engine back on after reading why: mv rr/{new} rr/{FLAG}")):
        try:
            with open(os.path.join(rr, name), "a") as fh:
                fh.write(text + "\n")
        except OSError:
            pass
    return new
