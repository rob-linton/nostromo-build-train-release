#!/usr/bin/env python3
"""Check the date reconstruction of the time-only train logs against independent anchors (git merge times, launch records)."""
import sys, re, json, datetime, os, glob
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lib import *
merge = {}   # merge sha -> commit datetime
for f in ("main-log.tsv", "int-log.tsv"):
    for l in open(f"{S}/{f}"):
        p = l.rstrip("\n").split("\t"); merge[p[0]] = iso(p[2]).astimezone(UTC)
launch = {}
for l in open(f"{S}/launch-json-files.tsv"):
    n, t = l.rstrip("\n").split("\t"); launch[n[:-5]] = float(t)
RR = "/var/tmp/example-lane/rr"; U = "/var/tmp/lane-nine/union"
for path in (f"{RR}/automerge.log", f"{RR}/automerge-l9.log", f"{RR}/autocover.log", f"{RR}/main-tip-guard.log", f"{RR}/slot-mover.log",
             f"{U}/chain-main.log", f"{U}/chain.log", "/var/tmp/lane-nine/amrun.log", f"{RR}/yield-governor.log"):
    dl = dated_lines(path)
    bad = n = 0; worst = 0; ex = None
    for dt, l in dl:
        m = re.search(r"AUTOMERGED #\d+ \w+ -> \S+ ([0-9a-f]{40})", l)
        if m and m.group(1) in merge and re.match(r"\d\d:\d\d:\d\dZ AUTOMERGED", l):
            n += 1; d = abs((merge[m.group(1)] - dt).total_seconds())
            if d > 600: bad += 1; ex = ex or (dt, merge[m.group(1)], l[:60])
            worst = max(worst, d)
        m = re.search(r"TAG (\S+)$", l) or re.search(r"-> (cover\S+) DETACHED", l)
        if m and m.group(1) in launch:
            n += 1; d = abs(launch[m.group(1)] - dt.timestamp())
            if d > 900: bad += 1; ex = ex or (dt, datetime.datetime.fromtimestamp(launch[m.group(1)], UTC), l[:60])
            worst = max(worst, d)
    days = sorted({dt.date() for dt, _ in dl})
    print(f"{os.path.basename(path)}: lines {len(dl)}; {dl[0][0]:%Y-%m-%dT%H:%M:%SZ} .. {dl[-1][0]:%Y-%m-%dT%H:%M:%SZ}; days {len(days)}; anchors {n}, off>10-15min {bad}, worst {worst:.0f}s; first bad {ex}")
