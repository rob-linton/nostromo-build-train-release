#!/usr/bin/env python3
"""fullrun.py: start and read full runs of the product repo on GitHub (docs/FULL-RUNS.md). Owner: the optimiser.

  fullrun.py tests <main|int> <sha> <suffix> --os <24.04|26.04> [--jobs shard4,iceberg-tests,...] [--swap] [--fresh-db] [--dry]
  fullrun.py rest  <main|int> <sha> <suffix> --os <24.04|26.04> [--groups crates-a,light,...] [--dry]
  fullrun.py only  <main|int> <sha> <suffix> --os <24.04|26.04> --step 'label|command' [--step ...] [--dry]
  fullrun.py log   <run> <job name regex> [--out DIR]
  fullrun.py watch <run> [<run> ...]
  fullrun.py security <run>        the CodeQL Rust verdict of a run, one line; exit 0 only for a verdict line that says PASS
  fullrun.py cost  [--month YYYY-MM]
  fullrun.py clean [--read NAME,NAME] [--delete]

A run starts when a throwaway branch full-run/<main|int>-<suffix> is pushed: one commit on <sha> that adds the workflow.
It is built with a private git index, so no worktree is touched and nothing is merged. <sha> must be the full 40
characters: FETCH_HEAD can be moved by another session between two commands (16 Dec 2026, it named the wrong commit).
--os has no default: GitHub moved its "ubuntu-latest" label from 24.04 to 26.04 in November 2026, so the runs of 16 Dec were on
26.04 without anyone choosing it. Each system runs the PostgreSQL its appliance ships: 16 on 24.04, 18 on 26.04.
--dry builds the commit and prints it, and pushes nothing. ci.yml stays disabled; these runs do not use it.
A push is refused once the month's runs have cost LIMIT_USD (the Captain raised it to $1,200 a month at list price on 16 Dec 2026), or when the cost
cannot be read; --over-limit pushes anyway. clean lists the throwaway branches that can go (every run on them ended, and
they are over 7 days old or named in --read) and deletes them only with --delete.
"""
import argparse
import calendar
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
WORKFLOWS = ("full-run-tests.yml", "full-run-rest.yml", "ci-scheduled.yml")  # the hand runs, then the daily schedule (#86988)
USD_PER_MIN, LIMIT_USD = 0.006, 1200   # the Captain, /blockers 16 Dec 2026 15:35 AEDT: "raise to 1200"
PG_OF = {"24.04": "16", "26.04": "18"}
TEST_JOBS = ("fmt", "analyze", "iceberg-tests", "sample_storage-api-tests", "sample_project-api-tests")
SWAP = """      - name: More swap
        run: sudo fallocate -l 8G /swap-fr && sudo chmod 600 /swap-fr && sudo mkswap -q /swap-fr >/dev/null && sudo swapon /swap-fr; free -m
"""
# Iceberg builds the most on the smallest disk: 1 GB was left on 26 and 27 Dec 2026, none on 28 Dec (job 000000000000, "No space left on device").
# It keeps the 8 GB of swap (with 4 GB, run 52164143704, its build used 6.5 of 7.2 GB in all), and the disk comes from tool sets of the runner that this
# job never calls (its python3 may be the one in /opt/hostedtoolcache, so that one stays). Proven in run 52174123903, 28 Dec: 1,920 tests passed, most swap
# used 6,414 of 11,263 MB, least free disk 5,957 MB; the observer's yes to these two figures, 28 Dec. The step says how much disk it gave.
# ROOM says swap and disk by name; its readings are kept in memory, so a full disk does not lose them.
SWAP_ICEBERG = """      - name: Take off tool sets this job never calls
        run: |
          a=$(df --output=avail -BM / | tail -1 | tr -dc 0-9)
          sudo rm -rf /opt/hostedtoolcache/{go,Ruby,PyPy,node,Java_*} /usr/lib/jvm /opt/microsoft /opt/google /usr/share/gradle* /usr/share/kotlinc /usr/local/julia* /usr/local/share/chromium /usr/local/share/chromedriver-linux64 /usr/local/share/edge_driver /usr/share/gecko_driver /usr/lib/firefox || true
          echo "ROOM iceberg: tool sets gave $(( $(df --output=avail -BM / | tail -1 | tr -dc 0-9) - a )) MB"
""" + SWAP + """      - name: Watch swap and disk
        run: |
          nohup bash -c 'while :; do echo "$(free -m | awk "/Swap/{print \\$3}") $(df --output=avail -BM / | tail -1 | tr -dc 0-9)" >> /dev/shm/room; sleep 5; done' >/dev/null 2>&1 &
"""
ROOM = """      - name: Swap and disk, the two figures
        if: always()
        run: |
          awk -v total="$(free -m | awk '/Swap/{print $2}')" -v now="$(df --output=avail -BM / | tail -1 | tr -dc 0-9)" '
            NR == 1 { least = $2 } $1 > most { most = $1 } $2 < least { least = $2 }
            END { printf "ROOM iceberg: most swap used %d of %d MB; free disk at the end %d MB; least free disk %d MB; %d readings\\n", most, total, now, least, NR }' /dev/shm/room || echo "ROOM iceberg: no readings"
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


def on_system(text, version):
    """Name the machine's Ubuntu, and the PostgreSQL that the appliance has on it. No workflow may keep the moving label."""
    text = text.replace("runs-on: ubuntu-latest", f"runs-on: ubuntu-{version}").replace("image: postgres:16-alpine", f"image: postgres:{PG_OF[version]}-alpine")
    if "ubuntu-latest" in re.sub(r"(?m)#.*$", "", text):
        sys.exit("fullrun.py: a job still names ubuntu-latest")
    return text


def tests_workflow(jobs=None, swap=False, fresh_db=False):
    """The test lanes; with `jobs`, only those (shardN names one sample_project-api shard)."""
    s = read("tests.yml")
    if swap:
        a = "      - uses: ./.github/actions/reclaim-runner-disk\n"
        i = s.index("\n  iceberg-tests:\n"); j = s.index("\n  sample_storage-api-tests:\n")
        reraise = "      - name: Re-raise the cargo test verdict\n"
        ice = once(once(s[i:j], a, a + SWAP_ICEBERG), reraise, ROOM + reraise)
        s = once(s[:i], a, a, 0) + ice + once(s[j:], a, a + SWAP, 2)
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


SECURITY_PARTS = ["security-rust-1", "security-rust-2", "security-rust-3"]
FULL_SURFACE_PARTS = ["full-surface-1", "full-surface-2", "full-surface-3"]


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
        if set(groups) & {"full-surface", *FULL_SURFACE_PARTS}:      # one check in three jobs: a hand run gets all of it
            groups = [g for g in groups if g not in ["full-surface", *FULL_SURFACE_PARTS]] + FULL_SURFACE_PARTS
        if "security" in groups:      # CodeQL Rust is three jobs and the one that joins them; a hand run gets all of it or none
            groups = [g for g in groups if g not in SECURITY_PARTS] + SECURITY_PARTS
        if set(groups) & set(SECURITY_PARTS + ["security-verdict"]) and not set(SECURITY_PARTS) <= set(groups):
            sys.exit("fullrun.py: the CodeQL parts go together; name the group security")
        if not set(SECURITY_PARTS) <= set(groups):
            wf = re.sub(r"\n  # JOIN-BEGIN.*?# JOIN-END", "", wf, flags=re.S)
        groups = [g for g in groups if g != "security-verdict"]
        m = re.search(r"        group: \[(.*)\]", wf)
        known = [x.split("\t")[0] for x in tsv.splitlines()] + ["crates-a", "crates-b"]  # api-cluster too: not daily, by name only
        if set(groups) - set(known):
            sys.exit(f"fullrun.py: unknown group {sorted(set(groups) - set(known))}; one of {known}")
        wf = wf.replace(m.group(0), "        group: [%s]" % ", ".join(groups))
    out = {".github/workflows/full-run-rest.yml": ("100644", wf), ".github/full-run/groups.tsv": ("100644", tsv),
           ".github/full-run/steps.txt": ("100644", steps_txt), ".github/full-run/crates.py": ("100644", read("crates.py")),
           ".github/full-run/fsl_part.py": ("100644", read("fsl_part.py"))}
    for f in ("setup.sh", "run.sh", "azr/install.sh", "azr/azure-gated-row.sh"):
        out[".github/full-run/" + f] = ("100755", read(f))
    for f in ("azr/token-standin.py", "azr/package-lock.json"):
        out[".github/full-run/" + f] = ("100644", read(f))
    return out


def epoch(t):
    return calendar.timegm(time.strptime(t, "%Y-%m-%dT%H:%M:%SZ"))


def billed_minutes(jobs, now):
    """GitHub rounds each job up to a whole minute. A job that is still running counts to now; one that never got a machine
    (skipped, or cancelled while queued) counts nothing."""
    total = 0
    for runner, concl, start, end in jobs:
        if concl == "skipped" or runner in ("", "0", "null") or start in ("", "null"):
            continue
        secs = (now if end in ("", "null") else epoch(end)) - epoch(start)
        total += max(1, int(-(-secs // 60)))
    return total


def month_runs(month):
    """[(run, branch, created, minutes)] of the month's full runs, every attempt counted. Raises when GitHub does not answer."""
    y, m = map(int, month.split("-"))
    span = f"{month}-01..{month}-{calendar.monthrange(y, m)[1]}"
    out, now = [], time.time()
    for wf in WORKFLOWS:
        p = subprocess.run(["gh", "api", "--paginate", f"repos/{GH}/actions/workflows/{wf}/runs?per_page=100&created={span}",
                            "-q", r'.workflow_runs[]|"\(.id)\t\(.head_branch)\t\(.created_at)"'], capture_output=True, text=True)
        if p.returncode and "404" in p.stderr and wf == "ci-scheduled.yml":
            continue  # not on main yet
        if p.returncode:
            raise RuntimeError(f"{wf}: {p.stderr.strip()[:200]}")
        for line in p.stdout.splitlines():
            run, branch, created = line.split("\t")
            j = subprocess.run(["gh", "api", "--paginate", f"repos/{GH}/actions/runs/{run}/jobs?per_page=100&filter=all", "-q",
                                r'.jobs[]|"\(.runner_id)\t\(.conclusion)\t\(.started_at)\t\(.completed_at)"'], capture_output=True, text=True)
            if j.returncode:
                raise RuntimeError(f"run {run}: {j.stderr.strip()[:200]}")
            out.append((run, branch, created, billed_minutes([x.split("\t") for x in j.stdout.splitlines()], now)))
    return sorted(out, key=lambda x: x[2])


def cost(month, detail=True):
    runs = month_runs(month)
    minutes = round(sum(x[3] for x in runs))
    if detail:
        for run, branch, created, n in runs:
            print(f"{created} {run} {branch} {n} min ${n * USD_PER_MIN:.2f}")
    print(f"FULL-RUN-COST {month} runs={len(runs)} minutes={minutes} usd={minutes * USD_PER_MIN:.2f} limit={LIMIT_USD} "
          "(list price, before included minutes; a running job counts so far)")
    return minutes * USD_PER_MIN


def check_limit(over, spent=None):
    """Stop before a push when the month has reached the limit, or when nobody can say what it cost."""
    if over:
        return
    try:
        usd = cost(time.strftime("%Y-%m", time.gmtime()), detail=False) if spent is None else spent
    except (RuntimeError, ValueError) as e:
        sys.exit(f"fullrun.py: the month's cost could not be read, so nothing is pushed ({e}); --over-limit pushes anyway")
    if usd >= LIMIT_USD:
        sys.exit(f"fullrun.py: this month's full runs have cost ${usd:.0f}, the limit is ${LIMIT_USD}: nothing pushed (--over-limit pushes anyway)")


def can_go(name, age_days, all_ended, read_names):
    return name.startswith("full-run/") and all_ended and (age_days > 7 or name in read_names)


def clean(read_names, delete):
    for line in gh("api", "--paginate", f"repos/{GH}/git/matching-refs/heads/full-run/", "-q", '.[]|"\\(.ref)\t\\(.object.sha)"').splitlines():
        ref, sha = line.split("\t")
        name = ref[len("refs/heads/"):]
        when = gh("api", f"repos/{GH}/git/commits/{sha}", "-q", ".committer.date")
        runs = gh("run", "list", "-R", GH, "--branch", name, "-L", "50", "--json", "status", "-q", ".[].status").split()
        if not when or not runs:
            print(f"KEEP {name}: its date or its runs could not be read")
            continue
        age = (time.time() - epoch(when)) / 86400
        if not can_go(name, age, set(runs) == {"completed"}, read_names):
            print(f"KEEP {name}: {age:.1f} days old, {'all runs ended' if set(runs) == {'completed'} else 'a run is going'}")
        elif delete:
            p = subprocess.run(["git", "-C", REPO, "push", "-q", f"--force-with-lease={ref}:{sha}", "origin", f":{ref}"], capture_output=True, text=True)
            print(f"{'DELETED' if p.returncode == 0 else 'NOT DELETED'} {name} {sha} {p.stderr.strip()[:160]}")
        else:
            print(f"WOULD DELETE {name} {sha}")


def push(branch, sha, suffix, files, what, dry, over=False):
    if not re.fullmatch(r"[0-9a-f]{40}", sha):
        sys.exit("fullrun.py: give the full 40-character commit")
    if not re.fullmatch(r"[a-z0-9-]+", suffix):
        sys.exit("fullrun.py: the suffix is lower-case letters, digits and -")
    if not dry:
        check_limit(over)
    files[".github/full-run/symbols.sh"] = ("100755", read("symbols.sh"))
    with tempfile.TemporaryDirectory() as tmp:
        env = dict(os.environ, GIT_INDEX_FILE=os.path.join(tmp, "index"))

        def git(*a, data=None):
            return subprocess.run(["git", "-C", REPO, *a], input=data, capture_output=True, text=True, check=True, env=env).stdout.strip()
        git("read-tree", sha)
        for path, (mode, text) in sorted(files.items()):
            blob = git("hash-object", "-w", "--stdin", data=text)
            git("update-index", "--add", "--cacheinfo", f"{mode},{blob},{path}")
        # No AI-attribution line: the product repo's rule (its CLAUDE.md), on a branch that is never merged too (L6, 18 Dec 2026)
        msg = f"full run on GitHub, {branch} at {sha[:10]}: {what} (the Captain, 16 Dec 2026). Not for merge."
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


def daily_pairs(branch):
    """{(date, "" or "n"): {"": (commit, ref), "r": (commit, ref)}} of the COMPLETE daily pairs of `branch` on GitHub. "n" is a second pair of one
    date, started by hand (28 Dec 2026: daily-20261227n and -nr)."""
    out = subprocess.run(["git", "-C", REPO, "ls-remote", "origin", f"refs/heads/full-run/{branch}-daily-*"],
                         capture_output=True, text=True, timeout=120, check=True).stdout
    refs = {}
    for line in out.splitlines():
        c, ref = line.split("\t")
        m = re.fullmatch(rf"refs/heads/full-run/{branch}-daily-(\d{{8}})(n?)(r?)", ref)
        if m:
            refs.setdefault((m.group(1), m.group(2)), {})[m.group(3)] = (c, ref)
    return {k: v for k, v in refs.items() if set(v) == {"", "r"}}


def fetched(c, ref, fmt):
    subprocess.run(["git", "-C", REPO, "fetch", "-q", "origin", ref], capture_output=True, timeout=120, check=True)
    return subprocess.run(["git", "-C", REPO, "show", "-s", f"--format={fmt}", c], capture_output=True, text=True, check=True).stdout.strip()


def last_daily(branch):
    """The commit the newest daily pair of `branch` ran on, or None. The Captain, /blockers 18 Dec 2026 10:2x AEDT: "Skip when
    unmoved": daily.sh runs nothing when the branch tip is the commit its last daily full run already tested. A pair counts only
    when both runs (full-run/<b>-daily-<D> and -<D>r) were pushed on the same commit; anything unreadable = None (run)."""
    try:
        pairs = daily_pairs(branch)
        base = {fetched(c, ref, "%P") for c, ref in pairs[max(pairs)].values()} if pairs else set()
        return base.pop() if len(base) == 1 else None
    except Exception:
        return None


def recent_pair(branch, hours=12.0, now=None):
    """"<name>, started <h> h ago" when a complete daily pair of `branch` STARTED less than `hours` ago, or None. The run's own commit is made when it
    is pushed, so its time is the start. The date in the name says nothing about the age: on 28 Dec 2026 the 05:17 AEDT run was skipped because one
    started by hand 18 hours before had the same UTC date. Anything unreadable = None (run)."""
    try:
        pairs = daily_pairs(branch); now = now or time.time()
        for k in sorted(pairs, reverse=True)[:3]:
            age = (now - min(int(fetched(c, ref, "%ct")) for c, ref in pairs[k].values())) / 3600
            if age < hours:
                return f"full-run/{branch}-daily-{k[0]}{k[1]}, started {age:.1f} h ago"
    except Exception:
        pass
    return None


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


def codeql_verdict(jobs, text_of):
    """(green, one line) for a rest run. The verdict is the ONE line "BUILDCHECK-VERDICT step=codeql verdict=..." printed by the job that joins
    the parts (before 25 Dec 2026: by the job security). No such line is a red by name; a part's own "step=codeqlpart ... NOT GRADED" never counts."""
    by = {j[1]: j for j in jobs}
    split = any(n.startswith("rest security-") for n in by)
    name = "rest security-verdict" if split else "rest security"
    if name not in by:
        return False, f"CODEQL RED: no verdict, the job {name} is not in the run"
    jid, _n, status, concl = by[name][:4]
    text = re.sub(r"(?m)^[0-9T:.-]+Z ", "", re.sub(r"\x1b\[[0-9;]*[mK]", "", text_of(jid) or ""))
    said = set(re.findall(r"(?m)^BUILDCHECK-VERDICT step=codeql verdict=.*$", text))
    if status != "completed" or len(said) != 1:
        return False, f"CODEQL RED: no verdict, the job {name} ({concl if status == 'completed' else status}) printed {len(said)} lines BUILDCHECK-VERDICT step=codeql"
    line = said.pop()
    ok = line.startswith("BUILDCHECK-VERDICT step=codeql verdict=PASS ") and concl == "success"
    return ok, f"CODEQL {'GREEN' if ok else 'RED'}: {line}" + ("" if ok or "verdict=FAIL" in line else f" but the job ended {concl}")


def security(run):
    return codeql_verdict(jobs_of(run), lambda jid: gh("api", "--allow-escape-sequences", f"repos/{GH}/actions/jobs/{jid}/logs"))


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
                    if any(j[1].startswith("rest security") for j in jobs_of(run)):
                        print(security(run)[1], flush=True)
        if ended == len(runs):
            return
        time.sleep(90)


def main(argv):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    for c in ("tests", "rest", "only"):
        q = sub.add_parser(c)
        q.add_argument("branch", choices=("main", "int")); q.add_argument("sha"); q.add_argument("suffix")
        q.add_argument("--os", choices=sorted(PG_OF), required=True)
        q.add_argument("--dry", action="store_true"); q.add_argument("--over-limit", action="store_true")
        if c == "tests":
            q.add_argument("--jobs"); q.add_argument("--swap", action="store_true"); q.add_argument("--fresh-db", action="store_true")
        elif c == "rest":
            q.add_argument("--groups")
        else:
            q.add_argument("--step", action="append", required=True)
    q = sub.add_parser("log"); q.add_argument("run"); q.add_argument("regex"); q.add_argument("--out", default="/tmp/fullrun-logs")
    q = sub.add_parser("watch"); q.add_argument("runs", nargs="+")
    q = sub.add_parser("security"); q.add_argument("run")
    q = sub.add_parser("last-daily"); q.add_argument("branch", choices=("main", "int"))
    q = sub.add_parser("recent-pair"); q.add_argument("branch", choices=("main", "int")); q.add_argument("--hours", type=float, default=12.0)
    q = sub.add_parser("cost"); q.add_argument("--month", default=time.strftime("%Y-%m", time.gmtime()))
    q = sub.add_parser("clean"); q.add_argument("--read", default=""); q.add_argument("--delete", action="store_true")
    a = p.parse_args(argv)
    if a.cmd == "cost":
        cost(a.month)
        return
    if a.cmd == "clean":
        return clean(set(a.read.split(",")) - {""}, a.delete)
    if a.cmd == "log":
        return log(a.run, a.regex, a.out)
    if a.cmd == "watch":
        return watch(a.runs)
    if a.cmd == "security":
        ok, line = security(a.run)
        print(line)
        sys.exit(0 if ok else 1)
    if a.cmd == "last-daily":
        print(last_daily(a.branch) or "")
        return
    if a.cmd == "recent-pair":
        print(recent_pair(a.branch, a.hours) or "")
        return
    if a.cmd == "tests":
        files = {".github/workflows/full-run-tests.yml": ("100644", tests_workflow(a.jobs.split(",") if a.jobs else None, a.swap, a.fresh_db))}
        if a.fresh_db:
            files["scripts/api-fold-ci-run.sh"] = ("100755", read("api-fold-ci-run.sh"))
        what = "the test lanes" + (f", {a.jobs}" if a.jobs else "")
    else:
        files = rest_files(a.branch, a.groups.split(",") if a.cmd == "rest" and a.groups else None, a.step if a.cmd == "only" else None)
        what = "the other checks" if a.cmd == "rest" else "named steps only"
    files = {k: (m, on_system(t, a.os) if k.startswith(".github/workflows/") else t) for k, (m, t) in files.items()}
    what += f", Ubuntu {a.os}"
    push(a.branch, a.sha, a.suffix, files, what, a.dry, a.over_limit)


if __name__ == "__main__":
    main(sys.argv[1:])
