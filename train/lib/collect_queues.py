"""collect_queues: both merge queues and the train's hold files (WP2, WP9). Reads only.

Queue files (lines '<PR> <head40> <target>'; blank and # lines ignored):
  rr/automerge-queue.txt       queue 'main'
  rr/automerge-queue-int.txt   queue 'int'
Table `queue` (trainlib schema): one row per queued line with its position and the time this collector first saw it.

Events
  queue.enter   subject PR; queue, head, target, pos; initial=true on the collector's first pass over a queue (the line
                was already there, so its real entry time is not known)
  queue.leave   subject PR; queue, head, queued_secs (since first seen), last_pos, entered_at
  hold.file_present  subject file name; text (first 160 characters), since (the file's mtime)
  hold.file_gone     subject file name; stood_secs, since, text

A queue file that cannot be read, or that reads differently twice 0.2 s apart (someone is writing it), is skipped for
the round: no line is reported as leaving on a half-written file.
"""
import os
import time

import trainlib as T
import tailer

QUEUES = (
    ("main", os.environ.get("TRAIN_QUEUE_MAIN", os.path.join(T.RR, "automerge-queue.txt"))),
    ("int", os.environ.get("TRAIN_QUEUE_INT", os.path.join(T.RR, "automerge-queue-int.txt"))),
)
HOLD_FILES = (
    os.environ.get("TRAIN_HOLD_ALL", os.path.join(T.RR, "HOLD-ALL")),
    os.environ.get("TRAIN_HOLD_MAIN", os.path.join(T.RR, "HOLD-MAIN")),
    os.environ.get("TRAIN_HOLD_INTEGRATION", os.path.join(T.RR, "HOLD-INTEGRATION")),
    os.environ.get("TRAIN_AMRUN_STOPPED", os.path.join(T.STAGE89, "AMRUN-STOPPED")),
)
SETTLE = float(os.environ.get("TRAIN_QUEUE_SETTLE", "0.2"))


def _stable_read(path):
    a = tailer.read_queue_file(path)
    if a is None:
        return None
    if SETTLE > 0:
        time.sleep(SETTLE)
        if tailer.read_queue_file(path) != a:
            return None
    return a


def _queue(c, name, path, now):
    lines = _stable_read(path)
    if lines is None:
        return
    first = T.kv_get(c, f"queue.{name}.seen") is None
    have = {(r["pr"], r["head"]): r for r in c.execute("SELECT * FROM queue WHERE queue=?", (name,))}
    seen = set()
    for pos, (pr, head, target) in enumerate(lines, 1):
        k = (pr, head)
        if k in seen:
            continue                     # the same line twice: the first position counts
        seen.add(k)
        old = have.get(k)
        if old is None:
            c.execute("INSERT INTO queue (queue, pr, head, pos, entered_at) VALUES (?,?,?,?,?)", (name, pr, head, pos, now))
            T.emit(c, "queue.enter", pr, t=now, queue=name, head=head, target=target, pos=pos, **({"initial": True} if first else {}))
        elif old["pos"] != pos:
            c.execute("UPDATE queue SET pos=? WHERE queue=? AND pr=? AND head=?", (pos, name, pr, head))
    for k, old in have.items():
        if k in seen:
            continue
        c.execute("DELETE FROM queue WHERE queue=? AND pr=? AND head=?", (name, k[0], k[1]))
        T.emit(c, "queue.leave", k[0], t=now, queue=name, head=k[1], queued_secs=now - (old["entered_at"] or now),
               last_pos=old["pos"], entered_at=old["entered_at"])
    T.kv_set(c, f"queue.{name}.seen", now)
    T.kv_set(c, f"queue.{name}.len", len(seen))


def _hold(c, path, now):
    name = os.path.basename(path)
    since = T.kv_get(c, f"hold.{name}.since") or ""
    old_text = T.kv_get(c, f"hold.{name}.text") or ""
    try:
        st = os.stat(path)
        with open(path, "r", errors="replace") as f:
            text = f.read(160).strip()
        present = True
    except FileNotFoundError:
        present = False
    except OSError:
        return                           # unreadable this round: say nothing
    if present:
        mt = min(int(st.st_mtime), now)
        if not since:
            T.kv_set(c, f"hold.{name}.since", mt)
            T.kv_set(c, f"hold.{name}.text", text)
            T.emit(c, "hold.file_present", name, t=mt, text=text, since=mt, path=path)
        elif text != old_text:
            T.kv_set(c, f"hold.{name}.text", text)
            T.emit(c, "hold.file_present", name, t=mt, text=text, since=int(since), path=path, changed=True)
    elif since:
        T.kv_set(c, f"hold.{name}.since", "")
        T.kv_set(c, f"hold.{name}.text", "")
        T.emit(c, "hold.file_gone", name, t=now, stood_secs=now - int(since), since=int(since), text=old_text)


def collect(c, ctx):
    now = tailer.clock(ctx)
    for name, path in QUEUES:
        _queue(c, name, path, now)
    for path in HOLD_FILES:
        _hold(c, path, now)
