#!/usr/bin/env python3
"""fsl_part.py: the full-surface check on GitHub in three jobs, each with a part of the uncut list, so that none comes near the 355-minute limit.
scripts/full-surface-classification-lane.sh takes this program as its helper (FSL_HELPER) and FSL_PART=<k>/3 says which part. Every command goes to
the commit's own scripts/classification-bench/full_surface.py; only the answer to `groups` is cut. The list stays that program's: nothing is named here.
  parts 1 and 2: sample_project-api's test files, whole test programs together (a program was built again in up to 11 rounds), about half of the files each
  part 3: every other group (the other crates and all unit tests)
  FSL_PART=<k>/3 fsl_part.py groups | <any other command>    what the lane calls
  FSL_PART=<k>/3 fsl_part.py lists <dir>                      write uncut.files and part-<k>.files there, for whoever compares them
  FSL_PART=<k>/3 fsl_part.py say <the lane's output>          the last line: files in this part, files that ran; exit 1 when they differ
In plain English: three machines share one list; every file is on exactly one of them, and each machine says how many it had and how many ran."""
import os, re, subprocess, sys

ROOT = os.environ.get("FSL_PART_ROOT") or os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
REAL = os.path.join(ROOT, "scripts", "classification-bench", "full_surface.py")
PARTS = 3


def stop(why):
    sys.exit(f"COULD-NOT-LOOK fsl_part: {why}")


def uncut():
    r = subprocess.run([sys.executable, REAL, "groups"], capture_output=True, text=True)
    if r.returncode:
        sys.stdout.write(r.stdout); sys.stderr.write(r.stderr); sys.exit(r.returncode)
    rows = [l.split("\t") for l in r.stdout.splitlines()]
    if not rows or any(len(x) != 5 for x in rows):
        stop("the list of groups has another form than expected")
    return rows


def program_of(files):
    r = subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "api-test-fold.py"), "--root", ROOT, "map", *files], capture_output=True, text=True)
    m = dict(l.split("\t")[:2] for l in r.stdout.splitlines() if "\t" in l)
    if r.returncode or set(m) != set(files):
        stop("scripts/api-test-fold.py names no program for: " + " ".join(sorted(set(files) - set(m))[:5]) + r.stderr[:200])
    return m


def cut(rows):
    """[part 1, part 2, part 3], each a list of rows of the uncut list's form"""
    out = [[], [], []]
    for gid, crate, feats, kind, targets in rows:
        if crate != "sample_project-api" or kind != "test":
            out[2].append([gid, crate, feats, kind, targets])
            continue
        prog, by = program_of(targets.split()), {}
        for t in targets.split():
            by.setdefault(prog[t], []).append(t)
        half = ([], [])
        for p in sorted(by, key=lambda p: (-len(by[p]), p)):      # largest program first, always onto the shorter half
            min(half, key=len).extend(by[p])
        for n in (0, 1):
            if half[n]:
                out[n].append([gid, crate, feats, kind, " ".join(half[n])])
    names = lambda rs: sorted((x[0], t) for x in rs for t in x[4].split())
    if names([x for p in out for x in p]) != names(rows) or not all(out):
        stop("the parts are not the uncut list")
    return out


def files(rows):
    return [f"{x[0]} {t}" for x in rows for t in x[4].split()]


def main(a):
    if a[:1] not in (["groups"], ["lists"], ["say"]):
        os.execv(sys.executable, [sys.executable, REAL, *a])
    m = re.fullmatch(r"([1-%d])/%d" % (PARTS, PARTS), os.environ.get("FSL_PART", ""))
    if not m:
        stop(f"FSL_PART must be 1/{PARTS} to {PARTS}/{PARTS}")
    k, rows = int(m[1]), uncut()
    part = cut(rows)[k - 1]
    if a[0] == "groups":
        print("\n".join("\t".join(x) for x in part))
        return 0
    if a[0] == "lists":
        for n, rs in (("uncut", rows), (f"part-{k}", part)):
            with open(os.path.join(a[1], n + ".files"), "w") as f:
                f.write("\n".join(sorted(files(rs))) + "\n")
        return 0
    with open(a[1], errors="replace") as f:
        t = re.findall(r"^TOTALS executed_binaries=(\d+) executed_tests=(\d+) ", f.read(), re.M)
    ran, tests = map(int, t[-1]) if t else (0, 0)
    print(f"FULL-SURFACE PART {k} of {PARTS}: {ran} files ran of {len(files(part))} files in this part ({tests} tests); the uncut list has {len(files(rows))}, each file in one part")
    return 0 if ran == len(files(part)) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
