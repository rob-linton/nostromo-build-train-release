#!/usr/bin/env python3
"""redside.py: is a failed row a deliberate red side (a new test on the code before its cure, which must fail)?

A row is one when its commit is the head of no pull request AND its title says so (RED side, never push, test only, the
tests alone, not for GitHub), or it changes test files only against main, or its last commit changes test files only and a
lane's page names it as a red side (a test commit on top of a change looks like any last commit, so the page must say it).
A test-only commit that IS a pull request's head counts as a
real failure: that change wants to be green. An unreadable commit counts as a real failure too.
"""
import functools
import glob
import os
import re
import subprocess
import time

REPO = "/home/reviewer/src/sample_project6"
PAGES = "/var/tmp/xo-handoff/*.md"
# "RED" in capitals only: "red" in a title is an ordinary word (three red tests, cured)
TITLE_RED = re.compile(r"\bRED\b")
TITLE_REST = re.compile(r"red side|never.?push|tests? only|tests? alone|not for github", re.I)
TESTFILE = re.compile(r"(^|/)(tests?|fixtures|testdata)/|_tests?\.(rs|dart|py)$|(^|/)test[-_][^/]*$")


def judge(title, paths):
    """From a commit's title and the paths it changes against main."""
    return bool(TITLE_RED.search(title) or TITLE_REST.search(title)) or bool(paths) and all(TESTFILE.search(p) for p in paths)


def _git(repo, *a):
    r = subprocess.run(["git", "-C", repo, *a], capture_output=True, text=True, timeout=30)
    return r.stdout.strip() if r.returncode == 0 else None


@functools.lru_cache(maxsize=None)
def named_red(pattern=PAGES, days=3):
    """The commits (8 characters) that a lane's page of the last days names within 160 characters after "red side"."""
    out = set()
    for f in glob.glob(pattern):
        try:
            if os.path.getmtime(f) < time.time() - days * 86400:
                continue
            text = open(f, errors="replace").read()
        except OSError:
            continue
        for m in re.finditer(r"red[ -]sides?\b(.{0,160})", text, re.I | re.S):
            out.update(x[:8] for x in re.findall(r"(?<![0-9a-f])[0-9a-f]{8,40}(?![0-9a-f])", m.group(1)))
    return frozenset(out)


def is_red_side(sha, pr_heads=(), pr=None, repo=REPO, main="origin/main", pages=PAGES):
    if pr or any(h.startswith(sha) or sha.startswith(h) for h in pr_heads if h):
        return False
    title = _git(repo, "log", "-1", "--format=%s", sha)
    if title is None:
        return False
    paths = _git(repo, "diff", "--name-only", f"{main}...{sha}")
    if judge(title, paths.split("\n") if paths else []):
        return True
    last = _git(repo, "diff", "--name-only", f"{sha}^", sha)
    return bool(last) and all(TESTFILE.search(p) for p in last.split("\n")) and sha[:8] in named_red(pages)
