#!/usr/bin/env python3
"""scan_look.py [commit]: the parked-library audit, alone, before a hand-over. Run it in a clone of the product repo; no commit named = HEAD.

It takes the test file OUT OF THE COMMIT and runs exactly that, compiled alone against the commit's own source: about five seconds, no build of the
crate, no database. The rule is never copied here (the observer, 28 Dec 2026): if the file no longer stands alone, this says NOT LOOKED and goes.
A lane's own look: no row, no condition for landing, nothing reads its answer. The change's own row runs the same test as always.
End: 0 clean, 1 the test names a query, 3 not looked. Writes only a temporary folder, removed at the end, and ~/.cache/scan-look (one small library).

In plain English: hear in five seconds, not after half an hour, that a new database query forgot to leave out parked libraries."""
import io, os, subprocess, sys, tarfile, tempfile, time
FILE = "backend/crates/sample_project-api/tests/pr_1703_followup_parked_library_query_audit.rs"
CACHE = os.path.expanduser("~/.cache/scan-look")


def out(code, text): print(text); sys.exit(code)


def run(a, **k): return subprocess.run(a, capture_output=True, **k)


def walkdir():
    """the one library the test uses, built once for this compiler: (its file, its folder)"""
    os.makedirs(CACHE, exist_ok=True); v = run(["rustc", "--version"], cwd=CACHE, text=True).stdout.split(); d = os.path.join(CACHE, v[1] if len(v) > 1 else "none"); deps = os.path.join(d, "target/debug/deps")
    f = lambda: sorted(x for x in (os.listdir(deps) if os.path.isdir(deps) else []) if x.startswith("libwalkdir-") and x.endswith(".rlib"))
    if not f():
        os.makedirs(d + "/src", exist_ok=True); open(d + "/src/lib.rs", "w").close()
        open(d + "/Cargo.toml", "w").write('[package]\nname = "scan-look"\nversion = "0.1.0"\nedition = "2021"\n[dependencies]\nwalkdir = "2"\n[workspace]\n')
        env = {k: x for k, x in os.environ.items() if k != "RUSTC_WRAPPER"}; env.update(CARGO_TARGET_DIR=d + "/target", RUSTC_WRAPPER="")
        r = run(["cargo", "build", "--offline"], cwd=d, env=env, text=True)
        if not f(): out(3, "SCAN-LOOK NOT LOOKED: the library walkdir could not be built here: " + (r.stderr.strip().splitlines() or ["?"])[-1][:200])
    return os.path.join(deps, f()[0]), deps


def main(argv):
    t = time.time(); c = argv[1] if len(argv) > 1 else "HEAD"
    if c.startswith("-"): out(3, __doc__)
    r = run(["git", "rev-parse", "--verify", "--quiet", c + "^{commit}"], text=True); sha = r.stdout.strip()
    if r.returncode or not sha: out(3, f"SCAN-LOOK NOT LOOKED: no commit {c} in this clone")
    top = run(["git", "rev-parse", "--show-toplevel"], text=True).stdout.strip() or "."
    a = run(["git", "-C", top, "archive", sha, "backend/crates"])
    if a.returncode: out(3, f"SCAN-LOOK NOT LOOKED: no backend/crates in {sha[:10]}")
    lib, deps = walkdir()
    with tempfile.TemporaryDirectory(prefix="scan-look-") as d:
        with tarfile.open(fileobj=io.BytesIO(a.stdout)) as f: f.extractall(d, [m for m in f if m.isdir() or m.isfile() and m.name.endswith(".rs")], filter="data")
        if not os.path.exists(f"{d}/{FILE}"): out(3, f"SCAN-LOOK NOT LOOKED: {os.path.basename(FILE)} is not in {sha[:10]}")
        b = run(["rustc", "--edition", "2021", "--test", "-C", "opt-level=1", f"{d}/{FILE}", "--extern", "walkdir=" + lib, "-L", deps, "-o", d + "/look"], text=True, cwd=CACHE,      # the library's compiler, not the clone's pinned one
                env=dict(os.environ, CARGO_MANIFEST_DIR=d + "/backend/crates/sample_project-api"))
        if b.returncode: out(3, "SCAN-LOOK NOT LOOKED: the test file does not compile alone any more: " + next((l for l in b.stderr.splitlines() if l.startswith("error")), "?")[:200])
        x = run([d + "/look"], text=True); s = x.stdout + x.stderr; took = f"{sha[:10]}, {time.time() - t:.0f} s"
        if x.returncode == 0 and "test result: ok." in s: out(0, f"SCAN-LOOK CLEAN {took}")
        if x.returncode != 101 or "test result: FAILED." not in s: out(3, f"SCAN-LOOK NOT LOOKED: the test ended with {x.returncode}, {took}")
        i = s.find("=== W7"); print((s[i:] if i >= 0 else s).split("\nnote: run with")[0].split("\ntest result:")[0].replace(d + "/", "")[:4000].rstrip()); out(1, f"SCAN-LOOK RED {took}")


if __name__ == "__main__": main(sys.argv)
