#!/usr/bin/env python3
"""chat_loop_files.py <sha> [repo] [--users]: the named chat test files for ONE change to the app's answer loop.

A change counts as touching the loop when it changes a file named in LOOP below, whoever looks (the observer, 28 Dec 2026):
the loop itself, or a folder of chat/lib that only serves it. Another change prints NOT-THE-LOOP and only its own test files.
The files are said by folder on stderr, never one total.

The list is chat-loop-files.txt beside this file (lane 6's own list of #91979, the optimiser's of 28 Dec 2026 and the
16 files in which lane 5 found 147 reds that a narrower list had missed: test/agent, test/artifacts, test/skills),
plus every chat test file the change adds or edits. Files that are not at the commit are left out and named on stderr.
--users: for ONE look-only row at main's tip after changes to the loop have landed, never for a single change. Worked out from the
files at that commit: every test file that imports the loop itself, straight or through a helper of chat/test, and the list. On
28 Dec 2026 the list of 147 held neither of the two files in which #92031 (18:35 AEDT) had turned three tests red on main.
Read only. Not the whole chat suite: the Captain, 23 Dec 2026, "stop running the whole chat suite on every PR".
"""
import collections, os, re, subprocess, sys

LOOP = ("chat/lib/features/chat/providers/agent_loop_controller", "chat/lib/features/agent/", "chat/lib/features/artifacts/save/",
        "chat/lib/features/chat_api_tool/", "chat/lib/features/llm/", "chat/lib/features/skills/", "chat/lib/features/mcp/dispatch/",
        "chat/lib/features/chat/routing/")


def touches(paths):
    return [p for p in paths if p.startswith(LOOP)]


def folders(files):
    n = collections.Counter(f.split("/")[1] if f.count("/") > 1 else "top" for f in files)
    return ", ".join("%s %d" % x for x in n.most_common()) or "none"


def pick(listed, at_head, changed):
    want = set(listed) | {c for c in changed if c.endswith("_test.dart")}
    return sorted(want & at_head), sorted(want - at_head)


def users(imports, target="agent_loop_controller.dart"):
    """imports: {file under chat/: [what it imports, by base name]}. The test files that reach target, through helpers too."""
    reach, more = {target}, True
    while more:
        new = {os.path.basename(f) for f, i in imports.items() if reach & set(i) and not f.endswith("_test.dart")} - reach
        reach |= new; more = bool(new)
    return sorted(f for f, i in imports.items() if f.endswith("_test.dart") and reach & set(i))


def imports_at(repo, sha):
    """git grep ends 1 for no match, which is an error here: no test imports anything means we did not look."""
    out = collections.defaultdict(list)
    for x in git(repo, "grep", "-E", r"^(import|export) ", sha, "--", "chat/test"):
        m = re.match(r"[^:]+:chat/(test/[^:]+\.dart):(?:import|export) ['\"]([^'\"]+)['\"]", x)
        if m:
            out[m.group(1)].append(os.path.basename(m.group(2)))
    return out


def git(repo, *a):
    return subprocess.check_output(["git", "-C", repo, *a], text=True).split("\n")


def main():
    args = [a for a in sys.argv[1:] if a != "--users"]
    if not args or args[0].startswith("-"):
        print(__doc__); return 2
    sha, repo = args[0], (args[1] if len(args) > 1 else "/home/reviewer/src/sample_project6")
    here = os.path.join(os.path.dirname(os.path.abspath(__file__)), "chat-loop-files.txt")
    if "--users" in sys.argv:
        if git(repo, "merge-base", "origin/main", sha)[0] != git(repo, "rev-parse", sha + "^{commit}")[0]:
            print("REFUSED: --users is for a commit of main, not for one change (the Captain, 23 Dec 2026)", file=sys.stderr); return 2
        imp = imports_at(repo, sha)
        files, gone = pick(open(here).read().split() + users(imp), {f for f in imp if f.endswith("_test.dart")}, [])
        print("by folder: %s" % folders(files), file=sys.stderr)
        print("not at this commit: %s" % (gone or "none"), file=sys.stderr)
        print(" ".join(files)); return 0
    base = git(repo, "merge-base", "origin/main", sha)[0]
    head = {x[5:] for x in git(repo, "ls-tree", "-r", "--name-only", sha, "chat/test") if x.endswith("_test.dart")}
    changed = [x[5:] for x in git(repo, "diff", "--name-only", base, sha, "--", "chat/test") if x]
    loop = touches([x for x in git(repo, "diff", "--name-only", base, sha) if x])
    print("THE-LOOP: %s" % loop[0] if loop else "NOT-THE-LOOP: its own test files only", file=sys.stderr)
    files, gone = pick(open(here).read().split() if loop else [], head, changed)
    print("by folder: %s" % folders(files), file=sys.stderr)
    print("not at this commit: %s" % (gone or "none"), file=sys.stderr)
    print(" ".join(files))
    return 0


if __name__ == "__main__":
    sys.exit(main())
