# L6: run each gate train2 selected (from /tmp/l6-sel-<pr>.json) in one worktree; cargo blocked via PATH stub. Prints GATE <rc> <key> and a tail per non-zero.
import json, os, subprocess, sys, time
wt, selp, out = sys.argv[1], sys.argv[2], sys.argv[3]
env = dict(os.environ, PATH="/var/tmp/l6-nocargo:" + os.environ["PATH"])
# L9 2 Dec (L7 RECIPES.md 252f88f3 recipes 1+2, XO order, L6 GO): ONE gate gets real cargo (its own small workspace,
# its own warm target; the arm's private NOSTROMO_CARGO_LOCK kept); ONE gate gets the pinned amtool/promtool. All others unchanged.
REAL_CARGO = ("scripts/check-sampleci-embed-tests.sh",)
CARGO_BIN = os.path.expanduser("~/.cargo/bin")
MON = "/home/builduser/review_lane/tools/monitoring-bin"
# L9 2 Dec (L7 PGFABRIC-COLLISION.md b55aa3d6): gates that take a fixed host resource (pg-fabric's port range) take turns
# across arms on this host under their own lock; the gate's timeout starts once the lock is held. Lock times are printed.
import fcntl
HOSTWIDE = ("scripts/check-cfn-template-tests.sh",)
# L9 (XO ruling): a slow-under-load check gets a longer cap; the check itself is unchanged (throttling never blocks testing)
LONG_CAP = {"scripts/test-monitoring-vector-targets.sh": 2700}
def run_gate(key, cmd, **kw):
    if key in LONG_CAP: kw["timeout"] = LONG_CAP[key]
    if key not in HOSTWIDE: return subprocess.run(cmd, **kw)
    w0 = time.time()
    with open("/tmp/l6-arm-hostwide-cfn.lock", "w") as lf:
        fcntl.flock(lf, fcntl.LOCK_EX)
        print(f"HOSTWIDE-LOCK taken {time.strftime('%H:%M:%SZ', time.gmtime())} waited={round(time.time()-w0,1)}s {key}", flush=True)
        try: return subprocess.run(cmd, **kw)
        finally: print(f"HOSTWIDE-LOCK released {time.strftime('%H:%M:%SZ', time.gmtime())} {key}", flush=True)
def gate_env(key, env):
    env = dict(env)
    if key in REAL_CARGO:
        env["PATH"] = CARGO_BIN + ":" + ":".join(p for p in env["PATH"].split(":") if p != "/var/tmp/l6-nocargo")
        env["CARGO_TARGET_DIR"] = os.path.expanduser("~/gatearm/target-sampleci-embed")
    if key == "scripts/test-monitoring-vector-targets.sh":
        env["PATH"] = MON + ":" + env["PATH"]
    return env
res = []
for g in json.load(open(selp))["gates"]:
    s, args = g["script"], g["args"] or []
    cmd = (["python3", s] if s.endswith(".py") else ["bash", s]) + args
    t = time.time()
    try:
        p = run_gate(g["key"], cmd, cwd=wt, env=gate_env(g["key"], env), capture_output=True, text=True, timeout=900, stdin=subprocess.DEVNULL)
        rc, o = p.returncode, (p.stdout + p.stderr)
    except subprocess.TimeoutExpired as e:
        rc, o = "TIMEOUT", str(e)
    res.append({"key": g["key"], "rc": rc, "secs": round(time.time() - t, 1), "cargo_blocked": o.count("L6-CARGO-BLOCKED"), "tail": o[-1500:]})
    print(f"GATE rc={rc} {round(time.time()-t,1)}s cargo_blocked={o.count('L6-CARGO-BLOCKED')} {g['key']}", flush=True)
json.dump(res, open(out, "w"), indent=1)
bad = [r for r in res if r["rc"] != 0]
print(f"SUMMARY ran={len(res)} rc0={len(res)-len(bad)} nonzero={len(bad)}")
for r in bad: print("---", r["key"], "rc", r["rc"]); print(r["tail"][-700:])
