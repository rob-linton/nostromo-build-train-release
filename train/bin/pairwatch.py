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
PAIRWATCH_DAY_CAP rows a UTC day (default 32, about 1 % of 64 slots); past it, merges wait for the next day. A launch that got
no slot puts its merges back and is not counted; nothing is launched while rr/SLOTPICK-AVOID names worker_b. A row holds at
most PAIRWATCH_MAX_FILES test files (default 40, the 7-day p90 was 33); more are named in the log as not run.
Off: the file ~/train-v3/PAIRWATCH-OFF (nothing read, nothing launched). State and logs: ~/train-v3/pairwatch/.
results.log gets one line per ended row: "<UTC> RESULT <tag> <tip10> GREEN|RED|NOT-RUN ..." (the optimiser session relays them).
A sample_project-api red is run once more the way the train's rows run it. It stays RED whatever that gives; when the second run is
green (rc 102) the line says "red as the server runs it" (24 Dec 2026, the XO's word that a red stays red).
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
DAY_CAP = int(os.environ.get("PAIRWATCH_DAY_CAP", "32"))   # 16 until 24 Dec 2026: reached every day from 20 Dec, blind for the rest of each
# 32 is for the 64-slot machine only (the observer, 24 Dec 2026 20:29 AEDT): the Captain's yes was "about 1 % of our build machine", and 32 rows
# are 0.9 % of 64 slots but 2.1 % of 28. When the machine goes back down, this goes back to 16, or the figure goes to him.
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
NEVER_FEATS = {"cluster-mode"}   # off by the Captain's order: a file that needs it is named as not run
TEST_RS = re.compile(r"^(backend/crates/[^/]+)/tests/([A-Za-z0-9_]+)\.rs$")
CFG_TOP = re.compile(r"^\s*#!\[cfg\((.*)\)\]\s*$", re.M)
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


def steps_for(tip, files):
    """One step per crate: `cargo test -p <pkg> --features <f> --test <name>...` (the row launcher folds sample_project-api's
    names into its test programs). Returns (steps, notes)."""
    cache, by, notes = {}, {}, []
    for f in sorted(files):
        m = TEST_RS.match(f)
        if not m:
            continue
        crate_dir, stem = m.groups()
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
        for cfg in CFG_TOP.findall(src[:4000]):
            if "not(" not in cfg:
                need |= {x for x in FEAT.findall(cfg) if x in declared}
        if need & NEVER_FEATS:
            notes.append(f"{f}: needs {','.join(sorted(need & NEVER_FEATS))} (off by order), not run")
            continue
        e = by.setdefault(pkg, {"names": [], "feats": set(filter(None, BASE_FEATS.get(pkg, "").split(",")))})
        e["names"].append(name)
        e["feats"] |= need
    steps = []
    for pkg, e in sorted(by.items()):
        fe = f" --features {','.join(sorted(e['feats']))}" if e["feats"] else ""
        if pkg == "sample_project-api":   # folded test programs: the product's own runner, one file a process (as tests.yml)
            fold = f"@TL@ ../scripts/api-fold-ci-run.sh --locked{fe} --stems \"{' '.join(e['names'])}\""
            prog = fold_programs(tip, e["names"])
            # The fold runs a file's tests in one process on one database, as the shipped server runs. On 24 Dec 2026 five
            # s285g_chat_plan tests were red here twice and green in every nextest row. A red is run again as the train's own rows
            # run it (nextest, a fresh database a test) only to LABEL it: the step stays red either way (word: the XO, 24 Dec 2026;
            # reviewed by the observer 25 Dec 00:16 AEDT), with rc 102 when the second run is green. The first run is the one that
            # looks like the product, so the label must not read as a lesser red. No "|" in the step: it is the row launcher's mark.
            if prog:
                # each --test must have its binary(=...) in -E, or the row launcher refuses the step (fold-translate.sh, 2b)
                pick = " + ".join(f"(binary(={prog[n]}) & test(/^{n}::/))" for n in e["names"])
                again = (f"../scripts/nextest-lanes.sh --slots 1 --fresh test -- --locked --no-fail-fast -p {pkg}{fe} "
                         + " ".join(f"--test {x}" for x in sorted(set(prog.values()))) + f" -E '{pick}'")
                steps.append(f"T:pw-{pkg}|( {fold} && exit 0; f=$?; echo PW-SECOND-RUN with nextest; {again} && exit {ONE_PROCESS_RC}; exit $f )")
            else:
                steps.append(f"T:pw-{pkg}|( {fold} )")
            continue
        tests = " ".join(f"--test {n}" for n in e["names"])
        # sample_storage-api's write-ahead tests need a Redis with append-only on: the same `test-lane --aof-redis` form auto-one uses
        # since 19 Dec 23:16Z (20 Dec: pwat-cb3dbfed's sample_storage step read COULD NOT LOOK on 9 WAL tests without it; observer YES)
        aof = " --aof-redis" if pkg == "sample_storage-api" else ""
        steps.append(f"T:pw-{pkg}|( @TL@{aof} cargo test --locked --no-fail-fast -p {pkg}{fe} {tests} -- --test-threads=1 )")
    return steps, notes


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


def verdict(state, steps, notrun):
    if state == "notrun":
        return f"NOT-RUN ({notrun or 'no reason recorded'})"
    red = [f"{lab} rc={rc}" for rc, lab in steps if rc not in (0, None)]
    if red:
        one = any(rc == ONE_PROCESS_RC and lab == "T:pw-sample_project-api" for rc, lab in steps)
        return "RED: " + "; ".join(red) + (" (red as the server runs it (one process, one database); green with a process and a fresh database a test; "
                                           "still a red, for the test file's owner with both logs)" if one else "")
    if not steps or any(rc is None for rc, _ in steps):
        return "NO-RESULT (a step has no end code)"
    return "GREEN"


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
            v = verdict(r[0], r[1], r[3])
            prs = " ".join(f"#{x}" for x in run["prs"])
            line = f"RESULT {r[2]} {run['tip'][:10]} {v} | merges {prs} | pairs {run['pairs']}"
            if v.startswith("RED"):   # where the failing test names are (the row log keeps only fold summaries; observer 20 Dec)
                line += f" | names: worker_b ~/review_lane/raw/gate-logs/{r[2]}-*.log"
            print(line)
            if not dry:
                log("results.log", line)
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
            steps, notes = steps_for(tip, files[:MAX_FILES])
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
                st["running"] = {"prefix": prefix, "tip": tip, "at": now, "prs": prs, "pairs": pairs, "unit": unit, "entries": pend}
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
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
