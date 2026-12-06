#!/usr/bin/env python3
"""Tests for the CPU-time signal behind the watchdog's HUNG-ROW rule: train/host/rowscan.py (cpu_s and procs of each
running row's process tree) and the lines in train/bin/evlog.py that keep the samples (table row_cpu). The rule itself is
tested in test_watchdog.py. Run: python3 train/tests/test_hungrow.py
Prints PASS/FAIL per case and exits non-zero on any FAIL. Everything runs in a temp folder: a made-up /proc tree, a made-up
ssh answer, and one real short-lived process tree started by the test itself; no build host and no real state store.
"""
import importlib.util
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import traceback

TMP = tempfile.mkdtemp(prefix="hungrow-test-")
STATE = os.path.join(TMP, "state")
os.makedirs(STATE)
os.environ.update(TRAIN_V3_STATE=STATE, TRAIN_RR=os.path.join(TMP, "rr"), TRAIN_STAGE89=os.path.join(TMP, "stage89"))

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(REPO, "train", "bin"))
sys.path.insert(0, os.path.join(REPO, "train", "lib"))
import trainlib as T   # noqa: E402
import evlog           # noqa: E402

ROWSCAN = os.path.join(REPO, "train", "host", "rowscan.py")
_spec = importlib.util.spec_from_file_location("rowscan", ROWSCAN)
R = importlib.util.module_from_spec(_spec)
_argv, sys.argv = sys.argv, sys.argv[:1]     # rowscan reads its arguments at import
_spec.loader.exec_module(R)
sys.argv = _argv

RUN = "l4g62x85499-b8135bf7-24"      # a running row
QUEUED = "cover15700-95d12cf8-1b"    # a row still waiting in the queue program
CASES = []


def case(fn):
    CASES.append(fn)
    return fn


def eq(got, want, what=""):
    assert got == want, f"{what}: got {got!r}, want {want!r}"


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as fh:
        fh.write(text)


def fixture():
    """A made-up builder home with two rows and a /proc-like tree. -> (home, detached, proc)
    Ticks (utime stime cutime cstime): the running row's tree is 200 (wrapper) > 201 > 202 > 203 = 135 + 2 + 5740 + 3."""
    root = os.path.join(TMP, "host")
    shutil.rmtree(root, ignore_errors=True)
    home, proc = os.path.join(root, "home"), os.path.join(root, "proc")
    det = os.path.join(home, "review_lane", "detached")
    write(os.path.join(det, RUN + ".log"), "REMOTE-RUN START host=x sha=" + "a" * 40 + " worktree=/w/x-1796500000\n")
    write(os.path.join(det, QUEUED + ".log"), "")

    def p(pid, ppid, ticks, comm="bash", out=None, cmd=("x",)):
        d = os.path.join(proc, str(pid))
        os.makedirs(os.path.join(d, "fd"))
        os.symlink(out or "/dev/null", os.path.join(d, "fd", "1"))
        with open(os.path.join(d, "cmdline"), "wb") as fh:
            fh.write(b"\0".join(c.encode() for c in cmd) + b"\0")
        u, s, cu, cs = ticks
        write(os.path.join(d, "stat"), f"{pid} ({comm}) S {ppid} {pid} {pid} 0 -1 4194560 100 200 0 0 {u} {s} {cu} {cs} 20 0 1 0 {5000 + pid} 1000 100\n")

    runlog, qlog = os.path.join(det, RUN + ".log"), os.path.join(det, QUEUED + ".log")
    p(200, 1, (10, 5, 100, 20), out=runlog, cmd=("bash", os.path.join(det, RUN + ".sh")))          # the wrapper: 135
    p(201, 200, (1, 1, 0, 0), comm="timeout", out=runlog, cmd=("timeout", "3600", "bash", "-c", "cargo test"))   # 2
    p(202, 201, (5000, 700, 30, 10), comm="sampleci) test (x", cmd=("target/debug/deps/sampleci-1234",))    # the test binary: 5740
    p(203, 202, (2, 1, 0, 0), comm="pg_ctl")                                                        # its helper: 3
    p(300, 1, (9000, 999, 0, 0), comm="postgres", out=runlog)       # a daemon the row started; init adopted it: not counted
    p(400, 1, (4, 3, 0, 0), out=qlog, cmd=("bash", os.path.join(det, QUEUED + ".sh")))              # the queued row's wrapper: 7
    p(401, 400, (0, 0, 0, 0), comm="sleep")
    p(500, 2, (77, 0, 0, 0), comm="kworker")
    os.makedirs(os.path.join(proc, "600"))                          # a process that ended while /proc was being read
    write(os.path.join(proc, "700", "stat"), "700 (odd) S not-a-number\n")
    os.makedirs(os.path.join(proc, "self"))
    return home, det, proc


# ------------------------------------------------------------ rowscan: CPU seconds of a row's process tree

@case
def cpu_is_the_sum_over_the_wrapper_and_its_live_descendants():
    home, det, proc = fixture()
    scan = R.proc_scan(det, proc, time.time() + 5)
    eq(scan["partial"], False)
    eq(sorted(scan["stat"]), [200, 201, 202, 203, 300, 400, 401, 500], "one entry per readable process; 600 and 700 are skipped")
    eq(scan["stat"][202], (201, 5740, 5700, "sampleci) test (x"), "parent, ticks, own ticks and name, with a ')' inside the name")
    eq(sorted((pid, tag) for _, pid, tag in scan["wrappers"]), [(200, RUN), (400, QUEUED)])
    cpu = R.row_cpu(scan, 100)
    eq(cpu, {RUN: (58.8, 4), QUEUED: (0.07, 2)}, "(135 + 2 + 5740 + 3) ticks / 100; the adopted daemon (9999 ticks) is not in the tree")
    eq(R.row_cpu(scan, 250)[RUN], (23.52, 4), "divided by the clock tick")
    # what the tree's live processes are: names only, busiest first, each with its own CPU seconds
    eq(R.row_tree_text(scan, 100), {RUN: ("sampleci??test??x=57.0 bash=0.1 pg_ctl=0.0 timeout=0.0", 57.2), QUEUED: ("bash=0.1 sleep=0.0", 0.07)})
    eq(R.row_tree_text(scan, 100, top=2)[RUN][0], "sampleci??test??x=57.0 bash=0.1 +2 more")
    # a child ends and its parent waits for it: its time moves into the parent's figure, the sum does not fall
    shutil.rmtree(os.path.join(proc, "203"))
    write(os.path.join(proc, "202", "stat"), "202 (sampleci) S 201 202 202 0 -1 0 0 0 0 0 5000 700 32 11 20 0 1 0 5202 1000 100\n")
    eq(R.row_cpu(R.proc_scan(det, proc, time.time() + 5), 100)[RUN], (58.8, 3))
    # the middle of the tree ends without being waited for: what was under it leaves the tree and the figure drops
    shutil.rmtree(os.path.join(proc, "201"))
    eq(R.row_cpu(R.proc_scan(det, proc, time.time() + 5), 100)[RUN], (1.35, 1))
    # the env report still works from the same single pass, and on its own
    rep = R.env_report(home=home, detached=det, proc=proc, etc=os.path.join(TMP, "no-etc"), environ={}, scan=scan)
    eq((rep["env_rows_seen"], "env_partial" in rep), (2, False))
    eq(R.env_row_wrappers(det, proc, time.time() + 5)[1], {RUN, QUEUED})


@case
def a_walk_that_runs_out_of_time_says_so():
    home, det, proc = fixture()
    scan = R.proc_scan(det, proc, time.time() - 1)
    eq((scan["partial"], scan["stat"], scan["wrappers"]), (True, {}, []))


def run_main(det, home, proc, extra=""):
    """rowscan's main() in a child process, reading the made-up /proc. -> ({tag: row line}, HOST line)"""
    drv = ("import sys; sys.argv = ['rowscan.py', '0', %r]\n"
           "import importlib.util as u; s = u.spec_from_file_location('rowscan', %r); m = u.module_from_spec(s); s.loader.exec_module(m)\n"
           "m.PROC = %r\n%s\nsys.exit(m.main())\n") % (det, ROWSCAN, proc, extra)
    r = subprocess.run([sys.executable, "-c", drv], capture_output=True, text=True, timeout=60,
                       env={"HOME": home, "PATH": os.environ.get("PATH", "/usr/bin:/bin")})
    eq(r.returncode, 0, r.stderr)
    lines = [json.loads(l) for l in r.stdout.splitlines()]
    return {l["tag"]: l for l in lines if "tag" in l}, lines[-1]


@case
def a_running_rows_line_carries_cpu_s_and_procs():
    home, det, proc = fixture()
    rows, host = run_main(det, home, proc)
    tick = os.sysconf("SC_CLK_TCK")
    eq((rows[RUN]["state"], rows[RUN]["cpu_s"], rows[RUN]["procs"]), ("running", round(5880 / tick, 2), 4))
    assert rows[RUN]["tree"].startswith("sampleci??test??x=") and rows[RUN]["own_s"] == round(5720 / tick, 2), rows[RUN]
    assert "tree" not in rows[QUEUED], rows[QUEUED]
    eq((rows[QUEUED]["state"], "cpu_s" in rows[QUEUED], "procs" in rows[QUEUED]), ("queued", False, False), "only running rows")
    assert "HOST" in host and host["env_rows_seen"] == 2 and "env_error" not in host, host
    saved = json.load(open(os.path.join(home, "train-v3", "rowscan-state.json")))
    assert "cpu_s" not in saved[RUN], "the figure is a reading, not parse state"
    assert host["env_secs"] < 2, host


@case
def a_failed_or_partial_walk_omits_the_fields_and_never_fails():
    home, det, proc = fixture()
    rows, host = run_main(det, home, proc, "def boom(*a, **kw):\n    raise RuntimeError('no /proc')\nm.proc_scan = boom")
    eq((rows[RUN]["state"], "cpu_s" in rows[RUN], "procs" in rows[RUN]), ("running", False, False))
    eq((host.get("env_error"), "load1" in host), ("RuntimeError", True), "the rows and the HOST line still come")
    rows, host = run_main(det, home, proc, "m.ENV_BUDGET_S = -1")
    eq(("cpu_s" in rows[RUN], host.get("env_partial")), (False, True), "out of time before the first process")
    rows, host = run_main(det, home, proc, "real = m.proc_scan\nm.proc_scan = lambda *a, **kw: dict(real(*a, **kw), partial=True)")
    eq(("cpu_s" in rows[RUN], host.get("env_partial"), host["env_rows_seen"]), (False, True, 2),
       "out of time part of the way: half a process list would under-count a tree, so no figure")
    rows, host = run_main(det, home, proc, "def boom(*a, **kw):\n    raise ValueError('x')\nm.row_cpu = boom")
    eq(("cpu_s" in rows[RUN], host["env_rows_seen"], "env_error" in host), (False, 2, False), "the env report still comes")


@case
def cpu_of_a_real_process_tree_grows_when_it_burns_cpu():
    det = os.path.join(TMP, "real", "detached")
    tag = "l4t1-95d12cf8-1a"
    go = os.path.join(TMP, "real", "go")
    write(os.path.join(det, tag + ".sh"),
          f"while [ ! -e {go} ]; do sleep 0.05; done\n"
          f"{sys.executable} -c 'import time\nt = time.process_time()\nwhile time.process_time() - t < 0.6: pass'\n"
          f"touch {go}.done\nsleep 30\n")
    log = open(os.path.join(det, tag + ".log"), "w")
    p = subprocess.Popen(["bash", os.path.join(det, tag + ".sh")], stdout=log, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                         start_new_session=True)   # its own process group, so the test can end exactly what it started
    tick = os.sysconf("SC_CLK_TCK")
    try:
        before = None
        for _ in range(100):                      # until the wrapper is running its script
            before = R.row_cpu(R.proc_scan(det, "/proc", time.time() + 5), tick).get(tag)
            if before:
                break
            time.sleep(0.05)
        assert before and before[1] >= 1 and before[0] < 0.5, before
        write(go, "")
        for _ in range(200):
            if os.path.exists(go + ".done"):
                break
            time.sleep(0.05)
        after = R.row_cpu(R.proc_scan(det, "/proc", time.time() + 5), tick)[tag]
        assert after[0] - before[0] >= 0.5, f"0.6 s of CPU burned by a child that ended: {before} -> {after}"
        eq(after[1], 2, "the wrapper and its sleep")
        time.sleep(0.3)
        idle = R.row_cpu(R.proc_scan(det, "/proc", time.time() + 5), tick)[tag]
        assert 0 <= idle[0] - after[0] < 0.1, f"a tree that only sleeps stays flat: {after} -> {idle}"
    finally:
        os.killpg(p.pid, signal.SIGKILL)
        p.wait()
        log.close()


# ------------------------------------------------------------ evlog keeps the samples

def fake_ssh(lines_by_host):
    def ssh(host, script, timeout=90):
        return 0, "\n".join(json.dumps(x) for x in lines_by_host.get(host, [])) + "\n", ""
    return ssh


def samples(c, tag=None):
    q = "SELECT tag, cpu_s, procs FROM row_cpu" + (" WHERE tag=?" if tag else "") + " ORDER BY tag, t, cpu_s"
    return [tuple(r) for r in c.execute(q, (tag,) if tag else ())]


@case
def evlog_stores_one_sample_per_running_row_and_prunes():
    c = T.db()
    host = {"HOST": "worker-2", "t": 5, "load1": 1.0, "load5": 2.0, "load15": 3.0, "disk_free_gb": 900.0}

    def line(tag, state="running", **kw):
        return dict({"tag": tag, "state": state, "queued_at": 1, "started_at": 2, "mtime": 3}, **kw)

    old_tag, odd = "l4t9-95d12cf8-2a", "l4t8-95d12cf8-2b"
    real = evlog.T.ssh_host
    try:
        evlog.T.ssh_host = fake_ssh({"worker_b": [line(RUN, cpu_s=57.01, procs=7, tree="sampleci_test=57.0 bash*2=0.0", own_s=57.0), line(old_tag),
                                                  line(QUEUED, "queued", cpu_s=3.0, procs=2),
                                                  line(odd, cpu_s="57", procs=1), host]})
        evlog.collect_rows(c, {})
        eq(samples(c), [(RUN, 57.01, 7)], "running rows that carry the figure; not a queued row, an older rowscan's row, or a non-number")
        eq(sorted(r[0] for r in c.execute("SELECT tag FROM rows WHERE state='running'")), sorted([RUN, old_tag, odd]), "rows fold as before")
        eq([tuple(r) for r in c.execute("SELECT host, running, queued FROM hosts")], [("worker_b", 3, 1)])
        eq(json.loads(T.kv_get(c, "rowtree.worker_b")), {RUN: {"tree": "sampleci_test=57.0 bash*2=0.0", "own_s": 57.0}},
           "what the row's processes are, for the alert text: the current round only")
        # the next round adds a sample; a sample over 6 hours old goes
        c.execute("INSERT INTO row_cpu (tag, t, cpu_s, procs) VALUES (?,?,?,?)", (RUN, T.now() - 6 * 3600 - 60, 1.0, 1))
        c.execute("INSERT INTO row_cpu (tag, t, cpu_s, procs) VALUES (?,?,?,?)", (RUN, T.now() - 5 * 3600, 2.0, 1))
        evlog.T.ssh_host = fake_ssh({"worker_b": [line(RUN, cpu_s=57, procs=None), host]})
        evlog.collect_rows(c, {})
        eq(samples(c, RUN), [(RUN, 2.0, 1), (RUN, 57.0, None), (RUN, 57.01, 7)], "an integer figure and a missing process count are kept")
        # the row ends: its samples go in the same round, another running row's stay
        c.execute("INSERT INTO row_cpu (tag, t, cpu_s, procs) VALUES (?,?,?,?)", (old_tag, T.now(), 9.0, 2))
        evlog.T.ssh_host = fake_ssh({"worker_b": [line(RUN, "ended", rc=0, ended_at=9), host]})
        evlog.collect_rows(c, {})
        eq(samples(c), [(old_tag, 9.0, 2)])
        eq(json.loads(T.kv_get(c, "rowtree.worker_b")), {}, "no running row reported its processes this round")
        # a host that cannot be reached, and a round with no host pass at all, do not break or wipe anything
        evlog.T.ssh_host = lambda host, script, timeout=90: (255, "", "no route")
        evlog.collect_rows(c, {})
        evlog.collect_rows(c, {"no_hosts": True})
        eq(samples(c), [(old_tag, 9.0, 2)])
    finally:
        evlog.T.ssh_host = real
        c.close()


def main():
    fails = 0
    for fn in CASES:
        try:
            fn()
            print(f"PASS {fn.__name__}")
        except Exception as e:   # noqa: BLE001
            fails += 1
            where = traceback.extract_tb(e.__traceback__)[-1]
            print(f"FAIL {fn.__name__}: {type(e).__name__}: {e} (line {where.lineno})")
    print(f"{len(CASES) - fails} passed, {fails} failed")
    shutil.rmtree(TMP, ignore_errors=True)
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
