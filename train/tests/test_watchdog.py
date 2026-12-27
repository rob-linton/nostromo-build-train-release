#!/usr/bin/env python3
"""Tests for train/bin/watchdog.py and v3's units. Run: python3 train/tests/test_watchdog.py
Prints PASS/FAIL per case and exits non-zero on any FAIL. Everything runs in a temp folder: the live train, the real
state store and systemd are never touched (process list, unit states, the agent answer and GitHub quota are injected).
"""
import calendar
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
import traceback

TMP = tempfile.mkdtemp(prefix="wd-test-")
RR, STAGE89, LANE_SIX, STATE = (os.path.join(TMP, d) for d in ("rr", "stage89", "lane_six", "state"))
for d in (RR, os.path.join(STAGE89, "union"), LANE_SIX, STATE):
    os.makedirs(d)
open(os.path.join(RR, "placements.log"), "w").close()   # lane 6's launchers write it; absent, PLACEMENTS-UNREAD warns (test_placements.py)
# trainlib and the watchdog read their paths at import: point them at the temp folder first
os.environ.update(TRAIN_V3_STATE=STATE, TRAIN_RR=RR, TRAIN_STAGE89=STAGE89, TRAIN_LANE_SIX=LANE_SIX)
for k in [k for k in os.environ if k.startswith("TRAIN_WD_")]:
    del os.environ[k]   # the tests assert the default thresholds
os.environ["TRAIN_WD_PAIRWATCH_RESULTS"] = os.path.join(STATE, "pairwatch-results.log")   # never the live pair-watch file
os.environ["TRAIN_WD_OPTIONAL_RESULTS"] = os.path.join(STATE, "optional-results.log")     # never the live optional run's file
# no test asks GitHub: until 26 Dec 2026 one run of this file made 18 GraphQL and 18 REST requests of the allowance the signer lives on
os.mkdir(os.path.join(TMP, "bin"))
with open(os.path.join(TMP, "bin", "gh"), "w") as fh:
    fh.write("#!/bin/sh\nexit 1\n")
os.chmod(os.path.join(TMP, "bin", "gh"), 0o755)
os.environ["PATH"] = os.path.join(TMP, "bin") + os.pathsep + os.environ["PATH"]
os.environ["TRAIN_WD_MODELCHECK_LOG"] = os.path.join(TMP, "modelcheck.log")             # never the observer's live log
open(os.environ["TRAIN_WD_MODELCHECK_LOG"], "w").close()
os.environ["TRAIN_WD_MEM_SAMPLES"] = os.path.join(STATE, "mem-samples.log")               # never the live sampler file

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(REPO, "train", "bin"))
sys.path.insert(0, os.path.join(REPO, "train", "lib"))
import trainlib as T   # noqa: E402
import envdeny as E    # noqa: E402
# the recorder's skip list is read from the checkout the watchdog runs from: the tests point it at an empty folder, so the
# repo's own live/SKIPPED.txt never leaks into a test (the rule's own case passes its folders explicitly)
os.environ["TRAIN_BT_REPO"] = tempfile.mkdtemp(prefix="wd-no-repo-")
# the planner of guest rows (loaded by the watchdog for GUEST-WAITING) has a GitHub read of its own, which the watchdog
# must never use: its command is pointed at a path that does not exist, so a call would fail here, loudly
os.environ["TRAIN_GH"] = os.path.join(TMP, "no-github-in-a-test")
os.environ.pop("TRAIN_V3_CACHE", None)
import watchdog as W   # noqa: E402

NOW = 1796520000

# Every pass in this file runs on made-up facts. Two facts added on 9 Dec 2026 would otherwise be read from the box the
# tests run on: the load sampler's log (absent in the temp state folder, which is itself an alert) and the state of lane
# 6's timer (the LIVE one). A pass that does not inject them gets a sampler reading 30 s before the pass and no timers;
# the cases that test those two facts inject their own, and two cases below read them through the real functions.
_real_gather = W.gather


def _gather(c, now=None, inject=None, dry=False):
    inj = dict(inject or {})
    inj.setdefault("sampler_m", (now if now is not None else NOW) - 30)
    inj.setdefault("timers", {})
    return _real_gather(c, now=now, inject=inj, dry=dry)


W.gather = _gather
# command lines as they run on the fleet box today (6 Dec), one per loop
PROCS = {
    "merge-main": "bash automerge-loop2.sh",
    "merge-int": f"bash {STAGE89}/amrun.sh",
    "signer": "bash ./autosign-timer.sh",
    "union-prune": "bash ./union-prune-loop.sh",
    "autocover": "/usr/bin/bash /var/tmp/example-lane/rr/autocover-loop.sh",
    "slot-mover": "python3 slot-mover.py",
    "guest-intake": "/usr/bin/bash -c while :; do timeout 900 python3 /var/tmp/example-lane/rr/guest-intake.py >> x 2>&1; sleep 120; done",
    "rampg-avoid-sync": "/usr/bin/bash /var/tmp/example-lane/rr/rampg-avoid-sync.sh",
    "build-agent": "ssh-agent -a /run/user/1000/nostromo-build.agent",
}


def procs(without=()):
    return [{"pid": 1000 + i, "cmd": cmd, "start": NOW - 7200, "cwd": "/"} for i, (n, cmd) in enumerate(PROCS.items())
            if n not in without]


def host(name, **kw):
    h = {"host": name, "reachable": 1, "load5": 80.0, "running": 5, "queued": 0, "disk_free_gb": 4000.0, "updated_at": NOW - 30}
    h.update(kw)
    return h


def row(tag, state="queued", age=0, host="worker_a", kind="lane", **kw):
    r = {"tag": tag, "host": host, "kind": kind, "pr": 15000, "state": state, "queued_at": NOW - age, "launched_at": NOW - age,
         "started_at": None, "log_mtime": NOW - 10, "steps": '[[0, "T:one"]]'}
    r.update(kw)
    return r


def healthy(without=(), units=None, agent=0, **kw):
    """Facts for a train with nothing wrong; each test changes one thing."""
    kv = {"evlog.heartbeat": NOW - 30, "reaper.heartbeat": None, "drift.last_commit_t": NOW - 300, "drift.push_rc": 0}
    kv.update(kw.pop("kv", {}))
    f = {"now": NOW, "errors": [], "kv": kv, "store_stale": False, "hosts": [host("worker_a"), host("worker_b")],
         "rows": [], "waits": [], "held_changes": [], "queues": {"main": [], "integration": []}, "holds": {}, "pr_holds": [],
         "amrun_stopped": None, "rustov_lines": [], "rustov_off": None, "loop2_exit": None, "loop2_tail": "", "merges": [],
         "logs": {"signer": NOW - 60, "union-prune": NOW - 60, "merge-main": NOW - 60},
         "gh": {"t": NOW - 10, "ok": True, "core": 4000, "core_limit": 5000, "graphql": 4000, "graphql_limit": 5000},
         "gh_fresh": False, "since": {}, "held": {},
         "placements": {"bad": 0, "bad_first": None, "counts": {}, "notdue": [], "open": [], "old": [], "last_write": NOW - 60, "store_rows_24h": 0}}
    f.update(kw)
    f["loops"] = W.match_loops(procs(without), units or {}, agent, kv, NOW)
    return f


def ids(alerts):
    return sorted(a.id for a in alerts)


def qline(pr, target="main"):
    return {"pr": pr, "head": "%040x" % pr, "target": target}


CASES = []


def case(fn):
    CASES.append(fn)
    return fn


def eq(got, want, what=""):
    assert got == want, f"{what}: got {got!r}, want {want!r}"


# ------------------------------------------------------------ process matching

@case
def loops_all_up_on_todays_command_lines():
    f = healthy()
    down = [n for n, l in f["loops"].items() if not l["up"] and l.get("state") != "not-deployed"]
    eq(down, [], "loops down on a healthy fixture")
    eq(ids(W.evaluate(f)[0]), [], "alerts on a healthy fixture")


@case
def loops_do_not_match_a_shell_or_editor_that_names_the_script():
    noise = ["zsh -c ps -ef | grep automerge-loop2.sh", "vim /var/tmp/example-lane/rr/automerge-loop2.sh",
             "tail -f /var/tmp/lane-nine/autosign-timer.log", "bash -c cd /x && grep -c . autosign-timer.sh",
             "python3 /home/reviewer/src/build-train/train/bin/watchdog.py --once", "bash /other/place/amrun.sh",
             "ssh-agent -a /run/user/1000/other.agent", "less slot-mover.py"]
    lp = W.match_loops([{"pid": 9, "cmd": c, "start": NOW, "cwd": "/"} for c in noise], {}, 2, {}, NOW)
    eq([n for n, l in lp.items() if l["up"]], [], "loops matched by noise")


@case
def loop_is_up_when_its_unit_is_active_without_a_matching_process():
    f = healthy(without=("signer",), units={"train-signer": {"active": "active", "pid": 77, "start": NOW - 50, "code": 0, "status": 0}})
    assert f["loops"]["signer"]["up"] and "train-signer" in f["loops"]["signer"]["how"], f["loops"]["signer"]
    f["held"] = {"loop-absent:signer": 999}
    eq(ids(W.rule_loop_down(f)), [])


@case
def loop_runs_under_lane6_unit_command_lines_too():
    cmds = ["/bin/bash /var/tmp/example-lane/rr/automerge-loop2.sh", "/bin/bash /var/tmp/example-lane/rr/guest-intake-loop.sh",
            "/usr/bin/python3 /var/tmp/example-lane/rr/slot-mover.py", "/usr/bin/ssh-agent -D -a /run/user/1000/nostromo-build.agent"]
    lp = W.match_loops([{"pid": 9, "cmd": c, "start": NOW, "cwd": "/"} for c in cmds], {}, 0, {}, NOW)
    eq([n for n in ("merge-main", "guest-intake", "slot-mover", "build-agent") if not lp[n]["up"]], [])


# ------------------------------------------------------------ rule a: LOOP-DOWN

@case
def a_loop_down_fires_after_grace_and_not_before():
    f = healthy(without=("signer",))
    eq(W.conditions(f).get("loop-absent:signer"), True, "condition tracked")
    f["held"] = {"loop-absent:signer": 10}
    eq(ids(W.rule_loop_down(f)), [], "inside the grace")
    f["held"] = {"loop-absent:signer": 60}
    a = W.rule_loop_down(f)
    eq(ids(a), ["LOOP-DOWN signer"])
    eq(a[0].severity, "page")


@case
def a_retired_union_prune_never_pages_but_signer_still_does():
    # XO 13 Dec 2026: union-prune is retired by UNION-SKIP (Captain 12 Dec); 38 h absent paged LOOP-DOWN for nothing.
    f = healthy(without=("union-prune", "signer"), queues={"main": [], "integration": [qline(15295, "integration/ExampleOrg-agents")]})
    f["held"] = {"loop-absent:union-prune": 140000, "loop-absent:signer": 60}
    eq(ids(W.rule_loop_down(f)), ["LOOP-DOWN signer"], "retired loop silent; a live loop still pages")


@case
def a_integration_runner_silent_on_empty_queue():
    f = healthy(without=("merge-int",))
    f["held"] = {"loop-absent:merge-int": 99999}
    eq(ids(W.rule_loop_down(f)), [], "empty integration queue")
    assert "loop-absent:merge-int" not in W.conditions(f), "an empty queue must not start the absence clock"


@case
def a_integration_runner_fires_only_after_15_min_with_a_queue():
    f = healthy(without=("merge-int",), queues={"main": [], "integration": [qline(15295, "integration/ExampleOrg-agents")]})
    assert "loop-absent:merge-int" in W.conditions(f)
    f["held"] = {"loop-absent:merge-int": 600}
    eq(ids(W.rule_loop_down(f)), [], "10 min")
    f["held"] = {"loop-absent:merge-int": 960}
    eq(ids(W.rule_loop_down(f)), ["LOOP-DOWN merge-int"], "16 min")


@case
def a_build_agent_judged_by_ssh_add():
    f = healthy(agent=2, held={"loop-absent:build-agent": 60})
    f["held"] = {"loop-absent:build-agent": 60}
    eq(ids(W.rule_loop_down(f)), ["LOOP-DOWN build-agent"], "process present but the agent does not answer")
    f = healthy(agent=1)
    f["held"] = {"loop-absent:build-agent": 60}
    assert "holds no key" in W.rule_loop_down(f)[0].message
    eq(ids(W.rule_loop_down(healthy(agent=0))), [])


@case
def a_v3_services_judged_by_heartbeat():
    f = healthy(kv={"evlog.heartbeat": NOW - 400})
    eq(ids(W.rule_loop_down(f)), ["LOOP-DOWN train-evlog"])
    eq(ids(W.rule_loop_down(healthy(kv={"reaper.heartbeat": None}))), [], "reaper not deployed: no key, no alert")
    eq(ids(W.rule_loop_down(healthy(kv={"reaper.heartbeat": NOW - 301}))), ["LOOP-DOWN train-reaper"])
    eq(ids(W.rule_loop_down(healthy(kv={"reaper.heartbeat": NOW - 100}))), [])


# ------------------------------------------------------------ rule b: LOOP-STOPPED-ON-PURPOSE

@case
def b_main_loop_exit_7_is_a_deliberate_stop_and_replaces_loop_down():
    f = healthy(without=("merge-main",), loop2_exit=7, loop2_tail="LOOP2-EXIT rc=7 00:10:00Z")
    f["held"] = {"loop-absent:merge-main": 600}
    a = W.rule_loop_stopped_on_purpose(f)
    eq(ids(a), ["LOOP-STOPPED-ON-PURPOSE merge-main"])
    eq(a[0].severity, "page")
    assert "FOREIGN-TIP" in a[0].message and "automerge-loop2.out" in a[0].message, a[0].message
    eq(ids(W.evaluate(f)[0]), ["LOOP-STOPPED-ON-PURPOSE merge-main"], "one page for one stopped loop")


@case
def b_silent_on_cap_exit_and_when_the_loop_is_up():
    eq(ids(W.rule_loop_stopped_on_purpose(healthy(without=("merge-main",), loop2_exit=5))), [], "exit 5 is the cap")
    eq(ids(W.rule_loop_stopped_on_purpose(healthy(loop2_exit=2))), [], "an old exit line while the loop runs again")


@case
def b_train_unit_exit_status_2_6_7():
    u = {"train-slot-mover": {"active": "inactive", "code": 1, "status": 6, "pid": 0}}
    eq(ids(W.rule_loop_stopped_on_purpose(healthy(without=("slot-mover",), units=u))), ["LOOP-STOPPED-ON-PURPOSE slot-mover"])
    u = {"train-merge-int": {"active": "failed", "code": 1, "status": 2, "pid": 0}}
    eq(ids(W.rule_loop_stopped_on_purpose(healthy(without=("merge-int",), units=u))), ["LOOP-STOPPED-ON-PURPOSE merge-int"])
    for bad in ({"active": "inactive", "code": 0, "status": 0}, {"active": "inactive", "code": 1, "status": 1},
                {"active": "inactive", "code": 2, "status": 2}):   # never ran; plain failure; killed by signal 2
        eq(ids(W.rule_loop_stopped_on_purpose(healthy(without=("slot-mover",), units={"train-slot-mover": dict(bad, pid=0)}))), [], str(bad))


# ------------------------------------------------------------ rule c: LOOP-SILENT

@case
def c_rust_overlap_cannot_run_and_off():
    f = healthy()
    eq(ids(W.rule_rust_overlap(f)), [], "an empty log says nothing")
    t = lambda age: time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(NOW - age))
    f["rustov_lines"] = [f"{t(7200)} pr=1 branch=main tip=a head=b CANNOT-RUN secs=3 crates=x :: reason=old",
                         f"{t(60)} pr=2 branch=main tip=a head=b PASS secs=90 crates=x"]
    eq(ids(W.rule_rust_overlap(f)), [], "a CANNOT-RUN over an hour old and a PASS: nothing")
    f["rustov_lines"].append(f"{t(120)} pr=3 branch=main tip=a head=b CANNOT-RUN secs=9 crates=x :: reason=ship failed")
    a = W.rule_rust_overlap(f)
    eq(ids(a), ["RUST-OVERLAP-CANNOT-RUN"]); eq(a[0].evidence["prs"], ["3"])
    f["rustov_off"] = {"mtime": NOW - 600, "head": "BRAKE median 700 s"}
    eq(ids(W.rule_rust_overlap(f)), ["RUST-OVERLAP-CANNOT-RUN", "RUST-OVERLAP-OFF"])


@case
def c_signer_log_silent_45_min():
    f = healthy()
    f["logs"]["signer"] = NOW - 2701
    a = W.rule_loop_silent(f)
    eq(ids(a), ["LOOP-SILENT signer"])
    eq(a[0].severity, "warn")
    f["logs"]["signer"] = NOW - 2000
    eq(ids(W.rule_loop_silent(f)), [])
    f = healthy(without=("signer",))
    f["logs"]["signer"] = NOW - 9000
    eq(ids(W.rule_loop_silent(f)), [], "a down loop is LOOP-DOWN, not silent")


@case
def c_merge_main_liveness_reads_its_round_output_too():
    import tempfile
    d = tempfile.mkdtemp()
    log, out = os.path.join(d, "automerge.log"), os.path.join(d, "train-merge-main.out")
    for p, age in ((log, 1800), (out, 30)):
        open(p, "w").write("x\n"); os.utime(p, (NOW - age, NOW - age))
    keep = (W.SILENT_LOGS, W.SILENT_EXTRA)
    try:
        W.SILENT_LOGS = {"merge-main": (log, 600)}
        W.SILENT_EXTRA = {"merge-main": (out,)}
        eq(W.silent_log_mtimes()["merge-main"], NOW - 30, "a round a minute in the unit output is a live loop")
        os.remove(out)
        eq(W.silent_log_mtimes()["merge-main"], NOW - 1800, "without the output file, automerge.log alone, as before")
    finally:
        W.SILENT_LOGS, W.SILENT_EXTRA = keep


@case
def c_prune_and_merge_logs_only_count_with_a_queue():
    f = healthy()
    f["logs"].update({"union-prune": NOW - 1900, "merge-main": NOW - 1300})
    eq(ids(W.rule_loop_silent(f)), [], "queues empty")
    f["queues"]["integration"] = [qline(1, "integration/ExampleOrg-agents")]
    eq(ids(W.rule_loop_silent(f)), ["LOOP-SILENT union-prune"], "any queue wakes the prune rule; main queue still empty")
    f["queues"]["main"] = [qline(2)]
    eq(ids(W.rule_loop_silent(f)), ["LOOP-SILENT merge-main", "LOOP-SILENT union-prune"])
    f["holds"] = {"HOLD-MAIN": {"mtime": NOW - 60, "head": "x"}}
    eq(ids(W.rule_loop_silent(f)), ["LOOP-SILENT union-prune"], "a held merge loop writes nothing by design")


@case
def c_prune_log_quiet_by_design_when_nothing_changed_since_its_last_pass():
    # 7 Dec 06:46 AEDT: main frozen for the release run; tips and queues unmoved; the loop's log quiet for 32 min: a false warn
    f = healthy()
    f["logs"]["union-prune"] = NOW - 1900
    f["queues"]["integration"] = [qline(1, "integration/ExampleOrg-agents")]
    f["prune_marker_m"], f["queue_m"] = NOW - 1900, NOW - 2400          # the queue last changed BEFORE the loop's last pass
    eq(ids(W.rule_loop_silent(f)), [], "nothing changed since the loop's last pass: quiet by design")
    f["queue_m"] = NOW - 1200                                            # the queue changed AFTER its last pass, 20 min ago
    eq(ids(W.rule_loop_silent(f)), ["LOOP-SILENT union-prune"], "a queue change the loop has not reacted to")
    f["prune_marker_m"] = None
    eq(ids(W.rule_loop_silent(f)), ["LOOP-SILENT union-prune"], "no marker to read: the old rule")
    f["prune_marker_m"], f["queue_m"] = NOW - 1900, None
    eq(ids(W.rule_loop_silent(f)), ["LOOP-SILENT union-prune"], "no queue time to read: the old rule")
    # by content: a queue file rewritten with the same lines (its time moves, its content does not) is not a change
    f["prune_marker_m"], f["queue_m"] = NOW - 2200, NOW - 1000
    f["prune_idle"] = True
    eq(ids(W.rule_loop_silent(f)), [], "the queues hash to the loop's marker: nothing to do, whatever the file times say")
    f["prune_idle"] = False
    f["queue_m"] = NOW - 30                                             # 7 Dec 07:39 AEDT: the queue changed 26 s before the loop's pass
    eq(ids(W.rule_loop_silent(f)), [], "the queue changed seconds ago: the loop has not had its rounds yet")
    f["queue_m"] = NOW - 1850
    eq(ids(W.rule_loop_silent(f)), ["LOOP-SILENT union-prune"], "a queue differs from the marker and the loop has been quiet since it changed")
    import hashlib, tempfile
    d = tempfile.mkdtemp()
    qi, qm, mk = (os.path.join(d, n) for n in ("qi", "qm", "marker"))
    open(qi, "w").write("85892 abc integration/ExampleOrg-agents\n"); open(qm, "w").write("")
    h = lambda p: hashlib.md5(open(p, "rb").read()).hexdigest()[:12]
    open(mk, "w").write("a" * 40 + " " + "b" * 40 + " %s %s\n" % (h(qi), h(qm)))
    eq(W.prune_marker_matches(mk, qi, qm), True, "both queues hash to the marker")
    open(qm, "w").write("")                                             # rewritten, same content
    eq(W.prune_marker_matches(mk, qi, qm), True, "rewritten with the same content")
    open(qi, "a").write("15357 def integration/ExampleOrg-agents\n")
    eq(W.prune_marker_matches(mk, qi, qm), False, "a line added to a queue")
    open(mk, "w").write("garbage\n")
    eq(W.prune_marker_matches(mk, qi, qm), None, "a marker in another form")
    eq(W.prune_marker_matches(os.path.join(d, "none"), qi, qm), None, "no marker")
    __import__("shutil").rmtree(d)


# ------------------------------------------------------------ rules d, e, f: files and queues

@case
def d_runner_stop_file():
    a = W.rule_runner_stop_file(healthy(amrun_stopped={"mtime": NOW - 300, "head": "2026-12-06T00:00:00Z loop rc=2: TREE-DIFF #1"}))
    eq(ids(a), ["RUNNER-STOP-FILE"])
    eq(a[0].severity, "page")
    assert "TREE-DIFF #1" in a[0].message
    eq(ids(W.rule_runner_stop_file(healthy())), [])


@case
def e_hold_file_info_then_warn():
    a = W.rule_hold_file(healthy(holds={"HOLD-MAIN": {"mtime": NOW - 600, "head": "freeze for the cut"}}))
    eq([(x.id, x.severity) for x in a], [("HOLD-FILE HOLD-MAIN", "info")])
    a = W.rule_hold_file(healthy(holds={"HOLD-ALL": {"mtime": NOW - 3601, "head": "freeze"}}))
    eq([(x.id, x.severity) for x in a], [("HOLD-FILE HOLD-ALL", "warn")])
    assert "freeze" in a[0].message and a[0].evidence["age_s"] == 3601
    eq(ids(W.rule_hold_file(healthy())), [])


@case
def e_gate_hold_file_is_named_like_the_other_hold_files():
    """rr/TL-HOLD-INT (9 Dec 2026, the observer's condition): autocover drops the tests-lane gate for changes not based
    on main while it exists. It stops no merge, so it is not one of the queue holds, and it is named the same way."""
    a = W.rule_hold_file(healthy(gate_holds={"TL-HOLD-INT": {"mtime": NOW - 600, "head": "until 39's cut, XO"}}))
    eq([(x.id, x.severity) for x in a], [("HOLD-FILE TL-HOLD-INT", "info")])
    assert "check-tests-lane" in a[0].message and "not based on main" in a[0].message and "until 39's cut, XO" in a[0].message, a[0].message
    assert "stops no merge" in a[0].message and "stopped merges" not in a[0].message, a[0].message
    # the observer, 9 Dec: a deliberate deferred gate with a dated end stays info; WARN only past a day (somebody forgot it)
    for age, sev in ((3601, "info"), (86400, "info"), (86401, "warn")):
        a = W.rule_hold_file(healthy(gate_holds={"TL-HOLD-INT": {"mtime": NOW - age, "head": "x"}}))
        eq([(x.id, x.severity, x.evidence["age_s"]) for x in a], [("HOLD-FILE TL-HOLD-INT", sev, age)])
    assert "over a day" in a[0].message, a[0].message
    a = W.rule_hold_file(healthy(holds={"HOLD-MAIN": {"mtime": NOW - 3601, "head": "x"}}))
    eq([(x.id, x.severity) for x in a], [("HOLD-FILE HOLD-MAIN", "warn")], "the queue holds keep their hour")
    both = W.rule_hold_file(healthy(holds={"HOLD-MAIN": {"mtime": NOW - 60, "head": "freeze"}}, gate_holds={"TL-HOLD-INT": {"mtime": NOW - 60, "head": "x"}}))
    eq(sorted(x.id for x in both), ["HOLD-FILE HOLD-MAIN", "HOLD-FILE TL-HOLD-INT"])
    eq(ids(W.rule_hold_file(healthy(gate_holds={}))), [])
    eq(set(n for n, _ in W.GATE_HOLDS) & set(W.HOLD_NAMES), set(), "a gate hold must never read as a queue hold")


@case
def e2e_gate_hold_file_is_read_shown_and_holds_no_queue():
    c = fresh_state()
    write(os.path.join(RR, "TL-HOLD-INT"), "TL-HOLD-INT: tests-lane deferred for non-main PRs until 39's cut (XO, observer ruling)\nline two", age=600)
    write(os.path.join(RR, "TL-HOLD-INT.removed-20261209"), "old")
    f, open_now, raised, _ = tick(c, NOW)
    eq((sorted(f["gate_holds"]), f["holds"]), (["TL-HOLD-INT"], {}), "read as a gate hold, never as a queue hold")
    eq([(a.id, a.severity) for a, _ in raised if a.id.startswith("HOLD-FILE")], [("HOLD-FILE TL-HOLD-INT", "info")])
    text = W.render_status(f, open_now, [])
    line = [l for l in text.splitlines() if l.startswith("- hold file TL-HOLD-INT")]
    assert len(line) == 1 and "stops no queue" in line[0] and "until 39's cut" in line[0], line
    assert "each stops a whole queue): none" in text, "the queue holds still read none"
    os.remove(os.path.join(RR, "TL-HOLD-INT"))
    f, open_now, raised, cleared = tick(c, NOW + 60)
    eq((f["gate_holds"], [x[0] for x in cleared]), ({}, ["HOLD-FILE TL-HOLD-INT"]), "removed: the alert clears")
    assert "hold file TL-HOLD-INT" not in W.render_status(f, open_now, [])


@case
def f_signed_not_merging():
    f = healthy(queues={"main": [qline(85689), qline(85703)], "integration": []})
    f["held"] = {"queue-head:main": 7201}
    a = W.rule_signed_not_merging(f)
    eq(ids(a), ["SIGNED-NOT-MERGING main"])
    eq(a[0].severity, "warn")
    f["held"] = {"queue-head:main": 7100}
    eq(ids(W.rule_signed_not_merging(f)), [], "under 120 min")


@case
def the_asking_head_rule_pages_when_a_slow_decision_passes_a_waiter_as_not_asking():
    # the observer's condition for the rule being on (7 Dec), kept as a standing alarm (8 Dec) instead of a hand-started watch
    def ln(t, ms, mode="on", why="not asking: last seen 130s ago", hint="l2g91x85306 #85306"):
        return json.dumps({"t": t, "ms": ms, "rc": 0, "hint": hint, "head": {"mode": mode, "n_passed": 1, "passed": [["l4tl85957 #85957|123", why]]}})
    lines = [ln(NOW - 30, 25000),                                              # slow and passed as not asking: the case
             ln(NOW - 40, 4000),                                               # fast: the rule working as designed
             ln(NOW - 50, 25000, mode="observe"),                              # observe: nothing was started on it
             ln(NOW - 60, 25000, why="a full test-suite row and every host is at the cap"),   # passed for the cap, not for absence
             ln(NOW - 4000, 30000),                                            # old: outside the window
             "not json \"not asking", ""]
    bad = W.head_unsafe(lines, NOW)
    eq([(b["t"], b["ms"], b["unseen"]) for b in bad], [(NOW - 30, 25000, 130)])
    f = healthy(head_unsafe=bad)
    a = W.rule_head_rule_slow_decision(f)
    eq([(x.id, x.severity) for x in a], [("HEAD-RULE-SLOW-DECISION", "page")])
    assert "took 25 s" in a[0].message and "head.sh" in a[0].message and "does not do it" in a[0].message, a[0].message
    eq(ids(W.rule_head_rule_slow_decision(healthy(head_unsafe=[]))), [])
    eq(ids(W.rule_head_rule_slow_decision(healthy(head_unsafe=None))), [], "the log could not be read: no alarm on a guess")
    eq(W.head_unsafe([ln(NOW - 30, 20000)], NOW), [], "exactly at the bar is not over it")


# Two lines copied from the live decision log (~/train-v3/sched-decisions.jsonl, 7 Dec 2026), trimmed to the fields read:
# a 29 s decision in observe mode that passed three waiters as not asking, and a 14 s decision with the rule on.
REAL_OBSERVE_SLOW = ('{"t": 1796627508, "ms": 29119, "rc": 4, "hint": "queue-X-gaterow.sh 1cae0e746b04dab002629b2df1497ab1baac1913 cover85838gb5f1 '
                     'scripts/check-vector-security-suites.sh   ", "class": 5, "host": null, "slot": null, "head": {"mode": "observe", "asking": 105, '
                     '"head": "l4t85982 #85982|3259766", "eff_head": "l1g92x85986 #85986|3435392", "passed": [["l4t85982 #85982|3259766", '
                     '"not asking: last seen 112s ago"], ["l1g92x85971 #85971|3432904", "not asking: last seen 106s ago"], ["l5ta85874 #85874|2912174", '
                     '"not asking: last seen 106s ago"]], "n_passed": 3, "cap_full": false, "would_go_on": false, "slots_left": 43}}')
REAL_ON_FAST = ('{"t": 1796630198, "ms": 14052, "rc": 4, "hint": "l3t85049r #85049", "class": 5, "host": null, "slot": null, "head": {"mode": "on", '
                '"asking": 119, "head": "gated85984g #85984|1109812", "eff_head": "l3t85923h #85923|1876775", "passed": [["gated85984g #85984|1109812", '
                '"not asking: last seen 120s ago"]], "n_passed": 1, "cap_full": true, "would_go_on": false, "slots_left": 21}}')


@case
def the_asking_head_alarm_reads_the_engines_real_lines():
    at = 1796630198 + 60
    eq(W.head_unsafe([REAL_OBSERVE_SLOW, REAL_ON_FAST], at, window=4000), [], "as they were written: observe mode, and a fast decision with the rule on")
    on_slow = REAL_OBSERVE_SLOW.replace('"mode": "observe"', '"mode": "on"')
    assert on_slow != REAL_OBSERVE_SLOW
    bad = W.head_unsafe([on_slow, REAL_ON_FAST], at, window=4000)
    eq([(b["t"], b["ms"], b["n"], b["waiter"], b["unseen"]) for b in bad], [(1796627508, 29119, 3, "l4t85982 #85982|3259766", 112)],
       "the same real slow line, had the rule been on")
    eq(ids(W.rule_head_rule_slow_decision(healthy(head_unsafe=bad))), ["HEAD-RULE-SLOW-DECISION"])
    al, blind = W.evaluate(healthy(head_unsafe=bad))
    assert "HEAD-RULE-SLOW-DECISION" in ids(al), ("a full pass runs the rule (it is in the table)", ids(al))
    assert "HEAD-RULE-SLOW-DECISION" not in ids(W.evaluate(healthy(head_unsafe=[]))[0])
    # a line passing one waiter for absence and one for the cap counts the first only
    mixed = on_slow.replace('["l1g92x85971 #85971|3432904", "not asking: last seen 106s ago"]',
                            '["l1g92x85971 #85971|3432904", "a full test-suite row and every host is at the cap"]')
    assert mixed != on_slow
    eq([(b["n"], b["unseen"]) for b in W.head_unsafe([mixed], at, window=4000)], [(2, 112)])
    # the reader takes the tail of a real file, and says None (not "nothing") when there is no file
    d = tempfile.mkdtemp(prefix="wd-head-")
    try:
        p = os.path.join(d, "sched-decisions.jsonl")
        with open(p, "w") as fh:
            fh.write(REAL_ON_FAST + "\n" + on_slow + "\n")
        eq(len(W.head_unsafe_facts(1796627508 + 30, path=p)), 1)
        eq(W.head_unsafe_facts(1796627508 + 30, path=os.path.join(d, "absent")), None)
    finally:
        shutil.rmtree(d)


@case
def the_asking_head_alarm_matches_the_reason_the_engine_itself_writes():
    # the observer's condition A (8 Dec): the alarm finds a passed waiter by the engine's reason TEXT; a pasted line is a
    # copy, so the reason here comes out of the engine's own function. A wording change in pick.py turns this red.
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(W.__file__)), "..", "sched"))
    try:
        import pick
    finally:
        sys.path.pop(0)
    by = {"gone": ["gone", "2", str(NOW - 900), str(NOW - 130), "1", "", "l4tl85957 #85957"],
          "me": ["me", "5", str(NOW - 60), str(NOW - 1), "2", "", "l2g91x85306 #85306"]}
    eff, passed = pick.head_effective(["gone", "me"], by, "me", NOW, 119, False)
    eq((eff, [w for w, _ in passed]), ("me", ["gone"]), "the engine passes the unseen waiter")
    line = json.dumps({"t": NOW - 5, "ms": 25000, "rc": 0, "hint": "l2g91x85306 #85306",
                       "head": {"mode": "on", "asking": 119, "passed": [list(x) for x in passed], "n_passed": len(passed)}})
    bad = W.head_unsafe([line], NOW)
    eq([(b["n"], b["waiter"], b["unseen"]) for b in bad], [(1, "gone", 130)], "the engine's own reason is recognised, with its seconds")
    # the mode comes through the engine's parser too: its default (a file with no mode line) is observe
    d = tempfile.mkdtemp(prefix="wd-headmode-")
    try:
        eq(W.head_rule_mode(d), None, "no file: the rule is off")
        open(os.path.join(d, "SCHED-V3-HEAD"), "w").write("mode on\nasking 119\n")
        eq(W.head_rule_mode(d), "on")
        open(os.path.join(d, "SCHED-V3-HEAD"), "w").write("asking 119\n")
        eq(W.head_rule_mode(d), "observe")
    finally:
        shutil.rmtree(d)


@case
def the_asking_head_alarm_says_when_it_is_blind():
    # the observer's condition B (8 Dec): rule on and the log unreadable is a warning, never silence and never a page
    a = W.rule_head_rule_slow_decision(healthy(head_unsafe=None, head_rule="on"))
    eq([(x.id, x.severity) for x in a], [("HEAD-RULE-ALARM-BLIND", "warn")])
    assert "cannot read" in a[0].message and "head.sh" in a[0].message, a[0].message
    eq(ids(W.rule_head_rule_slow_decision(healthy(head_unsafe=None, head_rule="observe"))), [], "observe: nothing starts on the rule")
    eq(ids(W.rule_head_rule_slow_decision(healthy(head_unsafe=None, head_rule=None))), [], "rule off: nothing to guard")
    eq(ids(W.rule_head_rule_slow_decision(healthy(head_unsafe=[], head_rule="on"))), [], "read, and nothing found")
    assert "HEAD-RULE-ALARM-BLIND" in ids(W.evaluate(healthy(head_unsafe=None, head_rule="on"))[0]), "a full pass raises it"
    # a tail that does not reach back the whole window is widened; if it still cannot, the answer is None (blind), not "nothing"
    d = tempfile.mkdtemp(prefix="wd-headtail-")
    try:
        p = os.path.join(d, "sched-decisions.jsonl")
        pad = "x" * 900
        slow = json.dumps({"t": NOW - 500, "ms": 25000, "pad": pad, "head": {"mode": "on", "passed": [["w #1|1", "not asking: last seen 130s ago"]]}})
        with open(p, "w") as fh:
            fh.write(json.dumps({"t": NOW - 5000, "ms": 10, "pad": pad}) + "\n" + slow + "\n")
            for i in range(400):
                fh.write(json.dumps({"t": NOW - 400 + i, "ms": 10, "pad": pad}) + "\n")
        eq(len(W.head_unsafe([slow], NOW)), 1)
        eq(len(W.head_unsafe_facts(NOW, path=p, back=4096)), 1, "a 4 KiB tail is 4 s of this log: widened until it reaches the slow line")
        eq(W.head_unsafe_facts(NOW, path=p, back=4096, cap=4096), None, "cannot reach back ten minutes inside the cap: blind")
        eq(W.head_unsafe_facts(NOW, path=os.path.join(d, "absent")), None)
    finally:
        shutil.rmtree(d)


@case
def an_arm_unit_that_has_exited_is_not_waiting_at_the_lock():
    # 8 Dec: l6-arm-15346a (remain-after-exit) finished at 13:51:59Z and stayed "active (exited)"; with no main pid its stage
    # read as "lock", and ARM-STALL was raised three times for an arm that had ended five hours before
    shown = {"l6-arm-15346a.service": ("active", NOW - 20000, 0, "exited"),          # finished: not counted
             "l6-arm-15400b.service": ("active", NOW - 600, 0, "running"),           # alive, pid not readable: counted, at the lock
             "l6-arm-15500c.service": ("inactive", NOW - 900, 0, "dead")}            # ended between the two reads: not counted
    got = W.arm_units_from(["l6-arm-15346a.service", "l6-arm-15400b.service", "l6-arm-15500c.service", "l6-arm-unknown.service"], shown, {})
    eq([(u["unit"], u["stage"]) for u in got], [("l6-arm-15400b.service", "lock"), ("l6-arm-unknown.service", "lock")])
    eq(W.arm_units_from(["l6-arm-15346a.service"], shown, {}), [])


@case
def rows_a_launcher_dropped_and_nobody_put_back_warn_after_six_hours():
    # 8 Dec (the observer): about 105 "SKIP ... no pick" lines sat in live launchers and nothing read them. Its term for the
    # warning: name only stack bottoms and changes with nothing else in flight; the status line keeps the full count.
    I = "integration/ExampleOrg-agents"
    owed = [{"pr": "84954", "head": "651813a5", "draft": False, "base": I, "in_flight": True, "tags": ["l3cl84954", "l3mc84954", "l3tn84954"], "first_t": NOW - 7 * 3600},   # a stack bottom: named though other rows are in flight
            {"pr": "85553", "head": "a7df0af9", "draft": False, "base": "main", "in_flight": False, "tags": ["l2fe85553"], "first_t": NOW - 9 * 3600},     # idle apart from the dropped row: named
            {"pr": "85947", "head": "ba38a30b", "draft": False, "base": I, "in_flight": True, "tags": ["l4t85947"], "first_t": NOW - 9 * 3600},         # other rows in flight, no stack: not named
            {"pr": "85002", "head": "bbbbbbbb", "draft": False, "base": I, "in_flight": False, "tags": ["l4hi85002"], "first_t": NOW - 9 * 3600},       # idle but HELD: not named
            {"pr": "15400", "head": "cccccccc", "draft": False, "base": "PR/agents-x", "in_flight": False, "tags": ["l3t15400"], "first_t": NOW - 9 * 3600},   # stacked itself, not a bottom: not named
            {"pr": "85306", "head": "08951188", "draft": False, "base": "main", "in_flight": False, "tags": ["l2c85306"], "first_t": NOW - 5 * 3600},   # under six hours: not yet
            {"pr": "85462", "head": "aaaaaaaa", "draft": True, "base": "main", "in_flight": False, "tags": ["l2t85462"], "first_t": NOW - 30 * 3600}]   # a draft: no warning
    d = {"distinct": 533, "changes": 216, "by_what": {}, "owed": owed, "owed_rows": 9, "alive": 17, "launchers": 156, "moved": 399}
    f = healthy(launcher_drops=d, stacks={84954: 16}, hold_file=set())
    f["held_changes"] = [{"pr": 85002, "author": "x", "base": I, "labels": ["train-hold"], "since": NOW - 30000, "exact": True}]
    a = W.rule_rows_dropped_and_owed(f)
    eq([(x.id, x.severity) for x in a], [("ROWS-DROPPED-AND-OWED", "warn")])
    m = a[0].message
    assert "4 test run(s) on 2 open change(s)" in m and "#84954 at 651813a5 (16 open change(s) sit on it): l3cl84954 l3mc84954 l3tn84954" in m, m
    assert "#85553 at a7df0af9 (nothing else of it is running or waiting): l2fe85553" in m and "the full count (9 row(s) on 7 change(s))" in m, m
    assert not any(x in m for x in ("85947", "85002", "15400", "85306", "85462")), m
    assert m.index("#84954") < m.index("#85553"), "the largest stack first"
    assert "hold-int.txt" not in m, m                                 # the file was read and holds none of these: nothing to say
    # 8 Dec: the warning named #84954 first and line 74 of rr/hold-int.txt held it. A change held there is left out, and said.
    f["hold_file"] = {"84954"}
    m = W.rule_rows_dropped_and_owed(f)[0].message
    assert "#84954 at" not in m and "#85553" in m and "Left out because rr/hold-int.txt holds them on purpose: #84954." in m, m
    f["hold_file"] = {"84954", "85553"}
    eq(ids(W.rule_rows_dropped_and_owed(f)), [], "every late change is held in the file: no warning")
    f["hold_file"] = None                                        # the file could not be read: named as before, with the caution
    m = W.rule_rows_dropped_and_owed(f)[0].message
    assert "#84954 at" in m and "hold file (rr/hold-int.txt) could not be read" in m, m
    f["hold_file"] = set()
    f["stacks"] = None                                           # GitHub not read: the idle one still warns, and the message says so
    m = W.rule_rows_dropped_and_owed(f)[0].message
    assert "#85553" in m and "#84954" not in m and "stack bottoms are not marked" in m, m
    f["stacks"] = {84954: 16}
    line = W.drops_line(f)
    assert "533 on 216 change(s)" in line and "9 row(s) STILL OWED on 7 open change(s)" in line and "#84954 (3)" in line, line
    f["launcher_drops"] = dict(d, owed=[], owed_rows=0)
    eq(ids(W.rule_rows_dropped_and_owed(f)), [], "nothing owed")
    assert "none still owed" in W.drops_line(f)
    f["launcher_drops"] = None                                   # the census could not be made: no alert, and no line on the page
    eq(ids(W.rule_rows_dropped_and_owed(f)), [])
    # which changes are stack bottoms, from the open changes' target and source branches
    prs = [(1, "main", "PR/a"), (2, "PR/a", "PR/b"), (3, "PR/b", "PR/c"), (4, I, "PR/d"), (5, "PR/d", "PR/e"), (6, "main", "PR/f"), (7, "PR/gone", "PR/g")]
    eq(W.stacks_from(prs), {1: 2, 4: 1})


@case
def the_hold_file_is_read_by_its_first_field():
    d = tempfile.mkdtemp(prefix="wd-holdfile-")
    try:
        eq(W.hold_file_prs(d), None, "no file: not read, which is not the same as holding nothing")
        open(os.path.join(d, "hold-int.txt"), "w").write(
            "# rr/hold-int.txt (XO 2 Dec): signed OK, NOT merged until 14928 is in\n85384 L2 draft; needs #85405\n\n  84954 L9: chain, waits #84946\nnot-a-number 15999\n85507 # only a comment after it\n")
        eq(W.hold_file_prs(d), {"85384", "84954", "85507"}, "the first field of a line; numbers inside a reason or a comment do not count")
    finally:
        shutil.rmtree(d)


@case
def label_dates_keep_nothing_in_a_dry_pass_and_stop_at_their_time_budget():
    d = tempfile.mkdtemp(prefix="wd-labels-")
    try:
        p = os.path.join(d, "label-times.json")
        calls = []
        def run(cmd, timeout=0):
            calls.append((cmd[2], timeout))
            return 0, "2026-11-22T03:13:30Z\n", ""
        holds = [{"pr": 84357}, {"pr": 85955}]
        times, read_at = W.label_times(holds, NOW, path=p, keep=False, run=run)
        eq((len(calls), times[84357] is not None, read_at), (2, True, {84357: NOW, 85955: NOW}))
        eq(os.listdir(d), [], "keep=False (a --dry pass): the dates are read and shown, and no file is written")
        W.label_times(holds, NOW, path=p, keep=True, run=run)
        eq(os.listdir(d), ["label-times.json"], "a live pass keeps them")
        del calls[:]
        W.label_times(holds, NOW + 3600, path=p, run=run)
        eq(calls, [], "inside six hours the kept dates are used and GitHub is not asked")
        # the budget: every read 'takes' 15 s on a clock the test moves; 20 s allow two reads, then no more this pass
        clk = [1000.0]
        def slow(cmd, timeout=0):
            calls.append((cmd[2], timeout)); clk[0] += 15
            return 0, "2026-12-01T00:00:00Z\n", ""
        many = [{"pr": 100 + i} for i in range(6)]
        times, read_at = W.label_times(many, NOW, path=os.path.join(d, "none.json"), keep=False, run=slow, clock=lambda: clk[0], budget_s=20)
        eq(len(calls), 2, "two reads fit in the budget")
        eq(calls[1][1], 5, "the second read is given only what is left of the budget")
        eq([times[100 + i] is not None for i in range(6)], [True, True, False, False, False, False])
        # a kept date that cannot be re-read (GitHub failing, or the budget gone) is still returned, with when it was read
        fail = lambda cmd, timeout=0: (1, "", "boom")
        times, read_at = W.label_times(holds, NOW + 8 * 3600, path=p, run=fail)
        eq((times[84357] is not None, read_at[84357]), (True, NOW), "the old date stands, marked with its read time; never a blank")
        times, read_at = W.label_times(holds, NOW + 8 * 3600, path=p, run=run, budget_s=0)
        eq((times[84357] is not None, read_at[84357]), (True, NOW), "no budget: no read, the old date stands")
    finally:
        shutil.rmtree(d)
    # the page says when a date is an old reading
    fm = healthy(queues={"main": [{"pr": 85955, "head": "e" * 40}, {"pr": 2, "head": "f" * 40}], "integration": []})
    fm["stale_holds"] = [{"pr": 85955, "head": "e" * 40, "base": "main", "labels": ["train-hold"], "receipt_t": NOW - 3400,
                          "label_t": NOW - 15 * 86400, "label_read_t": NOW - 9 * 3600}]
    m = W.rule_stale_hold(fm)[0].message
    assert "that record was last read 9 h 00 min ago and could not be re-read since" in m, m
    fm["stale_holds"][0]["label_read_t"] = NOW - 3600
    assert "could not be re-read" not in W.rule_stale_hold(fm)[0].message


@case
def f_stale_hold_a_merge_after_order_is_information():
    # 13 Dec 2026 (the XO, L9, the observer): holds written as merge orders in rr/HOLD-<pr>.txt. Texts from the real files.
    M = W.merge_after_of
    eq(M("HOLD #86478\nReason: MERGE-AFTER: #86478 edits reset_test_database (common/harness.rs), where the W1 shard-3 MFA bleed "
         "lives; it must not cross L2's harness isolation PR.\n", 86478), [])            # names only itself: no release change
    eq(M("Reason: MERGE-AFTER: this PR merges only after #86460 AND #86469 (the order lived only in messages).\n", 86492), [86460, 86469])
    eq(M("Reason: MERGE-AFTER: W1 #86058. #86496 cherry-picks int's #86444 (26851930) onto W1 e8f55f2c.\n", 86496), [86058])
    eq(M("HOLD #86460\nOriginal reason (secret-shaped PEM literal) is CLEARED.\nReason: a secret literal\n"
         "Reason now: MERGE-AFTER W1 #86058. #86460 conflicts with W1 e8f55f2c.\n", 86460), [86058])   # 'Reason now' wins
    eq(M("Reason: migration order. The fold #84993 must merge BEFORE #86379.\n", 86379), None)        # not a MERGE-AFTER order
    import tempfile
    d = tempfile.mkdtemp()
    open(os.path.join(d, "HOLD-86492.txt"), "w").write("HOLD #86492\nReason: MERGE-AFTER: this PR merges only after #86460 AND #86469 (x).\n")
    eq(W.hold_file_reasons([86492, 86999], rr=d), {86492: [86460, 86469]})
    q = [{"pr": 86492, "head": "a" * 40, "target": "integration/ExampleOrg-agents"}, {"pr": 16470, "head": "b" * 40, "target": "integration/ExampleOrg-agents"}]
    f = healthy(queues={"main": [], "integration": q}, held={"queue-head:integration": 3000})
    f["stale_holds"] = [{"pr": 86492, "head": "a" * 40, "base": "integration/ExampleOrg-agents", "labels": ["train-hold"], "receipt_t": NOW - 3000}]
    # waiting on both: information, naming both
    f["hold_after"] = {86492: [86460, 86469]}; f["after_state"] = {86460: ("OPEN", None), 86469: ("OPEN", None)}
    a = W.rule_stale_hold(f)
    eq([(x.id, x.severity) for x in a], [("STALE-HOLD #86492", "info")])
    assert "#86460 and #86469" in a[0].message and "releases when #86460 and #86469 merge" in a[0].message, a[0].message
    # one merged: still information, waiting on the other only
    f["after_state"] = {86460: ("MERGED", NOW - 900), 86469: ("OPEN", None)}
    a = W.rule_stale_hold(f)
    assert a[0].severity == "info" and "releases when #86469 merges" in a[0].message, a[0].message
    # both merged and the hold still on 2 h later: a WARNING, age from the last merge
    f["after_state"] = {86460: ("MERGED", NOW - 9000), 86469: ("MERGED", NOW - 7200)}
    a = W.rule_stale_hold(f)
    eq([(x.id, x.severity) for x in a], [("STALE-HOLD #86492", "warn")])
    assert "have merged" in a[0].message and "lifts the label" in a[0].message, a[0].message
    # released 6 min ago (past the 5-min released grace, inside STALE_HOLD_S): already a warning (the observer, 14 Dec)
    f["after_state"] = {86460: ("MERGED", NOW - 9000), 86469: ("MERGED", NOW - 360)}
    eq([x.severity for x in W.rule_stale_hold(f)], ["warn"])
    f["after_state"] = {86460: ("MERGED", NOW - 9000), 86469: ("MERGED", NOW - 120)}   # 2 min: still inside the grace
    eq(W.rule_stale_hold(f), [])
    # a named change CLOSED without merging: the order can never release, a warning that needs a person
    f["after_state"] = {86460: ("CLOSED", NOW - 600), 86469: ("OPEN", None)}
    a = W.rule_stale_hold(f)
    assert a[0].severity == "warn" and "CLOSED without merging" in a[0].message and "needs a person" in a[0].message, a[0].message
    # the observer, 14 Dec: signed only 10 min ago (receipt younger than STALE_HOLD_S) and released 6 min ago: warns at once;
    # closed: warns at once; still waiting with a young receipt: nothing yet
    young = dict(f); young["stale_holds"] = [dict(f["stale_holds"][0], receipt_t=NOW - 600)]
    young["after_state"] = {86460: ("MERGED", NOW - 9000), 86469: ("MERGED", NOW - 360)}
    eq([x.severity for x in W.rule_stale_hold(young)], ["warn"])
    young["after_state"] = {86460: ("CLOSED", NOW - 60), 86469: ("OPEN", None)}
    eq([x.severity for x in W.rule_stale_hold(young)], ["warn"])
    young["after_state"] = {86460: ("OPEN", None), 86469: ("OPEN", None)}
    eq(W.rule_stale_hold(young), [])
    # a merge order naming no other change: information, with no release claimed
    f["hold_after"] = {86492: []}
    a = W.rule_stale_hold(f)
    assert a[0].severity == "info" and "no release change is named" in a[0].message, a[0].message
    # no merge order in its file: the old warning at the head of a head-first queue
    f["hold_after"] = {}
    eq([x.severity for x in W.rule_stale_hold(f)], ["warn"])


@case
def f_stale_hold_a_label_still_on_after_the_receipt():
    # 7 Dec (the XO): #85892's train-hold stayed on 4.4 h after its receipt at the same head, first in the chat queue with six
    # signed changes behind it; the alert of the day said "no hold in force" and fired only after the label came off
    q = [{"pr": 85892, "head": "c" * 40, "target": "integration/ExampleOrg-agents"}] + [{"pr": 15900 + i, "head": "d" * 40, "target": "integration/ExampleOrg-agents"} for i in range(6)]
    f = healthy(queues={"main": [], "integration": q}, held={"queue-head:integration": 13380})
    f["held_changes"] = [{"pr": 85892, "author": "x", "base": "integration/ExampleOrg-agents", "labels": ["train-hold"], "since": NOW - 30000, "exact": True}]
    f["stale_holds"] = [{"pr": 85892, "head": "c" * 40, "base": "integration/ExampleOrg-agents", "labels": ["train-hold"], "receipt_t": NOW - 1801}]
    a = W.rule_stale_hold(f)
    eq([(x.id, x.severity) for x in a], [("STALE-HOLD #85892", "warn")])
    assert "FIRST in the integration merge queue: 6 signed change(s) wait behind it" in a[0].message and "train-hold" in a[0].message, a[0].message
    assert "worked head-first" in a[0].message and "NOT blocked" not in a[0].message, a[0].message
    # 7 Dec, the XO's correction: on MAIN a held head blocks nothing (loop2 skips a labelled line), so the alert is information
    # and must say so; this session twice relayed "none can merge" for #84357 and #85955 from the old wording
    qm = [{"pr": 85955, "head": "e" * 40, "target": "main"}] + [{"pr": 15958 + i, "head": "f" * 40, "target": "main"} for i in range(3)]
    fm = healthy(queues={"main": qm, "integration": []}, held={"queue-head:main": 3400})
    fm["held_changes"] = [{"pr": 85955, "author": "x", "base": "main", "labels": ["train-hold"], "since": NOW - 30000, "exact": True}]
    fm["stale_holds"] = [{"pr": 85955, "head": "e" * 40, "base": "main", "labels": ["train-hold"], "receipt_t": NOW - 3400}]
    fm["stale_holds"][0]["label_t"] = NOW - 2 * 86400            # a young label (GitHub's event): information
    am = W.rule_stale_hold(fm)
    eq([(x.id, x.severity) for x in am], [("STALE-HOLD #85955", "info")])
    assert "Those are NOT blocked" in am[0].message and "none can merge" not in am[0].message and "deliberate" in am[0].message, am[0].message
    assert "GitHub's record" in am[0].message and "answers once" not in am[0].message, am[0].message
    # the observer's condition (8 Dec): the same line is a WARNING once the label is over three days old by GitHub's event:
    # #84357 sat signed on main under a hold of 22 Nov, unread for fifteen days
    fm["stale_holds"][0]["label_t"] = NOW - 15 * 86400
    am = W.rule_stale_hold(fm)
    eq([(x.id, x.severity) for x in am], [("STALE-HOLD #85955", "warn")])
    assert "answers once in stale-hold-answers.txt" in am[0].message and "NOT blocked" in am[0].message, am[0].message
    fm["stale_holds"][0]["label_t"] = NOW - 3 * 86400            # exactly at the threshold is not over it
    eq([x.severity for x in W.rule_stale_hold(fm)], ["info"])
    fm["stale_holds"][0]["label_t"] = NOW - 15 * 86400
    fm["hold_answers"] = {85955: "XO, 8 Dec: lifts when the three members have merged"}   # answered once: information, with the answer
    am = W.rule_stale_hold(fm)
    eq([x.severity for x in am], ["info"])
    assert "Its owner has answered: XO, 8 Dec" in am[0].message, am[0].message
    fm["hold_answers"] = {}
    fm["stale_holds"][0]["label_t"] = None                         # GitHub not read: never a warning on a guess
    am = W.rule_stale_hold(fm)
    eq([x.severity for x in am], ["info"])
    assert "could not be read" in am[0].message, am[0].message
    eq(W.parse_label_time('2026-11-22T02:33:30Z\n2026-12-01T10:00:00Z\n'), 1796119200)
    eq(W.parse_label_time(''), None)
    eq(W.parse_label_time('not a time'), None)
    eq(ids(W.rule_signed_not_merging(f)), [], "the held head is the stale-hold rule's, not signed-not-merging's")
    f["stale_holds"][0]["receipt_t"] = NOW - 1700
    eq(ids(W.rule_stale_hold(f)), [], "under 30 min since the receipt")
    f["stale_holds"][0]["receipt_t"] = NOW - 9000
    f["queues"]["integration"] = q[1:]
    eq(ids(W.rule_stale_hold(f)), [], "not at the head of a queue: no alert")
    line = W.stale_hold_line(f)
    assert line and "#85892" in line and "listed, no alert" in line, line
    f["queues"]["integration"] = q
    eq(W.stale_hold_line(f), None, "at the head it is the alert's, not the list's")
    f["queues"]["integration"] = q[1:]
    f["stale_holds"] = []
    eq(ids(W.rule_stale_hold(f)), [], "a held change with no receipt at its head is simply held")


@case
def f_signed_not_merging_counts_from_the_end_of_a_hold():
    # 7 Dec 07:33 AEDT: #85892 had been first in its queue for 3 h 43 min under a train-hold label; one minute after the
    # label came off it was warned as "signed and not merging with no hold in force"
    f = healthy(queues={"main": [], "integration": [{"pr": 85892, "head": "c" * 40, "target": "integration/ExampleOrg-agents"}]},
                held={"queue-head:integration": 13380})
    f["hold_ended"] = {85892: NOW - 60}
    eq(ids(W.rule_signed_not_merging(f)), [], "its hold ended a minute ago")
    f["hold_ended"] = {85892: NOW - 7100}
    eq(ids(W.rule_signed_not_merging(f)), [], "still under the stuck time since the hold ended")
    f["hold_ended"] = {85892: NOW - 7300}
    a = W.rule_signed_not_merging(f)
    eq(ids(a), ["SIGNED-NOT-MERGING integration"], "over the stuck time since the hold ended: now it is stuck")
    assert "2 h 01 min" in a[0].message and a[0].evidence["first_for_s"] == 7300, a[0].message   # the time quoted is since the hold ended
    f["hold_ended"] = {99999: NOW - 60}
    eq(ids(W.rule_signed_not_merging(f)), ["SIGNED-NOT-MERGING integration"], "another change's hold ending excuses nothing")


@case
def f_waiting_on_chain_order_is_not_stuck():
    f = healthy(queues={"main": [], "integration": [{"pr": 15295, "head": "c" * 40, "target": "integration/ExampleOrg-agents"}]},
                held={"queue-head:integration": 9000}, chain_order=[(84943, 15295)], open_prs={84943, 15295})
    got = W.rule_signed_not_merging(f)
    eq([(a.id, a.severity) for a in got], [("WAITING-ON-CHAIN integration", "info")])
    assert "#84943" in got[0].message, got[0].message
    f["open_prs"] = {15295}      # the predecessor merged: now it really is signed and not merging
    eq([a.id for a in W.rule_signed_not_merging(f)], ["SIGNED-NOT-MERGING integration"])
    f["open_prs"] = None         # the change list could not be read: do not excuse it
    eq([a.id for a in W.rule_signed_not_merging(f)], ["SIGNED-NOT-MERGING integration"])


@case
def f_silent_under_any_hold_that_covers_the_head():
    def facts(**kw):
        f = healthy(queues={"main": [qline(85689)], "integration": []}, **kw)
        f["held"] = {"queue-head:main": 9000}
        return f
    eq(ids(W.rule_signed_not_merging(facts(holds={"HOLD-ALL": {"mtime": NOW, "head": ""}}))), [], "HOLD-ALL")
    eq(ids(W.rule_signed_not_merging(facts(holds={"HOLD-MAIN": {"mtime": NOW, "head": ""}}))), [], "HOLD-MAIN")
    eq(ids(W.rule_signed_not_merging(facts(holds={"HOLD-INTEGRATION": {"mtime": NOW, "head": ""}}))), ["SIGNED-NOT-MERGING main"],
       "the other queue's hold does not excuse main")
    eq(ids(W.rule_signed_not_merging(facts(pr_holds=[85689]))), [], "per-change hold file")
    eq(ids(W.rule_signed_not_merging(facts(held_changes=[{"pr": 85689, "since": NOW, "exact": True}]))), [], "hold label")


@case
def f_queue_head_clock_restarts_when_the_first_line_changes():
    s1 = W.track({}, {"queue-head:main": "1 aaa"}, 100)
    s2 = W.track(s1, {"queue-head:main": "1 aaa"}, 200)
    eq(s2["queue-head:main"]["t"], 100, "same head keeps its start")
    s3 = W.track(s2, {"queue-head:main": "2 bbb"}, 300)
    eq(s3["queue-head:main"]["t"], 300, "new head restarts")
    eq(W.track(s3, {}, 400), {}, "an empty queue drops the clock")
    eq(W.track({"host-empty:x": {"v": True, "t": 5}}, {}, 400, keep=("host-empty:",)), {"host-empty:x": {"v": True, "t": 5}})


# ------------------------------------------------------------ rules g, h, i, j: rows and hosts

@case
def g_rows_waiting_beside_empty_slots():
    rows = [row(f"l4t{i}-0000000{i}-a", age=1000) for i in range(6)]
    f = healthy(rows=rows, hosts=[host("worker_a"), host("worker_b", load5=30.0)])
    W._EMPTY_SINCE.clear()
    eq(ids(W.rule_rows_waiting_beside_empty_slots(f)), [], "a slot just emptied: not yet")
    W._EMPTY_SINCE[("worker_a", None)] = NOW - 200
    a = W.rule_rows_waiting_beside_empty_slots(f)
    eq(ids(a), ["ROWS-WAITING-BESIDE-EMPTY-SLOTS"])
    eq((a[0].severity, a[0].evidence["waiting"], a[0].evidence["load5"]["worker_b"]), ("warn", 6, 30.0))
    eq(ids(W.rule_rows_waiting_beside_empty_slots(healthy(rows=rows[:5], hosts=[host("worker_a", load5=30.0)]))), [], "5 is not more than 5")
    eq(ids(W.rule_rows_waiting_beside_empty_slots(healthy(rows=rows))), [], "both hosts loaded")
    # 20 Dec 2026: every slot running (rows queued only behind busy slots), load under 60 from the memory gate: no empty slot
    full = [row(f"l4t{i}-0000000{i}-a", age=1000, host="worker_b", slot="a") for i in range(6)] + [row("l4r-11111111-a", state="running", host="worker_b", slot="a")]
    eq(ids(W.rule_rows_waiting_beside_empty_slots(healthy(rows=full, hosts=[host("worker_a"), host("worker_b", load5=30.0)]))), [], "no empty slot: no warning")
    full.append(row("l4u-22222222-b", age=1000, host="worker_b", slot="b"))
    hf = healthy(rows=full, hosts=[host("worker_a"), host("worker_b", load5=30.0)])
    eq(ids(W.rule_rows_waiting_beside_empty_slots(hf)), [], "slot b just emptied")
    W._EMPTY_SINCE[("worker_b", "b")] = NOW - 200
    eq(ids(W.rule_rows_waiting_beside_empty_slots(hf)), ["ROWS-WAITING-BESIDE-EMPTY-SLOTS"], "slot b empty over 3 min")
    # 20 Dec 2026: rows nothing will start are not waiting: VOIDed, or passed twice by later starts on their slot
    W._EMPTY_SINCE.clear(); W._EMPTY_SINCE[("worker_a", None)] = NOW - 200
    eq(ids(W.rule_rows_waiting_beside_empty_slots(dict(f, void_tags={r["tag"] for r in rows[:2]}))), [], "2 VOIDed of 6: 4 is not more than 5")
    old = [row(f"l4o{i}-0000000{i}-a", age=4000, slot="s") for i in range(6)]
    eq(ids(W.rule_rows_waiting_beside_empty_slots(healthy(rows=old, hosts=[host("worker_a", load5=30.0)], slot_starts={("worker_a", "s"): [NOW - 100, NOW - 50]}))), [], "passed twice: dead")
    W._EMPTY_SINCE[("worker_a", "s")] = NOW - 200
    eq(ids(W.rule_rows_waiting_beside_empty_slots(healthy(rows=old, hosts=[host("worker_a", load5=30.0)], slot_starts={("worker_a", "s"): [NOW - 100]}))), ["ROWS-WAITING-BESIDE-EMPTY-SLOTS"], "passed once: still waiting")
    young = [row(f"l4t{i}-0000000{i}-a", age=300) for i in range(9)]
    eq(ids(W.rule_rows_waiting_beside_empty_slots(healthy(rows=young, hosts=[host("worker_a", load5=30.0)]))), [], "5 min waits")
    eq(ids(W.rule_rows_waiting_beside_empty_slots(healthy(rows=rows, hosts=[host("worker_a", load5=30.0, reachable=0)]))), [],
       "an unreachable host is not spare capacity")


@case
def g_launches_waiting_at_the_picker_beside_a_free_host():
    """7 Dec 08:39 AEDT, the observer's finding: 108 launches waiting, hosts at 31 and 34 of a hold of 90, PACE holds only."""
    def facts(n=110, real=4163, age=40, held=1200, hosts=None, **kw):
        f = healthy(hosts=hosts or [host("worker_a", load5=31.0), host("worker_b", load5=34.0)], **kw)
        f["admission"] = {"t": NOW - age, "picks": 4, "holds": {"PACE": 47}, "ordered_picker": {"waiters": n, "real": {"by_class": {
            "5": {"n": n, "listed_median_s": 53, "real_median_s": real, "lost_place": 59}}}}}
        f["sched"] = {"load_hold": 90.0}
        f["held"] = {"picker-wait": held} if held is not None else {}
        return f
    R = W.rule_launches_waiting_at_picker
    a = R(facts())
    eq(ids(a), ["LAUNCHES-WAITING-AT-PICKER"])
    eq((a[0].severity, a[0].evidence["waiting"], a[0].evidence["free"], a[0].evidence["holds"]), ("warn", 110, {"worker_a": 31.0, "worker_b": 34.0}, {"PACE": 47}))
    eq("110 launches" in a[0].message and "class 5" in a[0].message and "47 for PACE" in a[0].message and "the load hold is 90" in a[0].message, True, a[0].message)
    eq("KNOWN PACING LIMIT" in a[0].message and "Captain's order" in a[0].message and "rr/SCHED-V3-PLACE" in a[0].message, True, "says cause, owner and what clears it")
    f = facts(); f["admission"]["holds"] = {"TL-CAP": 30, "PACE": 4}
    eq("mostly TL-CAP, NOT the known pacing limit" in R(f)[0].message and "KNOWN PACING LIMIT" not in R(f)[0].message, True, "another top reason is said as such")
    f = facts(); f["admission"]["holds"] = {}
    eq("no refusal in that minute" in R(f)[0].message and "answered HOLD: none" in R(f)[0].message, True, "no refusals at all is a different fault")
    eq(a[0].severity, "warn", "never a page")
    eq(W.conditions(facts()).get("picker-wait"), True, "the condition is timed")
    eq(ids(R(facts(held=600))), [], "under 15 minutes: not yet")
    eq(ids(R(facts(held=None))), [], "no clock yet")
    eq(ids(R(facts(n=9))), [], "9 waiters in the class is under 10")
    eq(ids(R(facts(real=1800))), [], "a median real wait of exactly 30 minutes is not over it")
    eq(ids(R(facts(real=1801))), ["LAUNCHES-WAITING-AT-PICKER"], "one second over")
    eq(ids(R(facts(hosts=[host("worker_a", load5=60.0), host("worker_b", load5=75.0)]))), [], "no host under the free line (60 is not under 60)")
    eq(ids(R(facts(hosts=[host("worker_a", load5=85.0), host("worker_b", load5=59.9)]))), ["LAUNCHES-WAITING-AT-PICKER"], "one free host is enough")
    eq(R(facts(hosts=[host("worker_a", load5=85.0), host("worker_b", load5=59.9)]))[0].evidence["free"], {"worker_b": 59.9})
    eq(ids(R(facts(hosts=[host("worker_a", load5=85.0), host("worker_b", load5=20.0, reachable=0)]))), [], "an unreachable host is not spare capacity")
    eq(ids(R(facts(age=301))), [], "a sample over 5 minutes old says nothing")
    eq(W.conditions(facts(age=301)).get("picker-wait"), None, "and the clock stops with it")
    f = facts(); f["admission"] = None
    eq(ids(R(f)), [], "no admission sample")
    f = facts(); f["admission"]["ordered_picker"] = {"waiters": 110}
    eq(ids(R(f)), [], "no real ages in the sample (the ordered picker is off)")
    f = facts(); del f["sched"]
    eq("(the load hold is" not in R(f)[0].message, True, "without the hold figure the sentence leaves it out")
    eq(W.conditions(facts(store_stale=True)).get("picker-wait"), None, "a stale store times nothing")
    # the listed wait is NOT what is judged: a class listed at 53 s whose processes are 69 min old fires (the lost place)
    f = facts(); f["admission"]["ordered_picker"]["real"]["by_class"]["5"]["listed_median_s"] = 5
    eq(ids(R(f)), ["LAUNCHES-WAITING-AT-PICKER"])


@case
def g_a_launcher_that_gave_up_keeps_the_picker_warning_until_it_is_put_back_or_ruled():
    """XO's condition, 7 Dec: LAUNCHES-WAITING-AT-PICKER must not clear merely because the count fell. A launcher that
    gives up leaves the picker's waiter list; lane 6 logs it (rr/picker-gaveup.log) from the scheduler's switch-on."""
    H, H2 = "a" * 40, "b" * 40
    ln = lambda t, kind, pr="85345", head=H, tag="cover85345g0dac", waited="14400", who="queue-X-gaterow.sh": "\t".join(
        [str(t), "2026-12-07T00:00:00Z", kind, pr, head, tag, waited, who])
    G = lambda *lines: W.gaveup_read("\n".join(lines) + "\n", NOW)
    g = G(ln(NOW - 5000, "GAVEUP"), ln(NOW - 900, "GAVEUP", pr="85853", tag="cover85853g0dac"), ln(NOW - 300, "REPLACED", pr="85853", tag="cover85853g0dac"))
    eq((g["n"], g["last_hour"], g["bad"]), ({"GAVEUP": 2, "REPLACED": 1}, 1, 0))
    eq([(o["pr"], o["tag"], o["waited_s"]) for o in g["open"]], [("85345", "cover85345g0dac", 14400)], "the one put back is closed; the other is open")
    eq(G(ln(NOW - 5000, "GAVEUP"), ln(NOW - 100, "RULED"))["open"], [], "a ruling closes it too")
    eq(len(G(ln(NOW - 5000, "GAVEUP"), ln(NOW - 100, "REPLACED", head=H2))["open"]), 1, "a line for another head does not close it")
    eq(len(G(ln(NOW - 5000, "GAVEUP"), ln(NOW - 100, "REPLACED", tag="cover85345other"))["open"]), 1, "nor one for another tag")
    eq(len(G(ln(NOW - 100, "REPLACED"), ln(NOW - 50, "GAVEUP"))["open"]), 1, "a put-back BEFORE the give-up does not close it")
    eq(len(G(ln(NOW - 5000, "GAVEUP"), ln(NOW - 4000, "REPLACED"), ln(NOW - 30, "GAVEUP"))["open"]), 1, "given up again after being put back: open again")
    eq(G(ln(NOW - 86401, "GAVEUP"))["open"], [], "a give-up over a day old is no longer shown as open")
    eq([(o["pr"], o["t"]) for o in G(ln(NOW - 86401, "GAVEUP"))["old_open"]], [("85345", NOW - 86401)], "but it is kept apart, never dropped")
    eq(G(ln(NOW - 86400, "GAVEUP"))["old_open"], [], "exactly a day is not yet old")
    eq(G(ln(NOW - 200000, "GAVEUP"), ln(NOW - 100000, "RULED"))["old_open"], [], "an old one that was ruled is closed")
    eq(len(G(ln(NOW - 86400, "GAVEUP"))["open"]), 1, "exactly a day: still open")
    eq(G(ln(NOW - 86401, "GAVEUP"))["n"], {}, "and not in the 24-hour counts")
    g = G("not a line", "123\tx\tELSE\t1\t" + H + "\ttag", ln(NOW - 10, "GAVEUP", waited=""), "")
    eq((g["bad"], len(g["open"]), g["open"][0]["waited_s"]), (2, 1, None), "unreadable lines are counted, never guessed; an empty wait is None")
    eq(W.gaveup_read("", NOW), {"n": {}, "last_hour": 0, "bad": 0, "open": [], "old_open": []})
    with tempfile.TemporaryDirectory() as d:
        eq(W.gaveup_facts(d, NOW), None, "no log yet: no fact")
        open(os.path.join(d, "picker-gaveup.log"), "w").write(ln(NOW - 60, "GAVEUP") + "\n")
        eq(len(W.gaveup_facts(d, NOW)["open"]), 1)
    R = W.rule_launches_waiting_at_picker
    one = G(ln(NOW - 2000, "GAVEUP"))
    def facts(waiting=True, held=1200, gaveup=one, **kw):
        f = healthy(hosts=[host("worker_a", load5=31.0), host("worker_b", load5=34.0)], **kw)
        n = 110 if waiting else 3
        f["admission"] = {"t": NOW - 40, "picks": 4, "holds": {"PACE": 47}, "ordered_picker": {"waiters": n, "real": {"by_class": {
            "5": {"n": n, "listed_median_s": 53, "real_median_s": 4163, "lost_place": 59}}}}}
        f["sched"] = {"load_hold": 90.0}
        f["gaveup"] = gaveup
        f["held"] = {"picker-wait": held} if held is not None else {}
        return f
    a = R(facts(waiting=False))
    eq(ids(a), ["LAUNCHES-WAITING-AT-PICKER"], "the count fell under the line, one give-up is open: the warning stays")
    eq("not because they all" in a[0].message and "#85345 cover85345g0dac" in a[0].message and "after waiting 4 h" in a[0].message and "lane 6 puts each back" in a[0].message, True, a[0].message)
    eq((a[0].severity, a[0].evidence["waiting"], len(a[0].evidence["gave_up_open"])), ("warn", None, 1))
    eq(W.conditions(facts(waiting=False)).get("picker-wait"), True, "and its clock keeps running (the same key, so the time held carries over)")
    eq(ids(R(facts(waiting=False, gaveup=G(ln(NOW - 2000, "GAVEUP"), ln(NOW - 60, "REPLACED"))))), [], "put back: it clears")
    eq(W.conditions(facts(waiting=False, gaveup=G(ln(NOW - 2000, "GAVEUP"), ln(NOW - 60, "RULED")))).get("picker-wait"), None, "ruled: the clock stops")
    eq(ids(R(facts(waiting=False, gaveup=None))), [], "no log at all: as before")
    eq(ids(R(facts(waiting=False, held=600))), [], "a give-up alone warns only after the same 15 minutes")
    a = R(facts())
    eq("110 launches" in a[0].message and "Also: 1 launch(es) GAVE UP" in a[0].message and len(a[0].evidence["gave_up_open"]) == 1, True, "still waiting AND a give-up open: both said in one warning")
    eq("GAVE UP" in R(facts(gaveup=G()))[0].message, False, "nothing open: the warning reads as before")
    eq(W.conditions(facts(waiting=False, store_stale=True)).get("picker-wait"), None, "a stale store times nothing")
    six = G(*[ln(NOW - 3000 + i, "GAVEUP", pr=str(15000 + i), tag="t%d" % i) for i in range(6)])
    eq("and more" in R(facts(waiting=False, gaveup=six))[0].message and "6 launch(es)" in R(facts(waiting=False, gaveup=six))[0].message, True, "five are named, the rest counted")
    f = facts(waiting=False); f["now"] = NOW
    line = W.gaveup_line(f)
    eq("1 gave up (1 in the last hour), 0 put back" in line and "**1 still open**" in line and "#85345 cover85345g0dac" in line, True, line)
    f["gaveup"] = G(ln(NOW - 200000, "GAVEUP", pr="85001", tag="old1"), ln(NOW - 100000, "GAVEUP", pr="85002", tag="old2"))
    eq("none open" in W.gaveup_line(f) and "**2 OLDER THAN A DAY never put back or ruled**" in W.gaveup_line(f) and "oldest #85001 old1" in W.gaveup_line(f), True, W.gaveup_line(f))
    eq(ids(R(facts(waiting=False, gaveup=f["gaveup"]))), [], "the old ones are on the page, not in the warning")
    f["gaveup"] = G(ln(NOW - 2000, "GAVEUP"), ln(NOW - 60, "REPLACED"), "junk")
    eq("none open" in W.gaveup_line(f) and "1 line(s) in the log could not be read" in W.gaveup_line(f), True, W.gaveup_line(f))


@case
def g_wholecrate_switch_and_the_signers_list():
    """Option B phase 1: with the switch at record or on, a missing, unreadable or hour-old ready list is a warning."""
    R = W.rule_wholecrate_list
    fresh = {"age_s": 400, "ready": 3, "judged": 160, "complete": True}
    for sw in (None, "", "off", "banana"):
        eq(ids(R(healthy(wholecrate={"switch": sw, "list": None}))), [], f"switch {sw!r}: off, no list needed")
    for sw in ("record", "on"):
        eq(ids(R(healthy(wholecrate={"switch": sw, "list": fresh}))), [], "a fresh list")
        eq(ids(R(healthy(wholecrate={"switch": sw, "list": dict(fresh, age_s=3600)}))), [], "exactly the limit is not over it")
        for L, word in ((None, "is not there"), ("unreadable", "cannot be read"), (dict(fresh, age_s=3601), "is 60 min old")):
            a = R(healthy(wholecrate={"switch": sw, "list": L}))
            eq(ids(a), ["WHOLECRATE-LIST-STALE"], f"{sw} {L}")
            eq((a[0].severity, word in a[0].message), ("warn", True), a[0].message)
    eq("launches its whole-crate run as before" in R(healthy(wholecrate={"switch": "on", "list": None}))[0].message, True)
    eq("record only" in R(healthy(wholecrate={"switch": "record", "list": None}))[0].message, True)
    eq(ids(R(healthy())), [], "no wholecrate facts at all")
    # the facts, from files
    d = tempfile.mkdtemp()
    try:
        sw, rd = os.path.join(d, "sw"), os.path.join(d, "ready.json")
        eq(W.wholecrate_facts(NOW, sw, rd), {"switch": None, "list": None})
        open(sw, "w").write("record   # a comment\n")
        json.dump({"t": NOW - 120, "ready": {"1 a": "k"}, "judged": ["1 a", "2 b"], "complete": False}, open(rd, "w"))
        eq(W.wholecrate_facts(NOW, sw, rd), {"switch": "record", "list": {"age_s": 120, "ready": 1, "judged": 2, "complete": False}})
        open(rd, "w").write('{"t": 1, "ready"')
        eq(W.wholecrate_facts(NOW, sw, rd)["list"], "unreadable")
        open(rd, "w").write('{"t": 1, "ready": {}}')
        eq(W.wholecrate_facts(NOW, sw, rd)["list"], "unreadable", "no judged list: not the agreed shape")
    finally:
        shutil.rmtree(d, ignore_errors=True)
    line = W.wholecrate_line(healthy(wholecrate={"switch": "on", "list": dict(fresh, complete=False)}))
    eq("ON (" in line and "3 commit(s) wait only for the whole-crate run" in line and "did NOT finish" in line, True, line)
    eq("off (no switch file" in W.wholecrate_line(healthy(wholecrate={"switch": None, "list": None})), True)


@case
def g_a_pacing_file_the_picker_set_aside_is_a_warning_until_someone_writes_what_was_decided():
    """7 Dec 2026: rr/PICK-CHARGE-BY-KIND set itself aside at 03:19:34Z and nobody noticed for 67 minutes."""
    d = tempfile.mkdtemp()
    try:
        ts = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime(NOW - 4000))
        name = "PICK-CHARGE-BY-KIND.reverted-" + ts
        p = os.path.join(d, name); open(p, "w").write("5 x\n"); os.utime(p, (NOW - 90000, NOW - 90000))    # a rename keeps the OLD file time
        open(os.path.join(d, "PICK-CHARGE-BY-KIND.reverted-" + time.strftime("%Y%m%dT%H%M%SZ", time.gmtime(NOW - 70000))), "w").write("x\n")   # yesterday's
        open(os.path.join(d, "PICK-GAP.reverted-" + time.strftime("%Y%m%dT%H%M%SZ", time.gmtime(NOW - 90000))), "w").write("x\n")               # over 24 h ago
        open(os.path.join(d, "PICK-LOAD-WEIGHT.bak-r37"), "w").write("x\n"); open(os.path.join(d, "CHANGES.md"), "w").write("- nothing about it\n")
        a = W.pacing_aside(d, NOW)
        eq([(x["file"], x["name"], x["t"], x["said"]) for x in a], [("PICK-CHARGE-BY-KIND", name, NOW - 4000, False)], "the newest set-aside inside 24 h, dated from its NAME")
        al = W.rule_pacing_aside(healthy(pacing_aside=a))
        eq([(x.id, x.severity) for x in al], [("PACING-FILE-SET-ASIDE PICK-CHARGE-BY-KIND", "warn")])
        eq("the flat charge of 10 a start applies" in al[0].message and "no line of rr/CHANGES.md names " + name in al[0].message and "cp rr/" + name in al[0].message, True, al[0].message)
        open(os.path.join(d, "CHANGES.md"), "a").write("2026 v3 PICK-CHARGE-BY-KIND REVERTED ... File is now rr/" + name + " (kept); it stays off\n")
        a = W.pacing_aside(d, NOW)
        eq(a[0]["said"], True, "a CHANGES line that names the set-aside file")
        al = W.rule_pacing_aside(healthy(pacing_aside=a))
        eq((al[0].severity, "the decision is written there" in al[0].message), ("info", True), "written down: shown, no longer a warning")
        open(os.path.join(d, "PICK-CHARGE-BY-KIND"), "w").write("5 x\n")
        eq(W.pacing_aside(d, NOW), [], "the live file is back: nothing")
        os.unlink(os.path.join(d, "PICK-CHARGE-BY-KIND"))
        eq(W.pacing_aside(d, NOW + 86400 - 3999), [x for x in W.pacing_aside(d, NOW + 86400 - 3999)], "self-consistent")
        eq(len(W.pacing_aside(d, NOW + 86400 - 4001)), 1, "one second inside 24 hours")
        eq(W.pacing_aside(d, NOW + 86400 - 3999), [], "one second past 24 hours: gone")
        eq(W.pacing_aside(os.path.join(d, "nope"), NOW), [], "no folder: nothing, no error")
        eq(ids(W.rule_pacing_aside(healthy())), [], "no fact: no alert")
        open(os.path.join(d, "SCHED-V3-PLACE.reverted-" + ts), "w").write("mode on\n")
        eq(sorted(x["file"] for x in W.pacing_aside(d, NOW)), ["PICK-CHARGE-BY-KIND", "SCHED-V3-PLACE"], "the placement rule's file the same way")
        open(os.path.join(d, "PICK-GAP.reverted-notatime"), "w").write("x\n")
        eq(len(W.pacing_aside(d, NOW)), 2, "a name with no readable time is ignored")
    finally:
        shutil.rmtree(d, ignore_errors=True)


@case
def h_host_empty_after_30_min():
    f = healthy(hosts=[host("worker_a"), host("worker_b", running=0, queued=0)])
    eq(W.conditions(f).get("host-empty:worker_b"), True)
    assert "host-empty:worker_a" not in W.conditions(f)
    f["held"] = {"host-empty:worker_b": 1800}
    a = W.rule_host_empty(f)
    eq([(x.id, x.severity) for x in a], [("HOST-EMPTY worker_b", "info")])
    assert "candidate to stop" in a[0].message
    f["held"] = {"host-empty:worker_b": 1700}
    eq(ids(W.rule_host_empty(f)), [])
    f = healthy(hosts=[host("worker_b", running=0, queued=0)], rows=[row("l4t1-00000001-2a", host="worker_b")])
    assert "host-empty:worker_b" not in W.conditions(f), "a row recorded for the host means it is not empty"


@case
def i_host_unreachable():
    a = W.rule_host_unreachable(healthy(hosts=[host("worker_b", reachable=0), host("worker_a")]))
    eq([(x.id, x.severity) for x in a], [("HOST-UNREACHABLE worker_b", "page")])
    eq(ids(W.rule_host_unreachable(healthy(hosts=[host("worker_b", updated_at=NOW - 301)]))), ["HOST-UNREACHABLE worker_b"])
    # worker_a is retired (the Captain, 15 Dec 2026): unreachable or stale, it never pages
    eq(ids(W.rule_host_unreachable(healthy(hosts=[host("worker_a", reachable=0), host("worker_b")]))), [])
    eq(ids(W.rule_host_unreachable(healthy(hosts=[host("worker_a", updated_at=NOW - 301)]))), [])
    eq(ids(W.rule_host_unreachable(healthy())), [])


@case
def j_capacity_only_with_exactly_one_host():
    rows = [row(f"l4t{i:02d}-000000{i:02d}-a", age=1300) for i in range(21)]
    one = [host("worker_a"), host("worker_b", reachable=0)]
    a = W.rule_capacity(healthy(rows=rows, hosts=one))
    eq([(x.id, x.severity) for x in a], [("CAPACITY", "page")])
    assert "Start the second build host" not in a[0].message
    assert "a resize of worker_b is the Captain's to order (15 Dec 2026), never another machine" in a[0].message
    eq(ids(W.rule_capacity(healthy(rows=rows))), [], "two hosts up")
    eq(ids(W.rule_capacity(healthy(rows=rows[:20], hosts=one))), [], "20 is not more than 20")
    a = W.rule_capacity(healthy(waits=[100] * 8 + [2000, 2500], hosts=one))
    eq(ids(a), ["CAPACITY"], "90th percentile wait over 30 min")
    eq(a[0].evidence["wait_p90_s"], 2000)
    eq(ids(W.rule_capacity(healthy(waits=[100] * 9 + [2500], hosts=one))), [], "p90 is 100")
    eq(ids(W.rule_capacity(healthy(waits=[2500] * 3, hosts=one))), [], "too few rows for a percentile")
    eq(W.percentile([1, 2, 3, 4, 5, 6, 7, 8, 9, 10], 90), 9)


# ------------------------------------------------------------ rules k, l, m, n

@case
def k_drift_recorder_not_running():
    a = W.rule_drift(healthy(kv={"drift.last_commit_t": NOW - 1801}))
    eq([(x.id, x.severity) for x in a], [("DRIFT", "warn")])
    assert "drift recorder is not running" in a[0].message
    eq(ids(W.rule_drift(healthy(kv={"drift.last_commit_t": None}))), ["DRIFT"], "never ran")
    eq(ids(W.rule_drift(healthy())), [])


@case
def l_github_quota():
    g = {"t": NOW, "ok": True, "core": 799, "core_limit": 5000, "graphql": 4000, "graphql_limit": 5000}
    a = W.rule_github_quota(healthy(gh=g))
    eq([(x.id, x.severity) for x in a], [("GITHUB-QUOTA", "warn")])
    eq(ids(W.rule_github_quota(healthy(gh=dict(g, core=4000, graphql=10)))), ["GITHUB-QUOTA"])
    eq(ids(W.rule_github_quota(healthy(gh=dict(g, core=800, graphql=800)))), [])
    eq(ids(W.rule_github_quota(healthy(gh={"t": NOW, "ok": False, "err": "x"}))), [], "an unread quota is not a low quota")


@case
def l3_sched_security_no_data_is_could_not_look():
    """20 Dec 2026 (observer P2): l6dnsched's T:cargo-audit-backend ended rc 2 (NO DATA) night after night, the row's rc 0."""
    steps = json.dumps([[0, "T:cargo-deny-backend"], [0, "T:cargo-deny-keyservice"], [2, "T:cargo-audit-backend"]])
    row = {"tag": "l6dnsched-800bb957-l", "ended_at": NOW - 3600, "steps": steps}
    a = W.rule_sched_security(healthy(sched_security=[row]))
    eq([(x.id, x.severity) for x in a], [("SECURITY-SCHED-COULD-NOT-LOOK l6dnsched", "warn")])
    assert "T:cargo-audit-backend" in a[0].message and "COULD-NOT-LOOK" in a[0].message, a[0].message
    eq(a[0].evidence["no_data"], ["T:cargo-audit-backend"])
    red = dict(row, steps=json.dumps([[0, "T:cargo-deny-backend"], [1, "T:cargo-audit-backend"]]))
    eq(W.rule_sched_security(healthy(sched_security=[red]))[0].evidence["red"], ["T:cargo-audit-backend"])
    eq(W.rule_sched_security(healthy(sched_security=[dict(row, steps=json.dumps([[0, "T:cargo-audit-backend"]]))])), [], "all green")
    eq(W.rule_sched_security(healthy()), [], "no row in the window")
    # the store read: the newest ended row of the prefix, inside the window
    rw = T.db()
    try:
        rw.executemany("INSERT INTO rows (tag, host, slot, state, started_at, ended_at, steps) VALUES (?,?,?,?,?,?,?)",
                       [("l6dnsched-aaaaaaaa-1", "worker_b", "2a", "ended", NOW - 93600, NOW - 90000, "[]"),
                        ("l6dnsched-800bb957-l", "worker_b", "2b", "ended", NOW - 7200, NOW - 3600, steps),
                        ("l6dnsched-bbbbbbbb-2", "worker_b", "2c", "running", NOW - 60, None, "[]")])
        rw.commit()
        got = W.read_store(rw, NOW, dry=True, inject={})["sched_security"]
        eq([r["tag"] for r in got], ["l6dnsched-800bb957-l"])
    finally:
        rw.execute("DELETE FROM rows WHERE tag LIKE 'l6dnsched-%'"); rw.commit(); rw.close()


@case
def l5_pair_red():
    """20 Dec 2026: a pair-watch RED line pages as a warn with no session awake."""
    p = os.path.join(TMP, "pw-results.log")
    with open(p, "w") as fh:
        fh.write(time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(NOW - 600)) + " RESULT pwat-cb3dbfed-4 d8f3752283 RED: T:pw-sample_storage-api rc=101 | merges #87700 | names: x\n")
        fh.write(time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(NOW - 300)) + " RESULT pwau-007286a5-2j 7f011eee96 GREEN | merges #1\n")
        fh.write(time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(NOW - 50000)) + " RESULT pwaa-00000000-1 0000000000 RED: T:x rc=1\n")
    reds = W.pairwatch_reds(NOW, p)
    eq([r[1] for r in reds], ["pwat-cb3dbfed-4"], "the GREEN line and the 14-hour-old RED are not shown")
    a = W.rule_pair_red(healthy(pair_reds=reds))
    eq([(x.id, x.severity) for x in a], [("PAIR-RED pwat-cb3dbfed-4", "warn")])
    assert "T:pw-sample_storage-api rc=101" in a[0].message, a[0].message
    eq(W.rule_pair_red(healthy()), [])
    # 24 Dec 2026: a red whose merges all passed in later pair rows is shown as cured (info), and is not removed
    row = lambda ago, tag, word, prs: time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(NOW - ago)) + f" RESULT {tag} fd0499e0fb {word} | merges {prs} | pairs {prs}+#9\n"
    red = "RED: T:pw-sample_project-api rc=101"
    def got(*rows):
        with open(p, "w") as fh:
            fh.writelines(rows)
        return [(x.id, x.severity, x.message) for x in W.rule_pair_red(healthy(pair_reds=W.pairwatch_reds(NOW, p)))]
    a = got(row(900, "pwdg-a-1", red, "#1 #2"), row(300, "pwdj-b-2", "GREEN", "#3 #1 #2"))
    eq([x[:2] for x in a], [("PAIR-RED pwdg-a-1", "info")])
    assert a[0][2].startswith("CURED") and "pwdj-b-2" in a[0][2], a[0][2]
    eq(got(row(900, "r-a-1", red, "#1 #2"), row(300, "g-b-2", "GREEN", "#1"), row(200, "h-b-2", "GREEN", "#2"))[0][1], "info", "two rows between them")
    eq(got(row(900, "r-a-1", red, "#1 #2"), row(300, "g-b-2", "GREEN", "#1"))[0][1], "warn", "one merge still untested")
    eq(got(row(300, "g-b-2", "GREEN", "#1"), row(200, "r-a-1", red, "#1"))[0][1], "warn", "a green BEFORE the red cures nothing")
    eq(got(row(900, "r-a-1", red, "#1"), row(300, "g-b-2", "GREEN", "#12"))[0][1], "warn", "#12 is not #1; a paired merge (#9) is not a merge of the row")
    eq(got(row(900, "r-a-1", red, "#1"), row(300, "g-b-2", "NOT-RUN", "#1"))[0][1], "warn", "a row that did not run cures nothing")


@case
def l4_memory_brake():
    """20 Dec 2026 (observer): the slot trial 17 -> 19 -> 21 goes back on a new memory kill or 10 min of 0 effective memory."""
    calm = [(NOW - 3000 + 30 * i, 19.0, 10) for i in range(100)]
    eq(W.rule_memory_brake(healthy(mem=calm)), [])
    kill = calm[:-5] + [(t, e, 11) for t, e, _ in calm[-5:]]
    eq([(x.id, x.severity) for x in W.rule_memory_brake(healthy(mem=kill))], [("MEMORY-BRAKE oom", "warn")])
    reboot = calm[:-5] + [(t, e, 0) for t, e, _ in calm[-5:]]
    eq(W.rule_memory_brake(healthy(mem=reboot)), [], "a counter that goes down is a reboot, not kills")
    reboot_kill = calm[:-5] + [(t, e, 0) for t, e, _ in calm[-5:-2]] + [(t, e, 1) for t, e, _ in calm[-2:]]
    eq(W.rule_memory_brake(healthy(mem=reboot_kill))[0].evidence["rises"], 1, "a kill after the reboot still counts")
    # 27 Dec 2026 (observer): a kill in the memory test's own unit is said, not counted; any other kill counts as before
    at = kill[-5][0] - 8
    got = lambda mem, own: [(x.id, x.severity, x.evidence.get("rises", x.evidence.get("spared"))) for x in W.rule_memory_brake(healthy(mem=mem, oom_own=own))]
    OWN, OOM = lambda n: ("MEMORY-BRAKE own-test", "info", n), lambda n: ("MEMORY-BRAKE oom", "warn", n)
    eq(got(kill, [at]), [OWN(1)], "the test's own kill")
    eq(got(kill, []), [OOM(1)], "a kill no unit of the test explains")
    eq(got(kill, None), [OOM(1)], "an unread journal excuses nothing")
    eq(got(kill, [at - 300]), [OOM(1)], "a test's kill at another time excuses nothing")
    two = calm[:-5] + [(t, e, 12) for t, e, _ in calm[-5:]]
    eq(got(two, [at]), [OWN(1), OOM(1)], "two kills in one gap, one of them the test's")
    eq(got(two, [at, at + 1, at + 2]), [OWN(2)], "never more than the counter rose")
    eq(got(calm, [at]), [], "no rise, nothing to say")
    # the journal's reader, on the lines of 27 Dec 2026 15:31:30 AEDT
    unit = lambda t, u: f"{t:.6f} nostromo-build-2604 systemd[2107]: {u}"
    page = "\n".join([unit(at, "sampleci-over-memory-4015785-shipped.service: The kernel OOM killer killed some processes in this unit."),
                      unit(at, "sampleci-over-memory-4015785-shipped.service: Failed with result 'oom-kill'."),
                      unit(at, "app.slice: The kernel OOM killer killed some processes in this unit."),
                      unit(at, "l6-row.service: Failed with result 'oom-kill'."), "OOM-READ-OK"])
    calls = []
    run = lambda rc, out: lambda argv, timeout=0: (calls.append(argv), (rc, out, ""))[1]
    eq([round(x) for x in W.oom_own_units(kill, NOW, run(0, page))], [round(at)])
    eq(W.oom_own_units(kill, NOW, run(0, page.replace("OOM-READ-OK", ""))), None, "a cut-off answer is no answer")
    eq(W.oom_own_units(kill, NOW, run(255, "")), None)
    n = len(calls)
    eq(W.oom_own_units(calm, NOW, run(0, page)), []); eq(W.oom_own_units(None, NOW, run(0, page)), [])
    eq(len(calls), n, "nothing rose: the build machine is not asked")
    zero = [(t, 0.0 if t > NOW - 700 else 19.0, 10) for t, _, _ in calm]
    eq(ids(W.rule_memory_brake(healthy(mem=zero))), ["MEMORY-BRAKE zero"])
    short = [(t, 0.0 if t > NOW - 300 else 19.0, 10) for t, _, _ in calm]
    eq(W.rule_memory_brake(healthy(mem=short)), [], "5 minutes at 0 is not 10")
    blip = [(t, 0.0 if t > NOW - 700 and t != calm[-3][0] else 19.0 if t <= NOW - 700 else 1.0, 10) for t, _, _ in calm]
    eq(W.rule_memory_brake(healthy(mem=blip)), [], "one sample above 0 breaks the run")
    eq(W.rule_memory_brake(healthy(mem=None)), [], "an unread log is not a brake")
    # the reader: worker_b HOST lines only, the last 70 minutes
    p = os.path.join(TMP, "mem-samples.log")
    with open(p, "w") as fh:
        for t, e, k in [(NOW - 5000, 0, 9), (NOW - 60, 7, 10), (NOW - 30, 3, 11)]:
            fh.write(time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(t)) + f" worker_b HOST mem_total_kb=1 avail_eff_g={e} oom_kill={k} rows=3\n")
        fh.write(time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(NOW - 20)) + " worker_b ROW tag=x avail_eff_g=0 oom_kill=99\n")
    eq([(e, k) for _, e, k in W.mem_facts(NOW, p)], [(7.0, 10), (3.0, 11)])


@case
def l2_github_quota_reads_the_graphql_endpoint():
    """20 Dec 2026: the endpoint is answered by two counters (reset 23:02:00Z, the rate_limit page's, and another); at 09:29
    AEDT the other was at 0 while the page said 3868; the loops failed for ~40 min and GITHUB-QUOTA never fired."""
    page = json.dumps({"resources": {"core": {"remaining": 4701, "limit": 5000, "reset": 1797735720},
                                     "graphql": {"remaining": 3868, "limit": 5000, "reset": 1797735720}}})
    def gq(rem, reset):
        return (0, json.dumps({"data": {"rateLimit": {"limit": 5000, "remaining": rem, "resetAt": reset}}}), "")
    A, B = "2026-12-19T23:02:00Z", "2026-12-19T22:30:54Z"
    def fake(reads):
        seq, asked = list(reads), []
        def run(cmd, timeout=120, **kw):
            if cmd[:3] == ["gh", "api", "rate_limit"]:
                return (0, page, "")
            if cmd[:3] == ["gh", "api", "graphql"]:
                asked.append(1)
                return seq.pop(0) if seq else (1, "", "no more reads in this test")
            return (1, "", "not in this test")
        run.asked = asked
        return run
    old = T.run
    try:
        # this morning: the first two reads land on the page's counter, the third on the empty one
        T.run = fake([gq(3868, A), gq(3867, A), gq(0, B), gq(3866, A)])
        g, fresh = W.gh_quota(None, NOW)
        eq((g["graphql"], g["core"], fresh), (0, 4701, True))
        eq(g["graphql_reset"], calendar.timegm((2026, 12, 19, 22, 30, 54, 0, 0, 0)))
        eq(len(T.run.asked), 3, "stops once two counters are seen")
        eq(ids(W.rule_github_quota(healthy(gh=g))), ["GITHUB-QUOTA"], "the empty counter fires the alert")
        # the other counter is fuller: the page's lower figure stands, no alert
        T.run = fake([gq(4570, "2026-12-19T23:30:56Z"), gq(4569, "2026-12-19T23:30:56Z"), gq(3670, A)])
        g, _ = W.gh_quota(None, NOW)
        eq(g["graphql"], 3670 if 3670 < 3868 else 3868)
        assert "4569 reset 23:30Z" in g["graphql_src"], g
        eq(ids(W.rule_github_quota(healthy(gh=g))), [])
        # a refusal after a healthy read: empty
        T.run = fake([gq(4570, A), (1, "", "GraphQL: API rate limit already exceeded for user ID 1. (RATE_LIMITED)")])
        g, _ = W.gh_quota(None, NOW)
        eq(g["graphql"], 0, "a read refused for its rate limit counts as nothing left")
        eq(ids(W.rule_github_quota(healthy(gh=g))), ["GITHUB-QUOTA"])
        # one counter only, six reads: kept, no endless reading
        T.run = fake([gq(4000 - i, A) for i in range(10)])
        g, _ = W.gh_quota(None, NOW)
        eq((g["graphql"], len(T.run.asked)), (3868 if 3868 < 3995 else 3995, W.GH_GQL_READS))
        # every read fails for another reason: the page's figure, labelled
        T.run = fake([(1, "", "connection reset")] * 6)
        g, _ = W.gh_quota(None, NOW)
        eq((g["graphql"], g["ok"]), (3868, True), "any other failure keeps the rate_limit page's figure")
        assert "not read" in g["graphql_src"], g
        eq(W.gh_quota(g, NOW + 10), (g, False), "read at most every GH_EVERY_S")
    finally:
        T.run = old


@case
def m_frozen_row():
    rows = [row("cover1-00000001-a", state="running", log_mtime=NOW - 2701), row("cover2-00000002-b", state="running", log_mtime=NOW - 2600),
            row("cover3-00000003-c", state="queued", log_mtime=NOW - 9000)]
    a = W.rule_frozen_row(healthy(rows=rows))
    eq([(x.id, x.severity) for x in a], [("FROZEN-ROW cover1-00000001-a", "warn")])
    many = [row(f"cover{i}-000000{i:02d}-a", state="running", log_mtime=NOW - 3000 - i) for i in range(12)]
    a = W.rule_frozen_row(healthy(rows=many))
    eq(len(a), 10, "at most 10 listed")
    eq((a[0].id, a[0].evidence["frozen_total"]), ("FROZEN-ROW cover11-00000011-a", 12))
    # a row still in its first step is one long silent step by design (measured: up to 162 min): 3 h, not 45 min
    first = [row("cover1-00000001-a", state="running", log_mtime=NOW - 9000, steps=None)]
    eq(ids(W.rule_frozen_row(healthy(rows=first))), [], "150 min in the first step")
    first[0]["log_mtime"] = NOW - 10801
    a = W.rule_frozen_row(healthy(rows=first))
    eq(ids(a), ["FROZEN-ROW cover1-00000001-a"], "over 3 h in the first step")
    assert "still in its first step" in a[0].message
    # 14 Dec: the scheduled classification gate runs one silent step of 188-210 min; its kind's longest clean run x 1.25
    gate = [row("crschedgig2d4f-6ebdf0ce-9", state="running", log_mtime=NOW - 12500, steps=None, stem="crschedgig2d4f",
                usual_s=12600)]
    eq(ids(W.rule_frozen_row(healthy(rows=gate))), [], "208 min in a gate whose clean runs take 210 min")
    gate[0]["log_mtime"] = NOW - 15751
    a = W.rule_frozen_row(healthy(rows=gate))
    eq(ids(a), ["FROZEN-ROW crschedgig2d4f-6ebdf0ce-9"], "over 1.25 x its longest clean run")
    assert "longest clean run is" in a[0].message
    # a short usual run never lowers the flat limit
    short = [row("cover1-00000001-a", state="running", log_mtime=NOW - 9000, steps=None, usual_s=600)]
    eq(ids(W.rule_frozen_row(healthy(rows=short))), [], "a 10-min usual run does not lower the 3-h first-step limit")
    eq(W.usual_key("crschedgig2d4f"), "crschedgg2d4f")
    eq(W.usual_key("crschedgg2d4f"), "crschedgg2d4f")
    eq(W.usual_key(None), "")


@case
def n_disk():
    a = W.rule_disk(healthy(hosts=[host("worker_a", disk_free_gb=299.0), host("worker_b")]))
    eq([(x.id, x.severity) for x in a], [("DISK worker_a", "page")], "until 8 Dec a warning at 300 GB; that is past the row guard's line")
    eq(ids(W.rule_disk(healthy(hosts=[host("worker_a", disk_free_gb=1300.0), host("worker_b", disk_free_gb=None)]))), [])


# ------------------------------------------------------------ evaluate and transition

@case
def stale_store_pauses_its_rules_and_holds_their_alerts():
    f = healthy(kv={"evlog.heartbeat": NOW - 900}, hosts=[host("worker_a", reachable=0, disk_free_gb=1.0)], store_stale=True)
    alerts, blind = W.evaluate(f)
    eq(ids(alerts), ["LOOP-DOWN train-evlog"], "one page for one cause")
    prev = {"DISK worker_a": {"since": NOW - 100, "severity": "warn", "message": "m"},
            "DRIFT": {"since": NOW - 100, "severity": "warn", "message": "m"}}
    open_now, raised, cleared = W.transition(prev, alerts, NOW, blind)
    assert "DISK worker_a" in open_now, "an alert whose inputs cannot be read is held, not cleared"
    eq([c[0] for c in cleared], ["DRIFT"])


@case
def a_broken_rule_shows_and_does_not_stop_the_others():
    f = healthy(amrun_stopped={"mtime": NOW, "head": "x"})
    f["hosts"] = [{"host": "worker_a"}, None]   # malformed input for the host rules
    got = ids(W.evaluate(f)[0])
    assert "RUNNER-STOP-FILE" in got and any(i.startswith("WATCHDOG-RULE-ERROR ") for i in got), got


@case
def transition_raise_hold_escalate_clear():
    a1 = W.Alert("HOLD-FILE HOLD-MAIN", "info", "m", {})
    o1, r1, c1 = W.transition({}, [a1], 100)
    eq((len(r1), len(c1), o1["HOLD-FILE HOLD-MAIN"]["since"]), (1, 0, 100))
    o2, r2, c2 = W.transition(o1, [a1], 160)
    eq((len(r2), len(c2), o2["HOLD-FILE HOLD-MAIN"]["since"]), (0, 0, 100), "held: no second event")
    o3, r3, c3 = W.transition(o2, [a1._replace(severity="warn")], 220)
    eq((r3[0][1], o3["HOLD-FILE HOLD-MAIN"]["since"]), ("info", 100), "a severity change is reported once, same id")
    o4, r4, c4 = W.transition(o3, [], 400)
    eq((o4, r4, [(c[0], c[2]) for c in c4]), ({}, [], [("HOLD-FILE HOLD-MAIN", 300)]))


# ------------------------------------------------------------ end to end in a temp folder

def write(path, text, age=None, now=NOW):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as fh:
        fh.write(text)
    if age is not None:
        os.utime(path, (now - age, now - age))


def fresh_state():
    """An empty state store and empty live folders for one end-to-end case."""
    for d in (STATE, RR, STAGE89, LANE_SIX):
        shutil.rmtree(d)
        os.makedirs(d)
    os.makedirs(os.path.join(STAGE89, "union"))
    open(os.path.join(RR, "placements.log"), "w").close()
    c = T.db()
    for h in ("worker_a", "worker_b"):
        c.execute("INSERT INTO hosts (host, reachable, load5, running, queued, disk_free_gb, updated_at) VALUES (?,1,80,5,0,4000,?)", (h, NOW))
    c.commit()
    return c


def tick(c, now, without=(), agent=0, dry=False, arm_units=()):
    """One watchdog pass at `now` with the recorder and drift timer healthy."""
    T.kv_set(c, "evlog.heartbeat", now - 5)
    T.kv_set(c, "drift.last_commit_t", now - 5)
    c.execute("UPDATE hosts SET updated_at=?", (now,))
    c.commit()
    # full_runs and launcher_drops are injected as "not read": left out, a pass reads GitHub's real full runs and this
    # box's real launcher files, and eight of these tests failed on 8 Dec for as long as a real full run was red
    inj = {"procs": [dict(p, start=NOW - 7200) for p in procs(without)], "units": {}, "agent": agent,
           "arm_units": None if arm_units is None else list(arm_units), "full_runs": None, "launcher_drops": None, "stacks": None, "head_unsafe": None, "head_rule": None,   # not read: a pass must not read GitHub's real full runs (8 Dec: eight tests failed while a real run was red)
           "gh": {"t": now, "ok": True, "core": 4000, "core_limit": 5000, "graphql": 4000, "graphql_limit": 5000}}
    return quiet(W.run_pass, c, dry=dry, inject=inj, now=now)


def quiet(fn, *a, **kw):
    """Call fn with stdout discarded: a pass prints its ALERT / CLEAR lines, which would bury the PASS / FAIL lines."""
    old = sys.stdout
    sys.stdout = open(os.devnull, "w")
    try:
        return fn(*a, **kw)
    finally:
        sys.stdout.close()
        sys.stdout = old


def events(c, kind, subject=None):
    q, args = "SELECT subject, data FROM events WHERE kind=?", [kind]
    if subject:
        q, args = q + " AND subject=?", args + [subject]
    return [(r[0], json.loads(r[1])) for r in c.execute(q, args)]


def alert_lines():
    try:
        return [json.loads(l) for l in open(W.ALERTS_FILE)]
    except OSError:
        return []


@case
def e2e_seeded_stop_raises_within_two_polls_then_one_clear():
    c = fresh_state()
    _, open_now, raised, _ = tick(c, NOW)
    eq((open_now, raised), ({}, []), "healthy first pass")
    tick(c, NOW + 60, without=("signer",))      # poll 1 after the stop: seen down, inside the grace
    eq(events(c, "watchdog.alert"), [])
    tick(c, NOW + 120, without=("signer",))     # poll 2: raised
    tick(c, NOW + 180, without=("signer",))     # still down: no second alert
    al = events(c, "watchdog.alert", "LOOP-DOWN signer")
    eq(len(al), 1, "alert events")
    eq(al[0][1]["severity"], "page")
    assert "LOOP-DOWN signer" in open(W.STATUS_FILE).read(), "the open alert is repeated in STATUS.md while it holds"
    assert "LOOP-DOWN signer" in json.loads(T.kv_get(c, "watchdog.open"))
    tick(c, NOW + 240)                          # the loop is back
    cl = events(c, "watchdog.clear", "LOOP-DOWN signer")
    eq((len(cl), cl[0][1]["stood_s"]), (1, 120), "one clear, with how long it stood")
    eq(len(events(c, "watchdog.alert", "LOOP-DOWN signer")), 1)
    eq([(l["event"], l["id"]) for l in alert_lines()], [("alert", "LOOP-DOWN signer"), ("clear", "LOOP-DOWN signer")])
    eq(json.loads(T.kv_get(c, "watchdog.open")), {})
    day = os.path.join(STATE, "events", "2026-12-06.jsonl")
    eq(sorted(json.loads(l)["kind"] for l in open(day)), ["watchdog.alert", "watchdog.clear"], "event log file")
    c.close()


@case
def merge_line_time_only_and_full_stamp():
    """The observer, 10 Dec: rr/automerge.sh writes 'YYYY-MM-DDTHH:MM:SSZ ...' from then on; both forms give the same line."""
    tail = "AUTOMERGED #85717 21920d61 -> main dd0ad9a7fb5e7397 (tree = sim 5d44e453)"
    want = "10:52 AEDT (23:52Z) change #85717 (commit 21920d61) merged into main as 81ce8afd"
    eq(W.merge_line("23:52:14Z " + tail), want, "time only")
    eq(W.merge_line("2026-12-09T23:52:14Z " + tail), want, "full stamp")
    eq(W.merge_line("2026-12-10T00:01:02Z AUTOMERGED #1 aaaaaaaa -> integration/ExampleOrg-agents 0123456789"),
       "11:01 AEDT (00:01Z) change #1 (commit aaaaaaaa) merged into integration/ExampleOrg-agents as 01234567", "full stamp, other target")
    # the page's last five merges from a file of old lines then new ones
    write(os.path.join(RR, "automerge.log"), "22:00:00Z AUTOMERGED #1 aaaaaaaa -> main 1111111111 (tree = sim x)\n00:01:00Z REFUSE #2 x\n"
          "2026-12-10T00:03:00Z AUTOMERGED #3 bbbbbbbb -> main 3333333333 (tree = sim y)\n2026-12-10T00:04:00Z REFUSE #4 y\n")
    got = [W.merge_line(l) for l in W.tail_lines(W.MERGE_LOG, 2 << 20) if " AUTOMERGED #" in l][-5:]
    eq(got, ["09:00 AEDT (22:00Z) change #1 (commit aaaaaaaa) merged into main as 11111111",
             "11:03 AEDT (00:03Z) change #3 (commit bbbbbbbb) merged into main as 33333333"], "mixed file")
    os.remove(os.path.join(RR, "automerge.log"))


@case
def e2e_files_holds_queues_and_escalation():
    c = fresh_state()
    write(os.path.join(RR, "automerge-queue.txt"), "# main queue\n\n85689 " + "a" * 40 + " main\n85703 " + "b" * 40 + " main\n")
    write(os.path.join(RR, "automerge-queue-int.txt"), "\n# nothing\n")
    write(os.path.join(RR, "HOLD-MAIN"), "CODE FREEZE until the claim\nline two " + "x" * 300, age=600)
    write(os.path.join(RR, "HOLD-MAIN.released-claim33"), "old")
    write(os.path.join(RR, "HOLD-84357.txt"), "held")
    write(os.path.join(RR, "HOLD-14035.txt.released"), "released")
    write(os.path.join(STAGE89, "AMRUN-STOPPED"), "2026-12-06T00:00:00Z loop rc=2: TREE-DIFF " + "y" * 400)
    write(os.path.join(LANE_SIX, "automerge-loop2.out"), "00:00:01Z GUARD OK\nFOREIGN-TIP: exiting 7\nLOOP2-EXIT rc=7 00:00:02Z\n\n")
    write(os.path.join(RR, "automerge.log"), "23:52:14Z AUTOMERGED #85717 21920d61 -> main dd0ad9a7fb5e7397 (tree = sim 5d44e453)\n00:01:00Z REFUSE #1 x\n")
    f, open_now, raised, _ = tick(c, NOW, without=("merge-int", "merge-main"))
    eq([q["pr"] for q in f["queues"]["main"]], [85689, 85703], "queue lines; blank and # lines ignored")
    eq(f["queues"]["integration"], [])
    eq((sorted(f["holds"]), f["pr_holds"]), (["HOLD-MAIN"], [84357]), "released hold files are not holds")
    eq(len(f["holds"]["HOLD-MAIN"]["head"]), 120)
    eq((f["loop2_exit"], len(f["amrun_stopped"]["head"])), (7, 200))
    assert f["merges"] == ["10:52 AEDT (23:52Z) change #85717 (commit 21920d61) merged into main as 81ce8afd"], f["merges"]
    got = {a.id: a.severity for a, _ in raised}
    eq(got, {"HOLD-FILE HOLD-MAIN": "info", "RUNNER-STOP-FILE": "page", "LOOP-STOPPED-ON-PURPOSE merge-main": "page"},
       "raised (integration runner absent with an empty queue is silent)")
    _, _, raised, _ = tick(c, NOW + 3100, without=("merge-int", "merge-main"))   # the hold passes 60 min
    eq([(a.id, a.severity, was) for a, was in raised], [("HOLD-FILE HOLD-MAIN", "warn", "info")])
    eq(events(c, "watchdog.alert", "HOLD-FILE HOLD-MAIN")[-1][1].get("escalated_from"), "info")
    os.remove(os.path.join(RR, "HOLD-MAIN"))
    os.remove(os.path.join(STAGE89, "AMRUN-STOPPED"))
    _, open_now, _, cleared = tick(c, NOW + 3160, without=("merge-int", "merge-main"))
    eq(sorted(x[0] for x in cleared), ["HOLD-FILE HOLD-MAIN", "RUNNER-STOP-FILE"])
    eq(sorted(open_now), ["LOOP-STOPPED-ON-PURPOSE merge-main"])
    c.close()


@case
def e2e_store_rules_read_the_state_store():
    c = fresh_state()
    c.execute("UPDATE hosts SET reachable=0 WHERE host='worker_b'")
    c.execute("UPDATE hosts SET disk_free_gb=120 WHERE host='worker_a'")
    for i in range(22):
        c.execute("INSERT INTO rows (tag, host, kind, state, queued_at) VALUES (?,?,?,?,?)", (f"l4t{i}-0000000{i % 10}-a", "worker_a", "lane", "queued", NOW - 1500))
    c.execute("INSERT INTO rows (tag, host, kind, state, queued_at, started_at, log_mtime, steps) VALUES ('cover9-00000009-b','worker_a','cover','running',?,?,?,?)",
              (NOW - 9000, NOW - 9000, NOW - 4000, '[[0, "T:one"]]'))
    c.execute("INSERT INTO changes (pr, state, labels, author, base, first_seen) VALUES (85120, 'OPEN', '[\"train-hold\"]', 'someone', 'main', ?)", (NOW - 9000,))
    c.execute("INSERT INTO changes (pr, state, labels, author, base, first_seen) VALUES (15121, 'OPEN', '[\"threshold-docs\"]', 'x', 'main', ?)", (NOW,))
    T.emit(c, "change.label_added", 85120, t=NOW - 8000, label="train-hold", hold=True)
    c.commit()
    f, open_now, _, _ = tick(c, NOW)
    eq(sorted(open_now), ["CAPACITY", "DISK worker_a", "FROZEN-ROW cover9-00000009-b", "HOST-UNREACHABLE worker_b"])
    eq([(h["pr"], h["since"], h["exact"]) for h in f["held_changes"] if h["pr"] == 85120], [(85120, NOW - 8000, True)])
    assert "#85120 2 h 13 min (someone)" in open(W.STATUS_FILE).read()
    c.close()


@case
def e2e_a_row_asked_for_and_not_launched_pages_until_the_store_shows_it_started():
    # the whole path on files: rr/placements.log and rr/class-release.txt in the temp folder, the change and the row in a
    # temp store, one real pass each time (the cases on made-up facts are in test_placements.py)
    c = fresh_state()
    stamp = lambda t: time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(t))
    c.execute("INSERT INTO changes (pr, state, head, labels, author, base, first_seen) VALUES (86004, 'OPEN', ?, '[]', 'x', 'main', ?)", ("1" * 40, NOW - 9000))
    c.commit()
    open(os.path.join(RR, "class-release.txt"), "w").write("# class 1\n86004\n")
    open(os.path.join(RR, "placements.log"), "w").write(
        f"{stamp(NOW - 900)} LAUNCHED l1y86004-11111111 192.0.2.157 q pr=86004 head=11111111\n"
        f"{stamp(NOW - 600)} NOT-LAUNCHED l1x86004-11111111 pr=86004 head=11111111 why=refused :: remote-run: the remote command is 162878 bytes\n")
    f, open_now, raised, _ = tick(c, NOW)
    eq(sorted(open_now), ["ROW-NOT-LAUNCHED #86004"])
    eq(open_now["ROW-NOT-LAUNCHED #86004"]["severity"], "page")
    assert "remote-run: the remote command is 162878 bytes" in open_now["ROW-NOT-LAUNCHED #86004"]["message"]
    page = open(W.STATUS_FILE).read()
    assert "1 launched; not launched: no-pick 0, refused 1, error 0 (owed)" in page and "1 row(s) not launched and still owed" in page, page[-1500:]
    c.execute("INSERT INTO rows (tag, stem, sha, pr, host, kind, state, queued_at, started_at, log_mtime, steps) VALUES ('l1x86004-11111111-q','l1x86004',?,86004,'worker_a','lane','running',?,?,?,?)",
              ("1" * 40, NOW - 300, NOW - 300, NOW + 290, '[[0, "T:one"]]'))
    c.commit()
    _, open_now, _, cleared = tick(c, NOW + 300)
    eq(sorted(open_now), [], "the store shows the row started after the line: no longer owed, though no LAUNCHED line was written")
    eq([x[0] for x in cleared], ["ROW-NOT-LAUNCHED #86004"])
    os.remove(os.path.join(RR, "placements.log"))
    _, open_now, _, _ = tick(c, NOW + 600)
    eq({k: v["severity"] for k, v in open_now.items()}, {"PLACEMENTS-UNREAD": "warn"}, "the file gone: a warning that the rule is blind, never a page")
    c.close()


@case
def e2e_dry_writes_nothing():
    c = fresh_state()
    T.kv_set(c, "evlog.heartbeat", NOW - 5)
    c.commit()
    c.close()
    ro = T.db(readonly=True)
    _, open_now, raised, _ = quiet(W.run_pass, ro, dry=True, now=NOW, inject={"procs": procs(), "units": {}, "agent": 0, "arm_units": [], "full_runs": None, "launcher_drops": None, "stacks": None, "head_unsafe": None, "head_rule": None,
                                                                              "gh": {"t": NOW, "ok": False, "err": "not read"}})
    eq([a.id for a, _ in raised], ["DRIFT"], "the dry pass still evaluates")
    assert not os.path.exists(W.STATUS_FILE) and not os.path.exists(W.ALERTS_FILE), "dry wrote a file"
    eq(ro.execute("SELECT COUNT(*) FROM events").fetchone()[0], 0)
    eq(T.kv_get(ro, "watchdog.open"), None)
    ro.close()


def tree(*dirs):
    """Every file under the folders -> {path: (size, sha256)}; the store's -wal and -shm side files are left out (a
    read-only reader may touch them)."""
    import hashlib
    out = {}
    for d in dirs:
        for root, _, names in os.walk(d):
            for n in names:
                if n.endswith(("-wal", "-shm")):
                    continue
                p = os.path.join(root, n)
                with open(p, "rb") as fh:
                    b = fh.read()
                out[p] = (len(b), hashlib.sha256(b).hexdigest())
    return out


@case
def e2e_a_dry_pass_changes_no_file_even_when_it_reads_label_dates():
    # 8 Dec: my own --dry pass wrote <STATE>/label-times.json. The observer's test: fail if ANY file under the state
    # folder (or the live folders) changes during a dry pass, on a fixture that makes the pass read a label date.
    c = fresh_state()
    T.kv_set(c, "evlog.heartbeat", NOW - 5)
    head = "a" * 40
    c.execute("INSERT INTO changes (pr, head, state, labels, author, base, first_seen) VALUES (84357, ?, 'OPEN', '[\"train-hold\"]', 'x', 'main', ?)", (head, NOW - 90000))
    c.commit()
    c.close()
    rec = tempfile.mkdtemp(prefix="wd-receipts-")
    old_rec, old_run, asked = W.RECEIPTS, T.run, []
    try:
        open(os.path.join(rec, head), "w").close()
        os.utime(os.path.join(rec, head), (NOW - 7200, NOW - 7200))
        W.RECEIPTS = rec
        def run(cmd, timeout=120, **kw):
            asked.append(cmd)
            return (0, "2026-11-22T03:13:30Z\n", "") if cmd[:2] == ["gh", "api"] and "/issues/84357/events" in cmd[2] else (1, "", "not in this test")
        T.run = run
        before = tree(STATE, RR, STAGE89, LANE_SIX, rec)
        ro = T.db(readonly=True)
        f, _, _, _ = quiet(W.run_pass, ro, dry=True, now=NOW, inject={"procs": procs(), "units": {}, "agent": 0, "arm_units": [], "full_runs": None,
                                                                   "launcher_drops": None, "stacks": None, "head_unsafe": None, "head_rule": None, "hold_file": set(),
                                                                   "gh": {"t": NOW, "ok": False, "err": "not read"}})
        ro.close()
        st = [h for h in f["stale_holds"] if h["pr"] == 84357]
        eq((len(st), st and st[0]["label_t"] is not None), (1, True), "the fixture did make the pass read the label's date")
        assert any("/issues/84357/events" in " ".join(x) for x in asked), asked
        eq(tree(STATE, RR, STAGE89, LANE_SIX, rec), before, "a dry pass changed, added or removed a file")
        # the same pass, not dry, does keep the date: the test can tell the two apart
        rw = T.db()
        quiet(W.run_pass, rw, dry=False, now=NOW, inject={"procs": procs(), "units": {}, "agent": 0, "arm_units": [], "full_runs": None, "launcher_drops": None,
                                                          "stacks": None, "head_unsafe": None, "head_rule": None, "hold_file": set(), "gh": {"t": NOW, "ok": False, "err": "not read"}})
        rw.close()
        assert os.path.exists(W.LABEL_TIMES), "a live pass keeps the label dates"
    finally:
        W.RECEIPTS, T.run = old_rec, old_run
        shutil.rmtree(rec)


@case
def e2e_busy_store_defers_and_recovers():
    c = fresh_state()
    c.close()
    c = sqlite3.connect(os.path.join(STATE, "state.db"), timeout=0.2)   # short wait so the test is quick
    c.row_factory = sqlite3.Row
    tick(c, NOW)
    other = sqlite3.connect(os.path.join(STATE, "state.db"), timeout=0.2)
    other.execute("BEGIN IMMEDIATE")   # another writer (evlog mid-round) holds the store
    inj = {"procs": procs(("signer",)), "units": {}, "agent": 0, "arm_units": [], "full_runs": None, "launcher_drops": None, "stacks": None, "head_unsafe": None, "head_rule": None, "gh": {"t": NOW, "ok": False}}
    quiet(W.run_pass, c, inject=inj, now=NOW + 60)
    quiet(W.run_pass, c, inject=inj, now=NOW + 120)
    assert "state store was busy" in open(W.STATUS_FILE).read(), "the page says the write was deferred"
    eq(alert_lines(), [], "nothing half-written while busy")
    other.rollback()
    other.close()
    tick(c, NOW + 180, without=("signer",))
    tick(c, NOW + 240, without=("signer",))
    eq([l["id"] for l in alert_lines() if l["id"].startswith("LOOP-DOWN")], ["LOOP-DOWN signer"], "recorded once the store is free")
    c.close()


# ------------------------------------------------------------ STATUS.md

@case
def status_renders_plain_and_short_on_a_busy_day():
    held = [{"pr": 14000 + i, "author": "someone", "base": "main", "labels": ["train-hold"], "since": NOW - 90000 + i, "exact": i % 2 == 0}
            for i in range(40)]
    f = healthy(without=("merge-int", "signer"), kv={"reaper.heartbeat": NOW - 20},
                queues={"main": [qline(85689 + i) for i in range(9)], "integration": [qline(15295, "integration/ExampleOrg-agents")]},
                holds={"HOLD-ALL": {"mtime": NOW - 7000, "head": "freeze"}, "HOLD-MAIN": {"mtime": NOW - 100, "head": "tip"}},
                pr_holds=[84357, 14892], amrun_stopped={"mtime": NOW - 50, "head": "loop rc=2"}, held_changes=held,
                rows=[row(f"cover{i}-000000{i:02d}-a", state="running", log_mtime=NOW - 3000) for i in range(12)] + [row("l4t1-00000001-b", age=400)],
                merges=[f"0{i}:00:00Z change #{i} (commit aaaaaaaa) merged into main as bbbbbbbb" for i in range(5)])
    f["held"] = {"loop-absent:signer": 300, "loop-absent:merge-int": 1000, "queue-head:main": 8000}
    alerts, blind = W.evaluate(f)
    open_now, _, _ = W.transition({}, alerts, NOW, blind)
    assert len(open_now) > 14, f"fixture should overflow the alert list, got {len(open_now)}"
    text = W.render_status(f, open_now, [f"- 12:0{i} AEDT ALERT X (warn: y)" for i in range(10)])
    lines = text.splitlines()
    assert len(lines) <= 81, f"{len(lines)} lines"     # 80 until 8 Dec; the placements line (rr/placements.log) is one more
    assert sum("rr/placements.log, one line for every row asked for" in x for x in lines) == 1, "the placements line is on the page"
    f["wholecrate"] = {"switch": "on", "list": {"age_s": 300, "ready": 2, "judged": 150, "complete": True}}
    more = W.render_status(f, open_now, [f"- 12:0{i} AEDT ALERT X (warn: y)" for i in range(10)]).splitlines()
    assert len(more) == len(lines) + 1 <= 82 and any("one whole-crate test run per change" in x for x in more), "option B adds one line when in play"
    for want in ("# Build train: status", "AEDT", "UTC)", "## Open alerts: ", " page (needs a person now)", "## Loops", "## Build hosts",
                 "## Merge queues", "## Holds", "## Last 5 merges", "## GitHub quota", "## Last 10 alert and clear lines",
                 "signer timer", "DOWN for at least 5 min", "worker_a: reachable", "main: 9 waiting; first in line #85689",
                 "hold file HOLD-ALL", "AMRUN-STOPPED", "40 open changes carry one", "and 28 more", "core 4000 of 5000", "more (all open alerts"):
        assert want in text, f"missing {want!r}"
    first_alert = next(l for l in lines if l.startswith("- PAGE") or l.startswith("- WARN") or l.startswith("- INFO"))
    assert first_alert.startswith("- PAGE"), "pages are listed first"
    W.write_status(text)
    eq(open(W.STATUS_FILE).read(), text)
    assert not os.path.exists(W.STATUS_FILE + ".tmp"), "the temp file is renamed, not left"


@case
def status_says_a_retired_loop_is_off_on_purpose_and_a_lost_one_down():
    """28 Dec 2026 (the XO): the page called the union prune loop DOWN for 15 days, though the Captain's cut of 12 Dec retired it."""
    f = healthy(without=("union-prune", "autocover"))
    f["held"] = {"loop-absent:union-prune": 15 * 86400, "loop-absent:autocover": 900}
    lines = W.render_status(f, {}, []).splitlines()
    union = next(l for l in lines if l.startswith("- union prune loop"))
    assert "off on purpose: UNION-SKIP" in union and "DOWN" not in union, union
    assert "DOWN for at least 15 min" in next(l for l in lines if l.startswith("- autocover loop")), "a loop nobody retired still reads DOWN"


@case
def status_renders_on_empty_facts():
    f = healthy(hosts=[], gh=None, store_stale=True, kv={"evlog.heartbeat": None, "drift.last_commit_t": None})
    text = W.render_status(f, {}, [])
    for want in ("- none", "no host has been recorded yet", "could not be read", "has never written", "- none yet"):
        assert want in text, f"missing {want!r}"


# ------------------------------------------------------------ ARM-STALL (check arms waiting on each other)

def arms(units=3, oldest=3000, last=2000):
    """The `arms` fact: `units` active arm units, the oldest active for `oldest` s, the last arm start or end `last` s ago."""
    return {"units": units, "oldest_unit_since": None if oldest is None else NOW - oldest, "newest_unit_since": NOW - 60,
            "last_activity": None if last is None else NOW - last, "newest_log": "/x/arm_worker/run-15847-par.log"}


@case
def arm_stall_warns_after_15_min_then_pages_after_30():
    eq(W.rule_arm_stall(healthy(arms=arms(last=900))), [], "15 min exactly is not yet a stall")
    a = W.rule_arm_stall(healthy(arms=arms(last=901)))
    eq([(x.id, x.severity) for x in a], [("ARM-STALL", "warn")])
    for want in ("3 check-arm unit(s) are waiting", "the oldest since ", "(50 min)", "no arm has started or ended since ", "(15 min ago)",
                 "systemctl --user list-units 'l6-arm*'", "/x/arm_worker/run-15847-par.log", "can be signed"):
        assert want in a[0].message, f"missing {want!r} in {a[0].message}"
    eq(W.rule_arm_stall(healthy(arms=arms(last=1800)))[0].severity, "warn")
    b = W.rule_arm_stall(healthy(arms=arms(last=1801)))
    eq([(x.id, x.severity) for x in b], [("ARM-STALL", "page")])
    # the same id: one alert that escalates, not a second one
    open_now, raised, _ = W.transition({}, a, NOW)
    _, raised, _ = W.transition(open_now, b, NOW + 900)
    eq([(x.id, x.severity, was) for x, was in raised], [("ARM-STALL", "page", "warn")])
    # arm units that never wrote a line: judged by how long the oldest has been active
    eq(W.rule_arm_stall(healthy(arms=arms(oldest=2000, last=None)))[0].severity, "page")
    assert "ARM-STALL" in ids(W.evaluate(healthy(arms=arms(last=5000)))[0]), "the rule is in RULES"


@case
def arm_stall_silent_when_arms_are_active_recently():
    eq(W.rule_arm_stall(healthy(arms=arms(oldest=90000, last=120))), [], "an arm started or ended 2 min ago")
    eq(W.rule_arm_stall(healthy(arms=arms(oldest=600, last=5000))), [], "the oldest unit has been active only 10 min")
    eq(W.rule_arm_stall(healthy(arms=arms(oldest=1200, last=5000)))[0].severity, "warn", "stalled for the shorter of the two times")


@case
def arm_stall_counts_only_arms_ready_for_the_lock():
    # observer, 6 Dec: 36 units were counted while every one still waited for its rows launcher
    a = dict(arms(units=36, last=3000), running=0, at_lock=0, for_rows=36)
    eq(W.rule_arm_stall(healthy(arms=a)), [], "arms that wait for their rows are not held up by the arms")
    a = dict(arms(units=36, last=3000), running=1, at_lock=4, for_rows=31)
    got = W.rule_arm_stall(healthy(arms=a))
    eq([(x.id, x.severity) for x in got], [("ARM-STALL", "page")])
    assert "4 check-arm unit(s) are waiting at the arm lock and 1 hold(s) it" in got[0].message and "31 more still wait for their rows" in got[0].message, got[0].message


@case
def arm_stage_reads_where_an_arm_is():
    eq(W.arm_stage(1, {1: [(2, "sleep")]}), "rows")
    eq(W.arm_stage(1, {1: [(2, "flock")]}), "lock")
    eq(W.arm_stage(1, {1: [(2, "flock")], 2: [(3, "bash")]}), "running")
    eq(W.arm_stage(1, {1: [(2, "bash")], 2: [(3, "flock")], 3: [(4, "bash")]}), "running", "a flock deeper in the tree")
    eq(W.arm_stage(0, {1: [(2, "sleep")]}), "lock", "an unreadable unit counts as ready, so it still alerts")
    # units without the outer flock (per-host arm lock): read from the arm script's own process
    cl = {2: "bash /tmp/lane_six/arm-first-seq-noc.sh 15000:abc", 3: "sleep 30", 4: "bash arm-par.sh worker_a 15000 abc"}.get
    none = lambda pid: ""
    eq(W.arm_stage(1, {1: [(2, "bash")], 2: [(3, "sleep")]}, cmdline=lambda q: cl(q, "")), "lock", "the arm script waiting for a host")
    eq(W.arm_stage(1, {1: [(2, "bash")], 2: [(4, "bash")]}, cmdline=lambda q: cl(q, "")), "running", "an arm-par child = running")
    eq(W.arm_stage(1, {1: [(2, "bash")], 2: [(3, "sleep")]}, cmdline=none), "rows", "a plain shell loop is still the rows wait")


@case
def arm_stall_silent_with_no_arm_units():
    eq(W.rule_arm_stall(healthy(arms=arms(units=0, oldest=None, last=90000))), [], "no unit, old files")
    eq(W.rule_arm_stall(healthy(arms=arms(units=None, oldest=None, last=90000))), [], "systemd did not answer")
    eq(W.rule_arm_stall(healthy(arms=arms(units=2, oldest=None, last=90000))), [], "start times not readable")
    eq(W.rule_arm_stall(healthy()), [], "no arms fact at all")


@case
def e2e_arm_facts_come_from_the_units_and_the_arm_files():
    c = fresh_state()
    shutil.rmtree(W.ARM_WORKER, ignore_errors=True)
    eq(W.ARM_WORKER, os.path.join(TMP, "arm_worker"), "the arm folder is beside rr, inside the temp folder")
    write(os.path.join(W.ARM_WORKER, "run-14948-par.log"), "14948 ARM 14948 head=61b1a09b\n", age=2400)
    write(os.path.join(W.ARM_WORKER, "l6-14948-res-worker_a-par.json"), "{}", age=2000)
    write(os.path.join(W.ARM_WORKER, "run-15847-par.log"), "15847 ARM 15847 head=9e7d6e38\n", age=2100)
    write(os.path.join(W.ARM_WORKER, "notes.txt"), "not an arm file", age=5)
    units = [{"unit": "l6-arm-15134c.service", "since": NOW - 5000}, {"unit": "l6-armpar-i1-15225.service", "since": NOW - 90000},
             {"unit": "l6-arm-15860.service", "since": None}]
    f, open_now, raised, _ = tick(c, NOW, arm_units=units)
    eq(f["arms"], {"units": 3, "last_activity": NOW - 2000, "newest_log": os.path.join(W.ARM_WORKER, "run-15847-par.log"),
                   "oldest_unit_since": NOW - 90000, "newest_unit_since": NOW - 5000,
                   "running": 0, "at_lock": 3, "for_rows": 0})
    eq([(a.id, a.severity) for a, _ in raised], [("ARM-STALL", "page")])
    text = open(W.STATUS_FILE).read()
    assert "3 unit(s): 0 running, 3 waiting at the arm lock, 0 still waiting for their rows, the oldest since " in text and "; last arm start or end " in text and "(33 min ago)" in text, text
    write(os.path.join(W.ARM_WORKER, "run-15860-par.log"), "15860 ARM 15860 head=3b6135b8\n", age=20, now=NOW + 60)   # an arm starts
    _, open_now, _, cleared = tick(c, NOW + 60, arm_units=units)
    eq(([x[0] for x in cleared], open_now), (["ARM-STALL"], {}))
    f, open_now, _, _ = tick(c, NOW + 120, arm_units=[])
    assert "no unit waiting or running; last arm start or end " in open(W.STATUS_FILE).read()
    shutil.rmtree(W.ARM_WORKER)
    f, _, _, _ = tick(c, NOW + 180, arm_units=None)
    eq((f["arms"]["units"], f["arms"]["last_activity"]), (None, None), "no folder and no answer from systemd")
    assert "units could not be read (systemd did not answer); no arm start or end found" in open(W.STATUS_FILE).read()
    c.close()


# ------------------------------------------------------------ ROW-ENV (a gate-weakening variable in a build host's own environment)

POLICY = E.load_policy(os.path.join(TMP, "no-such-deny.json"))   # the built-in list
LOGIN = ["DBUS_SESSION_BUS_ADDRESS", "HOME", "LANG", "LOGNAME", "PATH", "PWD", "SHELL", "SHLVL", "SSH_CLIENT", "USER", "_"]


def envrep(profile=("HISTSIZE", "PATH"), rows=LOGIN, values=None, by_file=None, age=30, **kw):
    """A host's row-environment report as evlog stores it in kv rowenv.<host>."""
    r = {"t": NOW - age, "names": {"profile": list(profile), "rows": list(rows)}, "values": values or {},
         "by_file": by_file if by_file is not None else {"~/.bashrc": list(profile)}, "path_nonstd": [], "rows_sampled": 4,
         "rows_seen": 4, "partial": False, "error": None}
    r.update(kw)
    return r


@case
def row_env_pages_for_the_host_with_the_name_where_and_why():
    f = healthy(rowenv={"worker_a": envrep(profile=["HISTSIZE", "MIGRATION_IMMUTABLE_BASE_REF", "PATH"]), "worker_b": envrep()},
                rowenv_policy=POLICY)
    a = W.rule_row_env(f)
    eq([(x.id, x.severity) for x in a], [("ROW-ENV worker_a", "page")])
    for want in ("A variable that weakens a gate is set in build host worker_a's own environment", "(MIGRATION_IMMUTABLE_BASE_REF)",
                 "rows there are not trustworthy until it is removed", "MIGRATION_IMMUTABLE_BASE_REF is in the start-up file ~/.bashrc",
                 "check-migrations-immutable.sh", "names only, never values", "built-in list"):
        assert want in a[0].message, f"missing {want!r} in {a[0].message}"
    assert "HISTSIZE" not in a[0].message and "PATH is in" not in a[0].message, a[0].message
    eq(a[0].evidence["names"], ["MIGRATION_IMMUTABLE_BASE_REF"])
    assert "ROW-ENV worker_a" in ids(W.evaluate(f)[0]), "the rule is in RULES"
    # a launcher setting with the launcher's value is clean; with another value it pages
    ok = envrep(rows=LOGIN + ["RUST_TEST_THREADS"], values={"RUST_TEST_THREADS": ["1"]})
    eq(W.rule_row_env(healthy(rowenv={"worker_a": ok}, rowenv_policy=POLICY)), [])
    bad = envrep(rows=LOGIN + ["RUST_TEST_THREADS"], values={"RUST_TEST_THREADS": ["1", "64"]})
    b = W.rule_row_env(healthy(rowenv={"worker_b": bad}, rowenv_policy=POLICY))
    eq(ids(b), ["ROW-ENV worker_b"])
    assert "RUST_TEST_THREADS is in the row environment" in b[0].message and "64" not in b[0].message, b[0].message


@case
def row_env_lists_at_most_ten_names_in_one_alert():
    many = [f"CARGO_X{i:02d}" for i in range(14)]
    a = W.rule_row_env(healthy(rowenv={"worker_a": envrep(rows=LOGIN + many)}, rowenv_policy=POLICY))
    eq(len(a), 1)
    eq((a[0].evidence["names"], a[0].evidence["names_total"]), (many[:10], 14))
    assert "CARGO_X09 and 4 more)" in a[0].message and "CARGO_X10" not in a[0].message, a[0].message


@case
def row_env_silent_without_a_fresh_report_and_the_page_says_so():
    reps = {"worker_a": None, "worker_b": envrep(profile=["BASH_ENV"], age=W.ROWENV_STALE_S + 60)}
    f = healthy(rowenv=reps, rowenv_policy=POLICY)
    eq(W.rule_row_env(f), [], "no report yet, and a report too old to judge")
    eq(W.rowenv_line(f, "worker_a"), "row environment: not checked yet")
    assert W.rowenv_line(f, "worker_b").startswith("row environment: last checked ") and "no newer report" in W.rowenv_line(f, "worker_b")
    f = healthy(rowenv={"worker_a": {"t": NOW - 30, "names": None, "error": "PermissionError: Permission denied"}}, rowenv_policy=POLICY)
    eq(W.rule_row_env(f), [], "the host could not make the report")
    assert "could not be checked at " in W.rowenv_line(f, "worker_a") and "PermissionError" in W.rowenv_line(f, "worker_a")
    eq(W.rule_row_env(healthy()), [], "no rowenv fact at all")
    eq(W.rowenv_line(healthy(), "worker_a"), "row environment: not checked yet")
    # the reports come through evlog: while it is down the rule does not run and an open ROW-ENV alert is held, not cleared
    stale = healthy(store_stale=True, rowenv={"worker_a": envrep(profile=["BASH_ENV"])}, rowenv_policy=POLICY)
    alerts, blind = W.evaluate(stale)
    assert "ROW-ENV " in blind and "ROW-ENV worker_a" not in ids(alerts), (blind, ids(alerts))


@case
def e2e_row_env_is_read_from_the_store_and_shown_per_host():
    c = fresh_state()
    T.kv_set(c, "rowenv.worker_a", json.dumps(envrep(profile=["BASH_ENV", "PATH"], by_file={"~/.profile": ["BASH_ENV", "PATH"]})))
    T.kv_set(c, "rowenv.worker_b", "not json")
    f, open_now, raised, _ = tick(c, NOW)
    eq([(a.id, a.severity) for a, _ in raised], [("ROW-ENV worker_a", "page")])
    eq((f["rowenv"]["worker_b"], f["rowenv_policy"]["source"]), (None, "built-in list"))
    text = open(W.STATUS_FILE).read()
    assert "  - row environment: NOT CLEAN (checked " in text and "BASH_ENV in the start-up file ~/.profile" in text, text
    assert "  - row environment: not checked yet" in text, text
    T.kv_set(c, "rowenv.worker_a", json.dumps(envrep(age=-60)))   # the next report (written at NOW + 60) is clean
    T.kv_set(c, "rowenv.worker_b", json.dumps(envrep(age=-60)))
    _, open_now, _, cleared = tick(c, NOW + 90)
    eq(([x[0] for x in cleared], open_now), (["ROW-ENV worker_a"], {}))
    text = open(W.STATUS_FILE).read()
    eq(text.count("  - row environment: clean (checked "), 2, text)
    assert "1 start-up file(s) and 4 running row(s) read, names only; deny list: built-in list" in text, text
    # a PATH line in a start-up file that adds a folder: a page only when a running row's inherited PATH carries one too
    T.kv_set(c, "rowenv.worker_a", json.dumps(envrep(age=-150, path_nonstd=["~/.bashrc"], rows_path_nonstd=False)))
    T.kv_set(c, "rowenv.worker_b", json.dumps(envrep(age=-150, path_nonstd=["~/.bashrc"], rows_path_nonstd=True)))
    _, open_now, _, _ = tick(c, NOW + 180)
    eq(sorted(open_now), ["ROW-ENV worker_b"])
    msg = open_now["ROW-ENV worker_b"]["message"]
    assert "PATH is in the start-up file ~/.bashrc (a folder outside the standard set, and running rows carry one)" in msg, msg
    assert "add the folder to ENV_STD_PATH in train/host/rowscan.py" in msg, msg
    text = open(W.STATUS_FILE).read()
    assert "; noted, not a violation: PATH in the start-up file ~/.bashrc, assigned with a folder outside the standard set, but the 4 running rows sampled carry only standard folders: that line does not reach rows" in text, text
    c.close()


@case
def status_shows_the_arms_and_each_hosts_row_environment():
    f = healthy(arms=arms(units=17, oldest=90000, last=240), rowenv_policy=POLICY,
                rowenv={"worker_a": envrep(), "worker_b": envrep(rows=LOGIN + ["LD_PRELOAD"])})
    text = W.render_status(f, {}, [])
    loops = text.split("## Loops")[1].split("## Build hosts")[0]
    assert "- check arms (the checks a change's head needs before it can be signed): 17 unit(s): " in loops and "still waiting for their rows, the oldest since " in loops, loops
    assert "(25 h 00 min); last arm start or end " in loops and "(4 min ago)" in loops, loops
    hosts = text.split("## Build hosts")[1].split("## Merge queues")[0].splitlines()
    i1 = next(i for i, l in enumerate(hosts) if l.startswith("- worker_a:"))
    assert hosts[i1 + 1].startswith("  - row environment: clean (checked "), hosts[i1 + 1]
    i2 = next(i for i, l in enumerate(hosts) if l.startswith("- worker_b:"))
    assert hosts[i2 + 1].startswith("  - row environment: NOT CLEAN (checked ") and "LD_PRELOAD in the row environment" in hosts[i2 + 1], hosts[i2 + 1]
    assert "- check arms (the checks a change's head needs before it can be signed): not read" in W.render_status(healthy(), {}, [])


# ------------------------------------------------------------ HUNG-ROW (a running row whose CPU time is flat)

HUNG = "l4g62x85499-b8135bf7-24"


def cpu(*points, procs=7, step=60):
    """CPU samples for one row, one a minute, ending 30 s ago. points: (minutes before the newest sample, cpu_s), newest
    last; the figure moves in a straight line between points."""
    out = []
    for (m0, c0), (m1, c1) in zip(points, points[1:]):
        n = (m0 - m1) * 60 // step
        out += [[NOW - 30 - m0 * 60 + i * step, round(c0 + (c1 - c0) * i / n, 2), procs] for i in range(n)]
    return out + [[NOW - 30 - points[-1][0] * 60, points[-1][1], procs]]


def hung(samples, **kw):
    kw.setdefault("rows", [row(HUNG, state="running", host="worker_b", pr=85499)])
    return healthy(row_cpu={HUNG: samples}, **kw)


@case
def hung_row_flat_for_15_min_warns_and_for_30_min_pages():
    a = W.rule_hung_row(hung(cpu((17, 0), (15, 57), (0, 57))))         # worked up to 57 s, then nothing for 15 min
    eq([(x.id, x.severity) for x in a], [(f"HUNG-ROW {HUNG}", "warn")])
    for want in (f"Row {HUNG} on worker_b, slot 24, change #85499, is marked running", "no CPU time for 15 min",
                 "stood at 57 s since ", "with 7 live process(es)", "holding its seat", "read its processes on worker_b",
                 f"rr/ec2-stop-started.sh {HUNG} <reason>", "The watchdog never acts"):
        assert want in a[0].message, f"missing {want!r} in {a[0].message}"
    eq((a[0].evidence["flat_s"], a[0].evidence["cpu_s"], a[0].evidence["procs"]), (900, 57, 7))
    # when the host said what the row's processes are, the alert carries it (a lock wait reads flock / sleep; a hang, the binary)
    t = W.rule_hung_row(hung(cpu((17, 0), (15, 57), (0, 57)), row_tree={HUNG: {"tree": "sampleci_test=57.0 cargo=0.4 bash*3=0.0", "own_s": 57.4}}))
    assert "with 7 live process(es) (by name, busiest first, with each one's own CPU seconds: sampleci_test=57.0 cargo=0.4 bash*3=0.0). It is" in t[0].message, t[0].message
    eq(W.rule_hung_row(hung(cpu((16, 0), (14, 570), (0, 570)))), [], "flat for 14 min only")
    b = W.rule_hung_row(hung(cpu((32, 0), (30, 57), (0, 57))))
    eq([(x.id, x.severity) for x in b], [(f"HUNG-ROW {HUNG}", "page")])
    assert "no CPU time for 30 min" in b[0].message, b[0].message
    # under 20 s of growth in the window still counts as flat (a helper loop ticking over); 20 s or more does not
    eq(W.rule_hung_row(hung(cpu((15, 57), (0, 76.9))))[0].severity, "warn")
    eq(W.rule_hung_row(hung(cpu((15, 57), (0, 77)))), [])
    # slow growth: under 20 s in the last 15 min but not in the last 30: a warn that does not become a page
    eq(W.rule_hung_row(hung(cpu((30, 30), (0, 60))))[0].severity, "warn")
    # one id that escalates, and the rule is in RULES
    open_now, _, _ = W.transition({}, a, NOW)
    _, raised, _ = W.transition(open_now, b, NOW + 900)
    eq([(x.id, x.severity, was) for x, was in raised], [(f"HUNG-ROW {HUNG}", "page", "warn")])
    assert f"HUNG-ROW {HUNG}" in ids(W.evaluate(hung(cpu((20, 57), (0, 57))))[0])


@case
def hung_row_silent_while_cpu_grows_or_after_a_drop():
    eq(W.rule_hung_row(hung(cpu((60, 100), (0, 3700)))), [], "a row using a core")
    eq(W.rule_hung_row(hung(cpu((40, 500), (10, 500), (9, 300), (0, 300)))), [], "a drop 9 min ago: a process ended")
    a = W.rule_hung_row(hung(cpu((40, 500), (20, 500), (19, 300), (0, 300))))
    eq((a[0].severity, a[0].evidence["flat_s"]), ("warn", 19 * 60), "flat since the drop, 19 min ago")
    # a drop of a tick or two is a helper counted twice in one sample, not the row moving
    eq(W.rule_hung_row(hung(cpu((20, 57), (10, 57.02), (9, 57), (0, 57))))[0].evidence["flat_s"], 1200)


@case
def hung_row_silent_without_15_min_of_samples_or_when_not_running():
    eq(W.rule_hung_row(hung([])), [], "no samples")
    eq(W.rule_hung_row(healthy(rows=[row(HUNG, state="running")])), [], "no row_cpu fact at all")
    eq(W.rule_hung_row(hung(cpu((14, 57), (0, 57)))), [], "samples span 14 min")
    eq(W.rule_hung_row(hung(cpu((40, 57), (0, 57)), rows=[row(HUNG, state="queued")])), [], "not running")
    eq(W.rule_hung_row(hung(cpu((40, 57), (0, 57)), rows=[])), [], "the row ended: samples of a row that is not there")
    old = [[t - 600, c, p] for t, c, p in cpu((40, 57), (0, 57))]
    eq(W.rule_hung_row(hung(old)), [], "the newest sample is 10 min old: it does not speak for now")
    alerts, blind = W.evaluate(hung(cpu((40, 57), (0, 57)), store_stale=True))
    assert "HUNG-ROW " in blind and not [a for a in alerts if a.id.startswith("HUNG-ROW")], "held while the recorder is down"


@case
def hung_row_lists_at_most_ten_longest_first_and_the_page_shows_them():
    rows = [row(f"cover{i:02d}-000000{i:02d}-1a", state="running", pr=None) for i in range(12)]
    f = healthy(rows=rows, row_cpu={r["tag"]: cpu((16 + i, 5), (0, 5), procs=3) for i, r in enumerate(rows)})
    a = W.rule_hung_row(f)
    eq(len(a), 10)
    eq((a[0].id, a[0].evidence["hung_total"], a[0].evidence["pr"]), ("HUNG-ROW cover11-00000011-1a", 12, None))
    assert ", slot 1a, is marked running" in a[0].message, a[0].message
    text = W.render_status(f, {}, [])
    line = next(l for l in text.splitlines() if l.startswith("- rows with flat CPU time"))
    assert "cover11-00000011-1a on worker_a for 27 min at 5 s (3 processes); " in line and line.endswith("; and 7 more"), line
    busy = healthy(rows=[row(HUNG, state="running")], row_cpu={HUNG: cpu((30, 0), (0, 1800))})
    assert "- rows with flat CPU time (running, but no CPU used for 15 min or more: hung, or waiting): none" in W.render_status(busy, {}, [])
    assert "hung, or waiting): not measured yet" in W.render_status(healthy(), {}, [])


@case
def e2e_hung_row_reads_the_samples_evlog_stores():
    c = fresh_state()
    f, open_now, _, _ = tick(c, NOW)
    eq((f["row_cpu"], open_now), ({}, {}), "no row_cpu table yet (an older evlog): silent, not an error")
    assert f["errors"] == [] and "not measured yet" in open(W.STATUS_FILE).read()
    c.execute("CREATE TABLE IF NOT EXISTS row_cpu (tag TEXT, t INTEGER, cpu_s REAL, procs INTEGER)")
    c.execute("INSERT INTO rows (tag, host, kind, pr, state, queued_at, started_at, log_mtime, steps) VALUES (?,?,?,?,?,?,?,?,?)",
              (HUNG, "worker_b", "lane", 85499, "running", NOW - 4000, NOW - 3900, NOW - 3900, None))
    c.executemany("INSERT INTO row_cpu (tag, t, cpu_s, procs) VALUES (?,?,?,?)", [[HUNG] + s for s in cpu((40, 0), (17, 2300), (0, 2300))])
    c.commit()
    f, open_now, raised, _ = tick(c, NOW)
    eq([(a.id, a.severity) for a, _ in raised], [(f"HUNG-ROW {HUNG}", "warn")])
    eq(len(f["row_cpu"][HUNG]), 41)
    eq(f["row_tree"], {}, "no rowtree keys yet")
    T.kv_set(c, "rowtree.worker_b", json.dumps({HUNG: {"tree": "sampleci_test=2300.0 bash*2=0.0", "own_s": 2300.0}}))
    T.kv_set(c, "rowtree.worker_a", "not json")
    c.commit()
    assert f"{HUNG} on worker_b for 17 min at 2300 s (7 processes)" in open(W.STATUS_FILE).read()
    c.executemany("INSERT INTO row_cpu (tag, t, cpu_s, procs) VALUES (?,?,?,?)", [[HUNG, NOW + 30 + 60 * i, 2300.0, 7] for i in range(14)])
    c.commit()
    _, open_now, raised, _ = tick(c, NOW + 840)
    eq([(a.id, a.severity, was) for a, was in raised], [(f"HUNG-ROW {HUNG}", "page", "warn")], "31 min flat")
    assert "sampleci_test=2300.0 bash*2=0.0" in raised[0][0].message, raised[0][0].message
    c.execute("UPDATE rows SET state='notrun' WHERE tag=?", (HUNG,))   # a person stopped it
    c.commit()
    _, open_now, _, cleared = tick(c, NOW + 900)
    eq(([x[0] for x in cleared], open_now), ([f"HUNG-ROW {HUNG}"], {}))
    c.close()


# ------------------------------------------------------------ units and installer

UNITS = os.path.join(REPO, "train", "units")
SERVICES = ("train-evlog", "train-watchdog", "train-reaper")


@case
def units_have_the_agreed_settings():
    want = {"train-evlog": "train/bin/evlog.py", "train-watchdog": "train/bin/watchdog.py", "train-reaper": "train/bin/reaper.py"}
    for n in SERVICES:
        lines = open(os.path.join(UNITS, n + ".service")).read().splitlines()
        for must in ("Restart=always", "RestartSec=30", "WantedBy=default.target", "WorkingDirectory=%h/src/build-train",
                     "Environment=PYTHONUNBUFFERED=1", "Environment=HOME=%h"):
            assert must in lines, f"{n}: missing {must}"
        ex = [l for l in lines if l.startswith("ExecStart=")]
        assert len(ex) == 1 and ex[0].endswith(want[n]) and "env -i" not in ex[0], f"{n}: {ex}"
        path = [l for l in lines if l.startswith("Environment=PATH=")][0]
        assert all(p in path.split("=", 2)[2].split(":") for p in ("/usr/local/bin", "/usr/bin", "/bin")), path
    drift = open(os.path.join(UNITS, "train-drift.service")).read().splitlines()
    assert "Type=oneshot" in drift and "ExecStart=/bin/bash %h/src/build-train/train/bin/drift.sh" in drift
    assert not any(l.startswith("Restart=") for l in drift), "Restart= is refused by systemd on a oneshot"
    timer = open(os.path.join(UNITS, "train-drift.timer")).read().splitlines()
    assert "OnCalendar=*:0/10" in timer and "Unit=train-drift.service" in timer and "WantedBy=timers.target" in timer
    # the two rule watches (8 Dec 2026): a wrapper under bash, armed for ever, restarted like the rest
    for n, ex_end, env in (("train-charge-watch", "train/sched/charges/charge-watch-run.sh", "CHARGE_ARM_S=315360000"),
                           ("train-floor-watch", "train/sched/watch-run.sh SCHED-V3-FLOOR floor-watch.py", "WATCH_ARM_S=315360000"),
                           ("train-caphead-watch", "train/sched/watch-run.sh SCHED-V3-CAPHEAD caphead-watch.py", "WATCH_ARM_S=315360000"),
                           ("train-next-watch", "train/sched/watch-run.sh SCHED-V3-NEXT next-watch.py", "WATCH_ARM_S=315360000")):
        lines = open(os.path.join(UNITS, n + ".service")).read().splitlines()
        for must in ("Restart=always", "RestartSec=30", "WantedBy=default.target", "WorkingDirectory=%h/src/build-train",
                     "Environment=PYTHONUNBUFFERED=1", "Environment=HOME=%h", "Environment=" + env):
            assert must in lines, f"{n}: missing {must}"
        ex = [l for l in lines if l.startswith("ExecStart=")]
        assert ex == ["ExecStart=/bin/bash %h/src/build-train/" + ex_end], f"{n}: {ex}"
        assert os.path.exists(os.path.join(REPO, ex_end.split()[0])), f"{n}: its script is not in the repo"
        if len(ex_end.split()) == 3:     # the wrapper's two arguments: the watch script must be beside it
            assert os.path.exists(os.path.join(REPO, "train", "sched", ex_end.split()[2])), f"{n}: its watch script is not in the repo"
    lines = open(os.path.join(UNITS, "train-chargewin-brake.service")).read().splitlines()   # optimiser 20 Dec: the charge-window brake
    for must in ("Restart=always", "RestartSec=30", "WantedBy=default.target", "WorkingDirectory=%h/src/build-train", "Environment=HOME=%h",
                 "ExecStart=/usr/bin/python3 -B %h/src/build-train/train/sched/charges/chargewin-brake.py"):
        assert must in lines, f"train-chargewin-brake: missing {must}"
    assert os.path.exists(os.path.join(REPO, "train", "sched", "charges", "chargewin-brake.py"))
    eq(sorted(os.listdir(UNITS)), ["train-caphead-watch.service", "train-charge-watch.service", "train-chargewin-brake.service", "train-disk-janitor.service", "train-disk-janitor.timer", "train-drift.service", "train-drift.timer", "train-evlog.service",
                                   "train-floor-watch.service", "train-live-page.service", "train-live-serve.service", "train-load-sampler.service", "train-next-watch.service", "train-page-forward.service", "train-page-forward.timer", "train-reaper.service",
                                   "train-sched-guard.service", "train-slot-fill-watch.service", "train-slot-fill-watch.timer", "train-watchdog.service"])


def run_install(args, dst, log, extra=None):
    stub = os.path.join(TMP, "fake-systemctl.sh")
    write(stub, '#!/bin/bash\necho "$*" >> "$FAKE_LOG"\ncase $1 in is-active) echo inactive;; is-enabled) echo disabled;; '
                'show) echo "${FAKE_TRANSIENT:-no}";; esac\n')
    env = dict(os.environ, TRAIN_V3_UNIT_DIR=dst, TRAIN_V3_SYSTEMCTL=f"bash {stub}", FAKE_LOG=log, **(extra or {}))
    return subprocess.run(["bash", os.path.join(REPO, "train", "bin", "install-v3.sh")] + args, env=env, capture_output=True, text=True)


@case
def installer_touches_only_v3_units():
    dst, log = os.path.join(TMP, "unitdir"), os.path.join(TMP, "systemctl.log")
    shutil.rmtree(dst, ignore_errors=True)
    write(os.path.join(dst, "train-signer.service"), "lane 9's unit\n")
    write(log, "")
    r = run_install([], dst, log)
    eq(r.returncode, 0, r.stderr)
    eq(sorted(os.listdir(dst)), ["train-caphead-watch.service", "train-charge-watch.service", "train-drift.service", "train-drift.timer", "train-evlog.service",
                                 "train-floor-watch.service", "train-live-page.service", "train-live-serve.service", "train-load-sampler.service", "train-next-watch.service", "train-reaper.service",
                                 "train-sched-guard.service", "train-signer.service", "train-watchdog.service"])
    eq(open(os.path.join(dst, "train-signer.service")).read(), "lane 9's unit\n", "a unit that is not v3's was changed")
    eq(open(log).read().split("\n")[:-1], ["daemon-reload"], "a plain install starts nothing")
    write(log, "")
    r = run_install(["--enable", "train-signer"], dst, log)
    eq((r.returncode, open(log).read()), (2, ""), "a name that is not v3's is refused before anything runs")
    r = run_install(["--enable", "train-watchdog"], dst, log)
    eq(r.returncode, 0, r.stderr)
    eq([l for l in open(log).read().splitlines() if l.startswith("enable")], ["enable --now train-watchdog.service"])
    write(log, "")
    r = run_install(["--enable", "train-drift"], dst, log)
    eq([l for l in open(log).read().splitlines() if l.startswith("enable")], ["enable --now train-drift.timer"], "drift = its timer")
    write(log, "")
    r = run_install(["--enable", "train-load-sampler"], dst, log)
    eq((r.returncode, [l for l in open(log).read().splitlines() if l.startswith("enable")]), (0, ["enable --now train-load-sampler.service"]), r.stderr)
    write(log, "")
    r = run_install(["--status"], dst, log)
    eq(r.returncode, 0, r.stderr)
    assert all(l.split()[0] in ("is-active", "is-enabled", "show") for l in open(log).read().splitlines()), "--status only reads"
    assert "train-watchdog.service" in r.stdout and "installed, same as the repo" in r.stdout, r.stdout
    eq(run_install(["--bogus"], dst, log).returncode, 2)
    # a copy started by hand with systemd-run under the same name outranks the installed file: refuse, change nothing
    shutil.rmtree(dst)
    write(log, "")
    r = run_install(["--enable", "train-evlog"], dst, log, {"FAKE_TRANSIENT": "yes"})
    eq((r.returncode, os.path.exists(dst)), (3, False), r.stderr)
    assert not any(l.startswith(("enable", "daemon-reload")) for l in open(log).read().splitlines()), open(log).read()
    assert "systemctl --user stop train-evlog.service" in r.stderr, r.stderr


@case
def drift_wrapper_records_the_run_and_never_fails():
    # a copy of the repo layout with a stub snapshot.py: the real one writes to the real repo
    fake = os.path.join(TMP, "fakerepo")
    shutil.rmtree(fake, ignore_errors=True)
    os.makedirs(os.path.join(fake, "train", "bin"))
    shutil.copytree(os.path.join(REPO, "train", "lib"), os.path.join(fake, "train", "lib"), ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copy(os.path.join(REPO, "train", "bin", "drift.sh"), os.path.join(fake, "train", "bin", "drift.sh"))
    c = fresh_state()
    c.close()
    for rc, want in ((0, True), (3, False)):
        write(os.path.join(fake, "train", "bin", "snapshot.py"), f"import sys\nprint('SNAPSHOT stub', sys.argv[1:])\nsys.exit({rc})\n")
        # GIT_DIR points nowhere so the wrapper's catch-up push can never find a real repository around the temp folder
        r = subprocess.run(["bash", os.path.join(fake, "train", "bin", "drift.sh")], capture_output=True, text=True, cwd="/",
                           env=dict(os.environ, GIT_DIR=os.path.join(TMP, "no-such-git-dir")))
        eq(r.returncode, 0, f"drift.sh must exit 0 (snapshot rc {rc}): {r.stdout} {r.stderr}")
        assert "['--commit', '--push']" in r.stdout, r.stdout
        c = T.db(readonly=True)
        t = T.kv_get(c, "drift.last_commit_t")
        c.close()
        eq(t is not None, want, f"drift.last_commit_t after snapshot rc {rc}")
        if want:
            assert abs(int(t) - T.now()) < 60
            c = T.db()
            c.execute("DELETE FROM kv WHERE key='drift.last_commit_t'")
            c.commit()
            c.close()


@case
def status_names_launches_waiting_at_the_picker():
    # panel K1, 6 Dec: the page said "rows waiting: 0" while about 139 launches waited at the picker (no row on a host yet)
    f = healthy()
    f["launchers_waiting"] = 139
    f["admission"] = {"t": NOW - 40, "ordered_picker": {"waiters": 134, "by_class": {"2": 30, "5": 98, "3": 6}, "longest_s": 19920, "tl_waiting": 16}}
    line = W.admission_line(f, NOW)
    for want in ("139 launcher unit(s)", "waiter list has 134", "class 2: 30, class 3: 6, class 5: 98", "full test-suite rows among them 16", "sampled 40 s ago"):
        assert want in line, (want, line)
    page = W.render_status(f, {}, [])
    assert line in page, "the status page carries the picker line"
    assert "already placed on a host" in page and "rows (one row = one test run in a build slot) waiting" not in page
    f["admission"]["ordered_picker"]["real"] = {"resets_this_round": 2, "by_class": {
        "1": {"n": 4, "listed_median_s": 420, "real_median_s": 1920, "lost_place": 3}, "5": {"n": 86, "listed_median_s": 3100, "real_median_s": 6861, "lost_place": 31}}}
    line = W.admission_line(f, NOW)
    assert "class 1: listed 7 min, real 32 min" in line and "34 waiter(s) have LOST THEIR PLACE" in line, line
    f["launchers_waiting"], f["admission"] = None, None
    assert "not known (no admission sample yet)" in W.admission_line(f, NOW)
    f["launchers_waiting"] = 0
    assert "0 launcher unit(s)" in W.admission_line(f, NOW)


@case
def launcher_count_reaches_the_stall_rule_from_the_real_store():
    # 6 Dec: read_store loaded four kv keys only, so f["launchers_waiting"] was always None and SCHED-V3-STALL could never fire
    c = T.db()
    T.kv_set(c, "admission.launchers_waiting", 148)
    T.kv_set(c, "admission.last_t", T.now() - 30)
    c.commit()
    kv = W.read_store(c, T.now())["kv"]
    eq(W.launchers_waiting(kv, T.now()), 148, "fresh count from the store")
    T.kv_set(c, "admission.last_t", T.now() - 900)
    c.commit()
    eq(W.launchers_waiting(W.read_store(c, T.now())["kv"], T.now()), None, "a 15-minute-old count is not used")
    T.kv_set(c, "admission.launchers_waiting", "")
    T.kv_set(c, "admission.last_t", T.now())
    c.commit()
    eq(W.launchers_waiting(W.read_store(c, T.now())["kv"], T.now()), None, "an empty count (systemctl failed) is not known")
    # 9 Dec: the stall rule reads the picker's own waiter count; it too must reach the rule from the real store
    eq(W.picker_waiting(W.read_store(c, T.now())["kv"], T.now()), None, "no picker count recorded yet: not known")
    T.kv_set(c, "admission.picker_waiting", 37)
    c.commit()
    eq(W.picker_waiting(W.read_store(c, T.now())["kv"], T.now()), 37, "fresh picker count from the store")
    T.kv_set(c, "admission.picker_waiting", "")
    c.commit()
    eq(W.picker_waiting(W.read_store(c, T.now())["kv"], T.now()), None, "an empty picker count (no fresh waiter list) is not known")
    T.kv_set(c, "admission.picker_waiting", 37)
    T.kv_set(c, "admission.last_t", T.now() - 900)
    c.commit()
    eq(W.picker_waiting(W.read_store(c, T.now())["kv"], T.now()), None, "a 15-minute-old picker count is not used")
    c.execute("DELETE FROM kv WHERE key LIKE 'admission.%'")
    c.commit()
    c.close()


@case
def status_says_which_engine_decides_and_the_pacing_in_force():
    d = tempfile.mkdtemp(dir=TMP)
    open(os.path.join(d, "LOAD-HOLD"), "w").write("# c\n90\n")
    eq(W.pacing_facts(d, NOW), "load hold 90; charge by row kind off (flat 10); start gap 120 s (default; no gap file)", "defaults")
    open(os.path.join(d, "PICK-CHARGE-BY-KIND"), "w").write("revert-over 96\n5 x\n")
    open(os.path.join(d, "PICK-GAP.reverted-20261206T095801Z"), "w").write("gap 45\n")
    os.utime(os.path.join(d, "PICK-GAP.reverted-20261206T095801Z"), (NOW - 3 * 86400, NOW - 3 * 86400))   # an old file, set aside just now
    open(os.path.join(d, "SCHED-V3-PLACE"), "w").write("mode on  # x\ntarget 80\n")
    line = W.pacing_facts(d, time.time())
    for want in ("charge by row kind ON", "start gap 120 s (default; no gap file)", "load-aware host choice file present, mode on",
                 "Set aside in the last 24 h: PICK-GAP.reverted-20261206T095801Z"):
        assert want in line, (want, line)
    assert "class floor" not in line, line
    open(os.path.join(d, "SCHED-V3-FLOOR"), "w").write("mode observe\n# mode on in a comment is not the mode\n")
    assert "class floor file present, mode observe (it only records)" in W.pacing_facts(d, time.time())
    open(os.path.join(d, "SCHED-V3-FLOOR"), "w").write("mode on\n# c\n")
    line = W.pacing_facts(d, time.time())
    assert "class floor ON (one start in three" in line and "load-aware host choice file present, mode on" in line, line
    f = healthy(pacing=line)
    page = W.render_status(f, {}, [])
    assert "Row starts are decided by the old picker (rr/slotpick.sh)" in page and ("Pacing in force: " + line) in page



@case
def the_xo_model_check_is_late_after_20_minutes_and_a_page_after_45():
    """The observer's 15-minute check of the XO's model: late after 20 minutes (the page), stopped after 45 (the operator)."""
    def r(age):
        return [(a.id, a.severity) for a in W.rule_model_check(healthy(modelcheck_age=age))]
    eq(r(0), [])
    eq(r(1200), [], "20 minutes to the second is still in time")
    eq(r(1201), [("MODEL-CHECK-LATE", "warn")])
    eq(r(2700), [("MODEL-CHECK-LATE", "warn")], "45 minutes to the second: not to the operator yet")
    eq(r(2701), [("MODEL-CHECK-STOPPED", "page")])
    eq(r(None), [("MODEL-CHECK-STOPPED", "page")], "no log: nobody checks")
    eq(W.rule_model_check(healthy()), [], "fact not gathered: no alarm on a guess")
    page = W.rule_model_check(healthy(modelcheck_age=3000))[0].message
    eq("50" in page and "observer's session" in page, True, page)
    eq([p for fn, p, st in W.RULES if fn is W.rule_model_check], ["MODEL-CHECK-"], "the rule is in the list, or it never runs")
    # the age is read from the file itself
    log = W.MODELCHECK_LOG
    eq(log, os.path.join(TMP, "modelcheck.log"))
    now = int(time.time())
    try:
        os.utime(log, (now - 1500, now - 1500))
        eq(W.modelcheck_age(now), 1500)
        os.rename(log, log + ".away")
        eq(W.modelcheck_age(now), None)
    finally:
        if os.path.exists(log + ".away"):
            os.rename(log + ".away", log)
        os.utime(log)
    # a whole pass: raised once, said no second time in the same gap, cleared by the next line of the check
    c = fresh_state()
    try:
        os.utime(log, (NOW - 3000, NOW - 3000))
        said = [[x.id for x, _ in tick(c, NOW + i)[2] if x.id.startswith("MODEL-CHECK")] for i in (0, 60)]
        eq(said, [["MODEL-CHECK-STOPPED"], []])
        os.utime(log, (NOW + 100, NOW + 100))
        eq([x for x in tick(c, NOW + 120)[1] if x.startswith("MODEL-CHECK")], [])
    finally:
        os.utime(log)
        c.close()


@case
def a_rule_file_acting_with_its_watch_dead_is_a_page():
    d = tempfile.mkdtemp(dir=TMP)
    beat = os.path.join(d, "beat")
    watches = tuple((n, a, s_, (beat if b_ else None), st) for n, a, s_, b_, st in W.RULE_WATCHES)
    py = lambda script: ["/usr/bin/python3", "-B", "/x/train/sched/" + script, "11"]
    facts = lambda cmds: W.rule_watch_facts(d, NOW, cmdlines=cmds, watches=watches, sched="/x/train/sched")
    eq(facts([]), [], "no rule file: nothing to watch")
    open(os.path.join(d, "SCHED-V3-FLOOR"), "w").write("mode observe\n# mode on in a comment\n")
    open(os.path.join(d, "SCHED-V3-NEXT"), "w").write("mode observe\nrows 4\n")
    eq(facts([]), [], "files in observe act on nothing: no watch is owed")
    open(os.path.join(d, "SCHED-V3-FLOOR"), "w").write("mode on\n")
    f1 = facts([py("floor-watch.py")])
    eq([(w["file"], w["running"], w["dead"]) for w in f1], [("SCHED-V3-FLOOR", True, False)], "floor on, its watch running")
    eq([(w["file"], w["dead"]) for w in facts([py("next-watch.py"), ["bash", "-c", "x floor-watch.py"], ["/usr/bin/vim", "/x/floor-watch.py"]])],
       [("SCHED-V3-FLOOR", True)], "a shell or an editor that merely names the script is not the watch")
    open(os.path.join(d, "PICK-CHARGE-BY-KIND"), "w").write("4 x\n")
    open(beat, "w").write("%d watching\n" % (NOW - 5))
    both = [py("floor-watch.py"), ["python3", "-B", "/x/train/sched/charges/charge-tripwire-v4.py", "11"]]
    eq([(w["file"], w["dead"]) for w in facts([["python3", "-B", "/other/checkout/train/sched/floor-watch.py", "--every", "2"],
                                                ["python3", "-B", "floor-watch.py"], both[1]])],
       [("PICK-CHARGE-BY-KIND", False), ("SCHED-V3-FLOOR", True)], "a copy of the script run from another checkout (a test) is not the installed watch")
    eq([(w["file"], w["dead"]) for w in facts(both)], [("PICK-CHARGE-BY-KIND", False), ("SCHED-V3-FLOOR", False)], "both alive")
    open(beat, "w").write("%d watching\n" % (NOW - 120))
    eq(facts(both)[0]["dead"], False, "a heartbeat exactly at the limit is alive")
    open(beat, "w").write("%d watching\n" % (NOW - 121))
    eq((facts(both)[0]["dead"], facts(both)[0]["beat_age"]), (True, 121), "a process that has stopped writing its heartbeat is dead")
    os.remove(beat)
    eq((facts(both)[0]["dead"], facts(both)[0]["beat_age"]), (True, None), "no heartbeat file: dead")
    open(beat, "w").write("%d watching\n" % (NOW - 5))
    eq(facts([py("floor-watch.py")])[0]["dead"], True, "a fresh heartbeat with no process is dead too (the file outlives its writer)")
    open(os.path.join(d, "SCHED-V3-CAPHEAD"), "w").write("mode on\n")
    eq([(w["file"], w["dead"]) for w in facts(both) if w["file"] == "SCHED-V3-CAPHEAD"], [("SCHED-V3-CAPHEAD", True)], "the confined head on with no watch")
    eq([w["dead"] for w in facts(both + [py("caphead-watch.py")]) if w["file"] == "SCHED-V3-CAPHEAD"], [False])
    os.remove(os.path.join(d, "SCHED-V3-CAPHEAD"))
    eq(ids(W.rule_rule_watch_dead(healthy(rule_watches=facts(both)))), [])
    eq(ids(W.rule_rule_watch_dead(healthy())), [], "facts not gathered: no alarm on a guess")
    a = W.rule_rule_watch_dead(healthy(rule_watches=facts([])))
    eq([(x.id, x.severity) for x in a], [("RULE-WATCH-DEAD PICK-CHARGE-BY-KIND", "page"), ("RULE-WATCH-DEAD SCHED-V3-FLOOR", "page")])
    assert "no process is running it" in a[0].message and "PICK-CHARGE-BY-KIND.withdrawn-" in a[0].message and "charge-watch-run.sh" in a[0].message, a[0].message
    assert "floor.sh observe" in a[1].message and "the XO does when that session is down" in a[1].message, a[1].message
    page = W.render_status(healthy(rule_watches=facts([])), {x.id: {"severity": x.severity, "message": x.message, "since": NOW} for x in a}, [])
    assert "RULE-WATCH-DEAD SCHED-V3-FLOOR" in page, page[:600]


@case
def changes_over_the_launch_budget_are_listed_as_information():
    f = healthy(over_budget=[])
    eq(ids(W.evaluate(f)[0]), [], "no change over the budget: nothing")
    f = healthy(over_budget=[{"pr": 85836, "launches": 67, "heads": 3, "author": "x"}, {"pr": 15810, "launches": 62, "heads": 5, "author": "y"}])
    al = W.evaluate(f)[0]
    eq([(a.id, a.severity) for a in al], [("CHANGE-OVER-BUDGET", "info")], "one information alert")
    assert "#85836 67 launches over 3 commit(s)" in al[0].message and "more than 40 row launches" in al[0].message


@case
def attempt_numbers_and_launch_counts_come_from_the_real_store():
    c = T.db()
    c.execute("DELETE FROM rows")
    c.execute("DELETE FROM changes")
    mk = lambda tag, stem, sha8, pr, t: c.execute("INSERT INTO rows (tag, host, slot, sha8, stem, kind, pr, launched_at, state) VALUES (?,?,?,?,?,?,?,?,?)",
                                                 (tag, "worker_a", "b", sha8, stem, "lane", pr, t, "ended"))
    mk("l5t1-aaaaaaaa-b", "l5t1", "aaaaaaaa", 1, 100)
    mk("l5t1-aaaaaaaa-c", "l5t1", "aaaaaaaa", 1, 200)          # the same check at the same commit: attempt 2
    mk("l5t1-bbbbbbbb-b", "l5t1", "bbbbbbbb", 1, 300)          # a new commit: attempt 1 again
    mk("l5g1-aaaaaaaa-b", "l5g1", "aaaaaaaa", 1, 150)
    c.commit()
    got = {r["tag"]: r["attempt"] for r in c.execute("SELECT tag, attempt FROM row_attempts")}
    eq(got, {"l5t1-aaaaaaaa-b": 1, "l5t1-aaaaaaaa-c": 2, "l5t1-bbbbbbbb-b": 1, "l5g1-aaaaaaaa-b": 1}, "attempt numbers")
    r = c.execute("SELECT launches, heads FROM change_launches WHERE pr=1").fetchone()
    eq((r["launches"], r["heads"]), (4, 2), "launches and commits of change 1")
    # a slot-mover move: the queued row ends NOT-RUN and its twin runs; the move costs no launch (optimiser 12 Dec, L6 #85871)
    c.execute("INSERT INTO rows (tag, host, slot, sha8, stem, kind, pr, launched_at, state, notrun) VALUES (?,?,?,?,?,?,?,?,?,?)",
              ("l5t1-bbbbbbbb-c", "worker_a", "c", "bbbbbbbb", "l5t1", "lane", 1, 310, "notrun", "cancelled-while-queued reason=moved-by-slot-mover-to-d"))
    c.execute("INSERT INTO rows (tag, host, slot, sha8, stem, kind, pr, launched_at, state) VALUES (?,?,?,?,?,?,?,?,?)",
              ("l5t1-bbbbbbbb-d", "worker_a", "d", "bbbbbbbb", "l5t1", "lane", 1, 311, "queued"))
    c.commit()
    r = c.execute("SELECT launches, not_run, rows FROM change_launches WHERE pr=1").fetchone()
    eq((r["launches"], r["not_run"], r["rows"]), (5, 1, 6), "a moved row: its NOT-RUN original costs no launch, its queued twin counts once")
    c.execute("DELETE FROM rows")
    c.commit()
    c.close()


@case
def a_per_change_hold_file_that_holds_nothing_is_said_so():
    # the first paper: HOLD-<PR>.txt files look like holds and no merge script refuses for them (re-checked 6 Dec); 18 Dec 2026
    # (the observer, #87403): auto-arm does skip such a change's arm, so the page says what the file stops and what it doesn't
    f = healthy(pr_holds=[84357, 14893, 85085], open_prs={84357, 85085},
                held_changes=[{"pr": 84357, "author": "a", "base": "main", "labels": ["train-hold"], "since": NOW - 9000, "exact": False}])
    eq(W.pr_hold_facts(f), ([84357], [85085], [14893]), "held by its label / open and not held / not open")
    al = [a for a in W.evaluate(f)[0] if a.id == "HOLD-FILE-HOLDS-NOTHING"]
    eq([(a.severity, a.evidence) for a in al], [("warn", {"prs": [85085]})], "one warning, naming the open change with no label")
    page = W.render_status(f, {}, [])
    assert "STOPS the change's arm" in page and "does NOT stop signing or merging" in page, page[-900:]
    assert "OPEN WITH NO HOLD LABEL, so NOT held from signing or merging (its arm IS held): #85085" in page, page[-900:]
    assert "auto-arm skips it" in al[0].message and "would merge if signed" in al[0].message, al[0].message
    f = healthy(pr_holds=[14893], open_prs=set())
    eq([a.id for a in W.evaluate(f)[0] if a.id.startswith("HOLD-FILE-HOLDS")], [], "a left-over file for a merged change: no alert")
    f = healthy(pr_holds=[85085])            # the store's open list not read: say nothing rather than guess
    eq([a.id for a in W.evaluate(f)[0] if a.id.startswith("HOLD-FILE-HOLDS")], [], "open list unknown: no alert")


@case
def status_carries_the_one_host_test():
    g = {"t": NOW - 120, "hours": 24, "met": False, "verdict": "GATE NOT MET", "passes": 2,
         "fails": ["combined load5 of both hosts, mean: 108.7   want <= 72 (75% of one host's cores)", "rows running on both hosts, mean: 23.9   want <= 18"]}
    line = W.one_host_line(g, NOW)
    assert "NOT MET (2 of 4 lines fail; measured 2 min ago)" in line and "mean: 108.7" in line and "Both build hosts are needed" in line, line
    assert line in W.render_status(healthy(one_host=g), {}, [])
    assert "MET (6 of 6 lines pass" in W.one_host_line({"t": NOW, "hours": 24, "met": True, "passes": 6, "fails": []}, NOW)
    assert "not measured yet" in W.one_host_line(None, NOW)
    assert "one-host test" not in W.render_status(healthy(), {}, [])          # facts built without it: no line, no guess
    c = T.db()
    T.kv_set(c, "watchdog.one_host_test", json.dumps(dict(g, t=T.now() - 30)))
    c.commit()
    eq(W.one_host_test(c, T.now())["verdict"], "GATE NOT MET", "a fresh stored result is reused, the gate is not run again")
    c.execute("DELETE FROM kv WHERE key='watchdog.one_host_test'")
    c.commit()
    c.close()


@case
def the_two_daily_full_runs_on_github_are_on_the_page_and_alert():
    # the operator, 6 Dec: the train was not aware of the scheduled full runs; they are the whole suite's only regular run
    run = lambda age, concl="success", status="completed", sha="aaaaaaaa": {"created": NOW - age, "status": status, "conclusion": concl, "sha": sha, "id": 1}
    green = {"t": NOW - 60, "branches": {"main": [run(3600)], "integration/ExampleOrg-agents": [run(3700)]}}
    f = healthy(full_runs=green, merges_since={"main": 7, "integration/ExampleOrg-agents": 3})
    eq([a.id for a in W.evaluate(f)[0]], [], "both branches green and recent: no alert")
    page = W.render_status(f, {}, [])
    assert "## Full test runs on GitHub" in page and "- main: last finished run GREEN at commit aaaaaaaa" in page and "7 change(s) merged into this branch since that run started" in page, page[-1200:]
    red = {"t": NOW, "branches": {"main": [run(1800, status="in_progress", concl=""), run(40000, concl="failure", sha="bbbbbbbb")], "integration/ExampleOrg-agents": [run(3700)]}}
    al = W.evaluate(healthy(full_runs=red))[0]
    eq([(a.id, a.severity) for a in al], [("FULL-RUN-RED main", "page")], "the latest FINISHED run red is a page, though a new one is running")
    assert "bbbbbbbb" in al[0].message
    assert "RED (failure) at commit bbbbbbbb" in W.render_status(healthy(full_runs=red), {}, []) and "one is in_progress now" in W.render_status(healthy(full_runs=red), {}, [])
    late = {"t": NOW, "branches": {"main": [run(15 * 3600)], "integration/ExampleOrg-agents": []}}
    eq(sorted((a.id, a.severity) for a in W.evaluate(healthy(full_runs=late))[0]),
       [("FULL-RUN-MISSING integration/ExampleOrg-agents", "warn"), ("FULL-RUN-MISSING main", "warn")], "no run for 15 h, or none on record: a warning each")
    eq(W.evaluate(healthy(full_runs=None))[0], [], "GitHub not read: no alert, and the page says so")
    assert "not read yet" in W.render_status(healthy(full_runs=None), {}, [])


@case
def full_runs_on_main_read_dispatch_runs_too():
    # 11 Dec 2026: main's dispatch run 48701447891 (050a399d, after the fix-forward) was never read, because only main's
    # "schedule" runs were; the page kept the older red 73859083 run. Both events are read and merged, newest first.
    calls = []
    def fake_run(argv, timeout=None):
        if argv[:2] == ["gh", "api"]:   # 15 Dec: the CI workflow's state, and each branch's existence
            return 0, ("active\n" if "/actions/workflows" in argv[2] else "x\n"), ""
        b, e = argv[argv.index("--branch") + 1], argv[argv.index("--event") + 1]
        calls.append((b, e))
        rows = {("main", "schedule"): [{"status": "completed", "conclusion": "failure", "createdAt": "2026-12-11T00:24:20Z", "headSha": "73859083" + "0" * 32, "databaseId": 2}],
                ("main", "workflow_dispatch"): [{"status": "completed", "conclusion": "success", "createdAt": "2026-12-11T02:51:56Z", "headSha": "050a399d" + "0" * 32, "databaseId": 3}],
                ("integration/ExampleOrg-agents", "workflow_dispatch"): []}
        return 0, json.dumps(rows[(b, e)]), ""
    old_run, old_get, old_set = T.run, T.kv_get, T.kv_set
    try:
        T.run, T.kv_get, T.kv_set = fake_run, (lambda c, k, d=None: d), (lambda c, k, v: None)
        class C:
            def commit(self): pass
        fr = W.full_runs(C(), calendar.timegm((2026, 12, 11, 4, 40, 0)))
    finally:
        T.run, T.kv_get, T.kv_set = old_run, old_get, old_set
    eq(sorted(calls), [("integration/ExampleOrg-agents", "workflow_dispatch"), ("main", "schedule"), ("main", "workflow_dispatch")], "one call per branch and event")
    eq([r["sha"] for r in fr["branches"]["main"]], ["050a399d", "73859083"], "main's runs merged, newest first")
    f = healthy(full_runs=fr, merges_since={"main": 0, "integration/ExampleOrg-agents": 0})
    assert not [a for a in W.evaluate(f)[0] if a.id == "FULL-RUN-RED main"], "a newer green dispatch run clears main's page"
    # and a failed call still keeps the last good reading (no half-read branch)
    T.run = lambda argv, timeout=None: (1, "", "boom")
    try:
        T.kv_get = lambda c, k, d=None: json.dumps({"t": 1, "branches": {"main": []}})
        eq(W.full_runs(C(), calendar.timegm((2026, 12, 11, 4, 40, 0))), {"t": 1, "branches": {"main": []}}, "gh failed: the last reading")
    finally:
        T.run, T.kv_get = old_run, old_get


@case
def full_run_red_clears_when_no_full_run_is_expected():
    # 15 Dec 2026 (observer): the CI workflow was disabled on GitHub; `gh run list --workflow CI` failed, full_runs() returned
    # the reading of 12 Dec for 3 days and FULL-RUN-RED main and int never cleared. Runs are listed with --all; a workflow
    # that is not active, or a deleted branch, means no full run is expected and a red one does not page.
    red = [{"status": "completed", "conclusion": "failure", "createdAt": "2026-12-12T00:24:12Z", "headSha": "30c7c015" + "0" * 32, "databaseId": 9}]
    def fake(state, deleted=()):
        def run(argv, timeout=None):
            if argv[:2] == ["gh", "api"] and "/actions/workflows" in argv[2]:
                return 0, state + "\n", ""
            if argv[:2] == ["gh", "api"]:
                return (1, "", "gh: Branch not found (HTTP 404)") if any(argv[2].endswith(d.replace("/", "%2F")) for d in deleted) else (0, "x\n", "")
            if "--all" not in argv:
                return 1, "", "could not find any workflows named CI"
            return 0, json.dumps(red), ""
        return run
    class C:
        def commit(self): pass
    old_run, old_get, old_set = T.run, T.kv_get, T.kv_set
    reds, missing = {}, {}
    try:
        T.kv_get, T.kv_set = (lambda c, k, d=None: d), (lambda c, k, v: None)
        for name, state, deleted in (("disabled", "disabled_manually", ()), ("active", "active", ()), ("int deleted", "active", ("integration/ExampleOrg-agents",)), ("absent", "", ())):
            T.run = fake(state, deleted)
            fr = W.full_runs(C(), calendar.timegm((2026, 12, 15, 5, 0, 0)))
            got = W.evaluate(healthy(full_runs=fr, merges_since={}, now=calendar.timegm((2026, 12, 15, 5, 0, 0))))[0]   # the runs' own day
            reds[name] = ids(a for a in got if a.id.startswith("FULL-RUN-RED"))
            missing[name] = ids(a for a in got if a.id.startswith("FULL-RUN-MISSING"))
    finally:
        T.run, T.kv_get, T.kv_set = old_run, old_get, old_set
    eq(reds["active"], ["FULL-RUN-RED integration/ExampleOrg-agents", "FULL-RUN-RED main"], "active workflow, red latest run: still pages")
    eq(reds["disabled"], [], "workflow disabled on GitHub: no full run is expected, no page")
    eq(reds["int deleted"], ["FULL-RUN-RED main"], "a deleted branch: its page goes, main's stays")
    eq(reds["absent"], [], "no CI workflow at all: no page (and no prev reading to fall back on)")
    # FULL-RUN-MISSING has the same cause and the same guard (observer, 15 Dec): the runs of 12 Dec are 3 days old
    eq(missing["active"], ["FULL-RUN-MISSING integration/ExampleOrg-agents", "FULL-RUN-MISSING main"], "active workflow, no run for 3 days: still warns")
    eq(missing["disabled"], [], "workflow disabled: no run is expected, no warning")
    eq(missing["int deleted"], ["FULL-RUN-MISSING main"], "a deleted branch: its warning goes, main's stays")
    eq(missing["absent"], [], "no CI workflow at all: no warning")


@case
def host_unreachable_only_for_expected_hosts():
    # 15 Dec 2026 (observer): worker_a was stopped for good on 12 Dec; its last hosts row (reachable 0) paged for 3 days.
    flag = os.path.join(T.STAGE89, "HOST-STOPPED-worker_a")
    hosts = [host("worker_a", reachable=0, updated_at=NOW - 3 * 86400), host("worker_b", reachable=0), host("worker_x", reachable=0)]
    eq(ids(W.rule_host_unreachable(healthy(hosts=hosts))), ["HOST-UNREACHABLE worker_b"], "worker_a is in RETIRED_HOSTS: silent with no flag")
    saved, W.RETIRED_HOSTS = W.RETIRED_HOSTS, set()   # the flag path on its own, with the code list empty
    try:
        eq(ids(W.rule_host_unreachable(healthy(hosts=hosts))), ["HOST-UNREACHABLE worker_a", "HOST-UNREACHABLE worker_b"],
           "no flag: both configured hosts page; an unconfigured host never does")
        write(flag, "worker_a ec2-STOPPED PERMANENTLY\n")
        try:
            eq(ids(W.rule_host_unreachable(healthy(hosts=hosts))), ["HOST-UNREACHABLE worker_b"], "stopped host silent; the other still pages")
        finally:
            os.remove(flag)
    finally:
        W.RETIRED_HOSTS = saved


@case
def disk_only_for_expected_hosts():
    # 15 Dec 2026 (observer): DISK worker_a stood from 11 Dec on the stopped host's last hosts row
    flag = os.path.join(T.STAGE89, "HOST-STOPPED-worker_a")
    low = W.DISK_GUARD_GB + W.DISK_WARN_ABOVE_GB - 10
    hosts = [host("worker_a", disk_free_gb=low), host("worker_b", disk_free_gb=low), host("worker_x", disk_free_gb=low)]
    sev = lambda: {a.id: a.severity for a in W.rule_disk(healthy(hosts=hosts))}
    eq(sev(), {"DISK worker_a": "warn", "DISK worker_b": "warn"}, "no flag: both configured hosts warn; an unconfigured one never does")
    write(flag, "worker_a ec2-STOPPED PERMANENTLY\n")
    try:
        eq(sev(), {"DISK worker_b": "warn"}, "stopped host silent; the other still warns")
    finally:
        os.remove(flag)


@case
def loop_down_quiet_for_a_flagged_loop():
    # 15 Dec 2026 (observer): slot-mover stopped on purpose on 14 Dec; LOOP-DOWN stood because only a code edit could say so.
    flag = os.path.join(T.STATE, "LOOP-RETIRED-slot-mover")
    f = healthy(without=("slot-mover", "autocover"))
    f["held"] = {"loop-absent:slot-mover": 100000, "loop-absent:autocover": 60}
    eq(ids(W.rule_loop_down(f)), ["LOOP-DOWN autocover", "LOOP-DOWN slot-mover"], "no flag: both page")
    write(flag, "stopped until the no-register fix (observer 14 Dec 01:43Z)\n")
    try:
        eq(ids(W.rule_loop_down(f)), ["LOOP-DOWN autocover"], "flagged loop silent; a live loop that is down still pages")
        f2 = healthy(without=("autocover",), units={"train-slot-mover": {"active": "inactive"}})
        eq(ids(W.rule_loop_down(dict(f2, held={"loop-absent:autocover": 60}))), ["LOOP-DOWN autocover"], "flag does not hide others")
    finally:
        os.remove(flag)

# `v3ctl.py gate 24` as it printed on the fleet box at 06:47Z on 8 Dec 2026 (the INFO and OLD lines shortened)
GATE_OUT = """one-host drain gate over the last 24.0 h: 1436 minutes sampled, 1934 rows started
  FAIL  demand, rows arriving an hour: 77.1   want <= 40.5 (one host's hourly starts at the level in force); median of 46 host-hours with work on offer all hour; arrivals = 1936 started -85 waiting
  FAIL  rows running on both hosts, mean: 22.6   want <= 18
  PASS  row wait on a host before start, p90 s: 0.0   want < 600
  PASS  full test-suite rows waiting on a host now: 0   want = 0
  FAIL  launchers waiting before dispatch, mean: 46.5   want <= 10
  INFO  the one-host rate is measured at the level in force; one host alone would not be starved by the other
  OLD   combined load5 of both hosts, mean: 97.8   was: want <= 72 (75% of one host's cores); would fail
  INFO  rows queued on hosts, mean 0.2
GATE NOT MET: do not drain a host on these numbers
"""


@case
def the_one_host_line_on_the_page_keeps_each_failing_figure_whole():
    # 8 Dec: the page read "... want <= 40.5 (one host's hourly starts at the level in force); median of; rows running ...":
    # the first 110 characters of v3ctl's line, cut inside its next clause. The wording had been changed twice to "fit"
    # and nobody read it through the cut. So this reads the line the way the page writes it: the gate's own output,
    # through the watchdog's own parsing and cut, to the page's own line (the observer's term).
    g = W.gate_result(GATE_OUT, NOW - 30, 24)
    eq((g["met"], g["passes"], len(g["fails"])), (False, 2, 3))
    eq(W.one_host_line(g, NOW),
       "- one-host test, last 24 h: NOT MET (3 of 5 lines fail; measured 30 s ago): demand, rows arriving an hour: 77.1   want <= 40.5 "
       "(one host's hourly starts at the level in force); rows running on both hosts, mean: 22.6   want <= 18; launchers waiting before "
       "dispatch, mean: 46.5   want <= 10. Both build hosts are needed.")
    # the same through a whole page
    page = W.render_status(healthy(one_host=g), {}, [])
    assert "at the level in force); rows running on both hosts" in page and "median of" not in page, [l for l in page.splitlines() if "one-host" in l]
    # a failing line with no ";" inside the limit keeps the plain cut; one with none at all is kept whole
    eq(W.gate_fail_text("  FAIL  " + "x" * 150 + "; tail"), "x" * 110)
    eq(W.gate_fail_text("FAIL rows running on both hosts, mean: 22.6   want <= 18"), "rows running on both hosts, mean: 22.6   want <= 18")
    eq(W.gate_result("nothing here\n", NOW, 24), None)
    eq(W.gate_result("GATE NOT MET: no data yet\n", NOW, 24), None)
    # and v3ctl's own format string still puts its first ";" inside the limit for any plausible figures
    import v3ctl as V
    src = open(V.__file__).read()
    fmt = [l for l in src.splitlines() if "one host's hourly starts at the level in force" in l]
    eq(len(fmt), 1, "the demand line's format string")
    assert fmt[0].index(";") < fmt[0].index("median of"), fmt[0]


@case
def a_file_the_recorder_leaves_out_for_a_secret_match_is_said():
    # 9 Dec 2026: two live scripts had been left out of the record on every pass for days, said only in live/SKIPPED.txt.
    SK = ("# files the snapshot saw and did not copy (path, reason); regenerated each pass\n"
          "/tmp/lane_six/l7s3-deliver.sh\tSECRET-PATTERN: not copied\n"
          "/var/tmp/lane-nine/ca2/test-train-verdict.sh\tSECRET-PATTERN: not copied\n"
          "live/lane_six/postcut-rows-1477.sh\tSECRET-SCAN: flagged by the staged-secret scan; not recorded this pass\n"
          "/var/tmp/x/gone\tsource folder absent\n"
          "/var/tmp/y.sh\tunreadable: [Errno 13]\n"
          "a line with no tab SECRET\n")
    eq(W.parse_skipped(SK), [("/tmp/lane_six/l7s3-deliver.sh", "SECRET-PATTERN: not copied"), ("/var/tmp/lane-nine/ca2/test-train-verdict.sh", "SECRET-PATTERN: not copied"),
                             ("live/lane_six/postcut-rows-1477.sh", "SECRET-SCAN: flagged by the staged-secret scan; not recorded this pass")],
       "only the secret matches; absent and unreadable are other things")
    KN = ("# comment\n/tmp/lane_six/l7s3-deliver.sh\ta placeholder, not a key\tthe build-train session, 9 Dec\n"
          "/tmp/no-reason.sh\t\tsomeone\n/tmp/no-judge.sh\ta reason\n/tmp/two-fields.sh\ta reason\t\n")
    eq(W.parse_skip_known(KN), {"/tmp/lane_six/l7s3-deliver.sh": ("a placeholder, not a key", "the build-train session, 9 Dec")},
       "an entry needs a path, a reason AND who judged it")
    d = tempfile.mkdtemp()
    eq(W.recorder_skipped(d), None, "no SKIPPED.txt: not known, the rule says nothing")
    os.makedirs(os.path.join(d, "live")); os.makedirs(os.path.join(d, "train"))
    write(os.path.join(d, "live", "SKIPPED.txt"), SK)
    r = W.recorder_skipped(d)
    eq([(x["path"], bool(x["known"])) for x in r["files"]], [("/tmp/lane_six/l7s3-deliver.sh", False), ("/var/tmp/lane-nine/ca2/test-train-verdict.sh", False),
                                                         ("live/lane_six/postcut-rows-1477.sh", False)], "with no known list every one is new")
    write(os.path.join(d, "train", "RECORDER-SKIP-KNOWN.tsv"), KN)
    r = W.recorder_skipped(d)
    eq([bool(x["known"]) for x in r["files"]], [True, False, False])

    def al(r):
        a = W.rule_recorder_skipped(healthy(recorder_skipped=r))
        return [(x.id, x.severity) for x in a], {x.id: x.message for x in a}
    eq(al(None)[0], []); eq(al({"files": []})[0], [])
    ids_, msg = al(r)
    eq(ids_, [("RECORDER-SKIPPED", "warn"), ("RECORDER-SKIPPED-KNOWN", "info")], "one warning for the new, one info line for the known")
    assert "2 live train file(s)" in msg["RECORDER-SKIPPED"] and "test-train-verdict.sh" in msg["RECORDER-SKIPPED"] and "postcut-rows-1477.sh" in msg["RECORDER-SKIPPED"], msg
    assert "l7s3-deliver.sh" not in msg["RECORDER-SKIPPED"] and "OTHER than the owner" in msg["RECORDER-SKIPPED"] and "never print it" in msg["RECORDER-SKIPPED"]
    assert "l7s3-deliver.sh: a placeholder, not a key (the build-train session, 9 Dec)" in msg["RECORDER-SKIPPED-KNOWN"], msg
    eq(al({"files": [x for x in r["files"] if x["known"]]})[0], [("RECORDER-SKIPPED-KNOWN", "info")], "only known files: no warning")
    eq(al({"files": [x for x in r["files"] if not x["known"]]})[0], [("RECORDER-SKIPPED", "warn")])
    many = {"files": [{"path": "/tmp/f%d.sh" % i, "why": "SECRET-PATTERN: not copied", "known": None} for i in range(9)]}
    assert "9 live train file(s)" in al(many)[1]["RECORDER-SKIPPED"] and "and 3 more" in al(many)[1]["RECORDER-SKIPPED"]
    assert any(x[0] is W.rule_recorder_skipped for x in W.RULES), "the rule is in the list the watchdog runs"
    # the repo's own list: every line complete, and the two files of 9 Dec on it
    real = W.parse_skip_known(open(os.path.join(REPO, "train", "RECORDER-SKIP-KNOWN.tsv")).read())
    eq(sorted(real), ["/tmp/lane_six/l7s3-deliver.sh", "/var/tmp/lane-nine/ca2/test-train-verdict.sh"])
    n_lines = sum(1 for ln in open(os.path.join(REPO, "train", "RECORDER-SKIP-KNOWN.tsv")) if ln.strip() and not ln.startswith("#"))
    eq(n_lines, len(real), "every line of the repo's known list is a complete entry")
    shutil.rmtree(d)

@case
def a_fast_fall_of_the_disk_is_a_warning_within_minutes_not_an_hour_later():
    # 9 Dec 2026, worker_b, the recorder's own per-minute samples (GB free). Flat near 1,783 until 02:31Z, then about 450 GB
    # gone between 02:38Z and 02:50Z. The alert of the day judged by the hour's rate: raised at 02:48Z, "259 GB an hour ...
    # reaches the line in 2 h 04 min", when the last ten minutes' pace put the line a quarter of an hour away.
    real = [1783, 1786, 1786, 1771, 1834, 1767, 1730, 1746, 1794, 1768, 1771, 1758, 1783, 1785, 1783, 1783, 1752, 1744, 1753, 1750, 1735, 1735,
            1719, 1688, 1647, 1625, 1579, 1539, 1498, 1472, 1432, 1401, 1364, 1339, 1338]      # 02:16Z ... 02:50Z, one a minute
    T0 = 1_796_782_560
    S = [(T0 + 60 * i, float(g)) for i, g in enumerate(real)]
    at = lambda minute: T0 + 60 * minute + 5
    eq(W.disk_fall_of(S, at(15)), None, "02:31Z: fifteen minutes of ordinary jitter (1,730 to 1,834) is not a fall")
    eq(W.disk_fall_of(S, at(22)), None, "02:38Z: 50 GB down in ten minutes is under the bar")
    first = next(i for i in range(len(real)) if W.disk_fall_of(S, at(i)))
    eq(first, 26, "the fall that began at 02:38Z is called at 02:42Z, four minutes in (the old alert spoke at 02:48Z)")
    fa = W.disk_fall_of(S, at(31))
    assert fa and 300 < fa["fall_gb"] < 420 and -2500 < fa["rate"] < -1900 and 500 <= fa["window_s"] <= 600, fa
    eq(W.disk_fall_of(S[:3], at(2)), None, "three samples are too few")
    steep = [(T0, 2000.0), (T0 + 60, 1850.0), (T0 + 120, 1700.0)]
    eq(W.disk_fall_of(steep, T0 + 125), None, "300 GB down across three samples and two minutes: too little to call (one bad reading would do it)")
    six = [(T0 + 40 * i, 2000.0 - 60 * i) for i in range(6)]
    eq(W.disk_fall_of(six, T0 + 205), None, "six samples spanning 200 s: under six of the ten minutes")
    assert W.disk_fall_of([(T0 + 75 * i, 2000.0 - 60 * i) for i in range(6)], T0 + 380), "six samples across 375 s losing 300 GB is a fall"
    eq(W.disk_fall_of([(t, g) for t, g in S if t > at(31) - 200], at(31)), None, "samples spanning under six of the ten minutes are too few")
    eq(W.disk_fall_of([(t, 1700.0) for t, _ in S], at(31)), None, "a flat disk")
    eq(W.disk_fall_of([(t, 1000.0 + 40 * i) for i, (t, _) in enumerate(S)], at(31)), None, "a RISING disk is never a fall")
    # 8 Dec 22:40Z to 23:00Z on worker_a: 2,115, a dip, 2,128 again. A dip that has come back is no longer a fall.
    dip = [(T0 + 60 * i, g) for i, g in enumerate([2115, 2100, 2060, 2010, 1960, 1930, 1950, 2000, 2050, 2100, 2128, 2128, 2128])]
    eq(W.disk_fall_of(dip, T0 + 60 * 12 + 5), None, "the dip has come back")

    def al(free, hour=None, fast=None):
        f = healthy(hosts=[host("worker_a", disk_free_gb=4000.0), host("worker_b", disk_free_gb=free)], disk_rate={} if hour is None else {"worker_b": hour},
                    disk_fall={} if fast is None else {"worker_b": fast})
        a = W.rule_disk(f)
        return [(x.id, x.severity) for x in a], (a[0].message if a else ""), (a[0].evidence if a else {})
    eq(al(1401.0, -259.0)[0], [("DISK worker_b", "warn")], "the hour's rate alone, as it was: 2 h 19 min")
    eq(al(1579.0, -150.0)[0], [], "02:42Z by the hour's rate alone: over five hours to the line, nothing said")
    ids_, msg, data = al(1579.0, -150.0, W.disk_fall_of(S, at(26)))
    eq(ids_, [("DISK worker_b", "warn")], "02:42Z with the fast fall: a warning, four minutes into it")
    assert "FALLING FAST" in msg and "GB a minute" in msg and "Find the row that is writing" in msg and "reaches the line in" in msg, msg
    assert data["fast_minutes_to_guard"] < 60 and data["fast_fall_gb"] >= 150, data
    eq(al(1401.0, -259.0, fa)[0], [("DISK worker_b", "warn")], "a fast fall is a warning, never a page by itself: two of three in three days came back")
    eq(al(850.0, -259.0, fa)[0], [("DISK worker_b", "page")], "the page stays with the level and the hour's rate")
    assert "FALLING FAST" in al(850.0, -259.0, fa)[1]
    eq(al(3900.0, -100.0, {"rate": -600.0, "fall_gb": 150.0, "window_s": 600})[0], [], "a fast fall with five hours of room is not said")
    eq(al(700.0, None, fa)[0], [("DISK worker_b", "page")], "past the line the fast fall changes nothing")


@case
def the_disk_alert_fires_before_the_row_guard_does_and_says_how_long_is_left():
    # 8 Dec 2026: worker_a fell from 2,851 GB free to 1,281 in eight hours (about 230 GB an hour). The row guard stops rows at
    # 90% used, about 800 GB free on these 7,935 GB disks; this alert stood at 300 GB, so the page would have said nothing
    # until after rows were being stopped. Lane 6 caught it, not the watchdog.
    def al(free, rate=None, other=4000.0):
        f = healthy(hosts=[host("worker_a", disk_free_gb=free), host("worker_b", disk_free_gb=other)], disk_rate={} if rate is None else {"worker_a": rate})
        return [(a.id, a.severity) for a in W.rule_disk(f)], (W.rule_disk(f)[0].message if W.rule_disk(f) else "")
    eq(al(4000.0, -230.0)[0], [], "13 hours to the line: nothing")
    eq(al(1448.0, -230.0)[0], [("DISK worker_a", "warn")], "2 h 49 min to the line at this rate: a warning")
    m = al(1448.0, -230.0)[1]
    assert "1448 GB" in m and "230 GB an hour" in m and "2 h 49 min" in m and "800 GB" in m and "row guard" in m, m
    eq(al(1010.0, -230.0)[0], [("DISK worker_a", "page")], "under an hour to the line: a page")
    eq(al(1700.0, -230.0)[0], [], "3 h 54 min: not yet")
    eq(al(1700.0, -330.0)[0], [("DISK worker_a", "warn")], "the same disk filling faster: 2 h 43 min")
    # with no rate known, or the disk not falling, the level alone decides: a warning within 400 GB of the line, a page within 100
    eq(al(1250.0)[0], [], "no rate, 450 GB above the line")
    eq(al(1150.0)[0], [("DISK worker_a", "warn")])
    eq(al(1150.0, 50.0)[0], [("DISK worker_a", "warn")], "rising, but close")
    eq(al(880.0, 50.0)[0], [("DISK worker_a", "page")])
    assert "not falling" in al(1150.0, 50.0)[1], al(1150.0, 50.0)[1]
    eq(al(700.0)[0], [("DISK worker_a", "page")], "past the line: the row guard is already stopping rows")
    assert "is already" in al(700.0)[1], al(700.0)[1]
    # each host by itself; a host with no reading is skipped
    f = healthy(hosts=[host("worker_a", disk_free_gb=890.0), host("worker_b", disk_free_gb=None)], disk_rate={"worker_a": -100.0})
    eq([(a.id, a.severity) for a in W.rule_disk(f)], [("DISK worker_a", "page")])
    eq(al(900.0, -100.0)[0], [("DISK worker_a", "warn")], "exactly 100 GB above and exactly 60 minutes: still a warning")
    # the rate comes from the recorder's own samples of the last hour
    samples = [(NOW - 3600 + 60 * i, 2000.0 - 4.0 * i) for i in range(61)]          # 240 GB an hour
    eq(round(W.disk_rate_of(samples, NOW)), -240)
    eq(W.disk_rate_of(samples[:5], NOW), None, "too few samples, or too short a span, is no rate")
    eq(W.disk_rate_of([(NOW - 100, 1000.0), (NOW - 90, 990.0)] * 6, NOW), None)


@case
def the_load_sampler_going_silent_is_said():
    # 9 Dec 2026: the load sampler became a unit (train-load-sampler). The charge watch and the rule watches judge their
    # bars from its log; until now nothing said when it stopped (8 Dec 12:51Z: a session's 12-hour sampler ran out and
    # the charge watch was blind for 2 h 50 min).
    ids = lambda **kw: sorted((a.id, a.severity) for a in W.rule_load_sampler(healthy(**kw)))
    eq(ids(sampler_m=NOW - 40), [], "a reading 40 s ago: the sampler writes every 30 s")
    eq(ids(sampler_m=NOW - 180), [], "exactly 3 minutes: not over")
    eq(ids(sampler_m=NOW - 181), [("LOAD-SAMPLER-SILENT", "warn")], "over 3 minutes without a reading")
    eq(ids(sampler_m=NOW - 600), [("LOAD-SAMPLER-SILENT", "warn")], "exactly 10 minutes is still the warning")
    eq(ids(sampler_m=NOW - 601), [("LOAD-SAMPLER-SILENT", "page")], "over 10 minutes: a page")
    eq(ids(sampler_m=None), [("LOAD-SAMPLER-SILENT", "warn")], "no log at all: said, as a warning")
    m = W.rule_load_sampler(healthy(sampler_m=NOW - 700))[0].message
    for want in ("11 min", "train-load-sampler", "load-spikes.log", "charge watch"):
        assert want in m, (want, m)
    f = healthy()                                   # the fact absent (an older caller): silent, not an error
    eq(W.rule_load_sampler(f), [])
    page = W.render_status(healthy(sampler_m=NOW - 40), {}, [])
    assert "load sampler" in page and "last reading 40 s ago" in page, "the status page carries the sampler line"
    assert "has written NOTHING" in W.render_status(healthy(sampler_m=None), {}, [])
    assert "rule_load_sampler" in [r.__name__ for r, _, _ in W.RULES]


@case
def the_sampler_and_timer_facts_are_read_by_the_real_functions():
    # the sampler fact is the mtime of load-spikes.log in the state folder
    path = os.path.join(STATE, "load-spikes.log")
    try:
        assert W.SAMPLER_LOG == path, W.SAMPLER_LOG
        c = T.db()
        f = _real_gather(c, now=NOW, inject={"procs": procs(), "units": {}, "agent": 0, "arm_units": [], "timers": {}})
        eq(f["sampler_m"], None, "no log in the state folder")
        open(path, "w").write("2026-12-04T00:00:00Z worker_a LOAD 1 2 3\n")
        os.utime(path, (NOW - 45, NOW - 45))
        f = _real_gather(c, now=NOW, inject={"procs": procs(), "units": {}, "agent": 0, "arm_units": [], "timers": {}})
        eq(f["sampler_m"], NOW - 45, "the log's time")
    finally:
        if os.path.exists(path):
            os.remove(path)
    # the timer fact: systemctl's answer for one timer, parsed (a stub stands in for systemctl)
    real = T.run
    try:
        T.run = lambda argv, timeout=30: (0, "Id=train-autoarm.timer\nLoadState=loaded\nActiveState=active\nLastTriggerUSec=@1796520000\n", "")
        eq(W.timer_states(), {"train-autoarm.timer": {"load": "loaded", "active": "active", "last": 1796520000}})
        T.run = lambda argv, timeout=30: (0, "Id=train-autoarm.timer\nLoadState=not-found\nActiveState=inactive\nLastTriggerUSec=\n", "")
        eq(W.timer_states(), {"train-autoarm.timer": {"load": "not-found", "active": "inactive", "last": None}}, "a timer that is not on the box, never fired")
        T.run = lambda argv, timeout=30: (1, "", "Failed to connect to bus")
        eq(W.timer_states(), {}, "systemctl unreadable: no facts, and the rule says nothing")
        asked = []
        T.run = lambda argv, timeout=30: (asked.append(argv), (0, "", ""))[1]
        W.timer_states()
        assert "--timestamp=unix" in asked[0] and "train-autoarm.timer" in asked[0] and asked[0][:3] == ["systemctl", "--user", "show"], asked
    finally:
        T.run = real


@case
def lane_6s_wait_expired_re_placer_is_watched():
    # L6 10 Dec 14:26Z: rows whose wall-clock wait expired are re-placed by l6-wx-replace.service, a oneshot started by
    # l6-wx-replace.timer every 10 minutes. The watchdog says when the timer stops or the pass itself fails.
    units = [t[0] for t in W.TIMERS]
    assert "l6-wx-replace.timer" in units and "train-autoarm.timer" in units, units
    eq([t[3] for t in W.TIMERS if t[0] == "l6-wx-replace.timer"], [600], "its period: 10 minutes")
    eq(W.timer_service("l6-wx-replace.timer"), "l6-wx-replace.service")
    eq(W.timer_service("train-autoarm.timer"), "train-autoarm.service")
    T10 = lambda **kw: dict({"load": "loaded", "active": "active", "last": NOW - 120}, **kw)
    S = lambda **kw: dict({"load": "loaded", "active": "inactive", "last": None, "result": "success", "status": "0"}, **kw)
    ids = lambda f: sorted((a.id, a.severity) for a in W.rule_timers(healthy(timers=f)))
    eq(ids({"l6-wx-replace.timer": T10(), "l6-wx-replace.service": S()}), [], "fired 2 min ago, last pass succeeded")
    assert "l6-old-giveup.timer" in units, units   # L6 15:37Z: the old give-up re-placer, also every 10 min
    eq([t[3] for t in W.TIMERS if t[0] == "l6-old-giveup.timer"], [600], "the old give-up re-placer: 10 minutes")
    eq(ids({"l6-old-giveup.timer": T10(), "l6-old-giveup.service": S(result="exit-code", status="2")}),
       [("TIMER-RUN-FAILED l6-old-giveup.timer", "warn")], "its pass failing is said too")
    eq(ids({"l6-old-giveup.timer": T10(last=NOW - 1801)}), [("TIMER-STOPPED l6-old-giveup.timer", "warn")], "and its stopping")
    eq(ids({"l6-wx-replace.timer": T10(last=NOW - 1801)}), [("TIMER-STOPPED l6-wx-replace.timer", "warn")], "not fired for over 30 min")
    eq(ids({"l6-wx-replace.timer": T10(last=NOW - 1800)}), [], "exactly three periods: not over")
    eq(ids({"l6-wx-replace.timer": T10(), "l6-wx-replace.service": S(result="exit-code", status="1")}),
       [("TIMER-RUN-FAILED l6-wx-replace.timer", "warn")], "fires, but its last pass exited 1")
    eq(ids({"l6-wx-replace.timer": T10(), "l6-wx-replace.service": S(result="timeout", status="0")}),
       [("TIMER-RUN-FAILED l6-wx-replace.timer", "warn")], "its last pass hit TimeoutStartSec")
    eq(ids({"l6-wx-replace.timer": T10(active="inactive"), "l6-wx-replace.service": S(result="exit-code", status="1")}),
       [("TIMER-STOPPED l6-wx-replace.timer", "warn")], "a stopped timer is said once, as stopped")
    eq(ids({"l6-wx-replace.timer": T10()}), [], "the service's state unread: silent")
    eq(ids({"l6-wx-replace.timer": T10(), "l6-wx-replace.service": S(result="")}), [], "never run yet: no result, silent")
    eq(ids({"l6-wx-replace.timer": T10(), "l6-wx-replace.service": S(load="not-found", result="exit-code")}), [], "no such service: silent")
    eq(ids({"train-autoarm.timer": T10(last=NOW - 60), "train-autoarm.service": S(result="exit-code", status="2")}),
       [("TIMER-RUN-FAILED train-autoarm.timer", "warn")], "the same for the auto-arm pass")
    a = W.rule_timers(healthy(timers={"l6-wx-replace.timer": T10(), "l6-wx-replace.service": S(result="exit-code", status="1")}))[0]
    for want in ("wait-expired re-placer", "Lane 6", "journalctl --user -u l6-wx-replace.service", "exit-code", "status 1"):
        assert want in a.message, (want, a.message)
    # the read: one systemctl call names each timer AND the service it starts, and asks for the service's result
    real, asked = T.run, []
    try:
        T.run = lambda argv, timeout=30: (asked.append(argv), (0, "Id=l6-wx-replace.timer\nLoadState=loaded\nActiveState=active\nLastTriggerUSec=@1796520000\n\n"
                                          "Id=l6-wx-replace.service\nLoadState=loaded\nActiveState=inactive\nLastTriggerUSec=\nResult=exit-code\nExecMainStatus=1\n", ""))[1]
        got = W.timer_states()
        eq(got["l6-wx-replace.service"]["result"], "exit-code"); eq(got["l6-wx-replace.service"]["status"], "1")
        eq(got["l6-wx-replace.timer"], {"load": "loaded", "active": "active", "last": 1796520000}, "a timer's facts are unchanged")
        assert "l6-wx-replace.service" in asked[0] and "train-autoarm.service" in asked[0] and any("Result" in a for a in asked[0]), asked
    finally:
        T.run = real


@case
def lane_6s_auto_arm_timer_stopping_is_said():
    # 8 Dec 2026 23:15Z: lane 6 put its arm pass on a timer (train-autoarm.timer, every 5 minutes). A timer is not a
    # process the loop table can see: if it is stopped, or stops firing, changes wait for an arm and nothing said so.
    T5 = lambda **kw: dict({"load": "loaded", "active": "active", "last": NOW - 120}, **kw)
    ids = lambda t: sorted((a.id, a.severity) for a in W.rule_timers(healthy(timers={"train-autoarm.timer": t} if t is not None else {})))
    eq(ids(T5()), [], "active, fired 2 minutes ago")
    eq(ids(T5(last=NOW - 900)), [], "exactly 15 minutes (three periods): not over")
    eq(ids(T5(last=NOW - 901)), [("TIMER-STOPPED train-autoarm.timer", "warn")], "active but has not fired for over three periods")
    eq(ids(T5(active="inactive")), [("TIMER-STOPPED train-autoarm.timer", "warn")], "the timer is not active")
    eq(ids(T5(active="failed", last=NOW - 60)), [("TIMER-STOPPED train-autoarm.timer", "warn")], "failed counts as not active")
    eq(ids(T5(last=None)), [("TIMER-STOPPED train-autoarm.timer", "warn")], "active and has never fired")
    eq(ids(T5(load="not-found", active="inactive", last=None)), [], "not on this box (a train without the timer): nothing to say")
    eq(ids(None), [], "the timer's state could not be read: silent, not a false alarm")
    m = W.rule_timers(healthy(timers={"train-autoarm.timer": T5(active="inactive")}))[0].message
    for want in ("auto-arm", "Lane 6", "systemctl --user start train-autoarm.timer"):
        assert want in m, (want, m)
    m = W.rule_timers(healthy(timers={"train-autoarm.timer": T5(last=NOW - 1500)}))[0].message
    assert "25 min" in m and "every 5 min" in m, m
    eq(W.rule_timers(healthy()), [], "the fact absent: silent")
    page = W.render_status(healthy(timers={"train-autoarm.timer": T5()}), {}, [])
    assert "auto-arm timer" in page and "last fired 2 min ago" in page, "the status page carries the timer line"
    assert "rule_timers" in [r.__name__ for r, _, _ in W.RULES]


@case
def a_signed_change_refused_for_the_same_reason_round_after_round_is_said():
    # 8 Dec 2026: three signed fixes for main (#85741, #86043, #86031) were refused "union check pending on the main chain"
    # from 11:26Z, round after round, and no union check was ever launched for them: lane 9's pause on the union chain,
    # meant for the window's members, held main's chain too. Nothing said so for 32 minutes; SIGNED-NOT-MERGING waits two
    # hours. The recorder already keeps every refusal episode (table refusals); this reads it.
    M = 60
    def ref(pr, mins, n, reason="union-pending", log="main", last=30, text=None):
        return {"log": log, "pr": pr, "head": "%040x" % pr, "reason": reason, "first_seen": NOW - mins * M, "last_seen": NOW - last, "n": n,
                "sample": text or f"union check pending on the main chain (tree {pr:08x})"}
    QUIET = {"running": 0, "last": NOW - 2 * 3600}      # nothing has happened on the union chain for two hours
    def al(refs, unions=None, pause=None, chain=QUIET):
        f = healthy(refusals=refs, union_launches=unions or {}, chain_pause=pause, union_chain=chain)
        return sorted((a.id, a.severity) for a in W.rule_refused_same_reason(f)), " ".join(a.message for a in W.rule_refused_same_reason(f))
    three = [ref(85741, 32, 18), ref(86043, 29, 16), ref(86031, 16, 8)]
    ids, m = al(three)
    eq(ids, [("UNION-NOT-LAUNCHED main", "page")], "the oldest has waited over 30 minutes with no union launched")
    assert "3 signed change(s)" in m and "#85741 (32 min, 18 rounds)" in m and "#86043 (29 min, 16 rounds)" in m and "#86031 (16 min, 8 rounds)" in m, m
    assert "NO union check has been launched" in m and "union check pending on the main chain" in m, m
    eq(al([ref(85741, 12, 5), ref(86043, 9, 4)])[0], [("UNION-NOT-LAUNCHED main", "warn")], "over 10 minutes: a warning; the 9-minute one rides with it")
    assert "#86043" not in al([ref(85741, 12, 5), ref(86043, 9, 4)])[1], "only changes past the bar are named"
    eq(al([ref(85741, 9, 4)])[0], [], "under 10 minutes: a union is normally launched within a round or two")
    # a union launched for the change since the refusals began: the wait is the union running, not a fault
    eq(al(three, unions={85741: [NOW - 31 * M], 86043: [NOW - 28 * M], 86031: [NOW - 15 * M]})[0], [])
    ids, m = al(three, unions={85741: [NOW - 31 * M], 86043: [NOW - 28 * M]})
    eq(ids, [("UNION-NOT-LAUNCHED main", "warn")], "one of three still has none, at 16 minutes")
    assert "1 signed change(s)" in m and "#86031" in m and "#85741" not in m, m
    eq(al(three, unions={85741: [NOW - 90 * M], 86043: [NOW - 90 * M], 86031: [NOW - 90 * M]})[0], [("UNION-NOT-LAUNCHED main", "page")],
       "a union launched BEFORE the refusals began was for an older tree: it does not count")
    # the pause marker lane 9 keeps is quoted when there is one
    assert "PAUSED by L9 2026-12-08T06:57:34Z" in al(three, pause="PAUSED by L9 2026-12-08T06:57:34Z on XO GO (a): holder of union/.chain.lock")[1]
    assert "pause marker" not in al(three)[1]
    # the integration queue has its own alert id; a refusal the recorder has not seen for 15 minutes is over, not open
    eq(al([ref(16027, 40, 20, log="int")])[0], [("UNION-NOT-LAUNCHED integration", "page")])
    eq(al([ref(85741, 40, 20, last=16 * M)])[0], [], "last refused 16 minutes ago: the episode is ending")
    # any other reason that is not a deliberate hold, on main, for an hour (union pending with its union running: 90 minutes)
    eq(al([ref(15900, 61, 30, reason="no-receipt", text="no signer receipt for this head")])[0], [("REFUSED-SAME-REASON main no-receipt", "warn")])
    m = al([ref(15900, 61, 30, reason="no-receipt", text="no signer receipt for this head")])[1]
    assert "#85900" in m and "30 rounds" in m and "no signer receipt for this head" in m and "for 61 min" in m, m
    eq(al([ref(15900, 59, 30, reason="no-receipt")])[0], [])
    eq(al([ref(85741, 91, 40)], unions={85741: [NOW - 90 * M]})[0], [("REFUSED-SAME-REASON main union-pending", "warn")], "its union has run 90 minutes")
    eq(al([ref(85741, 89, 40)], unions={85741: [NOW - 88 * M]})[0], [])
    for reason in ("hold-file", "hold-label", "chain-order", "state", "draft", "head-moved"):
        eq(al([ref(15900, 600, 300, reason=reason)])[0], [], reason + ": a deliberate hold or a state the change's owner sets; other alerts cover holds")
    eq(al([ref(15900, 600, 300, reason="no-receipt", log="int")])[0], [], "the hour rule is for main; the chat branch's queue is held by design tonight")
    eq(al([])[0], [])
    f = healthy()                                   # the facts absent (an older store): silent, not an error
    eq(W.rule_refused_same_reason(f), [])
    # 9 Dec 2026, two false readings in this rule's first ten minutes live. The lines below are the recorder's own.
    # (1) #86060, docs only: its union is "nothing to compile" by design, so no union ROW is ever launched for it. It was
    # refused "pending on the main chain" from 23:41:53Z while the chain worked through the trees ahead of it, got its
    # verdict at 00:02:33Z and merged at 00:06:38Z. At 00:06:08Z the rule called that a chain that launches nothing.
    at = 1796774768                                 # 00:06:08Z 9 Dec 2026, the minute of the false warning
    r60 = {"log": "main", "pr": 86060, "head": "f" * 40, "reason": "union-pending", "first_seen": at - 1455, "last_seen": at - 585, "n": 3,
           "sample": "union check pending on the main chain (tree 945ae918)"}
    def at_(refs, chain, unions=None, pause=None, now=at):
        f = healthy(refusals=refs, union_launches=unions or {}, chain_pause=pause, union_chain=chain)
        f["now"] = now
        a = W.rule_refused_same_reason(f)
        return sorted((x.id, x.severity) for x in a), " ".join(x.message for x in a)
    eq(at_([r60], {"running": 0, "last": at - 55})[0], [], "a verdict was written on the chain 55 s ago: the change is in a queue that moves")
    eq(at_([r60], {"running": 1, "last": at - 3000})[0], [], "a union row is running: the chain is busy with the tree ahead")
    eq(at_([r60], {"running": 0, "last": at - 9 * 60})[0], [], "9 minutes without anything on the chain is under the bar")
    ids, m = at_([r60], {"running": 0, "last": at - 11 * 60})
    eq(ids, [("UNION-NOT-LAUNCHED main", "warn")], "refused 24 minutes AND nothing on the chain for 11: a stall")
    assert "Nothing has happened on the union chain for 11 min" in m and "#86060 (24 min, 3 rounds)" in m, m
    old = dict(r60, first_seen=at - 40 * 60)
    eq(at_([old], {"running": 0, "last": at - 31 * 60})[0], [("UNION-NOT-LAUNCHED main", "page")], "refused 40 minutes and the chain silent for 31: a page")
    eq(at_([old], {"running": 0, "last": at - 12 * 60})[0], [("UNION-NOT-LAUNCHED main", "warn")], "refused 40 minutes, the chain silent for 12: a warning, not yet a page")
    # lane 9's pause marker is a stall by its own word, whatever else moves (8 Dec: the pause meant for one set held main's too)
    ids, m = at_([r60], {"running": 1, "last": at - 30}, pause="PAUSED by L9 2026-12-08T06:57:34Z on XO GO (a)")
    eq(ids, [("UNION-NOT-LAUNCHED main", "warn")], "the chain is marked paused")
    assert "pause marker" in m and "Nothing has happened" not in m, m
    # the chain's state unknown (an older store): the rule cannot tell a stall from a queue, so it informs and does not warn
    ids, m = at_([old], None)
    eq(ids, [("UNION-NOT-LAUNCHED main", "info")], "unknown chain state: info with the age")
    assert "cannot tell" in m and "40 min" in m, m
    # (2) #86074 at 00:00:20Z: refused from 23:37:14Z with the line NAMING the union row that carries its tree, a row
    # launched at 23:10:16Z, before the refusals began (one union row for the batch). A union named on the line is launched.
    at2 = 1796774420
    r74 = {"log": "main", "pr": 86074, "head": "a" * 40, "reason": "union-pending", "first_seen": at2 - 1386, "last_seen": at2 - 489, "n": 3,
           "sample": "union check pending on merged tree d6871fa9 (l9unionc86074-13d984ae-1d bc9c1ec0ed9bbf55bcaad8eb14dac278e6ef44a5 branch=main crates=[__ALL__] gated=[se"}
    eq(at_([r74], QUIET, unions={86074: [at2 - 3004]}, now=at2)[0], [], "the refusal names its union row: launched, whatever the chain shows")
    eq(at_([dict(r74, sample="union check pending on the main chain (tree d6871fa9)")], QUIET, unions={86074: [at2 - 3004]}, now=at2)[0],
       [("UNION-NOT-LAUNCHED main", "warn")], "the same refusal with no row named and a silent chain is still said")
    # "the chain's row" form: by design no launch for the change itself; judged by the chain like the others
    rc = dict(r60, sample="union of this change is the chain's row (chained tree 945ae918, real d6871fa9): no per-change launch, waiting")
    eq(at_([rc], {"running": 1, "last": at - 3000})[0], [])
    eq(at_([rc], {"running": 0, "last": at - 11 * 60})[0], [("UNION-NOT-LAUNCHED main", "warn")])
    names = [r.__name__ for r, _, _ in W.RULES]
    assert "rule_union_not_launched" in names and "rule_refused_same" in names, names
    f = healthy(refusals=three + [ref(15900, 61, 30, reason="no-receipt")], union_launches={}, chain_pause=None)
    eq(sorted(a.id for a in W.evaluate(f)[0] if a.id.startswith(("UNION-", "REFUSED-"))), ["REFUSED-SAME-REASON main no-receipt", "UNION-NOT-LAUNCHED main"],
       "through the rule list: each alert once")


@case
def a_guest_change_waiting_with_nothing_started_is_said():
    # 9 Dec 2026 (the owner: guest access must work "without hand holding"): #86105 sat admitted while its arm had refused it
    # and nothing relaunched the arm; four more had their standard checks and then nothing started their own tests.
    # A made-up store in memory and a temp arm folder: nothing live is read.
    import sqlite3 as sq
    ha = tempfile.mkdtemp(prefix="wd-guest-arm-")
    H3, H1 = NOW - 3 * 3600, NOW - 3600
    sha = lambda pr: ("%08x" % (pr * 7919)) + "0" * 32

    def store(changes, rows=()):
        c = sq.connect(":memory:")
        c.executescript(T._TABLES)
        for ch in changes:
            d = dict(pr=7000, author="guest-contributor-SampleCompany", state="OPEN", labels='["train"]', draft=0, since=H3)
            d.update(ch)
            c.execute("INSERT INTO changes (pr, head, base, draft, state, labels, author, head_since) VALUES (?,?,?,?,?,?,?,?)",
                      (d["pr"], d.get("head", sha(d["pr"])), "main", d["draft"], d["state"], d["labels"], d["author"], d["since"]))
        for tag, pr, sha8, state in rows:
            c.execute("INSERT INTO rows (tag, pr, sha8, state) VALUES (?,?,?,?)", (tag, pr, sha8, state))
        return c

    def arm(pr, when, items=None, raw=None):
        path = os.path.join(ha, "l6-%d-res-worker_a-par.json" % pr)
        with open(path, "w") as fh:
            fh.write(raw if raw is not None else json.dumps(items if items is not None else [{"key": "scripts/a.sh", "rc": 0, "cargo_blocked": 0, "tail": "TAIL-TEXT"}]))
        os.utime(path, (when, when))

    def log(pr, text, when):
        path = os.path.join(ha, "run-%d-par.log" % pr)
        with open(path, "wb") as fh:
            fh.write(text if isinstance(text, bytes) else text.encode())
        os.utime(path, (when, when))

    def al(changes, rows=(), hold_file=None, now=NOW):
        g = W.guest_waiting_facts(store(changes, rows), now, ha)
        f = healthy(guest_waiting=g, hold_file=hold_file)
        f["now"] = now
        return W.rule_guest_waiting(f), g

    # (i) armed, no standard checks
    a, g = al([{"pr": 7001}])
    eq([(x.id, x.severity) for x in a], [("GUEST-WAITING", "warn")], "three hours at its commit and no arm result: ONE warning")
    eq(a[0].evidence, {"changes": [{"pr": 7001, "which": "i", "secs": 3 * 3600, "head": sha(7001)[:8]}]})
    assert "#7001 (armed, no standard checks: 3 h 00 min at commit %s and the guest arm has no result for it; the arm has left no log)" % sha(7001)[:8] in a[0].message, a[0].message
    assert "1 guest change(s) have waited over 2 h 00 min" in a[0].message and "relaunch the arm" in a[0].message and "say so on the change" not in a[0].message, a[0].message
    log(7001, "7001 ARM-REFUSED DENY 7001 #7001 is not open (relaunch the arm)\nARM-REFUSED 7001 head=abc DENY 7001 #7001 is not open\nHOST-CHAIN-DONE 03:05Z\n\n", NOW - 9000)
    a, _ = al([{"pr": 7001}])
    assert "; the arm's log ends: \"HOST-CHAIN-DONE 03:05Z\")" in a[0].message, a[0].message
    log(7001, b"x\n\x1b[31mRED\x1b[0m \x07 " + b"y" * 400 + b"\n", NOW - 9000)
    a, _ = al([{"pr": 7001}])
    shown = a[0].message.split("the arm's log ends: \"", 1)[1].split("\")", 1)[0]
    assert len(shown) == 160 and "\x1b" not in a[0].message and "\x07" not in a[0].message and "\n" not in a[0].message and shown.startswith("\\x1b[31mRED"), repr(shown)
    eq(al([{"pr": 7001, "since": NOW - 7200}])[0], [], "exactly two hours is not over two hours")
    eq(len(al([{"pr": 7001, "since": NOW - 7201}])[0]), 1, "one second over is")
    eq(al([{"pr": 7001, "since": H1}])[0], [], "one hour at its commit: nothing yet")
    arm(7002, H3 - 600)                                  # a result, but written before the present commit appeared
    a, g = al([{"pr": 7002}])
    eq((g["changes"][0]["arm"], a[0].evidence["changes"][0]["which"]), ("earlier", "i"), "a result for an EARLIER commit is no result for this one: (i)")
    # (ii) standard checks done, own tests not started
    arm(7003, H3 + 300)
    a, g = al([{"pr": 7003}])
    eq((g["changes"][0]["arm"], g["changes"][0]["own_rows"]), ("here", 0))
    II7003 = {"pr": 7003, "which": "ii", "secs": 3 * 3600 - 300, "head": sha(7003)[:8], "runnable": "not known: the page's cache has no file list for it"}
    eq(a[0].evidence, {"changes": [II7003]}, "no cache of file lists in this case: what the change touches is not known (the next case has the three outcomes)")
    assert ("#7003 (standard checks done, own tests not started: 2 h 55 min since the checks ended and no test run of its own has started at commit %s) "
            "(what it touches is not known here, so it may have nothing runnable)" % sha(7003)[:8]) in a[0].message, a[0].message
    assert "if nothing of it is runnable (documentation, end-to-end or instruction files only), say so on the change; otherwise its own rows have not been started" in a[0].message
    assert "relaunch the arm" not in a[0].message and "TAIL-TEXT" not in a[0].message
    s8 = sha(7003)[:8]
    for state in ("ended", "running", "queued", "notrun"):
        eq(al([{"pr": 7003}], rows=[("gfe7003-file-%s-j" % s8, 7003, s8, state)])[0], [], "a row of its own at the commit, state %s: its own tests have started" % state)
    eq(al([{"pr": 7003}], rows=[("gatedef-%s-t" % s8, None, s8, "ended")])[0], [], "a row the store holds with no change number counts by its commit (gatedef-108af324-t, 9 Dec)")
    eq(len(al([{"pr": 7003}], rows=[("gfe7003-file-aaaaaaaa-j", 7003, "aaaaaaaa", "ended"), ("gfe7004-file-bbbbbbbb-j", 7004, "bbbbbbbb", "running")])[0]), 1,
       "a row at an EARLIER commit of the change, or of another change, is not a start at this commit")
    arm(7004, H1)                                        # five hours at its commit, checks ended one hour ago
    eq(al([{"pr": 7004, "since": NOW - 5 * 3600}])[0], [], "(ii) counts from the result, not from the commit: one hour since the checks is nothing yet")
    arm(7005, H3 - 600); log(7005, "7005 ARM 7005 head=%s slots=4\n" % sha(7005)[:8], H3 - 600 + 30)
    a, g = al([{"pr": 7005}])
    eq((g["changes"][0]["arm"], a[0].evidence["changes"][0]["which"]), ("here", "ii"), "the arm's own log names this commit: the result counts for it (the page's rule), so this is (ii), not (i)")
    arm(7006, H3 + 300); log(7006, "7006 ARM 7006 head=deadbeef\n", H3 + 300)
    a, g = al([{"pr": 7006}])
    eq((g["changes"][0]["arm"], a[0].evidence["changes"][0]["which"]), ("earlier", "i"), "the arm's log names ANOTHER commit: no result for this one, whatever the file's time")
    # each condition that makes it quiet, alone
    for what, ch in (("a draft", {"draft": 1}), ("a hold label", {"labels": '["train", "hold"]'}), ("a hold label with a word before it", {"labels": '["train", "train-hold"]'}),
                     ("no train label", {"labels": '["bug"]'}), ("no label", {"labels": "[]"}), ("labels that are not a list", {"labels": '"train"'}), ("labels that are not JSON", {"labels": "train"}),
                     ("a fleet author", {"author": "demo-maintainer"}), ("a robot", {"author": "dependabot[bot]"}), ("a robot as the store writes it", {"author": "app/dependabot"}),
                     ("no author on record", {"author": None}), ("merged", {"state": "MERGED"}), ("closed", {"state": "CLOSED"}), ("no time on record for its commit", {"since": None})):
        for pr in (7001, 7003):                          # one that would be (i), one that would be (ii)
            eq(al([dict(ch, pr=pr)])[0], [], "%s: nothing said (#%d)" % (what, pr))
    eq(al([{"pr": 7001}, {"pr": 7003}], hold_file={"7001"})[0][0].evidence["changes"], [II7003],
       "a line in rr/hold-int.txt holds that change only")
    eq(len(al([{"pr": 7001, "labels": '["train2"]'}])[0]), 1, "train2 is a train label")
    eq(len(al([{"pr": 7001}], hold_file=None)[0]), 1, "a hold file that cannot be read holds nothing")
    arm(7007, H3 + 300, raw="{not json")
    a, g = al([{"pr": 7007}])
    eq((g["changes"][0]["arm"], a), ("unknown", []), "a result that cannot be read is not known, which is neither (i) nor (ii): nothing said")
    # one alert for all, both kinds, a cap on the names
    a, _ = al([{"pr": 7003}, {"pr": 7001}])
    eq((len(a), [x["pr"] for x in a[0].evidence["changes"]]), (1, [7001, 7003]), "two changes, both kinds: one alert, in number order")
    assert "relaunch the arm" in a[0].message and "say so on the change" in a[0].message and a[0].message.count("GUEST") == 0
    a, _ = al([{"pr": 7100 + i} for i in range(9)])
    assert a[0].message.startswith("9 guest change(s)") and " and 3 more." in a[0].message and "#7105" in a[0].message and "#7106 " not in a[0].message, a[0].message
    eq(len(a[0].evidence["changes"]), 9, "the evidence keeps them all")
    # a store that cannot be read says nothing; so does no fact at all
    eq(W.guest_waiting_facts(sq.connect(":memory:"), NOW, ha), None, "no changes table: not known")
    closed = store([{"pr": 7001}]); closed.close()
    eq(W.guest_waiting_facts(closed, NOW, ha), None, "a closed store: not known")
    eq(W.rule_guest_waiting(healthy(guest_waiting=None)), []); eq(W.rule_guest_waiting(healthy()), []); eq(W.rule_guest_waiting(healthy(guest_waiting={"changes": []})), [])
    eq(W.guest_waiting_facts(store([{"pr": 7001, "author": "demo-maintainer"}]), NOW, ha), {"changes": []}, "no guest change open: nothing to look at, and no arm file is read")
    # the watchdog runs it, over the store's tables: skipped (and its alert held) while the recorder is not writing
    assert [x for x in W.RULES if x[0] is W.rule_guest_waiting] == [(W.rule_guest_waiting, "GUEST-", True)]
    g = W.guest_waiting_facts(store([{"pr": 7001}]), NOW, ha)
    eq([x.id for x in W.evaluate(healthy(guest_waiting=g))[0] if x.id.startswith("GUEST")], ["GUEST-WAITING"])
    stale = healthy(guest_waiting=g); stale["store_stale"] = True
    al2, blind = W.evaluate(stale)
    assert not [x for x in al2 if x.id.startswith("GUEST")] and "GUEST-" in blind and "GUEST-WAITING".startswith("GUEST-") and "GUEST-NOTHING-RUNNABLE".startswith("GUEST-")
    eq(W.GUEST_WAITING_S, 7200, "the default threshold is two hours")
    got = subprocess.run([sys.executable, "-B", "-c", "import watchdog; print(watchdog.GUEST_WAITING_S)"], capture_output=True, text=True,
                         cwd=os.path.join(REPO, "train", "bin"), env=dict(os.environ, TRAIN_WD_GUEST_WAITING_S="600"))
    eq(got.stdout.strip(), "600", "TRAIN_WD_GUEST_WAITING_S sets it")
    # a real pass reads the facts itself, from the temp store and the temp arm folder beside the temp rr: never the live ones
    assert W.ARM_WORKER.startswith(TMP), W.ARM_WORKER
    c = T.db()
    try:
        f = _real_gather(c, now=NOW, inject={"procs": procs(), "units": {}, "agent": 0, "arm_units": [], "timers": {}})
        assert f["guest_waiting"] is not None and all(isinstance(x["pr"], int) for x in f["guest_waiting"]["changes"]), f["guest_waiting"]
    finally:
        c.close()


@case
def a_guest_change_with_nothing_runnable_is_one_info_line_not_a_warning():
    # The controller, 9 Dec 2026: as first built, GUEST-WAITING named #86083 for ever (browser specs and instruction files
    # only), and a warning that names the same change all day is read once and ignored. The watchdog now reads what a
    # change touches from the status page's cache and asks the planner's own table whether anything of it is runnable.
    import sqlite3 as sq
    ha, cdir = tempfile.mkdtemp(prefix="wd-guest-arm-"), tempfile.mkdtemp(prefix="wd-guest-cache-")
    cpath = os.path.join(cdir, "pr-changes.json")
    H3 = NOW - 3 * 3600
    sha = lambda pr: ("%08x" % (pr * 7919)) + "0" * 32
    RUN, E2E = ["frontend/test/a_test.dart"], ["e2e/standalone/a.spec.ts", "e2e/helpers/api.ts", ".claude/skills/x/A.md"]

    def store(prs, since=H3):
        c = sq.connect(":memory:")
        c.executescript(T._TABLES)
        for pr in prs:
            d = dict(pr=pr, draft=0, labels='["train"]') if isinstance(pr, int) else pr
            c.execute("INSERT INTO changes (pr, head, base, draft, state, labels, author, head_since) VALUES (?,?,?,?,?,?,?,?)",
                      (d["pr"], sha(d["pr"]), "main", d.get("draft", 0), "OPEN", d.get("labels", '["train"]'), "guest-contributor-SampleCompany", since))
        return c

    def arm(pr, when=H3 + 300):
        path = os.path.join(ha, "l6-%d-res-worker_a-par.json" % pr)
        with open(path, "w") as fh:
            json.dump([{"key": "scripts/a.sh", "rc": 0, "cargo_blocked": 0, "tail": ""}], fh)
        os.utime(path, (when, when))

    def cache(p, raw=None, seen=NOW - 60):
        """the page's cache: {number: files} (nfiles = how many are listed), or {number: a whole entry}, or raw text"""
        ent = {str(n): (v if isinstance(v, dict) else {"t": "a title", "head": "PR/x", "files": v, "nfiles": len(v), "seen": seen}) for n, v in (p or {}).items()}
        with open(cpath, "w") as fh:
            fh.write(raw if raw is not None else json.dumps({"at": NOW - 60, "ok": NOW - 60, "p": ent}))
        os.utime(cpath, (NOW - 60, NOW - 60 + len(os.listdir(cdir)) + cache.n))
        cache.n += 1
    cache.n = 0

    def al(prs, now=NOW, path=cpath, hold_file=None, since=H3):
        g = W.guest_waiting_facts(store(prs, since), now, ha, path)
        f = healthy(guest_waiting=g, hold_file=hold_file)
        f["now"] = now
        a = W.rule_guest_waiting(f)
        return {x.id: x for x in a}, [(x.id, x.severity) for x in a], g

    arm(7003)
    II = "#7003 (standard checks done, own tests not started: 2 h 55 min since the checks ended and no test run of its own has started at commit %s)" % sha(7003)[:8]
    UNK = " (what it touches is not known here, so it may have nothing runnable)"
    # 1. runnable: the warning, as before
    cache({7003: RUN})
    a, ids_, g = al([7003])
    eq(ids_, [("GUEST-WAITING", "warn")], "its file list is whole and the planner's table has a row for it: (ii) is raised")
    eq((g["changes"][0]["runnable"], g["changes"][0]["why"]), (True, ""))
    assert II + ". For a change" in a["GUEST-WAITING"].message and UNK not in a["GUEST-WAITING"].message, a["GUEST-WAITING"].message
    eq(a["GUEST-WAITING"].evidence, {"changes": [{"pr": 7003, "which": "ii", "secs": 3 * 3600 - 300, "head": sha(7003)[:8], "runnable": "yes"}]})
    # 2. nothing runnable: no warning, one info line with why
    cache({7003: E2E})
    a, ids_, g = al([7003])
    eq(ids_, [("GUEST-NOTHING-RUNNABLE", "info")], "browser specs and instruction files only: NO warning, one info line")
    eq(a["GUEST-NOTHING-RUNNABLE"].message, "1 guest change(s) have had their standard checks and have nothing more the train can run: #7003 (instruction and end-to-end files only). "
       "Their standard checks are their whole evaluation; the signer decides.")
    eq(a["GUEST-NOTHING-RUNNABLE"].evidence, {"changes": [{"pr": 7003, "head": sha(7003)[:8], "why": "instruction and end-to-end files only"}]})
    eq((g["changes"][0]["runnable"], g["changes"][0]["why"]), (False, "instruction and end-to-end files only"))
    cache({7003: ["x/package.json", "bench/b/run.sh", "tests/embed/r.txt", "MCP-chrome-testing/T.md", ".claude/a.md", "e2e/tests/a.spec.ts", "e2e/README.md"]})
    a, ids_, g = al([7003])
    eq((ids_, g["changes"][0]["runnable"], g["changes"][0]["norow"]), ([("GUEST-NOTHING-RUNNABLE", "info")], False, []),
       "EVERY file in a class the planner names as not run on the train (lock and manifest outside the build trees, bench, tests/embed, MCP-chrome-testing, instruction, end-to-end): the info line")
    # 2b. NO row, and some file in no named class: "the planner has no row for them" is not "nothing to run": a WARNING
    NOROW = "#7003 (standard checks done; the train has no row for %s: someone must say what tests them)"
    cache({7003: ["scripts/new-gate.sh", "README.md"]})
    a, ids_, g = al([7003])
    eq(ids_, [("GUEST-WAITING", "warn")], "files the planner's table does not know: a warning, NEVER the quiet info line")
    eq((g["changes"][0]["runnable"], g["changes"][0]["norow"]), ("no-row", ["scripts/new-gate.sh", "README.md"]))
    m = a["GUEST-WAITING"].message
    assert NOROW % "2 of its files, for example scripts/new-gate.sh, README.md" in m and UNK not in m and "own tests not started" not in m, m
    assert "For files the train has no row for: the planner's table" in m and "say so on the change; otherwise" not in m, m
    eq(a["GUEST-WAITING"].evidence, {"changes": [{"pr": 7003, "which": "ii", "secs": 3 * 3600 - 300, "head": sha(7003)[:8], "runnable": "no: no row for 2 of its files"}]})
    cache({7003: E2E + ["scripts/x.sh"]})
    a, ids_, g = al([7003])
    assert ids_ == [("GUEST-WAITING", "warn")] and NOROW % "1 of its files, for example scripts/x.sh" in a["GUEST-WAITING"].message, "ONE file with no row among files nothing runs is enough: not the info line"
    for what, files in (("a lock file the table has no row for", ["frontend/pubspec.lock"]), ("a file under e2e/ the signer has no rule for", ["e2e/playwright.config.ts"]),
                        ("a file name not safe to pass on", ["frontend/test/a b_test.dart"]), ("a Flutter test helper", ["frontend/test/a/helper.dart"]),
                        ("a documentation file when lane 6's rule is NOT on hand (the planner has no definition of its own)", ["docs/a.md"])):
        cache({7003: files})
        a, ids_, g = al([7003])
        eq((ids_, g["changes"][0]["runnable"], g["changes"][0]["norow"]), ([("GUEST-WAITING", "warn")], "no-row", files), "no row: %s" % what)
    EVIL = "scripts/a\nINJECTED LINE\x1b[31m red\x07.sh"
    LONG = "scripts/" + "y" * 200 + ".sh"
    cache({7003: [EVIL, LONG, "scripts/c.sh", "scripts/d.sh", "scripts/e.sh"]})
    a, ids_, g = al([7003])
    m = a["GUEST-WAITING"].message
    eg = m.split("the train has no row for 5 of its files, for example ", 1)[1].split(": someone must say", 1)[0]
    eq(eg, "scripts/a\\nINJECTED LINE\\x1b[31m red\\x07.sh, scripts/" + "y" * 72 + ", scripts/c.sh",
       "at most three paths are named, each made safe to print (a newline and an escape sequence are written as their codes) and cut at 80 characters")
    assert "\n" not in m and "\x1b" not in m and "\x07" not in m and "scripts/d.sh" not in m and "\n" not in json.dumps(a["GUEST-WAITING"].evidence).replace("\\n", ""), repr(m)
    eq(g["changes"][0]["norow"][0], EVIL, "the facts keep the name as it is; only what is printed is made safe")
    # 2c. mixed: rows planned AND files with no row: raised as runnable, and the text adds how many have no row
    cache({7003: RUN + ["scripts/x.sh", "chat/lib/y.ts", "docs/a.md"]})
    a, ids_, g = al([7003])
    eq((ids_, g["changes"][0]["runnable"], g["changes"][0]["norow"]), ([("GUEST-WAITING", "warn")], True, ["scripts/x.sh", "chat/lib/y.ts", "docs/a.md"]))
    assert (II[:-1] + "; 3 of its files have no row)") in a["GUEST-WAITING"].message and UNK not in a["GUEST-WAITING"].message, a["GUEST-WAITING"].message
    eq(a["GUEST-WAITING"].evidence["changes"][0]["runnable"], "yes: 3 of its files have no row")
    assert "say so on the change; otherwise its own rows have not been started" in a["GUEST-WAITING"].message and "For files the train has no row for" not in a["GUEST-WAITING"].message
    cache({7003: RUN + E2E})
    a, ids_, g = al([7003])
    assert II + ". For a change" in a["GUEST-WAITING"].message and "have no row" not in a["GUEST-WAITING"].message and g["changes"][0]["norow"] == [], "a runnable change whose other files are all in named classes: nothing is added"
    cache({7003: ["backend/fuzz/Cargo.lock", "backend/vendor/parquet/Cargo.lock", "portal-auth/Cargo.lock", "tools/sampleci-ctl/Cargo.lock", "tools/sampleci-ner-sidecar/Cargo.lock"]})
    a, ids_, g = al([7003])
    eq((g["changes"][0]["runnable"], g["changes"][0]["norow"]), (True, []),
       "the shape of #86108 (9 Dec): lock files of workspaces inside the build trees have the lock row (an advisories check for each), so the change is runnable and none of its files is without a row; the one outside the build trees is a named class")
    cache({7003: ["docs/a.md"]})
    write(os.path.join(RR, "docs_no_rows.py"), 'def no_rows_files(files):\n    return bool(files) and all(f.startswith("docs/") for f in files)\n')
    try:
        eq(al([7003])[2]["changes"][0]["why"], "documentation files only", "with lane 6's rule on hand (a stand-in here), it is the one asked")
        cache({7003: ["docs/a.md", "frontend/test/a_test.dart"]})
        eq(al([7003])[1], [("GUEST-WAITING", "warn")], "one runnable file among documentation is runnable")
    finally:
        os.remove(os.path.join(RR, "docs_no_rows.py"))
    assert not os.path.exists(os.path.join(RR, "__pycache__")), "loading lane 6's rule leaves nothing behind in its folder"
    cache({7003: ["backend/crates/sample_project-db/src/pool.rs"]})
    a, ids_, g = al([7003])
    eq((ids_, g["changes"][0]["runnable"]), ([("GUEST-WAITING", "warn")], True), "a backend crate file: runnable")
    # 3. not known: the warning, saying so
    for what, setup, why in (
            ("no cache file at all", lambda: os.remove(cpath), "the page's cache has no file list for it"),
            ("a cache with no entry for the change", lambda: cache({7999: RUN}), "the page's cache has no file list for it"),
            ("a list cut short (GitHub listed 100 of 150)", lambda: cache({7003: {"files": ["e2e/standalone/s%d.spec.ts" % i for i in range(100)], "nfiles": 150, "seen": NOW - 60}}), "its file list in the page's cache is not whole"),
            ("a list never read (files is None)", lambda: cache({7003: {"files": None, "nfiles": 3, "seen": NOW - 60}}), "its file list in the page's cache is not whole"),
            ("no count beside the list", lambda: cache({7003: {"files": E2E, "nfiles": None, "seen": NOW - 60}}), "its file list in the page's cache is not whole"),
            ("an empty list", lambda: cache({7003: {"files": [], "nfiles": 0, "seen": NOW - 60}}), "its file list in the page's cache is not whole"),
            ("a list with something that is not a path", lambda: cache({7003: {"files": E2E[:2] + [7], "nfiles": 3, "seen": NOW - 60}}), "its file list in the page's cache is not whole"),
            ("a list read BEFORE this commit appeared", lambda: cache({7003: E2E}, seen=H3 - 5), "its file list in the page's cache was read before this commit appeared"),
            ("a list with no time on it", lambda: cache({7003: {"files": E2E, "nfiles": 3}}), "its file list in the page's cache was read before this commit appeared"),
            ("a cache that is not JSON", lambda: cache(None, raw='{"p": {"7003": '), "the page's cache has no file list for it"),
            ("a cache of another shape", lambda: cache(None, raw=json.dumps({"p": [1, 2]})), "the page's cache has no file list for it"),
            ("a cache over 4 MB", lambda: cache(None, raw=json.dumps({"p": {"7003": {"files": E2E, "nfiles": 3, "seen": NOW - 60}}, "pad": "x" * (W.PR_CHANGES_MAX + 10)})), "the page's cache has no file list for it")):
        cache({7003: E2E})
        setup()
        a, ids_, g = al([7003])
        eq(ids_, [("GUEST-WAITING", "warn")], "not known (%s): (ii) is raised, never the info line" % what)
        assert (II + UNK) in a["GUEST-WAITING"].message, (what, a["GUEST-WAITING"].message)
        eq((g["changes"][0]["runnable"], a["GUEST-WAITING"].evidence["changes"][0]["runnable"]), (None, "not known: " + why), what)
    cache({7003: E2E})
    eq(al([7003], path=os.path.join(cdir, "nowhere.json"))[1], [("GUEST-WAITING", "warn")], "a cache path that is not there: not known")
    eq(al([{"pr": 7003}], since=None)[1], [], "no time on record for the commit: the arm's result is not claimed for it, nothing is said (as before)")

    class Raises:
        calls = []

        def plan(self, files, pr, head, base, **kw):
            Raises.calls.append((list(files), pr, head, base, kw))
            raise RuntimeError("boom")

        def why_nothing(self, notes):
            return "x"

        def load_is_doc(self, rr):
            raise OSError("no")
    real = W._PLANNER[0]
    try:
        W._PLANNER[0] = Raises()
        a, ids_, g = al([7003])
        eq((ids_, g["changes"][0]["runnable"], g["changes"][0]["why"]), ([("GUEST-WAITING", "warn")], None, "the planner failed (RuntimeError)"), "plan() raising: not known, the warning stands")
        assert UNK in a["GUEST-WAITING"].message
        files, pr, head, base, kw = Raises.calls[-1]
        eq((files, pr, head, base, kw), (E2E, 7003, sha(7003), "0" * 40, {"arm": None, "gated": None, "test_tree": None, "is_doc": None}),
           "plan() is given the files, the number, the commit, a base of 40 zeros (a placeholder, so the rows that need a base still count), and no arm result, gated read or file tree")
        W._PLANNER[0] = None
        a, ids_, g = al([7003])
        eq((ids_, g["changes"][0]["why"]), ([("GUEST-WAITING", "warn")], "the planner could not be loaded"), "a planner that cannot be loaded: not known, and the watchdog goes on")
    finally:
        W._PLANNER[0] = real
    # kind (i) is untouched: no arm result, whatever the cache says of its files
    cache({7001: E2E, 7003: E2E})
    a, ids_, g = al([7001])
    eq(ids_, [("GUEST-WAITING", "warn")], "armed, no standard checks: (i) is raised although nothing of it is runnable (its standard checks are still owed)")
    assert "runnable" not in [c for c in g["changes"] if c["pr"] == 7001][0] and "runnable" not in a["GUEST-WAITING"].evidence["changes"][0]
    # the info line follows the same quiet conditions and the same two hours
    for what, ch in (("a draft", {"pr": 7003, "draft": 1}), ("a hold label", {"pr": 7003, "labels": '["train", "hold"]'}), ("no train label", {"pr": 7003, "labels": "[]"})):
        eq(al([ch])[1], [], "%s with nothing runnable: no info line either" % what)
    eq(al([7003], hold_file={"7003"})[1], [], "held by rr/hold-int.txt: no info line")
    arm(7004, NOW - 3600)
    cache({7004: E2E})
    eq(al([7004])[1], [], "one hour after its checks: nothing said yet, of either kind")
    # a row of its own at the commit: neither line, and the cache is not even asked
    c = store([7003]); c.execute("INSERT INTO rows (tag, pr, sha8, state) VALUES (?,?,?,?)", ("gfe7003-file-%s-j" % sha(7003)[:8], 7003, sha(7003)[:8], "ended"))
    g = W.guest_waiting_facts(c, NOW, ha, cpath)
    assert "runnable" not in g["changes"][0] and W.rule_guest_waiting(dict(healthy(guest_waiting=g), now=NOW)) == []
    # all three outcomes and kind (i) together: one warning, one info line
    for pr in (7010, 7011, 7012):
        arm(pr)
    cache({7010: RUN, 7011: E2E, 7001: E2E})
    a, ids_, g = al([7001, 7010, 7011, 7012])
    eq(ids_, [("GUEST-WAITING", "warn"), ("GUEST-NOTHING-RUNNABLE", "info")])
    eq([(x["pr"], x["which"], x.get("runnable", "-")[:9]) for x in a["GUEST-WAITING"].evidence["changes"]], [(7001, "i", "-"), (7010, "ii", "yes"), (7012, "ii", "not known")])
    eq([x["pr"] for x in a["GUEST-NOTHING-RUNNABLE"].evidence["changes"]], [7011])
    assert a["GUEST-WAITING"].message.startswith("3 guest change(s)") and "#7011" not in a["GUEST-WAITING"].message and a["GUEST-WAITING"].message.count(UNK) == 1
    arm(7013)
    cache({7010: RUN, 7011: E2E, 7001: E2E, 7013: ["scripts/x.sh"]})
    a, ids_, g = al([7001, 7010, 7011, 7012, 7013])
    eq([(x["pr"], x.get("runnable", "-")[:9]) for x in a["GUEST-WAITING"].evidence["changes"]], [(7001, "-"), (7010, "yes"), (7012, "not known"), (7013, "no: no ro")], "all four kinds of warning in one alert")
    assert a["GUEST-WAITING"].message.count("For ") == 3 and [x["pr"] for x in a["GUEST-NOTHING-RUNNABLE"].evidence["changes"]] == [7011]
    # the info line's cap on names
    many = list(range(7100, 7109))
    for pr in many:
        arm(pr)
    cache({pr: E2E for pr in many})
    a, ids_, g = al(many)
    eq(ids_, [("GUEST-NOTHING-RUNNABLE", "info")])
    m = a["GUEST-NOTHING-RUNNABLE"].message
    assert m.startswith("9 guest change(s) have had their standard checks") and "#7105 (" in m and "#7106" not in m and " and 3 more. Their standard checks" in m, m
    eq(len(a["GUEST-NOTHING-RUNNABLE"].evidence["changes"]), 9, "the evidence keeps them all")
    # the cache is parsed again only when the file changes
    first = W.pr_changes(cpath)
    assert first is W.pr_changes(cpath) and sorted(first["p"]) == [str(x) for x in many]
    cache({7003: RUN})
    assert sorted(W.pr_changes(cpath)["p"]) == ["7003"], "a changed file is read again"
    eq(W.pr_changes(os.path.join(cdir, "nowhere.json")), None)
    eq(W.PR_CHANGES, os.path.join(STATE, "pr-changes.json"), "the default is the page's cache in the state folder (the temp one here)")
    # no GitHub: the planner's own GitHub command does not exist here, and no command of any kind is run for this fact
    GR = W._planner()
    assert GR is not None and not os.path.exists(GR.GH) and GR.GH == os.environ["TRAIN_GH"]
    ran = []
    keep_w, keep_g = W.subprocess.run, GR.subprocess.run

    def spy(*a_, **k):
        ran.append(a_[0] if a_ else k)
        raise AssertionError("a command was run")
    W.subprocess.run = GR.subprocess.run = spy
    try:
        cache({7003: RUN, 7011: E2E})
        eq(al([7003, 7011, 7012])[1], [("GUEST-WAITING", "warn"), ("GUEST-NOTHING-RUNNABLE", "info")])
    finally:
        W.subprocess.run, GR.subprocess.run = keep_w, keep_g
    eq(ran, [], "the facts and the rule run no command: no GitHub, no git, nothing")
    src = open(os.path.join(REPO, "train", "bin", "watchdog.py")).read()
    body = src[src.index("def guest_runnable("):src.index("def rule_guest_waiting(")] + src[src.index("def pr_changes("):src.index("def _planner(")]
    assert "subprocess" not in body and "file_list" not in body and "gh" not in re.findall(r"[a-z_]+", body), "no GitHub read in the code of this fact"
    got = subprocess.run([sys.executable, "-B", "-c", "import sys, watchdog\np = watchdog._planner()\nprint(p is not None, 'live' in sys.modules, 'guests' in sys.modules)"],
                         capture_output=True, text=True, cwd=os.path.join(REPO, "train", "bin"), env=dict(os.environ))
    eq(got.stdout.strip(), "True False True", "the planner loads as a module from train/bin and does NOT load the status page")
    # through the rule list: both ids, each once; both held while the recorder is not writing
    cache({7003: RUN, 7011: E2E})
    g = W.guest_waiting_facts(store([7003, 7011]), NOW, ha, cpath)
    eq(sorted(x.id for x in W.evaluate(healthy(guest_waiting=g))[0] if x.id.startswith("GUEST")), ["GUEST-NOTHING-RUNNABLE", "GUEST-WAITING"])


@case
def a_guest_row_under_a_name_the_verdict_writer_cannot_find_is_said():
    # 9 Dec 2026, 05:52Z: lane 6 placed #86108's rows by hand as l5yk86108r/g/c. Lane 9's guest verdict writer finds a
    # guest's runs only by name; those rows would never have been shown to the guest. The controller caught it by eye.
    import sqlite3 as sq
    ha = tempfile.mkdtemp(prefix="wd-guest-arm-")
    HEADS = {86108: "1a39d35d" + "1" * 32, 86105: "108af324" + "2" * 32, 15000: "aaaaaaaa" + "3" * 32, 16110: "dddddddd" + "4" * 32}

    def facts(rows, changes=((86108, "guest-contributor-SampleCompany", "OPEN"), (86105, "guest-contributor-SampleCompany", "OPEN"), (15000, "demo-maintainer", "OPEN"))):
        c = sq.connect(":memory:")
        c.executescript(T._TABLES)
        for pr, author, state in changes:
            c.execute("INSERT INTO changes (pr, head, base, draft, state, labels, author, head_since) VALUES (?,?,?,?,?,?,?,?)", (pr, HEADS[pr], "main", 0, state, '["train"]', author, NOW - 600))
        for tag, pr in rows:
            sha8 = tag.rsplit("-", 2)[-2]
            c.execute("INSERT INTO rows (tag, pr, sha8, state) VALUES (?,?,?,?)", (tag, pr, sha8, "running"))
        return W.guest_waiting_facts(c, NOW, ha, os.path.join(ha, "no-cache.json"))

    def al(rows, **kw):
        g = facts(rows, **kw)
        a = W.rule_guest_row_unseen(dict(healthy(guest_waiting=g), now=NOW))
        return a, {ch["pr"]: ch["unseen"] for ch in g["changes"]}
    # 17 Dec 2026: the check takes the writer's OWN rule (guests.row_seen: by the commit; the change number a second key). The
    # 9 Dec letters-only form called every auto-one row of a guest change unseen (l6one87221, l6one87234): the writer found them.
    a, un = al([("yk86105r-1a39d35d-j", 86108)])
    eq([(x.id, x.severity) for x in a], [("GUEST-ROW-UNSEEN", "warn")], "yk86105r at #86108's commit: another change's number in the name: ONE warning")
    eq(a[0].evidence, {"changes": [{"pr": 86108, "head": "1a39d35d", "tags": ["yk86105r-1a39d35d-j"]}]})
    eq(a[0].message, "1 guest change(s) have test runs under a name the guest's verdict does not show: #86108 at 1a39d35d: yk86105r-1a39d35d-j. These runs will not appear in the guest's verdict: "
       "the verdict writer finds a guest's runs by the commit (a letter, then letters, digits or dashes, -<commit>-<slot>) and by the change number, which the name must hold "
       "(not inside a longer number) or hold no number as long as. Re-place them under a name of that form.")
    for tag, pr in (("yk86108g-1a39d35d-j", 86108), ("gated86108-1a39d35d-t", 86108), ("gcb86108-1a39d35d-1c", 86108), ("gcb86108b-1a39d35d-k", 86108), ("glk86108-1a39d35d-k", 86108),
                    ("cover86108g1594-1a39d35d-f", 86108), ("a86105tls-108af324-4", 86105), ("a86105r-108af324-1c", 86105),
                    ("l5yk86108r-1a39d35d-j", 86108), ("l6one86108-1a39d35d-o", 86108), ("gfe86108-file-1a39d35d-b", 86108), ("yk86108-r-1a39d35d-j", 86108),
                    ("gatedef-1a39d35d-t", None), ("l6one86105-108af324-o", 86105)):
        eq(al([(tag, pr)])[0], [], "%s for #%s is a name the writer finds: nothing said" % (tag, pr))
    for tag, pr, why in (("yk86105r-1a39d35d-j", 86108, "another change's number"), ("YK86108r-1a39d35d-j", 86108, "capital letters"),
                         ("yk861080r-1a39d35d-j", 86108, "a longer number"), ("6yk86108r-1a39d35d-j", 86108, "a digit first")):
        eq(al([(tag, pr)])[1][86108], [tag], "a name the writer does NOT find (%s): %s" % (why, tag))
    eq(al([("yk86105r-da143157-j", 86108), ("l9unionc86105-f31adb87-2b", 86108)])[0], [], "a row of the change at ANOTHER commit (a base, a merged result) is not counted")
    eq(al([("YK15000r-aaaaaaaa-j", 15000)])[0], [], "a change of the fleet's own is not looked at")
    a, un = al([("gatedef-108af324-t", None), ("YK86108r-108af324-j", None), ("yk86105r-108af324-j", 86108)])
    eq((un[86105], un[86108]), (["YK86108r-108af324-j"], []), "a row at ANOTHER guest's present commit: one the store gives to no change is that guest's alone (gatedef holds no number: found); one of this change there is at another commit, not counted")
    eq(al([("yk86105r-1a39d35d-j", 86108)], changes=((86108, "guest-contributor-SampleCompany", "MERGED"),))[0], [], "a guest change that is no longer open is not looked at")
    eq(al([("yk86105r-1a39d35d-j", 15000)])[0], [], "a row at the guest's commit that the store gives to ANOTHER change is not charged to the guest")
    a, un = al([("yk86105%s-1a39d35d-j" % x, 86108) for x in "abcdefghi"] + [("yk86108r-108af324-j", 86105)])
    eq(len(a), 1, "two changes: one alert")
    assert a[0].message.startswith("2 guest change(s)") and "#86105 at 108af324: yk86108r-108af324-j; #86108 at 1a39d35d: " in a[0].message and " and 3 more" in a[0].message and "yk86105g-" not in a[0].message, a[0].message
    eq(len(a[0].evidence["changes"][1]["tags"]), 9, "at most six names for a change are printed; the evidence keeps them all")
    # the three real rows of 17 Dec, at their changes' commits: nothing said now (red on the 9 Dec rule)
    HEADS[87234], HEADS[87221] = "8356e646" + "5" * 32, "4c907511" + "6" * 32
    a, un = al([("l6one87234-8356e646-o", 87234), ("l6one87221-4c907511-t", 87221), ("l6pa87221-4c907511-x", 87221)],
               changes=((87234, "guest-contributor-SampleCompany", "OPEN"), (87221, "guest-contributor-SampleCompany", "OPEN")))
    eq((a, un), ([], {87234: [], 87221: []}), "l6one87234-8356e646-o, l6one87221-4c907511-t, l6pa87221-4c907511-x: the writer finds them, nothing said")
    eq(W.rule_guest_row_unseen(healthy(guest_waiting=None)), []); eq(W.rule_guest_row_unseen(healthy()), [])
    assert [x for x in W.RULES if x[0] is W.rule_guest_row_unseen] == [(W.rule_guest_row_unseen, "GUEST-ROW-UNSEEN", True)], "the rule is in the list the watchdog runs, over the store's tables"
    src = open(os.path.join(REPO, "train", "bin", "watchdog.py")).read()
    assert src.count("GU.row_seen(") == 1 and "[a-z]+%d" not in src, "the pattern is the library's one copy, not written again here"


# ------------------------------------------------------------ release rows at the wrong class (XO order, 9 Dec)

REL_TXT = "# class-release.txt (lane 6's rr file, 9 Dec): numbers and tag: stems; # comments cut\n86080  # #86080\ntag:l4tls86080  # #86080 scoped tl\ntag:l4nm  # L4 NAS MFA switch\n16100\n"


@case
def release_lines_read_numbers_and_stems_as_the_picker():
    eq(W.release_lines(REL_TXT), ({"86080", "16100"}, ["l4tls86080", "l4nm"]), "release lines")
    eq(W.release_lines("# 86080\n   \ntag:\nx 1\n"), (set(), []), "comments, blanks, an empty stem, a word")


@case
def picker_release_follows_the_picker_lookup():
    n, s = W.release_lines(REL_TXT)
    for hint, want in (("l4x #86080", True), ("l4x 16100 more", True), ("l4tls86080-a #0", True), ("cover l4nmg #39", True),
                       ("l4tl86080 #0", False), ("l4abg #39", False), ("x #85000 86080", False), ("xl4nm #1", False)):
        eq(W.picker_release(hint, n, s), want, hint)


@case
def release_miss_names_each_mechanical_case_and_nothing_else():
    n, s = W.release_lines(REL_TXT)
    eq(W.release_miss("l4x #86080", n, s, "39"), None, "matched by the picker: no miss")
    assert "where the picker does not read it" in W.release_miss("x #85000 #86080", n, s, "39"), "a release #NNNN after the first"
    eq(W.release_miss("x #86080 #85000", n, s, "39"), None, "the first #NNNN is the release change: the picker matches it")
    eq(W.release_miss("l6tls16100 #0", n, s, "39"), None, "a release number inside a row name proves nothing (observer 10 Dec)")
    eq(W.release_miss("x #85000 86080", n, s, "39"), None, "a bare number is not a #NNNN")
    eq(W.release_miss("l4tl86080x #0", n, s, "39"), None, "a stem's number inside another row name: no longer a case")
    eq(W.release_miss("l4tl86081 #0", n, s, "39"), None, "a near number is not a match")
    n2, s2 = W.release_lines("tag:l4tls86091\n")
    eq(W.release_miss("l4tl86091 #0", n2, s2, "39"), None, "a stem's number alone: not a case")
    eq(W.release_miss("l4tls86091g #0", n2, s2, "39"), None, "starts with the stem: the picker matches it")
    assert "names release #39" in W.release_miss("l4abg #39", n, s, "39"), "today's l4abg"
    eq(W.release_miss("l4abg #39", n, s, None), None, "no release number known: that case is not judged")
    eq(W.release_miss("l4abg #40", n, s, "39"), None, "another number")
    eq(W.release_miss("l4ab #0", n, s, "39"), None, "a stem family alone (l4ab vs l4nm) is not matched: lane 6 says it cannot be")
    # tonight's five warnings (02:13-02:55 AEDT 10 Dec), against the live list's numbers and stems that made them
    n3, s3 = W.release_lines("86118\ntag:cover86118g1594\ntag:l5tls85546\n")
    for h in ("queue-X-gaterow.sh 523469a701418f5caa9c58639cc9ef1edf8f521f cover84984g1594 scripts/governance-check.sh #84984",
              "l5r85546 #85546",
              "queue-X-gaterow.sh 84c2060f952b275ce579eeb7807d9104e9992602 cover85518g1594 scripts/governance-check.sh #85518",
              "queue-X-gaterow.sh 0eea9a88c671f7ca034bae8c848915b4068e3346 cover85855g1594 scripts/governance-check.sh #85855",
              "queue-X-gaterow.sh a54ae94194de1c5eefb926306ee725450a2800d7 cover85084g1594 scripts/governance-check.sh #85084"):
        eq(W.release_miss(h, n3, s3, "39"), None, "tonight's false warning: " + h[:60])
    # and the real ones are still release rows: the exact stem, and the change number as the first #NNNN
    assert W.picker_release("queue-X-gaterow.sh abc cover86118g1594 scripts/x.sh #86118", n3, s3)
    assert W.picker_release("l5tls85546 #85546", n3, s3) and W.picker_release("l9x #86118", n3, s3)


@case
def a_release_change_conflicting_with_its_base_pages_at_once():
    # Observer 10 Dec: #86124 (the 39 critical path) sat CONFLICTING from 18:58Z for 50 min unseen.
    import json as _j
    d = tempfile.mkdtemp(prefix="wd-rc-")
    try:
        pth = os.path.join(d, "latest.jsonl")
        recs = [{"pr": 86124, "head": "19a7dfac", "owner": "L4", "base": "main", "stage": "CONFLICT", "mergeable": "CONFLICTING"},
                {"pr": 86126, "head": "aaaaaaaa", "owner": "L4", "base": "main", "stage": "TESTING", "mergeable": "MERGEABLE"},
                {"pr": 15000, "head": "bbbbbbbb", "owner": "L1", "base": "main", "stage": "CONFLICT", "mergeable": "CONFLICTING"},
                {"pr": 86118, "head": "cccccccc", "owner": "L5", "base": "main", "stage": "HELD", "mergeable": "CONFLICTING"},
                {"pr": 86139, "head": "dddddddd", "owner": "L3", "base": "main", "stage": "CONFLICT"}]
        open(pth, "w").write(_j.dumps({"t": NOW - 120}) + "\n" + "\n".join(_j.dumps(r) for r in recs) + "\n")
        rel = "86124  # 39\n86126\ntag:l5aob86118\ntag:gated86139b\n"
        r = W.release_conflict_facts(NOW, path=pth, release_text=rel)
        eq([h["pr"] for h in r["hits"]], [86118, 86124, 86139], "by number (86124), by a stem's PR (l5aob86118 held but CONFLICTING; gated86139b, stage CONFLICT with no mergeable field); 15000 is not a release PR; 86126 is clean")
        eq(r["age"], 120, "the file's age")
        eq(W.release_conflict_facts(NOW, path=pth, release_text="86126\n")["hits"], [], "a clean release PR: nothing")
        eq(W.release_conflict_facts(NOW, path=pth, release_text="")["hits"], [], "a conflicting PR not in the release: nothing")
        old = [dict(recs[4])]
        open(pth, "w").write(_j.dumps({"t": NOW}) + "\n" + _j.dumps(old[0]) + "\n")
        eq([h["pr"] for h in W.release_conflict_facts(NOW, path=pth, release_text="tag:gated86139b\n")["hits"]], [86139],
           "an older file without mergeable: stage CONFLICT counts")
        eq(W.release_conflict_facts(NOW, path=os.path.join(d, "none"), release_text="1\n")["unread"] is not None, True, "no file: said, no hits")
    finally:
        shutil.rmtree(d)
    hit = {"hits": [{"pr": 86124, "head": "19a7dfac", "owner": "L4", "base": "main", "stage": "CONFLICT"}], "age": 60, "unread": None}
    f = healthy(release_conflict=hit, held={"release-conflict:86124": 3000}, main_moved_by={86124: "#86073 merged into main as af0e9a79 at 18:57:40Z"})
    a = W.rule_release_pr_conflict(f)
    eq([(x.id, x.severity) for x in a], [("RELEASE-PR-CONFLICT #86124", "page")], "a page at once")
    for want in ("#86124", "L4", "19a7dfac", "50 min", "#86073 merged into main as af0e9a79", "rebases"):
        assert want in a[0].message, (want, a[0].message)
    eq(W.rule_release_pr_conflict(healthy(release_conflict={"hits": [], "age": 60, "unread": None})), [], "no hits: nothing")
    eq(W.rule_release_pr_conflict(healthy()), [], "no facts: nothing")
    c = W.conditions(healthy(release_conflict=hit))
    eq(c.get("release-conflict:86124"), "19a7dfac", "timed per PR and head")
    log = "18:50:01Z AUTOMERGED #86070 aaaaaaaa -> main 11111111 (tree)\n18:57:40Z AUTOMERGED #86073 bbbbbbbb -> main af0e9a79 (tree)\n19:30:00Z AUTOMERGED #86080 cccccccc -> main 22222222\n"
    t = calendar.timegm(time.strptime("2026-12-09T19:00:00Z", "%Y-%m-%dT%H:%M:%SZ"))
    eq(W.main_merges_before(t, log), "#86073 merged into main as af0e9a79 at 18:57:40Z", "the last main merge at or before the first sight")
    eq(W.main_merges_before(t, "18:00:00Z AUTOMERGED #1 a -> integration/x 33333333\n"), None, "integration merges do not count")
    # observer ruling 10 Dec: 39 content pages; an L6 front warns
    txt = ("86124  # 39 IN\ntag:l4nb86124  # L4 NAS drive MFA\ntag:l2gp  # L2 Entra group picker (...) frontend\n"
           "tag:l6tl85927  # L6 front (XO minute 14:21:30Z, chain head #85927)\ntag:l5tls85546  # L6 front (chain head)\n"
           "85546  # 39 IN as content too\ntag:cover86118g1594\n")
    eq(W.release_kinds(txt), {86124: "content", 85927: "front", 85546: "content", 86118: "content"},
       "numbers and stems; 'L6 front' marks a front, 'frontend' does not; content wins over front; a stem without digits names no PR")
    fr = {"hits": [{"pr": 85927, "head": "93d73839", "owner": "unowned", "base": "main", "stage": "CONFLICT", "kind": "front"}], "age": 60, "unread": None}
    a = W.rule_release_pr_conflict(healthy(release_conflict=fr, held={"release-conflict:85927": 600}, main_moved_by={85927: "x"}))
    eq([(x.id, x.severity) for x in a], [("RELEASE-PR-CONFLICT #85927", "warn")], "a conflicting FRONT warns, never pages")
    assert "FRONTED" in a[0].message, a[0].message
    ct = {"hits": [dict(fr["hits"][0], pr=86124, kind="content")], "age": 60, "unread": None}
    eq([x.severity for x in W.rule_release_pr_conflict(healthy(release_conflict=ct, held={}, main_moved_by={86124: "x"}))], ["page"], "39 content pages")
    assert "rule_release_pr_conflict" in [r.__name__ for r, _, _ in W.RULES]


@case
def the_live_sign_list_going_stale_is_a_warning():
    # XO 10 Dec: the skip-signed-head check reads L9's live-signs.tsv; over 600 s old it counts as unknown.
    ids = lambda h: [(a.id, a.severity) for a in W.rule_live_signs_stale(healthy(live_signs=h))]
    eq(ids({"written": NOW - 120, "state": "ok"}), [], "written 2 min ago")
    eq(ids({"written": NOW - 600, "state": "ok"}), [], "exactly 600 s: not over")
    eq(ids({"written": NOW - 601, "state": "ok"}), [("LIVE-SIGNS-STALE", "warn")], "over 600 s: a warning")
    eq(ids({"written": None, "state": "unreadable"}), [("LIVE-SIGNS-STALE", "warn")], "an unreadable header")
    eq(ids({"written": None, "state": "absent"}), [], "no file: silent")
    eq(ids(None), [], "no facts: silent")
    m = W.rule_live_signs_stale(healthy(live_signs={"written": NOW - 1800, "state": "ok"}))[0].message
    for want in ("30 min", "lane 9", "signed"):
        assert want in m, (want, m)
    d = tempfile.mkdtemp(prefix="wd-ls-")
    try:
        pth = os.path.join(d, "live-signs.tsv")
        open(pth, "w").write("# written 1796842645 2026-12-09T18:57:25Z open=346\n86119\t" + "d" * 40 + "\tmain\t1796841592\n")
        eq(W.live_signs_facts(pth), {"written": 1796842645, "state": "ok"}, "the live header form")
        open(pth, "w").write("86119\tx\n")
        eq(W.live_signs_facts(pth)["state"], "unreadable", "no header")
        eq(W.live_signs_facts(os.path.join(d, "none"))["state"], "absent", "no file")
    finally:
        shutil.rmtree(d)
    assert "rule_live_signs_stale" in [r.__name__ for r, _, _ in W.RULES]
    # its writer's timer (every 2 min): stopped over 6 min, or a failed pass (exit 2 under 50 open PRs), is said
    eq([t[3] for t in W.TIMERS if t[0] == "l9-live-signs.timer"], [120], "listed, every 2 minutes")
    T2 = lambda **kw: dict({"load": "loaded", "active": "active", "last": NOW - 60}, **kw)
    S2 = lambda **kw: dict({"load": "loaded", "active": "inactive", "last": None, "result": "success", "status": "0"}, **kw)
    tids = lambda f: sorted((a.id, a.severity) for a in W.rule_timers(healthy(timers=f)))
    eq(tids({"l9-live-signs.timer": T2(), "l9-live-signs.service": S2()}), [], "fired a minute ago, pass ok")
    eq(tids({"l9-live-signs.timer": T2(last=NOW - 361)}), [("TIMER-STOPPED l9-live-signs.timer", "warn")], "silent over 3 periods")
    # 24 Dec 2026: the draft filler was active and never fired after a reboot, for eight hours, and nothing said so
    eq(tids({"train-autoone-filldrafts.timer": T2(last=None)}), [("TIMER-STOPPED train-autoone-filldrafts.timer", "warn")], "the filler never fired since the boot")
    eq(tids({"train-autoone-filldrafts.timer": T2(last=NOW - 900)}), [], "a 15-minute pass of the filler is not a fault")
    eq(tids({"train-pairwatch.timer": T2(last=NOW - 901)}), [("TIMER-STOPPED train-pairwatch.timer", "warn")], "the pair watch silent over 3 periods")
    eq(tids({"l9-live-signs.timer": T2(), "l9-live-signs.service": S2(result="exit-code", status="2")}),
       [("TIMER-RUN-FAILED l9-live-signs.timer", "warn")], "a pass that exits 2 (under 50 open PRs) is said")


@case
def the_pr_head_cache_going_stale_is_a_warning():
    # L6 10 Dec 16:45Z: l6-headcache writes rr/pr-heads.tsv every minute; coversplit reads it, and falls back to ls-remote.
    ids = lambda h: [(a.id, a.severity) for a in W.rule_headcache_stale(healthy(headcache=h))]
    eq(ids({"written": NOW - 60, "n": 351, "state": "ok"}), [], "written a minute ago")
    eq(ids({"written": NOW - 300, "n": 351, "state": "ok"}), [], "exactly five minutes: not over")
    eq(ids({"written": NOW - 301, "n": 351, "state": "ok"}), [("HEADCACHE-STALE", "warn")], "over five minutes: a warning")
    eq(ids({"written": None, "n": None, "state": "unreadable"}), [("HEADCACHE-STALE", "warn")], "a first line it cannot read")
    eq(ids({"written": None, "n": None, "state": "absent"}), [], "no cache file: not deployed, silent")
    eq(ids(None), [], "facts absent: silent")
    m = W.rule_headcache_stale(healthy(headcache={"written": NOW - 1500, "n": 351, "state": "ok"}))[0].message
    for want in ("25 min", "train-headcache", "ls-remote", "Lane 6"):
        assert want in m, (want, m)
    d = tempfile.mkdtemp(prefix="wd-hc-")
    try:
        pth = os.path.join(d, "pr-heads.tsv")
        open(pth, "w").write("# written 1796834700 2026-12-09T16:45:00Z n=351\n86167\t" + "9" * 40 + "\n")
        eq(W.headcache_facts(pth), {"written": 1796834700, "n": 351, "state": "ok"}, "the live header form")
        open(pth, "w").write("# written 1796834700\n")
        eq(W.headcache_facts(pth), {"written": 1796834700, "n": None, "state": "ok"}, "no count")
        open(pth, "w").write("86167\tabc\n")
        eq(W.headcache_facts(pth)["state"], "unreadable", "no header")
        eq(W.headcache_facts(os.path.join(d, "none.tsv"))["state"], "absent", "no file")
    finally:
        shutil.rmtree(d)
    assert "rule_headcache_stale" in [r.__name__ for r, _, _ in W.RULES]


@case
def release_class_facts_wait_alive_and_class_bounds():
    T0 = NOW
    w = [("l4abg #39", 5, T0 - 3300, T0 - 10),            # 55 min at class 5, asking: the 9 Dec case
         ("l4abg2 #39", 5, T0 - 599, T0 - 10),            # under ten minutes
         ("l4abg3 #39", 5, T0 - 3300, T0 - 301),          # stopped asking
         ("l4abg4 #39", 1, T0 - 3300, T0 - 10),           # already class 1
         ("u9 #39", 0, T0 - 3300, T0 - 10),               # union class
         ("l6tls16100 #0", 2, T0 - 900, T0 - 5),          # class 2, number in the name: not a case since 10 Dec
         ("x #0 #86100", 2, T0 - 900, T0 - 5)]            # class 2, the release #NNNN after the first
    d = W.release_class_facts(T0, waiters=w, release_text=REL_TXT, release="39")
    eq([h["hint"] for h in d["hits"]], ["l4abg #39", "x #0 #86100"], "hits, longest wait first")
    eq((d["hits"][0]["cls"], d["hits"][0]["waited"]), (5, 3300), "class and wait")
    d2 = W.release_class_facts(T0, waiters=[w[0]], release_text=REL_TXT, release="39")
    eq(W.rule_release_wrong_class(healthy(release_class=d2))[0].id, "RELEASE-ROW-WRONG-CLASS", "the rule")
    eq(W.rule_release_wrong_class(healthy(release_class=d2))[0].severity, "warn", "a warning, never a page")
    eq(W.rule_release_wrong_class(healthy(release_class={"hits": [], "unread": None})), [], "nothing to say")
    eq(W.rule_release_wrong_class(healthy()), [], "facts absent: nothing")
    a = W.rule_release_wrong_class(healthy(release_class=W.release_class_facts(T0, waiters=w * 2, release_text=REL_TXT, release="39")))[0]
    assert "and 0 more" not in a.message and "4 release row" in a.message, a.message
    names = [r.__name__ for r, _, _ in W.RULES]
    assert "rule_release_wrong_class" in names, names


@case
def release_class_facts_unreadable_file_says_so():
    import os as _os
    keep = W.CLASS_RELEASE
    try:
        W.CLASS_RELEASE = _os.path.join(TMP, "no-such-class-release.txt")
        d = W.release_class_facts(NOW, waiters=[])
        eq((d["hits"], d["unread"] is not None), ([], True), "unread")
    finally:
        W.CLASS_RELEASE = keep


# ------------------------------------------------------------ a not-launched row asked for again (the observer, 9 Dec)

@case
def row_not_launched_but_waiting_again_at_the_picker_is_a_warning_not_a_page():
    o = lambda tag: {"tag": tag, "pr": "-", "head": tag[-8:], "cls": "a release row at a fixed commit", "why": "error",
                     "said": "error", "n": 1, "t": NOW - 300, "text": "slotpick: WAIT: head is x", "page": True}
    pl = {"bad": 0, "bad_first": None, "counts": {}, "notdue": [], "open": [o("l2ssoca-d5126bb3"), o("l2ssocr-3692f8fa")],
          "old": [], "last_write": NOW - 60, "store_rows_24h": 0}
    a = {x.id: x for x in W.rule_row_not_launched(healthy(placements=pl, waiting_stems={"l2ssoca", "l1tls86087"}))}
    eq((a["ROW-NOT-LAUNCHED l2ssoca-d5126bb3"].severity, a["ROW-NOT-LAUNCHED l2ssocr-3692f8fa"].severity), ("warn", "page"),
       "the stem waiting at the picker: a warning; the one with nothing waiting stays a page")
    assert "waiting at the slot picker" in a["ROW-NOT-LAUNCHED l2ssoca-d5126bb3"].message
    a = {x.id: x.severity for x in W.rule_row_not_launched(healthy(placements=pl, waiting_stems=None))}
    eq(a, {"ROW-NOT-LAUNCHED l2ssoca-d5126bb3": "page", "ROW-NOT-LAUNCHED l2ssocr-3692f8fa": "page"}, "the list unread: pages, as before")
    a = {x.id: x.severity for x in W.rule_row_not_launched(healthy(placements=pl, waiting_stems={"l2ssoc", "l2ssoca-d5126bb3"}))}
    eq(set(a.values()), {"page"}, "a stem matches only whole: a shorter word or the full tag is not the stem")
    p = os.path.join(TMP, "waiters-rnp.tsv")
    open(p, "w").write("l2ssoca -|1023211\t1\t1\t1\t1\t0\tx\nqueue-X-gaterow.sh f6604c0b gst86099g1e28 s |853453\t5\t1\t1\t1\t0\tx\n\n")
    eq(W.waiting_stems(p), {"l2ssoca", "queue-X-gaterow.sh"}); eq(W.waiting_stems(p + ".none"), None)


@case
def a_stem_the_picker_just_gave_a_slot_counts_as_put_back():
    # #84992, 10 Dec 2026: l2tl84992o left the waiter list when picked at 13:03:25Z, LAUNCHED at 13:03:37Z; in between it
    # paged "nobody has put them back" for one watchdog run.
    p = os.path.join(TMP, "answers-pk.log")
    open(p, "w").write(f"{NOW - 30} l2tl84992o #84992 check-tests-lane 2\n"
                       f"{NOW - 20} l6tl86195z #86195 check-tests-lane WAIT-UNLOCKED:\n"
                       f"{NOW - 900} l3old #1 check-tests-lane 1\n"
                       f"{NOW - 10} queue-X-gated-nx.sh 5dcb 15329gd992  gated WAIT-UNLOCKED:\n"
                       "junk line\n\n")
    eq(W.picked_stems(NOW, p), {"l2tl84992o"}, "a slot answer in the window only: not a WAIT, not an old pick, not junk")
    eq(W.picked_stems(NOW, p + ".none"), set(), "the log unread: nothing counts as picked")
    eq(W.picked_stems(NOW, p, within=1000), {"l2tl84992o", "l3old"}, "the window is a parameter")
    o = {"tag": "l2tl84992o-f9631de5", "pr": "84992", "head": "f9631de5", "cls": "the bottom of a stack", "why": "no-pick",
         "said": "no-pick", "n": 1, "t": NOW - 9400, "text": "WAIT-EXPIRED l2tl84992o f9631de5", "page": True}
    pl = {"bad": 0, "bad_first": None, "counts": {}, "notdue": [], "open": [o], "old": [], "last_write": NOW - 60, "store_rows_24h": 0}
    sev = lambda ws: {x.id: x.severity for x in W.rule_row_not_launched(healthy(placements=pl, waiting_stems=ws))}
    eq(sev(set() | W.picked_stems(NOW, p)), {"ROW-NOT-LAUNCHED #84992": "warn"}, "picked a moment ago: a warning, not a page")
    eq(sev(set()), {"ROW-NOT-LAUNCHED #84992": "page"}, "neither waiting nor just picked: still a page")


# ------------------------------------------------------------ REVIEW-VERDICT (optimiser 16 Dec 2026, observer's conditions)

H1, H2 = "a" * 40, "b" * 40


def _rv_files(verdicts=None, wait=None):
    d = tempfile.mkdtemp(prefix="rv-", dir=TMP)
    vp, wp = os.path.join(d, "review-verdicts.tsv"), os.path.join(d, "review-verdict-wait.tsv")
    if verdicts is not None:
        open(vp, "w").write(verdicts)
    if wait is not None:
        open(wp, "w").write(wait)
    return W.review_verdict_facts(vp, wp)


RV_HEADER = "# PR\thead40\tCLEAN|HIGH\tutc\tnote\n"
RV_GOOD = RV_HEADER + f"86903\t{H1}\tCLEAN\t2026-12-15T14:24:48Z\tseed\n86901\t{H2}\tHIGH\t2026-12-15T14:25:00Z\t\n"


def _rv_alerts(rv, heads):
    f = healthy(review_verdict=rv, open_heads=heads)
    return {a.id: a for a in W.rule_review_verdict_file(f) + W.rule_review_verdict_wait(f)}


@case
def review_verdict_quiet():
    eq(_rv_alerts(_rv_files(RV_GOOD, ""), {86903: H1}), {}, "healthy verdict file, empty wait list: nothing")
    eq(_rv_alerts(_rv_files(RV_GOOD, None), {86903: H1}), {}, "wait list absent: nothing")
    eq(_rv_alerts(_rv_files(None, None), {}), {}, "both absent: nothing (the signer reads an absent verdict file as empty)")
    w = f"86903\t{H1}\t2026-12-15T14:24:48Z\t{NOW - 899}\n"
    eq(_rv_alerts(_rv_files(RV_GOOD, w), {86903: H1}), {}, "waited 14 min 59 s: nothing")
    w = f"86903\t{H1}\t2026-12-15T14:24:48Z\t{NOW - 3600}\n"
    eq(_rv_alerts(_rv_files(RV_GOOD, w), {86903: H2}), {}, "an hour on the list but the head moved on: nothing")
    eq(_rv_alerts(_rv_files(RV_GOOD, w), {16900: H1}), {}, "an hour on the list but the PR is no longer open: nothing")


@case
def review_verdict_wait_pages_after_15_min():
    w = f"86903\t{H1}\t2026-12-15T14:24:48Z\t{NOW - 900}\n86901\t{H2}\t2026-12-15T14:30:00Z\t{NOW - 1500}\n"
    got = _rv_alerts(_rv_files(RV_HEADER, w), {86903: H1, 86901: H2})   # no verdict at either waiting head
    eq(sorted(got), ["REVIEW-VERDICT-WAIT #86901", "REVIEW-VERDICT-WAIT #86903"], "two PRs at 15 and 25 min: one page each")
    eq({k: a.severity for k, a in got.items()}, {k: "page" for k in got}, "pages, not warnings")
    assert "waited 25 min" in got["REVIEW-VERDICT-WAIT #86901"].message and "#86901" in got["REVIEW-VERDICT-WAIT #86901"].message, got
    f = healthy(review_verdict=_rv_files(RV_HEADER, w), open_heads=None)
    try:
        W.rule_review_verdict_wait(f)
        raise AssertionError("open heads unreadable must not pass silently")
    except RuntimeError:
        pass
    alerts, blind = W.evaluate(healthy(review_verdict=_rv_files(RV_HEADER, w), open_heads={86903: H1}))
    assert "REVIEW-VERDICT-WAIT #86903" in {a.id for a in alerts}, "registered in RULES"
    alerts, blind = W.evaluate(healthy(review_verdict=_rv_files(RV_HEADER, w), open_heads={86903: H1}, store_stale=True))
    assert "REVIEW-VERDICT-WAIT #" in blind and "REVIEW-VERDICT-WAIT #86903" not in {a.id for a in alerts}, "store stale: blind, not cleared"


@case
def review_verdict_high_at_the_head_is_not_a_wait():
    w = f"86894\t{H1}\t2026-12-15T14:32:22Z\t{NOW - 1200}\n"
    high = RV_HEADER + f"86894\t{H1}\tCLEAN\t2026-12-15T14:24:51Z\t\n86894\t{H1}\tHIGH\t2026-12-15T14:31:37Z\tfix x\n"
    eq(_rv_alerts(_rv_files(high, w), {86894: H1}), {}, "HIGH at the waiting head, 20 min: waits for its author, nothing")
    older = RV_HEADER + f"86894\t{H2}\tCLEAN\t2026-12-15T14:24:51Z\t\n"
    eq(sorted(_rv_alerts(_rv_files(older, w), {86894: H1})), ["REVIEW-VERDICT-WAIT #86894"],
       "only a CLEAN at an older head (L9 reads the delta), 20 min: pages")
    eq(sorted(_rv_alerts(_rv_files(RV_HEADER, w), {86894: H1})), ["REVIEW-VERDICT-WAIT #86894"], "no line for the PR at all, 20 min: pages")


@case
def review_verdict_wait_names_the_routed_reader():
    """24 Dec 2026 (the observer): the page names the reader the PR was routed to, from the last routing phrase in its hold file."""
    d = tempfile.mkdtemp(prefix="rvr-", dir=TMP)
    open(os.path.join(d, "HOLD-86903.txt"), "w").write("HOLD #86903 at x (L7 de words): kind b: Observer: YES (b); L8 files the reader line; lift on that line. L6.\n")
    open(os.path.join(d, "HOLD-86901.txt"), "w").write("HOLD #86901: kind a: L9 reads it, then the observer's YES. 17:01Z: carries on a reader line (L15).\n")
    open(os.path.join(d, "HOLD-86904.txt"), "w").write("HOLD #86904: needs a new head and her YES.\n")
    eq(W.review_reader(86903, d)[0], "L8", "'L8 files the reader line': L8 (L7 is the author, not the reader)")
    eq(W.review_reader(86901, d)[0], "L15", "the last routing phrase wins: L9 first, then a reader line (L15)")
    eq(W.review_reader(86904, d), ("L9", None), "a hold file that names no reader: L9 by default")
    eq(W.review_reader(86999, d), ("L9", None), "no hold file: L9 by default")
    w = f"86903\t{H1}\t2026-12-15T14:24:48Z\t{NOW - 1200}\n86999\t{H2}\t2026-12-15T14:24:48Z\t{NOW - 1200}\n"
    f = healthy(review_verdict=_rv_files(RV_HEADER, w), open_heads={86903: H1, 86999: H2}, rr_dir=d)
    got = {a.id: a for a in W.rule_review_verdict_wait(f)}
    m = got["REVIEW-VERDICT-WAIT #86903"].message
    assert "for L8's review verdict (routed in HOLD-86903.txt)" in m and "If L8 has been silent" in m and "L9" not in m, m
    eq(got["REVIEW-VERDICT-WAIT #86903"].evidence["reader"], "L8", "the reader is in the evidence too")
    assert "for L9's review verdict (no hold file names a reader" in got["REVIEW-VERDICT-WAIT #86999"].message, got
    shutil.rmtree(d)


@case
def review_verdict_wait_reader_from_paths():
    """24 Dec 2026 (the XO, the observer's direction): with no routing phrase, the reader comes from the change's paths
    (frontend only -> the other S23 lane; i18n, docs or tests only -> L7; anything deciding -> L9); a hold phrase wins,
    and "reader: L7" is a routing phrase."""
    d = tempfile.mkdtemp(prefix="rvp-", dir=TMP)
    ui, md = "frontend/lib/features/admin/admin_panel_screen.dart", ".claude/skills/ScreenStandard/Building.md"
    p = {"89183": {"head": "PR/s23-l18-b21-admin", "t": "fix(s23): L18 batch 21", "files": [ui, md], "nfiles": 2},
         "19189": {"head": "PR/s23-6-l15-w0573-text-button-icon", "t": "fix(ux)", "files": [ui, "frontend/test/x/s23_test.dart"], "nfiles": 2},
         "19068": {"head": "PR/ux-banners", "t": "fix(ux): banners (L16 batch 11)", "files": [ui], "nfiles": 1},
         "19300": {"head": "PR/chat-words", "t": "words", "files": ["chat/assets/i18n/en.json", "frontend/assets/i18n/de.json"], "nfiles": 2},
         "19180": {"head": "PR/api23", "t": "test(api_23)", "files": ["backend/crates/sample_project-api/tests/pr_x_tests.rs"], "nfiles": 1},
         "19301": {"head": "PR/s23-l18-x", "t": "x", "files": [ui, "backend/crates/sample_project-api/src/routes/users.rs"], "nfiles": 2},
         "19302": {"head": "PR/other", "t": "no lane", "b": "", "files": [ui], "nfiles": 1},
         "19303": {"head": "PR/s23-l16-y", "t": "y", "files": [ui], "nfiles": 3},
         "89304": {"head": "PR/s23-l18-z", "t": "z", "files": [ui], "nfiles": 1}}
    ch = {"at": NOW, "ok": NOW, "p": p}
    open(os.path.join(d, "HOLD-89304.txt"), "w").write("HOLD #89304: kind a. 19:27Z L6: reader: L9 (XO)\n")
    open(os.path.join(d, "HOLD-89305.txt"), "w").write("HOLD #89305: kind b. L6: reader: L8 (path default sweep)\n")
    eq(W.review_reader(89183, d, ch)[0], "L16", "frontend only (plus a skill .md), L18's branch: L16")
    eq(W.review_reader(19189, d, ch)[0], "L16", "frontend only (plus its test), L15's branch: L16")
    eq(W.review_reader(19068, d, ch)[0], "L18", "frontend only, L16 named in the title: L18")
    eq(W.review_reader(19300, d, ch)[0], "L7", "i18n only: L7")
    eq(W.review_reader(19180, d, ch)[0], "L9", "a backend test only: L9 (24 Dec: a server test can loosen a check)")
    eq(W.review_reader(19301, d, ch)[0], "L9", "a backend src file beside the screen: L9")
    eq(W.review_reader(19302, d, ch), ("L9", "by paths (frontend only, but no S23 author lane: L9)"), "no S23 author: L9")
    eq(W.review_reader(19303, d, ch), ("L9", None), "files not all known (2 of 3 named): L9 by default")
    eq(W.review_reader(89304, d, ch), ("L9", os.path.join(d, "HOLD-89304.txt")), "a hold's 'reader: L9' wins over paths")
    eq(W.review_reader(89305, d, ch)[0], "L8", "'reader: L8' in a hold routes")
    eq(W.review_reader(19999, d, ch), ("L9", None), "not in the cache, no hold: L9 by default")
    w = f"89183\t{H1}\t2026-12-15T14:24:48Z\t{NOW - 1200}\n19300\t{H2}\t2026-12-15T14:24:48Z\t{NOW - 1200}\n"
    f = healthy(review_verdict=_rv_files(RV_HEADER, w), open_heads={89183: H1, 19300: H2}, rr_dir=d, pr_changes_v=ch)
    got = {a.id: a for a in W.rule_review_verdict_wait(f)}
    m = got["REVIEW-VERDICT-WAIT #89183"].message
    assert "for L16's review verdict (no hold file names a reader, so by paths (frontend only, L18's change" in m, m
    assert "If L16 has been silent" in m, m
    m = got["REVIEW-VERDICT-WAIT #89300"].message
    assert "for L7's review verdict" in m and "L8 if L7 is silent" in m, m
    eq(got["REVIEW-VERDICT-WAIT #89183"].evidence["reader"], "L16", "the reader is in the evidence too")
    shutil.rmtree(d)


@case
def review_verdict_reader_backend_tests_are_code():
    """24 Dec 2026: a backend/ or tools/ test-only change pages L9; a Dart test-only change stays with L7."""
    eq(W._rv_path_kind("backend/crates/sample_project-api/tests/pr_x_tests.rs"), "code", "backend test: code")
    eq(W._rv_path_kind("tools/sampleci-ctl/tests/t.rs"), "code", "tools test: code")
    eq(W._rv_path_kind("chat/test/chat/a_test.dart"), "test", "chat Dart test: test")
    eq(W._rv_path_kind("frontend/test/b_test.dart"), "test", "frontend Dart test: test")
    eq(W._rv_path_kind("frontend/pubspec.yaml"), "code", "a dependency bump: code (L9)")
    eq(W._rv_path_kind("frontend/pubspec.lock"), "code", "the lock file: code (L9)")
    eq(W._rv_path_kind("frontend/web/index.html"), "code", "the web shell (CSP): code (L9)")
    eq(W._rv_path_kind("frontend/lib/ui/banner.dart"), "ui", "frontend UI stays ui")
    eq(W._rv_path_kind("docs/STATE.md"), "doc", "a docs .md: doc")
    eq(W._rv_path_kind("docs/gates/baseline.tsv"), "code", "a .tsv under docs/ (data a gate may read): code (L9)")
    eq(W._rv_path_kind("Documentation/x/data.json"), "code", "a .json under Documentation/: code (L9)")
    ch = {"p": {"16950": {"files": ["backend/crates/sample_project-api/tests/x_tests.rs"], "nfiles": 1},
                "16951": {"files": ["chat/test/chat/a_test.dart"], "nfiles": 1}}}
    eq(W.reader_by_paths(16950, ch)[0], "L9", "a backend test-only change pages L9")
    eq(W.reader_by_paths(16951, ch)[0], "L7", "a chat test-only change pages L7")


@case
def review_verdict_wait_s23_screen_fix_warns():
    """24 Dec 2026 (the observer via the XO and L6): an S23 screen-fix reader wait warns, never pages, unless it is on
    crit-prs.txt or its hold names CRIT."""
    d = tempfile.mkdtemp(prefix="rvs-", dir=TMP)
    ui = "frontend/lib/features/admin/x_screen.dart"
    open(os.path.join(d, "crit-prs.txt"), "w").write("# header\n86962 L12 44 CRIT package 4\n")
    open(os.path.join(d, "HOLD-86963.txt"), "w").write("HOLD #86963 (L16 screen): kind b; CRIT cure for a main red\n")
    ch = {"p": {"86960": {"head": "PR/s23-l18-b21", "t": "fix(s23): L18 batch", "files": [ui], "nfiles": 1},
                "86961": {"head": "PR/other", "t": "[S23] banner words", "files": [ui], "nfiles": 1},
                "86965": {"head": "PR/other", "t": "[S23] screen + chat", "files": [ui, "chat/lib/x.dart"], "nfiles": 2},
                "86966": {"head": "PR/s23-l16-q", "t": "q", "files": [ui], "nfiles": 3},
                "86962": {"head": "PR/s23-l16-y", "t": "y", "files": [ui], "nfiles": 1},
                "86963": {"head": "PR/s23-l16-z", "t": "z", "files": [ui], "nfiles": 1},
                "86964": {"head": "PR/chat-x", "t": "fix(chat): x", "files": ["chat/lib/x.dart"], "nfiles": 1}}}
    ns = (86960, 86961, 86962, 86963, 86964, 86965, 86966)
    w = "".join(f"{n}\t{H1}\t2026-12-15T14:24:48Z\t{NOW - 1800}\n" for n in ns)
    f = healthy(review_verdict=_rv_files(RV_HEADER, w), open_heads={n: H1 for n in ns},
                rr_dir=d, pr_changes_v=ch)
    got = {a.id: a.severity for a in W.rule_review_verdict_wait(f)}
    eq(got["REVIEW-VERDICT-WAIT #86960"], "warn", "S23 branch, frontend screens only: warn")
    eq(got["REVIEW-VERDICT-WAIT #86961"], "warn", "[S23 in the title: warn")
    eq(got["REVIEW-VERDICT-WAIT #86962"], "page", "S23 but on crit-prs.txt: page")
    eq(got["REVIEW-VERDICT-WAIT #86963"], "page", "S23 but its hold names CRIT: page")
    eq(got["REVIEW-VERDICT-WAIT #86964"], "page", "not S23: page")
    eq(got["REVIEW-VERDICT-WAIT #86965"], "page", "[S23 title but a chat/lib file decides something: page")
    eq(got["REVIEW-VERDICT-WAIT #86966"], "page", "S23 branch but the file list is not all known: page")
    shutil.rmtree(d)


@case
def review_verdict_file_broken_pages_at_once():
    bad = RV_GOOD + f"86999\t{H1}\tMAYBE\t2026-12-15T14:24:48Z\tx\n"
    got = _rv_alerts(_rv_files(bad, ""), {})
    eq(sorted(got), ["REVIEW-VERDICT-FILE-BROKEN"], "a malformed verdict line pages with no wait")
    assert "line 4 malformed" in got["REVIEW-VERDICT-FILE-BROKEN"].message, got["REVIEW-VERDICT-FILE-BROKEN"].message
    d = tempfile.mkdtemp(prefix="rv-", dir=TMP)
    os.mkdir(os.path.join(d, "review-verdicts.tsv"))   # unreadable: a directory where the file should be
    rv = W.review_verdict_facts(os.path.join(d, "review-verdicts.tsv"), os.path.join(d, "none.tsv"))
    eq(rv["file_err"], "unreadable (IsADirectoryError)", "the signer's own words for an unreadable file")
    eq(sorted(_rv_alerts(rv, {})), ["REVIEW-VERDICT-FILE-BROKEN"], "unreadable pages at once")
    open(os.path.join(d, "bin.tsv"), "wb").write(b"86903\t" + b"a" * 40 + b"\tCLEAN\t2026-12-15T14:24:48Z\t\xff\n")
    eq(W._rv_file_error(os.path.join(d, "bin.tsv")), "unreadable (UnicodeDecodeError)", "bad UTF-8, as the signer reads it")
    got = _rv_alerts(_rv_files(RV_GOOD, f"86903\t{H1}\tsoon\t1\n"), {86903: H1})
    eq(sorted(got), ["REVIEW-VERDICT-FILE-WAIT-MALFORMED"], "a malformed wait line pages at once")


@case
def review_verdict_clears_when_the_cause_clears():
    w = f"86903\t{H1}\t2026-12-15T14:24:48Z\t{NOW - 1200}\n"
    a1 = list(_rv_alerts(_rv_files(RV_GOOD + "junk\n", w), {86903: H1}).values())
    open_now, raised, cleared = W.transition({}, a1, NOW)
    eq(sorted(open_now), ["REVIEW-VERDICT-FILE-BROKEN", "REVIEW-VERDICT-WAIT #86903"], "both open")
    a2 = list(_rv_alerts(_rv_files(RV_GOOD, ""), {86903: H1}).values())   # file fixed, the PR signed (dropped from the list)
    open_now, raised, cleared = W.transition(open_now, a2, NOW + 60)
    eq((open_now, sorted(c[0] for c in cleared)), ({}, ["REVIEW-VERDICT-FILE-BROKEN", "REVIEW-VERDICT-WAIT #86903"]), "both clear")


@case
def review_verdict_pattern_matches_the_live_signer():
    src = "/var/tmp/lane-nine/autosign-l9.py"
    if not os.path.exists(src):
        return   # not on the fleet box: nothing to compare with
    m = re.search(r"^_RV_LINE = re\.compile\(r'(.*)'\)$", open(src, errors="replace").read(), re.M)
    assert m, "the signer no longer defines _RV_LINE on one line: re-read its _rv_read and update the watchdog"
    eq(W._RV_LINE.pattern, m.group(1), "the watchdog's copy of the signer's verdict-line pattern")


# ---- NOTHING RUNNING, NOTHING PLACED (optimiser 18 Dec 2026, the observer)

def _de_log(rounds):
    """rounds: [(iso, n, {pr: (h8, verdict, [reason lines])})] -> signer log lines in the live format."""
    out = []
    for iso, n, heads in rounds:
        out.append(f"== {iso} round {n} ready: " + " ".join(str(p) for p in heads))
        for pr, (h8, v, rs) in heads.items():
            out.append(f"#{pr} {h8} base=main {v}")
            out += ["   " + r for r in rs]
        out.append(f"== round {n} done in 17 s")
    return out


def _de_rounds(mins, heads):
    t0 = 1797530000
    return [(time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(t0 + 60 * m)), 100 + i, heads(m)) for i, m in enumerate(mins)], t0


@case
def nothing_placed_frozen_87159():
    """The frozen rounds of #87159 8b107b26 (16 Dec 2026 19:38-20:17Z, the signer log and auto-one's lines as written): a
    row was running until about 19:45Z, then the head sat refused for a script gate row nobody placed. The rule names it
    once 30 min have passed, as a launcher dead end, with auto-one's own reason."""
    d = os.path.join(HERE, "data")
    sl = open(os.path.join(d, "dead-end-87159-signer.log")).read().splitlines()
    al = open(os.path.join(d, "dead-end-87159-autoone.log")).read().splitlines()
    R = W.signer_verdicts(sl)
    assert len(R) > 25, len(R)
    got = W.dead_end_heads(R, R[-1][0] + 30, al)
    eq([(g["pr"], g["h8"], g["cls"]) for g in got], [(87159, "8b107b26", "launcher")], "who")
    assert got[0]["secs"] >= W.DEAD_END_S, got[0]
    assert "sampleci-cluster-deploy" in got[0]["reason"] or "gate row" in got[0]["reason"], got[0]["reason"]
    # 20 minutes earlier it had not sat 30 min yet: nothing said
    early = [r for r in R if r[0] <= R[-1][0] - 20 * 60]
    eq(W.dead_end_heads(early, early[-1][0] + 30, al), [], "under 30 min")
    a = W.rule_nothing_placed({"dead_ends": got})
    eq([(x.id, x.severity) for x in a], [("NOTHING-PLACED #87159", "warn")], "alert")
    assert "NOTHING RUNNING, NOTHING PLACED: #87159 8b107b26" in a[0].message, a[0].message


@case
def nothing_placed_classes_and_exclusions():
    run = "R: still running/queued: l6one1-aaaaaaaa-1.log"
    gate = "T: unit deploy/x.sh: no green gate row T:test-x at this head (its own test)"
    def heads(m):
        return {1: ("aaaaaaaa", "REFUSE", [gate] + ([run] if m < 10 else [])),       # row ended at 10 min: 30 min sat at 40
                2: ("bbbbbbbb", "REFUSE", ["R: T:foo newest rc=101 (l.log)", gate]),  # its own red: owner
                3: ("cccccccc", "REFUSE", ["V: no L9 review verdict at cccccccc"]),    # review only
                4: ("dddddddd", "REFUSE", [gate, run]),                                # a row is running: not a dead end
                5: ("eeeeeeee", "REFUSE", [gate]),                                     # held by label: left out
                6: ("ffffffff", "REFUSE", [gate]),                                     # auto-one saw it CONFLICTING
                7: ("11111111" if m < 20 else "22222222", "REFUSE", [gate]),           # pushed at 20 min: 25 min at this head
                8: ("33333333", "SIGN", [])}
    R, t0 = _de_rounds(range(0, 46, 5), heads)
    R = W.signer_verdicts(_de_log(R))
    al = ["2026-12-17T20:00:00Z SKIP #6 ffffffff CONFLICTING (mergeable=CONFLICTING mergeStateStatus=DIRTY): no row until it is rebased",
          "2026-12-17T20:00:00Z NOTE #1 aaaaaaaa not placeable here: V: no L9 review verdict at aaaaaaaa",
          "2026-12-17T20:01:00Z NOTE #1 aaaaaaaa not placeable here: " + gate,
          "2026-12-17T20:02:00Z NOTE #1 aaaaaaaa not placeable here: V: no L9 review verdict at aaaaaaaa"]
    now = R[-1][0] + 30
    got = W.dead_end_heads(R, now, al, heads={1: ("aaaaaaaa" + "0" * 32, now - 3600)}, held=[5])
    eq(sorted((g["pr"], g["cls"]) for g in got), [(1, "launcher"), (2, "owner"), (3, "review")], "classes")
    g1 = [g for g in got if g["pr"] == 1][0]
    eq(g1["secs"], 35 * 60, "sat since the row ended")
    eq(g1["reason"], gate, "the reason that makes the class, not the last note")
    eq(g1["push_age"], 3600, "age since the push")
    eq(g1["at_least"], False, "run starts inside the log")
    a = W.rule_nothing_placed({"dead_ends": got})
    eq([(x.id, x.severity) for x in a], [("NOTHING-PLACED #1", "warn"), ("NOTHING-RUNNING-OWNER", "info")], "alerts")
    assert "HOLD-1.txt" not in a[0].message, a[0].message
    a2 = W.rule_nothing_placed({"dead_ends": got, "pr_holds": [1]})
    assert "rr/HOLD-1.txt exists, so auto-arm skips its arm" in a2[0].message, a2[0].message   # the #87403 case, 18 Dec
    assert "pushed 1 h" in a[0].message or "pushed 60 min" in a[0].message, a[0].message
    assert "#2 bbbbbbbb" in a[1].message and "#3 cccccccc" in a[1].message, a[1].message
    # a signer that stopped writing rounds: nothing (SIGNER-ROUND and LOOP-SILENT own that)
    eq(W.dead_end_heads(R, now + W.REFUSAL_LIVE_S + 60, al), [], "stale signer")


@case
def nothing_placed_needs_main_merged_in():
    """23 Dec 2026 (the observer via the XO; #88607 and #88779): a READY head refused because the reader test it must run was
    added on main after its base says "needs main merged in" with the main commit and the owner, not "nothing placed"."""
    rd = ("T: READERS-OWN-T: chat/assets/i18n/en.json changed; scripts/check-tests-lane-readers.tsv names "
          "sampleci-mcp:refused_screens_are_real_labels, which has no test target at this head: fix the row")
    gate = "T: unit deploy/x.sh: no green gate row T:test-x at this head (its own test)"
    R, t0 = _de_rounds(range(0, 46, 5), lambda m: {1: ("aaaaaaaa", "REFUSE", [rd]), 2: ("bbbbbbbb", "REFUSE", [gate])})
    R = W.signer_verdicts(_de_log(R))
    got = W.dead_end_heads(R, R[-1][0] + 30, [])
    g1 = [g for g in got if g["pr"] == 1][0]
    eq(g1["main_test"], ("sampleci-mcp", "refused_screens_are_real_labels"), "the test named")
    eq([g for g in got if g["pr"] == 2][0]["main_test"], None, "an ordinary gate dead end is not")
    g1["main_added"], g1["owner"] = ("ab65612d", "backend/crates/sampleci-mcp/tests/refused_screens_are_real_labels.rs"), "L2"
    a = W.rule_nothing_placed({"dead_ends": got})
    m1 = [x for x in a if x.id == "NOTHING-PLACED #1"][0].message
    assert m1.startswith("NEEDS MAIN MERGED IN: #1 aaaaaaaa") and "added on main at ab65612d" in m1 and "Its owner, L2," in m1, m1
    assert "NOTHING PLACED" not in m1, m1
    m2 = [x for x in a if x.id == "NOTHING-PLACED #2"][0].message
    assert m2.startswith("NOTHING RUNNING, NOTHING PLACED: #2"), m2
    g1["owner"], g1["main_added"] = None, None
    m1 = W.rule_nothing_placed({"dead_ends": got})[0].message
    assert "Its owner merges main in" in m1 and " at " not in m1.split("after")[0], m1


@case
def nothing_placed_in_gather_and_rules():
    """gather passes the signer's rounds and auto-one's lines to the rule (injected), and RULES runs it."""
    assert any(r[0] is W.rule_nothing_placed for r in W.RULES)
    gate = "T: unit deploy/x.sh: no green gate row T:test-x at this head (its own test)"
    R, t0 = _de_rounds(range(0, 41, 5), lambda m: {9: ("99999999", "REFUSE", [gate])})
    v = W.signer_verdicts(_de_log(R))
    c = T.db()
    f = W.gather(c, now=v[-1][0] + 30, inject={"signer_rounds": [], "signer_verdicts": v, "autoone_lines": []})
    eq([(d["pr"], d["cls"]) for d in f["dead_ends"]], [(9, "launcher")], "gathered")



@case
def merges_stopped():
    """24 Dec 2026: the crash's two empty git refs. The real lines, their real spacing."""
    at = lambda hms: calendar.timegm(time.strptime("2026-12-24T" + hms + "Z", "%Y-%m-%dT%H:%M:%SZ"))
    line = lambda hms, pr, why="REFUSE": (f"2026-12-24T{hms}Z AUTOMERGED #{pr} 6dd6aedf -> main 5d6c69a3" if why == "merge"
                                          else f"2026-12-24T{hms}Z REFUSE #{pr} {why if why != 'REFUSE' else 'sim: FETCH-FAIL'}")
    alerts = lambda lines, now: W.rule_merges_stopped(healthy(merge_stall=W.merge_stall(lines, at(now))))
    real = [line("00:56:34", 19268, "merge"), "\0" * 40 + line("01:04:49", 18855), line("01:05:14", 18669), line("01:05:35", 19141),
            line("01:05:55", 19172), line("01:06:15", 19281), line("01:06:34", 19006), line("01:08:06", 18855), line("01:08:32", 18669)]
    eq(alerts(real, "01:08:40"), [], "under five minutes: not yet")
    a = alerts(real + [line("01:09:52", 19006)], "01:10:00")
    eq(ids(a), ["MERGES-STOPPED main"])
    eq(a[0].severity, "page")
    assert "FETCH-FAIL" in a[0].message and "6 different" in a[0].message, a[0].message
    eq(alerts(real + [line("01:09:52", 19006), line("01:15:49", 18855, "merge")], "01:16:00"), [], "a merge clears it")
    eq(alerts(real + [line("01:09:52", 19006)], "01:25:00"), [], "no refusal for ten minutes: the run is over")
    one = [line(f"01:{m:02d}:00", 87120, "MIGRATION-ORDER BAD") for m in range(4, 24)]
    eq(alerts(one, "01:24:00"), [], "one stuck change, however long, blocks nobody (16 Dec, #87120, 19 minutes)")
    held = [line(f"01:{m:02d}:{s:02d}", p, "hold label hold") for m in range(4, 24) for s, p in ((1, 1), (2, 2), (3, 3))]
    eq(alerts(held, "01:24:00"), [], "deliberate refusals are other alerts' business")
    eq(alerts(one + held, "01:24:00"), [], "and they do not make up the number")


def main():
    fails = 0
    only = set(sys.argv[1:])                 # case names: run only these (the planted-fault runners use it); none = every case
    unknown = only - {fn.__name__ for fn in CASES}
    if unknown:
        print("no such case: " + ", ".join(sorted(unknown)))
        return 2
    for fn in CASES:
        if only and fn.__name__ not in only:
            continue
        try:
            fn()
            print(f"PASS {fn.__name__}")
        except Exception as e:   # noqa: BLE001
            fails += 1
            where = traceback.extract_tb(e.__traceback__)[-1]
            print(f"FAIL {fn.__name__}: {type(e).__name__}: {e} (line {where.lineno})")
    print(f"{(len(only) or len(CASES)) - fails} passed, {fails} failed")
    shutil.rmtree(TMP, ignore_errors=True)
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
