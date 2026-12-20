#!/usr/bin/env python3
"""Per-changed-crate clippy rows: how long they take (read-only).

The observer's ruling of 21 Dec 2026 03:52 AEDT brought back `-p` clippy for changed crates until 44 FINAL,
to be dropped again if the median `-p` row passes 10 minutes or it makes one of the three musts wait for a slot.
This prints the first figure from the store: rows ended in the window that ran a `T:clippy-*` step (never
`clippy-workspace`, which is main's tip check and the cut), each row's run time, and the median of the rows
whose every step is clippy (a mixed row's time is mostly its tests, so it is listed but not in the median).

Usage: clippy_p_rows.py [hours]   (default 1). Opens ~/train-v3/state.db read-only.
"""
import json
import os
import sqlite3
import statistics
import sys
import time

LIMIT_MIN = 10.0


def clippy_steps(steps_json):
    try:
        steps = json.loads(steps_json or "[]")
    except ValueError:
        return [], []
    names = [s[1] for s in steps if isinstance(s, list) and len(s) == 2]
    clip = [n for n in names if n.startswith("T:clippy-") and "workspace" not in n]
    return clip, names


def main():
    hours = float(sys.argv[1]) if len(sys.argv) > 1 else 1.0
    db = os.environ.get("TRAIN_V3_STATE", os.path.expanduser("~/train-v3")) + "/state.db"
    con = sqlite3.connect("file:%s?mode=ro" % db, uri=True)
    t0 = time.time() - hours * 3600
    only, mixed = [], []
    for tag, pr, st, en, rc, steps in con.execute(
            "select tag, pr, started_at, ended_at, rc, steps from rows "
            "where ended_at > ? and steps like '%T:clippy-%' order by ended_at", (t0,)):
        clip, names = clippy_steps(steps)
        if not clip or not st or not en:
            continue
        mins = round((en - st) / 60.0, 1)
        (only if len(clip) == len(names) else mixed).append((tag, pr, mins, rc, clip))
    print("CLIPPY -p ROWS (window %g h): %d clippy-only, %d mixed" % (hours, len(only), len(mixed)))
    if only:
        med = statistics.median(m for _, _, m, _, _ in only)
        flag = "OVER the %g-min drop term" % LIMIT_MIN if med > LIMIT_MIN else "under the %g-min drop term" % LIMIT_MIN
        print("   median clippy-only row %.1f min, longest %.1f min: %s" % (med, max(m for _, _, m, _, _ in only), flag))
    else:
        print("   median: no clippy-only row ended in the window")
    for kind, rows in (("only", only), ("mixed", mixed)):
        for tag, pr, mins, rc, clip in rows:
            print("   %-5s %-28s PR %-6s %5.1f min rc=%s %s" % (kind, tag, pr or "-", mins, rc, ",".join(clip)))


if __name__ == "__main__":
    main()
