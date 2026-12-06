#!/usr/bin/env python3
"""gaterow-need.py <clone> <base> <head>: print the NOT-ARM gate scripts (one per line) whose trigger globs in
scripts/local-gates.tsv (read AT <head>) match a file the PR changes (git diff --name-only base...head).
These gates need real cargo, so the arm leaves them out (l6-docsgate-exec-par.py NOT_ARM); each one printed must run
green as its own row (rr/queue-X-gaterow.sh) and be recorded in the receipt as `GATEROW-GREEN <script> <tag>` before
automerge.sh merges the PR. Exit 2 = could not look (never an empty pass).
"""
import fnmatch, subprocess, sys

NOT_ARM = ("scripts/check-vector-wire-conformance.sh", "scripts/check-full-surface-classification.sh",
           "scripts/test-sampleci-memory-dropin.sh", "scripts/milvus-pymilvus-e2e.sh")


def main():
    if len(sys.argv) != 4:
        print(__doc__, file=sys.stderr); return 2
    g, base, head = sys.argv[1:]
    try:
        tsv = subprocess.run(["git", "-C", g, "show", f"{head}:scripts/local-gates.tsv"], capture_output=True,
                             text=True, check=True).stdout
        files = subprocess.run(["git", "-C", g, "diff", "--name-only", f"{base}...{head}"], capture_output=True,
                               text=True, check=True).stdout.split()
    except subprocess.CalledProcessError as e:
        print(f"GATEROW-NEED COULD-NOT-LOOK: {e.stderr.strip()[:200]}", file=sys.stderr); return 2
    found = set()
    for line in tsv.splitlines():
        f = line.split("\t")
        if len(f) < 3 or f[0] not in NOT_ARM:
            continue
        found.add(f[0])
        trig = f[2]
        globs = trig[5:].split(",") if trig.startswith("glob:") else []
        globs.append(f[0])  # a change to the gate script itself also needs the gate
        if any(fnmatch.fnmatch(p, gl.strip()) for p in files for gl in globs if gl.strip()):
            print(f[0])
    if len(found) != len(NOT_ARM):
        print(f"GATEROW-NEED COULD-NOT-LOOK: local-gates.tsv at {head[:8]} lacks {sorted(set(NOT_ARM) - found)}",
              file=sys.stderr); return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
