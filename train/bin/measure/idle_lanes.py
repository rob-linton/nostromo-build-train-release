#!/usr/bin/env python3
"""idle_lanes.py: every worker lane, on every machine: is it working now, and for how long has it not been? Read-only.

  idle_lanes.py                 one line per lane, the idle ones first; the last line counts them
  idle_lanes.py --watch FILE    reads every 2 minutes; ends with one line as soon as there is something to send on: a lane idle for 5 minutes
                                (again every 15), a lane waiting for its own job for 15, a machine or a lane not read. FILE keeps what was told,
                                so the next --watch does not say it again: start it again at once after each line
  idle_lanes.py --history 6     how long each lane waited for its next message over the last 6 hours

Why (the Captain, 25 Dec 2026 about 19:18 AEDT): "see ALL idle lanes and keep them 100% busy". `ListAgents` shows only the sessions of this machine:
that day it showed one idle lane when nine were, all on the other machines.

How it judges, from the lane's own transcript (~/.claude/projects) and its process, on the machine where the lane runs:
  IDLE     its last turn ended and it has no job of its own running: it does nothing until somebody writes to it
  WAITING  its last turn ended, but a command it started still runs; it goes on when that ends. It could do another job meanwhile
  BUSY     in a turn, or one of its agents is
  LIMIT    its last words are the account's usage limit: work sent to it does nothing until the limit resets or the account changes
A lane whose session is gone is GONE. Never shown as busy: a machine that does not answer is NOT READ, and its lanes are named.
In plain English: this only looks. The XO gives lanes their work; send the names there."""
import base64
import json
import os
import subprocess
import sys
import time

# where the lanes run (25 Dec 2026). A lane that moves or is added goes here; `extra` in the output names a lane folder that is not listed.
LANES = {
    "local": {"L1": "sample_project", "L2": "sample_project2", "L3": "sample_project3", "L4": "sample_project4", "L5": "sample_project5", "L6": "sample_project6",
              "L7": "ExampleOrg-deployment", "L8": "ExampleOrg-deployment2", "L9": "ExampleOrg-deployment3"},
    "192.0.2.43": {"L10": "remote-l10", "L13": "remote-l13", "L16": "remote-l16", "L19": "remote-l19"},
    "192.0.2.138": {"L11": "remote-l11", "L12": "remote-l12", "L14": "remote-l14", "L15": "remote-l15", "L17": "remote-l17", "L18": "remote-l18",
                  "L20": "remote-l20", "L21": "remote-l21"},   # one machine on node_b since 25 Dec 2026; 192.0.2.130 is off and kept
}
IDLE_MIN, WAIT_MIN, AGAIN_MIN, EVERY_S = 5, 15, 15, 120
LIMIT_AGAIN_MIN = 360        # a lane at its limit is told once, then every 6 hours: nobody can give it work

PROBE = r'''
import calendar, glob, json, os, sys, time
now = time.time(); hours = float(sys.argv[1]); out = {}
procs = {}
kids = {}
for p in glob.glob("/proc/[0-9]*"):
    try:
        comm = open(p + "/comm").read().strip(); ppid = int(open(p + "/stat").read().rsplit(")", 1)[1].split()[1]); pid = int(p[6:])
        if comm in ("bash", "sh", "zsh"): kids[ppid] = kids.get(ppid, 0) + 1
        if comm == "claude" or "/claude/versions/" in os.readlink(p + "/exe"): procs.setdefault(os.path.basename(os.readlink(p + "/cwd")), []).append(pid)
    except (OSError, ValueError, IndexError): pass
for d in glob.glob(os.path.expanduser("~/.claude/projects/*")):
    fs = [f for f in glob.glob(d + "/*.jsonl")]
    if not fs: continue
    f = max(fs, key=os.path.getmtime); name = d.rsplit("-src-", 1)[-1]
    if name not in procs: continue
    E = []; size = os.path.getsize(f)
    with open(f, "rb") as h:
        if hours == 0 and size > 3000000: h.seek(size - 3000000); h.readline()
        for l in h:
            try: j = json.loads(l)
            except ValueError: continue
            if j.get("isSidechain") or j.get("type") not in ("user", "assistant") or not j.get("timestamp"): continue
            t = calendar.timegm(time.strptime(j["timestamp"][:19], "%Y-%m-%dT%H:%M:%S")); m = j.get("message") or {}; c = m.get("content") or ""
            s = c if isinstance(c, str) else " ".join(b.get("text", "") for b in c if b.get("type") == "text")
            if hours and t < now - hours * 3600: continue
            E.append((t, j["type"], m.get("stop_reason"), s.strip()))
    if not E: out[name] = {"state": "UNREAD", "min": 0, "said": ""}; continue
    said = [s for _t, k, _r, s in E if k == "assistant" and s]
    ended = E[-1][1] == "assistant" and E[-1][2] in ("end_turn", "stop_sequence")
    agents = [a for a in glob.glob(f[:-6] + "/subagents/*.jsonl") + glob.glob(f[:-6] + "/subagents/*/*.jsonl") if now - os.path.getmtime(a) < 180]
    job = any(kids.get(p) for p in procs[name])
    w = [(b[0] - a[0]) / 60 for a, b in zip(E, E[1:]) if a[1] == "assistant" and a[2] == "end_turn" and b[1] == "user" and not b[3].startswith("<task-notification") and b[0] - a[0] > 60]
    last = ([s for _t, k, _r, s in E if k == "assistant"] or [""])[-1].lower().replace("\u2019", "'")     # a tool call after the limit has no text: it works again
    limit = last.startswith("you've hit your") and "limit" in last[:60]
    out[name] = {"state": "LIMIT" if limit else "BUSY" if not ended or agents else "WAITING" if job else "IDLE", "min": round((now - E[-1][0]) / 60), "said": " ".join(said[-1].split())[:160] if said else "", "waits": [round(x) for x in w]}
print("LANES " + json.dumps({"lanes": out, "running": sorted(procs)}))
'''


def ask(host, hours=0):
    """the machine's answer, or None when it gave none"""
    cmd = f"echo {base64.b64encode(PROBE.encode()).decode()} | base64 -d | python3 -I - {hours}"
    argv = ["bash", "-c", cmd] if host == "local" else ["ssh", "-n", "-i", os.path.expanduser("~/.review-disabled/identity-unavailable"), "-o", "IdentitiesOnly=yes",
                                                       "-o", "BatchMode=yes", "-o", "ConnectTimeout=10", f"developer@{host}", cmd]
    try:
        r = subprocess.run(argv, capture_output=True, text=True, timeout=90)
    except subprocess.TimeoutExpired:
        return None
    got = [l for l in r.stdout.splitlines() if l.startswith("LANES ")]
    return json.loads(got[-1][6:]) if r.returncode == 0 and got else None


def read(hours=0, asker=ask):
    """[(lane, folder, host, state, minutes, last words, waits)]"""
    rows = []
    for host, lanes in LANES.items():
        a = asker(host, hours)
        for lane, folder in lanes.items():
            if a is None:
                rows.append((lane, folder, host, "NOT READ", 0, "the machine did not answer", []))
                continue
            x = a["lanes"].get(folder)
            if x is None:
                x = {"state": "GONE" if folder not in a["running"] else "UNREAD", "min": 0, "said": "no session runs in its folder" if folder not in a["running"] else ""}
            rows.append((lane, folder, host, x["state"], x["min"], x["said"], x.get("waits", [])))
        for f in (a or {"running": []})["running"]:
            if f.startswith("remote-l") and f not in lanes.values():
                rows.append((f, f, host, "extra", 0, "a lane folder that LANES does not list", []))
    order = {s: i for i, s in enumerate(("NOT READ", "GONE", "UNREAD", "extra", "IDLE", "LIMIT", "WAITING", "BUSY"))}
    return sorted(rows, key=lambda r: (order[r[3]], -r[4]))


def due(rows, told, now):
    """the rows worth a message now; `told` is {lane: (state, when)} and is updated"""
    out = []
    for r in rows:
        lane, state, mins = r[0], r[3], r[4]
        want = state in ("NOT READ", "GONE", "UNREAD", "extra", "LIMIT") or (state == "IDLE" and mins >= IDLE_MIN) or (state == "WAITING" and mins >= WAIT_MIN)
        if not want:
            told.pop(lane, None)
        elif lane not in told or told[lane][0] != state or now - told[lane][1] >= (LIMIT_AGAIN_MIN if state == "LIMIT" else AGAIN_MIN) * 60:
            told[lane] = (state, now)
            out.append(r)
    return out


def line(r):
    return f"{r[0]:4} {r[3]:8} {r[4]:4} min  {r[2]:10} {r[5]}"


def tally(rows):
    n = lambda *s: sum(r[3] in s for r in rows)
    return f"IDLE-LANES {time.strftime('%H:%M', time.localtime())}: idle {n('IDLE')}, at the usage limit {n('LIMIT')}, waiting {n('WAITING')}, busy {n('BUSY')}, not read or gone {n('NOT READ', 'GONE', 'UNREAD')}, of {len(rows)}"


def main(argv):
    if argv[:1] == ["--history"]:
        rows = read(float(argv[1]))
        for r in sorted(rows, key=lambda r: -sum(r[6])):
            print(f"{r[0]:4} waited {sum(r[6]):4} min in {len(r[6]):2} waits, longest {max(r[6] or [0]):3}; now {r[3]} {r[4]} min")
        print(f"IDLE-HISTORY {argv[1]} h: {sum(sum(r[6]) for r in rows)} lane-minutes waited, of {round(float(argv[1]) * 60 * len(rows))}")
        return
    if argv[:1] == ["--watch"]:
        try:
            with open(argv[1]) as f:
                told = {k: tuple(v) for k, v in json.load(f).items()}
        except (OSError, ValueError):
            told = {}
        while True:
            rows = read()
            new = due(rows, told, time.time())
            with open(argv[1], "w") as f:
                json.dump(told, f)
            if new:
                print(tally(rows) + " | " + " ; ".join(f"{r[0]} {r[3]} {r[4]} min" for r in new), flush=True)
                return
            time.sleep(EVERY_S)
    rows = read()
    print("\n".join(line(r) for r in rows))
    print(tally(rows))


if __name__ == "__main__":
    main(sys.argv[1:])
