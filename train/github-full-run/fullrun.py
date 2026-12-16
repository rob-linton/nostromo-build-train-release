#!/usr/bin/env python3
"""fullrun.py: start and read full runs of the product repo on GitHub (docs/FULL-RUNS.md). Owner: the optimiser.

  fullrun.py tests <main|int> <sha> <suffix> [--jobs shard4,iceberg-tests,...] [--swap] [--fresh-db] [--dry]
  fullrun.py rest  <main|int> <sha> <suffix> [--groups crates-a,light,...] [--dry]
  fullrun.py only  <main|int> <sha> <suffix> --step 'label|command' [--step ...] [--dry]
  fullrun.py log   <run> <job name regex> [--out DIR]
  fullrun.py watch <run> [<run> ...]

A run starts when a throwaway branch full-run/<main|int>-<suffix> is pushed: one commit on <sha> that adds the workflow.
It is built with a private git index, so no worktree is touched and nothing is merged. <sha> must be the full 40
characters: FETCH_HEAD can be moved by another session between two commands (16 Dec 2026, it named the wrong commit).
--dry builds the commit and prints it, and pushes nothing. ci.yml stays disabled; these runs do not use it.
"""
import argparse
import os
import re
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
RUNNER = os.path.join(HERE, "runner")
REPO = os.environ.get("FULLRUN_PRODUCT_REPO", "/home/reviewer/src/sample_project6")
GH = "ExampleOrg/sample_project"
TEST_JOBS = ("fmt", "analyze", "iceberg-tests", "sample_storage-api-tests", "sample_project-api-tests")
SWAP = """      - name: More swap
        run: sudo fallocate -l 8G /swap-fr && sudo chmod 600 /swap-fr && sudo mkswap -q /swap-fr >/dev/null && sudo swapon /swap-fr; free -m
"""


MEM = """          ( while :; do echo "MEM $(date -u +%T) $(free -m | awk '/Mem/{printf "avail=%s ",$7} /Swap/{printf "swapused=%s/%s",$3,$2}') disk=$(df --output=avail -BG / | tail -1 | tr -dc 0-9)G top=$(ps -eo rss,comm --sort=-rss | sed -n 2p | tr -s ' ')"; sleep 60; done ) & MEMPID=$!; trap 'kill $MEMPID 2>/dev/null' EXIT
"""


def read(name):
    with open(os.path.join(RUNNER, name)) as f:
        return f.read()


def once(text, old, new, count=1):
    if text.count(old) != count:
        sys.exit(f"fullrun.py: expected {count} of {old.strip()[:70]!r}, found {text.count(old)}")
    return text.replace(old, new)


def tests_workflow(jobs=None, swap=False, fresh_db=False):
    """The test lanes; with `jobs`, only those (shardN names one sample_project-api shard)."""
    s = read("tests.yml")
    if swap:
        a = "      - uses: ./.github/actions/reclaim-runner-disk\n"
        s = once(s, a, a + SWAP, 3)
        # memory and disk into the live log, so a lost machine still leaves its last readings
        s = once(s, "          set +e\n", "          set +e\n" + MEM, 3)
    if fresh_db:
        a = "          PROGRAMS: ${{ steps.select.outputs.programs }}\n"
        s = once(s, a, a + "          FOLD_FRESH_DB: '1'\n")
    if jobs:
        shards = [j[5:] for j in jobs if re.fullmatch(r"shard\d", j)]
        keep = {j for j in jobs if not j.startswith("shard")}
        if keep - set(TEST_JOBS):
            sys.exit(f"fullrun.py: unknown job {sorted(keep - set(TEST_JOBS))}; one of {TEST_JOBS} or shard0..shard9")
        if shards:
            keep.add("sample_project-api-tests")
            s = once(s, "shard: [0, 1, 2, 3, 4, 5, 6, 7, 8, 9]", "shard: [%s]" % ", ".join(shards))
        for j in TEST_JOBS:
            if j not in keep:
                s, n = re.subn(r"(\n  %s:\n(?:    name: .*\n)    needs: decide\n    if: ).*" % re.escape(j), r"\1false", s, count=1)
                if n != 1:
                    sys.exit(f"fullrun.py: could not switch job {j} off")
    return s


def rest_files(branch, groups=None, steps=None):
    """{served path: (mode, text)} of the rest workflow; `steps` adds one group 'only' with those lines."""
    wf, tsv, steps_txt = read("rest.yml"), read("groups.tsv"), read(f"steps.{branch}.txt")
    if steps:
        labels = [x.split("|", 1)[0] for x in steps]
        if any("|" not in x or not re.fullmatch(r"[A-Za-z0-9_.-]+", x.split("|", 1)[0]) for x in steps):
            sys.exit("fullrun.py: --step is 'label|command', the label of letters, digits and _ . -")
        tsv += "only\t^(%s)$\n" % "|".join(re.escape(x) for x in labels)
        steps_txt = "".join(f"T:{x}\n" for x in steps)
        groups = ["only"]
    if groups:
        m = re.search(r"        group: \[(.*)\]", wf)
        known = [x.split("\t")[0] for x in tsv.splitlines()] + ["crates-a", "crates-b"]  # api-cluster too: not daily, by name only
        if set(groups) - set(known):
            sys.exit(f"fullrun.py: unknown group {sorted(set(groups) - set(known))}; one of {known}")
        wf = wf.replace(m.group(0), "        group: [%s]" % ", ".join(groups))
    out = {".github/workflows/full-run-rest.yml": ("100644", wf), ".github/full-run/groups.tsv": ("100644", tsv),
           ".github/full-run/steps.txt": ("100644", steps_txt), ".github/full-run/crates.py": ("100644", read("crates.py"))}
    for f in ("setup.sh", "run.sh", "azr/install.sh", "azr/azure-gated-row.sh"):
        out[".github/full-run/" + f] = ("100755", read(f))
    for f in ("azr/token-standin.py", "azr/package-lock.json"):
        out[".github/full-run/" + f] = ("100644", read(f))
    return out


def push(branch, sha, suffix, files, what, dry):
    if not re.fullmatch(r"[0-9a-f]{40}", sha):
        sys.exit("fullrun.py: give the full 40-character commit")
    if not re.fullmatch(r"[a-z0-9-]+", suffix):
        sys.exit("fullrun.py: the suffix is lower-case letters, digits and -")
    files[".github/full-run/symbols.sh"] = ("100755", read("symbols.sh"))
    with tempfile.TemporaryDirectory() as tmp:
        env = dict(os.environ, GIT_INDEX_FILE=os.path.join(tmp, "index"))

        def git(*a, data=None):
            return subprocess.run(["git", "-C", REPO, *a], input=data, capture_output=True, text=True, check=True, env=env).stdout.strip()
        git("read-tree", sha)
        for path, (mode, text) in sorted(files.items()):
            blob = git("hash-object", "-w", "--stdin", data=text)
            git("update-index", "--add", "--cacheinfo", f"{mode},{blob},{path}")
        msg = (f"full run on GitHub, {branch} at {sha[:10]}: {what} (the Captain, 16 Dec 2026). Not for merge.\n\n"
               "Co-Authored-By: Claude Opus 5.5 <contact-3bbd9e@example.invalid>")
        commit = git("commit-tree", git("write-tree"), "-p", sha, "-m", msg)
        name = f"full-run/{branch}-{suffix}"
        if dry:
            print(f"DRY {name} {commit} on {sha}: nothing pushed")
            return commit
        git("push", "-q", "-f", "origin", f"{commit}:refs/heads/{name}")
    for _ in range(12):
        time.sleep(5)
        r = gh("run", "list", "-R", GH, "--branch", name, "-L", "3", "--json", "databaseId,headSha",
               "-q", f'.[]|select(.headSha=="{commit}")|.databaseId')
        if r:
            print(f"PUSHED {name} on {sha}: run {r.split()[0]}")
            return commit
    print(f"PUSHED {name} on {sha}: no run seen after 60 s; look with gh run list")
    return commit


def gh(*a):
    p = subprocess.run(["gh", *a], capture_output=True, text=True)
    return p.stdout.strip() if p.returncode == 0 else ""


def jobs_of(run):
    q = r'.jobs[]|"\(.id)\t\(.name)\t\(.status)\t\(.conclusion)\t\(.started_at)\t\(.completed_at)"'
    return [x.split("\t") for x in gh("api", f"repos/{GH}/actions/runs/{run}/jobs?per_page=100", "-q", q).splitlines()]


def machine_lost(text, notes):
    """Why GitHub's machine, not a test, ended the job; "" when it did not. Only the runner's own sentences count: apt
    prints "disk space" in every log, and the non-vacuity step's text talks of a full disk."""
    for said in ("The runner has received a shutdown signal", "The hosted runner lost communication with the server",
                 "You are running out of disk space"):
        if said in text or said in notes:
            return said
    return "" if text else "no log"


def log(run, regex, out):
    os.makedirs(out, exist_ok=True)
    for jid, name, _st, concl, *_ in jobs_of(run):
        if not re.search(regex, name):
            continue
        text = gh("api", "--allow-escape-sequences", f"repos/{GH}/actions/jobs/{jid}/logs")
        notes = gh("api", f"repos/{GH}/check-runs/{jid}/annotations", "-q", '.[]|select(.annotation_level!="notice")|.message')
        lost = machine_lost(text, notes)
        path = os.path.join(out, f"{run}-{re.sub(r'[^A-Za-z0-9]+', '_', name).strip('_')}.log")
        with open(path, "w") as f:
            f.write(re.sub(r"(?m)^[0-9T:.-]+Z ", "", re.sub(r"\x1b\[[0-9;]*[mK]", "", text)) + "\n--- GitHub's own notes\n" + notes + "\n")
        print(f"{name}: {concl}{' | MACHINE: ' + lost if lost else ''} | {path}")


def watch(runs):
    seen = set()
    while True:
        ended = 0
        for run in runs:
            branch, status, concl = (gh("run", "view", run, "-R", GH, "--json", "headBranch,status,conclusion",
                                        "-q", r'"\(.headBranch)\t\(.status)\t\(.conclusion)"') + "\t\t").split("\t")[:3]
            for jid, name, st, c, *_ in jobs_of(run):
                if st == "completed" and jid not in seen:
                    seen.add(jid)
                    if c != "skipped" and not name.startswith("Decide"):
                        print(f"{time.strftime('%H:%MZ', time.gmtime())} {branch}: {name}: {c}", flush=True)
            if status == "completed":
                ended += 1
                if run not in seen:
                    seen.add(run)
                    print(f"{time.strftime('%H:%MZ', time.gmtime())} RUN ENDED {branch} {concl} {run}", flush=True)
        if ended == len(runs):
            return
        time.sleep(90)


def main(argv):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    for c in ("tests", "rest", "only"):
        q = sub.add_parser(c)
        q.add_argument("branch", choices=("main", "int")); q.add_argument("sha"); q.add_argument("suffix")
        q.add_argument("--dry", action="store_true")
        if c == "tests":
            q.add_argument("--jobs"); q.add_argument("--swap", action="store_true"); q.add_argument("--fresh-db", action="store_true")
        elif c == "rest":
            q.add_argument("--groups")
        else:
            q.add_argument("--step", action="append", required=True)
    q = sub.add_parser("log"); q.add_argument("run"); q.add_argument("regex"); q.add_argument("--out", default="/tmp/fullrun-logs")
    q = sub.add_parser("watch"); q.add_argument("runs", nargs="+")
    a = p.parse_args(argv)
    if a.cmd == "log":
        return log(a.run, a.regex, a.out)
    if a.cmd == "watch":
        return watch(a.runs)
    if a.cmd == "tests":
        files = {".github/workflows/full-run-tests.yml": ("100644", tests_workflow(a.jobs.split(",") if a.jobs else None, a.swap, a.fresh_db))}
        if a.fresh_db:
            files["scripts/api-fold-ci-run.sh"] = ("100755", read("api-fold-ci-run.sh"))
        what = "the test lanes" + (f", {a.jobs}" if a.jobs else "")
    else:
        files = rest_files(a.branch, a.groups.split(",") if a.cmd == "rest" and a.groups else None, a.step if a.cmd == "only" else None)
        what = "the other checks" if a.cmd == "rest" else "named steps only"
    push(a.branch, a.sha, a.suffix, files, what, a.dry)


if __name__ == "__main__":
    main(sys.argv[1:])
