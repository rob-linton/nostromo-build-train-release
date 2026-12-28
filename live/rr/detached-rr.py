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
# A smaller command and an explicit --stdin-input are unchanged.
# L6 12 Dec (XO order: no row may be silently dropped because its command is too big for one ssh argument). Three rows were
# refused by build_train's check although they reached this block with ONE word after "--" and the auto path in place:
# l6gw15871-e1217818 (133,978 B wrapped), l6gx16239-792903cc (132,425 B) and l6one16311-655786ae (137,855 B). Their commands
# were UNDER 32,768 raw bytes (l6one16311 rebuilt offline: 29,753 B; build_train's own remote_run_cmd made it 136,565 B). Why:
# build_train puts the command into its remote script three times (the setsid line, the perl fallback and the START receipt,
# quoted once more), then quotes the whole script once more for BVM_CMD, so a plain byte costs 3 bytes and each single quote 87.
# So the trigger is now ALSO the wrapped size, estimated the same way (_l6_wrapped_estimate), plus an allowance for the fixed
# rest of the script (15-17 KB measured; L6_WRAP_ALLOWANCE_BYTES, default 32768), against the same 131,071-byte limit. And it
# applies to ANY number of words after "--": several words go into the .in as shlex.join(words), the exact text remote-run
# runs for several words (build_train remote_run_command_text). A command under both checks is unchanged, byte for byte.
L6_GNUT = ('if [ -x /usr/bin/gnutimeout ] && ! timeout --version 2>/dev/null | head -n 1 | grep -q "GNU coreutils"; then '
           'l6gt="$HOME/review_lane/gnut"; mkdir -p "$l6gt" && printf \'%s\\n\' \'#!/bin/sh\' '
           '\'PATH=${PATH#"$HOME/review_lane/gnut:"}; export PATH\' \'exec /usr/bin/gnutimeout "$@"\' > "$l6gt/timeout.$$" && '
           'chmod 755 "$l6gt/timeout.$$" && mv -f "$l6gt/timeout.$$" "$l6gt/timeout" && PATH="$l6gt:$PATH" && export PATH; fi\n')
L6_SSH_ARG_MAX = 131071   # build_train SSH_ARG_MAX (Linux MAX_ARG_STRLEN less 1)
# L6-AUTO-IN-BEGIN


def _l6_wrapped_estimate(words):
    """Bytes the command adds to build_train's run_cmd: its text 3 times (one copy shlex-quoted again), then the whole
    script shlex-quoted once more (each ' becomes '"'"', 4 bytes more). build_train's fixed part is not counted here."""
    t = ("bash -c " + shlex.quote(words[0])) if len(words) == 1 else shlex.join(words)
    body = t + t + shlex.quote(t)
    return len(body.encode()) + 4 * body.count("'") + 2


def _l6_auto_in(tag, argv, env):
    """(data, argv, lines). data = the row's .in bytes, or None when nothing changes; argv = what build_train then sees;
    lines = what to print on stderr. Pure: no I/O."""
    if "--" not in argv or argv.index("--") == len(argv) - 1:
        return None, argv, []
    dd = argv.index("--")
    words = argv[dd + 1:]
    c = (words[0] if len(words) == 1 else shlex.join(words)).encode()
    est = _l6_wrapped_estimate(words) + int(env.get("L6_WRAP_ALLOWANCE_BYTES", "32768"))
    over_raw = len(c) > int(env.get("L6_STDIN_AUTO_BYTES", "32768"))
    if not over_raw and est <= L6_SSH_ARG_MAX:
        return None, argv, []
    # L6 12 Dec (L9 ruling, shape (a)): the signer's COLLECT (autosign-l9.py:140-150) reads the row LOG from line 1 up to the
    # first `^== rc=[0-9]+ ` line for the "case T:<label> in " blocks; the .in form hid them (l6nx15546-e52949e2-4: 17/17 green,
    # 0 blocks, uncredited). So the row first cats the decoded .in into the log byte for byte, unprefixed, before any step
    # runs, exactly the text the inline form echoes. If a line of it would itself end the collect region, it is not catted
    # and the log says so. The command's rc is still the rc of `bash <tag>.in`.
    inf = f'"$HOME/review_lane/detached/{tag}.in"'
    cmd = (f"if grep -qE \"^== rc=[0-9]+ \" {inf}; then echo \"DETACHED-IN-HEADER-SKIPPED tag={tag}: the input has a "
           f"step-result line\"; else cat {inf}; echo; fi; bash {inf}")
    lines = [f"DETACHED-STDIN-AUTO tag={tag}: the {len(c)}-byte row command goes in as the row input file\n",
             f"DETACHED-STDIN-AUTO-WHY tag={tag}: words={len(words)} raw={len(c)} wrapped-estimate={est} "
             f"limit={L6_SSH_ARG_MAX} trigger={'raw-size' if over_raw else 'wrapped-size'}\n"]
    return c, argv[:dd + 1] + [cmd], lines
# L6-AUTO-IN-END


if STDIN_DATA is None:
    _c, _argv, _lines = _l6_auto_in(tag, argv, os.environ)
    if _c is not None:
        STDIN_DATA = _c
        argv[:] = _argv
        for _ln in _lines:
            sys.stderr.write(_ln)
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


# A274 (L6 25 Dec 2026, observer's yes via the XO; test and record: train/patches/leftover-build): when a row's queue program (the lock holder) is
# killed alone, that row's own build lives on without the slot's lock, and the next row, which makes its checkout meanwhile, can run the OLD row's code
# with no error from cargo. So a row that has just taken its slot's lock first ends every process that still works in this slot's worktrees or
# target folder, BEFORE it makes its checkout: TERM, up to 30 s, KILL, read back; one left = exit 96 (NO DATA), never a build beside it.
# Matched by working folder or open file in THIS slot only; this row's own process and its parents are left out. No single quote in the text: it
# goes inside the quoted BVM_CMD. In plain English: before a test run starts, it clears away what a broken-off run left in the same folder.
L6_LEFTOVER = r"""
python3 -I - "$L6_LO_WT" "$L6_LO_TGT" >&2 <<"L6_LEFTOVER_EOF" || { echo "REMOTE-RUN ERROR: an earlier row still works in this slot: not started" >&2; exit 96; }
import os, signal, sys, time
t0 = time.time()
base, tgt = (a.rstrip("/") + "/" for a in sys.argv[1:3])
if base.count("/") < 4 or tgt.count("/") < 4:
    print("REMOTE-RUN LEFTOVER bad folders", base, tgt); sys.exit(1)
def stat(p):
    with open("/proc/%d/stat" % p) as f:
        a = f.read().rsplit(")", 1)[1].split()
    return a[0], int(a[1]), int(a[2])          # state, parent, group
own, p = set(), os.getpid()
while p > 1:
    own.add(p)
    try: p = stat(p)[1]
    except (OSError, IndexError, ValueError): break
uid = os.getuid()
def here(p):
    d = "/proc/%d/" % p
    try:
        if os.stat(d).st_uid != uid or stat(p)[0] == "Z": return False
        c = os.readlink(d + "cwd") + "/"
    except (OSError, IndexError, ValueError): return False
    if c.startswith(base) or c.startswith(tgt): return True
    try:
        for f in os.listdir(d + "fd"):
            try:
                if os.readlink(d + "fd/" + f).startswith(tgt): return True
            except OSError: pass
    except OSError: pass
    return False
def left(): return [int(x) for x in os.listdir("/proc") if x.isdigit() and int(x) not in own and here(int(x))]
def send(ps, sig):
    for p in ps:
        try: os.kill(p, sig)
        except OSError: pass
now = left()
if not now:
    print("REMOTE-RUN LEFTOVER none (%.1fs)" % (time.time() - t0)); sys.exit(0)
groups = {}
for p in now:
    try:
        g = stat(p)[2]; groups.setdefault(g, []).append(p)
    except (OSError, IndexError, ValueError): pass
for g, ps in sorted(groups.items()):
    try: cmd = open("/proc/%d/cmdline" % (g if os.path.exists("/proc/%d" % g) else ps[0])).read().replace(chr(0), " ")[:140]
    except OSError: cmd = "?"
    print("REMOTE-RUN LEFTOVER group %d: %d process(es), leader: %s" % (g, len(ps), "".join(c if c.isprintable() else " " for c in cmd)))
sys.stdout.flush()
send(now, signal.SIGTERM); end = time.time() + 30
while left() and time.time() < end: time.sleep(1)
for _ in range(10):                             # a killed build script can start one more program: look again each second
    r = left()
    if not r: break
    send(r, signal.SIGKILL); time.sleep(1)
r = left()
print("REMOTE-RUN LEFTOVER ended: %d, still there: %s (%.1fs)" % (len(now), " ".join(map(str, r)) or "none", time.time() - t0))
sys.exit(1 if r else 0)
L6_LEFTOVER_EOF
"""

# A276 (L6 25 Dec 2026, with the optimiser; the disk fell 270 GB/h): in the same place (lock held, no checkout yet, leftovers ended) the TEST PROGRAMS of
# earlier rows go: files in <target>/{debug,release}/deps that are executable, over 20 MB, not .so, with one name only, last written over 4 hours ago. Measured: 391 GB
# in the 11 big folders. Libraries, metadata and build scripts stay. If a later row does need one, cargo builds that one test program again. Off: ~/review_lane/A276-OFF.
# In plain English: before a test run starts, old finished test programs are thrown away; the parts they were built from stay.
L6_PRUNE = r"""
[ -e "$HOME/review_lane/A276-OFF" ] || python3 -I - "$L6_LO_TGT" >&2 <<"L6_PRUNE_EOF" || true
import os, stat, sys, time
t0 = time.time(); n = b = 0
for prof in ("debug", "release"):
    d = os.path.join(sys.argv[1], prof, "deps")
    try: names = list(os.scandir(d))
    except OSError: continue
    for e in names:
        try:
            if e.is_symlink() or e.name.endswith(".so"): continue
            s = e.stat(follow_symlinks=False)
            if stat.S_ISREG(s.st_mode) and s.st_mode & 0o111 and s.st_size > 20000000 and s.st_nlink == 1 and t0 - s.st_mtime > 4 * 3600:
                os.unlink(e.path); n += 1; b += s.st_blocks * 512
        except OSError: pass
print("REMOTE-RUN PRUNED %d old test programs, %.1f GB (%.1fs)" % (n, b / 1e9, time.time() - t0))
L6_PRUNE_EOF
"""


def leftover_cure(run_cmd):
    """run_cmd with the clearing step put in front of the remote script's own first lines; the folders are the script's own."""
    import re
    assert "'" not in L6_LEFTOVER + L6_PRUNE
    head = "set -u\nsha="
    wt = re.search(r"mkdir -p (/home/builduser/review_lane-[0-9a-z]+/remote-wt) && wt=", run_cmd)
    tg = re.search(r"export CARGO_TARGET_DIR=(/home/builduser/review_lane-[0-9a-z]+/remote-target-[0-9a-z]+) ", run_cmd)
    if run_cmd.count(head) != 1 or not wt or not tg or os.path.dirname(wt[1]) != os.path.dirname(tg[1]):
        sys.stderr.write(f"LEFTOVER-CURE-NOT-IN tag={tag}: the remote script does not have the expected shape (A274)\n")
        return run_cmd
    new = run_cmd.replace(head, f"set -u\nL6_LO_WT={wt[1]} L6_LO_TGT={tg[1]}" + L6_LEFTOVER + L6_PRUNE.lstrip("\n") + "sha=")
    if len(new.encode()) >= 131072:   # one environment string (BVM_CMD) may not reach 131072 bytes: the row then starts as before, and says so
        sys.stderr.write(f"LEFTOVER-CURE-NOT-IN tag={tag}: the remote script is too long for it (A274)\n")
        return run_cmd
    return new


def steps_red(tag):
    """L9 28 Dec (observer's yes, XO 18:29): a row of steps closes with rc=0 on purpose, also when one step is red, because each
    step is judged by itself. For a person that reads as green. So one line for people stands before the closing line and names
    the red steps. No script reads it, it holds no "rc=", it changes no code, and a row without steps gets no line."""
    return ("LC_ALL=C timeout 20 awk '/^== rc=[0-9]+ T:/ { n++; c = substr($2, 4); if (c + 0 != 0) { r++; "
            "if (r <= 12) l = l (r > 1 ? \", \" : \"\") substr($3, 3) \" (code \" c \")\" } } "
            "END { if (n) print \"STEPS-RED=\" r + 0 \" of \" n (r ? \": \" l : \"\") (r > 12 ? \", and \" r - 12 \" more\" : \"\") }' "
            f'"$HOME/review_lane/detached/{tag}.log" 2>/dev/null; ')


def popen(args, *a, **kw):
    if kw.get("stdin") is subprocess.PIPE and isinstance(args, list) and args and str(args[-1]).startswith("env BVM_LOCK="):
        run_cmd = leftover_cure(args[-1])
        pre = ""
        if STDIN_DATA is not None:   # L9 4 Dec: the row's input file, written (0600) and checked before the row starts
            import base64, hashlib
            inf = f"$HOME/review_lane/detached/{tag}.in"
            pre = (f'( umask 077; base64 -d > "{inf}" ) <<\'L6_IN_EOF\'\n' + base64.encodebytes(STDIN_DATA).decode() + "L6_IN_EOF\n"
                   f'[ "$(sha256sum < "{inf}" | cut -c1-64)" = {hashlib.sha256(STDIN_DATA).hexdigest()} ] || '
                   f'{{ echo "DETACHED-INPUT-BAD tag={tag}: {inf} does not hash to the launch data"; '
                   f'echo "DETACHED-END rc=2 utc=$(date -u +%FT%TZ)"; exit 2; }}\n')
        # L6 16 Dec (XO ruling (a), 26.04 cut-over): build-2604's `timeout` is uutils 0.10.0, which hands an inherited ignored
        # HUP/INT to its child (GNU 9.4 resets them), so a row's gate traps for INT/HUP never fire (l6b26c1
        # test-gate-verdict-lines 26/28). Where /usr/bin/gnutimeout exists and `timeout` is not GNU, build_train's outer
        # `setsid timeout --kill-after=60 ...` runs GNU timeout through a shim that drops itself from PATH before exec, so the
        # row starts with 24.04's signal state and its own steps still see the host's timeout. A no-op on a GNU host.
        inner = pre + L6_GNUT + ("exec 3< <(sleep 86400); sp=$!; " + run_cmd +
                 ' <&3; rc=$?; kill $sp 2>/dev/null; ' + steps_red(tag) + 'echo "DETACHED-END rc=$rc utc=$(date -u +%FT%TZ)"')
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
