#!/usr/bin/env python3
"""End-to-end PR flow: how long a PR takes from opened to merged, by stage, and where open PRs wait now.

The Captain, 23 Dec 2026 ~21:45 AEDT: "Every couple of hours you need to check how long it takes a PR to get
through the queue, then you need to analyse what the bottle necks are in each stage ... from end to end".

Usage: pr_flow.py HOURS [--ago H]      read-only; window = [now-ago-HOURS, now-ago]

MERGED PRs in the window: each one's life is cut into stages that add up to opened -> merged:
  1 draft        opened -> first ready (0 if opened ready)
  2 rework       first ready -> the merged head's commit time (rebases, red fixes, review changes after ready, a later spell as a draft, and any
                 wait before the last join)
  3 to first row the later of ready and that commit -> the first row at the merged head starts (launcher + picker;
                 the store writes a row only once it has a slot)
  4 rows run     first row start -> last row end at the merged head (includes rows placed one after another)
  5 to signed    last row end -> signed (mtime of /var/tmp/example-lane/gated-ok/<head>)
  6 to merged    signed -> merged on its base
  then, for an integration PR, 7 int -> main: merged -> the first main commit that contains its merge commit.
A negative stage (a row launched before the PR went ready or before its last commit) counts as 0.
Per stage: n, median, p90 and total PR-hours. "heads" is how many distinct heads of the PR had train rows.

OPEN PRs now: each non-draft PR on main or integration is put in the stage it waits in now, with its age there:
no row at the head; rows running; rows ended, not signed; signed, not merged. Drafts are counted apart.

GitHub data comes from three or four GraphQL search pages (never one call per PR: bulk calls trip GitHub's
secondary limit). $PR_FLOW_GH (a JSON file {"merged": [...], "open": [...]} in the same node shape) replaces
GitHub, and $PR_FLOW_DB the store, $PR_FLOW_SIGNED the signed-marker folder, $PR_FLOW_NOW the clock: tests only.
Writes nothing.
"""
import calendar, json, os, re, sqlite3, statistics, subprocess, sys, time

REPO = "ExampleOrg/sample_project"
BASES = ("main", "integration/ExampleOrg-agents")
DB = os.environ.get("PR_FLOW_DB", os.path.expanduser("~/train-v3/state.db"))
SIGNED = os.environ.get("PR_FLOW_SIGNED", "/var/tmp/example-lane/gated-ok")
HOLDS = os.environ.get("PR_FLOW_HOLDS", "/var/tmp/example-lane/rr")
CLONE = "/home/reviewer/src/sample_project6"

Q = """query($q:String!,$after:String){search(query:$q,type:ISSUE,first:50,after:$after){pageInfo{hasNextPage endCursor}
nodes{... on PullRequest{number createdAt mergedAt isDraft baseRefName headRefOid mergeCommit{oid}
timelineItems(itemTypes:[READY_FOR_REVIEW_EVENT,CONVERT_TO_DRAFT_EVENT],first:20){nodes{__typename ... on ReadyForReviewEvent{createdAt} ... on ConvertToDraftEvent{createdAt}}}
holds:timelineItems(itemTypes:[UNLABELED_EVENT],last:20){nodes{... on UnlabeledEvent{createdAt label{name}}}} labels(first:20){nodes{name}} commits(last:1){nodes{commit{committedDate}}}}}}}"""


def ts(s):
    return calendar.timegm(time.strptime(s[:19], "%Y-%m-%dT%H:%M:%S")) if s else 0


def iso(t):
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(t))


def search(q):
    out, after = [], None
    for _ in range(20):
        a = ["gh", "api", "graphql", "-f", f"query={Q}", "-f", f"q={q}"] + (["-f", f"after={after}"] if after else [])
        r = subprocess.run(a, capture_output=True, text=True, timeout=180)
        d = json.loads(r.stdout or "{}").get("data", {}).get("search", {})
        out += [n for n in d.get("nodes", []) if n]
        if not d.get("pageInfo", {}).get("hasNextPage"):
            break
        after = d["pageInfo"]["endCursor"]; time.sleep(1)
    return out


def load(t0, t1):
    f = os.environ.get("PR_FLOW_GH")
    if f:
        return json.load(open(f))
    day = iso(t0)[:10]
    merged = [p for p in search(f"repo:{REPO} is:pr is:merged merged:>={day}") if t0 <= ts(p["mergedAt"]) < t1]
    opened = search(f"repo:{REPO} is:pr is:open")
    return {"merged": merged, "open": opened}


def first_ready(p):
    """When the change was first ready: opened ready when it has no such event, or when the first one turned it INTO a draft
    (26 Dec 2026: three changes made drafts for a minute counted 18.6 PR-hours of "draft")."""
    ev = sorted((ts(n["createdAt"]), n.get("__typename") == "ConvertToDraftEvent") for n in p.get("timelineItems", {}).get("nodes", []) if n)
    return ev[0][0] if ev and not ev[0][1] else ts(p["createdAt"])


def head_time(p):
    n = p.get("commits", {}).get("nodes", [])
    return ts(n[0]["commit"]["committedDate"]) if n else 0


def signed_at(sha):
    f = os.path.join(SIGNED, sha or "-")
    return int(os.path.getmtime(f)) if os.path.exists(f) else 0


def int_to_main(oid):
    """Commit time of the first main first-parent commit that contains oid, or 0."""
    if not oid or not os.path.isdir(CLONE):
        return 0
    r = subprocess.run(["git", "-C", CLONE, "rev-list", "--first-parent", "--ancestry-path", "--reverse", f"{oid}..origin/main"],
                       capture_output=True, text=True, timeout=60)
    first = (r.stdout.split() or [""])[0]
    if not first:
        return 0
    r = subprocess.run(["git", "-C", CLONE, "show", "-s", "--format=%ct", first], capture_output=True, text=True, timeout=30)
    return int(r.stdout.strip() or 0)


def q(xs, f):
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(len(xs) * f))] if xs else 0


def hold_lifted(p):
    """The last time a hold label came off before the merge, or 0."""
    m = ts(p.get("mergedAt")) + 60
    return max([ts(n["createdAt"]) for n in (p.get("holds") or {}).get("nodes", []) if n and "hold" in (n.get("label") or {}).get("name", "") and ts(n["createdAt"]) <= m] or [0])


def hold_waits(number):
    """Who or what an open change's hold file names in its newest `Waits:` (or its newest line when it has none)."""
    try: t = open(os.path.join(HOLDS, f"HOLD-{number}.txt"), errors="replace").read()
    except OSError: return "no hold file"
    w = re.findall(r"Waits?:\s*(.*?)(?=\s*reader:|\n|$)", t)
    return (w[-1] if w else t.strip().splitlines()[-1] if t.strip() else "empty hold file").strip()[:110]


STAGES = ["1 draft", "2 rework after ready", "3 to first row", "4 rows run", "5 to signed", "6 to merged", "7 int -> main"]


def main(argv):
    hours = float(argv[1]) if len(argv) > 1 else 2.0
    ago = float(argv[argv.index("--ago") + 1]) if "--ago" in argv else 0.0
    now = int(os.environ.get("PR_FLOW_NOW") or time.time())
    t1 = now - ago * 3600; t0 = t1 - hours * 3600
    data = load(t0, t1)
    c = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    print(f"PR FLOW {iso(t0)} -> {iso(t1)} ({hours:g} h)")

    st = {s: [] for s in STAGES}; tot = []; heads = []; rows = []; held = []; after = []
    for p in data["merged"]:
        if p.get("baseRefName") not in BASES:
            continue
        H = p["headRefOid"]; m = ts(p["mergedAt"]); cr = ts(p["createdAt"]); rd = first_ready(p); ht = head_time(p)
        r = c.execute("select min(started_at), max(ended_at), count(*) from rows where sha=? and started_at>0", (H,)).fetchone()
        fs, le, nr = r[0] or 0, r[1] or 0, r[2]
        sg = signed_at(H)
        nh = c.execute("select count(distinct sha) from rows where pr=?", (p["number"],)).fetchone()[0]
        go = max(rd, ht)
        parts = {"1 draft": rd - cr, "2 rework after ready": ht - rd if ht > rd else 0,
                 "3 to first row": fs - go if fs else None, "4 rows run": le - fs if fs and le else None,
                 "5 to signed": sg - le if sg and le else None, "6 to merged": m - sg if sg else None}
        if sg:
            h = max(0, min(hold_lifted(p), m) - sg); held.append((h, p["number"])); after.append(m - sg - h)
        for k, v in parts.items():
            if v is not None:
                st[k].append(max(0, v))
        if p["baseRefName"] != "main":
            im = int_to_main((p.get("mergeCommit") or {}).get("oid"))
            if im:
                st["7 int -> main"].append(max(0, im - m))
        tot.append(m - cr); heads.append(nh); rows.append(nr)
    n = len(tot)
    if n:
        print(f"MERGED {n}: opened -> merged median {statistics.median(tot)/3600:.1f} h, p90 {q(tot,.9)/3600:.1f} h;"
              f" heads tested per PR median {statistics.median(heads):g} (max {max(heads)}); rows at the merged head median {statistics.median(rows):g}")
        print(f"   {'stage':24s} {'n':>4s} {'median':>8s} {'p90':>8s} {'PR-hours':>9s} {'share':>6s}")
        allh = sum(sum(v) for k, v in st.items() if k != "7 int -> main") or 1
        for k in STAGES:
            v = st[k]
            if v:
                print(f"   {k:24s} {len(v):4d} {statistics.median(v)/60:7.0f}m {q(v,.9)/60:7.0f}m {sum(v)/3600:9.1f} {100*sum(v)/allh:5.0f}%")
        hs = sorted([x for x in held if x[0] > 30], reverse=True)
        print(f"   HELD AFTER SIGNING: {len(hs)} of {len(held)} merged, {sum(x[0] for x in hs)/3600:.1f} PR-hours; longest " + (" ".join(f"#{x[1]}({x[0]/60:.0f}m)" for x in hs[:5]) or "none")
              + (f"; from the later of signature and lifted hold to merged: median {statistics.median(after)/60:.0f}m, {sum(after)/3600:.1f} PR-hours" if after else ""))
    else:
        print("MERGED 0")

    # open PRs: where each waits now
    W = {}; drafts = 0; HL = []
    for p in data["open"]:
        if p.get("baseRefName") not in BASES:
            continue
        if p.get("isDraft"):
            drafts += 1; continue
        H = p["headRefOid"]; go = max(first_ready(p), head_time(p))
        r = c.execute("select min(started_at), max(ended_at), sum(state in ('running','queued')) from rows where sha=? and started_at>0", (H,)).fetchone()
        fs, le, live = r[0] or 0, r[1] or 0, r[2] or 0
        sg = signed_at(H)
        if sg and sg >= go:
            k, since = "signed, not merged", sg
        elif not fs:
            k, since = "no row at the head yet", go
        elif live:
            k, since = "rows running", fs
        else:
            k, since = "rows ended, not signed", le
        W.setdefault(k, []).append((now - since, p["number"]))
        if sg and any("hold" in n["name"] for n in (p.get("labels") or {}).get("nodes", [])):
            HL.append((now - sg, p["number"]))
    print(f"OPEN now: {sum(len(v) for v in W.values())} ready on main or integration, {drafts} drafts")
    for k in ("no row at the head yet", "rows running", "rows ended, not signed", "signed, not merged"):
        v = sorted(W.get(k, []), reverse=True)
        if v:
            a = [x[0] for x in v]
            print(f"   {k:24s} {len(v):4d}  waiting median {statistics.median(a)/3600:5.1f} h, p90 {q(a,.9)/3600:5.1f} h,"
                  f" PR-hours {sum(a)/3600:6.0f}; oldest " + " ".join(f"#{x[1]}({x[0]/3600:.0f}h)" for x in v[:5]))

    if HL:
        print(f"   SIGNED AND STILL HELD: {len(HL)}, {sum(x[0] for x in HL)/3600:.0f} PR-hours so far; each with what its hold file waits for")
        for a, n in sorted(HL, reverse=True):
            print(f"      #{n} {a/3600:5.1f} h | {hold_waits(n)}")


if __name__ == "__main__":
    main(sys.argv)
