#!/usr/bin/env python3
"""host_busy.py [minutes]: how busy the build machine's processors are, from the load sampler's minute lines (~/train-v3/load-spikes.log). Read only.

A free slot is not a free processor (the XO and lane 6, 26 Dec 2026 18:01 AEDT: 25 slots free, processors at 100%, more rows ordered because of the slots).
Measured 24 to 26 Dec on the 96 processors: finished rows an hour hardly grow over 28 to 31 server rows at once (about 42 rows in all, 83% busy):
91 an hour there, 77 to 96 above it (96 from two half hours only), while each row takes longer. A record, not a trial. So from FULL percent on, more rows add nothing."""
import calendar
import os
import re
import sys
import time

LOG = os.path.expanduser("~/train-v3/load-spikes.log")
FULL = 90
LINE = re.compile(r"\0*(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ) (\S+) LOAD ([\d.]+) .*?CPU busy=(\d+)%")


def busy(now, minutes=60, host="worker_b", path=LOG):
    """(percent busy now: the newest reading, on average over `minutes`, readings) or None when nothing was read in the last 5 minutes"""
    try:
        with open(path, "rb") as f:
            f.seek(0, 2)
            f.seek(max(0, f.tell() - 2000 * (minutes + 10) * 2))
            text = f.read().decode("utf-8", "replace")
    except OSError:
        return None
    v = []
    for m in filter(None, map(LINE.match, text.split("\n"))):
        t = calendar.timegm(time.strptime(m[1], "%Y-%m-%dT%H:%M:%SZ"))
        if m[2] == host and now - minutes * 60 <= t <= now + 60:
            v.append((t, int(m[4])))
    if not v or v[-1][0] < now - 300:
        return None
    return v[-1][1], sum(x[1] for x in v) / len(v), len(v)


def say(b):
    return "processors not read" if b is None else f"processors {b[0]}% busy now, {b[1]:.0f}% on average" + (" = FULL, more rows add nothing" if b[1] >= FULL else "")


if __name__ == "__main__":
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 60
    print(say(busy(time.time(), n)), f"(last {n} min)")
