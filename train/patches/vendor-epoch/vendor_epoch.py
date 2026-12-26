import os, sys, time, subprocess
wt, tgt, sw = sys.argv[1:4]
t0 = time.time()
slot = os.path.basename(os.path.dirname(tgt.rstrip("/"))).replace("review_lane-", "", 1)
mark = os.path.join(tgt, ".l6-vendor-epoch")
def say(s): print("REMOTE-RUN VENDOR %s (%.1fs)" % (s, time.time() - t0))
def off(s):
    try: os.unlink(mark)          # a row without this step may build other vendored code here: the next one starts a new epoch
    except FileNotFoundError: pass
    say(s); sys.exit(0)
try: on = open(sw).read().split()
except OSError: on = []
if slot not in on and "all" not in on: off("off")
vend = os.path.join(wt, "backend", "vendor")
r = subprocess.run(["git", "-C", wt, "rev-parse", "HEAD:backend/vendor"], capture_output=True, text=True)
tree = r.stdout.strip()
if r.returncode or len(tree) != 40 or not os.path.isdir(vend): off("no backend/vendor")
r = subprocess.run(["git", "-C", wt, "log", "-1", "--format=%ct", "HEAD", "--", "backend/vendor"], capture_output=True, text=True)
if not r.stdout.strip().isdigit() or t0 - int(r.stdout) < 48 * 3600: off("changed in the last 48 hours: built as before")
old, seen = None, 0
try:
    f = open(mark).read().split(); seen = os.stat(mark).st_mtime
    if len(f) == 2 and f[0] == tree: old = int(f[1])
except (OSError, ValueError): pass
why = "same code as before"
if old is None: why = "first row or changed code"
else:                             # a row that worked here since then without this step: its log lacks the line, so nothing is certain
    own = os.path.realpath("/proc/self/fd/2")
    d = os.path.join(os.path.dirname(os.path.dirname(tgt.rstrip("/"))), "review_lane", "detached")
    for e in os.scandir(d):
        if e.name.endswith("-" + slot + ".log") and os.path.realpath(e.path) != own and e.stat().st_mtime >= seen:
            with open(e.path, "rb") as g:
                if not any(b"REMOTE-RUN VENDOR " + k in t for t in [g.read(262144)] for k in (b"same", b"new")): old, why = None, "a row without this step ran here: " + e.name; break
ep = old or time.time_ns()
tmp = mark + ".new"
with open(tmp, "w") as g: g.write("%s %d" % (tree, ep)); g.flush(); os.fsync(g.fileno())
os.replace(tmp, mark)             # written before any file is touched, and again by every row: its own time says when this slot was last seen
n = 0
for p, ds, fs in os.walk(vend, topdown=False):
    for x in fs: os.utime(os.path.join(p, x), ns=(ep, ep), follow_symlinks=False); n += 1
    os.utime(p, ns=(ep, ep))
say("%s, %d files, tree %s: %s" % ("same" if old else "new", n, tree[:10], why))
