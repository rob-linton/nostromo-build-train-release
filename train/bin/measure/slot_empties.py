#!/usr/bin/env python3
"""What the disk janitor did to the slots' build folders, and what the next rows paid. slot_empties.py [hours, default 24]. Read-only.
Whole emptyings (clean-target) and strips of our own crates (strip-target, A296) are counted apart: neither hides the other."""
import bisect
import calendar
import collections
import json
import os
import re
import sqlite3
import statistics as st
import sys
import time

STATE = os.environ.get("TRAIN_V3_STATE") or os.path.expanduser("~/train-v3")
KIND = {"clean-target": "emptied whole", "strip-target": "stripped"}


def events(path, since):
    """{slot: [(epoch, kind)]}, {kind: [freed bytes]}, [locked_ms], Counter of results that did nothing"""
    ev, freed, ms, no = collections.defaultdict(list), collections.defaultdict(list), [], collections.Counter()
    for l in open(path, errors="replace"):
        try:
            j = json.loads(l)
        except ValueError:
            continue
        k = KIND.get(j.get("action")); m = re.search(r"review_lane-([^/]+)/remote-target-l6$", j.get("path") or "")
        if not k or not m:
            continue
        t = calendar.timegm(time.strptime(j["ts"], "%Y-%m-%dT%H:%M:%SZ"))
        if j.get("result") != "deleted":
            no[f"{k}: {j.get('result')}"] += t >= since
            continue
        ev[m[1]].append((t, k))
        if t >= since:
            freed[k].append((j.get("free_after") or 0) - (j.get("free_before") or 0))
            x = ((j.get("evidence") or {}).get("host") or {}).get("locked_ms")
            ms += [x] if k == "stripped" and x is not None else []
    return ev, freed, ms, no


def kind_of(steps):
    L = [x[1] for x in steps]
    return "server" if any(re.search(r"sample_project-api-named|T:api", x) for x in L) else "other rust" if any(re.search(r"named|-lib|reader-", x) for x in L) else "no rust"


def after(rows, ev, since):
    """{(row kind, what its slot was): [minutes]}: the first two rows after an emptying or a strip, against the rest"""
    D, seen = collections.defaultdict(list), collections.defaultdict(list)
    for slot, a, e, steps in rows:
        L = ev.get(slot, []); i = bisect.bisect_left(L, (a, ""))
        n = sum(x > (L[i - 1][0] if i else 0) for x in seen[slot]); seen[slot].append(a)
        if a >= since:
            D[(kind_of(json.loads(steps)), f"1st or 2nd after {L[i - 1][1]}" if i and n < 2 else "warm")].append((e - a) / 60)
    return D


def main(argv):
    now, h = time.time(), float(argv[0]) if argv else 24
    ev, freed, ms, no = events(os.path.join(STATE, "disk-janitor.jsonl"), now - h * 3600)
    for k in KIND.values():
        print(f"{k:14} {len(freed[k]):4} in {h:g} h, {sum(freed[k]) / 1e9:.0f} GB freed")
    if ms:
        print(f"locks held for a strip: median {st.median(ms) / 1000:.1f} s, longest {max(ms) / 1000:.1f} s (brake 5 s)")
    if +no:
        print("did nothing:", dict(+no))
    c = sqlite3.connect(f"file:{STATE}/state.db?mode=ro", uri=True)
    rows = c.execute("select cast(slot as text), coalesce(started_at, launched_at), ended_at, steps from rows where launched_at > ? and state = 'ended' and rc = 0 "
                     "and ended_at is not null and steps is not null order by launched_at", (now - (h + 8) * 3600,)).fetchall()
    for k, v in sorted(after(rows, ev, now - h * 3600).items()):
        print(f"{k[0]:11} {k[1]:30} n {len(v):4}  median {st.median(v):5.1f} min  mean {st.mean(v):5.1f}")


if __name__ == "__main__":
    main(sys.argv[1:])
