"""row_purpose.py: a row with no PR number at a draft's head is a DRAFT PR row (23 Dec 2026: a count by rows.pr said 0)."""
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import time

TOOL = os.path.join(os.path.dirname(__file__), "..", "bin", "measure", "row_purpose.py")
DRAFT_HEAD = "d" * 40
READY_HEAD = "r" * 40
MERGED_HEAD = "m" * 40
PRS = {"open": [{"number": 101, "isDraft": True, "headRefOid": DRAFT_HEAD},
                {"number": 102, "isDraft": False, "headRefOid": READY_HEAD}],
       "merged": [{"number": 103, "headRefOid": MERGED_HEAD}]}


def setup(rows):
    d = tempfile.mkdtemp()
    con = sqlite3.connect(os.path.join(d, "state.db"))
    con.execute("create table rows (tag text, pr int, slot text, sha text, started_at int, ended_at int, state text)")
    now = int(time.time())
    for tag, pr, sha, running in rows:
        con.execute("insert into rows values (?,?,?,?,?,?,?)",
                    (tag, pr, tag[-1], sha, now - 1200, None if running else now - 600, "running" if running else "ended"))
    con.commit()
    pf = os.path.join(d, "prs.json"); json.dump(PRS, open(pf, "w"))
    return dict(os.environ, TRAIN_V3_STATE=d, ROW_PURPOSE_PRS=pf), d


def run(env, *a):
    return subprocess.run([sys.executable, TOOL, *a], env=env, capture_output=True, text=True, check=True).stdout


ROWS = [("l13rq2-dddddddd-a", None, DRAFT_HEAD, True),     # a lane's proof row at a draft's pushed head: DRAFT
        ("l6one102-rrrrrrrr-b", 102, READY_HEAD, True),    # the ready PR's own row
        ("l1vb-12345678-c", None, "1" * 40, True),         # a local commit, no PR's head: no PR
        ("l6one101-oldoldol-d", 101, "o" * 40, True),      # the draft's old head: replaced
        ("l2x-mmmmmmmm-e", None, MERGED_HEAD, False),      # merged at this head
        ("cr-main-f", None, "c" * 40, False)]              # scheduled run


def test_now_counts_a_prless_row_at_a_draft_head_as_draft():
    env, _ = setup(ROWS)
    out = run(env, "now")
    assert "l13rq2-dddddddd-a" in out and "#101" in out and "(PR by head sha)" in out
    assert "draft PR 1" in out and "ready PR 1" in out and "no PR 1" in out and "replaced head 1" in out


def test_window_row_hours_by_purpose():
    env, _ = setup(ROWS)
    out = run(env, "1")
    assert "draft PR:" in out and "ready PR, since merged at this head:" in out and "scheduled or cut run:" in out
    assert "no PR:" in out


def test_order_counts_a_draft_start_that_passed_a_waiting_ready_row():
    env, d = setup(ROWS)
    st = int(time.time()) - 1200
    snaps = os.path.join(d, "snaps.tsv")
    with open(snaps, "w") as f:
        # one snapshot 10 s before the starts: a ready row (#102) waiting since 5 min, and a no-PR waiter
        f.write(f"{st-10}\tl6one102r #102|1\t5\t{st-300}\t{st-300}\t1\t0\tl6one102r #102\n")
        f.write(f"{st-10}\tl1a18c ##88741|2\t5\t{st-200}\t{st-200}\t2\t0\tl1a18c ##88741\n")
        f.write(f"{st+20}\tl6one102r #102|1\t5\t{st-300}\t{st-300}\t1\t0\tl6one102r #102\n")  # the next snapshot closes the window
    out = run(env, "order", snaps)
    assert "draft PR starts while a ready PR's row already waited: 1 of 1" in out
    assert "no PR starts while a ready PR's row already waited: 1 of 1" in out
    assert "ready rows passed over: 1" in out


if __name__ == "__main__":
    test_now_counts_a_prless_row_at_a_draft_head_as_draft()
    test_window_row_hours_by_purpose()
    test_order_counts_a_draft_start_that_passed_a_waiting_ready_row()
    print("ok")
