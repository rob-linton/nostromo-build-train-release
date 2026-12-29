#!/usr/bin/env python3
"""Tests for the recorder's choice of files (train/bin/snapshot.py): which live files it copies into live/ and which it
never does. Everything is made-up files in a temp folder: the live train is never read. Run: python3 train/tests/test_snapshot.py"""
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "bin"))
import snapshot as S   # noqa: E402

fails = []
ALL_SOURCES = S.SOURCES


def check(name, cond):
    print(("PASS " if cond else "FAIL ") + name)
    if not cond:
        fails.append(name)


# 9 Dec 2026: the rule, pacing and class files had no history in the repo. Each by its exact name.
NEW = ["SCHED-V3-ON", "SCHED-V3-SHADOW", "SCHED-V3-READ", "SCHED-V3-HEAD", "SCHED-V3-FLOOR", "SCHED-V3-PLACE", "SCHED-V3-NEXT",
       "SCHED-V3-CAPHEAD", "SCHED-V3-LOAD1", "PICK-CHARGE-BY-KIND", "PICK-GAP", "PICK-LOAD-WEIGHT", "WHOLECRATE-WHEN-READY",
       "WHOLECRATE-GATEROW", "BACKLOG-CAP", "TL-HOLD-INT", "HOLD-INTEGRATION", "HOLD-MAIN", "class-release.txt", "class-members.txt",
       "class-onething.txt", "hold-exempt.txt", "required-rows.txt", "automerge-stopped.txt", "automerge-stopped.int.txt"]
for n in NEW:
    check("copied: rr/%s" % n, S.wanted(n, "rr"))
for n in ("LOAD-HOLD", "TL-CAP", "SLOTPICK-AVOID", "chain-order.txt", "void-rows.txt", "autocover.sh", "CHANGES.md", "build-vm-pool.tsv"):
    check("still copied: rr/%s" % n, S.wanted(n, "rr"))
# a copy set aside is not the live file: never copied
ASIDE = ["SCHED-V3-ON.tripped-20261207T010000Z", "SCHED-V3-PLACE.reverted-20261209T001930Z", "PICK-CHARGE-BY-KIND.withdrawn-20261209T002234Z",
         "PICK-CHARGE-BY-KIND.middle-braked-20261208T234535Z", "PICK-CHARGE-BY-KIND.before-20261206T052920Z", "SCHED-V3-NEXT.off-20261209T004016Z",
         "TL-CAP.bak-54-20261208T234204Z", "class-members.txt.bak-54-20261208T161652Z", "HOLD-MAIN.released-cut37-20261206T205435Z",
         "HOLD-INTEGRATION.lifted-20261206T094433Z", "PICK-LOAD-WEIGHT.new-r37", "SCHED-V3-LOAD1.tmp-54", "class-other.txt"]
for n in ASIDE:
    check("not copied: rr/%s" % n, not S.wanted(n, "rr"))
# state, not configuration: the picker rewrites its waiter list on every ask
check("not copied: rr/slotpick-waiters.tsv (state; it made every recorded change carry about a hundred lines)", not S.wanted("slotpick-waiters.tsv", "rr"))
check("not copied: rr/slotpick-waiters.tsv.v3pre.123", not S.wanted("slotpick-waiters.tsv.v3pre.123", "rr"))
check("not copied: rr/slot-expected-left.tsv (the tie-break table, rebuilt every 10 min); its builder and reader are", not S.wanted("slot-expected-left.tsv", "rr") and S.wanted("slot-expected-left-build.py", "rr") and S.wanted("slotpick-tiebreak.py", "rr"))
check("not copied: a log, a json, a lock", not any(S.wanted(n, "rr") for n in ("automerge.log", "class-ready-prs.json", "automerge-queue.txt.lock")))
# v3's state folder: its control files by exact name, nothing else
check("L6's load brake is recorded by exact name (example-lane/l6-load-brake.sh, 23 Dec)", any(e[0] == "example-lane" and len(e) > 3 and S.wanted("l6-load-brake.sh", e[0], e[3]) and not S.wanted("autolaunch-d0.sh", e[0], e[3]) for e in S.SOURCES))
ONLY = [e for e in S.SOURCES if e[0] == "train-v3"]
check("the train-v3 source exists, takes the sched folder, and has an ONLY pattern", len(ONLY) == 1 and len(ONLY[0]) == 4 and ONLY[0][2] == ["sched"])
only = ONLY[0][3] if ONLY else None
for n in ("REAPER-NEVER", "REAPER-MODE", "SCHED-GUARD-OFF", "HUNG-ROW-KNOWN-SLOW", "PINNED"):
    check("copied: train-v3/%s" % n, S.wanted(n, "train-v3", only))
for n in ("STATUS.md", "ALERTS.jsonl", "state.db", "pick.py", "sched-decisions.jsonl", "load-spikes.log", "REAPER-NEVER.bak-54-20261208T150825Z",
          "REAPER-NEVER-2", "XREAPER-MODE", "live.html", "charge-runs.jsonl", "backlog-prs.txt"):
    check("not copied: train-v3/%s" % n, not S.wanted(n, "train-v3", only))
check("a source without an ONLY pattern is judged by the allow-list as before", S.wanted("x.sh", "rr") and not S.wanted("x.bin", "rr"))
check("unit files as before", S.wanted("train-evlog.service", "units") and not S.wanted("ssh-agent.service", "units"))

# collect() over a made-up tree
T = tempfile.mkdtemp(prefix="snap-test-")
try:
    rr, v3 = os.path.join(T, "rr"), os.path.join(T, "v3")
    os.makedirs(rr)
    os.makedirs(os.path.join(v3, "sched"))
    for n, text in (("SCHED-V3-HEAD", "mode on\n"), ("PICK-GAP", "gap 30\n"), ("class-release.txt", "#86080\n"), ("slotpick-waiters.tsv", "a\tb\n"),
                    ("PICK-GAP.reverted-20261206T095801Z", "x\n"), ("autocover.sh", "#!/bin/bash\n"), ("TL-CAP", "6\n"),
                    ("hold-exempt.txt", "token ghp_" + "A" * 30 + "\n")):
        open(os.path.join(rr, n), "w").write(text)
    for n, text in (("REAPER-NEVER", "tag:cut\n"), ("STATUS.md", "# page\n"), ("state.db", "x"), ("sched/PINNED", "abc\n"), ("sched/pick.py", "print(1)\n")):
        open(os.path.join(v3, n), "w").write(text)
    os.symlink(os.path.join(rr, "TL-CAP"), os.path.join(rr, "SCHED-V3-ON"))      # a link is never followed
    S.SOURCES = [("rr", rr, []), ("train-v3", v3, ["sched"], only), ("gone", os.path.join(T, "absent"), [])]
    files, skipped = S.collect()
    check("collect: exactly the wanted files, under their live/ names",
          sorted(files) == ["rr/PICK-GAP", "rr/SCHED-V3-HEAD", "rr/TL-CAP", "rr/autocover.sh", "rr/class-release.txt", "train-v3/REAPER-NEVER", "train-v3/sched/PINNED"])
    check("collect: a control file that matches a secret pattern is listed and not copied",
          any(p.endswith("hold-exempt.txt") and "SECRET" in why for p, why in skipped) and "rr/hold-exempt.txt" not in files)
    check("collect: an absent source folder is listed, not an error", any(why == "source folder absent" for _, why in skipped))
finally:
    shutil.rmtree(T, ignore_errors=True)



# 9 Dec 2026: one flagged file must not stop the whole record. A made-up repo, a made-up live folder and a made-up scan
# script that fails when a STAGED added line contains the word FLAGME (as the real scan reads only staged lines).
import subprocess  # noqa: E402


def _run(args, cwd, env=None):
    return subprocess.run(args, cwd=cwd, capture_output=True, text=True, env=env)


def _repo():
    T = tempfile.mkdtemp(); R = os.path.join(T, "repo"); os.makedirs(os.path.join(R, "live", "rr"))
    for a in (["git", "init", "-q", "-b", "main"], ["git", "config", "user.email", "t@example.invalid"], ["git", "config", "user.name", "t"], ["git", "config", "commit.gpgsign", "false"]):
        _run(a, R)
    open(os.path.join(R, "live", "rr", "a.sh"), "w").write("echo a v1\n"); open(os.path.join(R, "live", "rr", "b.sh"), "w").write("echo b v1\n")
    _run(["git", "add", "-A"], R); _run(["git", "commit", "-q", "-m", "base"], R)
    scan = os.path.join(T, "scan.sh")
    open(scan, "w").write("#!/bin/bash\n! git diff --cached -U0 | grep -q '^+.*FLAGME'\n")
    return T, R, scan


def _pass(R, scan, edits):
    """Apply edits to live/ as a snapshot pass would have copied them, then run the commit half of main() on them."""
    added, changed = [], []
    for rel, text in edits.items():
        p = os.path.join(R, "live", rel); new = not os.path.exists(p)
        open(p, "w").write(text); (added if new else changed).append(rel)
    git = ["git", "-C", R]
    _run(git + ["add", "-A", "live"], R)
    scanned = lambda: subprocess.run(["bash", scan], cwd=R, capture_output=True, text=True)
    if scanned().returncode == 0:
        return "clean", []
    _run(git + ["reset", "-q", "--", "live"], R)
    fl = S.isolate_flagged(git, R, changed + added, scanned)
    return "flagged", fl


T, R, scan = _repo()
kind, fl = _pass(R, scan, {"rr/a.sh": "echo a v2\n", "rr/b.sh": "echo b v2 key=FLAGME\n", "rr/c.sh": "echo c new\n"})
check("a pass with one flagged file among three: the flagged one is found, by path only", (kind, fl) == ("flagged", ["rr/b.sh"]))
check("isolating leaves nothing staged", _run(["git", "diff", "--cached", "--name-only"], R).stdout.strip() == "")
S.put_back(["git", "-C", R], R, "rr/b.sh")
check("the flagged file's copy is put back to the last recorded form", open(os.path.join(R, "live", "rr", "b.sh")).read() == "echo b v1\n")
_run(["git", "add", "-A", "live"], R)
check("with it out, the scan passes and the other two are staged", subprocess.run(["bash", scan], cwd=R).returncode == 0
      and sorted(_run(["git", "diff", "--cached", "--name-only"], R).stdout.split()) == ["live/rr/a.sh", "live/rr/c.sh"])
_run(["git", "commit", "-q", "-m", "pass"], R)
check("the checkout is clean afterwards (an ordinary pull would work)", _run(["git", "status", "--short"], R).stdout.strip() == "")
kind, fl = _pass(R, scan, {"rr/new.sh": "token FLAGME\n", "rr/a.sh": "echo a v3\n"})
check("a flagged NEW file is found", (kind, fl) == ("flagged", ["rr/new.sh"]))
S.put_back(["git", "-C", R], R, "rr/new.sh")
check("a flagged file that was never recorded is removed from live/", not os.path.exists(os.path.join(R, "live", "rr", "new.sh")))
_run(["git", "add", "-A", "live"], R); _run(["git", "commit", "-q", "-m", "pass2"], R)
kind, fl = _pass(R, scan, {"rr/a.sh": "FLAGME one\n", "rr/b.sh": "FLAGME two\n"})
check("two flagged files: both are named", (kind, sorted(fl or [])) == ("flagged", ["rr/a.sh", "rr/b.sh"]))
for rel in fl:
    S.put_back(["git", "-C", R], R, rel)
check("with every changed file flagged the checkout is back to the record", _run(["git", "status", "--short"], R).stdout.strip() == "")
many = {f"rr/m{i}.sh": "fine\n" for i in range(150)}; many["rr/m77.sh"] = "FLAGME x\n"
kind, fl = _pass(R, scan, many)
check("one flagged file among 150 is found (30 Dec 2026: over 80 files the pass was blocked)", (kind, fl) == ("flagged", ["rr/m77.sh"]))
for rel in many:
    S.put_back(["git", "-C", R], R, rel)
open(scan, "w").write("#!/bin/bash\n[ $(git diff --cached --name-only | wc -l) -lt 2 ]\n")      # flags only when two or more files are staged together
kind, fl = _pass(R, scan, {"rr/a.sh": "one\n", "rr/b.sh": "two\n"})
check("flagged together but no single file flagged alone: it cannot say (blocked, never guessed)", (kind, fl) == ("flagged", None))
shutil.rmtree(T)
src = open(os.path.join(os.path.dirname(HERE), "bin", "snapshot.py")).read()
check("the recorder never prints the scan's text for a skipped file, only its path", 'print("SNAPSHOT-SECRET-SCAN-SKIPPED", rel)' in src)
check("it never uses stash, checkout or a hard reset", not any(w in src for w in ('"stash"', '"checkout"', '"--hard"')))
check("no line of the recorder prints the scan's stdout or stderr", "r.stdout + r.stderr" not in src and "r2.stdout + r2.stderr" not in src)


# the whole pass, end to end: main() with --commit on a made-up repo and a made-up live source
import contextlib, io  # noqa: E402


def _main(R, scan):
    old_argv, old_src, old_env = sys.argv, S.SOURCES, os.environ.get("SNAPSHOT_SECRET_SCAN")
    sys.argv = ["snapshot.py", "--commit", "--repo", R]; os.environ["SNAPSHOT_SECRET_SCAN"] = scan
    buf = io.StringIO()
    try:
        with contextlib.redirect_stdout(buf):
            rc = S.main()
    finally:
        sys.argv, S.SOURCES = old_argv, old_src
        if old_env is None:
            os.environ.pop("SNAPSHOT_SECRET_SCAN", None)
        else:
            os.environ["SNAPSHOT_SECRET_SCAN"] = old_env
    return rc, buf.getvalue()


T, R, scan = _repo()
SRC = os.path.join(T, "src-rr"); os.makedirs(SRC)
for n, text in (("a.sh", "echo a v2\n"), ("b.sh", "echo b v2 key=FLAGME\n"), ("c.sh", "echo c new\n")):
    open(os.path.join(SRC, n), "w").write(text)
S.SOURCES = [("rr", SRC, [])]
rc, out = _main(R, scan)
S.SOURCES = [("rr", SRC, [])]
log = _run(["git", "log", "--oneline"], R).stdout.strip().split("\n")
show = _run(["git", "show", "--stat", "--format=", "HEAD"], R).stdout
check("end to end: one flagged file among three: the pass ends 0 and commits", rc == 0 and len(log) == 2 and "SNAPSHOT-COMMIT" in out)
check("it says which file it left out, and never the flagged text", "SNAPSHOT-SECRET-SCAN-SKIPPED rr/b.sh" in out and "FLAGME" not in out
      and "SNAPSHOT-SECRET-SCAN ok with 1 file(s) left out" in out)
check("the commit holds the two clean files and the skip list, not the flagged file", "live/rr/a.sh" in show and "live/rr/c.sh" in show and "live/SKIPPED.txt" in show and "b.sh" not in show)
check("the recorded copy of the flagged file is still the last recorded form", _run(["git", "show", "HEAD:live/rr/b.sh"], R).stdout == "echo b v1\n")
check("the skip list names it with the reason", "live/rr/b.sh\tSECRET-SCAN" in open(os.path.join(R, "live", "SKIPPED.txt")).read())
check("the checkout is clean after the pass", _run(["git", "status", "--short"], R).stdout.strip() == "")
check("no FLAGME anywhere in the repo's history", "FLAGME" not in _run(["git", "log", "-p", "--all"], R).stdout)
rc, out = _main(R, scan)
S.SOURCES = [("rr", SRC, [])]
check("the next pass, the file still flagged: ends 0, nothing new to record, the checkout still clean",
      rc == 0 and _run(["git", "status", "--short"], R).stdout.strip() == "" and len(_run(["git", "log", "--oneline"], R).stdout.strip().split("\n")) <= 3)
open(os.path.join(SRC, "b.sh"), "w").write("echo b v3  # allowed now\n")
rc, out = _main(R, scan)
S.SOURCES = [("rr", SRC, [])]
check("once the file no longer trips the scan it is recorded", rc == 0 and _run(["git", "show", "HEAD:live/rr/b.sh"], R).stdout.startswith("echo b v3")
      and "SECRET-SCAN" not in open(os.path.join(R, "live", "SKIPPED.txt")).read())
open(scan, "w").write("#!/bin/bash\necho SCANNER-SAYS-SECRET-TEXT; echo SCANNER-SAYS-SECRET-TEXT >&2\nexit 1\n")    # fails whatever is staged, and talks
open(os.path.join(SRC, "a.sh"), "w").write("echo a v9\n")
rc, out = _main(R, scan)
check("a blocked pass prints the code and the counts, never the scan's own output (it can carry the matched text)",
      "SCANNER-SAYS-SECRET-TEXT" not in out and "never printed" in out)
check("a scan that fails even with every file left out: blocked (rc 3), nothing committed, nothing left staged",
      rc == 3 and "SNAPSHOT-SECRET-SCAN-BLOCKED" in out and _run(["git", "diff", "--cached", "--name-only"], R).stdout.strip() == ""
      and _run(["git", "show", "HEAD:live/rr/a.sh"], R).stdout == "echo a v2\n")
shutil.rmtree(T)

# 25 Dec 2026: a file that goes between the listing and the copy (a hold lifted at that moment) ended the pass before its commit, 4 times in a week
T, R, scan = _repo()
SRC = os.path.join(T, "src-rr"); os.makedirs(SRC)
for n, text in (("a.sh", "echo a v2\n"), ("b.sh", "echo b v1\n"), ("gone.sh", "echo new and gone\n")):
    open(os.path.join(SRC, n), "w").write(text)
real_collect = S.collect


def _collect_then_lose(*names):
    def f():
        out = real_collect()
        for n in names:
            os.remove(os.path.join(SRC, n))
        return out
    return f


def _try():
    S.SOURCES = [("rr", SRC, [])]
    try:
        return _main(R, scan)
    except OSError as e:
        return "crashed: %s" % type(e).__name__, ""


S.collect = _collect_then_lose("gone.sh")
rc, out = _try()
S.collect = real_collect
check("a new file that goes before its copy: the pass still commits the rest", rc == 0 and _run(["git", "show", "HEAD:live/rr/a.sh"], R).stdout == "echo a v2\n")
check("the file that went is in the skip list, and not in the commit's message", "gone.sh" in open(os.path.join(R, "live", "SKIPPED.txt")).read()
      and "gone.sh" not in _run(["git", "log", "-1", "--format=%B"], R).stdout)
check("nothing is left staged or changed, so a pull works", _run(["git", "status", "--short"], R).stdout.strip() == "")
S.collect = _collect_then_lose("b.sh")
rc, out = _try()
S.collect = real_collect
check("a recorded file that goes in the same moment: the pass ends 0 and its last copy stays", rc == 0 and _run(["git", "show", "HEAD:live/rr/b.sh"], R).stdout == "echo b v1\n")
rc, out = _try()
check("the next pass records that it was removed", rc == 0 and "REMOVED rr/b.sh" in out and _run(["git", "show", "HEAD:live/rr/b.sh"], R).returncode != 0)
# 30 Dec 2026: a pass that was blocked leaves its copies in live/; the next pass finds the flagged one unchanged, so it is in none of its lists
open(os.path.join(SRC, "left.sh"), "w").write("FLAGME\n"); open(os.path.join(R, "live", "rr", "left.sh"), "w").write("FLAGME\n")
open(os.path.join(SRC, "a.sh"), "w").write("echo a v3\n")
rc, out = _try()
check("a flagged file left by a blocked pass is named, and the rest is recorded", rc == 0 and "SNAPSHOT-SECRET-SCAN-SKIPPED rr/left.sh" in out
      and _run(["git", "show", "HEAD:live/rr/a.sh"], R).stdout == "echo a v3\n" and _run(["git", "show", "HEAD:live/rr/left.sh"], R).returncode != 0)
check("and the checkout is clean, so a pull works again", _run(["git", "status", "--short"], R).stdout.strip() == "")
shutil.rmtree(T)


S.SOURCES = ALL_SOURCES      # the made-up passes above put their own in its place
# 13 Dec 2026: switch files, lane 6's change log and the control lists of rr/ are copied; FLEET-LOGINS and set-aside copies never
for n in ("CI-OFF", "CLIPPY-AT-CUT", "COVER-ONE-ROW", "GATES34-SCHEDULED", "UNION-STEPS-OFF", "KEPT-WT-OFF", "OVER-BUDGET-ALLOW",
          "CHANGES", "CUT3-KEEP.txt", "HOLD-15502.txt", "moved-to-cut.txt", "anchors-baseline.txt", "headgate-allow.txt",
          "security-gates.txt"):
    check("switch/control copied: rr/%s" % n, S.wanted(n, "rr"))
for n in ("FLEET-LOGINS", "CI-OFF.bak-l6-20261212T000000Z", "HOLD-16411.released-20261213T072443Z.txt", "slotpick-recent.txt",
          "tags-interim.txt", "automerge-merged.txt"):
    check("not copied: rr/%s" % n, not S.wanted(n, "rr"))
check("13 Dec 2026: a NEW all-capitals switch in rr/ is copied too (was refused when only exact names were copied)", S.wanted("SCHED-V3-XYZ", "rr"))
check("29 Dec 2026, A329: the build machine's cmake file is copied, a name beside it is not", S.wanted("cmake", "host-worker_b") and not S.wanted("cmake.bak-l6-20261229T014800Z", "host-worker_b") and not S.wanted("cargo", "host-worker_b"))
check("A329: host-mirror.conf names that one file, never the whole folder", any(l.split()[2:5] == ["/home/builduser/.cargo/bin", "cmake", "cargo-bin"] for l in open(os.path.join(os.path.dirname(S.__file__), "host-mirror.conf")) if len(l.split()) >= 5) and "/home/builduser/.cargo/bin *" not in open(os.path.join(os.path.dirname(S.__file__), "host-mirror.conf")).read())
check("switch names only in rr: lane-nine/CI-OFF not copied", not S.wanted("CI-OFF", "lane-nine"))
check("rr subfolders include lintcut, autoarm, lane_six-durable",
      all(x in [e for e in S.SOURCES if e[0] == "rr"][0][2] for x in ("lintcut", "autoarm", "lane_six-durable")))
check("the tip check's and the offload folders are recorded (lane-nine/tipcheck, offload, 14 Dec)", all(x in [e for e in S.SOURCES if e[0] == "lane-nine"][0][2] for x in ("tipcheck", "offload")))

print("%d failed" % len(fails) if fails else "SNAPSHOT-TEST: PASS")
sys.exit(1 if fails else 0)
