#!/usr/bin/env python3
"""slotpick-tiebreak.py <table> <state.db> [max_age_s] (L6 23 Dec 2026; observer ruling via the XO). READ-ONLY.
For slotpick.sh's busy-slot tie-break: prints "<slot> <expected_left_s>" for every slot with a running or queued train row
in state.db, plus "* <s>" (a job of unknown kind, age 0) for a busy slot with no row in the DB. The expected left of a slot
= its running job's expected time left at its age + each queued row's expected full run (stem at age 0), from the table
written by slot-expected-left-build.py. Prints NOTHING and exits 2 when the table is missing, unreadable or older than
max_age_s (default 1800, by its built= header, else its mtime): slotpick then keeps today's list order.
"""
import os, re, sqlite3, sys, time
TBL, DB = sys.argv[1], sys.argv[2]; MAXAGE = int(sys.argv[3]) if len(sys.argv) > 3 else 1800
now = int(time.time())


def stem(tag):
    return re.sub(r"[0-9]{4,}", "", tag.split("-")[0])


try:
    lines = open(TBL).read().splitlines()
    m = re.search(r"built=(\d+)", lines[0]) if lines else None
    built = int(m.group(1)) if m else int(os.path.getmtime(TBL))
except OSError as e:
    print(f"TB-NOTABLE {TBL}: {e.strerror}", file=sys.stderr); sys.exit(2)
if now - built > MAXAGE:
    print(f"TB-STALE {TBL}: built {now - built}s ago (> {MAXAGE}s)", file=sys.stderr); sys.exit(2)
T = {}
for l in lines:
    p = l.split("\t")
    if l.startswith("#") or len(p) < 3 or not (p[1].isdigit() and p[2].isdigit()):
        continue
    T[(p[0], int(p[1]))] = int(p[2])
if ("*", 0) not in T:
    print(f"TB-BADTABLE {TBL}: no '*' row", file=sys.stderr); sys.exit(2)


def look(s, age):
    b = min(max(int(age), 0) // 120 * 120, 3600)
    return T.get((s, b), T.get(("*", b), T[("*", 0)]))


el = {}
try:
    c = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    for tag, slot, st in c.execute("select tag, slot, started_at from rows where ended_at is null and state in ('running', 'queued') "
                                   "and host in ('worker_a', 'worker_b') and launched_at > ?", (now - 12 * 3600,)):
        if not slot:
            continue
        el[slot] = el.get(slot, 0) + (look(stem(tag), now - st) if st else look(stem(tag), 0))
except sqlite3.Error as e:
    print(f"TB-NODB {DB}: {e}", file=sys.stderr); sys.exit(2)
print(f"* {look('*', 0)}")
for s in sorted(el):
    print(f"{s} {el[s]}")
