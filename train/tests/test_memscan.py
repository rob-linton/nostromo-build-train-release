#!/usr/bin/env python3
"""Tests for train/host/memscan.py, the host half of the load sampler's memory log (load-sampler.sh, mem-samples.log).
Run: python3 train/tests/test_memscan.py. Prints PASS/FAIL per case and exits non-zero on any FAIL. Everything runs in a
temp folder: a made-up /proc, /sys/fs/cgroup and row-log folder; no build host is reached.
"""
import os
import shutil
import subprocess
import sys
import tempfile
import traceback

TMP = tempfile.mkdtemp(prefix="memscan-test-")
HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
MEMSCAN = os.path.join(REPO, "train", "host", "memscan.py")
sys.path.insert(0, os.path.join(REPO, "train", "host"))
_argv, sys.argv = sys.argv, sys.argv[:1]     # rowscan (imported by memscan) reads its arguments at import
import memscan as M   # noqa: E402
sys.argv = _argv

OWN = "l4tlg85816-cc2ef58c-r"       # a running row in a cgroup of its own
SHA = "cover85942g1594-21131040-p"  # two rows that share one cgroup: Pss instead
SHB = "cover85942g7699-21131040-h"
NOCG = "l3r86082-480d5b3b-c"        # a row whose cgroup file cannot be read: Pss instead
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


MEMINFO = ("MemTotal:       194696028 kB\nMemFree:         1000000 kB\nMemAvailable:   145585412 kB\nBuffers: 5 kB\n"
           "SwapTotal:       8388604 kB\nSwapFree:        8388000 kB\n")
PSI = "some avg10=6.16 avg60=7.16 avg300=5.00 total=123\nfull avg10=5.95 avg60=6.64 avg300=4.00 total=99\n"


def fixture(psi=True, oom=True):
    """-> (proc, cgroot, detached). Rows: OWN = wrapper 200 > 201 > 202 in session-1.scope (memory.current/peak/stat);
    SHA = 300 > 301 and SHB = 400, both in session-2.scope; NOCG = 500 (no cgroup file). 600 is not a row."""
    root = os.path.join(TMP, "host")
    shutil.rmtree(root, ignore_errors=True)
    proc, cg, det = (os.path.join(root, d) for d in ("proc", "cg", "detached"))
    write(os.path.join(proc, "meminfo"), MEMINFO)
    if psi:
        write(os.path.join(proc, "pressure", "memory"), PSI)
    write(os.path.join(proc, "vmstat"), "pgfault 77\n" + ("oom_kill 12\n" if oom else "") + "pgmajfault 3\n")
    write(os.path.join(proc, "sys", "kernel", "dmesg_restrict"), "0\n")
    logs = {OWN: "REMOTE-RUN START host=x sha=" + "a" * 40 + "\nMEM-WAIT 30s avail=18G floor=20G\nstep\n"
                 "MEM-WAIT-CAP 1800s avail=12G floor=20G: proceeding\nnot a MEM-WAIT 99s line\nMEM-WAIT 15s avail=19G floor=20G",
            SHA: "REMOTE-RUN START sha=" + "b" * 40 + "\n", SHB: "", NOCG: "queued\n"}
    for tag, text in logs.items():
        write(os.path.join(det, tag + ".log"), text)

    def p(pid, ppid, comm="bash", tag=None, cgroup=None, pss=None):
        d = os.path.join(proc, str(pid))
        os.makedirs(os.path.join(d, "fd"))
        out = os.path.join(det, tag + ".log") if tag else "/dev/null"
        os.symlink(out, os.path.join(d, "fd", "1"))
        cmd = ("bash", os.path.join(det, tag + ".sh")) if tag else (comm,)
        with open(os.path.join(d, "cmdline"), "wb") as fh:
            fh.write(b"\0".join(c.encode() for c in cmd) + b"\0")
        write(os.path.join(d, "stat"), f"{pid} ({comm}) S {ppid} {pid} {pid} 0 -1 0 0 0 0 0 1 1 0 0 20 0 1 0 {5000 + pid} 1 1\n")
        if cgroup:
            write(os.path.join(d, "cgroup"), "0::" + cgroup + "\n")
        if pss is not None:
            write(os.path.join(d, "smaps_rollup"), f"00400000-7fff [rollup]\nRss:   {pss * 2} kB\nPss:   {pss} kB\nShared_Clean: 0 kB\n")

    s1, s2 = "/user.slice/user-1001.slice/session-1.scope", "/user.slice/user-1001.slice/session-2.scope"
    p(200, 1, tag=OWN, cgroup=s1, pss=100)
    p(201, 200, comm="cargo", cgroup=s1, pss=200)
    p(202, 201, comm="sampleci_test", cgroup=s1, pss=300)
    p(300, 1, tag=SHA, cgroup=s2, pss=1000)
    p(301, 300, comm="rustc", cgroup=s2, pss=2000)
    p(400, 1, tag=SHB, cgroup=s2, pss=40)
    p(401, 400, comm="sudo", cgroup=s2)                   # no smaps_rollup: cannot be read -> pss_unread
    p(500, 1, tag=NOCG, pss=7)
    p(600, 1, comm="postgres", cgroup=s1, pss=999999)     # not in any row's tree
    write(os.path.join(cg, s1.lstrip("/"), "memory.current"), str(36132456 * 1024) + "\n")
    write(os.path.join(cg, s1.lstrip("/"), "memory.peak"), str(46179048 * 1024) + "\n")
    write(os.path.join(cg, s1.lstrip("/"), "memory.stat"),
          f"anon {7000000 * 1024}\nfile {29000000 * 1024}\nkernel 1\nshmem {4000000 * 1024}\nanon_thp 0\n")
    write(os.path.join(cg, s1.lstrip("/"), "cpu.stat"),
          "usage_usec 912345678\nuser_usec 800000000\nsystem_usec 112345678\nnr_periods 0\nnr_throttled 0\nthrottled_usec 0\n")
    write(os.path.join(cg, s2.lstrip("/"), "memory.current"), "1048576\n")
    return proc, cg, det


def run_scan(**kw):
    proc, cg, det = fixture(**kw)
    os.environ["MEMSCAN_SHM_KB"] = "97517568 92279956"
    try:
        return M.scan(proc=proc, cgroot=cg, shm="/nonexistent", detached=det)
    finally:
        del os.environ["MEMSCAN_SHM_KB"]


@case
def host_fields_come_from_meminfo_pressure_vmstat_and_df():
    h, _ = run_scan()
    eq((h["mem_total_kb"], h["mem_avail_kb"], h["swap_used_kb"]), (194696028, 145585412, 604), "meminfo; swap = total - free")
    eq((h["shm_size_kb"], h["shm_free_kb"]), (97517568, 92279956), "the /dev/shm size and free space")
    eq(h["avail_eff_g"], 138 - 32, "the memory wait's own figure: int(MemAvailable GiB) - min(shm free GiB rounded up, 32)")
    eq([h[k] for k in ("psi_some_avg10", "psi_some_avg60", "psi_full_avg10", "psi_full_avg60")], ["6.16", "7.16", "5.95", "6.64"])
    eq((h["oom_kill"], h["klog"]), (12, 1), "the oom_kill counter; dmesg_restrict 0 means the kernel log is readable")
    eq((h["rows"], h["memwait_lines"], h["memwait_s"]), (4, 2, 1830), "rows; MEM-WAIT lines (start of line only, complete lines only: the last one has no newline yet) and seconds")


@case
def a_host_without_memory_psi_or_oom_counter_leaves_the_fields_out():
    h, rows = run_scan(psi=False, oom=False)
    eq([k for k in h if k.startswith("psi_") or k == "oom_kill"], [], "absent, not an error")
    eq(h["rows"], 4, "the rest of the pass is unchanged")
    eq(len(rows), 4)


@case
def a_row_in_its_own_cgroup_reports_the_cgroup_and_no_pss():
    _, rows = run_scan()
    r = {x["tag"]: x for x in rows}[OWN]
    eq(r, {"tag": OWN, "run": 1, "procs": 3, "cg": "session-1.scope", "cg_rows": 1, "cg_cur_kb": 36132456,
           "cg_peak_kb": 46179048, "cg_anon_kb": 7000000, "cg_file_kb": 29000000, "cg_shmem_kb": 4000000,
           "cg_cpu_usec": 912345678, "cg_cpu_user_usec": 800000000, "cg_cpu_system_usec": 112345678,
           "memwait": 2, "memwait_s": 1830}, "the row's own cgroup; the postgres outside its tree is not counted")


@case
def a_cgroup_without_cpu_stat_leaves_the_cpu_fields_out():
    _, rows = run_scan()
    r = {x["tag"]: x for x in rows}[SHA]
    eq([k for k in r if k.startswith("cg_cpu")], [], "session-2.scope has no cpu.stat: absent, not an error")
    eq(M.cg_cpu("/nonexistent", "/x"), {}, "unreadable: nothing")


@case
def rows_that_share_a_cgroup_or_have_none_report_pss_over_their_tree():
    _, rows = run_scan()
    r = {x["tag"]: x for x in rows}
    eq((r[SHA]["cg_rows"], r[SHA]["pss_kb"], r[SHA]["run"], "pss_unread" in r[SHA]), (2, 3000, 1, False), "1000 + 2000")
    eq((r[SHB]["pss_kb"], r[SHB]["pss_unread"], r[SHB]["run"]), (40, 1, 0), "the unreadable child is counted as unread")
    eq((r[NOCG]["pss_kb"], "cg" in r[NOCG]), (7, False), "no cgroup file: Pss, no cg fields")


@case
def the_output_lines_and_the_bundle_for_the_host():
    proc, cg, det = fixture()
    env = dict(os.environ, MEMSCAN_PROC=proc, MEMSCAN_CGROUP=cg, MEMSCAN_DETACHED=det, MEMSCAN_SHM_KB="1000 600")
    direct = subprocess.run([sys.executable, MEMSCAN], env=env, capture_output=True, text=True, timeout=30)
    eq(direct.returncode, 0, direct.stderr)
    lines = direct.stdout.splitlines()
    eq([ln.split()[0] for ln in lines], ["MEMH"] + ["MEMR"] * 4, "one host line, then a line a row")
    assert all("=" in w for ln in lines for w in ln.split()[1:]), "key=value words only"
    eq(lines[0].split()[1:3], ["mem_total_kb=194696028", "mem_avail_kb=145585412"])
    bundle = subprocess.run([sys.executable, MEMSCAN, "--bundle"], capture_output=True, timeout=30).stdout
    shipped = subprocess.run([sys.executable, "-"], input=bundle, env=env, capture_output=True, cwd=TMP, timeout=30)
    eq(shipped.returncode, 0, shipped.stderr)
    strip = lambda t: [" ".join(w for w in ln.split() if not w.startswith("scan_s=")) for ln in t.splitlines()]  # noqa: E731
    eq(strip(shipped.stdout.decode()), strip(direct.stdout), "the shipped program (rowscan inside) prints what the file does")
    assert not os.path.exists(os.path.join(TMP, "train-v3")), "nothing written"


@case
def nothing_is_written_on_the_host():
    proc, cg, det = fixture()
    before = sorted(os.path.join(d, f) for d, _, fs in os.walk(os.path.join(TMP, "host")) for f in fs)
    home = os.path.join(TMP, "home")
    os.makedirs(home, exist_ok=True)
    env = dict(os.environ, HOME=home, MEMSCAN_PROC=proc, MEMSCAN_CGROUP=cg, MEMSCAN_DETACHED=det)
    bundle = subprocess.run([sys.executable, MEMSCAN, "--bundle"], capture_output=True, timeout=30).stdout
    subprocess.run([sys.executable, "-"], input=bundle, env=env, capture_output=True, cwd=home, timeout=30)
    after = sorted(os.path.join(d, f) for d, _, fs in os.walk(os.path.join(TMP, "host")) for f in fs)
    eq(after, before, "no file made or removed under the made-up host")
    eq(os.listdir(home), [], "no rowscan state or anything else in the home folder")


def main():
    fail = 0
    for fn in CASES:
        try:
            fn()
            print("PASS", fn.__name__)
        except Exception:   # noqa: BLE001
            fail = 1
            print("FAIL", fn.__name__)
            traceback.print_exc()
    shutil.rmtree(TMP, ignore_errors=True)
    return fail


if __name__ == "__main__":
    sys.exit(main())
