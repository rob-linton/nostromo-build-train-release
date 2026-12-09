#!/usr/bin/env python3
"""memscan.py: runs ON a build host, inside the load sampler's one ssh call a pass (train/bin/measure/load-sampler.sh).
MEASUREMENT ONLY (the observer, 10 Dec 2026: size a later pacing decision on memory). Reads /proc, /sys/fs/cgroup and the
row logs; writes nothing anywhere, on the host or off it. Prints one MEMH line for the host and one MEMR line per row.

MEMH  mem_total_kb mem_avail_kb swap_used_kb   /proc/meminfo (MemTotal, MemAvailable, SwapTotal - SwapFree)
      shm_size_kb shm_free_kb                  statvfs of /dev/shm (what `df /dev/shm` shows: size and avail)
      avail_eff_g                              the figure a row step's memory wait compares with its 20G floor
                                               (rr/l6-memwait.snip: int(MemAvailable GiB) - min(/dev/shm free GiB, 32))
      psi_some_avg10 psi_some_avg60 psi_full_avg10 psi_full_avg60
                                               /proc/pressure/memory; absent (not an error) on a kernel without PSI
      oom_kill                                 /proc/vmstat oom_kill: the kernel's count of OOM kills since boot, every
                                               cgroup included; readable without root (absent on a kernel before 4.13)
      klog                                     1 when this user could read the kernel log without root (dmesg_restrict 0,
                                               or a member of adm / systemd-journal); for the record only, never read
      rows memwait_lines memwait_s             rows seen; their MEM-WAIT lines and the seconds those lines name, summed
      scan_s [scan_partial=1] [pss_partial=1] [log_partial=1]
                                               this script's own time; a flag when a budget ran out
MEMR  tag                                      the row as the store names it (its log is detached/<tag>.log)
      run                                      1 once the log has REMOTE-RUN START (0: still in the queue program)
      procs                                    live processes in the row's tree (rowscan's: the `bash <tag>.sh` wrapper
                                               and every live descendant)
      cg cg_rows                               the wrapper's cgroup (last part of its path) and how many rows share it
      cg_cur_kb cg_peak_kb                     memory.current and memory.peak of that cgroup: the kernel's own figures,
                                               peak = the highest since the cgroup was made. They count page cache and
                                               tmpfs pages the row wrote, not only its processes' own memory
      cg_anon_kb cg_file_kb cg_shmem_kb        memory.stat anon / file / shmem now (shmem is part of file)
      cg_cpu_usec cg_cpu_user_usec cg_cpu_system_usec   cpu.stat: the cgroup's CPU time so far (a rate = difference / pass)
      pss_kb [pss_unread]                      ONLY when the row has no cgroup of its own with memory files (cg_rows
                                               over 1, or no memory.current): the sum of Pss from
                                               /proc/<pid>/smaps_rollup over the tree (unread: processes it could not read)
      memwait memwait_s                        MEM-WAIT / MEM-WAIT-CAP lines in the row's log and their seconds
The fleet box adds the time, the host, a running peak and the per-pass deltas (load-sampler.sh).
On the build hosts each row runs in its own ssh session scope (setsid from its launching ssh; pam_systemd makes a
session-N.scope per ssh login), so the cgroup figures are the row's own and the Pss walk, the costly read, is not made.

The row tree is rowscan.py's (proc_scan + row_trees), reused, not copied. On the host the sampler ships this file and
rowscan.py together (`memscan.py --bundle`); in tests rowscan is imported from this folder. Overrides for tests:
MEMSCAN_PROC, MEMSCAN_CGROUP, MEMSCAN_SHM, MEMSCAN_DETACHED, MEMSCAN_SHM_KB ("size free", in place of statvfs).
"""
import os
import re
import sys
import time

if "rowscan" not in sys.modules:
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    _argv, sys.argv = sys.argv, sys.argv[:1]          # rowscan reads its arguments at import
    import rowscan                                    # noqa: E402
    sys.argv = _argv
else:
    rowscan = sys.modules["rowscan"]

SCAN_BUDGET_S = 1.0          # the /proc walk (rowscan's own budget)
PSS_BUDGET_S = 4.0           # all smaps_rollup reads of a pass
LOG_BUDGET = 64 << 20        # bytes of row logs read a pass for MEM-WAIT lines
MEMWAIT = re.compile(rb"(?m)^MEM-WAIT(?:-CAP)? (\d+)s")


def kv_file(path, sep=":"):
    """'Name:  123 kB' lines -> {name: int}"""
    out = {}
    try:
        with open(path) as f:
            for line in f:
                k, _, v = line.partition(sep)
                v = v.split()
                if v and v[0].isdigit():
                    out[k.strip()] = int(v[0])
    except OSError:
        pass
    return out


def psi(path):
    """/proc/pressure/memory -> {'psi_some_avg10': '0.00', ...}; {} when the file is not there"""
    out = {}
    try:
        with open(path) as f:
            for line in f:
                w = line.split()
                if w and w[0] in ("some", "full"):
                    for item in w[1:]:
                        k, _, v = item.partition("=")
                        if k in ("avg10", "avg60"):
                            out["psi_%s_%s" % (w[0], k)] = v
    except OSError:
        pass
    return out


def vmstat_oom(path):
    try:
        with open(path) as f:
            for line in f:
                w = line.split()
                if len(w) == 2 and w[0] == "oom_kill" and w[1].isdigit():
                    return int(w[1])
    except OSError:
        pass
    return None


def shm_kb(path):
    """-> (size_kb, free_kb) of the file system at path, as df shows them (avail: what a non-root writer gets)"""
    o = os.environ.get("MEMSCAN_SHM_KB")
    if o:
        a, b = o.split()
        return int(a), int(b)
    try:
        s = os.statvfs(path)
        return s.f_blocks * s.f_frsize // 1024, s.f_bavail * s.f_frsize // 1024
    except OSError:
        return None, None


def klog_readable(proc):
    try:
        with open(os.path.join(proc, "sys", "kernel", "dmesg_restrict")) as f:
            if f.read().strip() == "0":
                return 1
    except OSError:
        pass
    try:
        import grp
        names = set()
        for g in os.getgroups():
            try:
                names.add(grp.getgrgid(g).gr_name)
            except KeyError:
                pass
        return 1 if names & {"adm", "systemd-journal"} else 0
    except Exception:   # noqa: BLE001
        return 0


def pss_kb(proc, pid):
    """Pss of one process in kB, or None when it cannot be read (another user's, or ended)"""
    try:
        with open(os.path.join(proc, str(pid), "smaps_rollup")) as f:
            for line in f:
                if line.startswith("Pss:"):
                    return int(line.split()[1])
        return 0                                      # a kernel thread: an empty file
    except (OSError, ValueError, IndexError):
        return None


def cgroup_of(proc, pid):
    """-> the unified (v2) cgroup path of a process, e.g. /user.slice/user-1001.slice/session-12.scope, or None"""
    try:
        with open(os.path.join(proc, str(pid), "cgroup")) as f:
            for line in f:
                if line.startswith("0::"):
                    return line[3:].strip() or None
    except OSError:
        pass
    return None


def cg_value(root, path, name):
    try:
        with open(os.path.join(root, path.lstrip("/"), name)) as f:
            v = f.read().strip()
        return int(v) // 1024 if v.isdigit() else None
    except OSError:
        return None


def cg_stat(root, path):
    """memory.stat anon / file / shmem in kB -> {'cg_anon_kb': ...}; {} when not readable"""
    out = {}
    try:
        with open(os.path.join(root, path.lstrip("/"), "memory.stat")) as f:
            for line in f:
                w = line.split()
                if len(w) == 2 and w[0] in ("anon", "file", "shmem") and w[1].isdigit():
                    out["cg_%s_kb" % w[0]] = int(w[1]) // 1024
    except OSError:
        pass
    return out


def cg_cpu(root, path):
    """cpu.stat usage / user / system in microseconds, cumulative since the cgroup began -> {'cg_cpu_usec': ...}; {} when
    not readable. A row's CPU over a pass is the difference between two passes (observer 10 Dec: the store's per-row CPU
    misses part of each row's process tree; the row's own cgroup counts all of it)."""
    out = {}
    try:
        with open(os.path.join(root, path.lstrip("/"), "cpu.stat")) as f:
            for line in f:
                w = line.split()
                if len(w) == 2 and w[0] in ("usage_usec", "user_usec", "system_usec") and w[1].isdigit():
                    out["cg_cpu_" + w[0][:-5] + "_usec" if w[0] != "usage_usec" else "cg_cpu_usec"] = int(w[1])
    except OSError:
        pass
    return out


def log_memwait(path, budget):
    """-> (MEM-WAIT lines, their seconds, run started, bytes read); stops at `budget` bytes"""
    n = secs = used = 0
    run = 0
    tail = b""
    try:
        with open(path, "rb") as f:
            while used < budget:
                chunk = f.read(min(4 << 20, budget - used))
                if not chunk:
                    break
                used += len(chunk)
                data = tail + chunk
                cut = data.rfind(b"\n") + 1
                whole, tail = (data[:cut], data[cut:]) if cut else (b"", data)
                if not run and (whole.startswith(b"REMOTE-RUN START") or b"\nREMOTE-RUN START" in whole):
                    run = 1
                for m in MEMWAIT.finditer(whole):
                    n += 1
                    secs += int(m.group(1))
    except OSError:
        pass
    return n, secs, run, used


def scan(proc="/proc", cgroot="/sys/fs/cgroup", shm="/dev/shm", detached=None, now=time.time):
    t0 = now()
    detached = detached or os.path.expanduser("~/review_lane/detached")
    mi = kv_file(os.path.join(proc, "meminfo"))
    h = {}
    if "MemTotal" in mi:
        h["mem_total_kb"] = mi["MemTotal"]
    if "MemAvailable" in mi:
        h["mem_avail_kb"] = mi["MemAvailable"]
    if "SwapTotal" in mi and "SwapFree" in mi:
        h["swap_used_kb"] = mi["SwapTotal"] - mi["SwapFree"]
    size, free = shm_kb(shm)
    if size is not None:
        h["shm_size_kb"], h["shm_free_kb"] = size, free
    if "MemAvailable" in mi:
        s_g = -(-free // (1 << 20)) if free is not None else 0     # df -BG rounds up
        h["avail_eff_g"] = mi["MemAvailable"] // (1 << 20) - min(s_g, 32)
    h.update(psi(os.path.join(proc, "pressure", "memory")))
    oom = vmstat_oom(os.path.join(proc, "vmstat"))
    if oom is not None:
        h["oom_kill"] = oom
    h["klog"] = klog_readable(proc)
    rows = []
    sc = rowscan.proc_scan(detached, proc, now() + SCAN_BUDGET_S)
    if sc["partial"]:
        h["scan_partial"] = 1                         # half a process list would under-count a tree: no rows this pass
        trees = {}
    else:
        trees = rowscan.row_trees(sc)
    wrapper = {}
    for _, pid, tag in sc["wrappers"]:                # newest first: keep the newest wrapper of a tag
        wrapper.setdefault(tag, pid)
    cgs = {tag: cgroup_of(proc, wrapper[tag]) for tag in trees if tag in wrapper}
    share = {}
    for c in cgs.values():
        if c:
            share[c] = share.get(c, 0) + 1
    pss_deadline = now() + PSS_BUDGET_S
    log_left = LOG_BUDGET
    mw_lines = mw_secs = 0
    for tag in sorted(trees):
        tree = trees[tag]
        r = {"tag": tag}
        mw, mws, run, used = log_memwait(os.path.join(detached, tag + ".log"), log_left)
        log_left -= used
        r["run"] = run
        r["procs"] = len(tree)
        c = cgs.get(tag)
        own_cg = False
        if c:
            r["cg"] = c.rsplit("/", 1)[-1] or "/"
            r["cg_rows"] = share[c]
            for k, name in (("cg_cur_kb", "memory.current"), ("cg_peak_kb", "memory.peak")):
                v = cg_value(cgroot, c, name)
                if v is not None:
                    r[k] = v
            r.update(cg_stat(cgroot, c))
            r.update(cg_cpu(cgroot, c))
            own_cg = share[c] == 1 and "cg_cur_kb" in r
        if not own_cg:
            if now() <= pss_deadline:
                tot = unread = 0
                for p in tree:
                    v = pss_kb(proc, p)
                    if v is None:
                        unread += 1
                    else:
                        tot += v
                r["pss_kb"] = tot
                if unread:
                    r["pss_unread"] = unread
            else:
                h["pss_partial"] = 1
        r["memwait"], r["memwait_s"] = mw, mws
        mw_lines += mw
        mw_secs += mws
        rows.append(r)
    if log_left <= 0:
        h["log_partial"] = 1
    h["rows"] = len(rows)
    h["memwait_lines"], h["memwait_s"] = mw_lines, mw_secs
    h["scan_s"] = "%.2f" % (now() - t0)
    return h, rows


def line(kind, d):
    return kind + " " + " ".join("%s=%s" % (k, v) for k, v in d.items())


def bundle():
    """One program for `python3 -` on the host: rowscan.py's text loaded as the module rowscan, then this file."""
    here = os.path.dirname(os.path.abspath(__file__))
    with open(os.path.join(here, "rowscan.py")) as f:
        rs = f.read()
    with open(os.path.abspath(__file__)) as f:
        me = f.read()
    return ("import sys, types\n_m = types.ModuleType('rowscan')\n_a, sys.argv = sys.argv, sys.argv[:1]\n"
            "exec(compile(%r, 'rowscan.py', 'exec'), _m.__dict__)\nsys.argv = _a\nsys.modules['rowscan'] = _m\n"
            "del _m, _a\n" % rs) + me


def main():
    if sys.argv[1:2] == ["--bundle"]:
        sys.stdout.write(bundle())
        return 0
    e = os.environ.get
    h, rows = scan(proc=e("MEMSCAN_PROC", "/proc"), cgroot=e("MEMSCAN_CGROUP", "/sys/fs/cgroup"),
                   shm=e("MEMSCAN_SHM", "/dev/shm"), detached=e("MEMSCAN_DETACHED"))
    out = [line("MEMH", h)] + [line("MEMR", r) for r in rows]
    sys.stdout.write("\n".join(out) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
