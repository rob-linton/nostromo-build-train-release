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
         "HOLD-INTEGRATION.lifted-20261206T094433Z", "PICK-LOAD-WEIGHT.new-r37", "SCHED-V3-LOAD1.tmp-54", "class-other.txt", "SCHED-V3-XYZ"]
for n in ASIDE:
    check("not copied: rr/%s" % n, not S.wanted(n, "rr"))
# state, not configuration: the picker rewrites its waiter list on every ask
check("not copied: rr/slotpick-waiters.tsv (state; it made every recorded change carry about a hundred lines)", not S.wanted("slotpick-waiters.tsv", "rr"))
check("not copied: rr/slotpick-waiters.tsv.v3pre.123", not S.wanted("slotpick-waiters.tsv.v3pre.123", "rr"))
check("not copied: a log, a json, a lock", not any(S.wanted(n, "rr") for n in ("automerge.log", "class-ready-prs.json", "automerge-queue.txt.lock")))
# v3's state folder: its control files by exact name, nothing else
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

print("%d failed" % len(fails) if fails else "SNAPSHOT-TEST: PASS")
sys.exit(1 if fails else 0)
