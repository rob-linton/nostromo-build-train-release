#!/usr/bin/env python3
"""slotfree.py <slot> : a hand row's named slot when it is free, else the warmest free one (optimiser, 26 Dec 2026).

lrs() in the hand launch scripts takes the slot that was typed and starts the row there, also when another row runs in it: the row
then waits behind it. 26 Dec, to 09:40 AEDT: 15 rows, 5.2 hours of waiting, with 6 to 20 slots free.

Taken = a running or queued row in state.db, a launch record or a pick of the last 3 minutes, or a slot this helper gave in that time.
The slots and how warm they are come from the picker's own last line ("of queue/deps l=1/13802 ...": waiting and compiled parts).
It prints one slot, always: any doubt (no database, no ledger, nothing free) prints the slot that was asked for, as before.
It writes only its own list, never the picker's ledger, so the pacing of the other rows is unchanged. L6_SLOT_KEEP=1 keeps the slot.
"""
import fcntl, json, os, re, sqlite3, sys, time
from pathlib import Path

RR = Path(os.environ.get("SLOTFREE_RR", "/var/tmp/example-lane/rr"))
DB = os.environ.get("SLOTFREE_DB", os.path.expanduser("~/train-v3/state.db"))
RECENT_S = 180
LEAVE = 3   # The picker sees a hand row only when it stands on the host, about 5 s later. 26 Dec 10:25 AEDT both chose slot 3, the warmest: a row waited 20 min


def taken(now):
    t = {}
    c = sqlite3.connect(f"file:{DB}?mode=ro", uri=True, timeout=5)
    for slot, tag in c.execute("select slot, tag from rows where host='worker_b' and state in ('running','queued','waiting')"):
        t[slot] = tag
    for p in (RR / "launch").glob("*.json"):
        try:
            if now - p.stat().st_mtime < RECENT_S:
                j = json.loads(p.read_text()); t.setdefault(j["slot"], j["tag"])
        except (OSError, ValueError, KeyError):
            pass
    return t


def ledger(now):
    """(slots with a pick just now, {slot: (held at the picker's last look, -parts compiled)}) from the picker's ledger."""
    lines = (RR / "slotpick-recent.txt").read_text(errors="replace").splitlines()[-400:]
    picks, back, warm = [], set(), {}
    for l in lines:
        if m := re.match(r"^(\w+) (\d{10})$", l):
            picks.append((m[1], int(m[2])))
        elif m := re.match(r"^# \d{10} UNPICK (\w+) (\d{10})", l):
            back.add((m[1], int(m[2])))
        elif " of queue/deps " in l:
            warm = {a: (int(q) > 0, -int(d)) for a, q, d in re.findall(r"\b(\w+)=(\d+)/(\d+)", l.split(" of queue/deps ", 1)[1])}
    return {s for s, e in picks if now - e < RECENT_S and (s, e) not in back}, warm


def choose(want, now):
    with open(RR / "slotfree-given.tsv", "a+") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        f.seek(0)
        given = [l.split("\t") for l in f.read().splitlines()]
        given = [g for g in given if len(g) == 2 and g[1].isdigit() and now - int(g[1]) < RECENT_S]
        busy = taken(now); picked, warm = ledger(now)
        used = set(busy) | picked | {g[0] for g in given}
        got = want
        if want in used:
            free = sorted((s for s in warm if s not in used), key=warm.get)      # empty at the picker's last look first, then warmest
            if free:
                got = free[LEAVE if len(free) >= 2 * LEAVE + 2 else 0]           # the picker takes the warmest: leave it those (see LEAVE)
                print(f"SLOT-MOVED {want} -> {got}: {busy.get(want, 'just given to another row')} is in {want}", file=sys.stderr)
        given.append([got, str(int(now))])
        f.seek(0); f.truncate(); f.write("".join("\t".join(g) + "\n" for g in given))
        return got


def main():
    want = sys.argv[1]
    if os.environ.get("L6_SLOT_KEEP") != "1":
        try:
            want = choose(want, time.time())
        except Exception as e:                      # the row starts where it was asked to, as before this helper
            print(f"SLOTFREE: {type(e).__name__}: {e}; slot {want} kept", file=sys.stderr)
    print(want)


if __name__ == "__main__":
    main()
