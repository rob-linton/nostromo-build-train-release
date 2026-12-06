#!/usr/bin/env python3
"""L6 plan B: run `build-train.sh remote-run` DETACHED on the build host, so a fleet-box network drop cannot kill it.

Usage: detached-rr.py <tag> remote-run --lane l6 --sha <40hex> -- '<cmd>'
It runs scripts/build_train.py unchanged (same queue, same lock, same disk guard, same worktree guard, same
REMOTE-RUN START/END receipts). The ONE change: the long-lived ssh session that holds the host lock is replaced by a
short ssh that starts the same remote command under `setsid nohup` on the host, with stdin a pipe that never closes
(so the queue program neither leaves the queue nor releases early), output to ~/review_lane/detached/<tag>.log.
The final line of that log is `DETACHED-END rc=<n>`. Poll it with poll-detached.sh <tag>.
"""
import os
import runpy
import shlex
import subprocess
import sys

tag = sys.argv[1]
assert tag.replace("-", "").replace("_", "").isalnum(), "tag: letters, digits, - and _ only"
argv = sys.argv[2:]
# L9 4 Dec (XO GO, #85378: a 185,673-byte union command was refused before launch). --stdin-input, BEFORE "--", is handled
# HERE, not by build_train (whose own flag needs --detach): this launcher reads its stdin and the host script below writes it to
# ~/review_lane/detached/<tag>.in (mode 0600, sha256-checked) before the row starts; the row command names that file. A
# command over one ssh argument goes in as data, never as an argument. Without the flag nothing changes.
STDIN_DATA = None
_dd = argv.index("--") if "--" in argv else len(argv)
if "--stdin-input" in argv[:_dd]:
    argv.remove("--stdin-input")
    STDIN_DATA = sys.stdin.buffer.read()
    if not STDIN_DATA:
        sys.stderr.write(f"DETACHED-LAUNCH-ERROR tag={tag}: --stdin-input: nothing on stdin\n")
        sys.stderr.write(f"DETACHED-LAUNCH rc=2 tag={tag} log=~/review_lane/detached/{tag}.log\n")
        sys.exit(2)
# L6 7 Dec (C-C1 (1a), XO ruling): build_train.py, and the build-vm-queue.sh it ships to the host over ssh, run from a PINNED
# worktree of the fleet clone kept on a main commit (bt-main), not from the clone's own working tree (a lane branch 254 commits
# behind main had no guest tier in the host queue). It is moved only by repin-bt.sh at a named minute, never per launch; the clone
# itself is not touched. A missing pin refuses the launch (rc 4). Every slot log's first line names what ran:
# "BUILD-TRAIN-SHA=<pin HEAD> build_train.py=<sha256-12> build-vm-queue.sh=<sha256-12>". Undo: restore the .bak of this file.
repo = os.environ.get("L6_BT_REPO_TEST_ONLY", "/var/tmp/example-lane/bt-main")


def _bt_line():
    import hashlib
    if not os.path.isfile(f"{repo}/scripts/build_train.py"):
        sys.stderr.write(f"BT-MISSING tag={tag}: {repo} has no scripts/build_train.py: not launched\n"
                         f"DETACHED-LAUNCH rc=4 tag={tag} bt-missing\n")
        raise SystemExit(4)
    head = subprocess.run(["git", "-C", repo, "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip() or "?"
    h = lambda p: hashlib.sha256(open(f"{repo}/scripts/{p}", "rb").read()).hexdigest()[:12] if os.path.isfile(f"{repo}/scripts/{p}") else "missing"
    line = f"BUILD-TRAIN-SHA={head} build_train.py={h('build_train.py')} build-vm-queue.sh={h('build-vm-queue.sh')}"
    sys.stderr.write(line + "\n")
    return line


BT_LINE = _bt_line()
real_popen = subprocess.Popen


class Launched:
    def __init__(self, rc):
        self.returncode, self.stdin = rc, None

    def wait(self, timeout=None):
        return self.returncode

    def poll(self):
        return self.returncode


def popen(args, *a, **kw):
    if kw.get("stdin") is subprocess.PIPE and isinstance(args, list) and args and str(args[-1]).startswith("env BVM_LOCK="):
        run_cmd = args[-1]
        pre = ""
        if STDIN_DATA is not None:   # L9 4 Dec: the row's input file, written (0600) and checked before the row starts
            import base64, hashlib
            inf = f"$HOME/review_lane/detached/{tag}.in"
            pre = (f'( umask 077; base64 -d > "{inf}" ) <<\'L6_IN_EOF\'\n' + base64.encodebytes(STDIN_DATA).decode() + "L6_IN_EOF\n"
                   f'[ "$(sha256sum < "{inf}" | cut -c1-64)" = {hashlib.sha256(STDIN_DATA).hexdigest()} ] || '
                   f'{{ echo "DETACHED-INPUT-BAD tag={tag}: {inf} does not hash to the launch data"; '
                   f'echo "DETACHED-END rc=2 utc=$(date -u +%FT%TZ)"; exit 2; }}\n')
        inner = f"echo {shlex.quote(BT_LINE)}\n" + pre + ("exec 3< <(sleep 86400); sp=$!; " + run_cmd +
                 ' <&3; rc=$?; kill $sp 2>/dev/null; echo "DETACHED-END rc=$rc utc=$(date -u +%FT%TZ)"')
        log = f"$HOME/review_lane/detached/{tag}.log"; scr = f"$HOME/review_lane/detached/{tag}.sh"
        # L6 2 Dec 23:1xZ (XO MAJOR, #85120 class; L9 note (a)): the script travels on ssh's STDIN, not in the ssh argument.
        # The old outer `bash -c {shlex.quote(inner)}` re-wrapped build_train's checked command AFTER its ssh_arg_problem()
        # check, so a long multi-label row became one argument over the kernel's 131,072-byte limit (E2BIG, no launch).
        outer = (f'mkdir -p "$HOME/review_lane/detached" && [ ! -e "{log}" ] && cd "$HOME" && cat > "{scr}" && '
                 f'setsid -f nohup bash "{scr}" > "{log}" 2>&1 < /dev/null && echo "DETACHED-LAUNCHED"')
        # setsid -f, not `&`: a backgrounded AND-list kept ssh's stdout open and the launching ssh hung (01:5xZ).
        cmd = list(args[:-1]) + [outer]
        big = max(len(str(x).encode()) for x in cmd)
        if big >= 131072:
            sys.stderr.write(f"DETACHED-LAUNCH-ERROR tag={tag}: one ssh argument is {big} bytes (limit 131072): not launched\n")
            sys.stderr.write(f"DETACHED-LAUNCH rc=7 tag={tag} log=~/review_lane/detached/{tag}.log\n")
            return Launched(7)
        try:
            r = subprocess.run(cmd, input=inner, capture_output=True, text=True, timeout=120)
        except Exception as e:
            sys.stderr.write(f"DETACHED-LAUNCH-ERROR tag={tag}: {type(e).__name__}: {e}\n")
            sys.stderr.write(f"DETACHED-LAUNCH rc=99 tag={tag} log=~/review_lane/detached/{tag}.log\n")
            return Launched(99)
        sys.stderr.write(r.stdout + r.stderr)
        sys.stderr.write(f"DETACHED-LAUNCH rc={r.returncode} tag={tag} log=~/review_lane/detached/{tag}.log\n")
        if r.returncode == 0:
            try: save_launch_record()
            except Exception as e: sys.stderr.write(f"LAUNCH-RECORD-FAIL {e}\n")
        return Launched(r.returncode)
    return real_popen(args, *a, **kw)


# L6 2 Dec (XO 03:52): save how this row was launched beside its tag (slotdefault.sh exports it), for slot-mover.py.
# Written only after DETACHED-LAUNCH rc=0, so a launch that failed is never taken for a queued row.
def save_launch_record():
    if not os.environ.get("L6_LAUNCH_SCRIPT"):
        return
    import json, time
    ld = "/var/tmp/example-lane/rr/launch"; os.makedirs(ld, exist_ok=True)
    sha = argv[argv.index("--sha") + 1] if "--sha" in argv else ""
    rec = {"tag": tag, "sha": sha, "slot": os.environ.get("L6_SLOT", ""), "t": int(time.time()),
           "script": os.environ["L6_LAUNCH_SCRIPT"], "args": os.environ.get("L6_LAUNCH_ARGS", ""),
           "env": os.environ.get("L6_LAUNCH_ENV", ""), "heavy": os.environ.get("L6_LAUNCH_HEAVY", "0"),
           "launch_id": os.environ.get("L6_LAUNCH_ID", "")}
    with open(f"{ld}/{tag}.json.new", "w") as f: json.dump(rec, f)
    os.replace(f"{ld}/{tag}.json.new", f"{ld}/{tag}.json")


# L9 3 Dec (XO/Captain, Program A outranks B): the row's build-VM queue tier (slot_tier.py: union, then prio = main-based or
# cut-proof or rr/PRIO-PRS.txt, then the rest). Sets BUILD_TRAIN_LANE only when unset; any error leaves first-come.
# L8 5 Dec (observer 11:30 GUEST ROUTE, fail-closed): slot_tier.apply() holds the guest row gate (DENY/CAP/UNKNOWN -> rc 3), so
# a slot_tier.py that fails to LOAD refuses the row (rc 3, like the gate) instead of launching it ungated. An error inside
# apply() keeps its first-come handling. Test: rr/stage-guest-l8/test-slot-tier-failclosed.sh.
try:
    import importlib.util as _iu  # by file path: sys.path is not touched, so build_train's imports are unchanged
    _sp = _iu.spec_from_file_location("slot_tier", os.path.join(os.path.dirname(os.path.abspath(__file__)), "slot_tier.py"))
    _st = _iu.module_from_spec(_sp); _sp.loader.exec_module(_st)
except Exception as e:
    sys.stderr.write(f"SLOT-TIER-LOAD-FAIL tag={tag} {type(e).__name__}: {e}: not launched (the guest gate is in slot_tier)\n"
                     f"DETACHED-LAUNCH rc=3 tag={tag} slot-tier-load-fail\n")
    raise SystemExit(3)
try:
    _st.apply(tag, argv, repo, sys.stderr)
except Exception as e:
    sys.stderr.write(f"SLOT-TIER-SKIP tag={tag} {type(e).__name__}: {e}\n")
subprocess.Popen = popen
os.chdir(repo)
sys.argv = [f"{repo}/scripts/build_train.py"] + argv
runpy.run_path(f"{repo}/scripts/build_train.py", run_name="__main__")
