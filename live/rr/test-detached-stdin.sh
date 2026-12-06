#!/bin/bash
# test-detached-stdin.sh: XO 2 Dec 23:1xZ (E2BIG MAJOR). Runs detached-rr.py's OWN popen (DRR= overrides the file; the source up to
# `subprocess.Popen = popen` is exec'd, build_train is not run) against a mocked subprocess.run. Exit 0 = PASS.
set -u
python3 -I - "${DRR:-/var/tmp/example-lane/rr/detached-rr.py}" <<'PY'
import sys, subprocess, io, contextlib
src = open(sys.argv[1]).read(); src = src[:src.index("subprocess.Popen = popen")]
calls = []
class R:  # mocked CompletedProcess
    def __init__(self, rc): self.returncode, self.stdout, self.stderr = rc, "DETACHED-LAUNCHED\n", ""
mode = {"m": "ok"}
def fake_run(cmd, *a, **kw):
    calls.append((cmd, kw))
    if mode["m"] == "oserror": raise OSError(7, "Argument list too long")
    return R(0)
bad = 0
def ok(n, c):
    global bad; print(("PASS " if c else "FAIL ") + n); bad += not c
sys.argv = ["detached-rr.py", "unit-aaaaaaaa-b", "remote-run", "--sha", "a" * 40]
g = {"__name__": "drr"}; exec(compile(src, "detached-rr.py", "exec"), g)
g["subprocess"].run = fake_run; g["save_launch_record"] = lambda: None
big = "env BVM_LOCK=/x " + "bash -c 'cd backend; " + ("SAMPLECI_TEST_PG_HOST=127.0.0.12 ../scripts/nextest-lanes.sh --slots 12 -- --locked -p x; " * 3900) + "'"
ok("harness: the run command is over 300 KB", len(big) > 300000)
e = io.StringIO()
with contextlib.redirect_stderr(e): p = g["popen"](["ssh", "builder@h", big], stdin=subprocess.PIPE)
cmd, kw = calls[-1]
ok("a 300 KB row launches (rc 0)", p.returncode == 0 and "DETACHED-LAUNCH rc=0" in e.getvalue())
ok("every ssh argument is under 131,072 bytes", max(len(str(x).encode()) for x in cmd) < 131072)
ok("the script travels on stdin and carries the whole run command", big in kw.get("input", ""))
ok("the remote side writes the script and runs it detached", 'cat > "$HOME/review_lane/detached/unit-aaaaaaaa-b.sh"' in cmd[-1] and 'setsid -f nohup bash "$HOME/review_lane/detached/unit-aaaaaaaa-b.sh"' in cmd[-1])
mode["m"] = "oserror"; e = io.StringIO()
with contextlib.redirect_stderr(e): p = g["popen"](["ssh", "builder@h", big], stdin=subprocess.PIPE)
ok("a launch that raises prints its cause on a DETACHED-LAUNCH-ERROR line (rc 99)", p.returncode == 99 and "DETACHED-LAUNCH-ERROR tag=unit-aaaaaaaa-b: OSError: [Errno 7] Argument list too long" in e.getvalue())
sys.exit(1 if bad else 0)
PY
r=$?; [ $r = 0 ] && echo "TEST-DETACHED-STDIN: PASS" || echo "TEST-DETACHED-STDIN: FAIL"; exit $r
