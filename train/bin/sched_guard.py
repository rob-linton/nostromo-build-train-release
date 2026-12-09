#!/usr/bin/env python3
"""sched_guard.py [--once] [--dry]: switch the v3 scheduling engine off if it has stopped starting rows.

The hand-over lines in rr/slotpick.sh already set rr/SCHED-V3-ON aside on any engine fault (bad exit code, crash,
timeout, or a pacing file's revert-over passed). This guard covers the two failures the engine cannot report on itself:
one that answers correctly-formed HOLDs for ever (schedstate.stalled) and one that starts too much (schedstate.overloaded:
a host's 5-minute load above its cores). Every 60 s it reads the picker's ledger, the event store's host loads and the
count of waiting launches; when either gives a reason on two consecutive rounds it sets the flag aside (one rename), so the bash picker decides again, and records why
in rr/sched-v3-fallback.log, rr/CHANGES.md and the event log. It never switches the engine ON, and it does nothing when
the flag is absent. Off switch: touch ~/train-v3/SCHED-GUARD-OFF.

One housekeeping duty, done every round whatever the flag says (it changes no decision): the picker of the one install
writes, for each SAMPLED shadow call, two copies of the waiter list beside it (slotpick-waiters.tsv.v3pre.<pid> and
.v3post.<pid>), which the shadow engine reads and removes. The engine also removes any pair older than 10 minutes, but
only when an engine runs: with a shadow engine that is missing, broken, an older version, or killed every time, nothing
would remove them (about 3,600 pairs an hour). This guard removes every copy older than 10 minutes each round, and says
so in its log and the event log when it removed 20 or more in one round (a shadow engine that is not consuming them).
"""
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "lib"))
import trainlib as T      # noqa: E402
import schedstate as S    # noqa: E402

STALL_S = int(os.environ.get("TRAIN_SCHED_STALL_S", "600"))
CORES = float(os.environ.get("TRAIN_SCHED_CORES", "96"))
OFF = os.path.join(T.STATE, "SCHED-GUARD-OFF")


def read(c, now):
    hosts = [dict(host=r["host"], load5=r["load5"], updated_at=r["updated_at"], reachable=r["reachable"])
             for r in c.execute("SELECT host, load5, updated_at, reachable FROM hosts")]
    # rows waiting at the picker (its own waiter list), not launcher units: see collect_admission.py
    pw = T.kv_get(c, "admission.picker_waiting", "")
    lt = int(float(T.kv_get(c, "admission.last_t", "0") or 0))
    waiting = int(pw) if str(pw).isdigit() and now - lt <= 180 else None
    return hosts, waiting


SWEEP_AGE_S = int(os.environ.get("TRAIN_SCHED_SWEEP_AGE_S", "600"))


def sweep_copies(rr=None, now=None, dry=False):
    """Remove the shadow's waiter-list copies older than SWEEP_AGE_S from the picker's folder. Only files named exactly
    slotpick-waiters.tsv.v3pre.<digits> or .v3post.<digits>; nothing else is touched. -> (removed, left younger)."""
    rr = rr or T.RR
    now = time.time() if now is None else now
    removed = left = 0
    try:
        names = os.listdir(rr)
    except OSError:
        return 0, 0
    for n in names:
        for pre in ("slotpick-waiters.tsv.v3pre.", "slotpick-waiters.tsv.v3post."):
            if n.startswith(pre) and n[len(pre):].isdigit():
                p = os.path.join(rr, n)
                try:
                    if now - os.stat(p).st_mtime > SWEEP_AGE_S:
                        if not dry:
                            os.unlink(p)
                        removed += 1
                    else:
                        left += 1
                except OSError:
                    pass
    return removed, left


def round_(c, state, dry=False, now=None):
    now = T.now() if now is None else now
    s = S.facts(T.RR, now)
    hosts, waiting = read(c, now)
    why = S.overloaded(s, hosts, now, cores=CORES) or S.stalled(s, hosts, waiting, now, stall_s=STALL_S)
    if not why:
        state["seen"] = 0
        return None
    state["seen"] = state.get("seen", 0) + 1
    if state["seen"] < 2 or os.path.exists(OFF):
        return ("would-trip" if os.path.exists(OFF) else "seen-once", why)
    if dry:
        return ("dry", why)
    new = S.trip(T.RR, why, now)
    if new:
        T.emit(c, "sched.guard.tripped", "picker", why=why, set_aside=new)
        c.commit()
    state["seen"] = 0
    return ("tripped", why)


def main():
    once, dry = "--once" in sys.argv, "--dry" in sys.argv
    state = {}
    while True:
        try:
            c = T.db()
            swept, left = sweep_copies(dry=dry)
            if swept:
                print(time.strftime("%H:%M:%SZ", time.gmtime()), "swept", swept, "waiter-list copies older than", SWEEP_AGE_S, "s;", left, "younger left", flush=True)
                if swept >= 20 and not dry:
                    T.emit(c, "sched.guard.swept", "picker", removed=swept, left=left)
                    c.commit()
            r = round_(c, state, dry=dry)
            if r:
                print(time.strftime("%H:%M:%SZ", time.gmtime()), *r, flush=True)
            c.close()
        except Exception as e:   # noqa: BLE001  a guard that dies protects nothing: log and go on
            print("sched-guard error:", repr(e), flush=True)
        if once:
            return 0
        time.sleep(60)


if __name__ == "__main__":
    sys.exit(main())
