"""trainlib: shared paths, the state store and the event log for build train v3.

One writer process per table family is the rule (evlog owns rows/changes/queues/unions; the reaper and the watchdog
write only events and kv). SQLite runs in WAL mode so readers never block.

Event log: one JSON object per line in <STATE>/events/YYYY-MM-DD.jsonl (UTC date), also mirrored in the events table.
Every event has: ts (ISO UTC), t (epoch seconds), kind, subject, and its own fields.
"""
import json
import os
import re
import sqlite3
import subprocess
import time

STATE = os.environ.get("TRAIN_V3_STATE", os.path.expanduser("~/train-v3"))
RR = os.environ.get("TRAIN_RR", "/var/tmp/example-lane/rr")
STAGE89 = os.environ.get("TRAIN_STAGE89", "/var/tmp/lane-nine")
UNION = os.path.join(STAGE89, "union")
REPO_SLUG = os.environ.get("TRAIN_REPO_SLUG", "ExampleOrg/sample_project")
PRODUCT_CLONE = os.environ.get("TRAIN_PRODUCT_CLONE", os.path.expanduser("~/src/sample_project"))
HOSTS = {"worker_a": "1", "worker_b": "2"}   # host name -> the digit that prefixes its two-character slot names
BRANCHES = ("main", "integration/ExampleOrg-agents")

SCHEMA = """
CREATE TABLE IF NOT EXISTS rows (
  tag TEXT PRIMARY KEY, host TEXT, slot TEXT, sha8 TEXT, sha TEXT, stem TEXT, kind TEXT, pr INTEGER,
  launched_at INTEGER, queued_at INTEGER, started_at INTEGER, ended_at INTEGER,
  state TEXT,            -- queued | running | ended | notrun
  rc INTEGER, notrun TEXT, steps TEXT, secs INTEGER, load_start REAL, load_end REAL,
  script TEXT, log_mtime INTEGER, updated_at INTEGER);
CREATE INDEX IF NOT EXISTS rows_state ON rows(state);
CREATE INDEX IF NOT EXISTS rows_pr ON rows(pr);
CREATE TABLE IF NOT EXISTS changes (
  pr INTEGER PRIMARY KEY, head TEXT, base TEXT, draft INTEGER, state TEXT,   -- OPEN | MERGED | CLOSED
  labels TEXT, author TEXT, head_since INTEGER, first_seen INTEGER, closed_seen INTEGER, merge_commit TEXT,
  updated_at INTEGER);
CREATE TABLE IF NOT EXISTS head_moves (pr INTEGER, old_head TEXT, new_head TEXT, seen_at INTEGER);
CREATE INDEX IF NOT EXISTS head_moves_pr ON head_moves(pr);
CREATE TABLE IF NOT EXISTS events (id INTEGER PRIMARY KEY AUTOINCREMENT, t INTEGER, kind TEXT, subject TEXT, data TEXT);
CREATE INDEX IF NOT EXISTS events_kind_t ON events(kind, t);
CREATE INDEX IF NOT EXISTS events_subject ON events(subject);
CREATE TABLE IF NOT EXISTS kv (key TEXT PRIMARY KEY, value TEXT, updated_at INTEGER);
CREATE TABLE IF NOT EXISTS queue (queue TEXT, pr INTEGER, head TEXT, pos INTEGER, entered_at INTEGER,
  PRIMARY KEY (queue, pr, head));
CREATE TABLE IF NOT EXISTS unions (tree TEXT PRIMARY KEY, status TEXT, line TEXT, updated_at INTEGER);
CREATE TABLE IF NOT EXISTS loops (name TEXT PRIMARY KEY, unit TEXT, active TEXT, sub TEXT, result TEXT, pid INTEGER,
  since INTEGER, log_age INTEGER, detail TEXT, updated_at INTEGER);
CREATE TABLE IF NOT EXISTS hosts (host TEXT PRIMARY KEY, reachable INTEGER, load1 REAL, load5 REAL, load15 REAL,
  running INTEGER, queued INTEGER, disk_free_gb REAL, updated_at INTEGER);

-- A row's RESULT is its worst step, not the wrapper's exit: the launch wrapper prints "REMOTE-RUN END rc=0" over a step that
-- ended "== rc=2" (6 Dec: 17 of 31 rows of one step). rows.rc is the wrapper's rc; read results from this view.
DROP VIEW IF EXISTS row_results;
CREATE VIEW row_results AS
SELECT r.*, r.rc AS wrapper_rc,
       (SELECT count(*) FROM json_each(CASE WHEN json_valid(r.steps) THEN r.steps ELSE '[]' END) j WHERE json_extract(j.value, '$[0]') != 0) AS steps_red,
       CASE WHEN r.state != 'ended' THEN NULL
            WHEN (SELECT count(*) FROM json_each(CASE WHEN json_valid(r.steps) THEN r.steps ELSE '[]' END) j WHERE json_extract(j.value, '$[0]') != 0) > 0 THEN 'red-step'
            WHEN r.rc IN (143, 137, 130) THEN 'stopped'      -- ended by a signal with no failed step: a stop, not a result
            WHEN COALESCE(r.rc, 0) != 0 THEN 'red-wrapper'
            ELSE 'green' END AS result
FROM rows r;

-- The attempt number of a row: its place among the launches of the same check (stem) at the same commit, oldest first.
-- Attempt 2 and later are repeats (a re-run after a red, a void, a stop or a lost row). The first white paper had no
-- per-attempt record (its section 12).
DROP VIEW IF EXISTS row_attempts;
CREATE VIEW row_attempts AS
SELECT r.*, row_number() OVER (PARTITION BY r.stem, r.sha8 ORDER BY COALESCE(r.launched_at, r.queued_at, r.started_at), r.tag) AS attempt
FROM rows r;

-- Row launches per change (the first paper: median 9, 90th percentile 40, maximum 131 over a change's life).
-- launches counts rows that ran or will run: a row that ended NOT-RUN (cancelled while queued: moved by the slot-mover, a stale
-- head, superseded) never took a slot, and its moved twin is the one that runs, so a move costs no launch (rule 4, L6 #85871,
-- the optimiser 12 Dec). not_run counts those rows; rows = both.
DROP VIEW IF EXISTS change_launches;
CREATE VIEW change_launches AS
SELECT r.pr AS pr, sum(CASE WHEN r.state = 'notrun' THEN 0 ELSE 1 END) AS launches,
       sum(CASE WHEN r.state = 'notrun' THEN 1 ELSE 0 END) AS not_run, count(*) AS rows, count(DISTINCT r.sha8) AS heads,
       min(COALESCE(r.launched_at, r.queued_at, r.started_at)) AS first_launch, max(COALESCE(r.launched_at, r.queued_at, r.started_at)) AS last_launch
FROM rows r WHERE r.pr IS NOT NULL GROUP BY r.pr;
"""


def now():
    return int(time.time())


def iso(t=None):
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now() if t is None else t))


def db(path=None, readonly=False):
    os.makedirs(STATE, exist_ok=True)
    path = path or os.path.join(STATE, "state.db")
    if readonly:
        c = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=30)
    else:
        c = sqlite3.connect(path, timeout=30)
        _retry(lambda: c.execute("PRAGMA journal_mode=WAL"))
        _retry(lambda: c.executescript(_TABLES))      # CREATE ... IF NOT EXISTS only: safe from any number of openers at once
        _views(c)
    c.row_factory = sqlite3.Row
    return c


# The schema's tables and indexes (everything before the first view), and its views as {name: "CREATE VIEW ..."}.
_VIEW_RE = re.compile(r"DROP VIEW IF EXISTS (\w+);\s*(CREATE VIEW \1 AS\b.*?);", re.S)
_TABLES = SCHEMA[:_VIEW_RE.search(SCHEMA).start()]
VIEWS = {m.group(1): m.group(2) for m in _VIEW_RE.finditer(SCHEMA)}
OPEN_WAIT_S = 60          # how long an opener keeps trying against another writer before it gives up, loudly


def _retry(fn, wait_s=None):
    """Run fn, trying again while SQLite says the store is locked or busy (another writer is opening it too), for up to
    OPEN_WAIT_S. Any other error, and a lock that outlasts the wait, is raised: an opener never returns half-opened."""
    end = time.time() + (OPEN_WAIT_S if wait_s is None else wait_s)
    while True:
        try:
            return fn()
        except sqlite3.OperationalError as e:
            if not any(w in str(e) for w in ("locked", "busy")) or time.time() >= end:
                raise
            time.sleep(0.05)


def _views_wrong(c):
    """The views whose stored text is not the text in SCHEMA (missing, or written by an older release)."""
    have = {r[0]: " ".join((r[1] or "").split()) for r in c.execute("SELECT name, sql FROM sqlite_master WHERE type = 'view'")}
    return [n for n, sql in VIEWS.items() if have.get(n) != " ".join(sql.split())]


def _views(c):
    """Bring the store's views to the text in SCHEMA. An ordinary open finds them right and writes nothing. When one is
    missing or out of date it is replaced under the write lock (BEGIN IMMEDIATE), re-checked once the lock is held, so
    two openers at once cannot interleave their drop and create: the second waits, then finds the work done.
    Before 8 Dec 2026 every open ran "DROP VIEW IF EXISTS x; CREATE VIEW x" unlocked, and two services started in the
    same second met in the middle (06:41:00Z: "view row_results already exists" in the watchdog's first pass)."""
    if not _retry(lambda: _views_wrong(c)):
        return
    old = c.isolation_level
    c.isolation_level = None                    # explicit transaction: nothing is committed behind our back
    try:
        _retry(lambda: c.execute("BEGIN IMMEDIATE"))
        try:
            for n in _views_wrong(c):
                c.execute("DROP VIEW IF EXISTS %s" % n)
                c.execute(VIEWS[n])
            c.execute("COMMIT")
        except BaseException:
            c.execute("ROLLBACK")
            raise
    finally:
        c.isolation_level = old


def emit(c, kind, subject, t=None, **data):
    """Append one event to the JSONL log and the events table. c may be None (log file only)."""
    t = now() if t is None else int(t)
    rec = {"ts": iso(t), "t": t, "kind": kind, "subject": str(subject)}
    rec.update(data)
    d = os.path.join(STATE, "events")
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, time.strftime("%Y-%m-%d", time.gmtime(t)) + ".jsonl"), "a") as f:
        f.write(json.dumps(rec, sort_keys=True) + "\n")
    if c is not None:
        c.execute("INSERT INTO events (t, kind, subject, data) VALUES (?,?,?,?)",
                  (t, kind, str(subject), json.dumps(data, sort_keys=True)))
    return rec


def kv_get(c, key, default=None):
    r = c.execute("SELECT value FROM kv WHERE key=?", (key,)).fetchone()
    return default if r is None else r[0]


def kv_set(c, key, value):
    c.execute("INSERT INTO kv (key, value, updated_at) VALUES (?,?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value, "
              "updated_at=excluded.updated_at", (key, str(value), now()))


TAG_RE = re.compile(r"^(?P<stem>.+)-(?P<sha8>[0-9a-f]{8})-(?P<slot>[0-9a-z]{1,2})$")
PR_IN_STEM = re.compile(r"(?<!\d)(\d{4,5})(?!\d)")
KINDS = (   # first match wins
    (re.compile(r"^l9union"), "union"),
    (re.compile(r"^cover"), "cover"),
    (re.compile(r"^gated"), "gated"),
    (re.compile(r"^gate"), "gate"),
    (re.compile(r"^tl\d"), "tests-lane"),
    (re.compile(r"^(rc\d|cut\d|pre-|c\d+dry|intpp|.*pp[a-z]*$)"), "release"),
    (re.compile(r"^sim"), "sim"),
    (re.compile(r"^vss"), "vector"),
    (re.compile(r"^l\d"), "lane"),
)


def parse_tag(tag):
    """-> dict(stem, sha8, slot, host, kind, pr_guess) or None. host from the slot name: a two-character slot starting
    with a host digit is on that host; a one-character slot predates the second host and is on worker_a."""
    m = TAG_RE.match(tag)
    if not m:
        return None
    stem, sha8, slot = m.group("stem"), m.group("sha8"), m.group("slot")
    host = None
    if len(slot) == 2 and slot[0].isdigit():
        host = {v: k for k, v in HOSTS.items()}.get(slot[0])
    kind = "other"
    for rx, k in KINDS:
        if rx.match(stem):
            kind = k
            break
    pm = PR_IN_STEM.search(stem)
    return {"stem": stem, "sha8": sha8, "slot": slot, "host": host, "kind": kind,
            "pr_guess": int(pm.group(1)) if pm else None}


def host_stopped(host):
    """Is this build host stopped on purpose? Lane 9's flag STAGE89/HOST-STOPPED-<host> (the signer and guest intake read the
    same flag). 12 Dec 2026: worker_a was stopped for good, and a stopped host is never reached over ssh."""
    return bool(host) and os.path.exists(os.path.join(STAGE89, "HOST-STOPPED-" + str(host)))


def ssh_host(host, script, timeout=90):
    """Run a bash script (text) on a build host through the fleet's own helper (key handling stays in one place).
    -> (rc, stdout, stderr). Never raises."""
    try:
        r = subprocess.run(["bash", os.path.join(RR, "ssh-interim.sh"), host], input=script, capture_output=True,
                           text=True, timeout=timeout)
        return r.returncode, r.stdout, r.stderr
    except subprocess.TimeoutExpired:
        return 124, "", "timeout"
    except Exception as e:   # noqa: BLE001
        return 125, "", f"{type(e).__name__}: {e}"


def run(cmd, timeout=120, **kw):
    """subprocess.run that never raises. -> (rc, stdout, stderr)"""
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, **kw)
        return r.returncode, r.stdout, r.stderr
    except subprocess.TimeoutExpired:
        return 124, "", "timeout"
    except Exception as e:   # noqa: BLE001
        return 125, "", f"{type(e).__name__}: {e}"
