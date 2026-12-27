#!/usr/bin/env python3
"""quick_manifest.py: the quick form of the package-list check (A326; the observer's terms of 27 Dec 2026 16:16 AEDT). DRAFT, installed nowhere.

It reads git objects only: no build, no checkout, nothing written. It says one thing: a file that a change ADDS under deploy/ or scripts/, that the
package most likely ships, and that deploy/sampleci/package-manifest.tsv does not list. A new file is said when its name is not in the list and EITHER
  (1) scripts/build-sampleci-package.sh names it where it copies (a line with cp, install, ln or mv, or the list of a `for`; not where it runs it), OR
  (2) every other file of its kind (same ending) in its folder is in the list, and there are at least two of them.
It does NOT see: a wrong mode, a listed file that nothing ships, an old file that the build script begins to ship, a file shipped under another name,
a new file whose name the list already holds at another path. The whole check (check-sampleci-package-manifest.sh --build, about two hours) sees those;
it stays in the daily full run and before a cut.

  quick_manifest.py --repo <clone> --base <commit> --head <commit>     exit 0 nothing to say, 1 a file is missing in the list, 2 could not read
  quick_manifest.py --repo <clone> --replay <main tip> --since 2026-12-19
  quick_manifest.py --self-test
"""
import argparse, fnmatch, os, re, subprocess, sys, tempfile
LIST = "deploy/sampleci/package-manifest.tsv"
BUILD = "scripts/build-sampleci-package.sh"


class Unread(Exception):
    pass


def git(repo, *a):
    r = subprocess.run(["git", "-C", repo, *a], capture_output=True, text=True, errors="replace", timeout=60)
    if r.returncode:
        raise Unread(f"git {' '.join(a)[:120]}: {r.stderr.strip()[:160]}")
    return r.stdout


def listed(text):
    """(names of the listed files, name patterns of the listed globs) of the package list."""
    names, globs = set(), []
    for line in text.split("\n"):
        p = line.split("\t")
        if line.startswith("#") or len(p) < 4:
            continue
        if p[1] in ("f", "f?", "l"):
            names.add(os.path.basename(p[3]))
        elif p[1] == "glob":
            globs.append(os.path.basename(p[3]))
    if not names:
        raise Unread("the package list holds no file row")
    return names, globs


def copies(text):
    """The lines of the build script that copy something, or list what a loop goes over; comments out, continued lines joined."""
    text = "\n".join(l for l in text.split("\n") if not l.lstrip().startswith("#")).replace("\\\n", " ")
    return "\n".join(l for l in text.split("\n") if re.search(r"(^|[\s;&|(])(cp|install|ln|mv)\s|^\s*for\s+\w+\s+in\s", l))


def missing(repo, base, head):
    """[(path, why)] of the files that base..head adds and the list at head lacks."""
    added = [x for x in git(repo, "diff", "--no-renames", "--name-only", "--diff-filter=A", base, head, "--", "deploy", "scripts").split("\n") if x]
    if not added:
        return []
    names, globs = listed(git(repo, "show", f"{head}:{LIST}"))
    code = copies(git(repo, "show", f"{head}:{BUILD}"))
    new, out, folder = {os.path.basename(a) for a in added}, [], {}
    for a in added:
        d, n = os.path.split(a)
        if n in names or any(fnmatch.fnmatch(n, g) for g in globs):
            continue
        if re.search(r"(?<![\w.-])" + re.escape(n) + r"(?![\w.-])", code):
            out.append((a, "the build script copies it"))
            continue
        if d not in folder:
            folder[d] = [os.path.basename(x) for x in git(repo, "ls-tree", "--name-only", head, d + "/").split("\n") if x]
        kind = [s for s in folder[d] if s not in new and os.path.splitext(s)[1] == os.path.splitext(n)[1]]
        if len(kind) >= 2 and all(s in names for s in kind):
            out.append((a, f"all {len(kind)} other {os.path.splitext(n)[1] or 'plain'} files of its folder are in the list"))
    return out


def replay(repo, tip, since):
    said = 0
    commits = git(repo, "log", "--first-parent", f"--since={since}", "--format=%H", tip).split()
    for c in commits:
        r = missing(repo, c + "^1", c)
        if r:
            said += 1
            print(git(repo, "log", "-1", "--format=%h %cI %s", c).strip()[:120])
            for a, w in r:
                print("    ", a, "|", w)
    print(f"REPLAY {len(commits)} commits of main since {since}: {said} said")


def self_test():
    n = bad = 0
    with tempfile.TemporaryDirectory() as t:
        g = lambda *a: git(t, "-c", "user.name=t", "-c", "user.email=t@t", *a)

        def put(p, s):
            os.makedirs(os.path.dirname(f"{t}/{p}"), exist_ok=True)
            open(f"{t}/{p}", "w").write(s)
        row = lambda *names: "".join(f"deb\tf\t0644\tusr/share/{x}\n" for x in names)
        g("init", "-q", "-b", "m")
        put(LIST, "# section\tkind\tmode\tpath\n" + row("a.service", "b.service", "a.test.yml", "b.test.yml", "one.conf") + "deb\tglob\t0644\tusr/share/rules/*.rule\n")
        put(BUILD, "# old.service is not shipped\ncp deploy/sampleci/a.service x\n")
        for f in ("a.service", "b.service", "c.service", "one.conf", "t/a.test.yml", "t/b.test.yml"):
            put("deploy/sampleci/" + f, "x")
        put("scripts/x.sh", "x"); put("scripts/y.sh", "x")
        g("add", "-A"); g("commit", "-qm", "base"); base = g("rev-parse", "HEAD").strip()
        L, B = open(f"{t}/{LIST}").read(), open(f"{t}/{BUILD}").read()

        def case(what, files, want):
            nonlocal n, bad
            g("checkout", "-q", "-f", base); g("clean", "-qfd")
            for p, s in files.items():
                put(p, s)
            g("add", "-A"); g("commit", "-qm", what, "--allow-empty")
            got = [a for a, _ in missing(t, base, g("rev-parse", "HEAD").strip())]
            n += 1; bad += got != want
            print("ok  " if got == want else "FAIL", what, "" if got == want else f"got {got} want {want}")
        case("nothing added", {"deploy/sampleci/a.service": "y"}, [])
        case("(1) a new unit the build script copies, not in the list", {"deploy/sampleci/n.service": "x", BUILD: B + "cp deploy/sampleci/n.service x\n"}, ["deploy/sampleci/n.service"])
        case("(1) the same with its row in the list", {"deploy/sampleci/n.service": "x", BUILD: B + "cp deploy/sampleci/n.service x\n", LIST: L + row("n.service")}, [])
        case("(1) copied by a loop over a continued list", {"scripts/n.sh": "x", BUILD: B + "for f in scripts/x.sh \\\n    scripts/n.sh; do cp $f x; done\n"}, ["scripts/n.sh"])
        case("(1) a script it only runs is not shipped", {"scripts/n.sh": "x", BUILD: B + "bash scripts/n.sh --check\n"}, [])
        case("(1) named only in a comment", {"deploy/sampleci/old.service": "x"}, [])
        case("(1) a longer name that contains it does not count", {"scripts/n.sh": "x", BUILD: B + "cp scripts/run-n.sh x\n"}, [])
        case("(2) every other file of its kind there is listed", {"deploy/sampleci/t/n.test.yml": "x"}, ["deploy/sampleci/t/n.test.yml"])
        case("(2) one file of its kind there is not listed", {"deploy/sampleci/n.service": "x"}, [])
        case("(2) a single other file is no pattern", {"deploy/sampleci/n.conf": "x"}, [])
        case("a listed glob covers it", {"deploy/sampleci/n.rule": "x", BUILD: B + "cp deploy/sampleci/n.rule x\n"}, [])
        case("a test script nobody ships", {"scripts/test-n.sh": "x"}, [])
        case("outside deploy/ and scripts/", {"docs/n.service": "x"}, [])
        case("two new files at once do not hide each other", {"deploy/sampleci/t/n.test.yml": "x", "deploy/sampleci/t/o.test.yml": "x"}, ["deploy/sampleci/t/n.test.yml", "deploy/sampleci/t/o.test.yml"])
        for what, head in (("an unknown commit is unreadable, not clean", "f" * 40),):
            n += 1
            try:
                missing(t, base, head); bad += 1; print("FAIL", what)
            except Unread:
                print("ok  ", what)
        g("checkout", "-q", "-f", base); put(LIST, "# empty\n"); put("deploy/sampleci/n.service", "x"); g("add", "-A"); g("commit", "-qm", "e")
        n += 1
        try:
            missing(t, base, g("rev-parse", "HEAD").strip()); bad += 1; print("FAIL an empty list is unreadable")
        except Unread:
            print("ok   an empty list is unreadable")
    print(f"SELF-TEST {n} cases, {bad} wrong")
    return 1 if bad else 0


def main():
    p = argparse.ArgumentParser(); p.add_argument("--repo", default="."); p.add_argument("--base"); p.add_argument("--head")
    p.add_argument("--replay"); p.add_argument("--since", default="2026-12-19"); p.add_argument("--self-test", action="store_true")
    a = p.parse_args()
    if a.self_test:
        return self_test()
    try:
        if a.replay:
            replay(a.repo, a.replay, a.since)
            return 0
        if not (a.base and a.head):
            p.error("--base and --head")
        r = missing(a.repo, a.base, a.head)
    except (Unread, subprocess.TimeoutExpired) as e:
        print(f"QUICK-LIST UNREAD: {e}")
        return 2
    for x, w in r:
        print(f"QUICK-LIST MISSING {x}: {w}; add its row to {LIST}")
    print(f"QUICK-LIST {'RED' if r else 'CLEAN'} {a.head[:10]}")
    return 1 if r else 0


if __name__ == "__main__":
    sys.exit(main())
