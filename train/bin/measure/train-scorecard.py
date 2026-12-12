#!/usr/bin/env python3
"""train-scorecard.py [hours=1]: one read-only pass over the whole build train, stage by stage.

The goal it scores: the most PRs merged, as fast as possible, for the fewest build-train hours per PR.
Reads ~/train-v3/state.db (read-only), GitHub (gh), the signer's timer log and the rr switch files. Changes nothing.
Sections: 1 merges and hours per merge; 2 a merged PR's journey by stage; 3 rows launched (per head, replaced heads,
drafts, moved checks that leaked back); 4 ready PRs and what each waits on; 5 machine use (slots and cores busy, what the
hours went on, idle while PRs wait, disk); 6 switches.
"""
import calendar, collections, json, os, re, sqlite3, subprocess, sys, time

W = float(sys.argv[1]) if len(sys.argv) > 1 else 1.0
now = time.time(); T0 = now - W * 3600
REPO = "ExampleOrg/sample_project"; RR = "/var/tmp/example-lane/rr"; BASES = ("main", "integration/ExampleOrg-agents")
MOVED = re.compile(r"T:(clippy-|b-clippy|union-|check-vector-security-suites|check-bin-target-tests|governance-safety-battery|"
                   r"check-sampleci-package-manifest|check-retrieval-eval|check-full-surface|check-share-cap-guard|"
                   r"check-vector-wire|milvus-pymilvus|test-sampleci-memory-dropin)")


def gh(*a):
    return subprocess.run(["gh", *a], capture_output=True, text=True, timeout=180).stdout


def ts(s):
    return calendar.timegm(time.strptime(s[:19], "%Y-%m-%dT%H:%M:%S")) if s else 0


def iso(t):
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(t))


c = sqlite3.connect("file:" + os.path.expanduser("~/train-v3/state.db") + "?mode=ro", uri=True)
print(f"TRAIN SCORECARD {iso(now)} window {W:g} h")

# 1 merges, and build hours per merge
merged = []
for b in BASES:
    merged += [dict(p, base=b) for p in json.loads(gh("pr", "list", "-R", REPO, "--state", "merged", "--base", b, "--search",
                                                    f"merged:>={iso(T0)}", "--json", "number,mergedAt,headRefOid", "--limit", "100") or "[]")]
rowh = c.execute("select sum(coalesce(secs, ? - coalesce(started_at, launched_at))) from rows where launched_at>=? and coalesce(started_at,0)>0",
                 (now, T0)).fetchone()[0] or 0
nm = len(merged)
print(f"1 MERGES: {nm} ({sum(1 for p in merged if p['base']=='main')} main, {sum(1 for p in merged if p['base']!='main')} int) = {nm/W:.1f}/h;"
      f" build-hours used {rowh/3600:.1f}; per merge {rowh/3600/nm:.1f}" if nm else f"1 MERGES: 0; build-hours used {rowh/3600:.1f}")

# 2 the journey of each merged PR, by stage (minutes)
if merged:
    print("2 JOURNEY (min): PR | start->first row | waiting for a slot | first start->last row end | last end->signed | signed->merged | total")
for p in sorted(merged, key=lambda x: x["mergedAt"])[-12:]:
    H = p["headRefOid"]; m = ts(p["mergedAt"])
    raw = gh("api", f"repos/{REPO}/issues/{p['number']}/timeline", "--paginate", "-q", '.[]|select(.event=="ready_for_review")|.created_at')
    ready = max([ts(x) for x in raw.split() if x] or [0])
    push = ts(gh("api", f"repos/{REPO}/commits/{H}", "-q", ".commit.committer.date").strip())
    rows = c.execute("select launched_at, started_at, ended_at from rows where sha=?", (H,)).fetchall()
    fl = min([r[0] for r in rows if r[0]] or [0]); fs = min([r[1] for r in rows if r[1]] or [0]); le = max([r[2] for r in rows if r[2]] or [0])
    rc = "/var/tmp/example-lane/gated-ok/" + H; sg = os.path.getmtime(rc) if os.path.exists(rc) else 0
    st = max(push, ready); f = lambda a, b: f"{(b-a)/60:5.0f}" if a and b else "    ?"
    print(f"   #{p['number']} {p['base'][:4]} rows {len(rows):2d} | {f(st, fl)} | {f(fl, fs)} | {f(fs, le)} | {f(le, sg)} | {f(sg, m)} | {f(st, m)}")

# 2b how long the train takes to PLACE a head's rows, against the longest single row (wall time should be the row, not the spread)
sp = []
for p in merged:
    r = list(c.execute("select launched_at, ended_at, secs from rows where sha=? and launched_at>=?", (p["headRefOid"], now - 8 * 3600)))
    if len(r) >= 2:
        fl = min(x[0] for x in r); sp.append(((max(x[0] for x in r) - fl) / 60, (max((x[1] or 0) for x in r) - fl) / 60, max((x[2] or 0) for x in r) / 60))
if sp:
    med = lambda i: sorted(x[i] for x in sp)[len(sp) // 2]
    print(f"   LAUNCH SPREAD (n={len(sp)}): first->last row launched median {med(0):.0f} min; first launch->last end {med(1):.0f} min; longest single row {med(2):.0f} min")

# 3 rows launched in the window
O = json.loads(gh("pr", "list", "-R", REPO, "--state", "open", "--limit", "500", "--json", "number,isDraft,baseRefName,headRefOid") or "[]")
draft = {p["number"]: p["isDraft"] for p in O}; head = {p["number"]: p["headRefOid"] for p in O}
cls = collections.Counter(); clsh = collections.Counter(); perhead = collections.Counter(); leak = collections.Counter(); kinds = collections.Counter()
for tag, kind, pr, sha, steps, secs, la, state in c.execute(
        "select tag,kind,pr,sha,steps,coalesce(secs,0),launched_at,state from rows where launched_at>=?", (T0,)):
    kinds[kind] += 1
    k = ("no PR" if not pr else "closed or merged PR" if pr not in draft else "replaced head" if head[pr] != sha
         else "draft" if draft[pr] else "ready")
    cls[k] += 1; clsh[k] += secs or (now - la if state == "running" else 0)
    if pr: perhead[(pr, sha)] += 1
    if not re.match(r"cr|l6bt|l6cl", tag):
        for s in json.loads(steps or "[]"):
            if MOVED.search(s[1]): leak[s[1][:38]] += 1
n = sum(cls.values())
print(f"3 ROWS: {n} launched, kinds {dict(kinds)}; per head {n/max(len(perhead),1):.1f} (max {max(perhead.values() or [0])});"
      f" heads with more than 2 rows: {sum(1 for v in perhead.values() if v > 2)}")
print("   by PR state: " + "; ".join(f"{k} {cls[k]} rows {clsh[k]/3600:.1f} h" for k in cls))
print("   moved checks that still ran per PR: " + (", ".join(f"{k} x{v}" for k, v in leak.most_common(8)) or "none"))

# 4 ready PRs and what they wait on (the signer's last finished round)
ready_prs = [p for p in O if not p["isDraft"]]
onbase = [p for p in ready_prs if p["baseRefName"] in BASES]
norow = [p["number"] for p in onbase if not c.execute("select 1 from rows where sha=? limit 1", (p["headRefOid"],)).fetchone()]
print(f"4 READY: {len(ready_prs)} ready of {len(O)} open ({len(onbase)} on main or int, {len(ready_prs)-len(onbase)} stacked);"
      f" with no row at the current head: {len(norow)} {norow[:10]}")
try:
    L = open("/var/tmp/lane-nine/autosign-timer.log", errors="replace").read().splitlines()[-40000:]
    idx = [i for i, l in enumerate(L) if re.match(r"== round \d+ done", l)]
    cur = None; res = {}
    for l in L[idx[-2] + 1:idx[-1]]:
        m = re.match(r"#(\d+) ([0-9a-f]{8}) base=(\S+) (SIGN|REFUSE)(.*)", l)
        if m: cur = (m.group(1), m.group(3)[:4], m.group(4), m.group(5)); res[cur] = []; continue
        if cur and re.match(r"\s+[A-Z]: ", l): res[cur].append(l.strip())
    for b in ("main", "inte"):
        ks = [k for k in res if k[1] == b]; sg = [k for k in ks if k[2] == "SIGN"]
        conf = [k[0] for k in sg if "CONFLICT" in k[3]]
        d = collections.Counter()
        for k in ks:
            for r in set(re.sub(r"#?\d{4,}|[0-9a-f]{8,}|\(.*", "", x)[:70] for x in res[k]): d[r] += 1
        print(f"   signer {L[idx[-1]]} | {b}: {len(sg)} signed of {len(ks)}; signed but conflicting: {conf}")
        for r, v in d.most_common(6): print(f"      {v:3d} {r}")
except Exception as e:
    print("   signer log unreadable:", e)

# 4b ready PRs refused only for rows that never ran, with nothing running or queued for them (a launcher gap)
try:
    lastr = {}; cur = None; why = []
    for l in L + ["#0 00000000 base=x SIGN"]:
        m = re.match(r"#(\d+) ([0-9a-f]{8}) base=(\S+) (SIGN|REFUSE)", l)
        if m:
            if cur and (cur not in lastr or not all(w.startswith("S: unchanged") for w in why)): lastr[cur] = why
            cur = (int(m.group(1)), m.group(2), m.group(4))
            if cur[2] == "SIGN": lastr.pop(cur[:2], None); cur = None   # signed since: not a gap
            else: cur = cur[:2]
            why = []; continue
        if cur and re.match(r"\s+[A-Z]: ", l): why.append(l.strip())
    NEED = re.compile(r"no green step at this head|NOT-RUN|no rc-0 step|CI NONE|needs a green|FEATURE-GATE|cargo blocked|no job log")
    stall = []
    for p in onbase:
        w = [x for x in lastr.get((p["number"], p["headRefOid"][:8]), []) if not x.startswith("S:")]
        live = c.execute("select count(*) from rows where sha=? and state in ('running','queued','waiting')", (p["headRefOid"],)).fetchone()[0]
        if w and not live and all(NEED.search(x) for x in w if re.match(r"[RTGAC]: ", x)): stall.append(p["number"])
    print(f"   LAUNCHER GAP: {len(stall)} ready PRs refused only for rows that never ran, nothing running for them: {stall}")
except Exception as e:
    print("   launcher-gap read failed:", e)

# 5 machine use: is the build machine working, and on what (Captain 12 Dec: "make sure the build train end to end includes the build machine usage")
CORES = int(os.environ.get("TRAIN_CORES", "96")); SLOTS = int(os.environ.get("TRAIN_SLOTS", "32")); HOST = os.environ.get("TRAIN_HOST", "worker_b")
def samples(t0, t1):
    return [(t, json.loads(d)) for t, d in c.execute("select t, data from events where kind='host.sample' and subject=? and t between ? and ? order by t", (HOST, t0, t1))]
S = samples(T0, now); P = samples(T0 - W * 3600, T0)
run = c.execute("select count(*) from rows where state='running'").fetchone()[0]
q = c.execute("select count(*), min(coalesce(queued_at, launched_at)) from rows where state in ('queued','waiting')").fetchone()
w = sorted((s - qd) / 60 for s, qd in c.execute("select started_at, coalesce(queued_at, launched_at) from rows where started_at>=?", (T0,)) if s and qd and s >= qd)
print(f"5 MACHINE {HOST} ({CORES} cores, {SLOTS} slots): running now {run}, queued {q[0]}" + (f" (oldest {int((now-q[1])/60)} min)" if q[0] and q[1] else "")
      + (f"; wait for a slot: median {w[len(w)//2]:.0f} min, p90 {w[int(len(w)*.9)]:.0f} min" if w else ""))
if S:
    rr_ = [x["running"] for _, x in S]; ld = [x["load1"] for _, x in S]; avg = sum(rr_) / len(rr_)
    prev = (f"; previous window avg {sum(x['running'] for _, x in P)/len(P):.0f} rows, load {sum(x['load1'] for _, x in P)/len(P):.0f}" if P else "")
    print(f"   rows running: avg {avg:.0f}, min {min(rr_)}, max {max(rr_)} = {100*avg/SLOTS:.0f}% of slots; load avg {sum(ld)/len(ld):.0f}, max {max(ld):.0f} = {100*sum(ld)/len(ld)/CORES:.0f}% of cores{prev}")
    idle = sum(1 for r in rr_ if r < SLOTS / 4)
    print(f"   under a quarter of the slots busy for {100*idle/len(rr_):.0f}% of the window")
    d0, d1 = S[0][1]["disk_free_gb"], S[-1][1]["disk_free_gb"]; rate = (d0 - d1) / max((S[-1][0] - S[0][0]) / 3600, 0.01)
    print(f"   disk free {d1:.0f} GB, change {-rate:+.0f} GB/h" + (f", {max(d1-800,0)/rate:.0f} h to 800 GB (observer 12 Dec: clean idle targets under 800)" if rate > 1 else ""))
# what the machine's hours went on: row wall-hours and CPU core-hours, by purpose
use = collections.Counter(); cpu = collections.Counter()
cpul = dict(c.execute("select tag, max(cpu_s) from row_cpu_last where t>=? group by tag", (T0 - 6 * 3600,)))
cpul.update(dict(c.execute("select tag, max(cpu_s) from row_cpu group by tag")))
for tag, pr, sha, sa, ea, state in c.execute("select tag, pr, sha, started_at, ended_at, state from rows where coalesce(ended_at, ?) >= ? and started_at is not null and started_at <= ?", (now, T0, now)):
    k = ("scheduled or cut run" if re.match(r"(gated)?cr", tag) else "no PR (lane compile checks, other)" if not pr else "merged or closed PR" if pr not in draft
         else "replaced head" if head[pr] != sha else "draft PR" if draft[pr] else "ready PR")
    span = max(min(ea or now, now) - max(sa, T0), 0); full = max((ea or now) - sa, 1)
    use[k] += span; cpu[k] += cpul.get(tag, 0) * span / full
tw = sum(use.values()) or 1; tc = sum(cpu.values())
print(f"   machine time in the window: {tw/3600:.1f} row-hours of {SLOTS*W:.0f} slot-hours ({100*tw/3600/(SLOTS*W):.0f}%); CPU {tc/3600:.0f} of {CORES*W:.0f} core-hours ({100*tc/3600/(CORES*W):.0f}%)")
print("   by purpose: " + "; ".join(f"{k} {v/3600:.1f} row-h ({100*v/tw:.0f}%), {cpu[k]/3600:.0f} core-h" for k, v in use.most_common()))
try:
    if S and avg < SLOTS / 2 and stall: print(f"   IDLE WHILE PRs WAIT: {SLOTS-avg:.0f} slots free on average with {len(stall)} ready PRs waiting for rows nothing has launched")
except NameError:
    pass

# 6 switches and loops
sw = ["CI-OFF", "CLIPPY-AT-CUT", "COVER-ONE-ROW", "GATES34-SCHEDULED", "GATESC-SCHEDULED", "UNION-STEPS-OFF", "STRIP-AT-CUT-OFF",
      "AUTO-ONE-OFF", "UNION-SKIP-OFF", "UNION-SKIP-INT-OFF", "KEPT-WT-OFF", "HOLD-ALL", "HOLD-MAIN", "HOLD-INTEGRATION"]
print("6 SWITCHES present: " + " ".join(s for s in sw if os.path.exists(f"{RR}/{s}")))
ps = subprocess.run(["ps", "-eo", "args"], capture_output=True, text=True).stdout
print("   loops: main merge " + ("UP" if "automerge-loop2.sh" in ps else "DOWN") + "; int merge " + ("UP" if "automerge-loop-l9.sh" in ps else ("idle, queue empty (the signer round restarts it)" if not open(f"{RR}/automerge-queue-int.txt").read().strip() else "DOWN WITH A QUEUE"))
      + "; signer timer " + ("UP" if "autosign-timer" in ps else "DOWN") + "; int stop marker " + ("PRESENT" if os.path.exists("/var/tmp/lane-nine/AMRUN-STOPPED") else "absent"))
