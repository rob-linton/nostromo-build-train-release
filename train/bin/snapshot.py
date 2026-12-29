#!/usr/bin/env python3
"""snapshot.py: mirror the live build-train scripts into this repo's live/ folder (WP1).

Read-only on the live side. Copies by allow-list; never logs, state, receipts, backup copies, large or binary
files, or a file that matches a secret pattern (those are listed and skipped). A file that left the live side is
removed from live/. Prints one line per change and a final SNAPSHOT line; exit 0 always unless the repo is unusable.

usage: snapshot.py [--commit] [--push] [--repo DIR]
"""
import argparse
import hashlib
import os
import re
import shutil
import subprocess
import sys
import time

HOME = os.path.expanduser("~")
# (name in live/, source dir, recursive subdirs to include besides the top level[, ONLY: a pattern the file's name must
# match in full; without it the allow-list below decides])
SOURCES = [
    # 13 Dec 2026 (operator: "not all of the build train is under source control ... fix it"): the live units run scripts in
    # rr/lintcut/ (the scheduled runs, CodeQL upload) and rr/autoarm/, and rr/lane_six-durable/ is what restores /tmp/lane_six
    ("rr", "/var/tmp/example-lane/rr", ["lintcut", "autoarm", "lane_six-durable"]),
    ("arm_worker", "/var/tmp/example-lane/arm_worker", []),
    # 14 Dec 2026 (the Captain: "are all of the build train scripts now in the repo?"): the tip check that guards main and
    # integration (units l9-tc-main, l9-tc-int, l9-tc2-node_a, l9-tcstale) runs the scripts in lane-nine/tipcheck/
    # 14 Dec 2026 (L9: yes): offload/ holds vmrun.sh and bvm-queue.sh, which the lanes call to run cargo and flutter off node_c
    ("lane-nine", "/var/tmp/lane-nine", ["ca2", "tipcheck", "offload"]),
    ("lane-fleet", "/var/tmp/lane-fleet", []),
    ("lane_six", "/tmp/lane_six", []),
    # 22 Dec 2026 (L6): T:l2-web-build-s23-capture decodes this step source into /tmp/l6web.<pid>.sh on worker_b and runs it;
    # /tmp/lane_six holds ~6,900 other s-*.txt step sources, so only this one, by exact name
    ("lane_six", "/tmp/lane_six", [], r"s-l2web-519e\.txt"),
    ("units", os.path.join(HOME, ".config/systemd/user"), []),
    # 14 Dec 2026: every slot q() sources ec2/env-<host>.sh (host, key name in SSM, pool, known_hosts); they had no history
    ("build-train-gen1", "/var/tmp/build-train", ["ec2"]),
    # 14 Dec 2026: the lanes' WIP checkpoint units (l6-checkpoint, l1-ckpt) run these two scripts
    ("checkpoint-a", "/var/tmp/poc-l6-ckpt-tools", []),
    ("checkpoint-b", "/var/tmp", [], r"poc-l1-ckpt\.sh"),
    # 23 Dec 2026 (script_coverage MISSING): L6's worker_b load brake (Captain 23:49:05Z 22 Dec, observer YES) runs from the
    # lane root, whose ~100 other top-level files are one-offs: only this one, by exact name
    ("example-lane", "/var/tmp/example-lane", [], r"l6-load-brake\.sh"),
    # v3's own state folder holds logs, the store and the status page (rewritten every minute): only its control files, by
    # exact name. 9 Dec 2026: the reaper's never-list and mode, the guard's off switch and the engine's pin had no history.
    ("train-v3", os.path.join(HOME, "train-v3"), ["sched"], r"REAPER-NEVER|REAPER-MODE|SCHED-GUARD-OFF|HUNG-ROW-KNOWN-SLOW|PINNED"),
]


def host_sources(conf=os.path.join(os.path.dirname(os.path.abspath(__file__)), "host-mirror.conf"),
                 mirror=os.environ.get("HOST_MIRROR", "/var/tmp/bt-host-mirror")):
    """14 Dec 2026 (the Captain: the scripts on worker_b, node_a and node_b under version control too): host-mirror.sh copies
    the host-side train scripts named in host-mirror.conf to <mirror>/<host>/<subdir>/; each host is a source here,
    recorded in live/host-<host>/. -> [(live name, mirror dir, [subdirs])]"""
    hosts = {}
    try:
        for line in open(conf):
            f = line.split()
            if len(f) >= 5 and not line.startswith("#"):
                hosts.setdefault(f[0], [])
                if f[4] not in hosts[f[0]]:
                    hosts[f[0]].append(f[4])
    except OSError:
        return []
    return [("host-" + h, os.path.join(mirror, h), subs) for h, subs in sorted(hosts.items())]


SOURCES += host_sources()
# what counts as a script or a control file
EXT_OK = (".sh", ".py", ".md", ".service", ".timer", ".awk", ".tsv")
CONTROL_NAMES = re.compile(
    r"^(LOAD-HOLD|TL-CAP|SLOTPICK-[A-Z-]+|SLOT-EXCLUSIVE|PRIO-PRS\.txt|chain-order\.txt|hold-int\.txt|GUESTS|GUEST-CAPS|"
    r"MAIN-CHAIN-ON|MAIN-BATCH-ON|PICKER-ORDERED|VACUOUS-ON|ETXTBSY-PAIR-ON|pp-protect\.txt|arm-gates\.txt|"
    r"xo-go-oneoff\.txt|void-rows\.txt|build-vm-pool\.tsv|"
    # 9 Dec 2026: the scheduler's rule and pacing files, the class files and the signer's other inputs were not copied, so a
    # change to them had no history here and a rebuilt train could not be given the values it ran on. Exact names only: a
    # copy set aside (.reverted-<time>, .withdrawn-<time>, .tripped-<time>, .off-<time>, .bak-<who>-<time>) is not a match.
    r"SCHED-V3-(ON|SHADOW|READ|HEAD|FLOOR|PLACE|NEXT|CAPHEAD|LOAD1)|PICK-CHARGE-BY-KIND|PICK-GAP|PICK-LOAD-WEIGHT|"
    r"WHOLECRATE-WHEN-READY|WHOLECRATE-GATEROW|BACKLOG-CAP|TL-HOLD-INT|HOLD-INTEGRATION|HOLD-MAIN|"
    r"class-(release|members|onething)\.txt|hold-exempt\.txt|required-rows\.txt|automerge-stopped(\.int)?\.txt|"
    # 29 Dec 2026, A329: the CMake lock on the build machine has the program's own name, so no ending says what it is
    r"cmake)$")
SKIP_NAME = re.compile(
    r"(\.bak|\.pre-|\.prev|\.orig|\.new\d*$|\.tmp$|\.swp$|~$|\.log$|\.out$|\.json$|\.rc$|\.status$|\.lock|\.pid$|"
    r"^credentials|key|\.pem$|known_hosts|^seen-|^tags-|^waiting-|\.launch\.|^b[0-9a-z]*\.bundle$|"
    # the picker's waiter list is state, rewritten on every ask: it made every recorded change carry about a hundred lines
    r"^slotpick-waiters|"
    # 23 Dec 2026: the busy-slot tie-break's table is rebuilt every 10 min from the store (~6,200 lines); its builder
    # (rr/slot-expected-left-build.py) is recorded, the table is state
    r"^slot-expected-left\.tsv)", re.I)
UNIT_OK = re.compile(r"^(train-|l6-|l9-|l8-).*\.(service|timer)$")
MAX_BYTES = 1_000_000
SECRET = re.compile(
    rb"(ghp_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|AKIA[0-9A-Z]{16}|xox[baprs]-[A-Za-z0-9-]{10,}|"
    rb"-----BEGIN [A-Z ]*PRIVATE KEY-----|sk-ant-[A-Za-z0-9-]{10,}|aws_secret_access_key\s*=\s*\S{20,})")


# 13 Dec 2026: the switch files decide what runs per change and at the cut (CI-OFF, CLIPPY-AT-CUT, GATES34-SCHEDULED, the *-OFF
# kill switches, HOLD-<PR>.txt ...) and had no history. In rr/ every all-capitals name (optionally .txt) is a switch or control
# file; plus lane 6's change log CHANGES and the lower-case control lists by exact name. FLEET-LOGINS is never copied.
SWITCH = re.compile(r"^[A-Z][A-Z0-9]*(-[A-Z0-9]+)*(\.txt)?$")
CONTROL_TXT = re.compile(r"^(moved-to-cut|anchors-baseline|headgate-allow|security-gates|sign-first|keystone-first|"
                         r"autoone-cap-ignore|prior-fail-explained|cutready-heal-keep-step|window-migexempt-edits|"
                         r"gated-rows|moved-to-cut-keep)\.(txt|tsv)$")
NEVER = re.compile(r"^FLEET-LOGINS$")


def wanted(name, live_name, only=None):
    if SKIP_NAME.search(name) or NEVER.match(name):
        return False
    if live_name == "rr" and only is None and (SWITCH.match(name) or CONTROL_TXT.match(name)):
        return True
    if only is not None:
        return bool(re.match(r"^(?:%s)$" % only, name))
    if live_name == "units":
        return bool(UNIT_OK.match(name))
    return name.endswith(EXT_OK) or bool(CONTROL_NAMES.match(name))


def sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def collect():
    """-> {relative path in live/: source path}, [skipped (path, why)]"""
    out, skipped = {}, []
    for entry in SOURCES:
        live_name, src, subs = entry[:3]
        only = entry[3] if len(entry) > 3 else None
        if not os.path.isdir(src):
            skipped.append((src, "source folder absent"))
            continue
        dirs = [("", src)] + [(s, os.path.join(src, s)) for s in subs if os.path.isdir(os.path.join(src, s))]
        for rel, d in dirs:
            try:
                names = os.listdir(d)
            except OSError as e:
                skipped.append((d, f"unreadable: {e}"))
                continue
            for n in names:
                p = os.path.join(d, n)
                if os.path.islink(p) or not os.path.isfile(p) or not wanted(n, live_name, only):
                    continue
                try:
                    st = os.stat(p)
                    if st.st_size > MAX_BYTES:
                        skipped.append((p, f"over {MAX_BYTES} bytes"))
                        continue
                    with open(p, "rb") as f:
                        data = f.read()
                except OSError as e:
                    skipped.append((p, f"unreadable: {e}"))
                    continue
                if b"\0" in data[:8192]:
                    skipped.append((p, "binary"))
                    continue
                if SECRET.search(data):
                    skipped.append((p, "SECRET-PATTERN: not copied"))
                    continue
                out[os.path.join(live_name, rel, n) if rel else os.path.join(live_name, n)] = p
    return out, skipped




def isolate_flagged(git, repo, cand, scanned):
    """Which of these files (relative to live/) does the staged-secret scan flag? -> their paths (never the flagged
    text), or None when it cannot say: a group is flagged and neither of its halves is. By halves, so one flagged file
    among 150 takes about 16 scans and not 150. Leaves nothing staged."""
    def flagged(part):
        paths = [os.path.join("live", r) for r in part]
        subprocess.run(git + ["add", "--", *paths], check=True)
        bad = scanned().returncode != 0
        subprocess.run(git + ["reset", "-q", "--", *paths])
        if not bad:
            return []
        if len(part) == 1:
            return list(part)
        m = len(part) // 2
        a, b = flagged(part[:m]), flagged(part[m:])
        return None if a is None or b is None or not (a or b) else a + b
    return (flagged(list(cand)) or None) if cand else None


def put_back(git, repo, rel):
    """Leave a flagged file out of the record: its copy in live/ goes back to the last recorded form (or is deleted when
    it was never recorded), so the checkout is clean and the flagged text is not kept in the repo's folder."""
    path = os.path.join(repo, "live", rel)
    r = subprocess.run(git + ["show", "HEAD:" + os.path.join("live", rel)], capture_output=True)
    if r.returncode == 0:
        with open(path, "wb") as f:
            f.write(r.stdout)
    else:
        try:
            os.remove(path)
        except OSError:
            pass


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--commit", action="store_true")
    ap.add_argument("--push", action="store_true")
    ap.add_argument("--repo", default=os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
    a = ap.parse_args()
    live = os.path.join(a.repo, "live")
    os.makedirs(live, exist_ok=True)
    files, skipped = collect()
    changed, added, removed = [], [], []
    for rel, src in sorted(files.items()):
        dst = os.path.join(live, rel)
        try:
            if os.path.exists(dst):
                if sha(dst) == sha(src):
                    continue
                changed.append(rel)
            else:
                added.append(rel)
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.copyfile(src, dst + ".snap-tmp")
            os.replace(dst + ".snap-tmp", dst)
        except OSError as e:   # a file edited or removed while we read it: next pass picks it up
            skipped.append((src, f"copy failed: {e}"))
            for lst in (added, changed):   # not copied, so not part of this pass (25 Dec 2026: a hold file lifted in between ended the pass before its commit)
                if rel in lst:
                    lst.remove(rel)
    for root, _dirs, names in os.walk(live):
        for n in names:
            rel = os.path.relpath(os.path.join(root, n), live)
            if rel not in files and n != "SKIPPED.txt":
                os.remove(os.path.join(root, n))
                removed.append(rel)
    with open(os.path.join(live, "SKIPPED.txt"), "w") as f:
        f.write("# files the snapshot saw and did not copy (path, reason); regenerated each pass\n")
        for p, why in sorted(skipped):
            if "SECRET" in why or "unreadable" in why or "absent" in why or "copy failed" in why:
                f.write(f"{p}\t{why}\n")
    for kind, lst in (("ADDED", added), ("CHANGED", changed), ("REMOVED", removed)):
        for rel in lst[:200]:
            print(kind, rel)
    print(f"SNAPSHOT files={len(files)} added={len(added)} changed={len(changed)} removed={len(removed)} "
          f"skipped={len(skipped)} utc={time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}")
    if not a.commit:
        return 0
    git = ["git", "-C", a.repo]
    subprocess.run(git + ["add", "-A", "live"], check=True)
    if subprocess.run(git + ["diff", "--cached", "--quiet", "--", "live"]).returncode == 0:
        print("SNAPSHOT-COMMIT nothing to commit")
        return 0
    # the fleet's own staged-secret scan (product repo), when it is on this box. A finding no longer stops the whole
    # record: the flagged file(s) are found by staging one file at a time, LEFT OUT (their copy put back to the last
    # recorded form), named in live/SKIPPED.txt, and the rest is committed. 9 Dec 2026 03:40Z: one false match in one of
    # lane 6's scripts (a row name ending in "key" beside a commit id) stopped every file's record for twenty minutes and
    # left the checkout with uncommitted files, which stops an ordinary pull. Fail closed where it cannot isolate: if
    # no single file is flagged yet the whole set is, nothing is committed (rc 3).
    scan = os.environ.get("SNAPSHOT_SECRET_SCAN") or os.path.expanduser("~/src/sample_project/scripts/secret-scan-staged.sh")
    if os.path.exists(scan):
        def scanned():
            return subprocess.run(["bash", scan], cwd=a.repo, capture_output=True, text=True)
        r = scanned()
        if r.returncode != 0:
            # every file that differs from the record, not only this pass's: a pass that was blocked leaves its copies in
            # live/, the next pass finds them unchanged and would never name the flagged one (30 Dec 2026, 02:30 to
            # 02:50 AEDT: 86 files in one pass, then three passes blocked by one script of the first). Removed files
            # cannot carry a secret into the record and are not tried.
            out = subprocess.run(git + ["diff", "--cached", "--name-only", "-z", "--no-renames", "--diff-filter=d", "--", "live"],
                                 capture_output=True, text=True, check=True).stdout
            cand = [os.path.relpath(x, "live") for x in out.split("\0") if x and x != "live/SKIPPED.txt"]
            subprocess.run(git + ["reset", "-q", "--", "live"])
            flagged = isolate_flagged(git, a.repo, cand, scanned)
            if flagged is None:
                print("SNAPSHOT-SECRET-SCAN-BLOCKED rc", r.returncode, "files in this pass:", len(added) + len(changed),
                      "(no single file could be named; the scan's own text is never printed here: run it by hand to read it)")
                return 3
            for rel in flagged:
                put_back(git, a.repo, rel)
                print("SNAPSHOT-SECRET-SCAN-SKIPPED", rel)
            with open(os.path.join(live, "SKIPPED.txt"), "a") as f:
                for rel in flagged:
                    f.write(f"live/{rel}\tSECRET-SCAN: flagged by the staged-secret scan; not recorded this pass\n")
            subprocess.run(git + ["add", "-A", "live"], check=True)
            r2 = scanned()
            if r2.returncode != 0:                       # still flagged with those files out: do not guess further
                subprocess.run(git + ["reset", "-q", "--", "live"])
                print("SNAPSHOT-SECRET-SCAN-BLOCKED rc", r2.returncode, "after leaving out", len(flagged), "file(s)",
                      "(the scan's own text is never printed here)")
                return 3
            added = [x for x in added if x not in flagged]
            changed = [x for x in changed if x not in flagged]
            print("SNAPSHOT-SECRET-SCAN ok with", len(flagged), "file(s) left out")
            if subprocess.run(git + ["diff", "--cached", "--quiet", "--", "live"]).returncode == 0:
                print("SNAPSHOT-COMMIT nothing to commit")
                return 0
        else:
            print("SNAPSHOT-SECRET-SCAN ok")
    n = len(added) + len(changed) + len(removed)
    names = ", ".join((changed + added + removed)[:6]) + (" ..." if n > 6 else "")
    body = "\n".join([f"changed {r} sha256={sha(os.path.join(live, r))[:12]}" for r in changed[:100]] +
                     [f"added {r} sha256={sha(os.path.join(live, r))[:12]}" for r in added[:100]] +
                     [f"removed {r}" for r in removed[:100]])
    msg = f"live: {n} file(s) changed on the fleet box ({names})\n\nRecorded by snapshot.py from the live train folders.\n\n{body}\n"
    subprocess.run(git + ["commit", "-q", "-m", msg, "--", "live"], check=True)
    print("SNAPSHOT-COMMIT", subprocess.run(git + ["rev-parse", "--short", "HEAD"], capture_output=True, text=True).stdout.strip())
    if a.push:
        r = subprocess.run(git + ["push", "-q", "origin", "HEAD"], capture_output=True, text=True)
        print("SNAPSHOT-PUSH rc", r.returncode, r.stderr.strip()[-200:])
    return 0


if __name__ == "__main__":
    sys.exit(main())
