#!/usr/bin/env python3
"""test-true-floors.py <tests.yml> <a clone of the product> <commit>: Iceberg and sample_storage must give one result per test file, plus the
library and the program. Runs the two jobs' own shell with cargo replaced by a stand-in, then the product's own assert-tests-ran.py."""
import os, re, subprocess, sys, tempfile
import yaml
Y, REPO, SHA = sys.argv[1:4]; jobs = yaml.safe_load(open(Y))["jobs"]; bad = 0
def ck(n, x):
    global bad
    print("ok  " if x else "FAIL", n); bad += not x
git = lambda *a: subprocess.run(["git", "-C", REPO, *a], capture_output=True, text=True, check=True).stdout
gate = git("show", SHA + ":scripts/assert-tests-ran.py")
for job, crate, log, passed in (("iceberg-tests", "sample_project-iceberg", "/tmp/iceberg-tests.log", 731), ("sample_storage-api-tests", "sample_storage-api", "/tmp/sample_storage-api-tests.log", 1398)):
    files = [f for f in git("ls-tree", "--name-only", SHA, "backend/crates/%s/tests/" % crate).split() if f.endswith(".rs")]
    st = jobs[job]["steps"]; run = next(s for s in st if s.get("id") == "tests")["run"]; floor = next(s for s in st if "assert-tests-ran" in str(s.get("run")))["run"]
    for lose in (0, 1):
        with tempfile.TemporaryDirectory() as t:
            os.makedirs(t + "/backend/crates/%s/tests" % crate); os.makedirs(t + "/backend/target/debug/deps"); os.makedirs(t + "/scripts")
            for f in files: open(t + "/" + f, "w").close()
            open(t + "/scripts/assert-tests-ran.py", "w").write(gate)
            # the stand-in prints one result line for each program it is asked for; it "loses" one test file when told to, and still ends 0
            open(t + "/scripts/test-lane.sh", "w").write('''#!/bin/bash
r() { echo "test result: ok. 50 passed; 0 failed; 0 ignored; 0 measured; 0 filtered out; finished in 0.01s"; }
a=" $* "; n=0; case "$a" in *" --tests "*) n=$(( $(ls crates/sample_project-iceberg/tests/*.rs | wc -l) + 2 ));; *) n=$(grep -o -- " --test " <<< "$a" | wc -l); case "$a" in *" --lib --bins "*) n=$((n+2));; esac;; esac
if [ "$LOSE" = 1 ] && [ ! -e "$T/lost" ]; then n=$((n-1)); : > "$T/lost"; fi
for ((i=0;i<n;i++)); do r; done; exit 0
'''); os.chmod(t + "/scripts/test-lane.sh", 0o755)
            env = dict(os.environ, GITHUB_OUTPUT=t + "/out", LOSE=str(lose), T=t); open(t + "/out", "w").close()
            sh = run.replace("/tmp/", t + "/")
            p = subprocess.run(["bash", "-e", "-c", sh], cwd=t + "/backend", env=env, capture_output=True, text=True)
            out = dict(l.split("=", 1) for l in open(t + "/out").read().split("\n") if "=" in l)
            f = re.sub(r"\$\{\{ steps\.tests\.outputs\.(\w+) \}\}", lambda m: out.get(m[1], ""), floor).replace("/tmp/", t + "/")
            q = subprocess.run(["bash", "-c", f], cwd=t, capture_output=True, text=True)
            if lose: ck("%s: one test file of %d lost on a green run: the count is red" % (crate, len(files)), p.returncode == 0 and q.returncode == 1)
            else: ck("%s: all %d files, the library and the program: green" % (crate, len(files)), p.returncode == 0 and q.returncode == 0)
print("failed", bad); sys.exit(bool(bad))
