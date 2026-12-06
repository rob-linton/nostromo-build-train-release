#!/usr/bin/env python3
"""Tests for the row-environment check: train/lib/envdeny.py (the judgement), train/host/rowscan.py's env_report (what a
build host reports) and the lines in train/bin/evlog.py that store it. Run: python3 train/tests/test_envdeny.py
Prints PASS/FAIL per case and exits non-zero on any FAIL. Everything runs in a temp folder: a made-up home folder, a
made-up /proc and a made-up ssh answer; no build host, no real state store and no real environment value is read.
"""
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import traceback

TMP = tempfile.mkdtemp(prefix="envdeny-test-")
STATE = os.path.join(TMP, "state")
os.makedirs(STATE)
os.environ.update(TRAIN_V3_STATE=STATE, TRAIN_RR=os.path.join(TMP, "rr"), TRAIN_STAGE89=os.path.join(TMP, "stage89"))

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(REPO, "train", "bin"))
sys.path.insert(0, os.path.join(REPO, "train", "lib"))
import trainlib as T   # noqa: E402
import envdeny as E    # noqa: E402
import evlog           # noqa: E402

ROWSCAN = os.path.join(REPO, "train", "host", "rowscan.py")
_spec = importlib.util.spec_from_file_location("rowscan", ROWSCAN)
R = importlib.util.module_from_spec(_spec)
_argv, sys.argv = sys.argv, sys.argv[:1]     # rowscan reads its arguments at import
_spec.loader.exec_module(R)
sys.argv = _argv

POLICY = E.load_policy(os.path.join(TMP, "no-such-file.json"))
LOGIN = ["DBUS_SESSION_BUS_ADDRESS", "HOME", "LANG", "LOGNAME", "PATH", "PWD", "SHELL", "SHLVL", "SSH_CLIENT", "USER", "_"]
SECRET = "s3cr3t-value-that-must-not-leave"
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


def names(v):
    return sorted({x[0] for x in v})


def judge(profile=(), rows=(), values=None, **report):
    report.setdefault("path_nonstd", [])
    report.setdefault("rows_sampled", 3 if rows else 0)
    return E.judge({"profile": list(profile), "rows": list(rows)}, values or {}, POLICY, report)


# ------------------------------------------------------------ the judgement (envdeny)

@case
def an_ordinary_login_environment_is_clean():
    viol, info = judge(profile=["HISTCONTROL", "HISTSIZE", "PATH", "PS1"], rows=LOGIN + ["XDG_RUNTIME_DIR", "OLDPWD"])
    eq(viol, [], "violations")
    eq(info, [("PATH", "row environment", "present in the row environment; expected: set by the launcher")])


@case
def exempt_name_with_its_exempt_value_is_clean():
    vals = {"RUSTC_WRAPPER": ["/home/builduser/locks/rustc-sem.sh"], "CARGO_INCREMENTAL": ["0"], "CARGO_PROFILE_DEV_DEBUG": "0",
            "CARGO_PROFILE_TEST_STRIP": ["symbols"], "RUST_TEST_THREADS": ["1"], "SAMPLECI_TEST_PG_HOST": ["127.0.0.2", "127.0.0.12"],
            "NOSTROMO_CARGO_LOCK": ["/var/tmp/t/l6-1a.buildlock", "/home/builduser/locks/cargo-1a.lock"],
            "PUB_CACHE": ["/var/tmp/builder-check-chat-tests-pub-cache"]}
    eq(E.violations({"profile": [], "rows": LOGIN + sorted(vals)}, vals, POLICY), [])


@case
def exempt_name_with_another_value_is_a_violation():
    for name, val in (("RUST_TEST_THREADS", "64"), ("CARGO_INCREMENTAL", "1"), ("RUSTC_WRAPPER", "/tmp/x/rustc-sem.sh"),
                      ("SAMPLECI_TEST_PG_HOST", "127.0.0.22"), ("NOSTROMO_CARGO_LOCK", "/home/builduser/locks/cargo-1a.lock.old"),
                      ("PUB_CACHE", "/var/tmp/builder-check-chat-tests-pub-cache2"), ("CARGO_PROFILE_DEV_STRIP", "none")):
        v = E.violations({"profile": [], "rows": LOGIN + [name]}, {name: [val]}, POLICY)
        eq([(x[0], x[1]) for x in v], [(name, "row environment")], f"{name}={val}")
        assert "a value that is not the launcher's own" in v[0][2] and val not in " ".join(v[0]), v[0]
    # one row with the launcher's value does not excuse another row without it; no value reported is not excused either
    eq(names(E.violations({"rows": ["RUST_TEST_THREADS"]}, {"RUST_TEST_THREADS": ["1", "8"]}, POLICY)), ["RUST_TEST_THREADS"])
    v = E.violations({"rows": ["RUST_TEST_THREADS"]}, {}, POLICY)
    assert "no value reported" in v[0][2], v
    # a per-gate name the launcher never sets has no exempt value
    v = E.violations({"rows": ["CARGO_BUILD_JOBS"]}, {"CARGO_BUILD_JOBS": ["8"]}, POLICY)
    assert v and "which the launcher never sets" in v[0][2], v


@case
def a_per_gate_name_in_a_start_up_file_is_a_violation():
    viol, _ = judge(profile=["HISTSIZE", "MIGRATION_IMMUTABLE_BASE_REF"], rows=LOGIN,
                    by_file={"~/.bashrc": ["HISTSIZE", "MIGRATION_IMMUTABLE_BASE_REF"]})
    eq(len(viol), 1)
    name, where, why = viol[0]
    eq(name, "MIGRATION_IMMUTABLE_BASE_REF")
    assert where.startswith("start-up file ~/.bashrc") and "not in any of the 3 running rows sampled" in where, where
    assert "check-migrations-immutable.sh" in why, why
    # even the launcher's own name with the launcher's own value: the launcher writes it into the row, never into a profile
    viol, _ = judge(profile=["RUST_TEST_THREADS"], rows=LOGIN + ["RUST_TEST_THREADS"], values={"RUST_TEST_THREADS": ["1"]})
    eq([(x[0], x[1].split(" ")[0]) for x in viol], [("RUST_TEST_THREADS", "start-up")])
    for n in ("CARGO_TARGET_DIR", "RUSTFLAGS", "RUSTUP_TOOLCHAIN", "FLUTTER_ROOT", "PUB_CACHE", "VSSM_X", "GV0_Y", "ISO_WRITER", "MDBOOK",
              "SAMPLECI_TELEMETRY_GATE_CRATE_ROOTS", "CONFIG_DB_SETTINGS_Z", "PIPE_GREP_A", "ROUTING_EVAL_B", "L6_PG_HOST", "SAMPLECI_ORT_PINS"):
        eq(names(judge(profile=[n])[0]), [n], n)


@case
def path_in_a_row_environment_alone_is_not_a_violation():
    viol, info = judge(rows=LOGIN + ["LD_LIBRARY_PATH", "GIT_SSH_COMMAND"])
    eq(viol, [])
    eq(names(info), ["GIT_SSH_COMMAND", "LD_LIBRARY_PATH", "PATH"])
    # PATH in a start-up file with only the standard folders is clean
    eq(judge(profile=["PATH"], rows=LOGIN, path_nonstd=[])[0], [])
    # with another folder, and a running row whose inherited PATH has one too: a violation
    viol, info = judge(profile=["PATH"], rows=LOGIN, path_nonstd=["~/.bashrc"], rows_path_nonstd=True)
    eq([(x[0], x[1]) for x in viol], [("PATH", "start-up file ~/.bashrc (a folder outside the standard set, and running rows carry one)")])
    eq(info, [], "the violation is not repeated as info")
    # with another folder, but the running rows carry only standard folders (the line sits below the guard): info, said
    viol, info = judge(profile=["PATH"], rows=LOGIN, path_nonstd=["~/.bashrc"], rows_path_nonstd=False)
    eq((viol, [(x[0], x[1]) for x in info]), ([], [("PATH", "start-up file ~/.bashrc")]))
    assert "the 3 running rows sampled carry only standard folders: that line does not reach rows" in info[0][2], info
    # with another folder and no row running to show it either way: info, not a page that comes and goes with the rows
    viol, info = judge(profile=["PATH"], rows=[], path_nonstd=["~/.profile"], rows_path_nonstd=None)
    assert viol == [] and "no running row could show whether it reaches rows" in info[0][2], (viol, info)
    # a row PATH with another folder and no start-up file behind it: info (set by the launcher)
    eq(judge(profile=["PATH"], rows=LOGIN, path_nonstd=[], rows_path_nonstd=True)[0], [])
    # LD_LIBRARY_PATH / GIT_* in a start-up file: a violation when a row carries it, info when no sampled row does
    eq(names(judge(profile=["GIT_DIR"], rows=LOGIN + ["GIT_DIR"])[0]), ["GIT_DIR"])
    viol, info = judge(profile=["LD_LIBRARY_PATH"], rows=LOGIN)
    eq((viol, names(info)), ([], ["LD_LIBRARY_PATH", "PATH"]))
    # an older host report that does not say whether PATH is standard: said, not judged
    viol, info = judge(profile=["PATH"], rows=[], path_nonstd=None)
    assert viol == [] and "could not be judged" in info[0][2], (viol, info)


@case
def bash_env_anywhere_is_a_violation():
    eq([(x[0], x[1]) for x in judge(profile=["BASH_ENV"], rows=LOGIN, by_file={"~/.profile": ["BASH_ENV"]})[0]],
       [("BASH_ENV", "start-up file ~/.profile (not in any of the 3 running rows sampled)")])
    eq([(x[0], x[1]) for x in judge(rows=LOGIN + ["BASH_ENV"])[0]], [("BASH_ENV", "row environment")])
    both = judge(profile=["BASH_ENV"], rows=["BASH_ENV"], by_file={"/etc/environment": ["BASH_ENV"]})[0]
    eq([x[1] for x in both], ["start-up file /etc/environment", "row environment"])
    for n in ("ENV", "SHELLOPTS", "BASHOPTS", "BASH_FUNC_git", "PYTHONPATH", "PYTHONSTARTUP", "LD_PRELOAD", "OPENSSL_CONF", "OPENSSL_MODULES"):
        eq((names(judge(profile=[n])[0]), names(judge(rows=[n])[0])), ([n], [n]), n)
    # an exempt value cannot excuse a name in this class
    eq(names(E.violations({"rows": ["LD_PRELOAD"]}, {"LD_PRELOAD": ["1"]}, POLICY)), ["LD_PRELOAD"])


@case
def names_off_the_deny_list_are_ignored():
    eq(judge(profile=["PYTHONUNBUFFERED", "ENVIRONMENT", "MYPATH", "LANG", "CARGOX", "L6_RAMPG_OFF", "SAMPLECI_TEST_LANES"],
             rows=["PYTHONDONTWRITEBYTECODE", "BVM_CLONE", "SSH_AUTH_SOCK", "SAMPLECI_TEST_LANE_WAIT", "path"]), ([], []))
    eq(E.judge(None, None, POLICY), ([], []), "an empty report")


@case
def a_missing_policy_file_falls_back_to_the_built_in_list():
    p = E.load_policy(os.path.join(TMP, "absent", "deny.json"))
    eq(p["source"], "built-in list")
    assert "could not be read (FileNotFoundError)" in p["note"], p["note"]
    eq((p["global"], sorted(p["own"])), (E.BUILTIN_GLOBAL, sorted(E.BUILTIN_OWN)))
    for name in ("BASH_ENV", "GIT_DIR", "PATH", "MIGRATION_SAFETY_X", "CARGO_HOME", "NOSTROMO_CARGO_LOCK", "DART_SDK", "SLOTPICK_HEAVY"):
        assert E.denied(name, p), f"{name} is not on the built-in list"
    for i, bad in enumerate(("not json", "[1, 2]", '{"GLOBAL": []}', '{"GLOBAL": "PATH", "OWN": {}}', '{"GLOBAL": ["PATH"], "OWN": {"g": "X"}}')):
        path = os.path.join(TMP, f"bad{i}.json")
        write(path, bad)
        eq(E.load_policy(path)["source"], "built-in list", bad)
    good = os.path.join(TMP, "deny.json")
    write(good, json.dumps({"GLOBAL": ["PATH", "NEW_GLOBAL"], "OWN": {"scripts/check-new.sh": ["NEWGATE_*"]}}))
    p = E.load_policy(good)
    eq((p["source"], p["note"]), ("deny.json", good))
    v = E.violations({"profile": ["NEWGATE_X", "CARGO_HOME"], "rows": ["NEW_GLOBAL", "PATH"]}, {}, p, {"path_nonstd": []})
    eq([(x[0], x[1].split(" (")[0]) for x in v], [("NEWGATE_X", "start-up file"), ("NEW_GLOBAL", "row environment")],
       "the file's list is the one used (CARGO_* is not in it); a GLOBAL name with no class of its own is judged strictly")
    assert "check-new.sh" in v[0][2], v


# ------------------------------------------------------------ what the host reports (rowscan.env_report)

def fixture_home():
    """A made-up builder home, /etc, row folder and /proc. -> (home, detached, proc, etc)"""
    root = os.path.join(TMP, "host")
    shutil.rmtree(root, ignore_errors=True)
    home, etc, proc = (os.path.join(root, d) for d in ("home", "etc", "proc"))
    det = os.path.join(home, "review_lane", "detached")
    write(os.path.join(home, ".bashrc"),
          "# ~/.bashrc\ncase $- in *i*) ;; *) return;; esac\n"
          f"export MIGRATION_IMMUTABLE_BASE_REF={SECRET}\n"
          f"export EDITOR='{SECRET} PYTHONPATH=x'   # LD_PRELOAD=in-a-comment\n"
          "alias ll='ls -alF'\nHISTSIZE=1000\n"
          'echo "BASH_ENV=not-an-assignment"\n'
          f"export TOKEN=$(cat {SECRET} GIT_DIR)\n")
    write(os.path.join(home, ".profile"), 'if [ -d "$HOME/bin" ] ; then\n    PATH="$HOME/bin:$PATH"\nfi\nexport -f helper\nexport LANGUAGE\n')
    write(os.path.join(home, ".cargo", "env"), 'case ":${PATH}:" in\n    *:"$HOME/.cargo/bin":*) ;;\n    *) export PATH="$HOME/.cargo/bin:$PATH" ;;\nesac\n')
    write(os.path.join(home, ".pam_environment"), "PAMVAR DEFAULT=x OVERRIDE=y\n")
    write(os.path.join(etc, "environment"), 'PATH="/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin:/usr/games:/usr/local/games:/snap/bin"\n')
    write(os.path.join(home, "benv.sh"), "export FROM_BASH_ENV_FILE=1\n")
    os.makedirs(det)
    tag = "l4t1-95d12cf8-1a"

    def fake_proc(pid, out, cmd, env, start):
        os.makedirs(os.path.join(proc, str(pid), "fd"))
        os.symlink(out, os.path.join(proc, str(pid), "fd", "1"))
        with open(os.path.join(proc, str(pid), "cmdline"), "wb") as fh:
            fh.write(b"\0".join(c.encode() for c in cmd) + b"\0")
        with open(os.path.join(proc, str(pid), "environ"), "wb") as fh:
            fh.write(b"\0".join(e.encode() for e in env) + b"\0")
        write(os.path.join(proc, str(pid), "stat"), f"{pid} (ba sh) S 1 " + " ".join(["0"] * 17) + f" {start} 0 0\n")

    log = os.path.join(det, tag + ".log")
    write(log, "")
    inherited = [f"HOME={home}", "PATH=/usr/bin:/bin", f"SSH_CLIENT={SECRET}", "RUST_TEST_THREADS=1", f"CARGO_HOME={SECRET}",
                 "BASH_FUNC_helper%%=() {  echo hi\n}", f"BASH_ENV={home}/benv.sh", "bad name=1", "novalue"]
    fake_proc(100, log, ["bash", os.path.join(det, tag + ".sh")], inherited, 5000)
    # the wrapper's children carry what the row's own script exported: not read
    fake_proc(101, log, ["timeout", "3600", "bash", "-c", "cd backend && cargo test"], inherited + ["CARGO_TARGET_DIR=/x", "ROW_OWN=1"], 5100)
    fake_proc(102, os.path.join(home, "other.log"), ["bash", "x.sh"], ["ELSEWHERE=1"], 5200)   # not a row log
    os.makedirs(os.path.join(proc, "self"))
    return home, det, proc, etc


@case
def rowscan_reports_names_and_no_value_but_the_launchers():
    home, det, proc, etc = fixture_home()
    rep = R.env_report(home=home, detached=det, proc=proc, etc=etc, environ={})
    text = json.dumps(rep)
    assert SECRET not in text and "not-an-assignment" not in text and "benv.sh" not in text, text
    prof = rep["env_names"]["profile"]
    for want in ("MIGRATION_IMMUTABLE_BASE_REF", "EDITOR", "HISTSIZE", "PATH", "TOKEN", "BASH_FUNC_helper", "LANGUAGE", "PAMVAR", "FROM_BASH_ENV_FILE"):
        assert want in prof, f"{want} missing from {prof}"
    for unwanted in ("PYTHONPATH", "LD_PRELOAD", "BASH_ENV", "ll", "GIT_DIR", "DEFAULT", "OVERRIDE"):
        assert unwanted not in prof, f"{unwanted} is not assigned in any start-up file: {prof}"
    eq(rep["env_names"]["rows"], ["BASH_ENV", "BASH_FUNC_helper", "CARGO_HOME", "HOME", "PATH", "RUST_TEST_THREADS", "SSH_CLIENT"],
       "the wrapper's environment only; its children's is not read")
    eq(rep["env_values"], {"RUST_TEST_THREADS": ["1"]}, "values only for the launcher's own names")
    eq((rep["env_rows_sampled"], rep["env_rows_seen"], rep["env_path_nonstd"], rep["env_rows_path_nonstd"]), (1, 1, [], False))
    # a start-up file that adds a folder of its own, and a row that inherited it: two yes/no answers, no folder name
    with open(os.path.join(home, ".bashrc"), "a") as fh:
        fh.write(f"export PATH=/opt/{SECRET}/bin:$PATH\n")
    with open(os.path.join(proc, "100", "environ"), "ab") as fh:
        fh.write(f"PATH=/opt/{SECRET}/bin:/usr/bin\0".encode())
    rep2 = R.env_report(home=home, detached=det, proc=proc, etc=etc, environ={})
    eq((rep2["env_path_nonstd"], rep2["env_rows_path_nonstd"]), (["~/.bashrc"], True))
    assert SECRET not in json.dumps(rep2), rep2
    shutil.rmtree(os.path.join(proc, "100"))
    eq(R.env_report(home=home, detached=det, proc=proc, etc=etc, environ={})["env_rows_path_nonstd"], None, "no row sampled: not known")
    eq(sorted(rep["env_by_file"]), ["/etc/environment", "the file BASH_ENV names", "~/.bashrc", "~/.cargo/env", "~/.pam_environment", "~/.profile"])
    assert "MIGRATION_IMMUTABLE_BASE_REF" in rep["env_by_file"]["~/.bashrc"]
    # the fleet side judges it: three violations, each with where it was found
    viol, info = E.judge(rep["env_names"], rep["env_values"], POLICY,
                         {"by_file": rep["env_by_file"], "path_nonstd": rep["env_path_nonstd"], "rows_sampled": rep["env_rows_sampled"]})
    eq(sorted((x[0], x[1].split(" (")[0]) for x in viol),
       [("BASH_ENV", "row environment"), ("BASH_FUNC_helper", "row environment"), ("BASH_FUNC_helper", "start-up file ~/.profile"),
        ("CARGO_HOME", "row environment"), ("MIGRATION_IMMUTABLE_BASE_REF", "start-up file ~/.bashrc")])
    eq(names(info), ["PATH"])


@case
def rowscan_value_list_is_the_exempt_list():
    eq(sorted(R.ENV_VALUE_CHECK), sorted(n for n, _ in E.EXEMPT), "rowscan.ENV_VALUE_CHECK and envdeny.EXEMPT name the same settings")


@case
def rowscan_reads_assignments_not_words():
    f = R.env_file_names
    eq(sorted(f("export A=1 B=2; C=3\nD=4 cmd --flag=x\n  export E\ndeclare -x F=1\ntypeset -x G\nreadonly H=1\n")), list("ABCDEFGH"))
    eq(sorted(f("# X=1\necho 'Y=2' \"Z=3\"\nalias la='ls -A'\n[ \"$a\" = b ] && return\nif [[ $x == y ]]; then :; fi\nexport -n GONE\n")), [])
    eq(sorted(f("export -f fn1 fn2\ndeclare -fx fn3\nexport PATH=$PATH:$(go env GOPATH)/bin\nJAVA DEFAULT=/x\n")),
       ["BASH_FUNC_fn1", "BASH_FUNC_fn2", "BASH_FUNC_fn3", "JAVA", "PATH"])
    eq(sorted(f("export GIT_SSH_COMMAND=\"ssh -i k\" CARGO_BUILD_JOBS=4\nRUSTFLAGS+=' -D warnings'\n")),
       ["CARGO_BUILD_JOBS", "GIT_SSH_COMMAND", "RUSTFLAGS"])


@case
def rowscan_tells_a_standard_path_from_another():
    home = "/home/builduser"
    std = ('PATH="$HOME/bin:$PATH"', "export PATH=$HOME/.local/bin:$PATH", 'export PATH="${HOME}/.cargo/bin:${PATH}"', "PATH=~/bin/:$PATH",
           "PATH=/home/builduser/.cargo/bin:$PATH", 'PATH+=":$HOME/bin"', "PATH=$PATH:\"$HOME/bin\"", "# PATH=/tmp/x:$PATH", "MYPATH=/tmp/x",
           'PATH="/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin:/usr/games:/usr/local/games:/snap/bin"', 'case ":${PATH}:" in')
    for line in std:
        eq(R.env_path_nonstd(line + "\n", home), False, line)
    for line in ("PATH=/tmp/x:$PATH", 'export PATH="$PATH:/opt/tool/bin"', "PATH=:$PATH", "PATH=.:$PATH", "PATH=$HOME/other-sdk/bin:$PATH",
                 "if true; then PATH=/home/demo/bin:$PATH; fi", "PATH=$(cat /tmp/p)"):
        eq(R.env_path_nonstd(line + "\n", home), True, line)


@case
def rowscan_never_fails_and_always_prints_the_host_line():
    home, det, proc, etc = fixture_home()
    env = {"HOME": home, "PATH": os.environ.get("PATH", "/usr/bin:/bin")}
    r = subprocess.run([sys.executable, ROWSCAN, "0", det], capture_output=True, text=True, env=env, timeout=60)
    eq(r.returncode, 0, r.stderr)
    host = json.loads(r.stdout.strip().splitlines()[-1])
    assert "HOST" in host and "MIGRATION_IMMUTABLE_BASE_REF" in host["env_names"]["profile"] and "env_error" not in host, host
    assert SECRET not in r.stdout and host["env_secs"] < 2, r.stdout
    # the report itself failing costs only the report: the HOST line still comes, with env_error and no value in it
    boom = ("import sys, runpy; sys.argv = ['rowscan.py', '0', %r]\n"
            "import importlib.util as u; s = u.spec_from_file_location('rowscan', %r); m = u.module_from_spec(s); s.loader.exec_module(m)\n"
            "def bad(*a, **kw):\n    raise PermissionError(13, 'Permission denied', %r)\n"
            "m.env_report = bad; sys.exit(m.main())\n") % (det, ROWSCAN, SECRET)
    r = subprocess.run([sys.executable, "-c", boom], capture_output=True, text=True, env=env, timeout=60)
    eq(r.returncode, 0, r.stderr)
    host = json.loads(r.stdout.strip().splitlines()[-1])
    eq((host.get("env_error"), "env_names" in host, "load1" in host), ("PermissionError: Permission denied", False, True))
    assert SECRET not in r.stdout, r.stdout


# ------------------------------------------------------------ evlog stores it

def fake_ssh(lines_by_host):
    def ssh(host, script, timeout=90):
        assert "rowscan.py" in script
        return 0, "\n".join(json.dumps(x) for x in lines_by_host[host]) + "\n", ""
    return ssh


@case
def evlog_stores_the_report_and_survives_its_absence():
    c = T.db()
    row = {"tag": "l4t1-95d12cf8-1a", "state": "running", "queued_at": 1, "started_at": 2, "mtime": 3}
    base = {"HOST": "worker-1", "t": 5, "load1": 1.0, "load5": 2.0, "load15": 3.0, "disk_free_gb": 900.0}
    with_env = dict(base, env_names={"profile": ["HISTSIZE", "PATH"], "rows": ["HOME", "PATH", "RUST_TEST_THREADS"]},
                    env_values={"RUST_TEST_THREADS": ["1"]}, env_by_file={"~/.bashrc": ["HISTSIZE", "PATH"]}, env_path_nonstd=[],
                    env_rows_path_nonstd=False, env_rows_sampled=1, env_rows_seen=1, env_secs=0.01)
    real, evlog.T.ssh_host = evlog.T.ssh_host, fake_ssh({"worker_a": [row, with_env], "worker_b": [base]})
    try:
        evlog.collect_rows(c, {})
        got = json.loads(T.kv_get(c, "rowenv.worker_a"))
        eq(got["names"], {"profile": ["HISTSIZE", "PATH"], "rows": ["HOME", "PATH", "RUST_TEST_THREADS"]})
        eq((got["values"], got["by_file"], got["path_nonstd"], got["rows_path_nonstd"], got["rows_sampled"], got["error"], got["partial"]),
           ({"RUST_TEST_THREADS": ["1"]}, {"~/.bashrc": ["HISTSIZE", "PATH"]}, [], False, 1, None, False))
        assert abs(got["t"] - T.now()) < 60, got["t"]
        eq(E.violations(got["names"], got["values"], POLICY, got), [], "the stored report is what the watchdog judges")
        eq(T.kv_get(c, "rowenv.worker_b"), None, "a HOST line without the report (an older rowscan) stores nothing")
        hosts = {r["host"]: (r["reachable"], r["running"], r["disk_free_gb"]) for r in c.execute("SELECT * FROM hosts")}
        eq(hosts, {"worker_a": (1, 1, 900.0), "worker_b": (1, 0, 900.0)}, "the host sample is folded as before, with or without it")
        eq([json.loads(r[0]).get("env_names") for r in c.execute("SELECT data FROM events WHERE kind='host.sample'")], [None, None],
           "the report goes to kv, not into every host.sample event")
        # a host whose report failed says so; a later HOST line without the field leaves the last report in place
        evlog.T.ssh_host = fake_ssh({"worker_a": [base], "worker_b": [dict(base, env_error="PermissionError: Permission denied")]})
        evlog.collect_rows(c, {})
        eq(json.loads(T.kv_get(c, "rowenv.worker_b"))["error"], "PermissionError: Permission denied")
        eq(json.loads(T.kv_get(c, "rowenv.worker_a"))["names"], got["names"])
    finally:
        evlog.T.ssh_host = real
        c.close()


def main():
    fails = 0
    for fn in CASES:
        try:
            fn()
            print(f"PASS {fn.__name__}")
        except Exception as e:   # noqa: BLE001
            fails += 1
            where = traceback.extract_tb(e.__traceback__)[-1]
            print(f"FAIL {fn.__name__}: {type(e).__name__}: {e} (line {where.lineno})")
    print(f"{len(CASES) - fails} passed, {fails} failed")
    shutil.rmtree(TMP, ignore_errors=True)
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
