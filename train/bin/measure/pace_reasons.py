#!/usr/bin/env python3
"""pace_reasons.py <from HH:MM> <to HH:MM> [YYYY-MM-DD]: what the live picker answered in a window, by reason. Read-only.

From the kept copies of the picker's ledger (~/train-v3/ledger-arch/led-HHMMSS.gz, one every 20 s). The copies overlap
(each holds the picker's recent lines), so they are STITCHED into one sequence: each copy contributes the lines after the
longest overlap with what is already held. Lines are then counted by the epoch they carry.

Counted: starts (pick lines); whole-call holds "HOLD: PACE" split by why every host was refused (start gap only; charges
over the hold on at least one host and the gap on none; both kinds); holds at the cap on full test-suite rows; holds at the
load hold; "WAIT" lines (logged at most once a minute per waiter: a floor, not a count of WAIT answers); and the partial
"PACE: host(...)" lines, where one host was refused and the call went on with the other.
Made for the before-and-after of lane 6's ledger fix (7 Dec): after it every start is charged for its full 300 s, so the
"charges over the hold" lines are the ones expected to move."""
import calendar
import collections
import glob
import gzip
import os
import re
import sys
import time

ARCH = os.environ.get("SCHED_V3_LEDGER_ARCH", os.path.expanduser("~/train-v3/ledger-arch"))


def stitch(files):
    seq = []
    for fn in files:
        try:
            lines = [l for l in gzip.open(fn, "rt", errors="replace").read().split("\n") if l]
        except OSError:
            continue
        if not seq:
            seq = lines
            continue
        # the longest k such that the last k lines held equal the first k lines of this copy... the copy may also have
        # lost its oldest lines (the picker's cut), so look for where the tail of what is held starts inside the copy
        tail = seq[-400:]
        best = 0
        for k in range(min(len(tail), len(lines)), 0, -1):
            if tail[-k:] == lines[:k]:
                best = k
                break
        if best == 0:           # the copy starts later than our tail ends, or its head was cut inside our tail: find the last held line in it
            last = seq[-1]
            idx = [i for i, l in enumerate(lines) if l == last]
            placed = False
            for i in reversed(idx):
                j = min(i + 1, len(seq), 50)
                if lines[i + 1 - j:i + 1] == seq[-j:]:
                    seq += lines[i + 1:]
                    placed = True
                    break
            if not placed:
                seq += ["# 0 STITCH-GAP (no overlap between two ledger copies: lines may be missing here)"] + lines
        else:
            seq += lines[best:]
    return seq


def classify(seq, t0, t1):
    c = collections.Counter()
    for l in seq:
        if "STITCH-GAP" in l:
            c["stitch gaps"] += 1
            continue
        m = re.match(r"^([a-z0-9]{1,2}) (\d{10})$", l)
        if m:
            if t0 <= int(m.group(2)) < t1:
                c["starts (pick lines)"] += 1
            continue
        m = re.match(r"^# (\d{10}) (.*)$", l)
        if not m or not (t0 <= int(m.group(1)) < t1):
            continue
        x = m.group(2)
        if x.startswith("HOLD: PACE:"):
            hosts = re.findall(r"(interim\d)\(([^()]*(?:\([^()]*\)[^()]*)*)\)", x)
            gap = any("start(s) in the last" in w for _, w in hosts)
            chg = any("over hold" in w for _, w in hosts)
            c["HOLD: PACE, every host inside its start gap (no charge clause)" if gap and not chg else
              "HOLD: PACE, charges over the hold on a host and no start-gap clause" if chg and not gap else
              "HOLD: PACE, both kinds of clause" if gap and chg else "HOLD: PACE, other wording"] += 1
            for _, w in hosts:
                if "over hold" in w:
                    c["  host clauses 'load5 + charges over hold' inside HOLD: PACE lines"] += 1
        elif x.startswith("HOLD: TL-CAP"):
            c["HOLD: at the cap on full test-suite rows"] += 1
        elif x.startswith("HOLD: LOAD-HOLD"):
            c["HOLD: every host over the load hold"] += 1
        elif x.startswith("WAIT:"):
            c["WAIT lines logged (at most one a minute per waiter)"] += 1
        elif x.startswith("PACE:"):
            c["partial PACE lines (one host refused, the call went on)"] += 1
            if "over hold" in x:
                c["  of which the host was refused for charges over the hold"] += 1
        elif x.startswith("CHARGE "):
            c["CHARGE lines"] += 1
    return c


def main():
    if len(sys.argv) < 3:
        print(__doc__)
        return 2
    day = sys.argv[3] if len(sys.argv) > 3 else time.strftime("%Y-%m-%d", time.gmtime())
    y, mo, d = (int(v) for v in day.split("-"))
    ep = lambda s: calendar.timegm((y, mo, d, int(s[:2]), int(s[3:5]), 0))
    t0, t1 = ep(sys.argv[1]), ep(sys.argv[2])
    lo, hi = time.strftime("%H%M%S", time.gmtime(t0 - 420)), time.strftime("%H%M%S", time.gmtime(t1 + 60))
    files = [f for f in sorted(glob.glob(os.path.join(ARCH, "led-*.gz"))) if lo <= os.path.basename(f)[4:10] <= hi]
    seq = stitch(files)
    c = classify(seq, t0, t1)
    mins = (t1 - t0) / 60.0
    print(f"picker answers {sys.argv[1]}Z to {sys.argv[2]}Z on {day} ({mins:.0f} min), from {len(files)} ledger copies stitched to {len(seq)} lines")
    for k, v in sorted(c.items(), key=lambda kv: (kv[0].startswith("  "), -kv[1]) if not kv[0].startswith("  ") else (True, 0)):
        print(f"  {v:6d}  ({v / mins:6.2f} a minute)  {k.strip() if not k.startswith('  ') else '   ' + k.strip()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
