#!/usr/bin/env python3
"""prepush-trim.py: keep the shared pre-push cargo target from filling the disk (owner L7, XO order 16 Dec 2026).

Host: node_a-developer2 (192.0.2.43), user developer. Lives at ~/bin/prepush-trim.py; runs from the user timer
prepush-trim.timer (~/.config/systemd/user/), and by hand. Source and its red-first test: node_c
/var/tmp/l7/prepush-trim/ (test-prepush-trim.sh).

What it does: ~/prepush/target is the one CARGO_TARGET_DIR every lane's pre-push build shares (vmrun.sh,
build-train live/lane-nine/offload). While the disk has less than --min-free-gb free, it removes the oldest build
artefacts there, by modification time, until it has that much free, or nothing it may remove is left:
  - <profile>/deps: one group per "crate-hash" stem (libfoo-1a2b.rlib, .rmeta, .d, foo-1a2b, ...), removed together;
  - <profile>/build and <profile>/incremental: one folder per entry.
Cargo rebuilds whatever it finds missing. It never removes target/, a profile folder or those three folders, never
follows a symlink (a link is skipped, never removed), and never touches anything outside target/ (the L2, L3 and L7
checkouts beside it).

The lock: it runs only while holding ~/.prepush.lock, the flock every pre-push job holds for its whole build. Without
--held-fd it takes the lock itself, non-blocking: if a build holds it, it prints BUSY and the holder line and exits 3,
touching nothing (the timer just tries again later, so it only ever runs between builds). While it holds the lock it
writes a HOLDER line, as vmrun.sh does, and empties the file when done. --held-fd N: the caller already holds the
lock on fd N (a job that trims before its build); N must be that file and must hold the lock, else exit 3.

Exit: 0 at or above the floor (OK, or TRIMMED), 2 refused (bad target), 3 lock not held, 4 FLOOR-NOT-MET (all it may
remove is gone and the disk is still under the floor: the rest of the disk is the problem).
Note: a user timer runs while the developer user's systemd manager runs; Linger is off on this host, so it relies on
a session (the fleet keeps several open). PREPUSH_TRIM_FAKE_DISK=<total>:<used outside target> is for the test only.
"""
import argparse
import fcntl
import os
import re
import shutil
import socket
import sys
import time

GB = 1024 ** 3
STEM = re.compile(r"^(?:lib)?(.+?-[0-9a-f]{4,})(?:\..*)?$")


def tree_bytes(path):
    """Disk bytes of path (a file, or a folder walked without following links)."""
    st = os.lstat(path)
    total = st.st_blocks * 512
    if os.path.isdir(path) and not os.path.islink(path):
        for d, dirs, files in os.walk(path, followlinks=False):
            for n in dirs + files:
                try:
                    total += os.lstat(os.path.join(d, n)).st_blocks * 512
                except FileNotFoundError:
                    pass
    return total


def candidates(target):
    """(mtime, bytes, [paths]) groups it may remove, oldest first."""
    groups = {}
    for prof in sorted(os.listdir(target)):
        p = os.path.join(target, prof)
        if os.path.islink(p) or not os.path.isdir(p):
            continue
        for kind in ("deps", "build", "incremental"):
            k = os.path.join(p, kind)
            if os.path.islink(k) or not os.path.isdir(k):
                continue
            for name in os.listdir(k):
                path = os.path.join(k, name)
                if os.path.islink(path):
                    continue  # never follow or remove a link
                st = os.lstat(path)
                if kind == "deps":
                    m = STEM.match(name)
                    key = (k, m.group(1) if m else name)
                else:
                    key = (path, None)
                g = groups.setdefault(key, [0.0, 0, []])
                g[0] = max(g[0], st.st_mtime)
                g[1] += tree_bytes(path)
                g[2].append(path)
    return sorted((g[0], g[1], g[2]) for g in groups.values())


def avail_bytes(target):
    fake = os.environ.get("PREPUSH_TRIM_FAKE_DISK")
    if fake:
        total, outside = (int(x) for x in fake.split(":"))
        return max(0, total - outside - tree_bytes(target))
    return shutil.disk_usage(target).free


def remove(path, target):
    real = os.path.realpath(path)
    if os.path.islink(path) or not real.startswith(target + os.sep) or real.count(os.sep) < target.count(os.sep) + 3:
        raise SystemExit(f"REFUSED-PATH {path}")  # defence in depth: only <target>/<profile>/<kind>/<entry>
    if os.path.isdir(path):
        shutil.rmtree(path)
    else:
        os.unlink(path)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--root", default=os.path.expanduser("~/prepush"))
    ap.add_argument("--lock", default=os.path.expanduser("~/.prepush.lock"))
    ap.add_argument("--min-free-gb", type=float, default=180.0)
    ap.add_argument("--held-fd", type=int)
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()

    root = os.path.realpath(a.root)
    target = os.path.join(root, "target")
    if os.path.islink(target) or not os.path.isdir(target):
        print(f"REFUSED target {target} is missing or a symlink", file=sys.stderr)
        return 2
    lock = os.path.realpath(a.lock)

    own = a.held_fd is None
    if own:
        fd = os.open(lock, os.O_RDWR | os.O_CREAT, 0o664)
    else:
        fd = a.held_fd
        try:
            if os.path.realpath(f"/proc/self/fd/{fd}") != lock:
                print(f"BUSY fd {fd} is not {lock}", file=sys.stderr)
                return 3
        except OSError:
            print(f"BUSY fd {fd} is not open", file=sys.stderr)
            return 3
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        with open(lock, errors="replace") as f:
            print(f"BUSY {f.read(160).strip()}", file=sys.stderr)
        return 3
    try:
        if own:
            os.ftruncate(fd, 0)
            os.pwrite(fd, (f"HOLDER lane=L7 host={socket.gethostname()} purpose=prepush-trim since="
                           f"{time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())} pid={os.getpid()} "
                           "expected_minutes=10\n").encode(), 0)
        floor = int(a.min_free_gb * GB)
        before = avail_bytes(target)
        if before >= floor:
            print(f"OK free={before / GB:.1f}G floor={a.min_free_gb:g}G nothing to trim")
            return 0
        freed = n = 0
        free = before
        for _mtime, _size, paths in candidates(target):
            if free >= floor:
                break
            for p in paths:
                if not a.dry_run:
                    remove(p, target)
            n += 1
            free = avail_bytes(target) if not a.dry_run else free + _size
            freed = free - before
        verb = "WOULD-TRIM" if a.dry_run else "TRIMMED"
        print(f"{verb} groups={n} freed={freed / GB:.1f}G free_before={before / GB:.1f}G "
              f"free_after={free / GB:.1f}G floor={a.min_free_gb:g}G")
        if free < floor:
            print("FLOOR-NOT-MET everything it may remove is gone; the rest of the disk is over", file=sys.stderr)
            return 4
        return 0
    finally:
        if own:
            os.ftruncate(fd, 0)
            fcntl.flock(fd, fcntl.LOCK_UN)
            os.close(fd)


if __name__ == "__main__":
    sys.exit(main())
