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
print("%d passed, %d failed" % (ok_n, fail_n))
import shutil; shutil.rmtree(d, ignore_errors=True)
sys.exit(1 if fail_n else 0)
