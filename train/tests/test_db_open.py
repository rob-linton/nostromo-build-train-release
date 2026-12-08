#!/usr/bin/env python3
"""Tests for trainlib.db(): any number of writers may open the state store in the same instant.
8 Dec 2026, 06:41:00Z: train-watchdog and train-reaper were restarted in one command; each opened the store by dropping
and re-creating the view row_results, the reaper created it between the watchdog's drop and its create, and the
watchdog's first pass failed with "view row_results already exists". Every v3 service opens the store through this one
function (evlog.py, watchdog.py, reaper.py, sched_guard.py), so the test is on the function, from many processes at once.
Everything runs in a temp folder; the real state store is never opened. Run: python3 train/tests/test_db_open.py"""
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
LIB = os.path.join(os.path.dirname(HERE), "lib")
TMP = tempfile.mkdtemp(prefix="db-open-test-")
os.environ["TRAIN_V3_STATE"] = TMP
sys.path.insert(0, LIB)
import trainlib as T   # noqa: E402

CHILD = """
import os, sys, time
sys.path.insert(0, sys.argv[1]); os.environ['TRAIN_V3_STATE'] = sys.argv[2]
import trainlib as T
while time.time() < float(sys.argv[3]): pass          # every opener starts in the same instant
try:
    c = T.db()
    n = c.execute("select count(*) from row_results").fetchone()[0] + c.execute("select count(*) from row_attempts").fetchone()[0] + c.execute("select count(*) from change_launches").fetchone()[0]
    c.execute("insert or replace into kv (key, value, updated_at) values (?, ?, ?)", ('opener.%d' % os.getpid(), 'ok', 0)); c.commit()
    print('OK')
except Exception as e:
    print('ERR %s: %s' % (type(e).__name__, e))
"""


def openers(state, n):
    at = time.time() + 0.6
    ps = [subprocess.Popen([sys.executable, "-B", "-c", CHILD, LIB, state, repr(at)], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True) for _ in range(n)]
    return [(p.communicate(timeout=120)[0].strip() or "NO OUTPUT") for p in ps]


def views(state):
    c = sqlite3.connect(os.path.join(state, "state.db"))
    try:
        return {r[0]: " ".join(r[1].split()) for r in c.execute("select name, sql from sqlite_master where type = 'view'")}
    finally:
        c.close()


CASES = []


def case(fn):
    CASES.append(fn)
    return fn


@case
def many_writers_opening_an_existing_store_at_once_all_succeed():
    # the 06:41:00Z case: the store exists, two (here twelve) services start in the same second, round after round
    state = tempfile.mkdtemp(dir=TMP)
    os.environ["TRAIN_V3_STATE"] = state
    T.db(os.path.join(state, "state.db")).close()
    bad = []
    for rnd in range(int(os.environ.get("DB_OPEN_ROUNDS", "25"))):
        bad += [(rnd, o) for o in openers(state, 12) if o != "OK"]
        if bad:
            break
    assert not bad, f"an opener failed: {bad[:3]}"
    assert set(views(state)) == {"row_results", "row_attempts", "change_launches"}, views(state)


@case
def many_writers_opening_a_store_that_does_not_exist_yet_all_succeed():
    bad = []
    for rnd in range(6):
        state = tempfile.mkdtemp(dir=TMP)
        bad += [(rnd, o) for o in openers(state, 12) if o != "OK"]
        if bad:
            break
    assert not bad, f"an opener failed: {bad[:3]}"


@case
def an_open_leaves_the_views_alone_when_they_are_already_as_written():
    # no drop-and-create on an ordinary open: nothing for a second opener to fall into, and no write to the schema
    state = tempfile.mkdtemp(dir=TMP)
    p = os.path.join(state, "state.db")
    T.db(p).close()
    c = sqlite3.connect(p)
    v0 = c.execute("pragma schema_version").fetchone()[0]
    c.close()
    T.db(p).close()
    T.db(p).close()
    c = sqlite3.connect(p)
    assert c.execute("pragma schema_version").fetchone()[0] == v0, "an ordinary open rewrote the schema"
    c.close()


@case
def a_view_whose_definition_changed_in_the_code_is_replaced_on_the_next_open():
    # why the views were dropped and re-created in the first place: a new release changes a view's text
    state = tempfile.mkdtemp(dir=TMP)
    p = os.path.join(state, "state.db")
    T.db(p).close()
    c = sqlite3.connect(p)
    c.executescript("DROP VIEW row_results; CREATE VIEW row_results AS SELECT tag FROM rows; DROP VIEW change_launches;")
    c.close()
    c = T.db(p)
    assert "steps_red" in views(state)["row_results"] and "change_launches" in views(state), views(state)
    assert c.execute("select count(*) from row_results").fetchone()[0] == 0
    c.close()


@case
def an_opener_waits_for_another_that_is_replacing_the_views_and_then_finds_the_work_done():
    # the store holds an out-of-date view. One opener is in the middle of replacing it (it holds the write lock; the view
    # is dropped and not yet created). A second opener sees the out-of-date view too: it must WAIT for the first, then
    # find the work done and write nothing itself. It must not fail, and must not return with the view missing.
    state = tempfile.mkdtemp(dir=TMP)
    p = os.path.join(state, "state.db")
    T.db(p).close()
    c = sqlite3.connect(p)
    c.executescript("DROP VIEW row_results; CREATE VIEW row_results AS SELECT tag FROM rows;")
    c.close()
    a = sqlite3.connect(p, timeout=30, isolation_level=None)
    a.execute("BEGIN IMMEDIATE")
    a.execute("DROP VIEW row_results")
    child = subprocess.Popen([sys.executable, "-B", "-c", CHILD, LIB, state, repr(time.time())], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    time.sleep(2.5)
    assert child.poll() is None, "the second opener did not wait: " + (child.communicate()[0] or "")
    a.execute(T.VIEWS["row_results"])
    a.execute("COMMIT")
    v1 = a.execute("pragma schema_version").fetchone()[0]
    out = child.communicate(timeout=60)[0].strip()
    assert out == "OK", out
    assert "steps_red" in views(state)["row_results"], views(state)
    assert a.execute("pragma schema_version").fetchone()[0] == v1, "the second opener replaced a view the first had just put right"
    a.close()


@case
def an_opener_that_cannot_get_the_lock_in_time_fails_loudly_and_never_returns_half_open():
    state = tempfile.mkdtemp(dir=TMP)
    p = os.path.join(state, "state.db")
    T.db(p).close()
    c = sqlite3.connect(p)
    c.executescript("DROP VIEW row_results;")
    c.close()
    a = sqlite3.connect(p, timeout=30, isolation_level=None)
    a.execute("BEGIN IMMEDIATE")                    # a writer that never lets go
    old = T.OPEN_WAIT_S
    T.OPEN_WAIT_S = 1
    try:
        b = sqlite3.connect(p, timeout=0.2)
        try:
            T._views(b)
            raise AssertionError("the opener returned though a view is missing and the lock was never free")
        except sqlite3.OperationalError as e:
            assert "locked" in str(e) or "busy" in str(e), e
        b.close()
    finally:
        T.OPEN_WAIT_S = old
        a.execute("ROLLBACK")
        a.close()
    T.db(p).close()                                  # the writer gone: the next open puts the view back
    assert "row_results" in views(state)


@case
def a_read_only_open_changes_nothing_and_needs_no_lock():
    state = tempfile.mkdtemp(dir=TMP)
    p = os.path.join(state, "state.db")
    T.db(p).close()
    a = sqlite3.connect(p, timeout=30, isolation_level=None)
    a.execute("BEGIN IMMEDIATE")
    c = T.db(p, readonly=True)                      # a reader opens while a writer holds the lock (WAL): no wait, no error
    assert c.execute("select count(*) from rows").fetchone()[0] == 0
    c.close()
    a.execute("ROLLBACK")
    a.close()


def main():
    fails = 0
    for fn in CASES:
        try:
            fn()
            print(f"PASS {fn.__name__}")
        except Exception as e:   # noqa: BLE001
            fails += 1
            print(f"FAIL {fn.__name__}: {type(e).__name__}: {str(e)[:300]}")
    print(f"{len(CASES) - fails} passed, {fails} failed")
    shutil.rmtree(TMP, ignore_errors=True)
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
