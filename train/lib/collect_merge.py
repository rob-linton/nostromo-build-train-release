"""collect_merge: dated events from the two merge logs (WP2). Reads only.

  rr/automerge.log      the main merge loop        lines 'YYYY-MM-DDTHH:MM:SSZ <VERB> #<PR> ...' (full UTC stamp, from
                                                   10 Dec) after older lines 'HH:MM:SSZ <VERB> #<PR> ...' (time of day only)
  rr/automerge-l9.log   the integration merge loop (time of day only; the same reader takes either form)

A dated line is stored at its own moment. A time-only line is dated by tailer.date_batch: from the dated line after it
when there is one, else against the clock.

Events
  merge.merged           subject PR; head8, target, sha (merge commit), tree (first 8 of the checked tree)
  merge.stop             subject PR; text
  merge.tree_diff        subject PR; text   (AUTOMERGED-TREE-DIFF: the landed tree is not the checked tree)
  merge.union_ok         subject PR; tree, status (the union line the merge step accepted)
  union.launch           subject PR; tree, tag  (a per-change union the merge step launched; source='merge-log')
  merge.refusal_started  subject PR; head, reason, text       once per (PR, head, reason class) episode
  merge.refusal_ended    subject PR; head, reason, first_seen, last_seen, n, secs   after 10 minutes without a line

Refusal lines are not events (there are thousands): table `refusals` keeps one row per episode with first and last
seen and a count. The REFUSE line does not carry the queued head, so the head is the one the queue file holds for the
PR when the line is read ('' when the PR is not queued then; a backfilled line gets the head queued now).
"""
import os
import re

import trainlib as T
import tailer

LOGS = (   # (name, path, kv key)
    ("main", os.environ.get("TRAIN_MERGE_LOG", os.path.join(T.RR, "automerge.log")), "merge.main"),
    ("int", os.environ.get("TRAIN_MERGE_LOG_INT", os.path.join(T.RR, "automerge-l9.log")), "merge.int"),
)
QUEUE_FILES = (os.environ.get("TRAIN_QUEUE_MAIN", os.path.join(T.RR, "automerge-queue.txt")),
               os.environ.get("TRAIN_QUEUE_INT", os.path.join(T.RR, "automerge-queue-int.txt")))
REFUSAL_GAP = 600
BACKFILL_LINES = int(os.environ.get("TRAIN_MERGE_BACKFILL_LINES", "2000"))

SCHEMA = """
CREATE TABLE IF NOT EXISTS refusals (
  id INTEGER PRIMARY KEY AUTOINCREMENT, log TEXT, pr INTEGER, head TEXT, reason TEXT,
  first_seen INTEGER, last_seen INTEGER, n INTEGER, sample TEXT, open INTEGER, backfill INTEGER);
CREATE INDEX IF NOT EXISTS refusals_open ON refusals(open, pr);
CREATE INDEX IF NOT EXISTS refusals_pr ON refusals(pr, reason);
"""

LINE = re.compile(r"^(?:\d{4}-\d\d-\d\dT)?\d\d:\d\d:\d\dZ (?P<verb>[A-Z][A-Z0-9-]*) #(?P<pr>\d+):? ?(?P<rest>.*)$")
MERGED = re.compile(r"^(?P<head8>[0-9a-f]{7,40}) -> (?P<target>\S+) (?P<sha>[0-9a-f]{40})(?: \(tree = sim (?P<tree>[0-9a-f]+)\))?")
UNION_OK = re.compile(r"^merged tree (?P<tree>[0-9a-f]+) \((?P<status>.*)\)\s*$")
LAUNCHED = re.compile(r"union check launched on merged tree [0-9a-f]+: UNION-TREE (?P<tree>[0-9a-f]{40}) TAG (?P<tag>\S+)")
WHY_PART = re.compile(r"^(state [A-Z]+|draft|base \S+ \(stacked or wrong target\)|head moved [0-9a-f]+|hold label .+)$")


def classify(text):
    """The text after 'REFUSE #<PR> ' -> the reason classes it names (usually one). Texts: rr/automerge.sh and
    rr/automerge-l9.sh. The first check there joins several findings with '; ' (state, draft, base, head moved, hold
    label), so 'head moved d0a22d5b; hold label train-hold' is both head-moved and hold-label."""
    t = text.strip()
    parts = t.split("; ")
    if all(WHY_PART.match(p) for p in parts):
        out = []
        for p in parts:
            k = ("state" if p.startswith("state ") else "draft" if p == "draft" else "head-moved" if p.startswith("head moved")
                 else "hold-label" if p.startswith("hold label") else "other")
            if k not in out:
                out.append(k)
        return out
    if t.startswith(("HOLD-ALL", "HOLD-MAIN", "HOLD-INTEGRATION")):
        return ["hold-file"]
    if t.startswith("chain order:"):
        return ["chain-order"]
    if t.startswith("not its turn"):
        return ["not-its-turn"]
    if t.startswith("no grading receipt"):
        return ["no-receipt"]
    if t.startswith("signer recheck"):
        return ["signer-recheck"]
    if t.startswith("CI "):
        return ["ci"]
    if t.startswith("sim:") or t.startswith("conflicts on the chain"):
        return ["sim/merge-conflict"]
    if t.startswith("union check RED"):
        return ["union-red"]
    if t.startswith(("union check pending", "union check launched", "union of this change is the chain's row", "union HELD",
                     "union PASS on merged tree")):
        return ["union-pending"]
    return ["other"]


def _queued_heads():
    heads = {}
    for path in QUEUE_FILES:
        for pr, head, _ in tailer.read_queue_file(path) or []:
            heads[pr] = head
    return heads


def _end(c, row, why=None):
    c.execute("UPDATE refusals SET open=0 WHERE id=?", (row["id"],))
    T.emit(c, "merge.refusal_ended", row["pr"], t=row["last_seen"], head=row["head"], reason=row["reason"], log=row["log"],
           first_seen=row["first_seen"], last_seen=row["last_seen"], n=row["n"], secs=row["last_seen"] - row["first_seen"],
           **({"backfill": True} if row["backfill"] else {}))


def _refusal(c, open_rows, log, pr, head, reason, t, text, backfill):
    key = (pr, head, reason)
    row = open_rows.get(key)
    if row is not None and t - row["last_seen"] > REFUSAL_GAP:
        _end(c, row)
        row = None
    if row is None:
        cur = c.execute("INSERT INTO refusals (log, pr, head, reason, first_seen, last_seen, n, sample, open, backfill) "
                        "VALUES (?,?,?,?,?,?,1,?,1,?)", (log, pr, head, reason, t, t, text[:200], int(backfill)))
        open_rows[key] = dict(id=cur.lastrowid, log=log, pr=pr, head=head, reason=reason, first_seen=t, last_seen=t, n=1,
                              backfill=int(backfill))
        T.emit(c, "merge.refusal_started", pr, t=t, head=head, reason=reason, log=log, text=text[:200],
               **({"backfill": True} if backfill else {}))
        return
    row["last_seen"] = max(row["last_seen"], t)
    row["n"] += 1
    row["dirty"] = True


def collect(c, ctx):
    c.executescript(SCHEMA)
    now = tailer.clock(ctx)
    heads = None
    open_rows = {(r["pr"], r["head"], r["reason"]): dict(r) for r in c.execute("SELECT * FROM refusals WHERE open=1")}
    for log, path, key in LOGS:
        lines, backfill, _ = tailer.tail_lines(c, key, path, BACKFILL_LINES)
        if not lines:
            continue
        times = tailer.date_batch([tailer.line_stamp(l) for l in lines], now)
        bf = {"backfill": True} if backfill else {}
        for line, t in zip(lines, times):
            m = LINE.match(line)
            if not m or t is None:
                continue
            verb, pr, rest = m.group("verb"), int(m.group("pr")), m.group("rest")
            if verb == "REFUSE":
                if heads is None:
                    heads = _queued_heads()
                for reason in classify(rest):
                    _refusal(c, open_rows, log, pr, heads.get(pr, ""), reason, t, rest, backfill)
                lm = LAUNCHED.search(rest)
                if lm:
                    T.emit(c, "union.launch", pr, t=t, tree=lm.group("tree"), tag=lm.group("tag"), ok=True, source="merge-log",
                           log=log, **bf)
            elif verb == "AUTOMERGED":
                mm = MERGED.match(rest)
                if mm:
                    T.emit(c, "merge.merged", pr, t=t, head8=mm.group("head8")[:8], target=mm.group("target"), sha=mm.group("sha"),
                           tree=mm.group("tree"), log=log, **bf)
                else:
                    T.emit(c, "merge.unparsed", pr, t=t, text=line[:300], log=log, **bf)
            elif verb == "AUTOMERGED-TREE-DIFF":
                T.emit(c, "merge.tree_diff", pr, t=t, text=rest[:300], log=log, **bf)
            elif verb == "STOP":
                T.emit(c, "merge.stop", pr, t=t, text=rest[:300], log=log, **bf)
            elif verb == "UNION-OK":
                um = UNION_OK.match(rest)
                T.emit(c, "merge.union_ok", pr, t=t, tree=um.group("tree") if um else None,
                       status=(um.group("status") if um else rest)[:200], log=log, **bf)
    for row in open_rows.values():
        if row.get("dirty"):
            c.execute("UPDATE refusals SET last_seen=?, n=? WHERE id=?", (row["last_seen"], row["n"], row["id"]))
    for row in list(open_rows.values()):
        if now - row["last_seen"] > REFUSAL_GAP:
            _end(c, row)
