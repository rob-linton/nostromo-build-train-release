#!/usr/bin/env python3
"""test_collectors.py: fixture tests for the plugin collectors and report.py. Plain python3; prints PASS/FAIL per case and
exits non-zero on any FAIL. Never reads a live file: every path is pointed at a temp folder before a collector runs.

usage: python3 train/tests/test_collectors.py
"""
import calendar
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = tempfile.mkdtemp(prefix="train-v3-test-")
os.environ["TRAIN_V3_STATE"] = os.path.join(ROOT, "state-import")
os.environ["TRAIN_RR"] = os.path.join(ROOT, "no-rr")          # nothing here may default to a live path
os.environ["TRAIN_STAGE89"] = os.path.join(ROOT, "no-stage89")
for k in list(os.environ):
    if k.startswith(("TRAIN_MERGE_", "TRAIN_QUEUE_", "TRAIN_HOLD_", "TRAIN_SIGNER_", "TRAIN_UNION_", "TRAIN_AMRUN_")):
        del os.environ[k]
sys.path.insert(0, os.path.join(HERE, "..", "lib"))
sys.path.insert(0, os.path.join(HERE, "..", "bin"))
import trainlib as T            # noqa: E402
import tailer                   # noqa: E402
import collect_merge as CM      # noqa: E402
import collect_signer as CS     # noqa: E402
import collect_queues as CQ     # noqa: E402
import collect_unions as CU     # noqa: E402
import collect_loops as CL      # noqa: E402

CQ.SETTLE = 0
RESULTS = []
H1, H2, H3 = "a" * 40, "b" * 40, "c" * 40
SHA = "9d570c945c765a2b2c5a5339a0c9f88d151556b8"
TREE = "7a13b9820308ea228d0b625321ff5467a01756df"


def ts(s):
    return calendar.timegm(time.strptime(s, "%Y-%m-%dT%H:%M:%SZ"))


class Box:
    """A fresh state store and fixture folder for one case."""

    def __init__(self, name):
        self.d = os.path.join(ROOT, name)
        os.makedirs(self.d)
        T.STATE = os.path.join(self.d, "state")
        self.c = T.db()

    def path(self, name):
        return os.path.join(self.d, name)

    def write(self, name, text, mode="w", mtime=None):
        p = self.path(name)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, mode) as f:
            f.write(text)
        if mtime is not None:
            os.utime(p, (mtime, mtime))
        return p

    def events(self, kind=None):
        rows = self.c.execute("SELECT t, kind, subject, data FROM events " + ("WHERE kind=? " if kind else "") + "ORDER BY id",
                              (kind,) if kind else ()).fetchall()
        out = []
        for r in rows:
            d = json.loads(r["data"])
            d.update(t=r["t"], kind=r["kind"], subject=r["subject"])
            out.append(d)
        return out

    def run(self, mod, now):
        mod.collect(self.c, {"now": now})
        self.c.commit()


def case(fn):
    try:
        fn()
        RESULTS.append((fn.__name__, True, ""))
        print(f"PASS {fn.__name__}")
    except Exception as e:   # noqa: BLE001
        RESULTS.append((fn.__name__, False, str(e)))
        tb = traceback.extract_tb(sys.exc_info()[2])[-1]
        print(f"FAIL {fn.__name__}: {type(e).__name__}: {e} (line {tb.lineno})")


def eq(a, b, what=""):
    if a != b:
        raise AssertionError(f"{what}: got {a!r}, want {b!r}")


def merge_box(name):
    b = Box(name)
    CM.LOGS = (("main", b.path("automerge.log"), "merge.main"), ("int", b.path("automerge-l9.log"), "merge.int"))
    CM.QUEUE_FILES = (b.path("q-main.txt"), b.path("q-int.txt"))
    return b


# ---- merge log -------------------------------------------------------------------------------------------------------

def merge_line_once_across_two_passes():
    b = merge_box("merge-once")
    now = ts("2026-12-06T10:10:00Z")
    b.write("automerge.log", f"10:00:00Z AUTOMERGED #85062 9d8f81a7 -> main {SHA} (tree = sim 9dcb431d)\n"
                             "10:01:00Z UNION-OK #85062 merged tree 9dcb431d (PASS l9union85062-9d8f81a7-r)\n"
                             "10:02:00Z STOP #85053 merge step: checks: 17 BAR-FAIL: mergeable UNKNOWN \n")
    b.run(CM, now)
    b.run(CM, now + 60)
    m = b.events("merge.merged")
    eq(len(m), 1, "merge.merged after two passes")
    eq((m[0]["subject"], m[0]["head8"], m[0]["target"], m[0]["sha"], m[0]["tree"]), ("85062", "9d8f81a7", "main", SHA, "9dcb431d"), "fields")
    eq(m[0]["t"], ts("2026-12-06T10:00:00Z"), "merge time")
    eq(m[0].get("backfill"), True, "first pass is backfill")
    eq(len(b.events("merge.stop")), 1, "stop")
    eq(b.events("merge.union_ok")[0]["tree"], "9dcb431d", "union_ok tree")
    # a line appended later is read once, from the stored offset, and is not backfill; a half-written line waits
    b.write("automerge.log", f"10:11:30Z AUTOMERGED #85063 aaaaaaaa -> integration/ExampleOrg-agents {SHA} (tree = sim 12345678)\n"
                             "10:11:40Z AUTOMERGED #85064 bbbbbbbb -> ma", mode="a")
    b.run(CM, now + 120)
    b.run(CM, now + 180)
    m = b.events("merge.merged")
    eq([x["subject"] for x in m], ["85062", "85063"], "merged subjects")
    eq(m[1].get("backfill"), None, "appended line is live")
    eq(m[1]["target"], "integration/ExampleOrg-agents", "target")
    b.write("automerge.log", f"in {SHA} (tree = sim 99999999)\n", mode="a")
    b.run(CM, now + 240)
    eq([x["subject"] for x in b.events("merge.merged")], ["85062", "85063", "85064"], "the completed line is read whole")


def merge_date_rollover_at_midnight_utc():
    b = merge_box("merge-midnight")
    b.write("automerge.log", f"23:40:00Z AUTOMERGED #1 11111111 -> main {SHA} (tree = sim 9dcb431d)\n"
                             f"23:59:50Z AUTOMERGED #2 22222222 -> main {SHA[:-1]}0 (tree = sim 9dcb431d)\n"
                             f"00:00:05Z AUTOMERGED #3 33333333 -> main {SHA[:-1]}1 (tree = sim 9dcb431d)\n")
    b.run(CM, ts("2026-12-06T00:00:30Z"))
    got = {e["subject"]: T.iso(e["t"]) for e in b.events("merge.merged")}
    eq(got, {"1": "2026-12-05T23:40:00Z", "2": "2026-12-05T23:59:50Z", "3": "2026-12-06T00:00:05Z"}, "dates across midnight")
    # the one-line rule: today, or yesterday when today would be more than 10 minutes ahead of the clock
    now = ts("2026-12-06T00:05:00Z")
    eq(T.iso(tailer.date_hms(12 * 60, now)), "2026-12-06T00:12:00Z", "7 minutes ahead stays today")
    eq(T.iso(tailer.date_hms(20 * 60, now)), "2026-12-05T00:20:00Z", "15 minutes ahead is yesterday")
    eq(T.iso(tailer.date_hms(23 * 3600 + 59 * 60, now)), "2026-12-05T23:59:00Z", "late evening is yesterday")
    # a live line written just before midnight and read just after
    b.write("automerge.log", f"23:59:58Z AUTOMERGED #4 44444444 -> main {SHA[:-1]}2 (tree = sim 9dcb431d)\n", mode="a")
    b.run(CM, ts("2026-12-07T00:00:20Z"))
    eq(T.iso(b.events("merge.merged")[-1]["t"]), "2026-12-06T23:59:58Z", "live line before midnight")


def merge_line_stamp_both_forms():
    """The observer, 10 Dec: rr/automerge.sh writes 'YYYY-MM-DDTHH:MM:SSZ ...' from then on; the older lines carry the time only."""
    eq(tailer.line_stamp("21:00:05Z AUTOMERGED #1 x"), 21 * 3600 + 5, "time only: seconds of day")
    st = tailer.line_stamp("2026-12-09T21:00:05Z AUTOMERGED #1 x")
    eq((type(st).__name__, int(st)), ("Epoch", ts("2026-12-09T21:00:05Z")), "full stamp: the line's own moment")
    for bad in ("2026-12-09 21:00:05Z x", "2026-13-01T21:00:05Z x", "2026-02-30T21:00:05Z x", "24:00:00Z x", "21:00:05 x",
                "x 21:00:05Z", "2026-12-09T21:00:05Zx"):
        eq(tailer.line_stamp(bad), None, bad)
    # date_batch: an Epoch is taken as it is, and the time-only lines before it are dated going back from it (not the clock)
    now = ts("2026-12-10T05:00:00Z")
    got = tailer.date_batch([tailer.line_stamp(l) for l in ("20:00:00Z a", "23:59:00Z b", "no stamp", "2026-12-10T00:01:00Z c",
                                                            "00:02:00Z d")], now)
    eq([T.iso(t) for t in got], ["2026-12-09T20:00:00Z", "2026-12-09T23:59:00Z", "2026-12-09T23:59:00Z", "2026-12-10T00:01:00Z",
                                 "2026-12-10T00:02:00Z"], "mixed batch")


def merge_old_and_new_line_same_merge_same_epoch():
    """The same merge written the old way and the new way is stored with the same fields and the same epoch. The dated line
    keeps its date when it is read a day late; the time-only line cannot (shown last: the defect the full stamp removes)."""
    line = f"AUTOMERGED #86052 860e28e1 -> main {SHA} (tree = sim 9dcb431d)\n"
    fields = lambda b: [(e["subject"], e["head8"], e["target"], e["sha"], e["tree"], e["t"]) for e in b.events("merge.merged")]
    want = [("86052", "860e28e1", "main", SHA, "9dcb431d", ts("2026-12-09T21:00:05Z"))]
    old = merge_box("merge-old-form")            # one box at a time: merge_box points the collector's paths at its folder
    old.write("automerge.log", "21:00:05Z " + line)
    old.run(CM, ts("2026-12-09T21:00:30Z"))
    eq(fields(old), want, "old line, read at once")
    new = merge_box("merge-new-form")
    new.write("automerge.log", "2026-12-09T21:00:05Z " + line)
    new.run(CM, ts("2026-12-10T08:00:00Z"))
    eq(fields(new), want, "new line, read 11 hours later")
    late = merge_box("merge-old-form-late")
    late.write("automerge.log", "21:00:05Z " + line)
    late.run(CM, ts("2026-12-10T21:30:00Z"))
    eq(T.iso(late.events("merge.merged")[0]["t"]), "2026-12-10T21:00:05Z", "a time-only line read a day late is dated a day late")


def merge_dated_yesterday_not_in_today():
    b = merge_box("merge-yesterday")
    b.write("automerge.log", f"2026-12-09T21:00:05Z AUTOMERGED #1 11111111 -> main {SHA} (tree = sim 9dcb431d)\n"
                             f"2026-12-10T20:59:00Z AUTOMERGED #2 22222222 -> main {SHA[:-1]}0 (tree = sim 9dcb431d)\n"
                             f"2026-12-10T21:00:10Z REFUSE #3 hold label train-hold\n")
    now = ts("2026-12-10T21:30:00Z")
    b.run(CM, now)
    day0 = now - now % 86400
    today = [e["subject"] for e in b.events("merge.merged") if day0 <= e["t"] <= now]
    eq(today, ["2"], "merges today (UTC)")
    eq([T.iso(e["t"]) for e in b.events("merge.merged")], ["2026-12-09T21:00:05Z", "2026-12-10T20:59:00Z"], "stored moments")
    eq([e["t"] for e in b.events("merge.refusal_started")], [ts("2026-12-10T21:00:10Z")], "refusal")


def merge_mixed_file_old_lines_then_new():
    """The live file after the change: time-only lines, then dated ones, read as a backfill and then live."""
    b = merge_box("merge-mixed")
    b.write("q-main.txt", f"85689 {H1} main\n")
    b.write("automerge.log", f"22:00:00Z AUTOMERGED #10 aaaaaaaa -> main {SHA} (tree = sim 9dcb431d)\n"
                             "23:58:00Z REFUSE #85689 hold label train-hold\n"
                             f"2026-12-10T00:03:00Z AUTOMERGED #11 bbbbbbbb -> main {SHA[:-1]}0 (tree = sim 9dcb431d)\n"
                             "2026-12-10T00:04:00Z UNION-OK #11 merged tree 9dcb431d (PASS tag)\n")
    b.run(CM, ts("2026-12-10T06:00:00Z"))        # six hours on: the time-only lines date from the first dated line, not the clock
    eq({e["subject"]: T.iso(e["t"]) for e in b.events("merge.merged")},
       {"10": "2026-12-09T22:00:00Z", "11": "2026-12-10T00:03:00Z"}, "backfill of a mixed file")
    eq(T.iso(b.events("merge.refusal_started")[0]["t"]), "2026-12-09T23:58:00Z", "time-only refusal before the dated lines")
    eq(b.events("merge.union_ok")[0]["tree"], "9dcb431d", "a dated UNION-OK line")
    b.write("automerge.log", f"2026-12-10T06:01:00Z AUTOMERGED #12 cccccccc -> integration/ExampleOrg-agents {SHA[:-1]}1 (tree = sim 12345678)\n",
            mode="a")
    b.run(CM, ts("2026-12-10T06:02:00Z"))
    m = b.events("merge.merged")
    eq([(x["subject"], T.iso(x["t"]), x["target"], x.get("backfill")) for x in m[2:]],
       [("12", "2026-12-10T06:01:00Z", "integration/ExampleOrg-agents", None)], "a dated line appended later, live")


def merge_500_hold_refusals_one_started():
    b = merge_box("merge-refusals")
    b.write("q-main.txt", f"# main queue\n\n85689 {H1} main\n")
    t0 = ts("2026-12-06T10:00:00Z")
    lines = [time.strftime("%H:%M:%SZ", time.gmtime(t0 + i)) + " REFUSE #85689 hold label train-hold\n" for i in range(500)]
    b.write("automerge.log", "".join(lines[:300]))
    now = t0 + 520
    b.run(CM, now)
    b.write("automerge.log", "".join(lines[300:]), mode="a")
    b.run(CM, now + 10)
    st = b.events("merge.refusal_started")
    eq(len(st), 1, "refusal_started events for 500 lines")
    eq((st[0]["subject"], st[0]["head"], st[0]["reason"], st[0]["t"]), ("85689", H1, "hold-label", t0), "started fields")
    r = b.c.execute("SELECT * FROM refusals").fetchall()
    eq((len(r), r[0]["n"], r[0]["first_seen"], r[0]["last_seen"], r[0]["open"]), (1, 500, t0, t0 + 499, 1), "refusals row")
    eq(len(b.events("merge.refusal_ended")), 0, "not ended while fresh")
    b.run(CM, t0 + 499 + 601)
    en = b.events("merge.refusal_ended")
    eq(len(en), 1, "ended after 10 minutes unseen")
    eq((en[0]["n"], en[0]["secs"], en[0]["reason"]), (500, 499, "hold-label"), "ended fields")
    b.run(CM, t0 + 499 + 700)
    eq(len(b.events("merge.refusal_ended")), 1, "ended once")
    # the same refusal coming back is a new episode
    b.write("automerge.log", time.strftime("%H:%M:%SZ", time.gmtime(t0 + 2000)) + " REFUSE #85689 hold label train-hold\n", mode="a")
    b.run(CM, t0 + 2010)
    eq(len(b.events("merge.refusal_started")), 2, "a new episode after the gap")


def merge_refusal_classes():
    want = {
        "hold label train-hold": ["hold-label"],
        "head moved 43511063; hold label train-hold": ["head-moved", "hold-label"],
        "state MERGED": ["state"], "draft": ["draft"], "head moved 43511063": ["head-moved"],
        "HOLD-INTEGRATION: XO 04:26Z (panel MAJOR): nothing merges": ["hold-file"], "HOLD-ALL: stop": ["hold-file"],
        "union check pending on the main chain (tree ed27802f)": ["union-pending"],
        "union check pending on merged tree c62c6400 (l9unionc85689-6bc7b582-2 ea19 branch=main)": ["union-pending"],
        "union check launched on merged tree 774f914b: UNION-ERROR launch: slotpick: HOLD: PACE": ["union-pending"],
        "union check RED on merged tree c62c6400 (l9union1-aa-2); owner rebases": ["union-red"],
        "not its turn: #85689 is ahead in the main queue and in the chain": ["not-its-turn"],
        "chain order: #84943 must merge first": ["chain-order"], "CI PENDING": ["ci"],
        "no grading receipt gated-ok/6ee02e1027b3": ["no-receipt"],
        "signer recheck: RECHECK-REFUSE #85513 813dd953 :: D: not TREE-EQ": ["signer-recheck"],
        "signer recheck could not look (rc 2): x": ["signer-recheck"],
        "sim: merge-tree rc=1": ["sim/merge-conflict"], "sim: FETCH-FAIL": ["sim/merge-conflict"],
        "gh view failed": ["other"], "stack carry: own code patch-id": ["other"],
    }
    for text, classes in want.items():
        eq(CM.classify(text), classes, text)
    b = merge_box("merge-launch")
    b.write("automerge.log", f"10:00:00Z REFUSE #85485 union check launched on merged tree 774f914b: UNION-TREE {TREE} TAG l9union85485-33979fa7-2\n")
    b.run(CM, ts("2026-12-06T10:01:00Z"))
    l = b.events("union.launch")
    eq((len(l), l[0]["tree"], l[0]["tag"], l[0]["ok"]), (1, TREE, "l9union85485-33979fa7-2", True), "launch from the merge log")
    eq(b.events("merge.refusal_started")[0]["head"], "", "a PR not in a queue file has no head")


# ---- unions ----------------------------------------------------------------------------------------------------------

def union_box(name):
    b = Box(name)
    CU.UNION_DIR = b.path("union")
    os.makedirs(CU.UNION_DIR)
    CU.CHAIN_LOGS = (("main", b.path("union/chain-main.log"), "unions.chain-main"), ("integration", b.path("union/chain.log"), "unions.chain-int"))
    CU.PRUNE_LOG = b.path("union/prune-loop.log")
    CU.CHAIN_FILES = {"main": b.path("union/chain-main.txt"), "integration": b.path("union/chain-integration.txt")}
    return b


def union_pending_pass_pending_three_events():
    b = union_box("union-relaunch")
    t0 = ts("2026-12-06T09:00:00Z")
    b.write("union/" + TREE + ".bak-cancelled", "PASS old\n", mtime=t0)          # not a 40-hex name: ignored
    b.write("union/chain-main.txt", "85689 x y z\n", mtime=t0)
    b.write("union/" + TREE, "PENDING l9unionc85689-6bc7b582-2 0a74dd1c20d8 branch=main crates=[__ALL__]\nsecond line\n", mtime=t0 + 10)
    b.run(CU, t0 + 60)
    b.run(CU, t0 + 120)
    b.write("union/" + TREE, "PASS l9unionc85689-6bc7b582-2\n", mtime=t0 + 1800)
    b.run(CU, t0 + 1860)
    b.write("union/" + TREE, "PENDING l9unionc85689-6bc7b582-1b 0a74dd1c20d8 branch=main crates=[__ALL__]\n", mtime=t0 + 2400)
    b.run(CU, t0 + 2460)
    b.run(CU, t0 + 2520)
    e = b.events("union.status")
    eq([(x["status"], x["prev"], x["t"]) for x in e], [("PENDING", None, t0 + 10), ("PASS", "PENDING", t0 + 1800),
                                                      ("PENDING", "PASS", t0 + 2400)], "three transitions")
    eq((e[0]["subject"], e[0]["tag"], e[0]["pr"]), (TREE, "l9unionc85689-6bc7b582-2", 85689), "tree, tag, pr")
    eq(e[2]["tag"], "l9unionc85689-6bc7b582-1b", "relaunch tag")
    r = b.c.execute("SELECT status, line FROM unions WHERE tree=?", (TREE,)).fetchone()
    eq(r["status"], "PENDING", "table holds the last status")
    eq(CU.parse_status("PASS nothing-to-compile 12:00:01Z for=#85700"), ("PASS", None, 15700), "for=#")
    eq(CU.parse_status("PASS-BATCH l9unionc85159-aaaaaaaa-2b of fe97a293540b (prefix 1 of 3)")[:2], ("PASS-BATCH", "l9unionc85159-aaaaaaaa-2b"), "batch")
    eq(CU.parse_status("PASS l9uniontip85407-269f2d53-y"), ("PASS", "l9uniontip85407-269f2d53-y", 85407), "tip tag")


def union_launch_and_chain_lines():
    b = union_box("union-logs")
    now = ts("2026-12-06T00:30:00Z")
    b.write("union/chain-main.log",
            "00:16:08Z DEFER #85839 k=4 chained tree f5abd7b7: main in-flight cap 3 (1 pending + 2 launched this run)\n"
            f"00:27:53Z LAUNCH #85839 k=4 chained tree {TREE} sim 0724c4b2 on 3be342b3: UNION-TREE {TREE} TAG l9unionc85839-0724c4b2-1c\n")
    b.write("union/chain.log",
            f"23:59:25Z LAUNCH #85559 k=1 BATCH tree {TREE} (batch of 1: members 1..1) sim 2a74e67c: UNION-ERROR launch: slotpick: HOLD: PACE: "
            "worker_a(1 start(s) in the last 120s): no start anywhere (exit 4; retry next round)\n"
            f"00:22:16Z LAUNCH #85559 k=1 BATCH tree {TREE} (batch of 1: members 1..1) sim 2a74e67c: UNION-TREE {TREE} TAG l9unionc85559-2a74e67c-6\n")
    b.write("union/prune-loop.log", "00:20:00Z tips/queue moved: a -> b\nCHAIN members=1 launched=0\n[main] CHAIN members=3 launched=2\n"
                                    "KEEP-FINISHED x y\nPRUNE 2026-12-06T00:21:29Z queued-trees=6\n")
    b.run(CU, now)
    b.run(CU, now + 60)
    l = b.events("union.launch")
    eq([(x["subject"], x["k"], x["batch"], x["ok"], x["tag"], x["branch"]) for x in l],
       [("85839", 4, False, True, "l9unionc85839-0724c4b2-1c", "main"), ("85559", 1, True, False, None, "integration"),
        ("85559", 1, True, True, "l9unionc85559-2a74e67c-6", "integration")], "launch events")
    eq(T.iso(l[1]["t"]), "2026-12-05T23:59:25Z", "a launch before midnight is yesterday's")
    eq(l[1]["result"].startswith("UNION-ERROR launch"), True, "the result is the text after the sim, not the batch note")
    ch = b.events("chain.rebuilt")
    eq([(x["subject"], x["members"], x["launched"], T.iso(x["t"])) for x in ch],
       [("integration", 1, 0, "2026-12-06T00:20:00Z"), ("main", 3, 2, "2026-12-06T00:20:00Z")], "chain rebuilt")


# ---- queues and hold files -------------------------------------------------------------------------------------------

def queue_box(name):
    b = Box(name)
    CQ.QUEUES = (("main", b.path("q-main.txt")), ("int", b.path("q-int.txt")))
    CQ.HOLD_FILES = (b.path("HOLD-ALL"), b.path("HOLD-MAIN"), b.path("HOLD-INTEGRATION"), b.path("AMRUN-STOPPED"))
    return b


def queue_line_enters_and_leaves():
    b = queue_box("queue")
    now = ts("2026-12-06T10:00:00Z")
    b.write("q-main.txt", f"# comment\n\n85689 {H1} main\n85703 {H2} main\n")
    b.run(CQ, now)
    b.run(CQ, now + 60)
    e = b.events("queue.enter")
    eq([(x["subject"], x["pos"], x.get("initial")) for x in e], [("85689", 1, True), ("85703", 2, True)], "first pass")
    b.write("q-main.txt", f"85689 {H1} main\n85703 {H2} main\n85839 {H3} main\n")
    b.run(CQ, now + 120)
    e = b.events("queue.enter")
    eq((len(e), e[2]["subject"], e[2]["pos"], e[2]["queue"], e[2]["head"], e[2].get("initial")), (3, "85839", 3, "main", H3, None), "a new line enters")
    b.write("q-main.txt", f"85703 {H2} main\n85839 {H3} main\n")
    b.run(CQ, now + 720)
    lv = b.events("queue.leave")
    eq([(x["subject"], x["queued_secs"], x["last_pos"], x["head"]) for x in lv], [("85689", 720, 1, H1)], "the first line leaves")
    eq([(r["pr"], r["pos"]) for r in b.c.execute("SELECT pr, pos FROM queue WHERE queue='main' ORDER BY pos")], [(85703, 1), (85839, 2)], "positions move up")
    os.remove(b.path("q-main.txt"))
    b.run(CQ, now + 780)
    eq(len(b.events("queue.leave")), 1, "a missing queue file reports nothing leaving")
    b.write("q-main.txt", f"85703 {H2} main\n")
    b.run(CQ, now + 900)
    lv = b.events("queue.leave")
    eq((lv[-1]["subject"], lv[-1]["queued_secs"], lv[-1]["last_pos"]), ("85839", 780, 2), "leave: time queued and last position")


def hold_file_present_and_gone():
    b = queue_box("hold")
    now = ts("2026-12-06T10:00:00Z")
    b.run(CQ, now)
    eq(len(b.events()), 0, "nothing present, nothing said")
    b.write("AMRUN-STOPPED", "2026-12-05T16:56:41Z loop rc=2: STOP #85403 merge step " + "x" * 300, mtime=now + 30)
    b.run(CQ, now + 60)
    b.run(CQ, now + 120)
    p = b.events("hold.file_present")
    eq((len(p), p[0]["subject"], len(p[0]["text"]), p[0]["since"]), (1, "AMRUN-STOPPED", 160, now + 30), "present once, 160 characters")
    os.remove(b.path("AMRUN-STOPPED"))
    b.run(CQ, now + 3630)
    b.run(CQ, now + 3690)
    g = b.events("hold.file_gone")
    eq((len(g), g[0]["subject"], g[0]["stood_secs"]), (1, "AMRUN-STOPPED", 3600), "gone once, with how long it stood")


# ---- signer ----------------------------------------------------------------------------------------------------------

def signer_round(i, start, secs, heads):
    out = [f"== {T.iso(start)} round {i} ready: 85001 85002 15003"]
    out += heads
    out.append(f"== round {i} done in {secs} s")
    out.append("LAUNCH #85001 aaaaaaaa sampleci-mcp[mcp-server]: no output")
    return "\n".join(out) + "\n"


def signer_verdict_change_emits_once():
    b = Box("signer")
    CS.LOG = b.path("autosign-timer.log")
    t0 = ts("2026-12-06T00:00:26Z")
    refuse = ["#85001 aaaaaaaa base=main REFUSE", "   R: no job log at this head", "   OWN-T: chat tested: x.log T:lint FL=1",
              "   A: no arm result at head aaaaaaaa"]
    sign2 = ["#85002 bbbbbbbb base=integration/ExampleOrg-agents SIGN SIGNED NOT-QUEUED: HELD: chain: waits #85228 (OPEN 34a46d06) QUEUED later",
             "   OWN-T: chat tested: l5h2a-25908925-3.log T:lint FL=1"]
    b.write("autosign-timer.log", "   A: tail of an older round the seek landed in\n== round 0 done in 5 s\n" + signer_round(1, t0, 913, refuse + sign2))
    b.run(CS, t0 + 1000)
    v = b.events("signer.verdict")
    eq([(x["subject"], x["verdict"], x["flags"], x["classes"]) for x in v],
       [("85001", "REFUSE", [], ["A", "R"]), ("85002", "SIGN", ["SIGNED", "NOT-QUEUED"], [])], "first round: every head is new")
    eq(v[0]["reasons"][0], "R: no job log at this head", "reason lines kept")
    eq(v[0]["t"], t0 + 913, "a verdict is dated at the end of its round")
    eq(v[1]["note"].startswith("HELD: chain: waits #85228"), True, "note")
    # round 2: nothing changed (reasons reworded, same classes; one head skipped by the signer's cache)
    refuse_b = ["#85001 aaaaaaaa base=main REFUSE", "   R: still running/queued: cover85001-aaaaaaaa-3.log", "   A: no arm result at head aaaaaaaa"]
    skipped = ["#85002 bbbbbbbb base=integration/ExampleOrg-agents REFUSE SKIPPED-UNCHANGED", "   S: unchanged since the last grade"]
    b.write("autosign-timer.log", signer_round(2, t0 + 2000, 800, refuse_b + skipped), mode="a")
    b.run(CS, t0 + 3000)
    eq(len(b.events("signer.verdict")), 2, "an unchanged verdict emits nothing")
    # round 3 is still running: its start is known, its verdicts are not printed yet
    b.write("autosign-timer.log", f"== {T.iso(t0 + 4500)} round 3 ready: 85001 85002\n", mode="a")
    b.run(CS, t0 + 4600)
    b.run(CS, t0 + 4660)
    eq(len(b.events("signer.round")), 2, "an unfinished round is not reported")
    eq((T.kv_get(b.c, "signer.last_round_start"), T.kv_get(b.c, "signer.cycle_secs"), T.kv_get(b.c, "signer.last_round_secs")),
       (str(t0 + 4500), "2500", "800"), "kv: last start, cycle, last round secs")
    b.write("autosign-timer.log", "#85001 aaaaaaaa base=main SIGN SIGNED QUEUED\n   OWN-T: chat tested: x.log T:lint FL=1\n"
                                  "#85002 bbbbbbbb base=integration/ExampleOrg-agents SIGN SIGNED NOT-QUEUED: HELD: chain: waits #85228 (OPEN 34a46d06)\n"
                                  "== round 3 done in 700 s\n", mode="a")
    b.run(CS, t0 + 5300)
    b.run(CS, t0 + 5360)
    v = b.events("signer.verdict")
    eq(len(v), 3, "a verdict change emits once")
    eq((v[2]["subject"], v[2]["verdict"], v[2]["flags"], v[2]["prev"]["verdict"], v[2]["prev"]["classes"]),
       ("85001", "SIGN", ["SIGNED", "QUEUED"], "REFUSE", ["A", "R"]), "the change and what it replaced")
    r = b.events("signer.round")
    eq([(x["subject"], x["secs"], x["ready"], x["verdicts"]) for x in r],
       [("1", 913, 3, {"REFUSE": 1, "SIGN": 1}), ("2", 800, 3, {"REFUSE": 2}), ("3", 700, 2, {"SIGN": 2})], "rounds")
    eq(r[1]["skipped"], 1, "skipped count")


# ---- loops -----------------------------------------------------------------------------------------------------------

def loop_state_only_on_change():
    b = Box("loops")
    state = {"procs": [(100, "/usr/bin/bash -c cd /rr && bash automerge-loop2.sh >> out"), (101, "bash automerge-loop2.sh"),
                       (200, "bash ./autosign-timer.sh"), (999, "pgrep -af automerge-loop2.sh|amrun.sh")],
             "units": [("l6-automerge-loop2.service", "active", "running", "[systemd-run] bash -c cd /rr && bash automerge-loop2.sh")],
             "show": {"l6-automerge-loop2.service": {"Id": "l6-automerge-loop2.service", "ActiveState": "active", "SubState": "running",
                                                     "Result": "success", "ExecMainStatus": "0", "MainPID": "100",
                                                     "ActiveEnterTimestamp": "@1796518576"}}}
    CL.pgrep = lambda: state["procs"]
    CL.list_units = lambda: state["units"]
    CL.show_units = lambda names: {n: state["show"][n] for n in names if n in state["show"]}
    CL.ppid = lambda pid: {101: 100}.get(pid, 1)
    CL.started = lambda pid: 1796500000
    now = ts("2026-12-06T10:00:00Z")
    b.run(CL, now)
    b.run(CL, now + 60)
    e = {x["subject"]: x for x in b.events("loop.state")}
    eq(len(b.events("loop.state")), len(CL.LOOPS), "one event per loop on first sight, none on an unchanged second pass")
    eq((e["main-merge"]["mode"], e["main-merge"]["pid"], e["main-merge"]["unit"], e["main-merge"]["copies"], e["main-merge"]["since"]),
       ("unit", 100, "l6-automerge-loop2.service", 1, 1796518576), "a loop under a unit")
    eq((e["signer"]["mode"], e["signer"]["pid"], e["signer"]["up"]), ("bare", 200, True), "a bare process")
    eq((e["int-runner"]["mode"], e["int-runner"]["up"]), ("down", False), "a loop that is not running")
    state["procs"] = [p for p in state["procs"] if p[0] != 200]
    state["show"]["l6-automerge-loop2.service"]["MainPID"] = "150"
    b.run(CL, now + 120)
    e = b.events("loop.state")[len(CL.LOOPS):]
    eq(sorted((x["subject"], x["mode"], x["pid"]) for x in e), [("main-merge", "unit", 150), ("signer", "down", 0)], "pid change and a loop going down")
    r = b.c.execute("SELECT * FROM loops WHERE name='signer'").fetchone()
    eq((r["active"], r["pid"]), ("down", 0), "loops table")


# ---- missing files, the plugin loader, the report -------------------------------------------------------------------

def collectors_survive_missing_files():
    b = Box("missing")
    gone = b.path("nowhere")
    CM.LOGS = (("main", gone + "/a.log", "merge.main"), ("int", gone + "/b.log", "merge.int"))
    CM.QUEUE_FILES = (gone + "/q1", gone + "/q2")
    CS.LOG = gone + "/s.log"
    CQ.QUEUES = (("main", gone + "/q1"), ("int", gone + "/q2"))
    CQ.HOLD_FILES = (gone + "/HOLD-ALL",)
    CU.UNION_DIR = gone + "/union"
    CU.CHAIN_LOGS = (("main", gone + "/c1", "unions.chain-main"), ("integration", gone + "/c2", "unions.chain-int"))
    CU.PRUNE_LOG = gone + "/p.log"
    for mod in (CM, CS, CQ, CU):
        b.run(mod, ts("2026-12-06T10:00:00Z"))
    eq(len(b.events()), 0, "no events from missing files")
    # an empty log and a log holding only half a line
    CM.LOGS = (("main", b.write("a.log", ""), "merge.main"), ("int", b.write("b.log", "10:00:00Z AUTOMERGED #1 aaaa"), "merge.int"))
    CS.LOG = b.write("s.log", "== 2026-12-06T00:00:26Z round 1 rea")
    b.run(CM, ts("2026-12-06T10:00:00Z"))
    b.run(CS, ts("2026-12-06T10:00:00Z"))
    eq(len(b.events()), 0, "no events from half-written files")


def evlog_loads_every_plugin():
    import evlog
    names = [n for n, _ in evlog.plugins()]
    eq(sorted(set(names) & {"loops", "merge", "queues", "signer", "unions"}), ["loops", "merge", "queues", "signer", "unions"],
       "these five plugins are found and load under evlog")


def evlog_skips_a_stopped_host():
    """12 Dec 2026: worker_a was stopped for good and evlog's rowscan ssh timed out against it every round. A host with
    lane 9's flag STAGE89/HOST-STOPPED-<host> is not reached; one event says so; the flag gone, it is read again."""
    import evlog
    b = Box("evlog-stopped-host")
    calls, old_ssh, old_stage89 = [], T.ssh_host, T.STAGE89
    T.STAGE89 = b.path("stage89")
    os.makedirs(T.STAGE89)
    T.ssh_host = lambda host, script, timeout=90: (calls.append(host), (255, "", "ssh: connect to host x port 22: Connection timed out"))[1]
    try:
        eq(T.host_stopped("worker_a"), False, "no flag: not stopped")
        b.write("stage89/HOST-STOPPED-worker_a", "stopped for good 12 Dec\n")
        eq((T.host_stopped("worker_a"), T.host_stopped("worker_b"), T.host_stopped("")), (True, False, False), "the flag names one host")
        evlog.collect_rows(b.c, {})
        evlog.collect_rows(b.c, {})
        eq(calls, ["worker_b", "worker_b"], "two rounds: the stopped host is never reached over ssh; the other host is")
        eq([(e["kind"], e["subject"]) for e in b.events() if e["subject"] == "worker_a"], [("host.stopped", "worker_a")],
           "one host.stopped event when the flag appears, and no host.unreachable for the stopped host")
        os.remove(b.path("stage89/HOST-STOPPED-worker_a"))
        del calls[:]
        evlog.collect_rows(b.c, {})
        eq(sorted(calls), ["worker_a", "worker_b"], "the flag gone: the host is read again by itself")
        eq([e["kind"] for e in b.events() if e["subject"] == "worker_a"], ["host.stopped", "host.restarted", "host.unreachable"],
           "a host.restarted event, then the ordinary reading")
    finally:
        T.ssh_host, T.STAGE89 = old_ssh, old_stage89


def report_runs_on_empty_store():
    b = Box("report-empty")
    b.c.commit()
    env = dict(os.environ, TRAIN_V3_STATE=T.STATE)
    rep = os.path.join(HERE, "..", "bin", "report.py")
    r = subprocess.run([sys.executable, rep], capture_output=True, text=True, env=env, timeout=60)
    eq(r.returncode, 0, "exit code on an empty store: " + r.stderr[-300:])
    eq(r.stdout.count("no data yet") >= 10, True, "every table says no data yet")
    eq("Traceback" in r.stderr, False, "no traceback")
    r = subprocess.run([sys.executable, rep, "--since", "6", "--json"], capture_output=True, text=True, env=env, timeout=60)
    eq(r.returncode, 0, "--json exit code")
    eq(all(not s["rows"] for s in json.loads(r.stdout)["sections"]), True, "--json: no rows")
    env["TRAIN_V3_STATE"] = b.path("no-store-at-all")
    r = subprocess.run([sys.executable, rep], capture_output=True, text=True, env=env, timeout=60)
    eq((r.returncode, "no data yet" in r.stdout), (0, True), "no state.db at all")


def report_counts_from_a_seeded_store():
    b = Box("report-seeded")
    import report
    now = ts("2026-12-06T12:00:00Z")
    c = b.c
    CM.SCHEMA and c.executescript(CM.SCHEMA)
    T.emit(c, "queue.enter", 1, t=now - 7200, queue="main", head=H1, target="main", pos=1)
    T.emit(c, "signer.verdict", 1, t=now - 9000, head=H1[:8], verdict="SIGN", flags=["SIGNED", "QUEUED"], classes=[])
    T.emit(c, "merge.merged", 1, t=now - 3600, head8=H1[:8], target="main", sha=SHA, tree="9dcb431d")
    T.emit(c, "merge.merged", 2, t=now - 1800, head8=H2[:8], target="main", sha=SHA[:-1] + "0", tree="9dcb431d")
    T.emit(c, "signer.verdict", 2, t=now - 2400, head=H2[:8], verdict="SIGN", flags=["SIGNED", "QUEUED"], classes=[])
    c.execute("INSERT INTO refusals (log, pr, head, reason, first_seen, last_seen, n, sample, open, backfill) VALUES "
              "('main', 1, ?, 'hold-label', ?, ?, 50, 'hold label train-hold', 0, 0)", (H1, now - 8000, now - 4000))
    T.emit(c, "union.launch", 1, t=now - 5000, tree=TREE, tag="l9unionc1-aaaaaaaa-2", ok=True)
    T.emit(c, "union.launch", 1, t=now - 4000, tree=TREE, tag="l9unionc1-aaaaaaaa-2b", ok=True)
    T.emit(c, "union.launch", 1, t=now - 4500, tree=TREE, tag=None, ok=False)
    T.emit(c, "union.status", TREE, t=now - 3700, status="PASS", tag="l9unionc1-aaaaaaaa-2b", pr=1)
    for i, (st, secs) in enumerate(((now - 5000, 900), (now - 2600, 700), (now - 400, 300))):
        T.emit(c, "signer.round", i, t=st + secs, started=st, secs=secs, ready=3, verdicts={"SIGN": 1})
    for h in ("worker_a", "worker_b"):
        T.emit(c, "host.sample", h, t=now - 600, load5=40.0, running=10, queued=2)
    c.execute("INSERT INTO changes (pr, head, base, draft, state) VALUES (7, ?, 'main', 0, 'OPEN')", (H2,))
    c.execute("INSERT INTO head_moves (pr, old_head, new_head, seen_at) VALUES (7, ?, ?, ?)", (H1, H2, now - 3000))
    for tag, pr, sha, started, secs, rc, steps in (
            ("cover7-a-1a", 7, H1, now - 4000, 1800, 0, '[[0, "T:a"]]'), ("cover7-b-1b", 7, H1, now - 2000, 3600, 1, None),
            ("cover7-c-1c", 7, H2, now - 1000, 600, 0, '[[0, "T:a"], [101, "T:b"]]'),      # row rc 0 with a red step is red
            ("cover9-d-1d", 9, H3, now - 900, 600, 143, None)):                             # stopped by a signal: not red
        c.execute("INSERT INTO rows (tag, host, slot, sha8, sha, kind, pr, queued_at, started_at, ended_at, state, rc, secs, steps) VALUES "
                  "(?, 'worker_a', '1a', ?, ?, 'cover', ?, ?, ?, ?, 'ended', ?, ?, ?)",
                  (tag, sha[:8], sha, pr, started - 300, started, started + secs, rc, secs, steps))
    c.commit()
    secs, head = report.build(c, 6, now=now)
    by = {s["title"]: s for s in secs}
    eq(by["Merges per target"]["rows"], [["main", 2]], "merges per target")
    eq(by["Merged changes: lead times (minutes)"]["rows"], [["queue entered -> merged", 1, "60", "60", "60"],
                                                            ["first signer SIGN (same head) -> merged", 2, "50", "82", "90"]], "lead times")
    eq([r[:3] for r in by["Merged changes: held by a hold label or not"]["rows"]],
       [["held by a hold label at least once", 1, "50%"], ["never held", 1, "50%"]], "held share")
    eq(sorted(r[:2] for r in by["Union launches by final status"]["rows"]),
       [["PASS", 1], ["no recorded outcome (status file replaced or never written)", 1]], "union outcomes")
    eq(by["Signer rounds"]["rows"][0][:3] + by["Signer rounds"]["rows"][0][4:6], [3, 3, "700", 2, "2300"], "signer rounds")
    eq(by["Rows by kind"]["rows"][0], ["cover", 4, "1.8", 4, 2, 1, "50%"], "rows by kind, slot-hours, red, killed, red share")
    eq([r[:3] for r in by["Rows by what was tested"]["rows"]],
       [["current head of an open change", 1, "0.2"], ["earlier head of an open change: row started before the head moved", 1, "0.5"],
        ["earlier head of an open change: row started after the head moved", 1, "1.0"],
        ["unknown: the change is not in the record", 1, "0.2"]], "what was tested")
    eq(by["Queue wait by kind (minutes, started_at - queued_at)"]["rows"][0], ["cover", 4, "5.0", "5.0", "5.0"], "queue wait")
    eq(by["Cost per merged change (machine cost only)"]["rows"][0], [2, "6.0", "43", "9", "85", 2, "43"], "cost")
    eq("machine cost only" in by["Cost per merged change (machine cost only)"]["note"], True, "cost note")
    eq(all("n=" in s["note"] and "window" in s["note"] for s in secs), True, "every table states n and its window")
    report.render(secs, head)


def main():
    try:
        for fn in (merge_line_once_across_two_passes, merge_date_rollover_at_midnight_utc, merge_line_stamp_both_forms,
                   merge_old_and_new_line_same_merge_same_epoch, merge_dated_yesterday_not_in_today, merge_mixed_file_old_lines_then_new,
                   merge_500_hold_refusals_one_started,
                   merge_refusal_classes, union_pending_pass_pending_three_events, union_launch_and_chain_lines,
                   queue_line_enters_and_leaves, hold_file_present_and_gone, signer_verdict_change_emits_once,
                   loop_state_only_on_change, collectors_survive_missing_files, evlog_loads_every_plugin, evlog_skips_a_stopped_host,
                   report_runs_on_empty_store, report_counts_from_a_seeded_store):
            case(fn)
    finally:
        shutil.rmtree(ROOT, ignore_errors=True)
    bad = [r for r in RESULTS if not r[1]]
    print(f"\n{len(RESULTS) - len(bad)} passed, {len(bad)} failed")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
