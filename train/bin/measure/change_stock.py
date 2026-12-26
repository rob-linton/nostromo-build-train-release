#!/usr/bin/env python3
"""change_stock.py: the work that lies in the open changes themselves, for /fill (sources 1 and 2 of its step 3). Two lists:
RED    a step is red at the change's present head and no row at that head has it green (rows stopped by hand or by the reaper, 143 and 137, are no red).
CLASH  `git merge-tree` against origin/main fails, with the files; a change that lies whole inside another open change is left out, that one is joined instead.
Each line names the lane by the hand-over files that carry the head or the number: a guess, "?" when there is none. SHARED FILES: a file in the clashes of
three changes or more is one structural job, not many joins (26 Dec 2026: one tests' list, where everybody adds at the end, stood in 14 of 44).
Read only on the store and GitHub (one paged list). It fetches the heads into refs/optstock/* of the clone given by STOCK_CLONE and takes them away again."""
import collections, json, os, re, sqlite3, subprocess, sys, time
CLONE = os.environ.get("STOCK_CLONE", "/home/reviewer/src/sample_project6"); HAND = os.environ.get("HANDOFF", "/var/tmp/xo-handoff")
DB = os.environ.get("TRAIN_DB", os.path.expanduser("~/train-v3/state.db")); STOPPED = (143, 137)


def reds(rows):
    """rows = [(tag, steps)] at one head, steps = [[rc, name, ...], ...]: {name: (rc, tag)} for a step red in one row and green in none"""
    ok, bad = set(), {}
    for tag, steps in rows:
        for s in steps:
            if s[0] == 0: ok.add(s[1])
            elif s[0] not in STOPPED: bad[s[1]] = (s[0], tag)
    return {k: v for k, v in bad.items() if k not in ok}


def lane(names, head, number):
    """the lanes whose hand-over files carry this head or this number, most files first"""
    c = collections.Counter()
    for x in names:
        m = re.match(r"l(\d+)-", x)
        if m and (head[:8] in x or re.search(r"(?<!\d)%d(?!\d)" % number, x)): c["L" + m[1]] += 1
    return ",".join(k for k, _ in c.most_common(3)) or "?"


def shared(clashes, least=3):
    """clashes = {number: [files]}: the files that stand in at least that many, most first"""
    c = collections.Counter(f for fs in clashes.values() for f in set(fs))
    return [(f, n) for f, n in c.most_common() if n >= least]


def git(*a): return subprocess.run(["git", "-C", CLONE, *a], capture_output=True, text=True)


def main():
    out = subprocess.run(["gh", "api", "--paginate", "repos/ExampleOrg/sample_project/pulls?state=open&base=main&per_page=100", "--jq",
                          ".[]|{n:.number,h:.head.sha,d:.draft,l:[.labels[].name],t:.title}"], capture_output=True, text=True)
    P = [json.loads(x) for x in out.stdout.splitlines() if x]
    if out.returncode or not P: print("CHANGE-STOCK: GitHub's list was not read: %s" % out.stderr.strip()[:200]); return 1
    names = os.listdir(HAND); db = sqlite3.connect("file:%s?mode=ro" % DB, uri=True); ref = "refs/optstock/%d"
    f = git("fetch", "-q", "origin", "+refs/heads/main:refs/remotes/origin/main", *["+refs/pull/%d/head:%s" % (p["n"], ref % p["n"]) for p in P])
    if f.returncode: print("CHANGE-STOCK: the heads were not fetched: %s" % f.stderr.strip()[-200:]); return 1
    say = lambda p, x: "#%d %s %-10s %-8s %s | %s" % (p["n"], p["h"][:8], "draft" if p["d"] else ",".join(p["l"])[:10] or "no hold", lane(names, p["h"], p["n"]), p["t"][:60], x)
    try:
        R, C = [], {}
        for p in P:
            b = reds([(t, json.loads(s or "[]")) for t, s in db.execute("select tag, steps from rows where sha=?", (p["h"],))])
            if b: R.append(say(p, "; ".join("%s rc %d in %s" % (k, *v) for k, v in list(b.items())[:4])))
            m = git("merge-tree", "--write-tree", "--name-only", "origin/main", ref % p["n"])
            if m.returncode == 1: C[p["n"]] = [x for x in m.stdout.split("\n\n")[0].split("\n")[1:] if x]
        inside = {n for n in C if any(q["n"] != n and git("merge-base", "--is-ancestor", ref % n, ref % q["n"]).returncode == 0 for q in P)}
        print("== RED at the present head"); print("\n".join(R) or "none")
        print("== CLASH with main, in no other open change")
        for p in P:
            if p["n"] in C and p["n"] not in inside: print(say(p, ", ".join(os.path.basename(x) for x in C[p["n"]][:4]) + (" and %d more" % (len(C[p["n"]]) - 4) if len(C[p["n"]]) > 4 else "")))
        print("== SHARED FILES"); print("\n".join("%d changes: %s" % (n, x) for x, n in shared(C)) or "none")
        print("CHANGE-STOCK %s: %d open, %d red, %d clash (%d inside another open change)" % (time.strftime("%H:%M"), len(P), len(R), len(C), len(inside)))
    finally:
        for p in P: git("update-ref", "-d", ref % p["n"])
    return 0


if __name__ == "__main__": sys.exit(main())
