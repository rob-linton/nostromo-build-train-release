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
# L6 8 Dec (XO 15:18 AEDT, observer; census: 13 rows refused since 6 Dec by build_train's one-ssh-argument check, among them
# gated85671*, gated86004*, l2deny16006 and l2t16011c, all silent): a row command over L6_STDIN_AUTO_BYTES (default 32768;
# build_train's wrapping can triple it before its 131,071-byte check) goes in as the row's INPUT FILE, exactly as
# --stdin-input does (written 0600 and sha256-checked by the host prefix in popen() below), and the argument build_train sees
# becomes `bash "$HOME/review_lane/detached/<tag>.in"`. One file, so every path is covered: slot q(), the mover, cover rows.
# A smaller command, an explicit --stdin-input and any argv without exactly one word after "--" are unchanged.
if STDIN_DATA is None and "--" in argv and argv.index("--") == len(argv) - 2:
    _c = argv[-1].encode()
    if len(_c) > int(os.environ.get("L6_STDIN_AUTO_BYTES", "32768")):
        STDIN_DATA = _c
        # L6 12 Dec (L9 ruling, shape (a)): the signer's COLLECT (autosign-l9.py:140-150) reads the row LOG from line 1 up to the
        # first `^== rc=[0-9]+ ` line for the "case T:<label> in " blocks; the .in form hid them (l6nx15546-e52949e2-4: 17/17 green,
        # 0 blocks, uncredited). So the row first cats the decoded .in into the log byte for byte, unprefixed, before any step
        # runs, exactly the text the inline form echoes. If a line of it would itself end the collect region, it is not catted
        # and the log says so. The command's rc is still the rc of `bash <tag>.in`.
        _inf = f'"$HOME/review_lane/detached/{tag}.in"'
        argv[-1] = (f"if grep -qE \"^== rc=[0-9]+ \" {_inf}; then echo \"DETACHED-IN-HEADER-SKIPPED tag={tag}: the input has a "
                    f"step-result line\"; else cat {_inf}; echo; fi; bash {_inf}")
        sys.stderr.write(f"DETACHED-STDIN-AUTO tag={tag}: the {len(_c)}-byte row command goes in as the row input file\n")
# L6 8 Dec (XO 15:18 AEDT, observer; with -54; CANDIDATE): layer 1 of the placement line. Every call that reaches this launcher
# writes exactly ONE line to rr/placements.log (format in rr/placed.sh) at exit, from atexit and on SIGTERM (`timeout 200`):
# LAUNCHED <tag> <host> <slot> after DETACHED-LAUNCH rc=0, else NOT-LAUNCHED why=refused (remote-run's refusal, or a host
# rc != 0) or why=error, with the first refusing line printed through this process (stdout/stderr are teed for it).
import atexit, signal, time, re as _l6re
_L6P = {"done": False, "host": None, "first": None, "refused": False}
_L6P_RX = _l6re.compile(r"remote-run:|DETACHED-LAUNCH-ERROR|DETACHED-LAUNCH rc=[1-9]|SLOT-TIER-LOAD-FAIL|ERROR|Error")
class _L6Tee:
    def __init__(self, s): self._s = s
    def write(self, x):
        if _L6P["first"] is None:
            for ln in str(x).splitlines():
                if _L6P_RX.search(ln):
                    _L6P["first"] = ln.strip(); break
        return self._s.write(x)
    def __getattr__(self, a): return getattr(self._s, a)
sys.stdout, sys.stderr = _L6Tee(sys.stdout), _L6Tee(sys.stderr)
def _l6_place_exit():
    if _L6P["done"]:
        return
    _L6P["done"] = True
    try:
        sha = argv[argv.index("--sha") + 1] if "--sha" in argv else ""
        pr = os.environ.get("L6_PLACE_PR", "")
        pr = pr if pr.isdigit() and pr.lstrip("0") else "-"
        ts = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        # <tag> is the SAME string in both forms for one row: <stem>-<h8>, never the slot (pin 1 with -54); the slot is its own field
        rtag, slot = (tag.rsplit("-", 1) if tag.count("-") >= 2 else (tag, "?"))
        if _L6P["host"]:
            line = f"{ts} LAUNCHED {rtag} {_L6P['host']} {os.environ.get('L6_SLOT') or slot} pr={pr} head={sha[:8]}"
        else:
            first = _L6P["first"] or "detached-rr ended with no launch and no refusing line"
            why = "refused" if (_L6P["refused"] or first.startswith("remote-run:") or "DETACHED-LAUNCH" in first) else "error"
            first = " ".join(first.split())[:300]
            line = f"{ts} NOT-LAUNCHED {rtag} pr={pr} head={sha[:8]} why={why} :: {first}"
        # B (observer): ONE write(2) of the whole line on an O_APPEND descriptor (as the shell printf), so two launchers
        # ending in the same second never interleave. A: any failure is one stderr line below; the launch is unaffected.
        _fd = os.open(os.environ.get("L6_PLACEMENTS", "/var/tmp/example-lane/rr/placements.log"), os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o664)
        try:
            os.write(_fd, (line[:4000] + "\n").encode())
        finally:
            os.close(_fd)
        # L6 8 Dec 06:5xZ (-54 LIVE FAULT): NO echo into launch.out. Every slot q() prints `$tag $(tail -n 1 $tag.launch.out)` and its
        # callers (union-check.sh, lp.sh res, the row launchers) look for "DETACHED-LAUNCH rc=0" there; a PLACEMENT echo after it hid the
        # launch line and the union launcher relaunched unions that had launched. The line is in placements.log only.
    except Exception as e:
        try:   # a failure note must not become launch.out's last line either: it goes to a side file
            with open(os.environ.get("L6_PLACEMENTS", "/var/tmp/example-lane/rr/placements.log") + ".fail", "a") as _ff:
                _ff.write(f"{time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())} PLACEMENT-WRITE-FAIL tag={tag} {type(e).__name__}: {e} (launch unaffected)\n")
        except Exception:
            pass
def _l6_term(signum, frame):
    # Fix 2 (XO 16:06): the handler never changes what a stop does. Write the one line, put back the default action, then send
    # the same signal to this process again, so it dies by that signal exactly as it does with no handler (no SystemExit, no
    # cleanup code run that did not run before).
    if _L6P["first"] is None:
        _L6P["first"] = "launcher killed by SIGTERM before any launch result"
    _l6_place_exit()
    signal.signal(signum, signal.SIG_DFL)
    os.kill(os.getpid(), signum)
atexit.register(_l6_place_exit)
# Only when TERM has its default action: an inherited SIG_IGN stays ignored, as today.
if signal.getsignal(signal.SIGTERM) == signal.SIG_DFL:
    signal.signal(signal.SIGTERM, _l6_term)
repo = "/home/reviewer/src/sample_project6"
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
        inner = pre + ("exec 3< <(sleep 86400); sp=$!; " + run_cmd +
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
        if r.returncode == 0:   # L6 8 Dec (CANDIDATE): layer 1 records the host for the LAUNCHED line
            _L6P["host"] = next((str(x).split("@", 1)[1] for x in args if "@" in str(x) and " " not in str(x)), "?")
        else:
            _L6P["refused"] = True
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
