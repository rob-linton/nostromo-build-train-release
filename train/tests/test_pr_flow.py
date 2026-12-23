#!/usr/bin/env python3
"""pr_flow.py on a fixture: one merged PR (draft 1 h, rework 30 min, rows, signed, merged) and three open PRs."""
import json, os, sqlite3, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
TOOL = os.path.join(HERE, "..", "bin", "measure", "pr_flow.py")
NOW = 1798000000
def iso(t):
    import time; return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(t))
def pr(n, created, head, commit_t, ready=None, merged=None, draft=False):
    return {"number": n, "createdAt": iso(created), "mergedAt": iso(merged) if merged else None, "isDraft": draft,
            "baseRefName": "main", "headRefOid": head, "mergeCommit": None,
            "timelineItems": {"nodes": [{"createdAt": iso(ready)}] if ready else []},
            "commits": {"nodes": [{"commit": {"committedDate": iso(commit_t)}}]}}
with tempfile.TemporaryDirectory() as d:
    db = os.path.join(d, "s.db"); sg = os.path.join(d, "signed"); os.mkdir(sg)
    c = sqlite3.connect(db)
    c.execute("create table rows (tag, host, slot, sha8, sha, stem, kind, pr, launched_at, queued_at, started_at, ended_at, state, rc, notrun, steps, secs, load_start, load_end, script, log_mtime, updated_at)")
    T = NOW - 5 * 3600
    # merged #1: opened T, ready T+1h, head commit T+1.5h, row T+1.6h..T+2.1h, signed T+2.2h, merged T+2.3h
    c.execute("insert into rows (tag,sha,pr,started_at,ended_at,state) values ('a','h1',1,?,?,'ended')", (T + 5760, T + 7560))
    open(os.path.join(sg, "h1"), "w").close(); os.utime(os.path.join(sg, "h1"), (T + 7920, T + 7920))
    # open #2 no row; #3 rows running; #4 signed
    c.execute("insert into rows (tag,sha,pr,started_at,ended_at,state) values ('b','h3',3,?,NULL,'running')", (NOW - 600,))
    c.execute("insert into rows (tag,sha,pr,started_at,ended_at,state) values ('c','h4',4,?,?,'ended')", (NOW - 3600, NOW - 1800))
    open(os.path.join(sg, "h4"), "w").close(); os.utime(os.path.join(sg, "h4"), (NOW - 1200, NOW - 1200))
    c.commit()
    gh = {"merged": [pr(1, T, "h1", T + 5400, ready=T + 3600, merged=T + 8280)],
          "open": [pr(2, NOW - 7200, "h2", NOW - 7200), pr(3, NOW - 3600, "h3", NOW - 3600), pr(4, NOW - 7200, "h4", NOW - 7200),
                   pr(5, NOW - 100, "h5", NOW - 100, draft=True)]}
    f = os.path.join(d, "gh.json"); json.dump(gh, open(f, "w"))
    env = dict(os.environ, PR_FLOW_GH=f, PR_FLOW_DB=db, PR_FLOW_SIGNED=sg, PR_FLOW_NOW=str(NOW))
    out = subprocess.run([sys.executable, TOOL, "6"], env=env, capture_output=True, text=True).stdout
    print(out)
    assert "MERGED 1: opened -> merged median 2.3 h" in out, out
    assert "1 draft                     1      60m" in out, out
    assert "2 rework after ready        1      30m" in out, out
    assert "3 to first row              1       6m" in out, out
    assert "4 rows run                  1      30m" in out, out
    assert "5 to signed                 1       6m" in out, out
    assert "6 to merged                 1       6m" in out, out
    assert "OPEN now: 3 ready on main or integration, 1 drafts" in out, out
    assert "no row at the head yet      1" in out and "rows running                1" in out and "signed, not merged          1" in out, out
print("ok")
