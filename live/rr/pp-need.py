#!/usr/bin/env python3
"""pp-need.py <clone> <proved-tip> <new-tip>: does the release backend pre-proof (cut33pp) need a new run at <new-tip>?
XO 1 Dec (observer 04:53 direction): launch only when a file the proof builds or reads changed since the last tip with a
proof finished or running. The file set is the repo CI's own "Detect Rust changes" regex (read from .github/workflows/
ci.yml AT <new-tip>, so it tracks the CI), WIDENED (never narrowed) with:
  - every out-of-backend repo path that backend/ code names as a string literal and that exists at <new-tip>
    (docs the tests check, fixtures, deploy files, chat/frontend contract files, scripts the tests call), matched
    exactly or as a directory prefix;
  - backend/migrations, tools/ Rust crates (.rs/Cargo covered by the CI regex), the test harness scripts the proof runs
    (scripts/nextest-*, scripts/test-lane.sh, scripts/build-lock.sh, scripts/ci-isolated-test-runner.sh), rust-toolchain*.
Prints "NEED <file>" (first matching file) and exits 0; "DOCLINKS <file>" and exits 3 when the only tested files changed\nare manual pages / doc links that only the doc-link tests read (run those tests, not the full proof); or\n"SKIP n=<files changed>" and exits 1. Exit 2 = could not
look (the caller then LAUNCHES: an unknown runs the proof).
"""
import re, subprocess, sys

EXTRA = re.compile(r"^(backend/|scripts/nextest-|scripts/test-lane\.sh$|scripts/build-lock\.sh$|"
                   r"scripts/ci-isolated-test-runner\.sh$|rust-toolchain)")
LIT = re.compile(r'"/?((?:\.\./)*(?:docs|Documentation|scripts|deploy|tools|frontend|chat|packages|\.claude|e2e|keyservice|'
                 r'config|fixtures|test-data|testdata|tests|test)(?:/[A-Za-z0-9_./-]+)?)"')
# review HIGH-2: a bare top-level dir a test walks (root.join("deploy")) is a prefix too; other bare tops are too wide
TOP_WALKED = {"deploy", "tests"}


def git(g, *a):
    return subprocess.run(["git", "-C", g, *a], capture_output=True, text=True, check=True).stdout


def ci_regex(g, tip):
    y = git(g, "show", f"{tip}:.github/workflows/ci.yml")
    for line in y.splitlines():
        if "grep -qE" in line and "rust=true" not in line and r"\.rs$" in line:
            m = re.search(r"grep -qE '([^']+)'", line)
            if m:
                return re.compile(m.group(1))
    raise RuntimeError("Detect Rust changes regex not found in ci.yml")


def named_paths(g, tip):
    out = subprocess.run(["git", "-C", g, "grep", "-hoE", LIT.pattern.replace('(?:', '(').replace('\\"', '"'), tip,
                          "--", "backend/"], capture_output=True, text=True).stdout
    cand = set()
    for m in re.finditer(r'"/?((?:\.\./)*)([^"]+)"', out):
        cand.add(m.group(2).rstrip("/"))
    tree = set(git(g, "ls-tree", "-r", "--name-only", tip).split("\n"))
    dirs = {p.rsplit("/", i)[0] for p in tree for i in range(1, p.count("/") + 1)}
    files = {c for c in cand if c in tree}
    # a bare top dir (docs/) is too wide; a manual's src root is replaced by the exact pages the link tests check
    pref = {c + "/" for c in cand if c in dirs and (c.count("/") >= 1 or c in TOP_WALKED) and c not in MOUNT.values()}
    return files, pref


MOUNT = {"docs": "docs/user-manual/src", "admin-docs": "docs/admin-manual/src", "api-manual": "docs/api-manual/src"}
LINK = r"/(docs|admin-docs|api-manual)/[A-Za-z0-9_./-]+\.html"
LINK_ANY = LINK + r"|docsPath"  # review HIGH-3: Dart docsPath: arguments name user-manual pages with no mount
LINK_SRC = ["backend/crates", "tools", "frontend/lib", "chat/lib", "packages"]


def linked_pages(g, tip):
    """The manual pages the doc-link tests (pr_2026_11_21_in_product_doc_links / preflight_doc_links) check: every
    /<mount>/<page>.html the product source names, as <book>/src/<page>.md, plus each book's SUMMARY/README/index."""
    out = subprocess.run(["git", "-C", g, "grep", "-hoE", LINK, tip, "--", *LINK_SRC], capture_output=True, text=True).stdout
    pages = set()
    for m in re.finditer(r"/(docs|admin-docs|api-manual)/([A-Za-z0-9_./-]+)\.html", out):
        pg = m.group(2)
        pages.add(f"{MOUNT[m.group(1)]}/{pg}.md")
        if pg.endswith("index"):
            pages.add(f"{MOUNT[m.group(1)]}/{pg[:-5]}README.md")
    for b in MOUNT.values():
        pages.update({f"{b}/SUMMARY.md", f"{b}/README.md", f"{b}/index.md"})
    return pages


def link_moved(g, old, new, f):
    """A Dart/Rust-link source change matters to the doc-link tests only when its diff adds or removes a doc link."""
    d = subprocess.run(["git", "-C", g, "diff", f"{old}..{new}", "--", f], capture_output=True, text=True).stdout
    return any(l[:1] in "+-" and not l.startswith(("+++", "---")) and re.search(LINK_ANY, l) for l in d.splitlines())


def main():
    if len(sys.argv) != 4:
        print(__doc__, file=sys.stderr); return 2
    g, old, new = sys.argv[1:]
    try:
        rx = ci_regex(g, new)
        files, pref = named_paths(g, new)
        links = linked_pages(g, new) | linked_pages(g, old)
        changed = [f for f in git(g, "diff", "--name-only", f"{old}..{new}").split("\n") if f]
    except Exception as e:
        print(f"PP-NEED COULD-NOT-LOOK {type(e).__name__}: {str(e)[:200]}", file=sys.stderr); return 2
    doc = None
    for f in changed:
        if rx.search(f) or EXTRA.search(f) or f in files or any(f.startswith(p) for p in pref):
            print(f"NEED {f}"); return 0
        if doc is None and (f in links or re.match(r"docs/[^/]+/src/", f) or (f.startswith(("frontend/lib/", "chat/lib/", "packages/")) and link_moved(g, old, new, f))):
            doc = f
    if doc:  # only the doc-link tests read it: a doc-links row, not the full backend proof
        print(f"DOCLINKS {doc}"); return 3
    print(f"SKIP n={len(changed)}"); return 1


if __name__ == "__main__":
    sys.exit(main())
