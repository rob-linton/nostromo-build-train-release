"""t.py <script>: which guard ec2-stop-started.sh would stop. Dry only: nothing is signalled, the sleeps end by themselves."""
import os, shutil, subprocess, sys, tempfile, time
if "L6_STOP_DRY" not in open(sys.argv[1]).read(): sys.exit("this script has no dry switch: it would really stop the fixture's processes; not run")      # 28 Dec 2026: it did
S = os.path.abspath(sys.argv[1]); G = "/usr/bin/gnutimeout" if os.path.exists("/usr/bin/gnutimeout") else "/usr/bin/timeout"
d = tempfile.mkdtemp(prefix="stopguard-"); os.makedirs(d + "/review_lane/detached"); os.makedirs(d + "/b")
for n in ("timeout", "gnutimeout"): shutil.copy(G, f"{d}/b/{n}")
T, N = f"{d}/b/timeout", f"{d}/b/gnutimeout"
CASES = {   # name: (what the row runs, what must come out)
 "guard-gnutimeout": (f"setsid {N} 21600 sleep 45 & wait", "gnutimeout 21600"),
 "guard-timeout-as-before": (f"setsid {T} 21600 sleep 45 & wait", "timeout 21600"),
 "guard-with-a-timeout-inside": (f"setsid {N} 21600 bash -c '{T} 240 sleep 44; sleep 1' & wait", "gnutimeout 21600"),
 "guard-with-its-own-kind-inside": (f"setsid {N} 21600 bash -c '{N} 240 sleep 44; sleep 1' & wait", "gnutimeout 21600"),
 "two-guards-side-by-side": (f"setsid {N} 21600 sleep 45 & setsid {N} 21601 sleep 45 & wait", "REFUSE 2"),
 "no-guard": ("sleep 45 & wait", "REFUSE 0"),
}
bad = 0; row = []
for n, (c, want) in CASES.items():
    f = open(f"{d}/review_lane/detached/{n}-m.log", "w"); f.write("REMOTE-RUN START\n"); f.flush()
    row.append(subprocess.Popen(["bash", "-c", c], stdout=f, stderr=f, start_new_session=True))
other = subprocess.Popen([N, "21600", "sleep", "45"], stdout=subprocess.DEVNULL)      # another row's guard: never taken
time.sleep(1)
for n, (c, want) in CASES.items():
    r = subprocess.run(["bash", S, n + "-m", "dry"], capture_output=True, text=True, env=dict(os.environ, HOME=d, STOP_SH="bash", L6_STOP_DRY="1"), timeout=60)
    out = (r.stdout + r.stderr).strip(); log = open(f"{d}/review_lane/detached/{n}-m.log").read()
    ok = want in out and "NOT-RUN" not in log and (want.startswith("REFUSE") or "/b/" + want in out and "DRY nothing stopped" in out)
    bad += not ok; print("ok " if ok else "BAD", n, "|", out.replace("\n", " / ").replace(d, "")[:150])
print("still running after it:", sum(p.poll() is None for p in row), "of", len(row)); [p.wait() for p in row + [other]]; shutil.rmtree(d)
print(f"STOP-GUARD {len(CASES)} cases, {bad} wrong"); sys.exit(bad > 0)
