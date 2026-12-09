#!/usr/bin/env python3
"""rows.py <PR | head commit | tag> [--logs] [--all-heads]: every train row at a change's head, read-only.

Lanes run it themselves instead of waiting for a grade message (the observer and the XO, 9 Dec 2026: two of lane 6's grade
messages, launchers 1477 and 1478, never arrived).

How the rows are found, in this order:
  a commit (7 to 40 hex digits)  rows whose commit starts with it;
  a change number                its head now (the store's changes table), then rows at that head; --all-heads lists
                                 the rows at its earlier heads too;
  anything else                  a row tag ("l2dsg-aa2dd422-x"), or a stem with or without its commit ("l2dsg-aa2dd422",
                                 "l2dsg"): rows with that tag or stem, newest first.
For each row: tag, host and slot, queued, started and ended (UTC), state, and its verdict lines ("== rc=N <label>") as the
store recorded them. With --logs the verdict lines are read again from the row's own log on its build host (one read-only
ssh per host, through /var/tmp/lane-fleet/bh.sh), with the log's DETACHED-END line: the log is the truth, the store a copy.
Also printed: the rows asked for at that head that did NOT launch (rr/placements.log).

Exit 0 when at least one row or placement line was found, 1 when none, 2 on a bad argument or an unreadable store."""
import json
import os
import re
import sqlite3
import subprocess
import sys
import time

STATE = os.environ.get("TRAIN_V3_STATE", os.path.expanduser("~/train-v3"))
RR = os.environ.get("TRAIN_RR", "/var/tmp/example-lane/rr")
BH = os.environ.get("TRAIN_BH", "/var/tmp/lane-fleet/bh.sh")
STOPS = {143, -15, 137, -9}
TAG_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,80}$")
HEX_RE = re.compile(r"^[0-9a-f]{7,40}$")


def hm(t):
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(t)) if t else "-"


def verdict(steps):
    """The row's step results -> (word, lines). green: every step rc 0; red: any step with another rc that is not a stop
    code; stopped: a stop code and no red; none: no step recorded (still running, or ended with no step)."""
    try:
        s = json.loads(steps or "[]")
    except ValueError:
        s = []
    s = [x for x in s if isinstance(x, list) and len(x) >= 2]
    lines = ["== rc=%s %s" % (x[0], x[1]) for x in s]
    if not s:
        return "none", lines
    rcs = [x[0] for x in s]
    if any(isinstance(r, int) and r != 0 and r not in STOPS for r in rcs):
        return "red", lines
    if any(r in STOPS for r in rcs):
        return "stopped", lines
    return ("green" if all(r == 0 for r in rcs) else "unknown"), lines


def find(c, arg, all_heads=False):
    """-> (what was looked up, [row dicts], [head8 strings looked at])"""
    cols = "tag, host, slot, sha8, sha, stem, kind, pr, queued_at, started_at, ended_at, state, rc, steps, secs"
    q = lambda sql, a: [dict(zip(cols.split(", "), r)) for r in c.execute("SELECT %s FROM rows WHERE %s" % (cols, sql), a)]
    if HEX_RE.match(arg):
        h8 = arg[:8]
        rs = [r for r in q("sha8 = ?", (h8,)) if (r["sha"] or r["sha8"] or "").startswith(arg[:len(r["sha"] or "")] if len(arg) > 8 else h8)]
        return "commit %s" % arg, rs, [h8]
    if arg.isdigit():
        pr = int(arg)
        ch = c.execute("SELECT head, state FROM changes WHERE pr = ?", (pr,)).fetchone()
        heads = [(ch[0] or "")[:8]] if ch and ch[0] else []
        if all_heads:
            for (h,) in c.execute("SELECT DISTINCT sha8 FROM rows WHERE pr = ? ORDER BY started_at DESC", (pr,)):
                if h and h not in heads:
                    heads.append(h)
        rs = []
        for h in heads:
            rs += q("sha8 = ?", (h,))
        if not heads:          # a change the store has not seen: its rows by number
            rs = q("pr = ?", (pr,))
        state = ch[1] if ch else "not in the store"
        return "change #%d (%s; head %s)" % (pr, state, heads[0] if heads else "unknown"), rs, heads
    if not TAG_RE.match(arg):
        return None, [], []
    rs = q("tag = ? OR stem = ? OR tag LIKE ?", (arg, arg, arg + "-%"))
    return "row %s" % arg, rs, sorted({r["sha8"] for r in rs if r["sha8"]})


def not_launched(heads, path=None):
    """rr/placements.log lines at those commits that say NOT-LAUNCHED or RULED (the rows asked for and not placed)."""
    out = []
    if not heads:
        return out
    try:
        with open(path or os.path.join(RR, "placements.log"), errors="replace") as fh:
            for line in fh:
                if (" NOT-LAUNCHED " in line or " RULED " in line) and any(("head=" + h) in line for h in heads):
                    out.append(line.rstrip("\n")[:240])
    except OSError as e:
        out.append("(rr/placements.log not read: %s)" % e)
    return out


def host_logs(rows, run=None):
    """Read each row's verdict lines and DETACHED-END line from its own log on its host: one ssh per host. Tags are
    checked against TAG_RE before they reach the remote command. -> {tag: [lines] or None}"""
    run = run or (lambda host, cmd: subprocess.run(["timeout", "90", "bash", BH, host, "run", cmd], capture_output=True,
                                                   text=True, timeout=120).stdout)
    by = {}
    for r in rows:
        if r["host"] and TAG_RE.match(r["tag"] or ""):
            by.setdefault(r["host"], []).append(r["tag"])
    got = {}
    for host, tags in by.items():
        cmd = ("cd ~/review_lane/detached 2>/dev/null || exit 0; for t in %s; do f=$t.log; "
               "if [ -r \"$f\" ]; then grep -h -E '^== rc=|DETACHED-END' \"$f\" | sed \"s/^/$t /\"; else echo \"$t (no log)\"; fi; done"
               % " ".join(tags))
        try:
            out = run(host, cmd)
        except Exception as e:   # noqa: BLE001  a host that cannot be read is said, never guessed
            for t in tags:
                got[t] = ["(log not read: %s)" % type(e).__name__]
            continue
        for t in tags:
            got.setdefault(t, [])
        for line in (out or "").splitlines():
            t, _, rest = line.partition(" ")
            if t in got:
                got[t].append(rest[:200])
    return got


def main(argv):
    args = [a for a in argv if not a.startswith("--")]
    if len(args) != 1:
        print(__doc__.split("\n\n")[0]); return 2
    try:
        c = sqlite3.connect("file:%s?mode=ro" % os.path.join(STATE, "state.db"), uri=True, timeout=30)
        what, rs, heads = find(c, args[0].strip().lower(), "--all-heads" in argv)
    except sqlite3.Error as e:
        print("the store could not be read: %s" % e); return 2
    if what is None:
        print("not a change number, a commit or a row tag: %r" % args[0][:80]); return 2
    rs.sort(key=lambda r: (r["started_at"] or r["queued_at"] or 0), reverse=True)
    logs = host_logs(rs) if "--logs" in argv else {}
    print("%s: %d row(s)%s" % (what, len(rs), "" if not heads else " at " + ", ".join(heads)))
    for r in rs:
        word, lines = verdict(r["steps"])
        print("%-34s %-8s %-3s %s  queued %s  started %s  ended %s  %s%s" % (
            r["tag"], r["host"] or "-", r["slot"] or "-", word.upper(), hm(r["queued_at"]), hm(r["started_at"]),
            hm(r["ended_at"]), r["state"], (" (%d min)" % (r["secs"] // 60)) if r["secs"] else ""))
        for l in (logs.get(r["tag"]) if logs else None) or lines:
            print("    " + l)
    nl = not_launched(heads)
    if nl:
        print("asked for at this head and not launched (rr/placements.log):")
        for l in nl:
            print("    " + l)
    return 0 if rs or nl else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
