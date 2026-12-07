#!/usr/bin/env python3
"""What kind of push replaced a head that had already been tested? Read-only (the store, and git read commands on a clone).

For every head move the store holds for a change merged in the window, the change's own patch (fork point to head) is
compared before and after the move:

  base only   the patch is identical (git patch-id): a re-base or a merge of the base branch; nothing of the author's changed
  edit        the patch differs; the files whose own part of the patch changed are listed by area

and the row-minutes that had run on the replaced head are put against the kind of move that replaced it. The fork point
is taken against the parent of the change's merge commit (the base branch as it was at the merge), so it is right for
both a re-base and a merge-in.

usage: head_move_kinds.py <clone> [hours=24]
"""
import collections
import os
import sqlite3
import subprocess
import sys
import time

STATE = os.path.expanduser(os.environ.get("TRAIN_STATE", "~/train-v3"))


def git(repo, *a):
    r = subprocess.run(["git", "-C", repo] + list(a), capture_output=True, text=True, errors="replace")
    return r.stdout if r.returncode == 0 else None


def file_patches(repo, base_tip, head):
    """-> {path: patch-id of that file's part of the change}, or None when a commit is missing."""
    mb = git(repo, "merge-base", base_tip, head)
    if not mb:
        return None
    mb = mb.strip()
    names = git(repo, "diff", "--name-only", mb, head)
    if names is None:
        return None
    out = {}
    for path in [n for n in names.split("\n") if n]:
        d = subprocess.run(["git", "-C", repo, "diff", mb, head, "--", path], capture_output=True)
        pid = subprocess.run(["git", "-C", repo, "patch-id", "--stable"], input=d.stdout, capture_output=True)
        out[path] = (pid.stdout.split() or [b"empty"])[0].decode()
    return out


def area(path):
    """Pure. A coarse area for a changed path: which family of rows it would re-run."""
    p = path.lower()
    if p.endswith((".md", ".txt")) or p.startswith(("docs/", "documentation/")):
        return "docs"
    if p.startswith(("frontend/", "web/", "ui/")) or p.endswith((".ts", ".tsx", ".css", ".vue", ".js")):
        return "frontend"
    if p.endswith(".rs") or p.endswith(("cargo.toml", "cargo.lock")):
        return "rust"
    if p.startswith(("scripts/", ".github/", "tools/")) or p.endswith((".sh", ".py", ".yml", ".yaml")):
        return "scripts"
    return "other"


def changed_files(a, b):
    """Pure. Two {path: patch-id} -> the paths whose part of the change differs (added, dropped or edited)."""
    return sorted(p for p in set(a) | set(b) if a.get(p) != b.get(p))


def main():
    repo = sys.argv[1]
    hours = float(sys.argv[2]) if len(sys.argv) > 2 else 24.0
    now = int(time.time())
    a = now - int(hours * 3600)
    c = sqlite3.connect("file:" + os.path.join(STATE, "state.db") + "?mode=ro", uri=True, timeout=30)
    merged = {str(pr): (head, base, mc) for pr, head, base, mc in
              c.execute("select pr, head, base, merge_commit from changes where state='MERGED' and closed_seen between ? and ?", (a, now))}
    mins = collections.defaultdict(float)
    nrows = collections.Counter()
    for pr, sha, st, en, kind in c.execute("select pr, sha, started_at, ended_at, kind from rows where pr is not null and started_at is not null and kind != 'union'"):
        if str(pr) in merged and sha:
            mins[(str(pr), sha[:8])] += max(0, int(en or now) - int(st)) / 60.0
            nrows[(str(pr), sha[:8])] += 1
    cache = {}
    tot = collections.defaultdict(lambda: [0, 0, 0.0])      # kind -> moves, rows on the old head, minutes on the old head
    by_area = collections.defaultdict(lambda: [0, 0.0])
    nfiles = []
    skipped = 0
    examples = collections.defaultdict(list)
    for pr, oh, nh, t in c.execute("select pr, old_head, new_head, seen_at from head_moves order by seen_at"):
        pr = str(pr)
        if pr not in merged or not oh:
            continue
        head, base, mc = merged[pr]
        if not mc or git(repo, "cat-file", "-e", mc + "^{commit}") is None:
            skipped += 1
            continue
        for h in (oh, nh):
            if (pr, h) not in cache:
                cache[(pr, h)] = file_patches(repo, mc + "^", h)
        fa, fb = cache[(pr, oh)], cache[(pr, nh)]
        if fa is None or fb is None:
            skipped += 1
            continue
        m, n = mins.get((pr, oh[:8]), 0.0), nrows.get((pr, oh[:8]), 0)
        ch = changed_files(fa, fb)
        if not ch:
            k = "base only (patch identical)"
        else:
            areas = sorted({area(p) for p in ch})
            k = "edit"
            nfiles.append((len(ch), len(set(fa) | set(fb))))
            by_area["+".join(areas)][0] += 1
            by_area["+".join(areas)][1] += m
        tot[k][0] += 1
        tot[k][1] += n
        tot[k][2] += m
        if m and len(examples[k]) < 4:
            examples[k].append("#%s %s->%s %.0f min on the old head%s" % (pr, oh[:8], nh[:8], m, "" if not ch else ", %d of %d files changed" % (len(ch), len(set(fa) | set(fb)))))
    z = lambda x: time.strftime("%d %b %H:%MZ", time.gmtime(x))
    print("Head moves of changes merged %s to %s (%.0f h); clone %s. Moves the store could not compare: %d" % (z(a), z(now), hours, repo, skipped))
    allm = sum(v[2] for v in tot.values())
    for k, (n, r, m) in sorted(tot.items(), key=lambda x: -x[1][2]):
        print("  %-30s %3d moves; rows that had run on the replaced head %4d, %6.0f row-min (%s)" % (k, n, r, m, "%.0f%%" % (100 * m / allm) if allm else "-"))
        for e in examples[k]:
            print("      e.g. " + e)
    if nfiles:
        fr = sorted(100.0 * x / y for x, y in nfiles if y)
        print("An edit changed, of the files in the change: median %.0f%%, a quarter of edits at or under %.0f%%; files changed median %d"
              % (fr[len(fr) // 2], fr[len(fr) // 4], sorted(x for x, _ in nfiles)[len(nfiles) // 2]))
        print("Edits by the areas they touched (moves, row-min that had run on the replaced head):")
        for k, (n, m) in sorted(by_area.items(), key=lambda x: -x[1][1]):
            print("  %-34s %3d %7.0f" % (k, n, m))


if __name__ == "__main__":
    main()
