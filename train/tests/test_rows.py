#!/usr/bin/env python3
"""test_rows.py: the read-only rows command (train/bin/rows.py) on a temporary store and placement log."""
import os, sqlite3, sys, tempfile, json
sys.dont_write_bytecode = True
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin"))
import rows as R  # noqa: E402

ok_n = fail_n = 0
def ok(what, cond):
    global ok_n, fail_n
    if cond: ok_n += 1; print("PASS", what)
    else: fail_n += 1; print("FAIL", what)

d = tempfile.mkdtemp(prefix="rows-test.")
db = os.path.join(d, "state.db"); c = sqlite3.connect(db)
c.execute("CREATE TABLE rows (tag TEXT PRIMARY KEY, host TEXT, slot TEXT, sha8 TEXT, sha TEXT, stem TEXT, kind TEXT, pr INTEGER, queued_at INTEGER, started_at INTEGER, ended_at INTEGER, state TEXT, rc INTEGER, steps TEXT, secs INTEGER)")
c.execute("CREATE TABLE changes (pr INTEGER PRIMARY KEY, head TEXT, state TEXT)")
H1, H0 = "aa2dd422" + "a" * 32, "11111111" + "b" * 32
for t, h, pr, steps, st in (("l2dsg-aa2dd422-9", H1, 16100, [[0, "T:a"], [0, "T:b"]], "ended"),
                            ("l2dr-aa2dd422-x", H1, 16100, [[0, "T:a"], [1, "T:c"]], "ended"),
                            ("l2ds-aa2dd422-y", H1, 16100, [[0, "T:a"], [143, "T:d"]], "ended"),
                            ("l2dq-aa2dd422-z", H1, 16100, [], "running"),
                            ("l2dsg-11111111-9", H0, 16100, [[0, "T:a"]], "ended"),
                            ("other-7cbf4f6x-1", "af7c7fd" + "c" * 33, 1, [[0, "T:a"]], "ended")):
    c.execute("INSERT INTO rows VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", (t, "worker_b", t.rsplit("-", 1)[1], h[:8], h, t.rsplit("-", 1)[0], "lane", pr, 100, 100, 200, st, 0, json.dumps(steps), 600))
c.execute("INSERT INTO changes VALUES (16100, ?, 'OPEN')", (H1,)); c.commit()
r = sqlite3.connect("file:%s?mode=ro" % db, uri=True)

ok("verdict words", [R.verdict(json.dumps(s))[0] for s in ([[0, "a"]], [[0, "a"], [1, "b"]], [[0, "a"], [143, "b"]], [], [[-9, "x"]], [[0, "a"], [2, "b"], [137, "c"]])] == ["green", "red", "stopped", "none", "stopped", "red"])
ok("verdict lines", R.verdict(json.dumps([[0, "T:a"], [1, "T:b"]]))[1] == ["== rc=0 T:a", "== rc=1 T:b"])
w, rs, hs = R.find(r, "aa2dd422")
ok("by commit: the four rows at that head, not a near commit", sorted(x["tag"] for x in rs) == ["l2dq-aa2dd422-z", "l2dr-aa2dd422-x", "l2ds-aa2dd422-y", "l2dsg-aa2dd422-9"] and hs == ["aa2dd422"])
w, rs, hs = R.find(r, H1)
ok("by the whole commit", len(rs) == 4)
w, rs, hs = R.find(r, "16100")
ok("by number: rows at the head now only", len(rs) == 4 and hs == ["aa2dd422"] and "OPEN" in w)
w, rs, hs = R.find(r, "16100", all_heads=True)
ok("by number with --all-heads: the earlier head too", len(rs) == 5 and set(hs) == {"aa2dd422", "11111111"})
w, rs, hs = R.find(r, "l2dsg")
ok("by stem: both heads", sorted(x["tag"] for x in rs) == ["l2dsg-11111111-9", "l2dsg-aa2dd422-9"])
w, rs, hs = R.find(r, "l2dsg-aa2dd422")
ok("by stem and commit", [x["tag"] for x in rs] == ["l2dsg-aa2dd422-9"])
w, rs, hs = R.find(r, "l2dsg-aa2dd422-9")
ok("by tag", [x["tag"] for x in rs] == ["l2dsg-aa2dd422-9"])
w, rs, hs = R.find(r, "16999")
ok("an unknown number: no rows, says not in the store", rs == [] and "not in the store" in w)
for bad in ("x; rm -rf ~", "$(id)", "a'b", "A" * 100, "../etc", "l2 dsg"):
    ok("a bad argument is refused: %r" % bad[:12], R.find(r, bad.lower())[0] is None or bad.lower() in ("l2 dsg",) and R.find(r, bad.lower())[0] is None)
pl = os.path.join(d, "placements.log")
open(pl, "w").write("2026-12-09T03:53:29Z NOT-LAUNCHED l4mfgt-6bbee7f2 pr=- head=6bbee7f2 why=error :: x\n"
                    "2026-12-09T03:53:30Z LAUNCHED l4mfgt-6bbee7f2 worker_b 4 pr=- head=6bbee7f2\n"
                    "2026-12-09T03:54:00Z NOT-LAUNCHED other-99999999 pr=- head=99999999 why=error :: y\n")
nl = R.not_launched(["6bbee7f2"], pl)
ok("placements: the not-launched line at that head only", len(nl) == 1 and "l4mfgt-6bbee7f2" in nl[0])
ok("placements: no heads, nothing", R.not_launched([], pl) == [])
calls = []
def fake(host, cmd):
    calls.append((host, cmd)); return "l2dsg-aa2dd422-9 == rc=0 T:a\nl2dsg-aa2dd422-9 DETACHED-END rc=0\nstranger x\n"
got = R.host_logs([{"tag": "l2dsg-aa2dd422-9", "host": "worker_b"}, {"tag": "bad;tag", "host": "worker_b"}, {"tag": "t2", "host": None}], run=fake)
ok("host logs: one call per host, bad tags never sent", len(calls) == 1 and "bad;tag" not in calls[0][1] and got == {"l2dsg-aa2dd422-9": ["== rc=0 T:a", "DETACHED-END rc=0"]})
def boom(host, cmd): raise OSError("x")
ok("host logs: a host that cannot be read is said", R.host_logs([{"tag": "t1", "host": "worker_a"}], run=boom) == {"t1": ["(log not read: OSError)"]})
os.environ["TRAIN_V3_STATE"] = d
ok("main: exit 0 with rows, 1 with none, 2 on a bad argument", (R.main(["aa2dd422"]), R.main(["16999"]), R.main(["$(id)"])) == (0, 1, 2) if (setattr(R, "STATE", d) or True) else False)

# --- false-green fix (L6 12 Dec, XO): GREEN only with row rc 0 AND recorded steps == planned steps ---
ld = os.path.join(d, "launch"); os.makedirs(ld)
G17 = " ".join("scripts/g%d.sh" % i for i in range(17))
json.dump({"tag": "l6rw86058-e8e4f50b-2c", "script": "/var/tmp/example-lane/rr/queue-X-gaterow.sh",
           "args": "6a733183f45e94b0027f8d43beb67879f4397d6f l6rw86058 '%s'" % G17}, open(os.path.join(ld, "l6rw86058-e8e4f50b-2c.json"), "w"))
json.dump({"tag": "l6cv86058-a1c27178-j", "script": "/tmp/lane_six/queue-X-l1-rows-run.sh",
           "args": ["l6cv86058", "a1c27178" + "0" * 32, "T:a|(x)", "T:b|(y)", "T:c|(z)"]}, open(os.path.join(ld, "l6cv86058-a1c27178-j.json"), "w"))
json.dump({"tag": "gatedw1-aaaaaaaa-m", "script": "/var/tmp/example-lane/rr/queue-X-gated-nx.sh", "args": "a b"}, open(os.path.join(ld, "gatedw1-aaaaaaaa-m.json"), "w"))
ok("planned: a gate row plans one step per gate (17)", R.planned_count("l6rw86058-e8e4f50b-2c", d) == 17)
ok("planned: a named row plans one step per T: argument (3)", R.planned_count("l6cv86058-a1c27178-j", d) == 3)
ok("planned: a gated row's record does not say (None)", R.planned_count("gatedw1-aaaaaaaa-m", d) is None)
ok("planned: no record, or a bad tag, is None", R.planned_count("nosuch-11111111-x", d) is None and R.planned_count("$(id)", d) is None)
st = lambda n, rc=0: json.dumps([[rc, "T:g%d" % i] for i in range(n)])
w = R.row_word({"state": "ended", "rc": 143, "steps": st(5)}, 17)
ok("THE row: 5 of 17 gates, killed rc 143 -> STOPPED 5/17, not green (got %s)" % w, w.startswith("STOPPED 5/17") and "GREEN" not in w)
w = R.row_word({"state": "ended", "rc": 0, "steps": st(17)}, 17)
ok("a full rc 0 row: 17 of 17 steps rc 0 -> GREEN 17/17 (got %s)" % w, w == "GREEN 17/17")
w = R.row_word({"state": "ended", "rc": 0, "steps": st(5)}, 17)
ok("a truncated log: ended rc 0 but 5 of 17 steps -> INCOMPLETE 5/17, not green (got %s)" % w, w == "INCOMPLETE 5/17")
w = R.row_word({"state": "ended", "rc": 0, "steps": st(1)}, None)
ok("no planned count -> UNVERIFIED, not green (got %s)" % w, w.startswith("UNVERIFIED 1/?") and "GREEN" not in w)
w = R.row_word({"state": "ended", "rc": 1, "steps": st(3)}, 3)
ok("all steps rc 0 but row rc 1 -> RED (row rc=1) (got %s)" % w, w == "RED 3/3 (row rc=1)")
w = R.row_word({"state": "ended", "rc": None, "steps": st(3)}, 3)
ok("ended with no row rc -> UNVERIFIED (got %s)" % w, w.startswith("UNVERIFIED 3/3"))
w = R.row_word({"state": "ended", "rc": 0, "steps": json.dumps([[0, "a"], [101, "b"]])}, 2)
ok("a red step -> RED 2/2 (got %s)" % w, w == "RED 2/2")
w = R.row_word({"state": "ended", "rc": 0, "steps": st(4)}, 3)
ok("more steps than planned -> UNVERIFIED, not green (got %s)" % w, w.startswith("UNVERIFIED 4/3"))
w = R.row_word({"state": "running", "rc": None, "steps": json.dumps([[0, "a"], [101, "b"]])}, 8)
ok("running with a red step says so (got %s)" % w, w == "RUNNING 2/8, RED STEP")
ok("not-run and queued rows", R.row_word({"state": "notrun", "rc": 1, "steps": "[]"}, None) == "NOT-RUN 0/?" and R.row_word({"state": "queued", "steps": "[]"}, 3) == "QUEUED")
def fake2(host, cmd):
    return "gatedw1-aaaaaaaa-m == rc=0 T:x\ngatedw1-aaaaaaaa-m DETACHED-END rc=0\ngatedw1-aaaaaaaa-m PLANNED 1\n"
g2 = R.host_logs([{"tag": "gatedw1-aaaaaaaa-m", "host": "worker_a"}], run=fake2)
ok("host logs: the PLANNED line comes back with the tag", g2 == {"gatedw1-aaaaaaaa-m": ["== rc=0 T:x", "DETACHED-END rc=0", "PLANNED 1"]})
seen = []
R.host_logs([{"tag": "gatedw1-aaaaaaaa-m", "host": "worker_a"}], run=lambda h, cmd: seen.append(cmd) or "")
ok("host logs: the planned count reads <tag>.in first, then <tag>.sh", "p=$t.in" in seen[0] and "p=$t.sh" in seen[0] and "sort -u | wc -l" in seen[0])
# main end to end: the stopped row prints STOPPED 5/17 and no GREEN, the full row GREEN 17/17
c.execute("INSERT INTO rows VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", ("l6rw86058-e8e4f50b-2c", "worker_b", "2c", "e8e4f50b", "e8e4f50b" + "d" * 32, "l6rw86058", "lane", 86058, 100, 100, 200, "ended", 143, st(5), 600)); c.commit()
import io, contextlib
R.RR = d; buf = io.StringIO()
with contextlib.redirect_stdout(buf): R.main(["l6rw86058-e8e4f50b-2c"])
o = buf.getvalue()
ok("main: the killed row prints STOPPED 5/17 and never GREEN", "STOPPED 5/17" in o and "GREEN" not in o)
print("%d passed, %d failed" % (ok_n, fail_n))
import shutil; shutil.rmtree(d, ignore_errors=True)
sys.exit(1 if fail_n else 0)
