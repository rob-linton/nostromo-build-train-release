#!/usr/bin/env python3
"""test_script_coverage.py: train/bin/measure/script_coverage.py and the host sources in snapshot.py. Temp folders only:
no host is read, nothing is copied. Made 14 Dec 2026 (the Captain: every train script in the repo, under version control)."""
import re
import subprocess
import os, sys, tempfile, time
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "bin", "measure")); sys.path.insert(0, os.path.join(HERE, "..", "bin"))
sys.argv = [sys.argv[0]]
import script_coverage as C  # noqa: E402
import snapshot as S  # noqa: E402
fails = 0
def check(name, ok):
    global fails
    print(("PASS " if ok else "FAIL ") + name); fails += 0 if ok else 1

# "scov_", not "scov-": a /tmp/<prefix>-<8 chars>/ folder is a generated path
T = tempfile.mkdtemp(prefix="scov_"); src = os.path.join(T, "rr"); live = os.path.join(T, "live")
os.makedirs(os.path.join(src, "lintcut")); os.makedirs(os.path.join(src, "deep", "x")); os.makedirs(os.path.join(live, "rr"))
def put(p, body, age=0):
    os.makedirs(os.path.dirname(p), exist_ok=True); open(p, "w").write(body); t = time.time() - age; os.utime(p, (t, t))
srcs = [("rr", src, ["lintcut"])]
now = time.time()
put(os.path.join(src, "a.sh"), "echo a\n", 3600); put(os.path.join(live, "rr", "a.sh"), "echo a\n")
put(os.path.join(src, "b.sh"), "echo b2\n", 3600); put(os.path.join(live, "rr", "b.sh"), "echo b1\n")
put(os.path.join(src, "c.sh"), "echo c\n", 60)
put(os.path.join(src, "d.sh"), "echo d\n", 3600)
put(os.path.join(src, "lintcut", "e.sh"), "echo e\n", 3600); put(os.path.join(live, "rr", "lintcut", "e.sh"), "echo e\n")
put(os.path.join(src, "deep", "x", "f.sh"), "echo f\n", 3600)
put(os.path.join(src, "other", "g.sh"), "echo g\n", 3600)
k = lambda p: C.classify(p, srcs, now, live)[0]
check("same bytes in live/: RECORDED", k(os.path.join(src, "a.sh")) == "RECORDED")
check("other bytes, older than 20 min: DIFFERS", k(os.path.join(src, "b.sh")) == "DIFFERS")
check("new file not yet copied, under 20 min old: LAG", k(os.path.join(src, "c.sh")) == "LAG")
check("in a recorded place, never copied, old: MISSING", k(os.path.join(src, "d.sh")) == "MISSING")
check("an included subfolder: RECORDED", k(os.path.join(src, "lintcut", "e.sh")) == "RECORDED")
check("a folder the recorder does not read: MISSING", k(os.path.join(src, "other", "g.sh")) == "MISSING" and k(os.path.join(src, "deep", "x", "f.sh")) == "MISSING")
check("generated row scripts, product worktrees, cargo output, temp files: ELSEWHERE",
      all(C.classify(p, srcs, now, live)[0] == "ELSEWHERE" for p in ("/home/builduser/review_lane/detached/lane_six-1.sh", "/home/builduser/review_lane-4/remote-wt/abc/scripts/t.sh",
          "/home/builduser/review_lane-6/remote-target-l6/debug/build/x/out/w.sh", "/tmp/tmpab12cd.sh", "/home/reviewer/src/example-observer/bin/x.py")))
check("lane scratch: LANE", C.classify("/var/tmp/l10-runkeys.sh", srcs, now, live)[0] == "LANE" and C.classify("/tmp/l4-gatesel.py", srcs, now, live)[0] == "LANE")
check("staging areas: STAGED", C.classify("/var/tmp/bt-narrow-stage/x/slotpick.sh", srcs, now, live)[0] == "STAGED")
check("a train folder is not mistaken for lane scratch (/tmp/lane_six is not l<N>-)", C.LANE.search("/tmp/lane_six/postcut-rows-1.sh") is None)
check("a lane folder named l<N>/ is lane work (14 Dec: /var/tmp/l7/show-gates.sh)", C.classify("/var/tmp/l7/show-gates.sh", srcs, now, live)[0] == "LANE")
check("a mktemp test folder is generated (14 Dec: /var/tmp/test-tp-remedy.FY7uZ7/wdrive.sh)", C.classify("/var/tmp/test-tp-remedy.FY7uZ7/wdrive.sh", srcs, now, live)[0] == "ELSEWHERE")
check("a train folder ending in a 6-letter word is not taken for mktemp (/var/tmp/lane-nine/tipcheck/)", C.GENERATED.search("/var/tmp/lane-nine/tipcheck/run2.sh") is None and C.GENERATED.search("/var/tmp/example-lane/rr/x.sh") is None)
# remote
mir = os.path.join(T, "mirror"); C.MIRROR = mir
lines = [["worker_b", "rcmd:u", "/home/builduser/locks", "*.sh", "locks"], ["worker_b", "rcmd:u", "/home/builduser/opt/buildcheck/lib", "*/*", "buildcheck-lib"]]
put(os.path.join(mir, "worker_b", "locks", "slot-redis.sh"), "x"); put(os.path.join(mir, "worker_b", "buildcheck-lib", "50f4--buildcheck.sh"), "x")
rk = lambda p: C.remote_kind("worker_b", p, lines)[0]
check("host: a mirrored conf file: RECORDED", rk("/home/builduser/locks/slot-redis.sh") == "RECORDED")
check("host: a conf glob not mirrored yet: LAG", rk("/home/builduser/locks/rustc-sem.sh") == "LAG")
check("host: a bundle folder glob (*/*) maps to <dir>--<file>", rk("/home/builduser/opt/buildcheck/lib/50f4/buildcheck.sh") == "RECORDED")
check("host: a deeper file under a one-level glob is not covered", rk("/home/builduser/locks/sub/x.sh") == "MISSING")
check("host: a script in no conf line: MISSING", rk("/home/builduser/new-tool.sh") == "MISSING")
check("host: another host's line does not cover it", C.remote_kind("node_a", "/home/builduser/locks/slot-redis.sh", lines)[0] == "MISSING")
# snapshot host sources
conf = os.path.join(T, "hm.conf"); open(conf, "w").write("# c\nworker_b rcmd:u /a *.sh locks\nworker_b rcmd:u /b * tools\nnode_a ssh:x@y /c *.sh l9tc\n")
hs = S.host_sources(conf, "/m")
check("snapshot: one source per host, live/host-<name>, its subfolders in order", hs == [("host-node_a", "/m/node_a", ["l9tc"]), ("host-worker_b", "/m/worker_b", ["locks", "tools"])])
check("snapshot: no conf file, no host sources", S.host_sources(os.path.join(T, "none"), "/m") == [])
check("snapshot: the real conf names worker_b, node_a and node_b", {e[0] for e in S.host_sources()} >= {"host-worker_b", "host-node_a", "host-node_b-2"})
check("the real conf covers node_a ~/bin (L7's prepush-trim.py and its test, 16 Dec)", C.remote_kind("node_a", "/home/reviewer/bin/prepush-trim.py", C.conf_lines())[0] in ("RECORDED", "LAG"))
check("the real conf covers worker_b /home/builduser/REHEARSAL-44 (the release-44 rehearsal runner, 18 Dec)", C.remote_kind("worker_b", "/home/builduser/REHEARSAL-44/run-reh44-r1.sh", C.conf_lines())[0] in ("RECORDED", "LAG"))
check("the real conf covers worker_b REHEARSAL-44-R2/run (the second rehearsal runner, 18 Dec)", C.remote_kind("worker_b", "/home/builduser/REHEARSAL-44-R2/run/run-reh44-r1.sh", C.conf_lines())[0] in ("RECORDED", "LAG"))
check("a rehearsal's product checkout (REHEARSAL-*/run/wt/) is generated, 18 Dec", C.GENERATED.search("/home/builduser/REHEARSAL-44-R2/run/wt/scripts/build-single-binary.sh") is not None)
check("a rehearsal's own runner is not generated", C.GENERATED.search("/home/builduser/REHEARSAL-44-R2/run/run-reh44-r1.sh") is None)
check("L6's per-run step script /tmp/l6ob.<pid>.sh is generated (18 Dec, #87488 diagnostics)", C.GENERATED.search("/tmp/l6ob.2085093.sh") is not None)
check("its unexpanded source text /tmp/l6wk.$$.sh is generated too", C.GENERATED.search("/tmp/l6wk.$$.sh") is not None)
check("a named L6 script in /tmp is not generated by that rule (/tmp/l6pkgrun.sh)", C.GENERATED.search("/tmp/l6pkgrun.sh") is None)
check("a hand row's step file named by its row tag is generated (/tmp/l8ah.sh, 25 Dec)", C.GENERATED.search("/tmp/l8ah.sh") is not None and C.GENERATED.search("/tmp/l7yj.sh") is not None)
check("the same with the process number (/tmp/l8cl-3740678.sh, /tmp/l8bm.$$.sh, 25 Dec)", all(C.GENERATED.search(x) for x in ("/tmp/l8cl-3740678.sh", "/tmp/l8cl-$$.sh", "/tmp/l8bm.$$.sh")))
check("a named lane script in /tmp is still not generated (/tmp/l8show.sh)", C.GENERATED.search("/tmp/l8show.sh") is None)
check("a product checkout for a pre-push check is generated (prepush/wt/)", C.GENERATED.search("/home/reviewer/prepush/wt/scripts/test-lane.sh") is not None and C.GENERATED.search("/home/reviewer/prepush/run.sh") is None)
check("snapshot: the checkpoint scripts are sources", {"checkpoint-a", "checkpoint-b"} <= {e[0] for e in S.SOURCES})
check("a product worktree under gatearm/wt-<x>/ is generated (14 Dec: wt-16447-par)", C.GENERATED.search("/home/builduser/gatearm/wt-16447-par/scripts/test-lane.sh") is not None)
check("a mktemp tree nested in a lane arm folder is generated (/tmp/l6arm-x/tmp.s58radiGBi/)", C.GENERATED.search("/tmp/l6arm-m91jkarj/tmp.s58radiGBi/scripts/ci-isolated-test-runner.sh") is not None)
check("a host script under /opt is not generated (/opt/azurite-standin)", C.GENERATED.search("/opt/azurite-standin/azure-gated-row.sh") is None)
check("snapshot: the slot env files in /var/tmp/build-train/ec2 are recorded", any(e[0] == "build-train-gen1" and "ec2" in e[2] for e in S.SOURCES))
check("a Python mkdtemp folder /tmp/<prefix>-<8> is generated (14 Dec: mn1-mutant-j3u7bla8)", C.GENERATED.search("/tmp/mn1-mutant-j3u7bla8/S14.4-M/mock_mn1.py") is not None)
check("a Python mkdtemp lane arm folder is generated (14 Dec: /tmp/l6arm-on7su2j_/tmpt45gf9hi.sh)", C.GENERATED.search("/tmp/l6arm-on7su2j_/tmpt45gf9hi.sh") is not None)
check("a lane folder without the 8-character suffix is NOT generated (/tmp/lane_six/)", C.GENERATED.search("/tmp/lane_six/postcut-rows-4262.sh") is None)
check("lane 6's per-run package command /tmp/l6pkgcmd.<pid>.sh is generated (from s-l6pkm*.txt, 14 Dec)", C.GENERATED.search("/tmp/l6pkgcmd.670207.sh") is not None and C.GENERATED.search("/tmp/l6pkgcmd.$$.sh") is not None)
check("a script beside it in /tmp is not generated (/tmp/l6pkgcmd-run.sh)", C.GENERATED.search("/tmp/l6pkgcmd-run.sh") is None)
check("L6's web step copy /tmp/l6web.<pid>.sh is generated (22 Dec; source /tmp/lane_six/s-l2web-519e.txt)", C.GENERATED.search("/tmp/l6web.4190968.sh") is not None and C.GENERATED.search("/tmp/l6web.$$.sh") is not None)
check("the web step source /tmp/lane_six/s-l2web-519e.txt is recorded, and no other lane_six .txt", C.recorded_path("/tmp/lane_six/s-l2web-519e.txt", S.SOURCES) == "lane_six/s-l2web-519e.txt" and C.recorded_path("/tmp/lane_six/s-l6pkm1.txt", S.SOURCES) is None)
check("a remote lane's own product clone is not a train script (25 Dec: remote-l18)", C.remote_kind("node_b-2", "/home/reviewer/src/remote-l18/scripts/train-verdict-notice.sh", C.conf_lines())[0] == "ELSEWHERE")
check("another folder of the same user still reads as missing", C.remote_kind("node_b-2", "/home/reviewer/src/other/x.sh", C.conf_lines())[0] == "MISSING")
check("a four-letter name is still not generated by that rule (/tmp/l6abcd.1.sh)", C.GENERATED.search("/tmp/l6abcd.1.sh") is None)
PS = "rm -rf /var/tmp/xo-rr/train6-run.sh\n/usr/bin/find /var/tmp/a/b.sh -delete\nsudo rm /tmp/x/y.sh\nnice -n 19 du -sm /var/tmp/a/c.py\n" \
     "bash /var/tmp/lane-nine/amrun.sh\n/usr/bin/python3 /home/reviewer/x/w.py\nnice -n 19 bash /tmp/lane_six/q.sh\n/bin/sh /opt/rmtool.sh\n"
check("a command that only handles files names no running script (24 Dec, a disk clean-up)", not re.search(r"xo-rr|b\.sh|y\.sh|c\.py", C.running(PS)))
check("a shell, python or niced run still counts", all(x in C.running(PS) for x in ("amrun.sh", "w.py", "q.sh", "rmtool.sh")))
SH = subprocess.run(["bash", "-c", "grep -vE '" + C.NOT_RUNNING + "'"], input=PS, capture_output=True, text=True).stdout
check("the hosts' grep keeps the same lines", SH.split("\n")[:-1] == C.running(PS).split("\n")[:-1])
check("the remote scan is still valid shell", subprocess.run(["bash", "-n", "-c", C.SCAN]).returncode == 0 and "__NR__" not in C.SCAN)
print("SCRIPT-COVERAGE-TEST:", "PASS" if not fails else "FAIL %d" % fails); sys.exit(1 if fails else 0)
