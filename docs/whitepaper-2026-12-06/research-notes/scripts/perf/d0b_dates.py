#!/usr/bin/env python3
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lib import *
anchor, merge, launch = load_anchors()
for path in ("/var/tmp/example-lane/rr/automerge-l9.log", "/var/tmp/lane-nine/union/chain.log", "/var/tmp/lane-nine/union/chain-main.log", "/var/tmp/example-lane/rr/automerge.log"):
    dl, dis = dated_lines_anchored(path, anchor)
    na = sum(1 for _, l in dl if anchor(l)); bad = sum(1 for dt, l in dl if anchor(l) and abs((anchor(l) - dt).total_seconds()) > 900)
    print(os.path.basename(path), len(dl), dl[0][0].isoformat(), dl[-1][0].isoformat(), "anchors", na, "bad", bad, "fwd/back disagree", dis, "days", len({d.date() for d, _ in dl}))
