#!/usr/bin/env python3
"""check-deb-manual-index.py: does a BUILT SAMPLECI package carry the chat's manual index, whole and with nothing extra?

In plain English: the chat's manual tools search one file, /usr/share/sampleci/manual-index/manuals.json. Without it an
installed server answers 503 MANUAL_INDEX_UNAVAILABLE to every manual question. This reads a built .deb (never the
source tree) and checks the index against the manuals the same package ships, so it proves what a customer installs.

Checks (each prints PASS or FAIL):
  C1 the index is in the package, as a regular file, mode 0644, at usr/share/sampleci/manual-index/manuals.json;
  C2 it is format 1 and holds exactly the three customer books: user, admin, api;
  C3 for each book, its pages are exactly the HTML pages the package ships for that book under
     usr/share/sampleci/docs/<user|admin|api>-manual/ (print, 404 and toc excluded, and index.html, mdBook's copy of the
     first chapter): the same names, so no page is missing and none comes from anywhere else. A forwarding page
     (mdBook's small "Redirecting..." page at a moved page's old address) needs no entry of its own, but only when the
     page it sends the reader to is shipped AND in the index;
  C4 nothing from the NDA pack: no page, image or book named for it in the index, and no NDA-pack path in the package;
  C5 each --expect page (book/page; default one known page per book) is there with words in it.

The oracle for C3 is the package's own shipped HTML books, built by mdbook from SUMMARY.md, not the index builder.

Usage:
  check-deb-manual-index.py <sampleci .deb> [--expect book/page ...]
  check-deb-manual-index.py --self-test     # synthetic packages: main's shape (no index) FAILS, the fixed shape PASSES
Exit: 0 PASS, 1 FAIL, 2 could not look (no dpkg-deb, an unreadable package). Last line:
  DEB-MANUAL-INDEX VERDICT=PASS|FAIL|NO-DATA books=<n> pages=<n> shipped_pages=<n> failed=<n>
"""
from __future__ import annotations

import json
import os
import posixpath
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile

INDEX = "usr/share/sampleci/manual-index/manuals.json"
DOCS = "usr/share/sampleci/docs"
BOOK_DIRS = {"user": "user-manual", "admin": "admin-manual", "api": "api-manual"}
SKIP_HTML = {"print.html", "404.html", "toc.html"}
DEFAULT_EXPECT = ["user/ai-assistant/chat-message-box", "admin/deployment/start-here", "api/rest/files"]
# mdBook's forwarding page: small, titled "Redirecting...", with one refresh tag. A page with words of its own is larger
# or titled otherwise, so it is never taken for one.
FORWARD_MAX_BYTES = 8192
FORWARD_TITLE = b"<title>Redirecting...</title>"
FORWARD = re.compile(rb'<meta\s+http-equiv="refresh"\s+content="0;\s*url=([^"]+)"', re.I)


class CouldNotLook(Exception):
    pass


def read_package(deb: str) -> tuple[dict[str, tarfile.TarInfo], bytes | None, dict[str, str]]:
    """(members by normalised path, the index bytes or None, the address each forwarding page sends the reader to)."""
    if not shutil.which("dpkg-deb"):
        raise CouldNotLook("dpkg-deb is not installed")
    # Streamed: the uncompressed tree of a real package is gigabytes, so it is never held in memory.
    proc = subprocess.Popen(["dpkg-deb", "--fsys-tarfile", deb], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    members, index, forwards = {}, None, {}
    try:
        with tarfile.open(fileobj=proc.stdout, mode="r|") as tar:
            for m in tar:
                name = m.name[2:] if m.name.startswith("./") else m.name
                name = name.rstrip("/")
                members[name] = m
                if name == INDEX and m.isfile():
                    f = tar.extractfile(m)
                    index = f.read() if f else None
                elif (m.isfile() and m.size <= FORWARD_MAX_BYTES
                      and name.startswith(DOCS + "/") and name.endswith(".html")):
                    f = tar.extractfile(m)
                    page = f.read() if f else b""
                    to = FORWARD.search(page)
                    if to and FORWARD_TITLE in page:
                        forwards[name] = to.group(1).decode(errors="replace")
    except tarfile.TarError as e:
        proc.kill()
        raise CouldNotLook(f"{deb} is not a readable package ({e})")
    finally:
        err = proc.stderr.read() if proc.stderr else b""
        rc = proc.wait()
    if rc != 0:
        raise CouldNotLook(f"dpkg-deb could not read {deb}: {err.decode(errors='replace')[-300:]}")
    return members, index, forwards


def shipped_pages(members: dict[str, tarfile.TarInfo], book: str) -> set[str]:
    root = f"{DOCS}/{BOOK_DIRS[book]}/"
    out = set()
    for name, m in members.items():
        if not (m.isfile() and name.startswith(root) and name.endswith(".html")):
            continue
        rel = name[len(root):]
        if rel in SKIP_HTML:
            continue
        out.add(rel[: -len(".html")])
    return out


def good_forwards(forwards: dict[str, str], book: str, shipped: set[str], indexed: set[str]) -> set[str]:
    """The book's forwarding pages whose target page is shipped in the same book and is in the index."""
    root = f"{DOCS}/{BOOK_DIRS[book]}/"
    out = set()
    for name, url in forwards.items():
        path = url.split("#", 1)[0]
        if not name.startswith(root) or not path.endswith(".html"):
            continue
        rel = name[len(root):]
        target = posixpath.normpath(posixpath.join(posixpath.dirname(rel), path))[: -len(".html")]
        if target in shipped and target in indexed:
            out.add(rel[: -len(".html")])
    return out


def check(deb: str, expect: list[str]) -> int:
    fails: list[str] = []

    def result(ok: bool, what: str) -> None:
        print(f"  {'PASS' if ok else 'FAIL'} {what}")
        if not ok:
            fails.append(what)

    try:
        members, raw, forwards = read_package(deb)
    except CouldNotLook as e:
        print(f"could not look: {e}")
        print("DEB-MANUAL-INDEX VERDICT=NO-DATA books=0 pages=0 shipped_pages=0 failed=0")
        return 2
    shipped = {b: shipped_pages(members, b) for b in BOOK_DIRS}
    n_shipped = sum(len(v) for v in shipped.values())
    if n_shipped == 0:
        print(f"could not look: the package ships no manual HTML under {DOCS} (not a SAMPLECI server package?)")
        print("DEB-MANUAL-INDEX VERDICT=NO-DATA books=0 pages=0 shipped_pages=0 failed=0")
        return 2
    m = members.get(INDEX)
    result(raw is not None and m is not None and m.isfile(), f"C1 {INDEX} is in the package")
    if raw is None or m is None:
        print(f"DEB-MANUAL-INDEX VERDICT=FAIL books=0 pages=0 shipped_pages={n_shipped} failed={len(fails)}")
        return 1
    result((m.mode & 0o777) == 0o644, f"C1 it is mode 0644 (is {oct(m.mode & 0o777)})")
    try:
        idx = json.loads(raw)
    except ValueError as e:
        result(False, f"C2 it is JSON ({e})")
        print(f"DEB-MANUAL-INDEX VERDICT=FAIL books=0 pages=0 shipped_pages={n_shipped} failed={len(fails)}")
        return 1
    books = set((idx.get("books") or {}).keys())
    pages = idx.get("pages") or {}
    result(idx.get("format") == 1, f"C2 format 1 (is {idx.get('format')!r})")
    result(books == set(BOOK_DIRS), f"C2 books are exactly user, admin, api (are {sorted(books)})")
    for b in sorted(BOOK_DIRS):
        mine = {pid.split("/", 1)[1] for pid, p in pages.items() if pid.startswith(b + "/") and p.get("book") == b}
        # mdBook writes index.html as a copy of the book's first chapter, which the index holds under its own name.
        forwarded = good_forwards(forwards, b, shipped[b], mine) - mine
        missing, extra = shipped[b] - mine - {"index"} - forwarded, mine - shipped[b]
        result(not missing and not extra,
               f"C3 {b}: {len(mine)} indexed pages match the {len(shipped[b])} shipped HTML pages"
               + (f" ({len(forwarded)} of them forward to an indexed page)" if forwarded else "")
               + (f" (missing {sorted(missing)[:5]})" if missing else "")
               + (f" (not shipped {sorted(extra)[:5]})" if extra else ""))
    stray = [pid for pid, p in pages.items() if p.get("book") not in BOOK_DIRS or pid.split("/", 1)[0] not in BOOK_DIRS]
    result(not stray, f"C3 every page belongs to one of the three books ({len(stray)} do not)")
    nda_index = [pid for pid, p in pages.items()
                 if "nda" in pid.lower().split("/")[0] or "nda-pack" in pid.lower()
                 or any("nda-pack" in str(i).lower() for i in (p.get("images") or []))]
    result(not nda_index and not any("nda" in b.lower() for b in books),
           f"C4 no NDA-pack page or image in the index ({len(nda_index)} found)")
    nda_pkg = [n for n in members if "nda-pack" in n.lower() or "sampleci-manual-nda-" in n or "sampleci-manual-md-" in n]
    result(not nda_pkg, f"C4 no NDA-pack or index work file in the package ({nda_pkg[:3]})")
    for e in expect:
        p = pages.get(e) or {}
        result(bool((p.get("markdown") or "").strip()), f"C5 {e} is in the index with its words")
    print(f"DEB-MANUAL-INDEX VERDICT={'FAIL' if fails else 'PASS'} books={len(books)} pages={len(pages)} "
          f"shipped_pages={n_shipped} failed={len(fails)}")
    return 1 if fails else 0


def _deb(tmp: str, name: str, files: dict[str, tuple[bytes, int]]) -> str:
    root = os.path.join(tmp, name)
    os.makedirs(os.path.join(root, "DEBIAN"))
    with open(os.path.join(root, "DEBIAN", "control"), "w") as f:
        f.write("Package: sampleci\nVersion: 0.0.1\nArchitecture: all\nMaintainer: test\nDescription: test\n")
    for rel, (data, mode) in files.items():
        p = os.path.join(root, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "wb") as f:
            f.write(data)
        os.chmod(p, mode)
    out = os.path.join(tmp, name + ".deb")
    r = subprocess.run(["dpkg-deb", "--root-owner-group", "-b", root, out], capture_output=True)
    if r.returncode != 0:
        raise CouldNotLook(r.stderr.decode(errors="replace"))
    return out


def self_test() -> int:
    if not shutil.which("dpkg-deb"):
        print("could not look: dpkg-deb is not installed")
        return 2
    tmp = tempfile.mkdtemp(prefix="deb-manual-index-")
    try:
        html = {
            f"{DOCS}/user-manual/index.html": (b"<p>x</p>", 0o644),
            f"{DOCS}/user-manual/ai-assistant/chat-message-box.html": (b"<p>x</p>", 0o644),
            f"{DOCS}/user-manual/print.html": (b"<p>x</p>", 0o644),
            f"{DOCS}/admin-manual/index.html": (b"<p>x</p>", 0o644),
            f"{DOCS}/admin-manual/deployment/start-here.html": (b"<p>x</p>", 0o644),
            f"{DOCS}/api-manual/index.html": (b"<p>x</p>", 0o644),
            f"{DOCS}/api-manual/rest/files.html": (b"<p>x</p>", 0o644),
        }

        def index(pages: dict, books=("user", "admin", "api")) -> bytes:
            return json.dumps({"format": 1, "books": {b: {"title": b} for b in books}, "pages": pages}).encode()

        good = {
            "user/index": {"book": "user", "markdown": "Welcome", "images": []},
            "user/ai-assistant/chat-message-box": {"book": "user", "markdown": "The message box", "images": []},
            "admin/index": {"book": "admin", "markdown": "Admin", "images": []},
            "admin/deployment/start-here": {"book": "admin", "markdown": "Start here", "images": []},
            "api/index": {"book": "api", "markdown": "API", "images": []},
            "api/rest/files": {"book": "api", "markdown": "Files", "images": []},
        }
        def forward(to: str) -> tuple[bytes, int]:
            return (b'<html><head><title>Redirecting...</title>\n<meta http-equiv="refresh" content="0; URL='
                    + to.encode() + b'">\n</head><body></body></html>', 0o644)

        old_page = f"{DOCS}/user-manual/ai-assistant/old-name.html"
        whole = {**html, INDEX: (index(good), 0o644)}
        arms = [
            ("refused: main's shape, manuals with no index", 1, html),
            ("accepted: the index matches the shipped books", 0, {**html, INDEX: (index(good), 0o644)}),
            ("refused: a shipped page missing from the index", 1,
             {**html, INDEX: (index({k: v for k, v in good.items() if k != "admin/deployment/start-here"}), 0o644)}),
            ("accepted: a forwarding page to a page that is shipped and in the index", 0,
             {**whole, old_page: forward("chat-message-box.html")}),
            ("accepted: a forwarding page to a heading of a page in another folder", 0,
             {**whole, f"{DOCS}/api-manual/old/files.html": forward("../rest/files.html#read")}),
            ("refused: a forwarding page that points nowhere", 1, {**whole, old_page: forward("ghost.html")}),
            ("refused: a really missing page beside a good forwarding page", 1,
             {**whole, old_page: forward("chat-message-box.html"),
              f"{DOCS}/user-manual/ai-assistant/lost.html": (b"<p>x</p>", 0o644)}),
            ("refused: a page with words of its own and a refresh tag, not in the index", 1, {**whole, old_page: (
                b'<title>Real</title><meta http-equiv="refresh" content="0; URL=chat-message-box.html"><p>words</p>',
                0o644)}),
            ("refused: an indexed page the package does not ship", 1, {**html, INDEX: (index({**good, "user/ghost": {
                "book": "user", "markdown": "x", "images": []}}), 0o644)}),
            ("refused: an NDA-pack page in the index", 1, {**html, INDEX: (index({**good, "nda/secrets": {
                "book": "nda", "markdown": "x", "images": []}}, books=("user", "admin", "api", "nda")), 0o644)}),
            ("refused: the NDA pack staged in the package", 1,
             {**html, INDEX: (index(good), 0o644), f"{DOCS}/nda-pack/index.html": (b"x", 0o644)}),
            ("refused: the index is writable by its group", 1, {**html, INDEX: (index(good), 0o664)}),
            ("refused a non-server package (no manuals)", 2, {"usr/bin/x": (b"x", 0o755)}),
        ]
        bad = 0
        for i, (name, want, files) in enumerate(arms):
            deb = _deb(tmp, f"arm{i}", files)
            with open(os.devnull, "w") as null:
                old = sys.stdout
                sys.stdout = null
                try:
                    got = check(deb, DEFAULT_EXPECT)
                finally:
                    sys.stdout = old
            ok = got == want
            bad += not ok
            print(f"  {'PASS' if ok else 'FAIL'} {name}: exit {got}" + (", as wanted" if ok else f", wanted {want}"))
        print(f"DEB-MANUAL-INDEX SELF-TEST {'PASS' if not bad else 'FAIL'} arms={len(arms)} failed={bad}")
        # The build train's signer credits a self-test row only by this exact last line.
        print(f"check-deb-manual-index.py --self-test: passed={len(arms) - bad} failed={bad}")
        return 1 if bad else 0
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def main(argv: list[str]) -> int:
    if argv == ["--self-test"]:
        return self_test()
    if not argv or argv[0].startswith("-"):
        print(__doc__.split("Usage:")[1].split("Exit:")[0], file=sys.stderr)
        return 2
    deb, rest, expect = argv[0], argv[1:], []
    while rest:
        if rest[0] == "--expect" and len(rest) > 1:
            expect.append(rest[1])
            rest = rest[2:]
        else:
            print(f"unknown argument {rest[0]!r}", file=sys.stderr)
            return 2
    return check(deb, expect or DEFAULT_EXPECT)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
