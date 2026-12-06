#!/usr/bin/env python3
"""rowscan.py: runs ON a build host. Reads the row logs in ~/review_lane/detached and prints one JSON line per row whose
state changed since <since> (epoch) plus every row that has not ended, then one HOST line. Read-only on the row logs;
keeps its own parse state in ~/train-v3/rowscan-state.json so each log is read once, from where it stopped.

usage: rowscan.py <since-epoch> [detached-dir]
A row is: queued (no REMOTE-RUN START yet), running, ended (DETACHED-END or REMOTE-RUN END seen) or notrun (a NOT-RUN
stamp: cancelled while queued, or stopped as superseded).
"""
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
        return int(time.mktime(time.strptime(s, "%Y-%m-%dT%H:%M:%SZ")) - time.timezone)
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
    for tag, st in list(state.items()):
        if st.get("final") and now - st.get("chg", now) > KEEP_FINAL:
            del state[tag]; continue
        if not st.get("final") or st.get("chg", 0) >= SINCE:
            row = {k: v for k, v in st.items() if k not in ("off",)}
            row["tag"] = tag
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
                "disk_free_gb": round(sv.f_bavail * sv.f_frsize / 1e9, 1), "rows_out": len(out), "tracked": len(state)}
    except Exception as e:   # noqa: BLE001
        host = {"HOST": "?", "t": now, "error": str(e)}
    print(json.dumps(host, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
