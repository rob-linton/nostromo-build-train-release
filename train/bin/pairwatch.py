#!/usr/bin/env python3
"""pairwatch.py: the post-merge pair-break watcher (the Captain, /blockers in the observer's terminal, 18 Dec 2026 12:45 AEDT:
"Yes, on our build machine (Recommended)"; $0 extra, about 1 % of the build machine; it holds nothing back and blocks no merge).

In plain English: two PRs that are each green alone can break main together (17-18 Dec 2026: #87443 + #87438, #87438 + #87447,
the share-save file). After each merge to main, this looks for earlier merges since the PR's base that changed one of the same
Rust files ("a pair"). If there is one, it runs, on main's tip, the test files that either side of each pair added or changed:
one ordinary row on the build machine through L6's row launcher (/tmp/lane_six/queue-X-l1-rows-run.sh, the same call auto-one makes,
at normal priority). A red is reported to the XO as a main red, the pair named as a SUSPECT. It records and reports only: it
never gates, holds, delays or re-queues a merge, a PR or a row.

    pairwatch.py tick [--dry]          one pass (the timer, every 5 min): report an ended row, read new merges, launch one row
    pairwatch.py plan <from> <to>      print what it would run for the merges in <from>..<to> (read-only; replays)

One row at a time; merges that land while it runs wait and go together in the next one, at the newest tip. At most
PAIRWATCH_DAY_CAP rows a UTC day (default 48, 1.4 to 1.7 % of 64 slots); past it, merges wait for the next day. A launch that got
no slot puts its merges back and is not counted; nothing is launched while rr/SLOTPICK-AVOID names worker_b. A row holds at
most PAIRWATCH_MAX_FILES test files (default 40, the 7-day p90 was 33); more are named in the log as not run.
Off: the file ~/train-v3/PAIRWATCH-OFF (nothing read, nothing launched). State and logs: ~/train-v3/pairwatch/.
results.log gets one line per ended row: "<UTC> RESULT <tag> <tip10> GREEN|RED|NOT-RUN ..." (the optimiser session relays them).
A sample_project-api red is run once more the way the train's rows run it. It stays RED whatever that gives; when the second run is
green (rc 102) the line says "red as the server runs it" (24 Dec 2026, the XO's word that a red stays red). Since 28 Dec 2026 the
second run takes only the tests that failed (SECOND_MAX below); when their names cannot all be read it runs every file, as before.
    PW_DRY=<file> bash -c "<the step's command>"     tries a step on a kept first run: neither run starts, it says what the second would take
"""
import json, os, re, shlex, sqlite3, subprocess, sys, tempfile, time, tomllib

HOME = os.path.expanduser("~")
REPO = os.environ.get("PAIRWATCH_REPO", "/home/reviewer/src/sample_project6")          # a lane's clone: fetch and read only
STATE = os.environ.get("PAIRWATCH_STATE", HOME + "/train-v3/pairwatch")
OFF = os.environ.get("PAIRWATCH_OFF", HOME + "/train-v3/PAIRWATCH-OFF")
DB = os.environ.get("PAIRWATCH_DB", HOME + "/train-v3/state.db")
ROWS = os.environ.get("PAIRWATCH_ROWS", "/tmp/lane_six/queue-X-l1-rows-run.sh")
DUPCHK = os.environ.get("PAIRWATCH_DUPCHK", "/tmp/lane_six/live-dup-check.sh")   # L6: run before each launch (XO standing order, 9 Dec)
GH = "ExampleOrg/sample_project"
DAY_CAP = int(os.environ.get("PAIRWATCH_DAY_CAP", "48"))   # 16 until 24 Dec 2026, then 32: reached every day from 20 to 24 Dec, blind for the rest of each
# 48 is the Captain's yes of 25 Dec 2026, 17:11 AEDT (1.4 to 1.7 % of the build machine), and is for the 64-slot machine only (the observer,
# 24 Dec 2026 20:29 AEDT: the same rows are over twice the share of 28 slots). When the machine goes back down, this goes back to 16, or the figure goes to him.
AVOID = os.environ.get("PAIRWATCH_AVOID", "/var/tmp/example-lane/rr/SLOTPICK-AVOID")   # worker_b named here = the picker gives no slot
MAX_FILES = int(os.environ.get("PAIRWATCH_MAX_FILES", "40"))
NO_ROW_S = 3 * 3600          # a launch with no row in the store after 3 h is reported NO-ROW and forgotten
# The CI feature sets of the two big crates (train/github-full-run/runner/tests.yml); every other crate runs its defaults plus
# the features its test file asks for (#![cfg(feature = ...)] at the top, or [[test]] required-features).
BASE_FEATS = {
    "sample_project-api": "s3,azure,iceberg,s3-api,datalake-engine,block_compression_zstd,test-license-injection,dev-mock-storage,"
                      "monoio-storage,provenance-topology,test-hooks,e2e-test-aids,test-harness",
    "sample_storage-api": "s3,azure,monoio-storage,block_compression_zstd,parquet-select,test-hooks",
}
ONE_PROCESS_RC = 102          # red in one process on one database, green with a process and a fresh database a test
SECOND_MAX = 20               # the second run takes only the failed tests up to this many (most seen in 14 second runs, 23 to 28 Dec 2026: 4)
# The names of the failed tests in the first run's output (the last list of each "failures:" pair), one blank before each. Prints nothing,
# and the second run then runs every file, unless all of it adds up: every file began and has its result line, as many names as failures
# counted, at least one and at most SECOND_MAX. A compile break, a program that died, a name of another shape: nothing. No "|" in it.
FAILED_AWK = (r"""/^=== fold stem / {b++} /^failures:$/ {p=1; split("",t); next} """
              r"""/^test result: / {r++; if (match($0, /; [0-9]+ failed;/)) c += substr($0, RSTART+2, RLENGTH-10); for (k in t) if (!(k in s)) {s[k]; n++; o = o " " k}; p=0; split("",t); next} """
              r"""p && /^    [A-Za-z0-9_:]+$/ {t[$1]} END {if (b==F && r==F && n==c && n>0 && n<=M) print o}""")
# "<ran> <passed>" of a nextest run, from its last Summary line; "0 0" when there is none.
RAN_AWK = r"""/^ *Summary \[/ {for (i=2; i<NF; i++) if ($i=="run:") {a=$(i-2); g=0; if ($(i+2) ~ /^passed/) g=$(i+1)}} END {print a+0, g+0}"""
NOT_RUN_RC = 103              # a step ended green, but a test file in it holds no test as built, or a repeat step's named test is not in its output
FOLD_ZERO_RC = 4              # the product's fold runner: no test failed, and a named file ran 0 tests (its "FOLD-ZERO <file>" line)
# Cargo tells the two apart (the observer, 25 Dec 2026): 0 ignored = nothing is in the file as built; N ignored = switched off by design (13 files),
# which the daily run's list covers: that is said in the line and changes no verdict.
EMPTY = "^test result: ok[.] 0 passed; 0 failed; 0 ignored"
SWITCHED_OFF = "^test result: ok[.] 0 passed; 0 failed; [1-9][0-9]* ignored"
SCAN = "T:pw-scan-"           # T:pw-scan-<crate>: the tests that read every crate, when the row builds that crate anyway
AGAIN = "T:pw-again-"         # T:pw-again-<red's stem>-<crate>: an open red's failed tests, run again on a later main
RCMD = os.environ.get("PAIRWATCH_RCMD", "/var/tmp/example-lane/rr/rcmd-l6.sh")   # lane 6's read-only runner (the failed tests' names)
NEVER_FEATS = {"cluster-mode"}   # off by the Captain's order: a file that needs it is named as not run
# The observer, 27 Dec 2026 04:31 AEDT: this file measures time to 0.05 us and is placed on the build machine for no change; on 28 Dec it was 4,053 s
# of one pair check. Main's daily run on GitHub runs it (tests run, API shard 3 on 28 Dec: 9 of 9).
NEVER_FILES = {"pr_2026_12_04_s1325_guide_timing_tests"}
TEST_RS = re.compile(r"^(backend/crates/[^/]+)/tests/([A-Za-z0-9_]+)\.rs$")
CFG_TOP = re.compile(r"^#!\[cfg\((.*?)\)\]", re.M | re.S)     # the file's own switch: at the margin, on one line or several
FEAT = re.compile(r'feature\s*=\s*"([^"]+)"')


def git(*a, check=False):
    r = subprocess.run(["git", "-C", REPO, *a], capture_output=True, text=True, timeout=180)
    if check and r.returncode != 0:
        raise RuntimeError(f"git {' '.join(a[:2])}: {r.stderr.strip()[:200]}")
    return r.stdout


def files_of(c):
    return set(git("diff-tree", "--no-commit-id", "--name-only", "-r", c).split())


def pr_of(c):
    m = re.search(r"\(#(\d{4,6})\)\s*$", git("log", "-1", "--format=%s", c).strip())
    return int(m.group(1)) if m else None


def head_of(pr):
    r = subprocess.run(["gh", "pr", "view", str(pr), "-R", GH, "--json", "headRefOid", "-q", ".headRefOid"],
                       capture_output=True, text=True, timeout=60)
    h = r.stdout.strip()
    return h if re.fullmatch(r"[0-9a-f]{40}", h) else None


def pairs_of(m, head=None):
    """The pairs of merge m: [(other merge, shared .rs files)], and the test files either side changed. With no head (no PR
    number, or GitHub unreadable) the PR's base is unknown: no pairs, said so in the plan."""
    if head is None:
        return None, set()
    if subprocess.run(["git", "-C", REPO, "cat-file", "-e", head + "^{commit}"], capture_output=True).returncode != 0:
        git("fetch", "-q", "origin", head)
    mb = git("merge-base", head, m + "^1").strip()
    if not mb:
        return None, set()
    mine = files_of(m)
    pairs, tests = [], set()
    for c in git("rev-list", f"{mb}..{m}^1").split():
        theirs = files_of(c)
        shared = sorted(f for f in mine & theirs if f.endswith(".rs"))
        if shared:
            pairs.append((c, shared))
            tests |= {f for f in mine | theirs if TEST_RS.match(f)}
    return pairs, tests


def crate_info(tip, crate_dir, cache):
    if crate_dir not in cache:
        try:
            t = tomllib.loads(git("show", f"{tip}:{crate_dir}/Cargo.toml", check=True))
        except Exception:
            t = None
        cache[crate_dir] = t
    return cache[crate_dir]


def fold_programs(tip, stems):
    """{stem: test program} at this tip, from the product's own scripts/api-test-fold.py. {} when it cannot be read: the step then
    has no second run, as before 24 Dec 2026."""
    try:
        with tempfile.TemporaryDirectory(prefix="pairwatch-fold-") as d:
            r = subprocess.run(["git", "-C", REPO, "archive", tip, "scripts/api-test-fold.py", "backend/crates/sample_project-api/tests",
                                "backend/crates/sample_project-api/Cargo.toml"], capture_output=True, timeout=180, check=True)
            subprocess.run(["tar", "-x", "-C", d], input=r.stdout, timeout=180, check=True)
            m = subprocess.run([sys.executable, "-I", d + "/scripts/api-test-fold.py", "--root", d, "map"], capture_output=True, text=True,
                               timeout=180, check=True).stdout
    except (OSError, subprocess.SubprocessError):
        return {}
    got = {x[0]: x[1] for x in (l.split("\t") for l in m.splitlines()) if len(x) >= 2}
    return {s: got[s] for s in stems} if all(re.fullmatch(r"[a-z0-9_]+", got.get(s, "")) for s in stems) else {}


def crates_for(tip, files):
    """{package: {names, feats, files}} for the test files that can run at this tip, and a note for each that cannot."""
    cache, by, notes = {}, {}, []
    for f in sorted(files):
        m = TEST_RS.match(f)
        if not m:
            continue
        crate_dir, stem = m.groups()
        if stem in NEVER_FILES:
            notes.append(f"{f}: measures time, main's daily run has it, not run")
            continue
        try:
            src = git("show", f"{tip}:{f}", check=True)
        except Exception:
            notes.append(f"{f}: gone at the tip, not run")
            continue
        ct = crate_info(tip, crate_dir, cache)
        if not ct or "package" not in ct:
            notes.append(f"{f}: no readable Cargo.toml, not run")
            continue
        pkg, declared = ct["package"]["name"], set(ct.get("features", {}))
        name, need = stem, set()
        for t in ct.get("test", []) or []:
            if t.get("path") == f"tests/{stem}.rs" or t.get("name") == stem:
                name, need = t.get("name", stem), set(t.get("required-features") or [])
        for cfg in CFG_TOP.findall(src):      # the whole file: until 25 Dec 2026 only 4,000 characters, and pwdo was GREEN on a file that never ran
            if "not(" not in cfg:
                need |= {x for x in FEAT.findall(cfg) if x in declared}
        if need & NEVER_FEATS:
            notes.append(f"{f}: needs {','.join(sorted(need & NEVER_FEATS))} (off by order), not run")
            continue
        e = by.setdefault(pkg, {"names": [], "feats": set(filter(None, BASE_FEATS.get(pkg, "").split(","))), "files": []})
        e["names"].append(name)
        e["files"].append(f)
        e["feats"] |= need
    return by, notes


def scanners_for(tip, pkgs, skip):
    """{package: test files} for the "if-built" lines of the product's own list of tests that read every crate
    (scripts/check-tests-lane-scanners.tsv) whose package this row builds anyway. The observer, 25 Dec 2026 02:08 AEDT: here, not on each
    change and not on node_a. `skip`: files of open reds, which their repeat step already runs."""
    out = {}
    for l in git("show", f"{tip}:scripts/check-tests-lane-scanners.tsv").splitlines():
        c = l.split("\t")
        if len(c) >= 3 and c[2].strip() == "if-built" and c[0] in pkgs and re.fullmatch(r"[a-z0-9_]+", c[1]):
            f = f"backend/crates/{c[0]}/tests/{c[1]}.rs"
            if f not in skip:
                out.setdefault(c[0], []).append(f)
    return out


def step_of(tip, label, pkg, e):
    """One step: every test program of one crate. A green step with a test file that holds no test ends 103 (NOT-RUN), never 0, and names
    the file (PW-EMPTY). The words "0 passed" are there because the row's log keeps only lines like that."""
    fe = f" --features {','.join(sorted(e['feats']))}" if e["feats"] else ""
    # Only the standard output is kept for the look: one "test result" line a test file, from cargo (a program a file) and from the fold runner.
    off = f"o=$(grep -c '{SWITCHED_OFF}' $L); [ $o != 0 ] && echo \"PW-OFF {label} $o: 0 passed, every test switched off\"; "
    empty = '"PW-EMPTY $n: 0 passed, no test in the file as built"'
    if pkg == "sample_project-api":   # folded test programs: the product's own runner, one file a process (as tests.yml)
        fold = f"@TL@ ../scripts/api-fold-ci-run.sh --locked{fe} --stems \"{' '.join(e['names'])}\""
        prog = fold_programs(tip, e["names"])
        # The fold runs a file's tests in one process on one database, as the shipped server runs. On 24 Dec 2026 five
        # s285g_chat_plan tests were red here twice and green in every nextest row. A red is run again as the train's own rows
        # run it (nextest, a fresh database a test) only to LABEL it: the step stays red either way (word: the XO, 24 Dec 2026;
        # reviewed by the observer 25 Dec 00:16 AEDT), with rc 102 when the second run is green. The first run is the one that
        # looks like the product, so the label must not read as a lesser red. No "|" in the step: it is the row launcher's mark.
        again = names = ""
        if prog:
            # each --test must have its binary(=...) in -E, or the row launcher refuses the step (fold-translate.sh, 2b)
            pick = " + ".join(f"(binary(={prog[n]}) & test(/^{n}::/))" for n in e["names"])
            # Only the tests that failed, named exactly, inside the same filter as before (nextest takes what is in both); K = how many, 0 = every
            # file. "Green" is then said only when that many ran and passed: a filter that finds nothing must never turn a red into a 102.
            names = f"N=$(awk -v F={len(set(e['names']))} -v M={SECOND_MAX} '{FAILED_AWK}' $L); "
            again = (f"[ $f = 0 ] && exit 0; K=0; X=; if [ -n \"$N\" ]; then set -- $N; K=$#; X=\"-- --exact$N\"; fi; "
                     f"echo PW-SECOND-RUN with nextest, named $K; if [ -n \"$PW_DRY\" ]; then echo \"PW-DRY second run: $X\"; exit $f; fi; "
                     f"S=$(mktemp); exec 3>&1; if [ $K != 0 ]; then exec 3>$S; fi; "
                     f"../scripts/nextest-lanes.sh --slots 1 --fresh test -- --locked --no-fail-fast -p {pkg}{fe} "
                     + " ".join(f"--test {x}" for x in sorted(set(prog.values()))) + f" -E '{pick}' $X >&3 2>&1; g=$?; exec 3>&-; "
                     f"if [ $K != 0 ]; then cat $S; fi; R=$(awk '{RAN_AWK}' $S); rm -f $S; "
                     f"if [ $g = 0 ]; then if [ $K = 0 ]; then exit {ONE_PROCESS_RC}; fi; if [ \"$R\" = \"$K $K\" ]; then exit {ONE_PROCESS_RC}; fi; echo \"PW-SECOND-SHORT ran and passed $R of $K named\"; fi; ")
        look = (f"{off}if [ $f = {FOLD_ZERO_RC} ]; then while read -r a n b; do if [ \"$a\" = FOLD-ZERO ]; then echo {empty}; fi; done < $L; rm -f $L; exit {NOT_RUN_RC}; fi; rm -f $L; ")
        first = f"if [ -n \"$PW_DRY\" ]; then cat \"$PW_DRY\" > $L; f=101; else {fold} > $L; f=$?; fi"
        return f"{label}|( L=$(mktemp); {first}; cat $L; {names}{look}{again}exit $f )"
    tests = " ".join(f"--test {n}" for n in e["names"])
    # sample_storage-api's write-ahead tests need a Redis with append-only on: the same `test-lane --aof-redis` form auto-one uses
    # since 19 Dec 23:16Z (20 Dec: pwat-cb3dbfed's sample_storage step read COULD NOT LOOK on 9 WAL tests without it; observer YES)
    aof = " --aof-redis" if pkg == "sample_storage-api" else ""
    cargo = f"@TL@{aof} cargo test --locked --no-fail-fast -p {pkg}{fe}"
    # cargo's result line does not name its program: only then is each built program asked for its list of tests
    look = (f"{off}if [ $f = 0 ] && grep -q '{EMPTY}' $L; then for n in {' '.join(e['names'])}; do {cargo} --test $n -- --list > $L; "
            f"if grep -q '^0 tests' $L; then echo {empty}; fi; done; rm -f $L; exit {NOT_RUN_RC}; fi; rm -f $L; ")
    return f"{label}|( L=$(mktemp); {cargo} {tests} -- --test-threads=1 > $L; f=$?; cat $L; {look}exit $f )"


def steps_for(tip, files, ran=None, reds=()):
    """One step per crate (the row launcher folds sample_project-api's names into its test programs), then one a crate for the product's
    whole-tree scanners. Returns (steps, notes); `ran`, when given, is filled with {step label: [test files]}."""
    by, notes = crates_for(tip, files)
    ran = {} if ran is None else ran
    steps = []
    for pkg, e in sorted(by.items()):
        ran[f"T:pw-{pkg}"] = e["files"]
        steps.append(step_of(tip, f"T:pw-{pkg}", pkg, e))
    skip = set(files) | {f for r in reds for x in r["left"].values() for f in x["files"]}
    for pkg, fs in sorted(scanners_for(tip, set(by), skip).items()):
        got, more = crates_for(tip, fs)
        notes += more
        if pkg in got:
            got[pkg]["feats"] |= by[pkg]["feats"]          # the features of the crate's own step: no second build
            ran[SCAN + pkg] = got[pkg]["files"]
            steps.append(step_of(tip, SCAN + pkg, pkg, got[pkg]))
    return steps, notes


def again_steps(tip, reds):
    """The repeat steps for the open reds: one step a red and crate, so that each red is judged alone. Returns (steps, {label: red's
    tag}, {red's tag: why it cannot be run}). A step ends 0 only when its command is green AND every test the red names is in the
    output as a test that ran; green without one of them ends 103, which cures nothing (the observer, 25 Dec 2026 01:16 AEDT)."""
    steps, owner, gone, room = [], {}, {}, MAX_FILES
    for r in sorted(reds, key=lambda r: r.get("tried", 0)):      # never tried first, then the one tried longest ago; else the oldest
        if r["tip"] == tip:          # only a later main can cure a red
            continue
        files = sorted({f for x in r["left"].values() for f in x["files"]})
        if len(files) > room:        # it waits for the next row, where it goes before the ones run in this one
            continue
        by, notes = crates_for(tip, files)
        have = {f for e in by.values() for f in e["files"]}
        if any((x["names"] and not set(x["files"]) <= have) or not have & set(x["files"]) for x in r["left"].values()):
            gone[r["tag"]] = "; ".join(notes)[:300] or "no test file to run"
            continue
        room -= len(files)
        for pkg, e in sorted(by.items()):
            names = (r["left"].get(pkg) or {}).get("names") or []
            fe = f" --features {','.join(sorted(e['feats']))}" if e["feats"] else ""
            if pkg == "sample_project-api":
                run = f"@TL@ ../scripts/api-fold-ci-run.sh --locked{fe} --stems \"{' '.join(e['names'])}\""
            else:
                aof = " --aof-redis" if pkg == "sample_storage-api" else ""
                run = (f"@TL@{aof} cargo test --locked --no-fail-fast -p {pkg}{fe} " + " ".join(f"--test {n}" for n in e["names"])
                       + " -- --test-threads=1")
            # Only the standard output is kept for the look: the services' log lines go to the error output and would cut a test's line.
            look = "".join(f"if ! grep -q '^test {n} [.][.][.] ' $L; then echo PW-NOT-RUN {n}; m=1; "
                           f"elif grep -q '^test {n} [.][.][.] ignored' $L; then echo PW-IGNORED {n}; m=1; fi; " for n in names)
            label = f"{AGAIN}{r['tag'].split('-')[0]}-{pkg}"
            look += f"if grep -q '{EMPTY}' $L; then m=1; fi; "          # a file with no test in it proves nothing, also when the names are not known
            if pkg == "sample_project-api":
                look += f"[ $f = {FOLD_ZERO_RC} ] && m=1 && f=0; "
            steps.append(f"{label}|( L=$(mktemp); {run} > $L; f=$?; cat $L; m=0; {look}rm -f $L; [ $f = 0 ] && [ $m = 1 ] && exit {NOT_RUN_RC}; exit $f )")
            owner[label] = r["tag"]
    return steps, owner, gone


def failed_names(tag, label):
    """The failed tests of one red step, read from its gate log on the build machine (read-only). None = not known: no log (a compile
    break leaves no list), the machine did not answer, or the log was cut and holds fewer names than it counts failures."""
    glob = f"{tag}-*-{re.sub(r'[^A-Za-z0-9_-]', '_', label)}-*.log"
    if not re.fullmatch(r"[A-Za-z0-9_*.-]+", glob):
        return None
    cmd = f"cd ~/review_lane/raw/gate-logs && grep -ahE '^(failures:|PW-SECOND-RUN .*|test result: .*|    [A-Za-z0-9_:]+)$' {glob}"
    try:
        r = subprocess.run(["bash", RCMD, tag], capture_output=True, text=True, timeout=90, env={**os.environ, "L6CMD": cmd})
    except (OSError, subprocess.SubprocessError):
        return None
    names, part, count = set(), None, 0
    for l in r.stdout.splitlines():
        if l.startswith("PW-SECOND-RUN"):       # the second run only labels the red: its failures are the same ones again
            break
        if l == "failures:":                    # printed twice a program: before the outputs, then before the list
            part = set()
        elif l.startswith("test result: "):
            names |= part or set()
            part, m = None, re.search(r"; (\d+) failed;", l)
            count += int(m.group(1)) if m else 0
        elif part is not None and l.startswith("    "):
            part.add(l.strip())
    return sorted(names) if names and len(names) >= count else None


def said(tag):
    """What the steps of an ended row said of files that ran nothing, read from its log on the build machine (read-only):
    (files with no test in them, number of programs that hold only switched-off tests). ([], 0) when the log could not be read."""
    if not re.fullmatch(r"[A-Za-z0-9_-]+", tag):
        return [], 0
    try:
        r = subprocess.run(["bash", RCMD, tag], capture_output=True, text=True, timeout=90,
                           env={**os.environ, "L6CMD": f"grep -ahoE '^PW-(EMPTY [a-z0-9_]+|OFF T:[A-Za-z0-9_-]+ [0-9]+)' ~/review_lane/detached/{tag}.log"})
    except (OSError, subprocess.SubprocessError):
        return [], 0
    w = [l.split() for l in sorted(set(r.stdout.splitlines())) if l.startswith("PW-")]          # the log can hold a line twice
    return [x[1] for x in w if x[0] == "PW-EMPTY"], sum(int(x[2]) for x in w if x[0] == "PW-OFF" and not x[1].startswith(AGAIN))


def short(names, n=6):
    return ", ".join(names[:n]) + (f" and {len(names) - n} more" if len(names) > n else "")


def open_red(run, tag, steps, now):
    """The record of a new red: for each red step, the failed tests and their files; every file the step ran when the names are not
    known (a compile break)."""
    left = {}
    for rc, label in steps:
        if rc in (0, None, NOT_RUN_RC):
            continue
        pkg = label[len(SCAN if label.startswith(SCAN) else "T:pw-"):]
        files = (run.get("ran") or {}).get(label) or sorted({f for e in run.get("entries") or [] for f in e["tests"]
                                                             if f.startswith(f"backend/crates/{pkg}/tests/")})
        names = failed_names(tag, label)
        if names and pkg == "sample_project-api":      # folded: a test's name starts with its file's
            stems = {n.split("::")[0] for n in names}
            mine = [f for f in files if TEST_RS.match(f).group(2) in stems]
            files = mine if len(mine) == len(stems) else files
        was = left.get(pkg)                        # the crate's own step and its scanner step can both be red
        if was:
            files = sorted(set(was["files"]) | set(files))
            names = sorted(set(was["names"]) | set(names)) if was["names"] and names else None
        left[pkg] = {"files": files, "names": names}
    return {"tag": tag, "tip": run["tip"], "at": now, "left": left, "proof": []}


def judge_again(st, run, tag, steps):
    """What the repeat steps of an ended row say of the open reds. Returns the lines for results.log."""
    out, rcs = [], {lab: rc for rc, lab in steps}
    for label, red in (run.get("again") or {}).items():
        r = next((x for x in st.get("open", []) if x["tag"] == red), None)
        rc = rcs.get(label)
        if r is None or rc is None:
            continue                                # closed meanwhile, or the step did not end: nothing is known
        r["tried"] = st.get("n", 0)                  # the count of rows launched so far
        pkg = label.split("-", 3)[3]
        names = (r["left"].get(pkg) or {}).get("names")
        if rc == 0:
            r["left"].pop(pkg, None)
            r["proof"].append(f"{tag}: {short(names) if names else pkg + ', every file of the red step that is on main'}")
            if not r["left"]:
                st["open"].remove(r)
                out.append(f"CURED {red} by {tag} at {run['tip'][:10]}: ran and passed on a later main ({'; '.join(r['proof'])})")
        elif rc == NOT_RUN_RC:
            out.append(f"NOT-PROVED {red} by {tag} at {run['tip'][:10]}: the step was green, but a failed test did not run in it; still open")
        else:
            again = failed_names(tag, label)
            out.append(f"STILL-RED {red} in {tag} at {run['tip'][:10]}: {label} rc={rc}, failed {short(again) if again else 'tests not read'}")
    return out


def close(tag, why):
    """A person closes a red that no row can prove (its test was renamed or removed)."""
    st = load("state.json", {})
    keep = [r for r in st.get("open", []) if r["tag"] != tag]
    if len(keep) == len(st.get("open", [])) or not why.strip():
        print(f"nothing closed: {tag} is not an open red, or no reason was given")
        return 1
    st["open"] = keep
    save("state.json", st)
    log("results.log", f"CLOSED {tag} by hand: {why}")
    return 0


def load(name, default):
    try:
        return json.load(open(os.path.join(STATE, name)))
    except (OSError, ValueError):
        return default


def save(name, v):
    p = os.path.join(STATE, name)
    json.dump(v, open(p + ".new", "w"), indent=1)
    os.replace(p + ".new", p)


def log(name, line):
    with open(os.path.join(STATE, name), "a") as fh:
        fh.write(time.strftime("%Y-%m-%dT%H:%M:%SZ ", time.gmtime()) + line + "\n")


def next_stem(n):
    """pwaa, pwab, ... (letters only: digits in a stem read as a PR number in the launcher's checks)."""
    a = "abcdefghijklmnopqrstuvwxyz"
    return "pw" + a[(n // 26) % 26] + a[n % 26]


def row_of(prefix):
    """(state, steps, tag) of the newest row whose tag starts with '<prefix>-', or None."""
    try:
        c = sqlite3.connect(f"file:{DB}?mode=ro", uri=True, timeout=20)
        r = c.execute("SELECT state, steps, tag, notrun FROM rows WHERE tag LIKE ? ORDER BY COALESCE(launched_at, updated_at) DESC LIMIT 1",
                      (prefix + "-%",)).fetchone()
    except sqlite3.Error:
        return None
    if not r:
        return None
    return r[0], (json.loads(r[1]) if r[1] else []), r[2], r[3]


def last_line(prefix):
    try:
        ls = open(os.path.join(STATE, prefix + ".out")).read().strip().splitlines()
    except OSError:
        return ""
    return ls[-1][:300] if ls else ""


def unit_active(unit):
    return subprocess.run(["systemctl", "--user", "is-active", "--quiet", unit]).returncode == 0


def dup_free(tip, prefix):
    """L6's live-dup-check.sh at the tip for pw stems: True only on DUP-NONE (an unreadable check = do not launch)."""
    try:
        o = subprocess.run(["bash", DUPCHK, tip[:8], "^pw"], capture_output=True, text=True, timeout=60).stdout
    except (OSError, subprocess.SubprocessError):
        return False, "live-dup-check did not answer"
    return "DUP-NONE" in o, " | ".join(o.strip().splitlines()[:3])[:300]


def verdict(state, steps, notrun, share="", empty=(), off=0):
    """`share`: ", 40 of 51 files" when the row left some of its merges' test files out. `empty`, `off`: said() of the row."""
    more = f"; {off} program{'s hold' if off > 1 else ' holds'} only switched-off tests" if off else ""
    if state == "notrun":
        return f"NOT-RUN ({notrun or 'no reason recorded'})"
    red = [f"{lab} rc={rc}" for rc, lab in steps if rc not in (0, None, NOT_RUN_RC)]
    zero = [lab for rc, lab in steps if rc == NOT_RUN_RC]
    if red:
        one = any(rc == ONE_PROCESS_RC and lab == "T:pw-sample_project-api" for rc, lab in steps)
        return "RED: " + "; ".join(red) + (" (red as the server runs it (one process, one database); green with a process and a fresh database a test; "
                                           "still a red, for the test file's owner with both logs)" if one else "") + (f"; and a test file with no test in it in {', '.join(zero)}: {short(list(empty)) or 'names not read'}" if zero else "") + more
    if not steps or any(rc is None for rc, _ in steps):
        return "NO-RESULT (a step has no end code)"
    if zero:
        return f"NOT-RUN (no test in {short(list(empty)) or 'a test file, name not read'}, as built in {', '.join(zero)}; the row is no green)" + more
    return "GREEN" + share + more


def share_of(run):
    """", n of m files" when the row ran fewer of its merges' test files than they name; "" when it ran them all, or for a row
    launched before this was recorded."""
    n = sum(len(f) for lab, f in (run.get("ran") or {}).items() if not lab.startswith(SCAN))
    return f", {n} of {run['of']} files" if run.get("of", n) != n else ""


def picker_closed():
    """True when rr/SLOTPICK-AVOID names worker_b (a drain). An unreadable or missing file is not a closed picker."""
    try:
        return any(l.split("#")[0].strip() == "worker_b" for l in open(AVOID))
    except OSError:
        return False


def merges_since(last, tip):
    return git("rev-list", "--first-parent", "--reverse", f"{last}..{tip}").split()


def read_merge(m):
    pr = pr_of(m)
    head = head_of(pr) if pr else None
    pairs, tests = pairs_of(m, head)
    return {"sha": m, "pr": pr, "pairs": [[c, pr_of(c), f] for c, f in (pairs or [])],
            "tests": sorted(tests), "note": None if pairs is not None else "no PR head read: not paired"}


def describe(e):
    if not e["pairs"]:
        return f"{e['sha'][:10]} #{e['pr']}: no pair" + (f" ({e['note']})" if e["note"] else "")
    ps = ", ".join(f"#{p or c[:8]} on {' '.join(x.rsplit('/', 1)[-1] for x in f[:3])}{' +%d' % (len(f) - 3) if len(f) > 3 else ''}"
                   for c, p, f in e["pairs"])
    return f"{e['sha'][:10]} #{e['pr']}: paired with {ps}; {len(e['tests'])} test files"


def plan(frm, to):
    for m in merges_since(frm, to):
        e = read_merge(m)
        print(describe(e))
    return 0


def tick(dry):
    if os.path.exists(OFF):
        print("PAIRWATCH-OFF present: nothing read, nothing launched")
        return 0
    os.makedirs(STATE, exist_ok=True)
    st = load("state.json", {})
    now = int(time.time())
    # 1. the row in flight: report it once when it has ended
    run = st.get("running")
    busy = bool(run)
    if run:
        r = row_of(run["prefix"])
        if r and r[0] in ("ended", "notrun"):
            mine = [x for x in r[1] if not x[1].startswith(AGAIN)]      # the repeat steps are judged by themselves, never the row's own result
            v = verdict(r[0], mine, r[3], share_of(run), *(said(r[2]) if r[0] == "ended" else ((), 0)))
            red = open_red(run, r[2], mine, now) if v.startswith("RED") else None
            if red:
                v += " | failed " + "; ".join(short(x["names"]) if x["names"] else f"names not read in {p}: its {len(x['files'])} files run again"
                                              for p, x in sorted(red["left"].items()))
            prs = " ".join(f"#{x}" for x in run["prs"])
            line = f"RESULT {r[2]} {run['tip'][:10]} {v} | merges {prs} | pairs {run['pairs']}"
            if v.startswith("RED"):   # where the failing test names are (the row log keeps only fold summaries; observer 20 Dec)
                line += f" | names: worker_b ~/review_lane/raw/gate-logs/{r[2]}-*.log"
            print(line)
            if not dry:
                log("results.log", line)
                for x in (judge_again(st, run, r[2], r[1]) if r[0] == "ended" else []):
                    print(x)
                    log("results.log", x)
                if red:
                    st.setdefault("open", []).append(red)
                st["running"] = None
            busy = False
        elif not r and run.get("unit") and not unit_active(run["unit"]) and "DETACHED-LAUNCH" not in last_line(run["prefix"]):
            # L6, 18 Dec: the launcher's LAST line is its answer; DETACHED-LAUNCH = placed, anything else = not launched
            line = f"RESULT {run['prefix']} {run['tip'][:10]} NOT-LAUNCHED: {last_line(run['prefix']) or 'no output'} | merges {' '.join('#%s' % x for x in run['prs'])}"
            print(line)
            if not dry:
                log("results.log", line)
                st["running"] = None
                # 24 Dec 2026 (pwdp, #89387 #89334): the merges of a launch that got no slot were lost. Back they go, first in the line,
                # and the try does not use up one of the day's rows.
                if run.get("entries"):
                    st["pending"] = run["entries"] + st.get("pending", [])
                    d0 = time.strftime("%Y-%m-%d", time.gmtime(run["at"]))
                    if st.get("days", {}).get(d0, 0) > 0:
                        st["days"][d0] -= 1
            busy = False
        elif not r and now - run["at"] > NO_ROW_S:
            tail = ""
            try:
                tail = " | ".join(open(os.path.join(STATE, run["prefix"] + ".out")).read().strip().splitlines()[-3:])[:400]
            except OSError:
                pass
            line = f"RESULT {run['prefix']} {run['tip'][:10]} NO-ROW: no row in the store {NO_ROW_S // 3600} h after the launch | {tail}"
            print(line)
            if not dry:
                log("results.log", line)
                st["running"] = None
            busy = False
    # 2. new merges on main
    git("fetch", "-q", "origin", "main")
    tip = git("rev-parse", "origin/main").strip()
    last = st.get("last")
    if not last:
        print(f"SEEDED at {tip[:10]}")
        if not dry:
            st["last"] = tip
            save("state.json", st)
        return 0
    pend = st.get("pending", [])
    for m in merges_since(last, tip):
        e = read_merge(m)
        if not dry:
            log("pairwatch.log", describe(e))
        if e["pairs"]:
            pend.append(e)
    # 3. one row at a time, at the newest tip, for every waiting merge
    launch = None
    if pend and not busy:
        day = time.strftime("%Y-%m-%d", time.gmtime())
        used = st.get("days", {}).get(day, 0)
        files = sorted({f for e in pend for f in e["tests"]})
        if used >= DAY_CAP:
            print(f"DAY-CAP {used}/{DAY_CAP}: {len(pend)} merges wait for the next UTC day")
        elif files and picker_closed():
            print(f"PICKER CLOSED (worker_b in SLOTPICK-AVOID): {len(pend)} merges wait")
        elif not files:
            if not dry:
                log("pairwatch.log", f"no test files for {' '.join('#%s' % e['pr'] for e in pend)}: nothing to run")
            pend = []
        else:
            over = files[MAX_FILES:]
            ran = {}
            steps, notes = steps_for(tip, files[:MAX_FILES], ran, st.get("open", []))
            again, owner, gone = again_steps(tip, st.get("open", [])) if steps else ([], {}, {})
            steps += again           # on top of the row's own files, whose cap is unchanged
            for r in st.get("open", []):
                if r["tag"] in gone and not r.get("gone"):
                    print(f"GONE {r['tag']}: {gone[r['tag']]}")
                    if not dry:
                        r["gone"] = gone[r["tag"]]
                        log("results.log", f"GONE {r['tag']} at {tip[:10]}: {gone[r['tag']]}; no row can prove it, a person closes it")
            notes += [f"{f}: over the {MAX_FILES}-file cap, not run" for f in over]
            prs = [e["pr"] for e in pend]
            pairs = "; ".join(f"#{e['pr']}+" + "+".join(f"#{p}" for _, p, _ in e["pairs"]) for e in pend)
            n = st.get("n", 0)
            prefix = next_stem(n)
            launch = (prefix, steps, notes, prs, pairs)
            print(f"LAUNCH {prefix} at {tip[:10]} for {' '.join('#%s' % p for p in prs)}: {len(steps)} steps, "
                  f"{len(files[:MAX_FILES])} test files" + (f"; {len(notes)} not run" if notes else ""))
            for s in steps:
                print("  " + s[:300])
            for x in notes:
                print("  NOT RUN " + x)
            ok, why = dup_free(tip, prefix) if steps else (True, "")
            if not steps:
                launch = None
                pend = []
            elif not ok:
                print(f"DUP at {tip[:10]}: {why}; nothing launched, the merges wait")
                if not dry:
                    log("pairwatch.log", f"DUP at {tip} for {' '.join('#%s' % p for p in prs)}: {why}")
            elif not dry:
                unit = f"pairwatch-{prefix}-{now}"
                # the launch is recorded BEFORE the call (observer MINOR, 18 Dec): a call that hangs or raises never launches twice
                st["running"] = {"prefix": prefix, "tip": tip, "at": now, "prs": prs, "pairs": pairs, "unit": unit, "entries": pend, "ran": ran, "of": len(files), "again": owner}
                st["n"] = n + 1
                st.setdefault("days", {})[day] = used + 1
                st["days"] = dict(sorted(st["days"].items())[-7:])
                st["last"], st["pending"] = tip, []
                save("state.json", st)
                out = open(os.path.join(STATE, prefix + ".out"), "w")
                try:
                    subprocess.Popen(["systemd-run", "--user", "--collect", "--quiet", f"--unit={unit}",
                                  f"--setenv=SLOTPICK_TAGHINT={prefix} pairwatch", "--setenv=SLOTPICK_DB=1",
                                  "--setenv=L6_ENV_U=1", "-p", "StandardOutput=append:" + out.name,
                                  "-p", "StandardError=append:" + out.name, "bash", ROWS, prefix, tip, *steps],
                                 stdin=subprocess.DEVNULL, stdout=out, stderr=out).wait(timeout=60)
                except (OSError, subprocess.SubprocessError) as x:
                    log("pairwatch.log", f"LAUNCH-CALL {prefix}: {x!r} (recorded as launched; the next tick reads its unit and .out)")
                log("pairwatch.log", f"LAUNCH {prefix} {tip} {' '.join('#%s' % p for p in prs)} | {pairs} | not run: {'; '.join(notes) or 'none'}")
                pend = []
    if not dry:
        st["last"] = tip
        st["pending"] = pend
        save("state.json", st)
    return 0


def main(a):
    if a[:1] == ["tick"]:
        return tick("--dry" in a)
    if a[:1] == ["plan"] and len(a) == 3:
        return plan(git("rev-parse", a[1]).strip(), git("rev-parse", a[2]).strip())
    if a[:1] == ["close"] and len(a) == 3:
        return close(a[1], a[2])
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
