"""clippy_p_rows.py: the median counts clippy-only rows, never clippy-workspace or a mixed row."""
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import time

TOOL = os.path.join(os.path.dirname(__file__), "..", "bin", "measure", "clippy_p_rows.py")


def run_on(rows):
    d = tempfile.mkdtemp()
    con = sqlite3.connect(os.path.join(d, "state.db"))
    con.execute("create table rows (tag text, pr int, started_at int, ended_at int, rc int, steps text)")
    now = int(time.time())
    for tag, mins, steps in rows:
        con.execute("insert into rows values (?,?,?,?,0,?)",
                    (tag, None, now - 600 - mins * 60, now - 600, json.dumps([[0, s] for s in steps])))
    con.commit()
    env = dict(os.environ, TRAIN_V3_STATE=d)
    return subprocess.run([sys.executable, TOOL, "1"], env=env, capture_output=True, text=True, check=True).stdout


def test_median_of_clippy_only_rows():
    out = run_on([("a", 4, ["T:clippy-sample_project-api-lib"]), ("b", 12, ["T:clippy-sampleci-mcp"]),
                  ("c", 14, ["T:clippy-x", "T:clippy-y"]), ("m", 40, ["T:clippy-z", "T:unit-z"]),
                  ("w", 60, ["T:clippy-workspace"])])
    assert "3 clippy-only, 1 mixed" in out
    assert "median clippy-only row 12.0 min" in out and "OVER the 10-min drop term" in out


def test_under_the_term():
    out = run_on([("a", 5, ["T:clippy-a"]), ("b", 7, ["T:clippy-b"])])
    assert "median clippy-only row 6.0 min" in out and "under the 10-min drop term" in out


if __name__ == "__main__":
    test_median_of_clippy_only_rows()
    test_under_the_term()
    print("ok")
