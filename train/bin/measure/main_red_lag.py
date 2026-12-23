#!/usr/bin/env python3
"""main_red_lag.py [HOURS]: how long main was red, and how soon each new red was seen and cleared (optimiser, 24 Dec 2026).

Reads the main tip check's record on the fleet box (read-only): /var/tmp/lane-nine/tipcheck/runs.jsonl (one line per check:
tip, class, verdict with utc=) and red.log (the reds each RED check named). For each red label new at a check (absent at
the check before), the offending merge lies among the first-parent main commits between the two checks: the lag is
bounded by (caught - newest of them) to (caught - oldest of them). Cleared is the first later check whose reds lack it.
Also prints the hours main's chat tests were red (a RED check naming chat-test(...) until the next check).
In plain English: when main broke, how long until a check noticed, and how long until it was fixed.
Env for tests: MRL_RUNS, MRL_REDLOG, MRL_GIT (a clone; default /home/reviewer/src/sample_project6), MRL_NOW."""
import calendar, json, os, re, subprocess, sys, time
H = float(sys.argv[1]) if len(sys.argv) > 1 else 24
RUNS = os.environ.get("MRL_RUNS", "/var/tmp/lane-nine/tipcheck/runs.jsonl")
REDLOG = os.environ.get("MRL_REDLOG", "/var/tmp/lane-nine/tipcheck/red.log")
GIT = os.environ.get("MRL_GIT", "/home/reviewer/src/sample_project6")
NOW = float(os.environ.get("MRL_NOW") or time.time()); T0 = NOW - H * 3600
ep = lambda s: calendar.timegm(time.strptime(s, "%Y-%m-%dT%H:%M:%SZ"))
hm = lambda t: time.strftime("%d %H:%MZ", time.gmtime(t))

def names(s):
    out = set()
    for a, b in re.findall(r"(\w[\w\-]*)\(([^)]*)\)", s):
        out |= {a + ":" + f.strip() for f in b.split(",") if f.strip()}
    out |= set(re.findall(r"(?:^|\s)(clippy-workspace|share-cap[\w\-]*)(?=\s|$)", s))
    return out

red = {}
for l in open(REDLOG):
    m = re.search(r"tip=([0-9a-f]{40}) utc=\S+Z reds:(.*?) secs=", l)
    if m: red[m.group(1)] = names(m.group(2))
checks = []
for l in open(RUNS):
    try: d = json.loads(l)
    except ValueError: continue
    m = re.search(r"utc=(\S+Z)", d.get("verdict", ""))
    if d.get("mode") == "main" and m:
        v = re.search(r"reds:(.*?)(?: secs=|$)", d.get("verdict", ""))
        rs = (names(v.group(1)) if v else set()) | red.get(d["tip"], set()) if d.get("class") == "RED" else set()
        checks.append((ep(m.group(1)), d["tip"], d.get("class"), rs))
checks.sort()
def git(*a): return subprocess.run(["git", "-C", GIT] + list(a), capture_output=True, text=True).stdout
w = [c for c in checks if c[0] >= T0]
print(f"MAIN RED LAG {hm(T0)} -> {hm(NOW)} ({H:g} h): {len(w)} main tip checks, classes {dict((k, sum(1 for c in w if c[2] == k)) for k in sorted({c[2] for c in w}, key=str))}")
chat_h = 0.0
for i, c in enumerate(checks):
    end = checks[i + 1][0] if i + 1 < len(checks) else NOW
    if any(x.startswith("chat-test:") for x in c[3]): chat_h += max(0, min(end, NOW) - max(c[0], T0))
print(f"   main chat tests red: {chat_h / 3600:.1f} h of {H:g}")
for i, (e, tip, cl, reds) in enumerate(checks):
    if e < T0 or i == 0: continue
    for r in sorted(reds - checks[i - 1][3]):
        rng = git("rev-list", "--first-parent", f"{checks[i - 1][1]}..{tip}").split()
        ts = [int(x) for x in (git("log", "-1", "--format=%ct", s).strip() for s in rng) if x]
        clr = next((c[0] for c in checks[i + 1:] if r not in c[3]), None)
        lag = f"lag {(e - max(ts)) / 60:.0f}-{(e - min(ts)) / 60:.0f} min among {len(ts)} merges" if ts else "lag unknown (no range)"
        print(f"   {r:64s} caught {hm(e)} @{tip[:8]} | {lag} | cleared " + (f"{hm(clr)} ({(clr - e) / 60:.0f} min after caught)" if clr else "NOT YET"))
