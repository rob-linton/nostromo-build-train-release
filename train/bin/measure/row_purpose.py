#!/usr/bin/env python3
"""row_purpose.py: what the build machine's rows are FOR (ready PR, draft PR, no PR, ...), joined by head sha.

Why (the Captain, 23 Dec 2026, about 21:15 AEDT: "correct your measuring so you don't get that wrong in the future"):
a lane's own proof row at a PR's pushed head carries no PR number in state.db (`rows.pr` is NULL), so a count by
`rows.pr` said 0 draft rows were running while the live page showed 5. This tool takes a row's PR from its sha when
`rows.pr` is empty, the same join the scorecard's "by purpose" line and live.py use. Count by this, never by `rows.pr`.

  row_purpose.py now              running rows, each with its slot, tag, PR and purpose, and the count by purpose
  row_purpose.py <hours>          row-hours and starts by purpose over the last <hours>
  row_purpose.py order <snaps>    from picker-waiter snapshots (lines: <epoch>\t<a rr/slotpick-waiters.tsv line>):
                                  starts of draft-PR or no-PR rows while a ready PR's row already waited 30 s or more,
                                  and each class's wait at the picker (first ask to last seen)

Read-only. State: $TRAIN_V3_STATE/state.db (default ~/train-v3), opened read-only. PRs: gh, or the JSON file in
$ROW_PURPOSE_PRS ({"open": [{number,isDraft,headRefOid}], "merged": [{number,headRefOid}]}) for tests.
Limits: a waiter line carries a tag, not a sha, so in `order` a waiter is classed by the #PR in its tag (a "##" or no
number is no PR); a started row is classed by its sha.
"""
import bisect
import collections
import json
import os
import re
import sqlite3
import statistics
import subprocess
import sys
import time

REPO = "ExampleOrg/sample_project"
READY, DRAFT, NOPR = "ready PR", "draft PR", "no PR"


def load_prs():
    f = os.environ.get("ROW_PURPOSE_PRS")
    if f:
        d = json.load(open(f))
        return d["open"], d.get("merged", [])
    def gh(*a):
        return json.loads(subprocess.run(["gh", *a], capture_output=True, text=True, check=True).stdout or "[]")
    since = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() - 7 * 86400))
    o = gh("pr", "list", "-R", REPO, "--state", "open", "--limit", "500", "--json", "number,isDraft,headRefOid")
    m = gh("pr", "list", "-R", REPO, "--state", "merged", "--limit", "300", "--search", f"merged:>={since}",
           "--json", "number,headRefOid")
    return o, m


class Classifier:
    def __init__(self, open_prs, merged):
        self.draft = {p["number"]: p["isDraft"] for p in open_prs}
        self.head = {p["number"]: p["headRefOid"] for p in open_prs}
        self.mhead = {p["number"]: p["headRefOid"] for p in merged}
        self.sha2pr = {v: k for k, v in self.mhead.items()}
        self.sha2pr.update({v: k for k, v in self.head.items()})

    def pr_of(self, pr, sha):
        """The row's PR: rows.pr, else the PR whose head (open, or merged) is the row's sha."""
        if pr:
            return int(pr)
        return self.sha2pr.get(sha or "")

    def purpose(self, tag, pr, sha):
        if re.match(r"(gated)?cr", tag or ""):
            return "scheduled or cut run"
        pr = self.pr_of(pr, sha)
        if not pr:
            return NOPR
        if self.mhead.get(pr) == sha:
            return "ready PR, since merged at this head"
        if pr not in self.draft:
            return "merged or closed PR, other head"
        if sha and self.head[pr] != sha and not (self.head[pr] or "").startswith(sha):
            return "replaced head"
        return DRAFT if self.draft[pr] else READY

    def pr_class(self, pr):
        """For a waiter: its #PR's state now."""
        if not pr:
            return NOPR
        if pr not in self.draft:
            return "closed or merged"
        return DRAFT if self.draft[pr] else READY


def db():
    d = os.environ.get("TRAIN_V3_STATE", os.path.expanduser("~/train-v3"))
    return sqlite3.connect(f"file:{os.path.join(d, 'state.db')}?mode=ro", uri=True)


def mode_now(cl, c):
    rows = c.execute("select slot, tag, pr, sha from rows where state='running' order by slot").fetchall()
    n = collections.Counter()
    for slot, tag, pr, sha in rows:
        k = cl.purpose(tag, pr, sha); n[k] += 1
        p = cl.pr_of(pr, sha)
        print(f"{slot or '-':>3} {tag:<34} {('#' + str(p)) if p else '-':<7} {k}{'  (PR by head sha)' if p and not pr else ''}")
    print(f"RUNNING {len(rows)}: " + "; ".join(f"{k} {v}" for k, v in n.most_common()))


def mode_window(cl, c, hours):
    now = time.time(); t0 = now - hours * 3600
    use = collections.Counter(); starts = collections.Counter()
    for tag, pr, sha, sa, ea in c.execute(
            "select tag, pr, sha, started_at, ended_at from rows where started_at is not null and coalesce(ended_at, ?) >= ?",
            (now, t0)):
        k = cl.purpose(tag, pr, sha)
        use[k] += max(min(ea or now, now) - max(sa, t0), 0)
        if sa >= t0:
            starts[k] += 1
    tot = sum(use.values()) or 1
    print(f"LAST {hours:g} h: {tot/3600:.1f} row-h")
    for k, v in use.most_common():
        print(f"  {k}: {v/3600:.1f} row-h ({100*v/tot:.0f}%), {starts[k]} starts")


def mode_order(cl, c, path):
    snaps = collections.defaultdict(list); first = {}; last = {}; wcls = {}
    for line in open(path):
        f = line.rstrip("\n").split("\t")
        if len(f) < 4:
            continue
        try:
            t, fa = int(f[0]), int(f[3])
        except ValueError:
            continue
        tag = f[1]
        m = re.search(r"(?<!#)#(\d+)\b", tag)
        pr = int(m.group(1)) if m else None
        k = cl.pr_class(pr)
        snaps[t].append((tag, k, fa))
        key = (tag, fa); first[key] = fa; last[key] = t; wcls[key] = k
    if not snaps:
        print("no snapshots"); return
    ts = sorted(snaps)
    starts = c.execute("select tag, pr, sha, started_at from rows where started_at between ? and ? order by started_at",
                       (ts[0], ts[-1])).fetchall()
    by = collections.Counter(); passed = collections.Counter(); victims = {}
    for tag, pr, sha, st in starts:
        k = cl.purpose(tag, pr, sha); by[k] += 1
        if k not in (DRAFT, NOPR):
            continue
        i = bisect.bisect_right(ts, st) - 1
        if i < 0:
            continue
        w = [x for x in snaps[ts[i]] if x[1] == READY and x[2] < st - 30]
        if w:
            passed[k] += 1
            for x in w:
                victims.setdefault((x[0], x[2]), 1)
    print(f"WINDOW {time.strftime('%H:%MZ', time.gmtime(ts[0]))}-{time.strftime('%H:%MZ', time.gmtime(ts[-1]))}")
    print("  starts by purpose (by head sha): " + "; ".join(f"{k} {v}" for k, v in by.most_common()))
    for k in (DRAFT, NOPR):
        print(f"  {k} starts while a ready PR's row already waited: {passed[k]} of {by[k]}")
    print(f"  ready rows passed over: {len(victims)}")
    for k in (READY, DRAFT, NOPR):
        w = [(last[x] - first[x]) / 60 for x in first if wcls[x] == k]
        if w:
            print(f"  waits at the picker, {k}: n {len(w)}, median {statistics.median(w):.1f} min, max {max(w):.1f}")


def main(argv):
    if not argv:
        print(__doc__); return 2
    cl = Classifier(*load_prs()); c = db()
    if argv[0] == "now":
        mode_now(cl, c)
    elif argv[0] == "order":
        mode_order(cl, c, argv[1])
    else:
        mode_window(cl, c, float(argv[0]))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
