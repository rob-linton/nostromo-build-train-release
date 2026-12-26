#!/usr/bin/env python3
"""A302: the vendored-crate step, with the real cargo on a tiny workspace. usage: test_vendor_epoch.py [vendor_epoch.py]
A slot is <root>/review_lane-t (clone, remote-wt, remote-target-l6); each row makes its own checkout there, as the train does."""
import os, subprocess as sp, sys, tempfile, time
STEP = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor_epoch.py"))
R = tempfile.mkdtemp(prefix="vend-", dir=os.environ.get("TMPDIR")); S = R + "/review_lane-t"; C = S + "/clone"; T = S + "/remote-target-l6"; D = R + "/review_lane/detached"
SW = R + "/SLOTS"; bad = []; N = [0]
E = dict(os.environ, CARGO_TARGET_DIR=T, CARGO_NET_OFFLINE="true", GIT_AUTHOR_DATE="2026-12-01T00:00:00Z", GIT_COMMITTER_DATE="2026-12-01T00:00:00Z")
E.pop("RUSTC_WRAPPER", None); E.pop("CARGO_BUILD_TARGET_DIR", None)
def sh(*a, cwd=C, env=E): return sp.run(a, cwd=cwd, env=env, capture_output=True, text=True, check=True).stdout.strip()
def put(p, t):
    p = C + "/" + p; os.makedirs(os.path.dirname(p), exist_ok=True); open(p, "w").write(t)
def commit(m, env=E): sh("git", "add", "-A"); sh("git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", m, env=env); return sh("git", "rev-parse", "HEAD")
for d in (C, T, D, S + "/remote-wt"): os.makedirs(d)
sh("git", "init", "-q")
put("backend/Cargo.toml", '[workspace]\nmembers = ["app"]\nexclude = ["vendor"]\nresolver = "2"\n[patch.crates-io]\nvend = { path = "vendor/vend" }\n')
put("backend/app/Cargo.toml", '[package]\nname = "app"\nversion = "0.1.0"\nedition = "2021"\n[dependencies]\nvend = { path = "../vendor/vend" }\n')
put("backend/app/src/main.rs", 'fn main() { println!("{}", vend::n()); }\n')
put("backend/vendor/vend/Cargo.toml", '[package]\nname = "vend"\nversion = "1.0.0"\nedition = "2021"\n')
put("backend/vendor/vend/src/lib.rs", "pub fn n() -> u32 { 1 }\n")
A = commit("a"); put("backend/vendor/vend/src/lib.rs", "pub fn n() -> u32 { 2 }\n"); B = commit("b")
NEW = commit_new = None
def row(sha, step=True, edit=None):
    """one row: checkout, the step, a build, the program; answers (vend compiled?, what it printed, the step's line)"""
    N[0] += 1; wt = f"{S}/remote-wt/{sha[:8]}-{N[0]}"; log = f"{D}/r{N[0]}-t.log"; time.sleep(1.1)
    sh("git", "worktree", "add", "--detach", wt, sha)
    with open(log, "w") as f:
        f.write("REMOTE-RUN START\n"); f.flush()
        if step: sp.run([sys.executable, "-I", STEP, wt, T, SW], stdout=f, stderr=f)
        if edit: edit(wt)
        time.sleep(0.05); b = sp.run(["cargo", "run", "-q", "-v"] if 0 else ["cargo", "run"], cwd=wt + "/backend", env=E, capture_output=True, text=True); f.write(b.stderr)
    line = [l for l in open(log) if "REMOTE-RUN VENDOR" in l]
    sh("git", "worktree", "remove", "--force", wt)
    return "Compiling vend" in b.stderr, b.stdout.strip(), line[0].strip() if line else ""
def ok(name, got, compiled, out, word):
    g = got[0] == compiled and got[1] == out and word in got[2]; print("ok  " if g else "FAIL", name, "|", *got)
    if not g: bad.append(name)
ok("off: as today", row(A), True, "1", "off"); ok("off: compiled again, as today", row(A), True, "1", "off")
open(SW, "w").write("t\n")
ok("first row of the slot", row(A), True, "1", "new"); ok("same code: NOT compiled again", row(A), False, "1", "same")
ok("changed vendored code is compiled again", row(B), True, "2", "new"); ok("and then not again", row(B), False, "2", "same")
ok("back to the first code: compiled again", row(A), True, "1", "new"); ok("same again", row(A), False, "1", "same")
ok("a row without the step, with other code", row(B, step=False), True, "2", ""); ok("the row after it trusts nothing", row(A), True, "1", "new")
open(SW, "w").write("other\n"); ok("switched off, other code", row(B), True, "2", "off")
open(SW, "w").write("all\n"); ok("switched on again: trusts nothing", row(A), True, "1", "new"); ok("same after it", row(A), False, "1", "same")
now = dict(E, GIT_COMMITTER_DATE="@%d +0000" % time.time(), GIT_AUTHOR_DATE="@%d +0000" % time.time())
put("backend/vendor/vend/src/lib.rs", "pub fn n() -> u32 { 3 }\n"); F = commit("c", now)
ok("vendored code changed today: as before", row(F), True, "3", "48 hours"); ok("vendored code changed today: again", row(F), True, "3", "48 hours")
ok("the row after it trusts nothing", row(A), True, "1", "new")
os.unlink(T + "/.l6-vendor-epoch"); ok("marker lost: compiled again", row(A), True, "1", "new")
print("BAD " + ", ".join(bad) if bad else "OK"); sys.exit(1 if bad else 0)
