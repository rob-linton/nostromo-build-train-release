#!/usr/bin/env python3
"""Which test programs failed in red full test-suite rows. Read-only (the event store; the row logs on the build hosts).

The failing programs are read from the row log's own verdict lines, "GATEEV-BAD   [FAIL rc=N n=M] <program>": the log
prints test result lines without the program each belongs to, so a result line cannot be attributed by the "Running"
line before it (8 Dec: this script's first form did that and blamed one program for 58 reds that were not its).

For each red row: its change, its head, the failing programs. A program is called COMMON when it fails in the rows of
at least --common different changes in the window (default 3): the mark of a red inherited from the branch, not made by
the change. A row is "inherited only" when every program it fails is common.

usage: tl_reds.py [hours=24] [--common 3] [--list]
"""
import collections
import json
import os
import re
import sqlite3
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "lib"))
import trainlib as T   # noqa: E402

STATE = os.path.expanduser(os.environ.get("TRAIN_V3_STATE", "~/train-v3"))
TL_TAG = re.compile(r'^(l[0-9]tl[0-9]|cover[0-9]+gf384|crall)')


def parse_fail_lines(text):
    """Pure. The text printed for one row ("<tag> FAIL <program> <n>" lines) -> {program: failed tests}."""
    out = {}
    for ln in text.split("\n"):
        m = re.match(r"\S+ FAIL (\S+) (\d+)$", ln.strip())
        if m:
            out[m.group(1)] = max(out.get(m.group(1), 0), int(m.group(2)))
    return out


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    hours = float(args[0]) if args else 24.0
    common_n = int(sys.argv[sys.argv.index("--common") + 1]) if "--common" in sys.argv else 3
    now = int(time.time())
    c = sqlite3.connect("file:" + os.path.join(STATE, "state.db") + "?mode=ro", uri=True, timeout=30)
    rows = []
    for tag, host, pr, sha, st, en, steps in c.execute("select tag, host, pr, sha, started_at, ended_at, steps from rows where started_at is not null and ended_at is not null and cast(ended_at as integer) >= ?", (now - int(hours * 3600),)):
        if not TL_TAG.match(tag):
            continue
        try:
            red = any(s and s[0] not in (0, "0") for s in json.loads(steps or "[]"))
        except ValueError:
            red = False
        rows.append({"tag": tag, "host": host, "pr": pr, "sha": sha or "", "st": int(st), "en": int(en), "red": red})
    red = [r for r in rows if r["red"]]
    fails = {}
    for host in sorted({r["host"] for r in red}):
        tags = [r["tag"] for r in red if r["host"] == host]
        script = "cd ~/review_lane/detached 2>/dev/null || exit 0\nfor t in " + " ".join(tags) + r'''; do f=$t.log; [ -f "$f" ] || { echo "$t NOLOG"; continue; }
  grep -a "GATEEV-BAD *\[FAIL rc=[0-9]* n=[0-9]*\]" "$f" | sed "s/.*\[FAIL rc=[0-9]* n=\([0-9]*\)\] \([^ ]*\).*/$t FAIL \2 \1/" | sort -u
  grep -a -m1 "GATEEV-VERDICT" "$f" | cut -c1-150 | sed "s/^/$t VERDICT /"; done'''
        rc, out, err = T.ssh_host(host, script, timeout=150)
        for r in red:
            if r["host"] == host:
                mine = "\n".join(ln for ln in out.split("\n") if ln.startswith(r["tag"] + " "))
                r["nolog"] = (r["tag"] + " NOLOG") in mine
                r["fails"] = parse_fail_lines(mine)
                r["verdict"] = next((ln.split(" VERDICT ", 1)[1] for ln in mine.split("\n") if " VERDICT " in ln), "")
    by_prog = collections.defaultdict(set)
    for r in red:
        for p in r.get("fails", {}):
            by_prog[p].add(r["pr"])
    common = {p for p, prs in by_prog.items() if len(prs) >= common_n}
    z = lambda t: time.strftime("%d %b %H:%MZ", time.gmtime(t))
    print("Full test-suite rows ended %s to %s (%.0f h): %d, red by step %d" % (z(now - int(hours * 3600)), z(now), hours, len(rows), len(red)))
    print("Failing test programs (from the logs' own verdict lines), by how many red rows and how many different changes:")
    cnt = collections.Counter(p for r in red for p in r.get("fails", {}))
    for p, n in cnt.most_common(14):
        print("   %-52s rows %3d  changes %3d  %s" % (p[:52], n, len(by_prog[p]), "COMMON" if p in common else ""))
    k = collections.Counter()
    mins = collections.Counter()
    for r in red:
        f = set(r.get("fails", {}))
        kind = ("log gone" if r.get("nolog") else "no failing program named in the log" if not f
                else "inherited only (every failing program is common)" if f <= common else "something of its own")
        r["kind"] = kind
        k[kind] += 1
        mins[kind] += (r["en"] - r["st"]) / 60.0
    for kind, n in k.most_common():
        print("  %-52s %3d rows, %5.0f row-minutes (%.0f row-hours)" % (kind, n, mins[kind], mins[kind] / 60))
    if "--list" in sys.argv:
        for r in sorted(red, key=lambda r: r["en"]):
            print("   %s #%s %s %-30s %-16s %s" % (z(r["en"]), r["pr"], r["sha"][:8], r["tag"][:30], r["kind"][:16], ", ".join("%s(%d)" % (p[:34], n) for p, n in sorted(r.get("fails", {}).items())) or r.get("verdict", "")[:70]))
    return red, common


if __name__ == "__main__":
    main()
