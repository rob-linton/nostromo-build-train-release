#!/usr/bin/env python3
"""cut_watch_check.py: read-only check of the build train's cut-watch list against one cut head.

Usage: cut_watch_check.py <cut-head40>   (run with python3 -I; stdlib only)

A record APPLIES to the cut only when the PR's merge commit is an ancestor of the cut head.
An applicable record CLEARS only on evidence: an ended row in state.db whose sha contains the
merge commit, where the record's step ran with rc 0 (and, for named items, every named test shows
`test ... ok` in that row's log). There is no override flag.

Exit: 0 no OPEN; 1 any OPEN or UNKNOWN; 2 cannot look.
Env overrides (tests): CUTWATCH_TSV CUTWATCH_DB CUTWATCH_REPO CUTWATCH_LOG_DIR CUTWATCH_GH CUTWATCH_BH
"""
import json
import os
import re
import shlex
import sqlite3
import subprocess
import sys

TSV = os.environ.get("CUTWATCH_TSV", "/var/tmp/example-lane/rr/cut-watch.tsv")
DB = os.environ.get("CUTWATCH_DB", "/home/reviewer/train-v3/state.db")
REPO = os.environ.get("CUTWATCH_REPO", "/home/reviewer/src/sample_project6")
LOG_DIR = os.environ.get("CUTWATCH_LOG_DIR", "")
GH = os.environ.get("CUTWATCH_GH", "gh")
BH = os.environ.get("CUTWATCH_BH", "/var/tmp/lane-fleet/bh.sh")

HEX40 = re.compile(r"^[0-9a-f]{40}$")
SAFE = re.compile(r"^[A-Za-z0-9._-]+$")
TRUNC_AT = 1490          # the writer cuts items at 1500 chars; >= 1490 is treated as cut
VS_STEP = "T:check-vector-security-suites"   # rule (a): its green suite summary may stand in for per-test lines
MERGE_SLACK = 3600       # rows started this long before the merge commit's date are skipped (prune only)


class CannotLook(Exception):
    pass


def git(*args, timeout=120):
    return subprocess.run(["git", "-C", REPO, *args], stdin=subprocess.DEVNULL,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=timeout)


_have = {}
_fetched = set()


def have_commit(sha):
    """True if sha is a local commit; tries one `git fetch -q origin <sha>` if it is not."""
    if sha in _have:
        return _have[sha]
    ok = git("cat-file", "-e", sha + "^{commit}").returncode == 0
    if not ok and sha not in _fetched:
        _fetched.add(sha)
        try:
            git("fetch", "-q", "origin", sha, timeout=180)
        except subprocess.TimeoutExpired:
            pass
        ok = git("cat-file", "-e", sha + "^{commit}").returncode == 0
    _have[sha] = ok
    return ok


_anc = {}


def is_ancestor(a, b):
    """True / False, or None when git cannot say."""
    key = (a, b)
    if key not in _anc:
        if not (have_commit(a) and have_commit(b)):
            _anc[key] = None
        else:
            rc = git("merge-base", "--is-ancestor", a, b).returncode
            _anc[key] = True if rc == 0 else False if rc == 1 else None
    return _anc[key]


def commit_time(sha):
    r = git("log", "-1", "--format=%ct", sha)
    try:
        return int(r.stdout.strip())
    except ValueError:
        return None


def open_db():
    if not os.path.isfile(DB):
        raise CannotLook("db missing: %s" % DB)
    try:
        con = sqlite3.connect("file:%s?mode=ro" % DB, uri=True)
        con.execute("SELECT tag, sha, state, steps, started_at, ended_at, host, stem, sha8 FROM rows LIMIT 1").fetchall()
        con.execute("SELECT pr, merge_commit FROM changes LIMIT 1").fetchall()
    except sqlite3.Error as e:
        raise CannotLook("db unreadable: %s" % e)
    return con


_merge = {}


def merge_commit(con, pr):
    """('sha', None) | ('', 'why not merged') | (None, 'why unknown')."""
    if pr in _merge:
        return _merge[pr]
    row = con.execute("SELECT merge_commit FROM changes WHERE pr = ?", (pr,)).fetchone()
    m = (row[0] or "").strip().lower() if row else ""
    if HEX40.match(m):
        res = (m, None)
    else:
        try:
            r = subprocess.run(shlex.split(GH) + ["pr", "view", str(pr), "--json", "mergeCommit",
                                                 "-q", ".mergeCommit.oid"], cwd=REPO,
                               stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                               stderr=subprocess.PIPE, text=True, timeout=60)
            out = r.stdout.strip().lower()
            if r.returncode != 0:
                res = (None, "UNKNOWN: gh pr view rc=%d" % r.returncode)
            elif out in ("", "null"):
                res = ("", "PR not merged")
            elif HEX40.match(out):
                res = (out, None)
            else:
                res = (None, "UNKNOWN: gh gave no sha")
        except (OSError, subprocess.TimeoutExpired) as e:
            res = (None, "UNKNOWN: gh failed (%s)" % type(e).__name__)
    _merge[pr] = res
    return res


_logs = {}


def fetch_log(row):
    """Text of a row's log plus its kept gate logs, or None when it cannot be read.

    Stub: with CUTWATCH_LOG_DIR set, reads <dir>/<tag>.log and every file in <dir>/<tag>.d/.
    Live: the row log ~/review_lane/detached/<tag>.log on the row's host, plus each kept gate
    log named by a `GATE-LOG-KEPT <prefix>` line in it (files <prefix>-HHMMSS.log); the prefix is
    shared by every attempt of the stem+sha8, so only files written during this row's run count.
    """
    tag = row["tag"]
    if tag in _logs:
        return _logs[tag]
    text = None
    if LOG_DIR:
        p = os.path.join(LOG_DIR, tag + ".log")
        if os.path.isfile(p):
            parts = [open(p, encoding="utf-8", errors="replace").read()]
            d = os.path.join(LOG_DIR, tag + ".d")
            if os.path.isdir(d):
                for n in sorted(os.listdir(d)):
                    parts.append(open(os.path.join(d, n), encoding="utf-8", errors="replace").read())
            text = "\n".join(parts)
    else:
        host = row["host"] or ""
        if SAFE.match(tag) and SAFE.match(host):
            t0, t1 = row["started_at"], row["ended_at"]
            gate = ""
            if isinstance(t0, int) and isinstance(t1, int):
                gate = ("for p in $(grep -E '^GATE-LOG-KEPT /[A-Za-z0-9/._-]+$' \"$L\" | cut -d' ' -f2 | sort -u); do "
                        "find \"$(dirname \"$p\")\" -maxdepth 1 -type f -name \"$(basename \"$p\")-*.log\" "
                        "-newermt @%d ! -newermt @%d -exec cat {} + 2>/dev/null; done" % (t0 - 60, t1 + 600))
            cmd = "L=~/review_lane/detached/%s.log; [ -s \"$L\" ] || { echo CUTWATCH-NO-LOG; exit 3; }; cat \"$L\"; %s" % (tag, gate)
            try:
                r = subprocess.run(["bash", BH, host, "run", cmd], stdin=subprocess.DEVNULL,
                                   stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                   text=True, errors="replace", timeout=240)
                if r.returncode == 0:
                    text = r.stdout
            except (OSError, subprocess.TimeoutExpired):
                text = None
    _logs[tag] = text
    return text


def test_state(text, name):
    """'ok' if a cargo `test ... ok` line names it and no `... FAILED` line does; else 'failed' / 'absent'."""
    n = re.escape(name)
    ok = re.compile(r"^test (\S+::)*%s \.\.\. ok$" % n, re.M)
    bad = re.compile(r"^test (\S+::)*%s \.\.\. FAILED$" % n, re.M)
    t = text.replace("\r", "")
    if bad.search(t):
        return "failed"
    return "ok" if ok.search(t) else "absent"


def parse_tsv():
    if not os.path.isfile(TSV):
        raise CannotLook("tsv missing: %s" % TSV)
    try:
        lines = open(TSV, encoding="utf-8", errors="replace").read().splitlines()
    except OSError as e:
        raise CannotLook("tsv unreadable: %s" % e)
    recs, seen = [], set()
    for i, line in enumerate(lines, 1):
        if not line.strip() or line.startswith("#"):
            continue
        f = line.split("\t")
        if len(f) != 7 or not f[1].strip().isdigit() or not HEX40.match(f[2].strip()) \
                or not re.match(r"^rc=-?\d+$", f[5].strip()) or not f[3].strip():
            recs.append({"bad": "malformed tsv line %d" % i,
                         "pr": f[1].strip() if len(f) > 1 and f[1].strip() else "?",
                         "step": f[3].strip() if len(f) > 3 and f[3].strip() else "?"})
            continue
        key = (int(f[1]), f[2].strip(), f[3].strip(), f[4].strip())
        if key in seen:
            continue
        seen.add(key)
        recs.append({"pr": int(f[1]), "head": f[2].strip(), "step": f[3].strip(),
                     "log": f[4].strip(), "items": f[6]})
    return recs


def requirement(rec):
    """(step label that must be rc 0, [named test names] or [] for whole-step rule, rule word)."""
    step, items = rec["step"], rec["items"].strip()
    if step.startswith("arm:"):
        base = os.path.basename(step[4:].strip())
        base = re.sub(r"\.(sh|py)$", "", base)
        return "T:" + base, [], "arm"
    if len(rec["items"]) >= TRUNC_AT:
        return step, [], "truncated"
    if not items or items.startswith("UNREADABLE"):
        return step, [], "unreadable"
    names = [((tok.rsplit("::", 1) + [""])[0] if "::" in tok else "", tok.rsplit("::", 1)[-1]) for tok in items.split()]
    if not all(n for _, n in names):
        return step, [], "unreadable"
    return step, names, "named"


def suite_lines(text, suite):
    """The vector gate's per-suite summary lines: [(word, passed, failed, ignored)], e.g.
    `  <suite>       ok  passed=11 failed=0 ignored=0` or `  <suite>       FAILED  passed=10 failed=1 ignored=0  <- FAILED`."""
    rx = re.compile(r"^[ \t]*%s[ \t]+(ok|FAILED)[ \t]+passed=(\d+) failed=(\d+) ignored=(\d+)(?![0-9])" % re.escape(suite), re.M)
    return [(w, int(p), int(f), int(i)) for w, p, f, i in rx.findall(text.replace("\r", ""))]


_red_n = {}


def red_n(con, rec, suite):
    """(N, None) with N = passed+failed of the suite's summary line in the record's own red log
    (the tsv log column: row log + its kept gate logs); (None, why) when it cannot be read.
    Several lines for the suite: the largest N counts (the stricter floor)."""
    tag = rec["log"][:-4] if rec["log"].endswith(".log") else rec["log"]
    key = (tag, suite)
    if key in _red_n:
        return _red_n[key]
    res = None
    if not SAFE.match(tag):
        res = (None, "red log %s is not a row log" % tag[:60])
    else:
        r = con.execute("SELECT tag, host, started_at, ended_at FROM rows WHERE tag = ?", (tag,)).fetchone()
        if r is None and not LOG_DIR:
            res = (None, "red row %s not in state.db" % tag)
        else:
            row = {"tag": tag, "host": r[1] if r else "", "started_at": r[2] if r else None,
                   "ended_at": r[3] if r else None}
            text = fetch_log(row)
            if text is None:
                res = (None, "red log %s unreadable" % tag)
            else:
                lines = suite_lines(text, suite)
                if not lines:
                    res = (None, "no %s summary line in red log %s" % (suite[:60], tag))
                else:
                    res = (max(p + f for _, p, f, _ in lines), None)
    _red_n[key] = res
    return res


def item_state(con, rec, label, text, suite, name):
    """'ok' | why-not. Per-test `test ... ok` clears; a FAILED line blocks; for the vector gate a
    green suite summary clears when failed=0 and passed >= N of the record's red run (rule (a))."""
    s = test_state(text, name)
    if s != "absent":
        return s
    if label != VS_STEP or not suite:
        return "absent"
    lines = suite_lines(text, suite)
    if not lines:
        return "absent (no %s summary line)" % suite[:60]
    if any(w != "ok" or f != 0 for w, _, f, _ in lines):
        return "absent (suite summary red)"
    n, why = red_n(con, rec, suite)
    if n is None:
        return "absent (suite summary rule: N unreadable: %s)" % why
    best = max(p for _, p, _, _ in lines)
    if best >= n:
        return "ok"
    return "absent (suite summary passed=%d < N=%d of the red run)" % (best, n)


def candidate_rows(con, label):
    """Ended rows whose steps ran `label`, every entry of it rc 0; newest first."""
    out = []
    q = ("SELECT tag, sha, steps, started_at, ended_at, host FROM rows WHERE state = 'ended' "
         "AND sha IS NOT NULL AND steps LIKE ? ESCAPE '\\' ORDER BY ended_at DESC")
    like = "%" + label.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
    for tag, sha, steps, t0, t1, host in con.execute(q, (like,)):
        try:
            st = json.loads(steps)
            rcs = [e[0] for e in st if isinstance(e, list) and len(e) == 2 and e[1] == label]
        except (ValueError, TypeError):
            continue
        if not rcs:
            continue
        out.append({"tag": tag, "sha": (sha or "").lower(), "green": all(rc == 0 for rc in rcs),
                    "rcs": rcs, "started_at": t0, "ended_at": t1, "host": host})
    return out


def judge(con, cut, rec):
    """('CLEARED'|'NOT-APPLICABLE'|'OPEN', text)."""
    if "bad" in rec:
        return "OPEN", rec["bad"]
    m, why = merge_commit(con, rec["pr"])
    if m is None:
        return "OPEN", why
    if m == "":
        return "NOT-APPLICABLE", why
    a = is_ancestor(m, cut)
    if a is None:
        return "OPEN", "UNKNOWN: merge %s not readable locally" % m[:8]
    if not a:
        return "NOT-APPLICABLE", "merge %s not in cut head" % m[:8]
    label, names, rule = requirement(rec)
    mt = commit_time(m)
    rows = candidate_rows(con, label)
    contained, red, short = 0, [], []
    for row in rows:
        if mt is not None and isinstance(row["started_at"], int) and row["started_at"] < mt - MERGE_SLACK:
            continue
        if not HEX40.match(row["sha"]) or is_ancestor(m, row["sha"]) is not True:
            continue
        contained += 1
        if not row["green"]:
            red.append("%s@%s rc=%s" % (row["tag"], row["sha"][:8], ",".join(map(str, row["rcs"]))))
            continue
        if not names:
            return "CLEARED", "by %s@%s" % (row["tag"], row["sha"][:8])
        text = fetch_log(row)
        if text is None:
            short.append("%s@%s log unreadable" % (row["tag"], row["sha"][:8]))
            continue
        states = {n: item_state(con, rec, label, text, su, n) for su, n in names}
        missing = [n for n, s in states.items() if s != "ok"]
        if not missing:
            return "CLEARED", "by %s@%s" % (row["tag"], row["sha"][:8])
        short.append("%s@%s %s rc 0 but %s" % (row["tag"], row["sha"][:8], label,
                     "; ".join("%s %s" % (n[:80], states[n]) for n in missing[:3])))
    if contained == 0:
        return "OPEN", "no ended row at a head containing merge %s ran %s" % (m[:8], label)
    bits = []
    if short:
        bits.append("named test(s) not shown ok: " + short[0] + (" (+%d more rows)" % (len(short) - 1) if len(short) > 1 else ""))
    if red:
        bits.append("%s red at %s" % (label, red[0]) + (" (+%d more)" % (len(red) - 1) if len(red) > 1 else ""))
    return "OPEN", "; ".join(bits) or "no clearing row"


def main(argv):
    if len(argv) != 2 or not HEX40.match(argv[1].strip().lower()):
        print("usage: cut-watch-check.sh <cut-head40>", file=sys.stderr)
        return 2
    cut = argv[1].strip().lower()
    try:
        if git("rev-parse", "--git-dir").returncode != 0:
            raise CannotLook("not a git repo: %s" % REPO)
        recs = parse_tsv()
        con = open_db()
        if not have_commit(cut):
            raise CannotLook("cut head %s is not a commit here" % cut[:8])
        counts = {"CLEARED": 0, "NOT-APPLICABLE": 0, "OPEN": 0}
        for rec in recs:
            word, text = judge(con, cut, rec)
            counts[word] += 1
            if word == "CLEARED":
                print("CUT-WATCH-CLEARED %s %s %s" % (rec["pr"], rec["step"], text))
            else:
                print("CUT-WATCH-%s %s %s (%s)" % (word, rec["pr"], rec["step"], text))
    except CannotLook as e:
        print("CUT-WATCH-CANNOT-LOOK %s" % e)
        return 2
    except (sqlite3.Error, OSError, subprocess.SubprocessError) as e:
        print("CUT-WATCH-CANNOT-LOOK %s: %s" % (type(e).__name__, e))
        return 2
    print("CUT-WATCH-VERDICT cut=%s records=%d cleared=%d not_applicable=%d open=%d"
          % (cut[:8], len(recs), counts["CLEARED"], counts["NOT-APPLICABLE"], counts["OPEN"]))
    return 1 if counts["OPEN"] else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
