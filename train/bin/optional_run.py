#!/usr/bin/env python3
"""optional_run.py tick [--dry]: all tests of sampleci-mcp and sampleci-agent on the newest main, about once an hour, ONLY in places nobody needs.

The operator, 26 Dec 2026 (q94, through the XO, 15:11 AEDT): "only if it doesn't slow down the build train. Use optional runs as availability dictates."
So: a run starts only when at least FREE of the build machine's slots are free and nobody waits for one, main has changed something under backend/ since
the last run, 55 minutes have passed and the processors are under 90 % (host_busy.FULL; not read = no start). When no slot is free while it runs, or more
changes wait than slots are free, or one waits and the processors are at 90 % or not read, it is stopped and forgotten (until 28 Dec 2026 one change waiting was enough: 24 of 36 runs, each time with more places free than waiting). It is no condition for
anything and no change waits for it. "Once an hour" is a wish: a full train means no run. It makes no GitHub API call (git fetch only).

A red gets one line in results.log (RESULT <tag> <tip> RED: ... | merges ... | failed ...) and stays in the status page until a later run is green
(CURED) or a person closes it. The merges named are those since the last green run; one alone is the cause, several are suspects. Before the first green run none is named.
On: the file ~/train-v3/OPTIONAL-RUN-ON. Without it nothing is read and nothing starts. State and logs: ~/train-v3/optional-run/."""
import os, re, subprocess, sys, time
HOME = os.path.expanduser("~")
os.environ.setdefault("PAIRWATCH_STATE", os.environ.get("OPTRUN_STATE", HOME + "/train-v3/optional-run"))     # before the import: load, save and log write there
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(1, os.path.join(os.path.dirname(os.path.abspath(__file__)), "measure"))
import host_busy as B, pairwatch as P
ON = os.environ.get("OPTRUN_ON", HOME + "/train-v3/OPTIONAL-RUN-ON")
RR = os.environ.get("OPTRUN_RR", "/var/tmp/example-lane/rr")
SLOTS, FREE, EVERY = 64, int(os.environ.get("OPTRUN_FREE", "16")), 55 * 60
CRATES = {"sampleci-mcp": "mcp-server", "sampleci-agent": "runner"}      # crate: the feature that builds all of it, as the lanes' own whole-crate rows


def step(crate):
    # the names of failed tests go into the row's log as "failed test: ..." (the log keeps only lines with such words)
    return (f"T:opt-{crate}|( L=$(mktemp); ../scripts/nextest-lanes.sh --slots 4 --fresh test -- --locked --no-fail-fast -p {crate} --features {CRATES[crate]} > $L 2>&1; f=$?; "
            "cat $L; sed -n" + "".join(f" -e 's/^ *{w} *[[][^]]*[]] *(* *[0-9]*[/]*[0-9]*)* */failed test: /p'" for w in ("FAIL", "SIGABRT", "SIGSEGV", "TIMEOUT")) + " $L; rm -f $L; exit $f )")     # no "|": the launcher's mark


def places(mine=None):
    """(free slots, changes waiting for one), without my own row. None = the store could not be read: no place is known to be free."""
    import sqlite3
    try:
        c = sqlite3.connect(f"file:{P.DB}?mode=ro", uri=True, timeout=20)
        used = [t for t, in c.execute("SELECT tag FROM rows WHERE state IN ('running','queued') AND host='worker_b'")]
        queued = [t for t, in c.execute("SELECT tag FROM rows WHERE state='queued'") if t != mine]
        out = sum(1 for l in open(RR + "/SLOTS-RETIRED").read().split("\n") if re.fullmatch(r"[0-9a-z]{1,2}", l.split("#")[0].strip())) if os.path.exists(RR + "/SLOTS-RETIRED") else 0
        wait = [l for l in open(RR + "/slotpick-waiters.tsv") if l.count("\t") >= 6 and int(l.split("\t")[3] or 0) > time.time() - 120] if os.path.exists(RR + "/slotpick-waiters.tsv") else []
    except (sqlite3.Error, OSError, ValueError):
        return None
    return SLOTS - out - len(used), len(queued) + len(wait)


def room(p, now):
    """May an optional row go on? p = places(); None (not read) = no. While a change waits the processors count too: places can be free on a full machine."""
    return bool(p) and p[0] > 0 and p[1] <= p[0] and not (p[1] and busy(now))


def busy(now):
    """None when the processors are under FULL percent, else what to say; not read = too busy"""
    b = B.busy(now, 10, path=os.environ.get("OPTRUN_LOAD", B.LOG))
    return None if b and b[0] < B.FULL else f"NO-PLACE: {B.say(b)}, needs under {B.FULL}%"


def failed(tag):
    if not re.fullmatch(r"[A-Za-z0-9_-]+", tag): return []
    try:
        r = subprocess.run(["bash", P.RCMD, tag], capture_output=True, text=True, timeout=90,
                           env={**os.environ, "L6CMD": f"grep -ahoE '^failed test: .*' ~/review_lane/detached/{tag}.log"})
    except (OSError, subprocess.SubprocessError): return []
    return sorted({l[13:].strip() for l in r.stdout.splitlines() if l.startswith("failed test: ")})


def merges(a, b):
    """The merges in a..b that touch backend/, as #numbers"""
    return [f"#{P.pr_of(c) or c[:8]}" for c in P.git("rev-list", "--first-parent", "--reverse", f"{a}..{b}", "--", "backend/").split()]


def tick(dry):
    if not os.path.exists(ON): print("OPTIONAL-RUN off"); return 0
    os.makedirs(P.STATE, exist_ok=True); st = P.load("state.json", {}); now = int(time.time()); run = st.get("running")
    def say(name, line):
        print(line)
        if not dry: P.log(name, line)
    if run:
        r = P.row_of(run["prefix"]); tag = r[2] if r else run["prefix"]; st["running"] = None
        if r and r[0] == "ended" and r[1] and all(rc is not None for rc, _ in r[1]):
            red = [f"{lab} rc={rc}" for rc, lab in r[1] if rc]
            if red:
                names = failed(tag); old = next((t for t, x in st.get("open", []) if names and x == names), None)
                if old: say("results.log", f"STILL-RED {old} in {tag} at {run['tip'][:10]}: {'; '.join(red)}, failed {P.short(names, 12)}")
                else: say("results.log", f"RESULT {tag} {run['tip'][:10]} RED: {'; '.join(red)} | merges {(' '.join(merges(st['green'], run['tip'])) or 'none') if st.get('green') else 'not named: no green run yet, the cause is not narrowed'} | failed {P.short(names, 12) if names else 'names not read'}")
                if not old: st.setdefault("open", []).append([tag, names])
            else:
                say("runs.log", f"GREEN {tag} {run['tip'][:10]}"); st["green"] = run["tip"]
                for t, _ in st.pop("open", []): say("results.log", f"CURED {t} by {tag} at {run['tip'][:10]}: all tests of {' and '.join(CRATES)} passed on a later main")
        elif r and r[0] in ("ended", "notrun"): say("runs.log", f"NO-RESULT {tag} ({r[3] or 'a step has no end code'})")
        else:
            p = places(tag if r else None)
            if room(p, now) and (r or now - run["at"] < 600): print(f"RUNNING {tag}, {p[0]} free"); return 0
            if dry: print(f"WOULD-STOP {tag}: {p}"); return 0
            if r and r[0] == "running": how = subprocess.run(["bash", RR + "/ec2-stop-started.sh", tag, "optional-gives-way"], capture_output=True, text=True, timeout=330)
            elif r: how = subprocess.run(["bash", RR + "/ec2-cancel-queued.sh", tag], capture_output=True, text=True, timeout=150, env={**os.environ, "L6_CANCEL_REASON": "optional-gives-way"})
            else: how = subprocess.run(["systemctl", "--user", "stop", run["unit"]], capture_output=True, text=True, timeout=60)
            say("runs.log", f"GAVE-WAY {tag}: free and waiting {p}; {((how.stdout + how.stderr).strip().splitlines() or ['no output'])[-1][:200]}")
            if r and P.row_of(run["prefix"])[0] == "running": st["running"] = run      # the store shows an end some minutes late: the next pass reads it
        if not dry: P.save("state.json", st)
        return 0
    p = places()
    if not p or p[0] < FREE or p[1]: print(f"NO-PLACE: free and waiting {p}, needs {FREE} free and none waiting"); return 0
    if busy(now): print(busy(now)); return 0
    if now - st.get("at", 0) < EVERY or P.picker_closed(): print("NOT-YET"); return 0
    P.git("fetch", "-q", "origin", "main"); tip = P.git("rev-parse", "origin/main").strip()
    if st.get("tip") and not merges(st["tip"], tip): print(f"SAME-CODE: nothing under backend/ since {st['tip'][:10]}"); return 0
    n = st.get("n", 0); prefix = "mo" + P.next_stem(n)[2:]; unit = f"optional-run-{prefix}-{now}"
    print(f"{'WOULD-' if dry else ''}LAUNCH {prefix} at {tip[:10]}, {p[0]} free")
    if dry: print("\n".join(step(c) for c in CRATES)); return 0
    st.update(running={"prefix": prefix, "tip": tip, "at": now, "unit": unit}, n=n + 1, at=now, tip=tip); P.save("state.json", st)      # before the call: never twice
    out = os.path.join(P.STATE, prefix + ".out")
    subprocess.run(["systemd-run", "--user", "--collect", "--quiet", f"--unit={unit}", f"--setenv=SLOTPICK_TAGHINT={prefix} optional", "--setenv=SLOTPICK_DB=1", "--setenv=L6_ENV_U=1",
                    "-p", "StandardOutput=append:" + out, "-p", "StandardError=append:" + out, "bash", P.ROWS, prefix, tip, *[step(c) for c in CRATES]], stdin=subprocess.DEVNULL, timeout=60)
    P.log("runs.log", f"LAUNCH {prefix} {tip} {p[0]} free")
    return 0


if __name__ == "__main__":
    sys.exit(tick("--dry" in sys.argv) if sys.argv[1:2] == ["tick"] else (print(__doc__), 2)[1])
