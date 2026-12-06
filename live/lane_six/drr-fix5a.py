#!/usr/bin/env python3
# source: /var/tmp/example-lane/rr/detached-rr.py sha256:2b00e124c8c3 (synced 3 Dec 2026, base for item B; edited copy, paths via buildtrain.env)
"""L6 plan B: run `build-train.sh remote-run` DETACHED on the build host, so a fleet-box network drop cannot kill it.

Usage: detached-rr.py <tag> remote-run --lane l6 --sha <40hex> -- '<cmd>'
It runs scripts/build_train.py unchanged (same queue, same lock, same disk guard, same worktree guard, same
REMOTE-RUN START/END receipts). The ONE change: the long-lived ssh session that holds the host lock is replaced by a
short ssh that starts the same remote command under `setsid nohup` on the host, with stdin a pipe that never closes
(so the queue program neither leaves the queue nor releases early), output to ~/review_lane/detached/<tag>.log.
The final line of that log is `DETACHED-END rc=<n>`. Poll it with poll-detached.sh <tag>.
"""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import btenv; btenv.load()

import runpy
import shlex
import subprocess
import sys

tag = sys.argv[1]
assert tag.replace("-", "").replace("_", "").isalnum(), "tag: letters, digits, - and _ only"
argv = sys.argv[2:]
repo = os.environ["BT_SAMPLE_PROJECT"]
real_popen = subprocess.Popen


class Launched:
    def __init__(self, rc):
        self.returncode, self.stdin = rc, None

    def wait(self, timeout=None):
        return self.returncode

    def poll(self):
        return self.returncode


def _end_tail(log):
    """Shell run on the host after the row's command. L6 3 Dec (item B fix 5, L8 train-plan D3): every q() step ends with
    `echo "== rc=$r <label>"`, so the command's own rc was always 0 and a row whose step failed still ended DETACHED-END rc=0
    (cover15521gf384-e9189c02-8: "== rc=1 T:check-tests-lane", then END rc=0). The END line now carries the worst step rc
    (never lower than the command's own rc) and steps=<unique step lines> step_red=<steps with rc != 0>."""
    return (f'l6st=$(grep -aE "^== rc=[0-9]+ " "{log}" | sort -u); l6n=$(printf "%s" "$l6st" | grep -c .); '
            f'l6red=$(printf "%s" "$l6st" | grep -vc "^== rc=0 "); '
            f'l6w=$(printf "%s" "$l6st" | sed -E "s/^== rc=([0-9]+) .*/\\1/" | sort -n | tail -n 1); '
            f'[ "${{l6w:-0}}" -gt "$rc" ] && rc=$l6w; '
            f'echo "DETACHED-END rc=$rc utc=$(date -u +%FT%TZ) steps=$l6n step_red=$l6red"')


def popen(args, *a, **kw):
    if kw.get("stdin") is subprocess.PIPE and isinstance(args, list) and args and str(args[-1]).startswith("env BVM_LOCK="):
        run_cmd = args[-1]
        log = f"$HOME/review_lane/detached/{tag}.log"; scr = f"$HOME/review_lane/detached/{tag}.sh"
        inner = ("exec 3< <(sleep 86400); sp=$!; " + run_cmd +
                 ' <&3; rc=$?; kill $sp 2>/dev/null; ' + _end_tail(log))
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
    ld = os.path.join(os.environ.get("BT_STATE", "/var/tmp/example-lane/rr"), "launch"); os.makedirs(ld, exist_ok=True)
    sha = argv[argv.index("--sha") + 1] if "--sha" in argv else ""
    rec = {"tag": tag, "sha": sha, "slot": os.environ.get("L6_SLOT", ""), "t": int(time.time()),
           "script": os.environ["L6_LAUNCH_SCRIPT"], "args": os.environ.get("L6_LAUNCH_ARGS", ""),
           "env": os.environ.get("L6_LAUNCH_ENV", ""), "heavy": os.environ.get("L6_LAUNCH_HEAVY", "0"),
           "launch_id": os.environ.get("L6_LAUNCH_ID", ""),
           "lane": os.environ.get("BUILD_TRAIN_LANE", "")}   # item B: the queue lane after slot_tier.py, so a move keeps it
    with open(f"{ld}/{tag}.json.new", "w") as f: json.dump(rec, f)
    os.replace(f"{ld}/{tag}.json.new", f"{ld}/{tag}.json")


# L9 3 Dec (XO/Captain, Program A outranks B): the row's build-VM queue tier (slot_tier.py: union, then prio = main-based or
# cut-proof or rr/PRIO-PRS.txt, then the rest). Sets BUILD_TRAIN_LANE only when unset; any error leaves first-come.
try:
    import importlib.util as _iu  # by file path: sys.path is not touched, so build_train's imports are unchanged
    _sp = _iu.spec_from_file_location("slot_tier", os.path.join(os.path.dirname(os.path.abspath(__file__)), "slot_tier.py"))
    _st = _iu.module_from_spec(_sp); _sp.loader.exec_module(_st); _st.apply(tag, argv, repo, sys.stderr)
except Exception as e:
    sys.stderr.write(f"SLOT-TIER-SKIP tag={tag} {type(e).__name__}: {e}\n")


# L6 3 Dec (item B, fault 4): a launch that build_train.py refuses BEFORE the remote starts (the 131071-byte ssh-argument
# check, a failed push, a dirs problem) printed its reason into <tag>.launch.out only. q() echoes that file's last line cut
# to 40 characters and queue-X-gated-nx.sh keeps only DETACHED-LAUNCH|ERROR|Error lines, so the launcher printed nothing
# and no launch record was written. Such a launch now ends with one line, "DETACHED-LAUNCH rc=<n> ERROR <reason>", so every
# q() launcher shows it. The reason is build_train's last "remote-run: ..." line (else its last stderr line).
class _Tee:
    def __init__(self, w):
        self.w, self.buf, self.seen, self.reason, self.last = w, "", False, "", ""

    def write(self, s):
        self.buf += s
        *done, self.buf = self.buf.split("\n")
        for ln in done:
            if ln.startswith("DETACHED-LAUNCH rc="): self.seen = True
            if ln.startswith("remote-run:"): self.reason = ln
            if ln.strip(): self.last = ln
        return self.w.write(s)

    def __getattr__(self, k):
        return getattr(self.w, k)


subprocess.Popen = popen
os.chdir(repo)
sys.argv = [f"{repo}/scripts/build_train.py"] + argv
sys.stderr = _tee = _Tee(sys.stderr)
_rc = 0
try:
    runpy.run_path(f"{repo}/scripts/build_train.py", run_name="__main__")
except SystemExit as e:
    if isinstance(e.code, str): sys.stderr.write(e.code + "\n")
    _rc = e.code if isinstance(e.code, int) else (0 if e.code is None else 1)
except BaseException:   # a crash: keep its traceback, then the launch line
    import traceback; traceback.print_exc(); _rc = 1
if _rc and not _tee.seen:
    sys.stderr.write(f"DETACHED-LAUNCH rc={_rc} ERROR {_tee.reason or _tee.last or 'build_train.py ended before the launch'}\n")
sys.stderr.flush()
sys.exit(_rc)
