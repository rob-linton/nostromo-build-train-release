# L6 1 Dec (XO S8.9 lever 6): parallel variant of l6-docsgate-exec.py. Same inputs, same res json and print format.
# SERIAL gates (shared lane pool / build lock / live backend / fixed /tmp paths, per the 1 Dec read of all 47 arm
# scripts) run one at a time in the normal environment; every other gate runs up to L6_ARM_PAR (default 4) at a time,
# each with its own TMPDIR. Cargo stays blocked via the PATH stub, exactly as in the serial exec.
import json, os, re, subprocess, sys, tempfile, threading, time, shutil, fcntl
NOLANE = "[test-lane] ERROR: no free lane"   # L6 3 Dec: a gate that never got a test lane did not run
from concurrent.futures import ThreadPoolExecutor
wt, selp, out = sys.argv[1], sys.argv[2], sys.argv[3]
# L6 15 Dec (diagnostic; observer ruling via L9/XO on #86447 train2-daemon --self-test): every gate's WHOLE output also goes to
# <out>.full/<key>.log (the json keeps its 1500-char tail as before), so a red case is never cut off. Cleared at each arm start.
FULLD = out + ".full"
shutil.rmtree(FULLD, ignore_errors=True)
# L6 14 Dec (L9 via observer 18:36 AEDT): a gate's output names this arm's worktree (~/gatearm/wt-<id>-par, a different length
# for a PR arm and its base arm) and its private TMPDIR (random). Both become fixed tokens BEFORE any tail slice, so the kept
# last-N chars start at the same place in a PR arm and its base arm. keep_logs, rc and the cargo-blocked count are unchanged.
_WT = sorted({x.rstrip("/") for x in (wt, os.path.realpath(wt)) if x.rstrip("/")}, key=len, reverse=True)
def wtnorm(o, td=None):
    for x in _WT: o = o.replace(x, "WT")
    if td:
        for x in sorted({td.rstrip("/"), os.path.realpath(td).rstrip("/")}, key=len, reverse=True): o = o.replace(x, "TD")
    return o
PAR = int(os.environ.get("L6_ARM_PAR", "4"))
SERIAL = ("check-tests-lane.sh", "check-vector-security-suites.sh", "canary-sweep.sh", "governance-safety-battery.sh",
          "test-secrets-off-argv-s13y.sh", "check-consumer-workspaces-test.sh")
base_env = dict(os.environ, PATH="/var/tmp/l6-nocargo:" + os.environ["PATH"])
# L9 2 Dec (L7 RECIPES.md 252f88f3 recipes 1+2, XO order, L6 GO): ONE gate gets real cargo (its own small workspace,
# its own warm target; the arm's private NOSTROMO_CARGO_LOCK kept); ONE gate gets the pinned amtool/promtool. All others unchanged.
REAL_CARGO = ("scripts/check-sampleci-embed-tests.sh",)
CARGO_BIN = os.path.expanduser("~/.cargo/bin")
MON = "/home/builduser/review_lane/tools/monitoring-bin"
# L9 2 Dec (L7 PGFABRIC-COLLISION.md b55aa3d6): gates that take a fixed host resource (pg-fabric's port range) take turns
# across arms on this host under their own lock; the gate's timeout starts once the lock is held. Lock times are printed.
import fcntl
HOSTWIDE = ("scripts/check-cfn-template-tests.sh", "scripts/check-sampleci-embed-tests.sh")
# L6 2 Dec 17:5xZ: one host-wide lock file per gate. The embed gate's real-cargo target (~/gatearm/target-sampleci-embed) is
# shared by every arm on the host while each arm keeps a private cargo lock, so two arms raced it (#85148's arm: doctest
# "extern location for candle_core does not exist"). The cfn lock path is unchanged.
HOSTWIDE_LOCK = {"scripts/check-cfn-template-tests.sh": "/tmp/l6-arm-hostwide-cfn.lock",
                 "scripts/check-sampleci-embed-tests.sh": "/tmp/l6-arm-hostwide-sampleci-embed.lock"}
# L9 (XO ruling): a slow-under-load check gets a longer cap; the check itself is unchanged (throttling never blocks testing)
LONG_CAP = {"scripts/test-monitoring-vector-targets.sh": 2700,
            # L6 6 Dec (XO): 6 of 10 arm runs hit 900 s (completed: 198-838 s); 2700 s until uncapped walls give a p90
            "scripts/test-ExampleOrg-io-feature-battery-redproof.sh": 2700,
            # L6 23 Dec (XO GO + observer): 79 kept self-test results p90 817 s, max 862 s under the 900 s default; one TIMEOUT
            # (#88918 026348e4, 07:38Z) at worker_b load ~100 on 48 cores. 1800 s = 2.2x p90; the check itself is unchanged.
            "scripts/full-surface-classification-lane.sh --self-test": 1800,
            # Optimiser 26 Dec (XO 16:17 AEDT): 7 of these two hit 900 s today and refused finished heads for that alone. The sweep passed at
            # 738 to 899 s; the provisioner self-test takes 1,865 to 2,038 s as a row of its own. Both checks are unchanged.
            "scripts/test-pipe-grep-sweep.sh": 3600,
            "scripts/check-vector-rag-provisioner-selftest.sh": 3600}
# L6 6 Dec (XO GO): each gate runs in its OWN process group (start_new_session). On timeout the whole group gets SIGTERM, then
# SIGKILL after GATE_KILL_GRACE s, so a gate's background children (the ExampleOrg-io stub appliance: 3 leaked on worker_a when
# subprocess.run SIGKILLed only the gate's bash and its EXIT trap never ran) die with it. If the runner itself is stopped
# (SIGTERM/SIGHUP/SIGINT, e.g. the arm's ssh drops), every live gate group is killed the same way before it exits.
import signal
GATE_KILL_GRACE = float(os.environ.get("L6_GATE_KILL_GRACE", "10"))
LIVE_PG = set(); LIVE_LOCK = threading.Lock()
def _killpg(pg, grace):
    try: os.killpg(pg, signal.SIGTERM)
    except ProcessLookupError: return
    end = time.time() + grace
    while time.time() < end:
        try: os.killpg(pg, 0)
        except ProcessLookupError: return
        time.sleep(0.2)
    try: os.killpg(pg, signal.SIGKILL)
    except ProcessLookupError: pass
def _grouprun(cmd, timeout=None, **kw):
    kw.pop("capture_output", None)
    p = subprocess.Popen(cmd, start_new_session=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, **kw)
    with LIVE_LOCK: LIVE_PG.add(p.pid)
    try:
        try: out, err = p.communicate(timeout=timeout)
        except subprocess.TimeoutExpired:
            _killpg(p.pid, GATE_KILL_GRACE); out, err = p.communicate()
            raise subprocess.TimeoutExpired(cmd, timeout, output=out, stderr=err)
        return subprocess.CompletedProcess(cmd, p.returncode, out, err)
    finally:
        with LIVE_LOCK: LIVE_PG.discard(p.pid)
def _on_stop(signum, frame):
    with LIVE_LOCK: pgs = list(LIVE_PG)
    for pg in pgs: _killpg(pg, 2)
    os._exit(128 + signum)
for _s in (signal.SIGTERM, signal.SIGHUP, signal.SIGINT): signal.signal(_s, _on_stop)
def run_gate(key, cmd, **kw):
    if key in LONG_CAP: kw["timeout"] = LONG_CAP[key]
    if key not in HOSTWIDE: return _grouprun(cmd, **kw)
    w0 = time.time()
    with open(HOSTWIDE_LOCK[key], "w") as lf:
        fcntl.flock(lf, fcntl.LOCK_EX)
        print(f"HOSTWIDE-LOCK taken {time.strftime('%H:%M:%SZ', time.gmtime())} waited={round(time.time()-w0,1)}s {key}", flush=True)
        try: return _grouprun(cmd, **kw)
        finally: print(f"HOSTWIDE-LOCK released {time.strftime('%H:%M:%SZ', time.gmtime())} {key}", flush=True)
def gate_env(key, env):
    env = dict(env)
    if key in REAL_CARGO:
        env["PATH"] = CARGO_BIN + ":" + ":".join(p for p in env["PATH"].split(":") if p != "/var/tmp/l6-nocargo")
        env["CARGO_TARGET_DIR"] = os.path.expanduser("~/gatearm/target-sampleci-embed")
    if key == "scripts/test-monitoring-vector-targets.sh":
        env["PATH"] = MON + ":" + env["PATH"]
    # L6 2 Dec (XO GO, #85178 NO DATA): the order test needs a REAL promtool and amtool on PATH; /var/tmp/opsb/tools/bin holds
    # the sha-checked upstream builds (setup doc). The reload-confirm row passes its binaries by path, so it needs no PATH change.
    if key == "scripts/test-install-monitoring-order.sh":
        env["PATH"] = "/var/tmp/opsb/tools/bin:" + env["PATH"]
    return env
# L6 1 Dec 16:1xZ (XO: the 14414 embed gate exited 101 and its cargo log died with its TMPDIR): on a NONZERO rc (incl.
# TIMEOUT), before the gate's private TMPDIR is removed, keep each log in it: its error lines and its last 200 lines go to
# <out>.logs/<gate>.log on the host AND (capped) into the result json as log_excerpt. rc 0 is unchanged (nothing kept, no new keys).
KEEP_MAX_FILES, KEEP_MAX_READ, KEEP_EXCERPT = 20, 64 * 1024 * 1024, 12000
def keep_logs(key, td):
    if not td or not os.path.isdir(td): return None, ""
    files = []
    for root, _, names in os.walk(td):
        for n in names:
            fp = os.path.join(root, n)
            try:
                if os.path.islink(fp) or not os.path.isfile(fp): continue
                files.append((os.path.getmtime(fp), fp))
            except OSError: continue
    parts = []
    for _, fp in sorted(files, reverse=True)[:KEEP_MAX_FILES]:
        try:
            with open(fp, "rb") as fh: data = fh.read(KEEP_MAX_READ)
        except OSError: continue
        if b"\0" in data[:8192]: continue
        lines = data.decode("utf-8", "replace").splitlines()
        errs = [l for l in lines if "error[" in l or l.startswith("error:") or l.startswith("error ")][:200]
        parts.append(f"=== {os.path.relpath(fp, td)} ({len(lines)} lines)\n--- error lines ({len(errs)}):\n" + "\n".join(errs)
                     + "\n--- last 200 lines:\n" + "\n".join(lines[-200:]) + "\n")
    if not parts: return None, ""
    d = out + ".logs"; os.makedirs(d, exist_ok=True)
    lp = os.path.join(d, key.replace("/", "_") + ".log"); body = "".join(parts)
    with open(lp, "w") as fh: fh.write(body)
    return lp, body
# L6 2 Dec (XO ruling): gates that cannot run in the arm (they need real backend/tools cargo, which the arm stubs; in every
# arm result to date: vector-wire 77 rc 2 + 3 TIMEOUT, full-surface-classification 25 rc 2 + 14 TIMEOUT, memory-dropin 62
# rc 1 + 3 TIMEOUT, never rc 0) are left out of the arm's grade and run with real cargo as their own row
# (rr/queue-X-gaterow.sh) for every PR that touches their trigger files; the signer requires that row green.
NOT_ARM = ("scripts/check-vector-wire-conformance.sh", "scripts/check-full-surface-classification.sh",
           "scripts/test-sampleci-memory-dropin.sh",
           "scripts/milvus-pymilvus-e2e.sh")  # L6 2 Dec 17:4xZ (L9): needs a test lane; the arm ran it off-lane, so every arm said COULD NOT LOOK
gates = json.load(open(selp))["gates"]
for g in gates:
    if g["key"] in NOT_ARM: print(f"NOT-ARM {g['key']} (needs real cargo: runs as its own gate row)", flush=True)
gates = [g for g in gates if g["key"] not in NOT_ARM]
# A310, optimiser 26 Dec: the vector suite needs cargo, which the arm blocks: 853 kept results with rows in scope, none ever a pass (NOT-RUN, rc 2).
# It still took a test lane and the host-wide lock below for a median 46 s (up to 143 s), and every other arm waited behind it. Its own --plan
# says in seconds whether any row is in scope (no lane, no lock, no cargo): none = its normal pass; some = NOT-RUN, as before, beside its own row.
VEC = "scripts/check-vector-security-suites.sh"
def vec_plan(g):
    if g["key"] != VEC or g["script"] != VEC or g["args"]: return False
    try: return "--plan)" in open(os.path.join(wt, VEC), errors="replace").read()   # an older head without the flag runs as before
    except OSError: return False
res = [None] * len(gates)
plock = threading.Lock()

def run(i, private_tmp):
    g = gates[i]; s, args = g["script"], g["args"] or []
    if g.get("not_applicable"):  # L6 1 Dec (XO, L7 recipe): train2 marks it not applicable to a tree (train2.py:151): never run
        why = "NOT RUN: train2 marks it not applicable: " + str(g["not_applicable"])
        res[i] = {"key": g["key"], "rc": "N/A", "secs": 0, "cargo_blocked": 0, "tail": why}
        with plock: print(f"GATE rc=N/A 0s {g['key']} ({why})", flush=True)
        return
    if g.get("skipped"):  # L6 2 Dec (XO rule, L9 audit): train2 skipped it here (e.g. "cargo: the train builds this"): NOT-RUN,
        # never a pass. The signer counts it only beside a green gate row for the same gate at the same head.
        why = "NOT RUN: train2 skipped it in the arm (" + str(g["skipped"]) + "); counts only beside a green gate row at this head"
        res[i] = {"key": g["key"], "rc": "NOT-RUN", "secs": 0, "cargo_blocked": 0, "tail": why}
        with plock: print(f"GATE rc=NOT-RUN 0s {g['key']} ({why})", flush=True)
        return
    # L6 15 Dec (L9, #86676): preview-hold at a PR head needs --pr N (the PR's own rows have no "(#N)" commit until the squash) and
    # --pr-base (the PR's merge-base, from remote-arm-par.sh). Only when the manifest gives no args and both values are well formed.
    if s == "scripts/check-preview-manual-hold.sh" and not args:
        _pr, _mb = os.environ.get("L6_ARM_PR", ""), os.environ.get("L6_ARM_MB", "")
        if re.fullmatch(r"[0-9]+", _pr) and re.fullmatch(r"[0-9a-f]{40}", _mb):
            args = ["--pr", _pr, "--pr-base", _mb]
            # L6 15 Dec (#86784): main's copy takes only [--base REF] ("unknown argument --pr", rc 2): read the script at this head
            try:
                if "--pr-base" not in open(os.path.join(wt, s), errors="replace").read():
                    args = ["--base", _mb]
            except OSError:
                pass
    cmd = (["python3", s] if s.endswith(".py") else ["bash", s]) + args
    vp = vec_plan(g)
    if vp: cmd.append("--plan")
    env = dict(base_env); td = None
    if private_tmp:
        td = tempfile.mkdtemp(prefix="l6arm-"); env["TMPDIR"] = td
    env = gate_env(g["key"], env)
    # L6 3 Dec (L9, #85209): a gate whose fixtures swallow the cargo stub's stderr (test-build-train: 4 FAILs, all the stub) never
    # showed L6-CARGO-BLOCKED, so it graded NEW instead of CB. The stub also appends to $L6_CB_MARK; any line there = cargo blocked.
    mfd, mark = tempfile.mkstemp(prefix="l6cb-"); os.close(mfd); env["L6_CB_MARK"] = mark
    t = time.time(); rc, o = None, ""
    try:
        p = run_gate(g["key"], cmd, cwd=wt, env=env, capture_output=True, text=True, timeout=900, stdin=subprocess.DEVNULL)
        rc, o = p.returncode, (p.stdout + p.stderr)
    except subprocess.TimeoutExpired as e:
        rc, o = "TIMEOUT", str(e)
    finally:
        lp, lx = (None, "")
        if rc != 0:
            try: lp, lx = keep_logs(g["key"], td)
            except Exception as e: lp, lx = None, f"keep_logs failed: {e}"
        if td: shutil.rmtree(td, ignore_errors=True)
    o = wtnorm(o, td)
    cb = o.count("L6-CARGO-BLOCKED")
    try:
        with open(mark, errors="replace") as fh: cb = max(cb, sum(1 for _ in fh))
    except OSError: pass
    try: os.remove(mark)
    except OSError: pass
    if vp and rc == 0 and "PLAN only:" in o: rc, cb, o = 2, 1, "L6-CARGO-BLOCKED: rows are in scope and need cargo; only --plan was run (A310)\n" + o
    if rc == 97:  # L6 2 Dec (XO rule): rc 97 = the arm's blocked cargo stub exited: the gate did NOT run (never a pass, never a red)
        res[i] = {"key": g["key"], "rc": "NOT-RUN", "rc_raw": 97, "secs": round(time.time() - t, 1), "cargo_blocked": cb, "tail": "NOT RUN: rc 97 (cargo is blocked in the arm); counts only beside a green gate row at this head\n" + o[-1400:]}
    elif rc == 2:  # standing XO rule: a BLOCKED or rc 2 step is NOT RUN (a gate's exit 2 = could not look / NO DATA), never a red
        res[i] = {"key": g["key"], "rc": "NOT-RUN", "rc_raw": 2, "secs": round(time.time() - t, 1), "cargo_blocked": cb, "tail": "NOT RUN: rc 2 (the gate could not look / NO DATA); counts only beside a green gate row at this head\n" + o[-1200:]}
    elif rc != 0 and NOLANE in o:  # L6 3 Dec (L2/L9, #85059): test-lane found no free lane, so the gate never ran: NOT-RUN, never a red
        res[i] = {"key": g["key"], "rc": "NOT-RUN", "rc_raw": rc, "secs": round(time.time() - t, 1), "cargo_blocked": cb, "tail": "NOT RUN: test-lane found no free lane; counts only beside a green gate row at this head\n" + o[-1400:]}
    else:
        res[i] = {"key": g["key"], "rc": rc, "secs": round(time.time() - t, 1), "cargo_blocked": cb, "tail": o[-1500:]}
        try:
            os.makedirs(FULLD, exist_ok=True)
            with open(os.path.join(FULLD, "".join(c if c.isalnum() or c in "._+-" else "_" for c in g["key"]) + ".log"), "w") as _fh: _fh.write(str(o))
        except OSError: pass
    if lp or lx: res[i]["log_file"] = lp; res[i]["log_excerpt"] = lx[-KEEP_EXCERPT:]
    with plock:
        print(f"GATE rc={res[i]['rc']} {round(time.time()-t,1)}s cargo_blocked={cb} {g['key']} [{'par' if private_tmp else 'serial'}]", flush=True)

# A310: only a gate that runs takes the host-wide lock; one that train2 skipped, or the vector suite's --plan, shares nothing.
ser = [i for i, g in enumerate(gates) if any(k in g["key"] for k in SERIAL) and not (g.get("skipped") or g.get("not_applicable") or vec_plan(g))]
par = [i for i in range(len(gates)) if i not in ser]
t0 = time.time()
# L6 1 Dec: several arms may share a host, so the SERIAL gates take a host-wide flock (one serial gate per host at a time).
def run_serial():
    for i in ser:
        with open("/tmp/l6-arm-serial-gates.lock", "w") as lf:
            fcntl.flock(lf, fcntl.LOCK_EX)
            run(i, False)
st = threading.Thread(target=run_serial); st.start()
with ThreadPoolExecutor(max_workers=PAR) as ex:
    list(ex.map(lambda i: run(i, True), par))
st.join()
json.dump(res, open(out, "w"), indent=1)
bad = [r for r in res if r["rc"] not in (0, "N/A")]  # N/A = train2 not_applicable: never run, not a red
print(f"SUMMARY ran={len(res)} rc0={len(res)-len(bad)} nonzero={len(bad)} wall={round(time.time()-t0)}s par={PAR} serial={len(ser)}")
for r in bad: print("---", r["key"], "rc", r["rc"]); print(r["tail"][-700:])
