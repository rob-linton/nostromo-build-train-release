#!/usr/bin/env python3
"""train-scorecard.py [hours=1]: one read-only pass over the whole build train, stage by stage.

The goal it scores: the most PRs merged, as fast as possible, for the fewest build-train hours per PR.
Reads ~/train-v3/state.db (read-only), GitHub (gh), the signer's timer log and the rr switch files. Changes nothing.
Sections: 1 merges and hours per merge; 2 a merged PR's journey by stage; 3 rows launched (per head, replaced heads,
drafts, moved checks that leaked back); 4 ready PRs and what each waits on; 5 machine use (slots and cores busy, what the
hours went on, idle while PRs wait, disk); 6 switches; 7 outside authors (arm, rows, stranded heads); 8 the watchdog's
alerts and failed units; 9 holds and merge refusals; 10 the scheduled run; 11 supply (drafts, stacked, conflicting), row
faults and signer rounds.
"""
import calendar, collections, json, os, re, sqlite3, subprocess, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import host_busy

W = float(sys.argv[1]) if len(sys.argv) > 1 else 1.0
now = time.time(); T0 = now - W * 3600
REPO = "ExampleOrg/sample_project"; RR = "/var/tmp/example-lane/rr"; BASES = ("main", "integration/ExampleOrg-agents")
# check-share-cap-guard is not here: it stays per PR (observer 15 Dec 2026, about 07:26Z; L6 measured 5 to 18 s a run, triggered only
# by changes to the crates that decide access), so a run of it is not a moved check leaking back.
MOVED = re.compile(r"T:(clippy-|b-clippy|union-|check-vector-security-suites|check-bin-target-tests|governance-safety-battery|"
                   r"check-sampleci-package-manifest|check-retrieval-eval|check-full-surface|"
                   r"check-vector-wire|milvus-pymilvus|test-sampleci-memory-dropin)")


def gh(*a):
    return subprocess.run(["gh", *a], capture_output=True, text=True, timeout=180).stdout


def ts(s):
    return calendar.timegm(time.strptime(s[:19], "%Y-%m-%dT%H:%M:%S")) if s else 0


def iso(t):
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(t))


c = sqlite3.connect("file:" + os.path.expanduser("~/train-v3/state.db") + "?mode=ro", uri=True)
# 25 Dec 2026 (lane 6): a row in rr/void-rows.txt that never ended is not waiting for anything; its log has no end line, so the store keeps
# it "queued" for ever, and it would also hide a launcher gap at its head. Left out of every count below by a view in this connection only.
try:
    _void = {l.split()[0] for l in open(os.environ.get("SC_VOID", "/var/tmp/example-lane/rr/void-rows.txt"), errors="replace") if l.strip() and not l.startswith("#")}
except OSError:
    _void = set()
c.execute("create temp table void_tags(tag text primary key)"); c.executemany("insert or ignore into void_tags values (?)", [(t,) for t in _void])
c.execute("create temp view rows as select * from main.rows where not (state in ('queued','waiting') and tag in (select tag from void_tags))")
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

# 2a the ramp signal (15 Dec 2026): ready or last commit -> merged, 3 h, over EVERY merge on main or int. The list above stops at 12, and
# three hourly lists read together left out the busy hours' other merges (24 Dec: 42 min from the lists, 48 over all 53).
try:
    d3 = json.loads(gh("api", "graphql", "-f", "q=" + f"repo:{REPO} is:pr is:merged merged:>={iso(now - 3 * 3600)}", "-f", "query=query($q:String!)"
        "{search(query:$q,type:ISSUE,first:100){issueCount nodes{... on PullRequest{mergedAt baseRefName timelineItems(itemTypes:"
        "[READY_FOR_REVIEW_EVENT],last:1){nodes{... on ReadyForReviewEvent{createdAt}}} commits(last:1){nodes{commit{committedDate}}}}}}}"))["data"]["search"]
    tm = sorted((ts(n["mergedAt"]) - max([ts(x["createdAt"]) for x in n["timelineItems"]["nodes"]] + [ts(x["commit"]["committedDate"]) for x in n["commits"]["nodes"]])) / 60
                for n in d3["nodes"] if n.get("baseRefName") in BASES and n["commits"]["nodes"])
    if tm:
        m3 = (tm[(len(tm) - 1) // 2] + tm[len(tm) // 2]) / 2
        print(f"   TIME TO MERGE, 3 h, all {len(tm)} merges: median {m3:.0f} min, p90 {tm[int(0.9 * (len(tm) - 1))]:.0f}"
              + (" = OVER the 45 min ramp line" if m3 > 45 else "") + (f" (first 100 of {d3['issueCount']} only)" if d3["issueCount"] > 100 else ""))
except (ValueError, KeyError, TypeError, IndexError):
    print("   TIME TO MERGE, 3 h: not read (GitHub)")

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
O = json.loads(gh("pr", "list", "-R", REPO, "--state", "open", "--limit", "500", "--json", "number,isDraft,baseRefName,headRefOid,mergeable") or "[]")
draft = {p["number"]: p["isDraft"] for p in O}; head = {p["number"]: p["headRefOid"] for p in O}
mhead = {p["number"]: p["headRefOid"] for p in merged}
KEPT = set()
try:
    for _l in open(f"{RR}/auto-one.log", errors="replace"):
        _m = re.search(r"WHY #(\d+) ([0-9a-f]{8}) .*kept per PR: ([^;]*)", _l)
        if _m:
            for _g in re.findall(r"scripts/([\w.-]+?)\.(?:sh|py)\b", _m.group(3)): KEPT.add((int(_m.group(1)), _m.group(2), _g))
except OSError:
    pass
cls = collections.Counter(); clsh = collections.Counter(); perhead = collections.Counter(); leak = collections.Counter(); kept = collections.Counter(); kinds = collections.Counter()
for tag, kind, pr, sha, steps, secs, la, state in c.execute(
        "select tag,kind,pr,sha,steps,coalesce(secs,0),launched_at,state from rows where launched_at>=?", (T0,)):
    kinds[kind] += 1
    # a row at the head that merged in the window was the merge's own evidence: count it with ready rows (13 Dec)
    k = ("no PR" if not pr else "ready" if mhead.get(pr) == sha else "closed or merged PR" if pr not in draft
         else "replaced head" if head[pr] != sha else "draft" if draft[pr] else "ready")
    cls[k] += 1; clsh[k] += secs or (now - la if state == "running" else 0)
    if pr: perhead[(pr, sha)] += 1
    if not re.match(r"cr|l6bt|l6cl", tag):
        for s in json.loads(steps or "[]"):
            if MOVED.search(s[1]):
                # 14 Dec 2026: a moved check the signer still requires at this head (its cut3_kept rule, e.g.
                # check-share-cap-guard on an acl edit) is kept on purpose: auto-one's plan line in rr/auto-one.log says
                # "WHY #<PR> <head8> ... kept per PR: scripts/<gate>". Count it apart, not as a leak.
                g = re.sub(r"^T:", "", s[1]).split("[")[0].split()[0]
                (kept if (pr, (sha or "")[:8], g) in KEPT else leak)[s[1][:38]] += 1
n = sum(cls.values())
print(f"3 ROWS: {n} launched, kinds {dict(kinds)}; per head {n/max(len(perhead),1):.1f} (max {max(perhead.values() or [0])});"
      f" heads with more than 2 rows: {sum(1 for v in perhead.values() if v > 2)}")
print("   by PR state: " + "; ".join(f"{k} {cls[k]} rows {clsh[k]/3600:.1f} h" for k in cls))
print("   moved checks that still ran per PR: " + (", ".join(f"{k} x{v}" for k, v in leak.most_common(8)) or "none")
      + ("; kept per PR by the signer's rule (not a leak): " + ", ".join(f"{k} x{v}" for k, v in kept.most_common(8)) if kept else ""))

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
        # the review queue: refused PRs whose ONLY refusal kind is V (no L9 review verdict). A V beside rows not yet green is
        # not a review wait: L9 reads once the rows are in (the observer, 20 Dec 2026: "20 of 38" misled; V only was 0)
        # "S: unchanged since its refusal" is the signer's skip note (the verdict is carried), not a refusal of its own
        vonly = [k[0] for k in ks if k[2] == "REFUSE" and res[k] and {x.split(":", 1)[0] for x in res[k]} - {"S"} == {"V"}]
        print(f"   signer {L[idx[-1]]} | {b}: {len(sg)} signed of {len(ks)}; signed but conflicting: {conf}; "
              f"waiting on the L9 review ALONE (V only): {len(vonly)} {vonly[:8]}")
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
    NEED = re.compile(r"no green step at this head|no green gate row|NOT-RUN|no rc-0 step|CI NONE|needs a green|FEATURE-GATE|cargo blocked|no job log|not a finished arm")
    stall = []
    # 14 Dec: a launch held by slotpick before it queues has no row yet but is alive in the waiter list (#86652 and the
    # int-red fix #86672 were named as gaps while their launchers waited 25 min under LOAD-HOLD): a waiter is not a gap
    try:
        wpr = {int(x) for l in open(os.path.join(RR, "slotpick-waiters.tsv"), errors="replace") for x in re.findall(r"#(\d{4,6})\b", l.split("\t")[0])}
    except OSError:
        wpr = set()
    for p in onbase:
        if p["number"] in wpr: continue
        w = [x for x in lastr.get((p["number"], p["headRefOid"][:8]), []) if not x.startswith("S:")]
        live = c.execute("select count(*) from rows where sha=? and state in ('running','queued','waiting')", (p["headRefOid"],)).fetchone()[0]
        # 17 Dec (observer, L6's read of the live reasons): a gap is a PR whose EVERY reason is a row that never ran. Any
        # other kind disqualifies it: V: (no review verdict), B: (merge bar), A: (an arm, its own loop), and a gate that
        # waits on evidence not yet committed. Before, a V:-only refusal counted (nothing to test = all() of nothing) and
        # an A: "rc=NOT-RUN" matched NEED: 8 of 8 relays on 16-17 Dec were not missing rows.
        if w and not live and all(re.match(r"[RTGC]: ", x) and NEED.search(x) and "evidence" not in x for x in w): stall.append(p["number"])
    conf_ = {p["number"] for p in onbase if p.get("mergeable") == "CONFLICTING"}
    waitreb = [n for n in stall if n in conf_]; stall = [n for n in stall if n not in conf_]
    print(f"   LAUNCHER GAP: {len(stall)} ready PRs refused only for rows that never ran, nothing running for them: {stall}")
    print(f"   WAITING ON A REBASE (conflicting, so the launcher places nothing): {len(waitreb)} {waitreb}")
except Exception as e:
    print("   launcher-gap read failed:", e)

# 4c ready PRs on main or int that have sat on the same signer verdict for over 3 h with nothing running: someone must act
try:
    stuck = []
    for p in onbase:
        h8 = p["headRefOid"][:8]
        r = c.execute("select verdict,flags,classes,note,changed_at from signer_last where pr=? and head=?", (str(p["number"]), h8)).fetchone() \
            or c.execute("select verdict,flags,classes,note,changed_at from signer_last where pr=? and head=?", (p["number"], h8)).fetchone()
        if not r: continue
        live = c.execute("select count(*) from rows where sha=? and state in ('running','queued','waiting')", (p["headRefOid"],)).fetchone()[0]
        age = (time.time() - float(r[4])) / 3600
        if live or age < 3: continue
        if r[0] == "SIGN" and "QUEUED" in (r[1] or "") and "NOT-QUEUED" not in (r[1] or "") and p.get("mergeable") != "CONFLICTING": continue
        what = "signed, not merged" if r[0] == "SIGN" else "refused " + "".join(json.loads(r[2] or "[]"))
        if p.get("mergeable") == "CONFLICTING": what += ", conflicting"
        stuck.append((age, f"#{p['number']} {p['baseRefName'][:4]} {age:.0f} h {what}"))
    stuck.sort(reverse=True)
    print(f"   STUCK OVER 3 h (ready, same verdict, nothing running): {len(stuck)}" + ("" if not stuck else ": " + "; ".join(x[1] for x in stuck)))
except Exception as e:
    print("   stuck read failed:", e)

# 5 machine use: is the build machine working, and on what (Captain 12 Dec: "make sure the build train end to end includes the build machine usage")
HOST = os.environ.get("TRAIN_HOST", "worker_b")
def host_cores(conn, host, default=48):
    """The core count the host itself last reported (rowscan's HOST line, kept by evlog in kv), or default (21 Dec 2026: was a fixed 48)."""
    try:
        r = conn.execute("select value from kv where key=?", ("host.cores." + host,)).fetchone()
        n = int(r[0]) if r else 0
    except (sqlite3.Error, ValueError, TypeError):
        n = 0
    return n if n > 0 else default
CORES = int(os.environ.get("TRAIN_CORES") or host_cores(c, HOST))
def kept_slot_count(retired_text, total=64):
    """Pure. worker_b's 64 slot names (32 until 24 Dec 2026) less the ones rr/SLOTS-RETIRED names (L6 moves it: 16, 24, 20 on 15 Dec)."""
    return total - len(set(re.sub(r"#.*", "", retired_text or "").split()))
try:
    _rt = open("/var/tmp/example-lane/rr/SLOTS-RETIRED").read()
except OSError:
    _rt = ""
SLOTS = int(os.environ.get("TRAIN_SLOTS") or kept_slot_count(_rt))  # TRAIN_SLOTS overrides; else read live
def samples(t0, t1):
    return [(t, json.loads(d)) for t, d in c.execute("select t, data from events where kind='host.sample' and subject=? and t between ? and ? order by t", (HOST, t0, t1))]
S = samples(T0, now); P = samples(T0 - W * 3600, T0)
run = c.execute("select count(*) from rows where state='running'").fetchone()[0]
q = c.execute("select count(*), min(coalesce(queued_at, launched_at)) from rows where state in ('queued','waiting')").fetchone()
w = sorted((s - qd) / 60 for s, qd in c.execute("select started_at, coalesce(queued_at, launched_at) from rows where started_at>=?", (T0,)) if s and qd and s >= qd)
print(f"5 MACHINE {HOST} ({CORES} cores, {SLOTS} slots): running now {run}, queued {q[0]}" + (f" (oldest {int((now-q[1])/60)} min)" if q[0] and q[1] else "")
      + (f"; wait for a slot: median {w[len(w)//2]:.0f} min, p90 {w[int(len(w)*.9)]:.0f} min" if w else "")
      # 23 Dec 2026: ~8.5% of rows waited over 10 min in a busy slot's own queue (02:15-19:10Z, 131 of 1,548), under the
      # p90, so median and p90 both read 0; the count and the longest are the ramp signal's figure
      + (f"; over 10 min: {sum(1 for x in w if x > 10)} of {len(w)} rows, longest {w[-1]:.0f} min" if w else ""))
if S:
    rr_ = [x["running"] for _, x in S]; ld = [x["load1"] for _, x in S]; avg = sum(rr_) / len(rr_)
    prev = (f"; previous window avg {sum(x['running'] for _, x in P)/len(P):.0f} rows, load {sum(x['load1'] for _, x in P)/len(P):.0f}" if P else "")
    print(f"   rows running: avg {avg:.0f}, min {min(rr_)}, max {max(rr_)} = {100*avg/SLOTS:.0f}% of slots; load avg {sum(ld)/len(ld):.0f}, max {max(ld):.0f} = {100*sum(ld)/len(ld)/CORES:.0f}% of cores{prev}")
    idle = sum(1 for r in rr_ if r < SLOTS / 4)
    print(f"   {host_busy.say(host_busy.busy(now, max(1, int(W * 60))))} (a free slot is not a free processor; over 28 to 31 server rows at once the rows finished an hour hardly grow, each row takes longer)")
    print(f"   under a quarter of the slots busy for {100*idle/len(rr_):.0f}% of the window")
    d0, d1 = S[0][1]["disk_free_gb"], S[-1][1]["disk_free_gb"]; rate = (d0 - d1) / max((S[-1][0] - S[0][0]) / 3600, 0.01)
    # the operator, 13 Dec 2026: "disk space should be under 50%" (the janitor's budget scope cleans idle warm targets above it);
    # the old line was the observer's 800 GB free of 12 Dec. Disk size in 10^9 bytes: TRAIN_DISK_GB (worker_b since 16 Dec: 3973 GiB = 4265 GB, as the janitor reads it).
    DISK = float(os.environ.get("TRAIN_DISK_GB", "4265")); half = DISK / 2; used = 100 * (DISK - d1) / DISK
    print(f"   disk free {d1:.0f} GB ({used:.0f}% used), change {-rate:+.0f} GB/h" + (f", {max(d1-half,0)/rate:.1f} h to 50% used (operator 13 Dec; the janitor cleans idle targets over it)" if rate > 1 else ""))
# what the machine's hours went on: row wall-hours and CPU core-hours, by purpose
use = collections.Counter(); cpu = collections.Counter()
cpul = dict(c.execute("select tag, max(cpu_s) from row_cpu_last where t>=? group by tag", (T0 - 6 * 3600,)))
cpul.update(dict(c.execute("select tag, max(cpu_s) from row_cpu group by tag")))
# a pre-push row carries no PR (the headgate refuses a PR number whose live head is not the row's sha), so join by sha:
# a row whose sha is an open PR's head, or a head merged in the window, belongs to that PR
sha2pr = {v: k for k, v in head.items()}; sha2pr.update({p["headRefOid"]: p["number"] for p in merged})
joined = 0
for tag, pr, sha, sa, ea, state in c.execute("select tag, pr, sha, started_at, ended_at, state from rows where coalesce(ended_at, ?) >= ? and started_at is not null and started_at <= ?", (now, T0, now)):
    if not pr and sha in sha2pr: pr = sha2pr[sha]; joined += 1
    k = ("scheduled or cut run" if re.match(r"(gated)?cr", tag) else "no PR (pre-push proofs at local commits, other)" if not pr
         else "ready PR, since merged at this head" if mhead.get(pr) == sha else "merged or closed PR, other head" if pr not in draft
         else "replaced head" if head[pr] != sha else "draft PR" if draft[pr] else "ready PR")
    span = max(min(ea or now, now) - max(sa, T0), 0); full = max((ea or now) - sa, 1)
    use[k] += span; cpu[k] += cpul.get(tag, 0) * span / full
tw = sum(use.values()) or 1; tc = sum(cpu.values())
print(f"   machine time in the window: {tw/3600:.1f} row-hours of {SLOTS*W:.0f} slot-hours ({100*tw/3600/(SLOTS*W):.0f}%); CPU {tc/3600:.0f} of {CORES*W:.0f} core-hours ({100*tc/3600/(CORES*W):.0f}%)")
# observer 13 Dec 2026: the shared RAM PostgreSQL (127.0.0.12) and the nextest test processes of the API suites are load no row is
# charged for (13 Dec 12:00Z: the fire's rows recorded 30 core-h while load5 sat near 100), so core-hours per merge is a floor
print("   (uncharged load: the shared test PostgreSQL and API-suite test processes are in no row's CPU; read core-hours as a floor)")
print(f"   ({joined} row(s) with no PR number attributed to a PR by head sha)")
print("   by purpose: " + "; ".join(f"{k} {v/3600:.1f} row-h ({100*v/tw:.0f}%), {cpu[k]/3600:.0f} core-h" for k, v in use.most_common()))
# 13 Dec 2026, the XO's push-first ruling (12:33Z) and the observer: pre-push proof rows (no PR, at a commit that is no PR's head,
# old or new, not a scheduled cr* row) in the window, and inside them the train's OWN evidence rows (serial-tail evidence, smoke,
# measurements the XO or observer ordered) counted apart, so neither grows unseen. Evidence rows: a tag stem listed in
# rr/train-evidence-tags.txt (one stem per line, kept by lane 6 as it places them; absent file = none). Baseline 13 Dec
# 06:47-12:35Z: 5.0 row-h/h; after the ruling (12:35-16:05Z): 2.1 row-h/h.
try:
    allheads = set(h for (h,) in c.execute("select head from changes where head is not null"))
    allheads |= set(h for (h,) in c.execute("select new_head from head_moves")) | set(h for (h,) in c.execute("select old_head from head_moves"))
    evf = "/var/tmp/example-lane/rr/train-evidence-tags.txt"
    evs = [l.split()[0] for l in open(evf) if l.strip() and not l.startswith("#")] if os.path.exists(evf) else []
    pp = ev = mn = 0.0; ppn = evn = mnn = 0; onmain = {}      # 25 Dec 2026: a row at a commit already on main is not pre-push (17 of 24 were)
    def is_main(sha):
        if sha not in onmain:
            onmain[sha] = subprocess.run(["git", "-C", "/home/reviewer/src/sample_project6", "merge-base", "--is-ancestor", sha, "origin/main"], capture_output=True).returncode == 0
        return onmain[sha]
    for tag, sha, sa, ea in c.execute("select tag, sha, started_at, ended_at from rows where pr is null and started_at is not null and coalesce(ended_at, ?) >= ? and started_at <= ?", (now, T0, now)):
        if re.match(r"(gated)?cr", tag or "") or not sha or sha in allheads: continue
        span = max(min(ea or now, now) - max(sa, T0), 0)
        if any((tag or "").startswith(e) for e in evs): ev += span; evn += 1
        elif is_main(sha): mn += span; mnn += 1
        else: pp += span; ppn += 1
    print(f"   PRE-PUSH rows (push first, XO 13 Dec; exceptions a-d): {ppn} rows {pp/3600/W:.1f} row-h/h; at commits already on main (pair watch, measuring, tripwire proofs): {mnn} rows {mn/3600/W:.1f} row-h/h; train evidence (rr/train-evidence-tags.txt): {evn} rows {ev/3600/W:.1f} row-h/h")
except Exception as e:
    print(f"   PRE-PUSH rows: could not read ({e})")
# observer 14 Dec 2026 (~12:42 AEDT): the critical class's width, read every hour. A CRIT pick is a slotpick-answers.log line
# "<epoch> <hint> CRIT <slot>" (the hint may hold spaces). Route: main-base (its PR's base is main, from the store's changes),
# list (its PR on rr/crit-prs.txt), else self-marked (a launch script set SLOTPICK_CRIT=1 itself). 14 Dec 00:25-01:25Z, before
# the observer's ruling: 37 CRIT picks, of which 26 self-marked, and CRIT rows waited a median 27 min behind other CRIT rows.
try:
    crl = set(l.split()[0] for l in open(f"{RR}/crit-prs.txt") if l.strip() and l[0].isdigit()) if os.path.exists(f"{RR}/crit-prs.txt") else set()
    cbase = dict(c.execute("select pr, base from changes"))
    route = collections.Counter(); allpk = 0
    with open(f"{RR}/slotpick-answers.log", "rb") as fh:
        fh.seek(0, 2); fh.seek(max(0, fh.tell() - 64 * 1024 * 1024)); fh.readline()
        for raw in fh:
            p = raw.decode("utf-8", "replace").split()
            if len(p) < 3 or not p[0].isdigit() or int(p[0]) < T0 or p[-1].endswith(":") or p[-1] in ("PAUSED", "NONE"): continue
            allpk += 1
            if not (len(p) >= 4 and p[-2] == "CRIT"): continue
            m = re.search(r"(?<!\d)(1\d{4})(?!\d)", " ".join(p[1:-2])); pr = m.group(1) if m else None
            route["list" if pr in crl else "main-base" if pr and cbase.get(int(pr)) == "main" else "self-marked"] += 1
    n = sum(route.values())
    print(f"   CRIT picks by route: {n} of {allpk} picks/{W:g}h: main-base {route['main-base']}, list {route['list']}, self-marked {route['self-marked']}"
          + ("   (CRIT WIDE: self-marked rows queue the critical class behind itself)" if route["self-marked"] > max(3, n // 3) else ""))
except Exception as e:
    print(f"   CRIT picks by route: could not read ({e})")
# observer 14 Dec 2026: a waiter named head for 10+ min with no pick and no HOLD of its own (14 Dec: slot-mover's hintless probe).
try:
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import stuck_head
    _sh = stuck_head.find(f"{RR}/slotpick-recent.txt", f"{RR}/slotpick-answers.log", now - 1800, now)
    if not _sh: print("   stuck head: none in the last 30 min (this check sees only the last 30 min: the ledger keeps no more)")
    for s_ in _sh:
        print(f"   STUCK HEAD: {s_['head']} named head {s_['named']}x {iso(s_['first'])[11:16]}-{iso(s_['last'])[11:16]}Z, 0 picks, own answers {s_['own'] or 'none'}; {s_['others_picks']} picks to others meanwhile (this check sees only the last 30 min: the ledger keeps no more)")
except Exception as e:
    print(f"   STUCK HEAD: could not read ({e})")
try:
    if S and avg < SLOTS / 2 and stall: print(f"   IDLE WHILE PRs WAIT: {SLOTS-avg:.0f} slots free on average with {len(stall)} ready PRs waiting for rows nothing has launched")
except NameError:
    pass

# 6 switches and loops
sw = ["CI-OFF", "CLIPPY-AT-CUT", "COVER-ONE-ROW", "GATES34-SCHEDULED", "GATESC-SCHEDULED", "UNION-STEPS-OFF", "STRIP-AT-CUT-OFF",
      "AUTO-ONE-OFF", "UNION-SKIP-OFF", "UNION-SKIP-INT-OFF", "KEPT-WT-OFF", "HOLD-ALL", "HOLD-MAIN", "HOLD-INTEGRATION"]
print("6 SWITCHES present: " + " ".join(s for s in sw if os.path.exists(f"{RR}/{s}")))
ps = subprocess.run(["ps", "-eo", "args"], capture_output=True, text=True).stdout
def _mainloop():
    if "automerge-loop2.sh" in ps: return "UP"
    # the loop exits 5 on its own 115-min cap and the unit starts it again 60 s later: that gap is not an outage
    try: st = subprocess.run(["systemctl", "--user", "show", "train-merge-main.service", "-p", "ActiveState", "-p", "SubState", "-p", "Result", "--value"], capture_output=True, text=True, timeout=20).stdout.split()
    except Exception: st = ["unreadable"]
    return "re-arming after its 115-min cap (back within a minute)" if "auto-restart" in st and "start-limit-hit" not in st else "DOWN (" + " ".join(st) + ")"
print("   loops: main merge " + _mainloop() + "; int merge " + ("UP" if "automerge-loop-l9.sh" in ps else ("idle, queue empty (the signer round restarts it)" if not open(f"{RR}/automerge-queue-int.txt").read().strip() else ("queue waiting for the signer round to restart the loop" if now - os.path.getmtime(f"{RR}/automerge-queue-int.txt") < 600 else "DOWN WITH A QUEUE OVER 10 MIN OLD")))
      + "; signer timer " + ("UP" if "autosign-timer" in ps else "DOWN") + "; int stop marker " + ("PRESENT" if os.path.exists("/var/tmp/lane-nine/AMRUN-STOPPED") else "absent"))

# 7 outside authors (guests): the arm that runs their standard checks, then their own rows. A guest head whose arm never
#   ran gets no rows and cannot sign (12 Dec: #86298 sat 2 h 40 min behind a marker left by a start that exited 4).
try:
    GS = f"{RR}/guest-state"; HA = "/var/tmp/example-lane/arm_worker"
    G = set(l.split("#")[0].strip() for l in open(f"{RR}/GUESTS") if l.split("#")[0].strip())
    A = json.loads(gh("pr", "list", "-R", REPO, "--state", "open", "--limit", "500", "--json", "number,author,isDraft,headRefOid,labels,updatedAt,mergeable,baseRefName") or "[]")
    isg = lambda p: p["author"]["login"] in G or ("app/" + p["author"]["login"]) in G or p["author"]["login"].startswith("dependabot")
    gp = [p for p in A if isg(p)]; caps = " ".join(l.strip() for l in open(f"{RR}/GUEST-CAPS") if l.strip() and not l.startswith("#"))
    print(f"7 OUTSIDE AUTHORS: {len(gp)} open ({sum(1 for p in gp if not p['isDraft'])} ready); caps: {caps}")
    for p in sorted(gp, key=lambda x: x["number"]):
        if p["isDraft"]: continue
        n, H = p["number"], p["headRefOid"]; h8 = H[:8]; mk = f"{GS}/armed-{n}-{h8}"
        hs = (c.execute("select head_since from changes where pr=?", (n,)).fetchone() or [0])[0] or 0
        live = subprocess.run(["systemctl", "--user", "is-active", "-q", f"l6-guestarm-{n}-{h8}.service"]).returncode == 0
        try: ran = any(re.search(rf"(^|\s)ARM {n} head={h8}", l) for l in open(f"{HA}/run-{n}-par.log", errors="replace"))
        except OSError: ran = False
        nrows = c.execute("select count(*) from rows where sha=?", (H,)).fetchone()[0]
        nlive = c.execute("select count(*) from rows where sha=? and state in ('running','queued','waiting')", (H,)).fetchone()[0]
        sv = c.execute("select verdict, classes from signer_last where pr=? and head like ?", (n, h8 + "%")).fetchone() or ("not read", "")
        arm = "arm running" if live else "arm ran" if ran else (f"MARKER ONLY, {int((now-os.path.getmtime(mk))/60)} min old: no arm ran" if os.path.exists(mk) else "NOT ARMED")
        flag = "  <-- STRANDED" if (not live and not ran and hs and now - hs > 900) else ""
        print(f"   #{n} {h8} head {int((now-hs)/60) if hs else '?'} min old: {arm}; rows at head {nrows} ({nlive} live); signer {sv[0]} {sv[1]}{flag}")
except Exception as e:
    print("7 OUTSIDE AUTHORS: read failed:", e)

# 8 the watchdog's own alerts in the window: it already watches for most stalls; read it before looking by hand
try:
    last = {}; cnt = collections.Counter()
    for t, kind, subj, d in c.execute("select t, kind, subject, data from events where kind in ('watchdog.alert','watchdog.clear') and t>=? order by t", (T0 - 3600,)):
        if kind == "watchdog.alert" and t >= T0: cnt[subj.split(" ")[0]] += 1
        last[subj] = (kind, t, d)
    stand = [(s, t, d) for s, (k, t, d) in last.items() if k == "watchdog.alert"]
    print(f"8 WATCHDOG: alerts in the window by kind {dict(cnt)}; standing now: {len(stand)}")
    for s, t, d in sorted(stand, key=lambda x: -x[1])[:8]:
        print(f"   {time.strftime('%H:%M', time.gmtime(t))} {s}: {json.loads(d).get('message', '')[:170]}")
    fu = subprocess.run(["systemctl", "--user", "--failed", "--no-legend", "--plain"], capture_output=True, text=True).stdout.split("\n")
    fu = [l.split()[0] for l in fu if l.strip() and re.match(r"(train|l6-sched|l9)", l.strip())]
    print("   failed train units: " + (", ".join(fu) or "none"))
except Exception as e:
    print("8 WATCHDOG: read failed:", e)

# 9 holds and merge refusals: a signed PR can still be stopped by a label, a hold file or the merge step
try:
    hl = [(p["number"], ",".join(l["name"] for l in p["labels"] if re.search(r"hold", l["name"], re.I))) for p in A if not p["isDraft"] and any(re.search(r"hold", l["name"], re.I) for l in p["labels"])]
    hf = sorted(f for f in os.listdir(RR) if re.fullmatch(r"HOLD-(\d+\.txt|ALL|MAIN|INTEGRATION)", f))
    hi = sum(1 for l in open(f"{RR}/hold-int.txt") if l.strip() and not l.lstrip().startswith("#")) if os.path.exists(f"{RR}/hold-int.txt") else 0
    hd8 = {p["number"]: p["headRefOid"][:8] for p in A}
    sg = {r[0] for r in c.execute("select pr, head from signer_last where verdict='SIGN'") if hd8.get(r[0]) and r[1].startswith(hd8[r[0]])}
    print(f"9 HOLDS: hold labels on ready PRs {hl}; hold files {hf}; integration hold list {hi} lines; SIGNED AND HELD: {[n for n, _ in hl if n in sg]}")
    ref = collections.Counter(); ex = {}
    for log in (f"{RR}/automerge.log", f"{RR}/automerge-l9.log"):
        for l in open(log, errors="replace").read().splitlines()[-4000:]:
            m = re.match(r"(\S+) REFUSE #(\d+) (.*)", l)
            if m and re.match(r"\d{4}-\d\d-\d\dT", m.group(1)) and ts(m.group(1)) >= T0:
                k = re.sub(r"#?\d{4,}|[0-9a-f]{8,}", "", m.group(3))[:60]; ref[(os.path.basename(log)[10:-4] or "main", k)] += 1; ex.setdefault((os.path.basename(log)[10:-4] or "main", k), set()).add(m.group(2))
    print("   merge refusals in the window: " + ("; ".join(f"{k[0] or 'main'}: '{k[1]}' x{v} on #{', #'.join(sorted(ex[k])[:5])}" for k, v in ref.most_common(6)) or "none"))
except Exception as e:
    print("9 HOLDS: read failed:", e)

NODE_D_OUT = os.environ.get("NODE_D_OUT", "/var/tmp/example-lane/rr/lintcut/state/node_d")


def node_d_lines(out, now_):
    """The node_d scheduled loop (train/node_d): per branch, its newest finished pass and the pass running now."""
    try:
        fs = [f for f in os.listdir(out) if re.fullmatch(r"fsched-(main|int)-[0-9a-f]{8}\.res(\.part)?", f)]
    except OSError:
        return [f"node_d loop: no result folder {out}"]
    lines = []
    parts = [f for f in fs if f.endswith(".res.part")]
    newest_part = max(parts, key=lambda f: os.path.getctime(os.path.join(out, f))) if parts else None
    for br in ("main", "int"):
        for kind, suf in (("last finished", ".res"), ("running", ".res.part")):
            cand = sorted((f for f in fs if f.startswith(f"fsched-{br}-") and f.endswith(suf) and (suf == ".res.part" or not f.endswith(".part"))),
                          key=lambda f: os.path.getmtime(os.path.join(out, f)))
            if not cand:
                if kind == "last finished": lines.append(f"node_d {br}: no finished pass on record")
                continue
            f = cand[-1]
            # one pass runs at a time: only the newest .res.part of either branch is running; an older one was stopped (a reboot,
            # a loop restart) and is never resumed (16 Dec: main 2468bb61 showed "running" an hour after the node_d reboot)
            if kind == "running" and f != newest_part:
                lines.append(f"node_d {br} {f.split('-')[2][:8]}: STOPPED, not running (a newer pass started; a pass does not resume)")
                continue
            rows_ = [l.split("\t") for l in open(os.path.join(out, f), errors="replace").read().splitlines() if l.strip()]
            red = [r[1] for r in rows_ if len(r) > 1 and r[0].strip() not in ("0", "")]
            age = (now_ - os.path.getmtime(os.path.join(out, f))) / 3600
            lines.append(f"node_d {br} {kind} {f.split('-')[2][:8]}: {len(rows_)} steps, {len(red)} red, file {age:.1f} h old" + (f"; RED {', '.join(red)[:140]}" if red else ""))
    tm = subprocess.run(["systemctl", "--user", "list-timers", "fsched-sync.timer", "--no-legend"], capture_output=True, text=True).stdout.strip()
    lines.append("node_d sync timer: " + ("UP" if tm else "NOT FOUND (results stop arriving)"))
    return lines


# 10 the scheduled and pre-cut runs: every check moved off per PR must have run here; "listed" is not "ran"
try:
    sr = list(c.execute("select tag, sha, launched_at, state, rc, steps from rows where (tag like 'crsched%' or tag like 'crapisched%' or tag like 'crlint%' or tag like 'gatedcrsched%') and launched_at>=? order by launched_at", (now - 13 * 3600,)))
    by = collections.defaultdict(list)
    for tag, sha, la, st, rc, steps in sr:
        s = json.loads(steps or "[]"); red = [l for r, l in s if r != 0]
        by[(sha or tag.split("-")[1])[:8]].append((tag.split("-")[0], st, rc, len(s), red))
    print(f"10 SCHEDULED RUN (last 13 h): {len(sr)} rows on {len(by)} commits" + ("" if sr else ": NONE LAUNCHED, so no moved check has run"))
    for sha, rows_ in by.items():
        st_ = collections.Counter("running" if s in ("running", "queued", "waiting") else "moved or not run" if s == "notrun" or (rc and n == 0) else "ended green" if rc == 0 and not red else "ENDED RED" for _, s, rc, n, red in rows_)
        print(f"   {sha}: {dict(st_)}" + "".join(f"; RED {t}: {', '.join(red)[:120]}" for t, s, rc, n, red in rows_ if red))
    # the whole suite moved to node_d buildnode_a's warm loop on 15 Dec (Captain); its result files land here via fsched-sync
    print("   " + "\n   ".join(node_d_lines(NODE_D_OUT, now)))
except Exception as e:
    print("10 SCHEDULED RUN: read failed:", e)

# 11 supply and row faults: what the train cannot merge however fast it runs, and rows that produced nothing
try:
    dr = [p for p in A if p["isDraft"]]; ag = collections.Counter()
    for p in dr:
        a = (now - ts(p["updatedAt"])) / 3600; ag["under 6 h" if a < 6 else "6-24 h" if a < 24 else "over a day"] += 1
    rd = [p for p in A if not p["isDraft"]]
    stk = [p["number"] for p in rd if p["baseRefName"] not in BASES]; cf = [p["number"] for p in rd if p["mergeable"] == "CONFLICTING"]
    print(f"11 SUPPLY: drafts {len(dr)} by last activity {dict(ag)}; ready {len(rd)}: stacked on another PR {len(stk)}, conflicting {len(cf)} {cf[:12]}")
    # arrivals against merges: the train cannot merge faster than work arrives
    def _iso(x): return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(x))
    def _opened(a, b):
        return len(json.loads(gh("pr", "list", "-R", REPO, "--state", "all", "--limit", "300", "--search", f"created:{_iso(a)}..{_iso(b)}", "--json", "number") or "[]"))
    def _heads(a, b):
        return len({(pr, sha) for pr, sha in c.execute("select pr, sha from rows where pr is not null and launched_at>=? and launched_at<? "
                    "and not exists (select 1 from rows r2 where r2.pr=rows.pr and r2.sha=rows.sha and r2.launched_at<?)", (a, b, a))})
    held = {p["number"] for p in A if any("hold" in (l.get("name") or "") for l in (p.get("labels") or []))}
    stock = [p["number"] for p in rd if p["baseRefName"] in BASES and p["mergeable"] != "CONFLICTING" and p["number"] not in held]
    print(f"   ARRIVALS in the window: PRs opened {_opened(T0, now)} (window before: {_opened(T0 - W * 3600, T0)}); new PR commits tested {_heads(T0, now)} (before: {_heads(T0 - W * 3600, T0)})")
    print(f"   MERGEABLE STOCK (ready, on main or int, not conflicting, not held): {len(stock)} {stock}; everything else open needs its owner first: {len(A) - len(stock)}")
    z0 = [(tag, rc) for tag, rc, steps in c.execute("select tag, rc, steps from rows where ended_at>=? and state='ended' and rc!=0", (T0,)) if not json.loads(steps or "[]")]
    # a row stopped because its commit was superseded is not a fault: the reaper logs reaper.ended; a hand or lane stop ends rc 143
    reaped = {r[0] for r in c.execute("select subject from events where kind='reaper.ended' and t>=?", (T0 - 600,))}
    sup = [t for t, rc in z0 if t in reaped or rc == 143]
    z = [(t.rsplit("-", 2)[0], rc) for t, rc in z0 if t not in sup]
    mv = c.execute("select count(*) from events where kind='row.notrun' and t>=?", (T0,)).fetchone()[0]
    em = sum(1 for l in open(f"{RR}/strip-at-cut.log", errors="replace").read().splitlines()[-5000:] if "EMPTY" in l and re.match(r"\d{4}-\d\d-\d\dT", l) and ts(l.split()[0]) >= T0) if os.path.exists(f"{RR}/strip-at-cut.log") else 0
    bs = sum(1 for l in open(f"{RR}/auto-one.log", errors="replace").read().splitlines()[-3000:] if "OVER-BUDGET" in l and re.match(r"\d{4}-\d\d-\d\dT", l) and ts(l.split()[0]) >= T0)
    dup = collections.Counter()
    for sha, steps in c.execute("select sha, steps from rows where launched_at>=? and pr is not null", (T0,)):
        for lab in {l for r, l in json.loads(steps or "[]") if r == 0}: dup[(sha[:8], lab)] += 1
    dd = [(k, v) for k, v in dup.items() if v > 1]
    print(f"   ROW FAULTS: ended with an error and no step {len(z)} {z[:6]} (not counted: {len(sup)} stopped at a superseded commit or by hand, rc 143 or reaper); cancelled or moved before starting {mv}; rows emptied by the strip {em}; launch-budget stops {bs}; the same green step run twice at one head {len(dd)} {[f'{k[0]} {k[1]} x{v}' for k, v in dd[:4]]}")
    # judged by STEPS, never the row's end code (CLAUDE.md; the observer 20 Dec 2026: rows ended rc 0 with failed steps inside):
    # a step whose rc is not 0 or 143 (stopped) and whose name does not end in RED (a deliberate red-first step)
    _sf = []; _n = 0
    # and a deliberate red side (the new test on the old code, on a commit no pull request has) is no failure: redside.py
    import redside
    _hd = [p.get("headRefOid") or "" for p in A]; _red = 0
    for _t, _sha, _pr, _st in c.execute("select tag, sha, pr, steps from rows where ended_at>=? and ended_at<=?", (T0, now)).fetchall():
        _n += 1
        _b = [x[1] for x in json.loads(_st or "[]") if x[0] not in (0, 143) and not x[1].upper().endswith("-RED")]
        if _b and redside.is_red_side(_sha, _hd, _pr): _red += 1
        elif _b: _sf.append(f"{_t} {_b[0][:40]}")
    _m = _n - _red
    print(f"   STEP FAILURES (by step, not row code; RED-named and stopped steps left out): {len(_sf)} of {_m} ended rows"
          f" = {100.0 * len(_sf) / _m if _m else 0:.1f} per 100; the first five: {_sf[:5]}; {_red} deliberate red sides left out")
    rs = [(t, json.loads(d)) for t, d in c.execute("select t, data from events where kind='signer.round' and t>=? order by t", (T0,))]
    if len(rs) > 1:
        gaps = sorted((b[1]["started"] - a[0]) / 60 for a, b in zip(rs, rs[1:])); secs = sorted(x["secs"] for _, x in rs)
        print(f"   SIGNER: {len(rs)} rounds; round median {secs[len(secs)//2]} s, longest {secs[-1]} s; idle between rounds median {gaps[len(gaps)//2]:.1f} min, longest {gaps[-1]:.1f} min")
except Exception as e:
    print("11 SUPPLY: read failed:", e)
