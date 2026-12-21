#!/usr/bin/env python3
"""rowscan.py: runs ON a build host. Reads the row logs in ~/review_lane/detached and prints one JSON line per row whose
state changed since <since> (epoch) plus every row that has not ended, then one HOST line. Read-only on the row logs;
keeps its own parse state in ~/train-v3/rowscan-state.json so each log is read once, from where it stopped.

usage: rowscan.py <since-epoch> [detached-dir]
A row is: queued (no REMOTE-RUN START yet), running, ended (DETACHED-END or REMOTE-RUN END seen) or notrun (a NOT-RUN
stamp: cancelled while queued, or stopped as superseded).

The HOST line also carries a row-environment report (env_report below): the NAMES of the variables a row inherits from
this host, never their values (except a short fixed list of launcher settings). It reads start-up files and
/proc/<pid>/environ only.
"""
import calendar
import json
import os
import re
import sys
import time

SINCE = int(sys.argv[1]) if len(sys.argv) > 1 else 0
D = sys.argv[2] if len(sys.argv) > 2 else os.path.expanduser("~/review_lane/detached")
SD = os.path.expanduser("~/train-v3")
STF = os.path.join(SD, "rowscan-state.json")
FIRST_WINDOW = 36 * 3600        # on the first run only logs touched in this window are read
KEEP_FINAL = 48 * 3600          # a finished row's parse state is dropped after this
TAG = re.compile(r"^(.+)-([0-9a-f]{8})-([0-9a-z]{1,2})$")
START = re.compile(rb"^REMOTE-RUN START .*?sha=([0-9a-f]{40})")
WT_EPOCH = re.compile(rb"worktree=\S*-(\d{10})\b")
STEP = re.compile(rb"^== rc=(-?\d+) (.*)$")
STEPSECS = re.compile(rb"^STEPSECS=(\d+)(?: LOAD-END ([0-9.]+))?")
END = re.compile(rb"^REMOTE-RUN END rc=(-?\d+)(?: secs=(\d+))?(?: utc=(\S+))?.*?(?: load=([0-9.]+))?\s*$")
DEND = re.compile(rb"^DETACHED-END rc=(-?\d+)(?: utc=(\S+))?")
NOTRUN = re.compile(rb"^NOT-RUN (\S+)(?: utc=(\S+))?(?: reason=(\S+))?")
LOADSTART = re.compile(rb"^LOAD-START ([0-9.]+)")


def utc_to_epoch(s):
    try:
        return calendar.timegm(time.strptime(s, "%Y-%m-%dT%H:%M:%SZ"))   # UTC, whatever the host's zone or summer time
    except Exception:   # noqa: BLE001
        return None


def parse_more(path, st):
    """Read complete new lines from st['off'] and fold them into st. -> True if anything changed."""
    try:
        size = os.path.getsize(path)
    except OSError:
        return False
    if size < st.get("off", 0):      # truncated or replaced: start again
        keep = {k: st[k] for k in ("queued_at",) if k in st}
        st.clear(); st.update(keep); st["off"] = 0
    if size == st.get("off", 0):
        return False
    changed = False
    with open(path, "rb") as f:
        f.seek(st.get("off", 0))
        data = f.read(64 * 1024 * 1024)
    last_nl = data.rfind(b"\n")
    if last_nl < 0:
        return False
    for line in data[:last_nl].split(b"\n"):
        if not line or line[0:1] not in (b"R", b"=", b"S", b"D", b"N", b"L"):
            continue
        m = START.match(line)
        if m:
            st["sha"] = m.group(1).decode(); w = WT_EPOCH.search(line)
            st["started_at"] = int(w.group(1)) if w else int(time.time()); st["state"] = "running"; changed = True; continue
        m = STEP.match(line)
        if m:
            st.setdefault("steps", []).append([int(m.group(1)), m.group(2).decode("utf-8", "replace")[:120]]); changed = True; continue
        m = STEPSECS.match(line)
        if m:
            st["stepsecs"] = st.get("stepsecs", 0) + int(m.group(1))
            if m.group(2): st["load_end"] = float(m.group(2))
            changed = True; continue
        m = LOADSTART.match(line)
        if m:
            st["load_start"] = float(m.group(1)); changed = True; continue
        m = END.match(line)
        if m:
            st["rc"] = int(m.group(1))
            if m.group(2): st["secs"] = int(m.group(2))
            if m.group(3): st["ended_at"] = utc_to_epoch(m.group(3).decode()) or int(time.time())
            if m.group(4): st["load_end"] = float(m.group(4))
            st["state"] = "ended"; changed = True; continue
        m = DEND.match(line)
        if m:
            st.setdefault("rc", int(m.group(1)))
            st["drc"] = int(m.group(1))
            if m.group(2) and "ended_at" not in st: st["ended_at"] = utc_to_epoch(m.group(2).decode()) or int(time.time())
            if st.get("state") != "notrun": st["state"] = "ended"
            st["final"] = True; changed = True; continue
        m = NOTRUN.match(line)
        if m:
            st["notrun"] = m.group(1).decode() + ((" reason=" + m.group(3).decode()) if m.group(3) else "")
            st["state"] = "notrun"; st["final"] = True
            if m.group(2): st["ended_at"] = utc_to_epoch(m.group(2).decode()) or int(time.time())
            changed = True; continue
    st["off"] = st.get("off", 0) + last_nl + 1
    return changed


# ---------------------------------------------------------------- row environment: names only
# Why: the signer refuses a row whose own text sets a variable that weakens a gate, but it cannot see one that the row
# INHERITS from this host. This reports, once per run, the names a row can inherit; the fleet box judges them against the
# deny list (train/lib/envdeny.py).
#
# What it reads
#   profile  names assigned or exported in the start-up files a non-interactive ssh `bash -s` / `bash <script>` could
#            read: ENV_FILES below, plus the file BASH_ENV names (in this process or in a sampled row).
#   rows     names in the environment of each row's wrapper: the `bash ~/review_lane/detached/<tag>.sh` process whose
#            stdout is <tag>.log. /proc/<pid>/environ is the environment that process was STARTED with, so it is what the
#            row inherited from the launching ssh session, before the row's own script set anything. At most ENV_MAX_ROWS
#            wrappers a run, newest first. Children of the wrapper (its `timeout`, cargo ...) are not read on purpose:
#            their environment also holds what the row's own script exported, which the signer already judges.
# What it cannot see
#   - whether a line in a start-up file ever runs (a line below ~/.bashrc's "not interactive: return" guard, or inside an
#     `if`, is reported like any other); a file reached only through `source` / `.` from one of the files is not opened;
#     /etc/profile, /etc/profile.d, environment.d, the systemd user manager, sshd's SetEnv/AcceptEnv and PAM are not read
#     (what they set shows up in `rows` instead, when a row is running);
#   - a variable a row's own script sets (not this check's job), and anything about rows that ended before this run;
#   - with no row running, `rows` is empty: only the start-up files are judged.
# Values: NEVER leave this host, except for the names in ENV_VALUE_CHECK (settings the row launcher itself writes: paths
# and small numbers, no secrets), so the fleet box can tell the launcher's value from an override. For PATH only two
# yes/no answers are reported: is it assigned in a start-up file with a part outside ENV_STD_PATH, and does a sampled row's
# inherited PATH have such a part (so the fleet box can tell an assignment that reaches rows from one that never runs).
ENV_FILES = ("~/.bashrc", "~/.bash_profile", "~/.profile", "~/.bash_login", "~/.pam_environment", "~/.ssh/environment",
             "~/.cargo/env", "/etc/environment", "/etc/bash.bashrc")
ENV_VALUE_CHECK = ("RUSTC_WRAPPER", "CARGO_INCREMENTAL", "CARGO_PROFILE_DEV_DEBUG", "CARGO_PROFILE_TEST_DEBUG",
                   "CARGO_PROFILE_DEV_STRIP", "CARGO_PROFILE_TEST_STRIP", "RUST_TEST_THREADS", "SAMPLECI_TEST_LANES",
                   "SAMPLECI_TEST_LANE_WAIT", "SAMPLECI_TEST_PG_HOST", "NOSTROMO_CARGO_LOCK", "L6_RAMPG_OFF", "PUB_CACHE")
ENV_STD_PATH = ("/usr/local/sbin", "/usr/local/bin", "/usr/sbin", "/usr/bin", "/sbin", "/bin", "/usr/games",
                "/usr/local/games", "/snap/bin", "~/bin", "~/.local/bin", "~/.cargo/bin",
                # the fleet's own documented additions in the builder's ~/.bashrc (OD-55, lanes 4 and 6): the Flutter SDK
                "~/flutter/bin")
ENV_MAX_ROWS = 10
PROC = "/proc"
ENV_MAX_NAMES = 300
ENV_BUDGET_S = 1.0              # the /proc walk stops here and the report says it is partial
ENV_NAME = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
ENV_QUOTED = re.compile(r'"(?:[^"\\]|\\.)*"|\'[^\']*\'')
ENV_ASSIGN = re.compile(r"(?:^|[\s;&|({])([A-Za-z_][A-Za-z0-9_]*)\+?=")
ENV_EXPORT = re.compile(r"(?:^|[\s;&|({])(?:export|declare|typeset)((?:\s+-[A-Za-z]+)*)\s+([^;&|)]*)")
ENV_PAM = re.compile(r"^\s*([A-Za-z_][A-Za-z0-9_]*)\s+(?:DEFAULT|OVERRIDE)=")
ENV_PATH_SET = re.compile(r"(?:^|[\s;&|({])PATH(\+?)=(\"[^\"]*\"|'[^']*'|[^\s;&|)]*)")


def env_file_names(text):
    """Names assigned or exported in one start-up file's text. -> set of names. Never returns a value: quoted text is
    dropped before the scan, so a word inside a string is not taken for a name."""
    names = set()
    for raw in text.splitlines():
        line = ENV_QUOTED.sub("Q", raw)
        line = re.sub(r"(^|\s)#.*$", "", line)
        line = re.sub(r"(^|[\s;&|({])alias\s+[^;&|]*", " ", line)
        if not line.strip():
            continue
        m = ENV_PAM.match(line)                       # ~/.pam_environment: NAME DEFAULT=... OVERRIDE=...
        if m:
            names.add(m.group(1))
            continue
        for m in ENV_ASSIGN.finditer(line):           # NAME=..., export NAME=..., NAME=... command
            names.add(m.group(1))
        for m in ENV_EXPORT.finditer(line):           # export NAME [NAME ...], export -f fn, declare -x NAME
            flags = m.group(1) or ""
            if "n" in flags or ("x" not in flags and not m.group(0).lstrip(" \t;&|({").startswith("export")):
                continue                              # export -n removes; declare without -x does not export
            for w in re.split(r"\$\(|`", m.group(2))[0].split():     # stop at a command substitution: its words are not names
                w = w.split("=", 1)[0].rstrip("+")
                if ENV_NAME.match(w):
                    names.add(("BASH_FUNC_" + w) if "f" in flags else w)
    return names


def env_path_value_nonstd(v, home):
    """True when a PATH value has a part that is not $PATH itself or one of ENV_STD_PATH (an empty part means the
    current folder, so it counts). Only this yes/no leaves the function."""
    for part in v.split(":"):
        part = part.strip("\"'")
        if part in ("$PATH", "${PATH}"):
            continue
        for h in ("${HOME}", "$HOME", home):
            if h and part.startswith(h):
                part = "~" + part[len(h):]
                break
        if len(part) > 1:
            part = part.rstrip("/")
        if part not in ENV_STD_PATH:
            return True
    return False


def env_path_nonstd(text, home):
    """True when the text of a start-up file assigns PATH with a part outside the standard set."""
    for raw in text.splitlines():
        if raw.lstrip().startswith("#"):
            continue
        for m in ENV_PATH_SET.finditer(raw):
            v = m.group(2)
            if len(v) >= 2 and v[0] in "\"'" and v[-1] == v[0]:
                v = v[1:-1]
            if m.group(1) and v.startswith(":"):      # PATH+=:dir appends
                v = v[1:]
            if env_path_value_nonstd(v, home):
                return True
    return False


def proc_scan(detached, proc, deadline):
    """The ONE pass over /proc of a run. For every process: its parent and its CPU ticks (own user + system time, plus
    that of the children it has already waited for), from /proc/<pid>/stat. And the row wrapper processes: stdout is
    <detached>/<tag>.log and the command line names <tag>.sh.
    -> {"stat": {pid: (parent pid, ticks, own ticks, command name)}, "wrappers": [(start ticks, pid, tag)] newest first,
        "seen": tags with any process on their log, "partial": True when the walk ran out of time, "secs"}"""
    t0 = time.time()
    real = os.path.realpath(detached)
    stat, found, seen, partial = {}, [], set(), False
    for d in os.listdir(proc):
        if not d.isdigit():
            continue
        if time.time() > deadline:
            partial = True
            break
        start = None
        try:
            with open(os.path.join(proc, d, "stat"), "rb") as f:
                head, rest = f.read().rsplit(b")", 1)
            s = rest.split()                                  # after "pid (comm)": state, ppid, ...
            own = int(s[11]) + int(s[12])                     # utime stime; with cutime cstime: plus waited-for children
            stat[int(d)] = (int(s[1]), own + int(s[13]) + int(s[14]), own, head.split(b"(", 1)[-1].decode("ascii", "replace"))
            start = int(s[19])
        except (OSError, ValueError, IndexError):
            pass                                      # a process that just ended
        try:
            out = os.readlink(os.path.join(proc, d, "fd", "1"))
        except OSError:
            continue                                  # another user's process, or one that just ended
        if not out.endswith(".log") or os.path.dirname(out) != real:
            continue
        tag = os.path.basename(out)[:-4]
        if not TAG.match(tag):
            continue
        seen.add(tag)
        if start is None:
            continue
        try:
            with open(os.path.join(proc, d, "cmdline"), "rb") as f:
                args = f.read().split(b"\0")
        except OSError:
            continue
        scr = (tag + ".sh").encode()
        if any(a == scr or a.endswith(b"/" + scr) for a in args[1:3]):
            found.append((start, int(d), tag))
    found.sort(reverse=True)
    return {"stat": stat, "wrappers": found, "seen": seen, "partial": partial, "secs": time.time() - t0}


def row_cpu(scan, tick):
    """CPU seconds used so far by each row's process tree, and how many processes are alive in it. -> {tag: (cpu_s, procs)}
    The tree is the row's wrapper (`bash <tag>.sh`) and every LIVE descendant; each one's figure is its own CPU time plus
    that of the children it has already waited for, so the sum only grows while the tree works. A row whose figure stays
    flat is using no CPU: hung, or waiting (for a lock, a test lane, the network). The watchdog's HUNG-ROW rule reads it.
    Not counted: a daemon the row started that left the tree (it forked twice or its parent ended, so init adopted it),
    and the time of any process that ended without being waited for: then the figure DROPS, which also means something
    in the row is moving. A process that ends while /proc is being read can be counted twice or not at all in that one
    sample (a small jump, then a small drop)."""
    return {tag: (round(sum(scan["stat"][p][1] for p in tree) / float(tick), 2), len(tree))
            for tag, tree in row_trees(scan).items()}


def row_trees(scan):
    """-> {tag: set of the live pids in the row's tree (the wrapper and its descendants)}"""
    kids = {}
    for pid, st in scan["stat"].items():
        kids.setdefault(st[0], []).append(pid)
    roots, out = {}, {}
    for _, pid, tag in scan["wrappers"]:
        roots.setdefault(tag, []).append(pid)
    for tag, todo in roots.items():
        todo, tree = list(todo), set()
        while todo:
            p = todo.pop()
            if p in tree or p not in scan["stat"]:
                continue
            tree.add(p)
            todo.extend(kids.get(p, ()))
        if tree:
            out[tag] = tree
    return out


def row_tree_text(scan, tick, top=6):
    """What a row's live processes are, for the person reading a HUNG-ROW alert: command names (never arguments), busiest
    first, each with the CPU seconds of its OWN (not its ended children's), e.g. "sampleci_test=57.0 cargo=12.3 bash*3=0.1
    sleep=0.0". A lock wait shows as flock / sleep; a hung test as its binary. -> {tag: (text, own CPU seconds of the tree)}"""
    out = {}
    for tag, tree in row_trees(scan).items():
        by = {}
        for p in tree:
            name = re.sub(r"[^A-Za-z0-9._+:@-]", "?", scan["stat"][p][3])[:20] or "?"
            n, t = by.get(name, (0, 0))
            by[name] = (n + 1, t + scan["stat"][p][2])
        items = sorted(by.items(), key=lambda kv: (-kv[1][1], kv[0]))
        text = " ".join("%s%s=%.1f" % (name, "*%d" % n if n > 1 else "", t / float(tick)) for name, (n, t) in items[:top])
        if len(items) > top:
            text += " +%d more" % (len(items) - top)
        out[tag] = (text, round(sum(scan["stat"][p][2] for p in tree) / float(tick), 2))
    return out


def env_row_wrappers(detached, proc, deadline):
    """-> (row wrappers newest first, tags with any process on their log, True when the walk ran out of time)"""
    scan = proc_scan(detached, proc, deadline)
    return scan["wrappers"], scan["seen"], scan["partial"]


def env_report(home=None, detached=None, proc="/proc", etc="/etc", environ=None, scan=None):
    """The row-environment report for the HOST line (see the comment block above). Reads only.
    `scan` is this run's proc_scan when main() already made it (one pass over /proc a run)."""
    t0 = time.time()
    home = os.path.expanduser("~") if home is None else home
    detached = D if detached is None else detached
    environ = os.environ if environ is None else environ
    if scan is None:
        scan = proc_scan(detached, proc, t0 + ENV_BUDGET_S)
    else:
        t0 -= scan.get("secs", 0)                     # env_secs keeps meaning "the walk and the files"
    wrappers, seen, partial = scan["wrappers"], scan["seen"], scan["partial"]
    row_names, values, bash_env, sampled, rows_path = set(), {}, set(), set(), False
    if environ.get("BASH_ENV"):
        bash_env.add(environ["BASH_ENV"])
    for _, pid, tag in wrappers:
        if tag in sampled:
            continue
        if len(sampled) >= ENV_MAX_ROWS:
            break
        try:
            with open(os.path.join(proc, str(pid), "environ"), "rb") as f:
                raw = f.read()
        except OSError:
            continue
        sampled.add(tag)
        for item in raw.split(b"\0"):
            k, eq, v = item.partition(b"=")
            if not eq:
                continue
            name = k.decode("ascii", "replace")
            if name.endswith("%%"):                   # an exported shell function: BASH_FUNC_<name>%%
                name = name[:-2]
            if not ENV_NAME.match(name):
                continue
            row_names.add(name)
            if name in ENV_VALUE_CHECK:
                vals = values.setdefault(name, [])
                val = v.decode("utf-8", "replace")[:200]
                if val not in vals and len(vals) < 6:
                    vals.append(val)
            elif name == "BASH_ENV" and v:
                bash_env.add(v.decode("utf-8", "replace"))     # used here to find the file; never reported
            elif name == "PATH" and env_path_value_nonstd(v.decode("utf-8", "replace"), home):
                rows_path = True                               # judged here; only the yes/no is reported
    files = []
    for label in ENV_FILES:
        files.append((label, os.path.join(home, label[2:]) if label.startswith("~/") else
                      os.path.join(etc, label[len("/etc/"):])))
    for p in sorted(bash_env):
        files.append(("the file BASH_ENV names", os.path.join(home, p[2:]) if p.startswith("~/") else p))
    by_file, path_nonstd, prof = {}, [], set()
    for label, path in files:
        try:
            with open(path, "rb") as f:
                text = f.read(1 << 20).decode("utf-8", "replace")
        except OSError:
            continue
        names = env_file_names(text)
        by_file[label] = sorted(set(by_file.get(label, [])) | names)[:ENV_MAX_NAMES]
        prof |= names
        if env_path_nonstd(text, home) and label not in path_nonstd:
            path_nonstd.append(label)
    rep = {"env_names": {"profile": sorted(prof)[:ENV_MAX_NAMES], "rows": sorted(row_names)[:ENV_MAX_NAMES]},
           "env_values": values, "env_by_file": by_file, "env_path_nonstd": path_nonstd,
           "env_rows_path_nonstd": rows_path if sampled else None,
           "env_rows_sampled": len(sampled), "env_rows_seen": len(seen), "env_secs": round(time.time() - t0, 3)}
    if partial:
        rep["env_partial"] = True
    return rep


def main():
    os.makedirs(SD, exist_ok=True)
    try:
        with open(STF) as f:
            state = json.load(f)
    except Exception:   # noqa: BLE001
        state = {}
    first = not state
    now = int(time.time())
    out = []
    try:
        entries = [e for e in os.scandir(D) if e.name.endswith(".log")]
    except OSError as e:
        print(json.dumps({"HOST-ERROR": str(e)})); return 1
    for e in entries:
        tag = e.name[:-4]
        if not TAG.match(tag):
            continue
        try:
            s = e.stat()
        except OSError:
            continue
        st = state.get(tag)
        if st is None:
            if first and now - s.st_mtime > FIRST_WINDOW:
                continue
            if not first and now - s.st_mtime > KEEP_FINAL:
                continue       # an old log we already dropped
            st = {"off": 0, "state": "queued"}
            try:
                st["queued_at"] = int(os.stat(os.path.join(D, tag + ".sh")).st_mtime)
            except OSError:
                st["queued_at"] = int(s.st_mtime)
            state[tag] = st; st["chg"] = now
        if st.get("final") and s.st_size == st.get("off", 0):
            continue
        if parse_more(e.path, st):
            st["chg"] = now
        st["mtime"] = int(s.st_mtime)
    scan, cpu, trees = None, {}, {}
    try:                                              # the one /proc pass of this run: row CPU time and, below, env_report
        scan = proc_scan(D, PROC, time.time() + ENV_BUDGET_S)
        if not scan["partial"]:                       # half a process list would under-count a tree: no figure this run
            cpu = row_cpu(scan, os.sysconf("SC_CLK_TCK"))
            trees = row_tree_text(scan, os.sysconf("SC_CLK_TCK"))
    except Exception:   # noqa: BLE001  the rows are still reported, without cpu_s / procs
        cpu, trees = {}, {}
    for tag, st in list(state.items()):
        if st.get("final") and now - st.get("chg", now) > KEEP_FINAL:
            del state[tag]; continue
        if not st.get("final") or st.get("chg", 0) >= SINCE:
            row = {k: v for k, v in st.items() if k not in ("off",)}
            row["tag"] = tag
            if st.get("state") == "running" and tag in cpu:
                row["cpu_s"], row["procs"] = cpu[tag]
                if tag in trees:
                    row["tree"], row["own_s"] = trees[tag]
            out.append(row)
    tmp = STF + ".tmp"
    with open(tmp, "w") as f:
        json.dump(state, f)
    os.replace(tmp, STF)
    for r in out:
        print(json.dumps(r, sort_keys=True))
    try:
        l1, l5, l15 = open("/proc/loadavg").read().split()[:3]
        sv = os.statvfs(os.path.expanduser("~"))
        host = {"HOST": os.uname().nodename, "t": now, "load1": float(l1), "load5": float(l5), "load15": float(l15),
                "disk_free_gb": round(sv.f_bavail * sv.f_frsize / 1e9, 1), "rows_out": len(out), "tracked": len(state),
                "cores": os.cpu_count()}   # the page and the scorecard scale load by this (21 Dec 2026: was a fixed 48)
    except Exception as e:   # noqa: BLE001
        host = {"HOST": "?", "t": now, "error": str(e)}
    try:
        host.update(env_report(proc=PROC, scan=scan))
    except Exception as e:   # noqa: BLE001  the row report must never cost the HOST line; the text carries no value
        host["env_error"] = type(e).__name__ + (": " + str(e.strerror) if isinstance(e, OSError) and e.strerror else "")
    print(json.dumps(host, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
