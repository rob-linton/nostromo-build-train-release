"""collect_loops: is each train loop up, and how (WP2 heartbeats; the watchdog reads table `loops`). Reads only.

One `pgrep -af` and two read-only `systemctl --user` calls per round (list-units, then one show for the matching units).
Nothing is started, stopped or signalled.

Table `loops` (trainlib schema): name, unit, active, sub, result, pid, since, log_age, detail.
  unit      the systemd user unit that runs the loop ('' when it runs as a bare process or is down)
  active    'unit' (its unit is active), 'bare' (a process with no active unit), 'down'
  sub       the unit's SubState; result: the unit's Result and exit status when it has a unit
  pid       the unit's main pid, else the oldest matching process; since: unit start or process start (epoch)
  log_age   seconds since the loop's log was last written (None when the loop has no log file)
  detail    pids=<all matching>; copies=<process trees>; the unit's ExecMainStatus

Event loop.state (subject loop name) only when up/down, unit/bare, the pid or "more than one copy" changes.
"""
import os
import re

import trainlib as T
import tailer

AGENT_SOCK = os.environ.get("TRAIN_BUILD_AGENT_SOCK", "/run/user/1000/nostromo-build.agent")
LOOPS = (   # name, process pattern (regex on the command line), unit hint (in a unit's name or description), log files
    ("main-merge", r"automerge-loop2\.sh", "automerge-loop2", [os.path.join(T.RR, "automerge.log")]),
    ("int-runner", r"amrun\.sh", "amrun", [os.path.join(T.STAGE89, "amrun.log"), os.path.join(T.RR, "automerge-l9.log")]),
    ("signer", r"autosign-timer\.sh", "autosign-timer", [os.path.join(T.STAGE89, "autosign-timer.log")]),
    ("union-prune", r"union-prune-loop\.sh", "union-prune-loop", [os.path.join(T.UNION, "prune-loop.log")]),
    ("autocover", r"autocover-loop\.sh", "autocover", [os.path.join(T.RR, "autocover.log")]),
    ("slot-mover", r"slot-mover\.py", "slot-mover", []),            # logs to the journal (unit l6-slot-mover)
    ("guest-intake", r"guest-intake\.py", "guest-intake", [os.path.join(T.RR, "guest-state", "intake.log")]),
    ("rampg-sync", r"rampg-avoid-sync\.sh", "rampg-avoid-sync", [os.path.join(T.RR, "rampg-avoid-sync.log")]),
    ("yield-governor", r"yield-governor\.sh", "yield-governor", [os.path.join(T.RR, "yield-governor.log")]),
    ("build-agent", r"ssh-agent -a " + re.escape(AGENT_SOCK), "nostromo-build", []),
)
UNIT_GLOBS = ("l6-*", "train-*", "l9-*")
SHOW_PROPS = "Id,ActiveState,SubState,Result,ExecMainStatus,MainPID,ActiveEnterTimestamp"
NOT_A_LOOP = re.compile(r"(^|[ /])(pgrep|grep|rg|vim?|nano|less|tail|cat|sed|awk)( |$)|shell-snapshots")


def pgrep():
    """-> [(pid, command line)] for every process naming a loop pattern. One call."""
    rc, out, _ = T.run(["pgrep", "-af", "|".join(p for _, p, _, _ in LOOPS)], timeout=20)
    procs = []
    for line in out.splitlines():
        pid, _, cmd = line.partition(" ")
        if pid.isdigit():
            procs.append((int(pid), cmd))
    return procs


def list_units():
    """-> [(unit, active, sub, description)] for the train's user units."""
    rc, out, _ = T.run(["systemctl", "--user", "list-units", "--all", "--no-legend", "--plain", *UNIT_GLOBS], timeout=20)
    units = []
    for line in out.splitlines():
        w = line.split(None, 4)
        if len(w) >= 4 and w[0].endswith(".service"):
            units.append((w[0], w[2], w[3], w[4] if len(w) > 4 else ""))
    return units


def show_units(names):
    """-> {unit: {property: value}}. One call for all the units named."""
    if not names:
        return {}
    rc, out, _ = T.run(["systemctl", "--user", "show", "--timestamp=unix", *names, "-p", SHOW_PROPS], timeout=20)
    res, cur = {}, {}
    for line in out.splitlines() + [""]:
        if not line.strip():
            if cur.get("Id"):
                res[cur["Id"]] = cur
            cur = {}
            continue
        k, _, v = line.partition("=")
        cur[k] = v
    return res


def ppid(pid):
    try:
        with open(f"/proc/{pid}/stat") as f:
            return int(f.read().rsplit(")", 1)[1].split()[1])
    except (OSError, ValueError, IndexError):
        return None


def started(pid):
    try:
        return int(os.stat(f"/proc/{pid}").st_mtime)
    except OSError:
        return None


def _int(v):
    try:
        return int(str(v).lstrip("@"))
    except (TypeError, ValueError):
        return None


def collect(c, ctx):
    now = tailer.clock(ctx)
    me = os.getpid()
    procs = [(pid, cmd) for pid, cmd in pgrep() if pid != me and not NOT_A_LOOP.search(cmd)
             and sum(1 for _, p, _, _ in LOOPS if re.search(p, cmd)) < 3]     # a command naming three loops is a search for them
    units = list_units()
    pick = {}
    for name, _, hint, _ in LOOPS:
        cands = [u for u in units if hint in u[0]] or [u for u in units if hint in u[3]]
        cands.sort(key=lambda u: (u[1] != "active", u[0]))      # an active unit first
        if cands:
            pick[name] = cands[0][0]
    shown = show_units(sorted(set(pick.values())))
    for name, pat, hint, logs in LOOPS:
        pids = sorted(pid for pid, cmd in procs if re.search(pat, cmd))
        pidset = set(pids)
        copies = sum(1 for p in pids if ppid(p) not in pidset)
        unit = pick.get(name, "")
        u = shown.get(unit, {})
        unit_up = u.get("ActiveState") in ("active", "activating", "reloading")
        mode = "unit" if unit_up else "bare" if pids else "down"
        main = (_int(u.get("MainPID")) or 0) if unit_up else 0
        pid = main or (pids[0] if pids else 0)
        since = _int(u.get("ActiveEnterTimestamp")) if unit_up else (started(pid) if pid else None)
        age = None
        for path in logs:
            try:
                a = max(0, now - int(os.stat(path).st_mtime))
            except OSError:
                continue
            age = a if age is None else min(age, a)
        result = (f"{u.get('Result', '')}/{u.get('ExecMainStatus', '')}" if u else "")
        detail = f"pids={','.join(map(str, pids)) or '-'}; copies={copies}" + (f"; unit={unit} {u.get('ActiveState', '?')}" if unit else "")
        old = c.execute("SELECT * FROM loops WHERE name=?", (name,)).fetchone()
        c.execute("INSERT INTO loops (name, unit, active, sub, result, pid, since, log_age, detail, updated_at) VALUES (?,?,?,?,?,?,?,?,?,?) "
                  "ON CONFLICT(name) DO UPDATE SET unit=excluded.unit, active=excluded.active, sub=excluded.sub, result=excluded.result, "
                  "pid=excluded.pid, since=excluded.since, log_age=excluded.log_age, detail=excluded.detail, updated_at=excluded.updated_at",
                  (name, unit if mode == "unit" else "", mode, u.get("SubState", ""), result, pid, since, age, detail, now))
        dup = copies > 1
        key = f"{mode}|{pid}|{int(dup)}"
        if T.kv_get(c, f"loop.{name}.key") != key:
            T.kv_set(c, f"loop.{name}.key", key)
            T.emit(c, "loop.state", name, t=now, up=mode != "down", mode=mode, unit=unit if mode == "unit" else "", pid=pid,
                   copies=copies, since=since, log_age=age, sub=u.get("SubState", ""), result=result,
                   prev=(None if old is None else {"mode": old["active"], "pid": old["pid"]}))
