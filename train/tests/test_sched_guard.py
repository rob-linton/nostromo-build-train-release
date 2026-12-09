#!/usr/bin/env python3
"""Tests for schedstate (who decides, stalled or not) and the guard's trip. No live file is touched."""
import os, sys, tempfile, time
# The guard emits its trip event through trainlib, whose event log and store live under TRAIN_V3_STATE. Set it BEFORE
# anything imports trainlib: on 6 Dec this file ran without it and wrote 11 made-up "sched.guard.tripped" events into
# the live event log (~/train-v3/events/2026-12-06.jsonl; moved out to 2026-12-06.test-leak.jsonl the same evening).
_STATE = tempfile.mkdtemp(prefix="sched-guard-test.")
os.environ["TRAIN_V3_STATE"] = _STATE
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "lib"))
import schedstate as S

ok_n = bad_n = 0


def ok(name, cond):
    global ok_n, bad_n
    if cond:
        ok_n += 1; print("PASS", name)
    else:
        bad_n += 1; print("FAIL", name)


def mk(now, flag_age=None, shadow=False, picks=(), hold="90"):
    d = tempfile.mkdtemp()
    if flag_age is not None:
        p = os.path.join(d, S.FLAG); open(p, "w").close(); os.utime(p, (now - flag_age, now - flag_age))
    if shadow:
        open(os.path.join(d, S.SHADOW), "w").close()
    with open(os.path.join(d, "slotpick-recent.txt"), "w") as fh:
        fh.write("# 1796530000 HOLD: PACE: x\n")
        for age in picks:
            fh.write(f"b {int(now - age)}\n")
    if hold is not None:
        open(os.path.join(d, "LOAD-HOLD"), "w").write(hold + "\n")
    return d


now = 1796540000
H = lambda l1, l2, age=30, reach=1: [dict(host="worker_a", load5=l1, updated_at=now - age, reachable=reach),
                                      dict(host="worker_b", load5=l2, updated_at=now - age, reachable=reach)]
f = lambda d: S.facts(d, now, shadow_log=os.path.join(d, "shadow.jsonl"))

d = mk(now); ok("no flag: bash decides", f(d)["mode"] == "bash")
d = mk(now, shadow=True); ok("shadow file only: shadow", f(d)["mode"] == "shadow")
d = mk(now, flag_age=5, shadow=True); ok("flag present wins over shadow: v3", f(d)["mode"] == "v3")
d = mk(now, flag_age=3600, picks=(900, 700)); s = f(d)
ok("last pick read from the ledger", s["last_pick"] == now - 700)
ok("STALLED: v3 for an hour, last start 700 s ago, 40 waiting, a host at 50 under hold 90", bool(S.stalled(s, H(50, 85), 40, now)))
ok("the reason names the host with room", "worker_a" in S.stalled(s, H(50, 85), 40, now))
ok("not stalled: bash is deciding (same facts, no flag)", S.stalled(f(mk(now, picks=(900, 700))), H(50, 85), 40, now) is None)
ok("not stalled: a row started 5 min ago", S.stalled(f(mk(now, flag_age=3600, picks=(300,))), H(50, 85), 40, now) is None)
ok("not stalled: the engine has been on for only 5 min", S.stalled(f(mk(now, flag_age=300, picks=(3000,))), H(50, 85), 40, now) is None)
ok("not stalled: both hosts within 20 of the hold (a real load hold)", S.stalled(s, H(75, 85), 40, now) is None)
ok("not stalled: nothing much waiting (3 launches)", S.stalled(s, H(50, 85), 3, now) is None)
ok("not stalled: waiting count unknown", S.stalled(s, H(50, 85), None, now) is None)
ok("not stalled: host readings are 10 min old", S.stalled(s, H(50, 85, age=600), 40, now) is None)
ok("not stalled: the host with room is unreachable", S.stalled(s, [dict(host="worker_a", load5=50, updated_at=now - 30, reachable=0), dict(host="worker_b", load5=85, updated_at=now - 30, reachable=1)], 40, now) is None)
ok("no pick ever in the ledger: the clock starts at switch-on", bool(S.stalled(f(mk(now, flag_age=3600)), H(50, 85), 40, now)))
d = mk(now, flag_age=3600, hold=None); ok("LOAD-HOLD unreadable: 90 assumed", f(d)["load_hold"] == 90.0)
d = mk(now, flag_age=3600, hold="70"); ok("hold 70: a host at 55 is not clear room (within 20)", S.stalled(f(d), H(55, 85), 40, now) is None)

d = mk(now, flag_age=3600, picks=(700,)); new = S.trip(d, "test reason", now)
ok("trip: the flag is gone and a tripped copy exists", not os.path.exists(os.path.join(d, S.FLAG)) and new and os.path.exists(os.path.join(d, new)))
ok("trip: reason logged in the fallback log and CHANGES.md", "test reason" in open(os.path.join(d, "sched-v3-fallback.log")).read() and "test reason" in open(os.path.join(d, "CHANGES.md")).read())
ok("trip: CHANGES line carries the exact undo", f"mv rr/{new} rr/{S.FLAG}" in open(os.path.join(d, "CHANGES.md")).read())
ok("trip twice: second is a no-op", S.trip(d, "again", now) is None)
s2 = f(d); ok("after a trip: bash decides, the tripped file is reported", s2["mode"] == "bash" and s2["tripped"] and s2["tripped"][1] == new)
ok("after a trip: the last fallback line is reported", "GUARD-TRIP test reason" in s2["fallback_last"])

d = mk(now, shadow=True)
with open(os.path.join(d, "shadow.jsonl"), "w") as fh:
    fh.write('{"t": %d, "same": true}\n{"t": %d, "same": false, "hint": "l3t1 #1"}\nnot json\n{"t": %d, "same": false}\n' % (now - 10, now - 20, now - 7200))
s3 = f(d); ok("shadow stats: 2 compared in the last hour, 1 different, old and broken lines ignored", (s3["shadow_n"], s3["shadow_diff"]) == (2, 1))
ex = os.path.join(d, "explained.jsonl")
with open(ex, "w") as fh:
    fh.write('{"t": %d, "hint": "l3t1 #1", "class": "ledger-cut"}\nnot json\n{"t": 5, "hint": "other"}\n' % (now - 20))
os.environ["SCHED_V3_SHADOW_EXPLAINED"] = ex
s3x = f(d); ok("shadow stats: a difference recorded as explained is not counted as different, and is counted as explained", (s3x["shadow_n"], s3x["shadow_diff"], s3x["shadow_explained"]) == (2, 0, 1))
os.environ["SCHED_V3_SHADOW_EXPLAINED"] = os.path.join(d, "none.jsonl")
s3y = f(d); ok("shadow stats: with no explained file the difference counts again", (s3y["shadow_diff"], s3y["shadow_explained"]) == (1, 0))

ok("OVERLOAD: v3 deciding and a host at 97.5 of 96", "worker_b" in (S.overloaded(s, H(50, 97.5), now) or ""))
ok("not overload: both hosts at or under 96", S.overloaded(s, H(96.0, 90), now) is None)
ok("not overload: bash is deciding (same loads)", S.overloaded(f(mk(now, picks=(700,))), H(50, 99), now) is None)
ok("not overload: the reading is 10 minutes old", S.overloaded(s, H(50, 99, age=600), now) is None)
ok("overload applies from the first minute the engine is on (no settle time)", bool(S.overloaded(f(mk(now, flag_age=30, picks=(5,))), H(99, 50), now)))

# the guard's round: two consecutive sightings before it acts; dry never acts
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin"))
import sched_guard as G, trainlib as T, sqlite3
d = mk(now, flag_age=3600, picks=(700,)); T.RR = d; G.T.RR = d
st = tempfile.mkdtemp(); c = T.db(os.path.join(st, "s.db")); G.OFF = os.path.join(st, "OFF")
c.executemany("INSERT INTO hosts (host, load5, updated_at, reachable) VALUES (?,?,?,?)", [("worker_a", 50, now - 30, 1), ("worker_b", 85, now - 30, 1)])
# the guard counts rows AT THE PICKER (admission.picker_waiting), never launcher units (8 Dec 22:57Z: 21 arm units waiting at
# the arm lock, no row at the picker, a false stall page)
T.kv_set(c, "admission.launchers_waiting", 40); T.kv_set(c, "admission.picker_waiting", 0); T.kv_set(c, "admission.last_t", now - 30); c.commit()
ok("guard: 40 launcher units and NO row at the picker is not a stall", G.round_(c, {}, now=now) is None)
T.kv_set(c, "admission.picker_waiting", ""); c.commit()
ok("guard: an unknown picker count is not a stall, whatever the unit count", G.round_(c, {}, now=now) is None)
c.execute("DELETE FROM kv WHERE key='admission.picker_waiting'"); c.commit()
ok("guard: no picker count recorded yet (an older recorder still running) is not a stall", G.round_(c, {}, now=now) is None)
T.kv_set(c, "admission.launchers_waiting", 1); T.kv_set(c, "admission.picker_waiting", 15); c.commit()
state = {}
r1 = G.round_(c, state, now=now); ok("guard round 1 (1 launcher unit, 15 rows at the picker): seen once, no action", r1 and r1[0] == "seen-once" and "15 rows waiting at the picker" in r1[1] and os.path.exists(os.path.join(d, S.FLAG)))
r2 = G.round_(c, state, dry=True, now=now + 60); ok("guard round 2 in dry mode: would act, flag kept", r2 and r2[0] == "dry" and os.path.exists(os.path.join(d, S.FLAG)))
open(G.OFF, "w").close(); state = {"seen": 1}
r = G.round_(c, state, now=now + 60); ok("guard with the OFF file: reports, never acts", r and r[0] == "would-trip" and os.path.exists(os.path.join(d, S.FLAG)))
os.remove(G.OFF); state = {"seen": 1}
r = G.round_(c, state, now=now + 60); ok("guard round 2: flag set aside", r and r[0] == "tripped" and not os.path.exists(os.path.join(d, S.FLAG)))
ok("guard: event recorded", c.execute("select count(*) from events where kind='sched.guard.tripped'").fetchone()[0] == 1)
ok("guard after the trip: nothing to do", G.round_(c, {}, now=now + 120) is None)
d = mk(now, flag_age=3600, picks=(700,)); T.RR = d; G.T.RR = d; state = {}
G.round_(c, state, now=now); T.kv_set(c, "admission.picker_waiting", 2); c.commit()
r = G.round_(c, state, now=now + 60); ok("guard: a healthy reading between two sightings resets the count", r is None and state["seen"] == 0 and os.path.exists(os.path.join(d, S.FLAG)))
# the watchdog's rule over the same facts
import watchdog as W
base = dict(now=now, hosts=H(50, 85), launchers_waiting=1, picker_waiting=40, sched_guard_up=True)
v3 = dict(mode="v3", on_since=now - 3600, last_pick=now - 400, load_hold=90.0, tripped=None, shadow_n=0, shadow_diff=0)
ids = lambda f: sorted(a.id for a in W.rule_sched(f))
ok("watchdog: v3 deciding, no start for 400 s, room on a host -> SCHED-V3-STALL (page)", ids(dict(base, sched=v3)) == ["SCHED-V3-STALL"] and W.rule_sched(dict(base, sched=v3))[0].severity == "page")
ok("watchdog: the stall page counts rows at the picker and says so", "40 rows waiting at the picker" in W.rule_sched(dict(base, sched=v3))[0].message)
ok("watchdog: 21 launcher units waiting and no row at the picker -> no stall page (the false page of 8 Dec 22:57Z)", ids(dict(base, launchers_waiting=21, picker_waiting=0, sched=v3)) == [])
ok("watchdog: picker count not known -> no stall page, whatever the unit count", ids(dict(base, launchers_waiting=140, picker_waiting=None, sched=v3)) == [])
ok("watchdog: 4 rows at the picker is under the rule's five", ids(dict(base, picker_waiting=4, sched=v3)) == [])
ok("watchdog: the stall message carries the by-hand command", "mv " in W.rule_sched(dict(base, sched=v3))[0].message)
ok("watchdog: v3 deciding and a start 2 min ago -> nothing", ids(dict(base, sched=dict(v3, last_pick=now - 120))) == [])
ok("watchdog: v3 deciding without its guard -> SCHED-GUARD-DOWN", ids(dict(base, sched_guard_up=False, sched=dict(v3, last_pick=now - 120))) == ["SCHED-GUARD-DOWN"])
ok("watchdog: guard state unknown -> no guard alert", ids(dict(base, sched_guard_up=None, sched=dict(v3, last_pick=now - 120))) == [])
ok("watchdog: bash deciding, guard down -> nothing (the guard matters only with the engine on)", ids(dict(base, sched_guard_up=False, sched=dict(v3, mode="bash"))) == [])
tr = dict(v3, mode="bash", tripped=(now - 600, "SCHED-V3-ON.tripped-x"), fallback_last="GUARD-TRIP why")
ok("watchdog: tripped 10 min ago -> SCHED-V3-TRIPPED (warn) with the reason and the way back", ids(dict(base, sched=tr)) == ["SCHED-V3-TRIPPED"] and "GUARD-TRIP why" in W.rule_sched(dict(base, sched=tr))[0].message and "mv " in W.rule_sched(dict(base, sched=tr))[0].message)
ok("watchdog: tripped two days ago -> quiet", ids(dict(base, sched=dict(tr, tripped=(now - 2 * 86400, "x")))) == [])
ok("watchdog: switched on again after a trip -> the old trip is quiet", ids(dict(base, sched=dict(v3, last_pick=now - 60, tripped=(now - 600, "x")))) == [])
ok("watchdog: shadow differences -> info", ids(dict(base, sched=dict(v3, mode="shadow", shadow_n=40, shadow_diff=3))) == ["SCHED-V3-SHADOW-DIFF"])
trip = dict(v3, mode="bash", tripped=(now - 600, "SCHED-V3-ON.tripped-20261207T010000Z"))
m1 = [a for a in W.rule_sched(dict(base, sched=dict(trip, fallback_last="20261207T010000Z exit=0 reason=its answer 'b' is not one this picker gives to this call hint=x")))]
ok("watchdog: a trip for an out-of-list slot names the control-file cause and how to re-arm", len(m1) == 1 and m1[0].id == "SCHED-V3-TRIPPED" and "SLOT-EXCLUSIVE" in m1[0].message and "putting the flag back may be all it needs" in m1[0].message and "mv " in m1[0].message)
m2 = [a for a in W.rule_sched(dict(base, sched=dict(trip, fallback_last="20261207T010000Z exit=111 reason=SCHED-V3 overload: worker_a load5 97")))]
ok("watchdog: a trip for another reason does not carry that note", len(m2) == 1 and "SLOT-EXCLUSIVE" not in m2[0].message)
ok("watchdog: no sched facts at all -> nothing", ids(dict(base, sched=None)) == [])
# HUNG-ROW known-slow list
import re as _re, tempfile as _tf
ks = os.path.join(_tf.mkdtemp(), "ks"); open(ks, "w").write("# comment\n^l\\dt?bt\\d 150  # self-test du over /tmp\nbad( 10\nnonum x\n")
K = W.known_slow(ks); ok("known-slow file: one good line read, a bad regex and a non-number skipped", len(K) == 1 and K[0][1] == 9000)
flat = [(now - 1200 + i * 60, 301.0, 14) for i in range(21)]
def hf(tag, age, slow): return {"now": now, "rows": [{"tag": tag, "state": "running", "started_at": now - age, "host": "worker_a"}], "row_cpu": {tag: flat}, "known_slow": slow}
base_h = W.hung_rows(hf("l4g62x85499-b8135bf7-2", 2400, K))
ok("control: an ordinary row flat for 20 min is reported hung", len(base_h) == 1)
ok("a known-slow row 40 min into its 150 is NOT reported", W.hung_rows(hf("l5bt85810-0016cb0a-b", 2400, K)) == [])
ok("the same row with no list is reported (the list is what silences it)", len(W.hung_rows(hf("l5bt85810-0016cb0a-b", 2400, []))) == 1)
ok("a known-slow row past its 150 minutes IS reported", len(W.hung_rows(hf("l5bt85810-0016cb0a-b", 9100, K))) == 1)
ok("no known-slow file -> empty list", W.known_slow(ks + ".absent") == [])
# the signer-round rule
L = ["== 2026-12-06T05:27:49Z round 159 ready: 1 2", "#1 aaaa base=main REFUSE", "   G: x", "#2 bbbb base=main SIGN", "== round 159 done in 889 s",
     "== 2026-12-06T05:53:16Z round 160 ready: 1 2", "== round 160 done in 1502 s"]
R = W.signer_rounds(L)
ok("signer rounds parsed: 159 judged 2, 160 judged 0", [(r["n"], r["verdicts"], r["secs"]) for r in R] == [(159, 2, 889), (160, 0, 1502)])
ok("a round with no verdict lines -> SIGNER-ROUND-EMPTY (page)", [a.id for a in W.rule_signer_round({"signer_rounds": R})] == ["SIGNER-ROUND-EMPTY"] and W.rule_signer_round({"signer_rounds": R})[0].severity == "page")
ok("a healthy last round -> nothing (an older empty round is history)", W.rule_signer_round({"signer_rounds": R + W.signer_rounds(["== 2026-12-06T06:45:45Z round 162 ready: 1", "#1 a base=main REFUSE", "== round 162 done in 1210 s"])}) == [])
C = W.signer_rounds(["== 2026-12-06T07:40:00Z round 164 ready: 1 2 3", "#1 a base=main REFUSE", "ROUND-TIMEOUT judged 1 of 3", "== round 164 done in 1500 s"])
ok("a cut round that judged some -> SIGNER-ROUND-CUT (warn) with the counts", [a.id for a in W.rule_signer_round({"signer_rounds": C})] == ["SIGNER-ROUND-CUT"] and "1 of 3" in W.rule_signer_round({"signer_rounds": C})[0].message)
ok("an unfinished round is not judged", W.signer_rounds(["== 2026-12-06T07:16:04Z round 163 ready: 1"]) == [])
ok("the log tail starting mid-round: that fragment is ignored", [r["n"] for r in W.signer_rounds(["#9 x base=main SIGN", "== round 158 done in 5 s"] + L)] == [159, 160])
ok("no rounds read -> nothing", W.rule_signer_round({"signer_rounds": []}) == [])
d = mk(now, flag_age=120, picks=(5,)); T.RR = d; G.T.RR = d
c.execute("UPDATE hosts SET load5=98.2, updated_at=? WHERE host='worker_b'", (now - 20,)); T.kv_set(c, "admission.picker_waiting", 0); c.commit(); state = {}
r1 = G.round_(c, state, now=now); r2 = G.round_(c, state, now=now + 60)
ok("guard: a host above its cores on two rounds sets the engine aside, rows starting or not", r1[0] == "seen-once" and r2[0] == "tripped" and "above its 96 cores" in r2[1] and not os.path.exists(os.path.join(d, S.FLAG)))
ok("every event these tests emitted went under the temp state dir, not ~/train-v3", T.STATE == _STATE and any("sched.guard.tripped" in open(os.path.join(_STATE, "events", f)).read() for f in os.listdir(os.path.join(_STATE, "events"))))
# ---- the sweep of the shadow's waiter-list copies (one install): old copies go, young ones and every other file stay
sw = tempfile.mkdtemp(prefix="sched-guard-sweep.")
def _f(name, age):
    p = os.path.join(sw, name); open(p, "w").write("x\n"); os.utime(p, (now - age, now - age)); return p
old1, old2 = _f("slotpick-waiters.tsv.v3pre.4242", 601), _f("slotpick-waiters.tsv.v3post.4242", 9000)
young = _f("slotpick-waiters.tsv.v3pre.4243", 599)
others = [_f(n, 9000) for n in ("slotpick-waiters.tsv", "slotpick-waiters.tsv.tmp.77", "slotpick-waiters.tsv.v3pre.", "slotpick-waiters.tsv.v3pre.12x",
                                 "slotpick-waiters.tsv.v3pre.12.bak", "slotpick-recent.txt", "x.v3pre.12", "class-members.txt")]
ok("sweep, dry: counts 2 old and 1 young, removes nothing", G.sweep_copies(sw, now, dry=True) == (2, 1) and os.path.exists(old1) and os.path.exists(old2))
ok("sweep: the two copies older than 10 minutes are removed, the younger one is left", G.sweep_copies(sw, now) == (2, 1) and not os.path.exists(old1) and not os.path.exists(old2) and os.path.exists(young))
ok("sweep: the waiter list itself, its temp file, the ledger, a class file and near-miss names are never touched", all(os.path.exists(p) for p in others))
ok("sweep: a second round finds nothing old; a folder that does not exist is no error", G.sweep_copies(sw, now) == (0, 1) and G.sweep_copies(os.path.join(sw, "nope"), now) == (0, 0))
# 9 Dec 2026 01:46Z: worker_a went over its cores on the rows it already ran; the engine had started 2 rows there in ten
# minutes (01:39:00Z, 01:42:55Z) and 11 on worker_b; the guard set the engine aside. The overload clause now asks whether
# the engine was ADDING to the host: three or more starts there in the last ten minutes, from its own decision log.
import json as _json
s = f(mk(now, flag_age=3600, picks=(5,)))
ok("own starts: a host over its cores with 3 engine starts there in ten minutes is an overload", "worker_a" in (S.overloaded(s, H(99, 50), now, starts={"worker_a": 3}) or ""))
ok("own starts: the reason names the count", "3 rows started there by it in the last 10 min" in S.overloaded(s, H(99, 50), now, starts={"worker_a": 3}))
ok("own starts: 2 starts there is not the engine's doing (the 01:46Z trip)", S.overloaded(s, H(99, 50), now, starts={"worker_a": 2, "worker_b": 11}) is None)
ok("own starts: starts on the OTHER host do not count for this one", S.overloaded(s, H(99, 50), now, starts={"worker_b": 9}) is None)
ok("own starts: no starts recorded at all: not the engine's doing", S.overloaded(s, H(99, 50), now, starts={}) is None)
ok("own starts: NOT KNOWN (None): the load alone decides, as before", "worker_a" in (S.overloaded(s, H(99, 50), now, starts=None) or ""))
ok("own starts: two hosts over, only the one the engine fed is named", "worker_b" in S.overloaded(s, H(120, 99), now, starts={"worker_a": 1, "worker_b": 4}) and "worker_a is at" not in S.overloaded(s, H(120, 99), now, starts={"worker_a": 1, "worker_b": 4}))
ok("own starts: a host at 96 exactly is not over, whatever the engine started", S.overloaded(s, H(96.0, 50), now, starts={"worker_a": 9}) is None)
t = S.over_not_own(s, H(99, 50), now, {"worker_a": 2})
ok("not-own line: names the host, the load, the count and 'no trip'", t and "worker_a is at 5-minute load 99" in t and "started 2 row(s) there in the last 10 min (under 3)" in t and "no trip" in t)
ok("not-own line: none when the engine fed the host, when no host is over, when starts are not known, or when bash decides",
   S.over_not_own(s, H(99, 50), now, {"worker_a": 3}) is None and S.over_not_own(s, H(90, 50), now, {}) is None and S.over_not_own(s, H(99, 50), now, None) is None
   and S.over_not_own(f(mk(now, picks=(700,))), H(99, 50), now, {}) is None)
# the guard's own reading of the decision log, and its round
dl = os.path.join(st, "sched-decisions.jsonl"); G.DECISIONS = dl
def dlog(rows, age=5):
    with open(dl, "w") as fh:
        for ago, host, out, rc in rows: fh.write(_json.dumps({"t": now - ago, "host": host, "out": out, "rc": rc, "slot": out if rc == 0 else None}) + "\n")
        fh.write("not json\n")
    os.utime(dl, (now - age, now - age))
dlog([(30, "worker_a", "b", 0), (400, "worker_a", "c", 0), (599, "worker_a", "d", 0), (601, "worker_a", "e", 0), (20, "worker_b", "9", 0), (10, None, "HOLD", 4), (15, "worker_a", "HOLD-FASTPOLL", 4), (12, "worker_a", "", 0)])
ok("own_starts: starts inside ten minutes by host; a start 601 s old, a HOLD, a HOLD-FASTPOLL and an empty answer are not starts", G.own_starts(now) == {"worker_a": 3, "worker_b": 1})
dlog([(30, "worker_a", "b", 0)], age=301); ok("own_starts: a log not written for over 5 minutes is not evidence (None)", G.own_starts(now) is None)
os.remove(dl); ok("own_starts: no log (None)", G.own_starts(now) is None)
d = mk(now, flag_age=3600, picks=(5,)); T.RR = d; G.T.RR = d
c.execute("UPDATE hosts SET load5=99.0, updated_at=? WHERE host='worker_a'", (now - 20,)); c.execute("UPDATE hosts SET load5=50.0, updated_at=? WHERE host='worker_b'", (now - 20,))
T.kv_set(c, "admission.picker_waiting", 0); c.commit()
dlog([(410, "worker_a", "b", 0), (165, "worker_a", "c", 0)] + [(40 * i, "worker_b", "9", 0) for i in range(1, 12)])       # the 01:46Z shape: 2 there, 11 on the other host
state = {}; r1 = G.round_(c, state, now=now); r2 = G.round_(c, state, now=now + 60); r3 = G.round_(c, state, now=now + 120)
ok("guard round, the 01:46Z shape (host over its cores, 2 engine starts there in ten minutes): said once as not the engine's doing, never tripped",
   r1 and r1[0] == "not-own" and "no trip" in r1[1] and r2 is None and r3 is None and os.path.exists(os.path.join(d, S.FLAG)))
dlog([(410, "worker_a", "b", 0), (165, "worker_a", "c", 0), (90, "worker_a", "d", 0)])
state = {}; r1 = G.round_(c, state, now=now); dlog([(410, "worker_a", "b", 0), (165, "worker_a", "c", 0), (90, "worker_a", "d", 0)]); r2 = G.round_(c, state, now=now + 60)
ok("guard round, 3 engine starts there in ten minutes: seen once, then the engine is set aside, and the reason carries the count",
   r1 and r1[0] == "seen-once" and r2 and r2[0] == "tripped" and "rows started there by it" in r2[1] and not os.path.exists(os.path.join(d, S.FLAG)))
d = mk(now, flag_age=3600, picks=(5,)); T.RR = d; G.T.RR = d
if os.path.exists(dl): os.remove(dl)
state = {}; r1 = G.round_(c, state, now=now); r2 = G.round_(c, state, now=now + 60)
ok("guard round, no decision log: the load alone decides (seen once, then set aside), as before the change", r1 and r1[0] == "seen-once" and r2 and r2[0] == "tripped")
print(f"{ok_n} passed, {bad_n} failed"); sys.exit(1 if bad_n else 0)
