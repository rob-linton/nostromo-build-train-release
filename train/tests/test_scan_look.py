#!/usr/bin/env python3
"""scan_look.py, on a small repo of its own: the verdict comes from the test file IN THE COMMIT, and "not looked" is never a clean answer.
Needs rustc, cargo and walkdir in cargo's cache; without them it says so and ends 77 (not run), never green."""
import os, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__)); LOOK = os.path.join(HERE, "../bin/scan_look.py"); sys.path.insert(0, os.path.join(HERE, "../bin"))
import scan_look as L
AUDIT = '''use walkdir::WalkDir;
#[test]
fn looks() {
    let root = std::path::Path::new(env!("CARGO_MANIFEST_DIR")).parent().unwrap().to_path_buf();
    let mut bad = Vec::new();
    for e in WalkDir::new(&root).into_iter().filter_map(|e| e.ok()).filter(|e| e.path().extension().map_or(false, |x| x == "rs")) {
        if e.path().to_string_lossy().contains("/tests/") { continue; }
        for (i, l) in std::fs::read_to_string(e.path()).unwrap().lines().enumerate() { if l.contains("WORD") { bad.push(format!("{}:{}", e.path().display(), i + 1)); } }
    }
    if !bad.is_empty() { panic!("\\n=== W7 parked-library query audit failed ===\\nViolations:\\n{}\\n", bad.join("\\n")); }
}
'''
SRC = "backend/crates/sample_project-api/src/lib.rs"; bad = []


def ok(name, cond, seen=""):
    print(("ok   " if cond else "FAIL ") + name + ("" if cond else f"  saw: {seen!r}"))
    if not cond: bad.append(name)


def main():
    with tempfile.TemporaryDirectory() as d:
        env = dict(os.environ, GIT_CONFIG_GLOBAL="/dev/null", GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t", GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@t")
        git = lambda *a: subprocess.run(["git", "-C", d, *a], check=True, capture_output=True, text=True, env=env).stdout.strip()

        def commit(**f):
            for p, t in f.pop("files").items():
                os.makedirs(os.path.dirname(f"{d}/{p}"), exist_ok=True); open(f"{d}/{p}", "w").write(t)
            git("add", "-A"); git("commit", "-qm", "x", "--allow-empty"); return git("rev-parse", "HEAD")

        def look(*a, cwd=d):
            r = subprocess.run([sys.executable, LOOK, *a], cwd=cwd, capture_output=True, text=True, env=env); return r.returncode, r.stdout + r.stderr
        git("init", "-q"); none = commit(files={SRC: "// fine\n"}); clean = commit(files={L.FILE: AUDIT}); rc, s = look(clean)
        if rc == 3 and "walkdir could not be built" in s: print("NOT RUN: " + s.strip()); sys.exit(77)
        ok("a clean commit ends 0", rc == 0 and "SCAN-LOOK CLEAN" in s, (rc, s))
        red = commit(files={SRC: "// fine\n// WORD here\n"}); rc, s = look(red)
        ok("a fault ends 1 and names file and line, without the temporary folder", rc == 1 and SRC + ":2" in s and "/tmp" not in s and "SCAN-LOOK RED" in s, (rc, s))
        ok("no commit named: HEAD", look()[0] == 1); ok("from a folder below the top", look(red, cwd=d + "/backend/crates")[0] == 1)
        ok("an older commit is judged by its own source", look(clean)[0] == 0)
        other = commit(files={L.FILE: AUDIT.replace('"WORD"', '"OTHER"')}); ok("the rule is the commit's own file: changed there, the verdict changes", look(other)[0] == 0)
        open(f"{d}/{SRC}", "w").write("// OTHER, not committed\n"); ok("what is not committed is not looked at", look(other)[0] == 0)
        odd = commit(files={L.FILE: "use sample_project_db::x;\n" + AUDIT}); rc, s = look(odd)
        ok("a file that no longer stands alone: 3, not looked, never clean", rc == 3 and "NOT LOOKED" in s and "CLEAN" not in s, (rc, s))
        gone = commit(files={L.FILE: "#[test]\nfn dies() { std::process::exit(0) }\n"}); rc, s = look(gone); ok("a test that ends without a result: 3", rc == 3 and "NOT LOOKED" in s, (rc, s))
        ok("a commit without the file: 3", look(none)[0] == 3); ok("no such commit: 3", look("nosuch")[0] == 3)
    print("FAILED " + ", ".join(bad) if bad else "all passed"); sys.exit(1 if bad else 0)


if __name__ == "__main__": main()
