#!/usr/bin/env python3
"""stuck_head.py [minutes] [--recent PATH] [--answers PATH] [--now EPOCH] [--min-span S]: read-only. A STUCK HEAD is a waiter the
ordered picker names as the head ("# <epoch> WAIT: head is <id>|<pid> ..." in rr/slotpick-recent.txt) for at least --min-span
seconds (600) while that head itself got no pick and no HOLD: answer in rr/slotpick-answers.log. A real head refused by pace or
the load hold is answered HOLD: and is not stuck; a head that is answered WAIT:, or never asks, holds every start behind it.

Why (14 Dec 2026, the observer's ask): lane 6's slot-mover probe ("nohint|<pid>", a hintless slotpick call) headed the picker
and took no start; after each critical start the next start belonged to it. Ledger record: head 01:26-01:40Z (pid 746036; cleared
01:40:39Z when L6 stopped the unit). Inferred from launch outputs ("waiting 4800-6888 s" from an enqueue near 23:05Z): the earlier
instance (pid 3721862) headed about 00:25-01:00Z. Found by hand at 01:38Z; this check flags the ledger episode from 01:36Z.
The ledger keeps only about 30-35 min of lines, so an hourly run sees only the last half hour: an every-minute check (the watchdog)
is where it belongs once replayed over a day of record."""
import argparse, collections, re, sys, time

RR = "/var/tmp/example-lane/rr"


def find(recent, answers, t0, t1, min_span=600):
    named = collections.defaultdict(list)          # head id -> [epochs it was named]
    for ln in open(recent, errors="replace"):
        m = re.match(r"# (\d+) WAIT: head is (.+?)\|(\d+) \(class", ln)
        if m and t0 <= int(m.group(1)) < t1: named[m.group(2)].append(int(m.group(1)))
    own = collections.defaultdict(collections.Counter)
    others_picks = []
    for ln in open(answers, errors="replace"):
        p = ln.split()
        if len(p) < 3 or not p[0].isdigit() or not (t0 <= int(p[0]) < t1): continue
        crit = len(p) >= 4 and p[-2] == "CRIT"; h = " ".join(p[1:-2] if crit else p[1:-1]); w = p[-1]
        pick = not w.endswith(":") and w not in ("PAUSED", "NONE")
        own[h]["PICK" if pick else w] += 1
        if pick: others_picks.append((int(p[0]), h))
    out = []
    for hid, ts in named.items():
        a, b = min(ts), max(ts)
        if b - a < min_span: continue
        o = own.get(hid, collections.Counter())
        if o["PICK"] or o["HOLD:"]: continue
        n_other = sum(1 for t, h in others_picks if a <= t <= b and h != hid)
        out.append({"head": hid, "first": a, "last": b, "named": len(ts), "own": dict(o), "others_picks": n_other})
    return out


def main(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument("minutes", nargs="?", type=float, default=30)
    ap.add_argument("--recent", default=f"{RR}/slotpick-recent.txt")
    ap.add_argument("--answers", default=f"{RR}/slotpick-answers.log")
    ap.add_argument("--now", type=int, default=None)
    ap.add_argument("--min-span", type=int, default=600)
    a = ap.parse_args(argv)
    t1 = a.now or int(time.time()); t0 = int(t1 - a.minutes * 60)
    st = find(a.recent, a.answers, t0, t1, a.min_span)
    for s in st:
        print("STUCK HEAD: %s named head %d times %s-%s (%d min); its own answers %s, 0 picks; %d picks went to others meanwhile" % (
            s["head"], s["named"], time.strftime("%H:%MZ", time.gmtime(s["first"])), time.strftime("%H:%MZ", time.gmtime(s["last"])),
            (s["last"] - s["first"]) // 60, s["own"] or "none", s["others_picks"]))
    if not st: print("stuck head: none (no head named %d+ min without a pick or a HOLD of its own)" % (a.min_span // 60))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
