#!/usr/bin/env python3
"""A296: disk_janitor.py's strip action, on a real cargo build (offline, one crate from this user's registry) and in the plan. About a minute."""
import fcntl, glob, json, os, re, shutil, subprocess, sys, tempfile
sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.environ.get("JANITOR_DIR") or os.path.join(HERE, "..", "bin"), os.path.join(HERE, "..", "lib"), HERE]
import disk_janitor as J  # noqa: E402
import test_disk_janitor as F  # noqa: E402   (its written-out inventories)

FAILS = []
GB = J.GB


def ok(name, good):
    print("PASS" if good else "FAIL", name, flush=True)
    FAILS.extend([] if good else [name])


def plan_tests():
    a, b, c = F.target("a", used=F.NOW - 5 * 86400), F.target("b", used=F.NOW - 3 * 86400, stripped=1), F.target("c", used=F.NOW - 86400)
    a_guest = F.target("a", "remote-target-guest", used=F.NOW - 5 * 86400)
    slots = [F.slot("a", [a, a_guest]), F.slot("b", [b]), F.slot("c", [c])]
    act = lambda i, **kw: [(x["action"], x["path"]) for x in J.plan(i, F.cfg(**kw), F.refs()) if x["act"]]     # noqa: E731
    off = act(F.inv(slots, free=4900 * GB))
    ok("switched off (the default) nothing is stripped", off and {x for x, _ in off} == {"clean-target"})
    got = act(F.inv(slots, free=4900 * GB), strip_own=1, guest_idle_h=0)
    ok("on: the two unstripped ones are stripped first, oldest first; the stripped one goes whole after them; the guest one goes whole",
       [g for g in got if "guest" not in g[1]] == [("strip-target", a["path"]), ("strip-target", c["path"]), ("clean-target", b["path"])] and ("clean-target", a_guest["path"]) in got)
    got = act(F.inv([F.slot("a", [a]), F.slot("b", [b]), F.slot("c", [c])], free=5000 * GB - 1, total=10000 * GB), strip_own=1, restore_used_pct=49)
    ok("it stops at the restore line: 60 + 60 GB planned reach 100, so the stripped one stays", got == [("strip-target", a["path"]), ("strip-target", c["path"])])
    got = act(F.inv(slots, free=1000 * GB), strip_own=1)
    ok("past the urgent line targets go whole, as before", got and {x for x, _ in got} == {"clean-target"})


def cargo_tests(tmp):
    root = os.path.join(tmp, "builder"); slot = root + "/review_lane-a"; t = slot + "/remote-target-l6"; ws = os.path.join(tmp, "ws")
    for d in (slot, root + "/locks", ws + "/app/src", ws + "/app/tests", ws + "/mid/src"):
        os.makedirs(d)
    lock = root + "/locks/BUILD-VM-IN-USE-A.lock"
    open(lock, "w").close(); open(t + ".buildlock", "w").close()
    ver = sorted(glob.glob(os.path.expanduser("~/.cargo/registry/src/*/cfg-if-1.*")))[-1].rsplit("-", 1)[1]
    w = lambda p, s: open(os.path.join(ws, p), "w").write(s)     # noqa: E731
    w("Cargo.toml", '[workspace]\nmembers = ["app", "mid"]\nresolver = "2"\n')
    w("mid/Cargo.toml", '[package]\nname = "mid"\nversion = "0.1.0"\nedition = "2021"\n[dependencies]\ncfg-if = "=%s"\n' % ver)
    w("mid/src/lib.rs", "cfg_if::cfg_if! { if #[cfg(unix)] { pub fn n() -> u32 { 7 } } else { pub fn n() -> u32 { 8 } } }\n")
    w("app/Cargo.toml", '[package]\nname = "app"\nversion = "0.1.0"\nedition = "2021"\n[dependencies]\nmid = { path = "../mid" }\n')
    w("app/src/main.rs", "fn main() { println!(\"{}\", mid::n()); }\n")
    w("app/tests/seven.rs", "#[test] fn seven() { assert_eq!(mid::n(), 7); }\n")
    env = dict(os.environ, CARGO_TARGET_DIR=t, CARGO_INCREMENTAL="0")

    def build():
        r = subprocess.run(["cargo", "test", "--offline", "--workspace", "-v"], cwd=ws, env=env, capture_output=True, text=True)
        return r.returncode, r.stderr + r.stdout

    conf = dict(J.DEFAULTS, host_root=root, restore_used_pct=0, load_max=100000, urgent_used_pct=100, strip_own=1, scopes="budget", io_brake_avg10=1000)      # this box's own disk pressure must not hold the test
    script = J.apply_script(conf, [{"action": "strip-target", "act": True, "path": t}])

    def strip():
        return J.parse_results(subprocess.run(["bash", "-s"], input=script, capture_output=True, text=True, cwd="/").stdout)[0][0]

    def seen():
        return J.parse_inventory(subprocess.run(["bash", "-s"], input=J.inventory_script(conf), capture_output=True, text=True, cwd="/").stdout)["slots"]["review_lane-a"]["targets"][0]

    tree = lambda: sorted(os.path.relpath(os.path.join(d, f), t) for d, _, fs in os.walk(t) for f in fs)     # noqa: E731
    rc, out = build()
    ok("the workspace builds and its test passes", rc == 0 and "seven ... ok" in out)
    before, was = tree(), seen()
    third = [x for x in before if "cfg_if" in x or "cfg-if" in x]
    ok("a fresh build reads as not stripped", was["stripped"] == 0 and len(third) > 4)
    # a build that holds a lock, or a row that waits for the slot: nothing moves
    for f in (t + "/debug/.cargo-lock", t + ".buildlock"):
        with open(f) as h:
            fcntl.flock(h, fcntl.LOCK_EX)
            r = strip()
            ok("held %s: skipped, every file still there" % os.path.basename(f), r["result"] == "skipped" and tree() == before)
    open(lock, "w").write('WAITING {"id":"row-9"}\n')
    ok("a row waits for the slot: skipped, every file still there", strip()["result"] == "skipped" and tree() == before)
    open(lock, "w").close()
    shim = os.path.join(tmp, "shim"); os.makedirs(shim)
    open(shim + "/python3", "w").write('#!/bin/bash\n%s "$@"; rc=$?\n[ "$4" = list ] && echo \'WAITING {"id":"row-9"}\' > %s\nexit $rc\n' % (sys.executable, lock)); os.chmod(shim + "/python3", 0o755)
    old = os.environ["PATH"]; os.environ["PATH"] = shim + ":" + old
    r = strip(); os.environ["PATH"] = old
    ok("a row takes the slot while the units are read: skipped, every file still there", r["result"] == "skipped" and "while its units" in r["why"] and tree() == before)
    open(lock, "w").close()
    r = strip(); after = tree()
    ok("stripped: %s" % json.dumps(r["evidence"]), r["result"] == "deleted" and r["evidence"]["moved"] > 8 and 0 <= r["evidence"]["locked_ms"] < 5000)
    ok("every file of the outside crate stayed", [x for x in after if x in third] == third)
    ok("nothing of ours is left in deps or beside it", not [x for x in after if re.search(r"(^|/)(lib)?(app|mid|seven)(-|\.|$)", x) and ".fingerprint" not in x])
    ok("... nor in cargo's records", not [x for x in after if re.search(r"\.fingerprint/(app|mid)-", x)])
    ok("nothing is left aside", glob.glob(slot + "/*.reclaim-*") == [])
    now = seen()
    ok("it reads as stripped, and keeps its age", now["stripped"] == 1 and (now["top_mtime"], now["fp_mtime"]) == (was["top_mtime"], was["fp_mtime"]))
    rc, out = build()
    ok("the next build: the outside crate is Fresh, ours are compiled, the same test passes", rc == 0 and "Fresh cfg-if" in out and "Compiling mid" in out and "Compiling app" in out and "seven ... ok" in out)
    ok("after a build it reads as not stripped again", seen()["stripped"] == 0)
    w("mid/src/lib.rs", "pub fn n() -> u32 { 8 }\n")
    strip(); rc, out = build()
    ok("a strip never makes a test green: with the code broken the test is red", rc != 0 and "seven ... FAILED" in out)
    script_g = J.apply_script(conf, [{"action": "strip-target", "act": True, "path": slot + "/remote-target-guest"}, {"action": "strip-target", "act": True, "path": root + "/locks"}])
    os.makedirs(slot + "/remote-target-guest/debug/deps")
    res = J.parse_results(subprocess.run(["bash", "-s"], input=script_g, capture_output=True, text=True, cwd="/").stdout)[0]
    ok("a guest target and a folder that is no slot's target are refused", [x["result"] for x in res] == ["refused", "refused"])


if __name__ == "__main__":
    plan_tests()
    tmp = tempfile.mkdtemp(prefix="janitor-strip-")
    try:
        cargo_tests(tmp)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print("FAILS", len(FAILS))
    sys.exit(1 if FAILS else 0)
