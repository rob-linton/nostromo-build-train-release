#!/usr/bin/env python3
"""Tests for train/bin/drift-sync.sh: the drift recorder's catch-up rebase of the installed checkout.
Everything is made-up git repositories in a temp folder (a bare "origin", the "installed" clone and a "pusher" clone):
the real checkout and GitHub are never touched. Run: python3 train/tests/test_drift_sync.py"""
import os, shutil, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SYNC = os.path.join(os.path.dirname(HERE), "bin", "drift-sync.sh")
ENV = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@example.invalid", GIT_COMMITTER_NAME="t",
           GIT_COMMITTER_EMAIL="t@example.invalid", GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
FAILS = []


def git(d, *a, ok=True):
    r = subprocess.run(["git", "-C", d] + list(a), capture_output=True, text=True, env=ENV)
    if ok and r.returncode:
        raise RuntimeError(f"git {a}: {r.stderr}")
    return r.stdout.strip()


def commit(d, path, text, msg):
    os.makedirs(os.path.dirname(os.path.join(d, path)), exist_ok=True)
    with open(os.path.join(d, path), "w") as f:
        f.write(text)
    git(d, "add", path)
    git(d, "commit", "-q", "-m", msg)


def setup():
    t = tempfile.mkdtemp(prefix="drift-sync-test.")
    o, a, b = (os.path.join(t, n) for n in ("origin.git", "installed", "pusher"))
    git(t, "init", "-q", "--bare", "-b", "main", o)
    git(t, "clone", "-q", o, a)
    commit(a, "train/bin/x.sh", "x1\n", "base train")
    commit(a, "docs/T.md", "d1\n", "base docs")
    commit(a, "live/rr/f.tsv", "l1\n", "base live")
    git(a, "push", "-q", "origin", "HEAD:main")
    git(a, "branch", "-q", "--set-upstream-to=origin/main")
    git(t, "clone", "-q", o, b)
    return t, a, b


def sync(a):
    r = subprocess.run(["bash", SYNC, a], capture_output=True, text=True, env=ENV)
    return r.returncode, r.stdout.strip()


def check(name, cond, detail=""):
    print(("ok   " if cond else "FAIL ") + name + ("" if cond else f": {detail}"))
    if not cond:
        FAILS.append(name)


def case_docs_push_raced_a_live_commit():
    # the 11 Dec 14:40 AEDT race: a docs push lands, then the recorder commits live/ on the old base
    t, a, b = setup()
    commit(b, "docs/T.md", "d2\n", "tracker")
    git(b, "push", "-q", "origin", "HEAD:main")
    commit(a, "live/rr/f.tsv", "l2\n", "live snapshot")
    rc, out = sync(a)
    check("docs race: rebased (rc 0)", rc == 0 and "rebased onto origin/main" in out, (rc, out))
    check("docs race: both commits kept, live on top", git(a, "log", "-2", "--format=%s").split("\n") == ["live snapshot", "tracker"],
          git(a, "log", "-3", "--format=%s"))
    check("docs race: now only ahead, a plain push succeeds",
          git(a, "rev-list", "--count", "HEAD..@{u}") == "0" and subprocess.run(
              ["git", "-C", a, "push", "-q", "origin", "HEAD"], env=ENV, capture_output=True).returncode == 0)
    shutil.rmtree(t)


def case_code_on_main_is_held():
    # main moved on with train code: the installed train must not take it without a person's minute
    t, a, b = setup()
    commit(b, "train/bin/x.sh", "x2\n", "train change")
    commit(b, "docs/T.md", "d2\n", "docs too")
    git(b, "push", "-q", "origin", "HEAD:main")
    commit(a, "live/rr/f.tsv", "l2\n", "live snapshot")
    before = git(a, "rev-parse", "HEAD")
    rc, out = sync(a)
    check("code held: rc 2 HELD naming the file", rc == 2 and "HELD" in out and "train/bin/x.sh" in out, (rc, out))
    check("code held: checkout untouched", git(a, "rev-parse", "HEAD") == before and open(os.path.join(a, "train/bin/x.sh")).read() == "x1\n")
    shutil.rmtree(t)


def case_rename_out_of_train_is_held():
    # a rename from train/ into docs/ still changes train/: --no-renames makes both paths show
    t, a, b = setup()
    git(b, "mv", "train/bin/x.sh", "docs/x.sh")
    git(b, "commit", "-q", "-m", "move")
    git(b, "push", "-q", "origin", "HEAD:main")
    commit(a, "live/rr/f.tsv", "l2\n", "live snapshot")
    rc, out = sync(a)
    check("rename held: rc 2", rc == 2 and "train/bin/x.sh" in out, (rc, out))
    shutil.rmtree(t)


def case_live_conflict_aborts():
    t, a, b = setup()
    commit(b, "live/rr/f.tsv", "other\n", "someone else's live edit")
    git(b, "push", "-q", "origin", "HEAD:main")
    commit(a, "live/rr/f.tsv", "l2\n", "live snapshot")
    before = git(a, "rev-parse", "HEAD")
    rc, out = sync(a)
    gd = os.path.join(a, ".git")
    check("conflict: rc 3, aborted", rc == 3 and "CONFLICT" in out, (rc, out))
    check("conflict: HEAD as before, no rebase left in progress, tree clean",
          git(a, "rev-parse", "HEAD") == before and not os.path.isdir(os.path.join(gd, "rebase-merge"))
          and not os.path.isdir(os.path.join(gd, "rebase-apply")) and git(a, "status", "--porcelain") == "")
    shutil.rmtree(t)


def case_level_and_dirty():
    t, a, b = setup()
    rc, out = sync(a)
    check("level: rc 0", rc == 0 and "level" in out, (rc, out))
    commit(b, "docs/T.md", "d2\n", "tracker")
    git(b, "push", "-q", "origin", "HEAD:main")
    with open(os.path.join(a, "live/rr/f.tsv"), "w") as f:
        f.write("half-written\n")
    before = git(a, "rev-parse", "HEAD")
    rc, out = sync(a)
    check("dirty: rc 4, nothing changed", rc == 4 and "uncommitted" in out and git(a, "rev-parse", "HEAD") == before
          and open(os.path.join(a, "live/rr/f.tsv")).read() == "half-written\n", (rc, out))
    shutil.rmtree(t)


def case_drift_wrapper_calls_sync_before_its_push():
    src = open(os.path.join(os.path.dirname(HERE), "bin", "drift.sh")).read()
    i, j = src.find("drift-sync.sh \"$REPO\""), src.find("git push -q origin HEAD")
    check("drift.sh runs drift-sync.sh before the catch-up push, and never force-pushes",
          0 < i < j and "--force" not in src and " -f " not in src, (i, j))


for fn in (case_docs_push_raced_a_live_commit, case_code_on_main_is_held, case_rename_out_of_train_is_held,
           case_live_conflict_aborts, case_level_and_dirty, case_drift_wrapper_calls_sync_before_its_push):
    fn()
print(f"{'FAILED ' + str(len(FAILS)) if FAILS else 'ALL PASS'}")
sys.exit(1 if FAILS else 0)
