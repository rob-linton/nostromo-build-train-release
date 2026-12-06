"""collect_signer: the signer's rounds and verdict changes from lane-nine/autosign-timer.log (WP2). Reads only.

The log (about 28 MB) is never read whole: the first pass starts BACKFILL_BYTES from the end, later passes at the stored
offset. Format (autosign-timer.sh, autosign-l9.py main()):

  == 2026-12-06T00:35:53Z round 149 ready: 10224 10880 ...        a round starts (the PRs it will grade)
  #85772 f746ba68 base=main SIGN SIGNED QUEUED HOLD: <note>        one line per head: the verdict is SIGN or REFUSE,
  #85230 22bfee43 base=main REFUSE                                  then flags SIGNED, QUEUED, NOT-QUEUED: <note>,
     T: scripts-only PR: ...                                        HOLD: <note>, WITHDRAWN ..., SKIPPED-<why>
     A: no arm result at head ...                                   indented lines: reasons '<LETTER>: text' and notes
  == round 149 done in 913 s                                        the round ends

The signer prints a round's verdicts when it finishes, so an unfinished round is left unread (the offset stays at its
'==' line) and is read again next pass.

Events
  signer.round    subject round number; started (epoch), secs, ready (count), verdicts {SIGN: n, REFUSE: n},
                  signed, queued, skipped, heads; incomplete=true when the round has no 'done' line
  signer.verdict  subject PR; head, base, verdict, flags, classes (reason letters), reasons (first 5 lines), note,
                  prev (the verdict before); emitted only when the verdict, its flags or its reason classes change for
                  that (PR, head). A SKIPPED-* line (the signer reused its last grade) changes nothing.
kv: signer.last_round_start, signer.last_round_secs, signer.cycle_secs (start to start), signer.last_round
Table signer_last: the last verdict per (PR, head).
"""
import calendar
import json
import os
import re
import time

import trainlib as T
import tailer

LOG = os.environ.get("TRAIN_SIGNER_LOG", os.path.join(T.STAGE89, "autosign-timer.log"))
BACKFILL_BYTES = int(os.environ.get("TRAIN_SIGNER_BACKFILL_BYTES", str(4 << 20)))
KEY = "signer"

SCHEMA = """
CREATE TABLE IF NOT EXISTS signer_last (
  pr INTEGER, head TEXT, base TEXT, verdict TEXT, flags TEXT, classes TEXT, note TEXT, first_seen INTEGER,
  changed_at INTEGER, seen_at INTEGER, round INTEGER, PRIMARY KEY (pr, head));
"""

START = re.compile(r"^== (\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ) round (\d+) ready:(.*)$")
DONE = re.compile(r"^== round (\d+) done in (\d+) s")
HEAD = re.compile(r"^#(?P<pr>\d+) (?P<head>[0-9a-f]*) base=(?P<base>\S*) (?P<verdict>[A-Z]+)(?P<rest>.*)$")
REASON = re.compile(r"^   ([A-Z]): ")
FLAGS = (("SIGNED", re.compile(r"(?:^| )SIGNED(?: |$)")), ("QUEUED", re.compile(r"(?:^| )QUEUED(?: |$)")),
         ("NOT-QUEUED", re.compile(r"(?:^| )NOT-QUEUED: ")), ("HOLD", re.compile(r"(?:^| )HOLD: ")),
         ("WITHDRAWN", re.compile(r"(?:^| )WITHDRAWN ")), ("SKIPPED", re.compile(r"(?:^| )SKIPPED-[A-Z-]+\s*$")))
NOTE_START = re.compile(r" (?:NOT-QUEUED:|HOLD:|WITHDRAWN) ")
NOTE = re.compile(r"(?:NOT-QUEUED|HOLD): (.*?)(?: SKIPPED-[A-Z-]+)?\s*$")


def _epoch(iso):
    return calendar.timegm(time.strptime(iso, "%Y-%m-%dT%H:%M:%SZ"))


def _read(c):
    """-> (lines with byte offsets, backfill, inode) from the stored offset; first pass from BACKFILL_BYTES before the end."""
    try:
        st = os.stat(LOG)
        f = open(LOG, "rb")
    except OSError:
        return None
    with f:
        size = st.st_size
        off = T.kv_get(c, f"tail.{KEY}.off")
        ino = T.kv_get(c, f"tail.{KEY}.ino")
        try:
            off = int(off) if off is not None else None
        except ValueError:
            off = None
        backfill = False
        try:
            if off is None or off > size or (ino is not None and ino != str(st.st_ino)) or size - off > tailer.MAX_BATCH:
                backfill = True
                off = max(0, size - BACKFILL_BYTES)
                if off:
                    f.seek(off)
                    off += len(f.readline())       # drop the partial line the seek landed in
            f.seek(off)
            data = f.read(size - off)
        except OSError:
            return None
    out = []
    pos = off
    for raw in data.split(b"\n")[:-1]:             # the piece after the last newline is not a complete line
        out.append((pos, raw.decode("utf-8", "replace")))
        pos += len(raw) + 1
    return out, backfill, st.st_ino, pos


def _finish(c, rnd, backfill, done_secs):
    """A round is over: emit its summary and the verdict changes in it."""
    t_end = rnd["started"] + (done_secs or 0)
    counts, signed, queued, skipped = {}, 0, 0, 0
    bf = {"backfill": True} if backfill else {}
    for h in rnd["heads"]:
        counts[h["verdict"]] = counts.get(h["verdict"], 0) + 1
        signed += "SIGNED" in h["flags"]
        queued += "QUEUED" in h["flags"]
        if "SKIPPED" in h["flags"]:
            skipped += 1
        classes = sorted(set(h["classes"]))
        flags = [f for f in h["flags"] if f != "SKIPPED"]
        old = c.execute("SELECT * FROM signer_last WHERE pr=? AND head=?", (h["pr"], h["head"])).fetchone()
        if old is not None and "SKIPPED" in h["flags"]:
            c.execute("UPDATE signer_last SET seen_at=?, round=? WHERE pr=? AND head=?", (t_end, rnd["n"], h["pr"], h["head"]))
            continue
        same = (old is not None and old["verdict"] == h["verdict"] and json.loads(old["flags"] or "[]") == flags
                and json.loads(old["classes"] or "[]") == classes)
        if same:
            c.execute("UPDATE signer_last SET seen_at=?, round=?, note=? WHERE pr=? AND head=?",
                      (t_end, rnd["n"], h["note"], h["pr"], h["head"]))
            continue
        c.execute("INSERT INTO signer_last (pr, head, base, verdict, flags, classes, note, first_seen, changed_at, seen_at, round) "
                  "VALUES (?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(pr, head) DO UPDATE SET base=excluded.base, verdict=excluded.verdict, "
                  "flags=excluded.flags, classes=excluded.classes, note=excluded.note, changed_at=excluded.changed_at, "
                  "seen_at=excluded.seen_at, round=excluded.round",
                  (h["pr"], h["head"], h["base"], h["verdict"], json.dumps(flags), json.dumps(classes), h["note"], t_end, t_end,
                   t_end, rnd["n"]))
        T.emit(c, "signer.verdict", h["pr"], t=t_end, head=h["head"], base=h["base"], verdict=h["verdict"], flags=flags,
               classes=classes, reasons=h["reasons"][:5], note=h["note"], round=rnd["n"], round_started=rnd["started"],
               prev=(None if old is None else {"verdict": old["verdict"], "flags": json.loads(old["flags"] or "[]"),
                                               "classes": json.loads(old["classes"] or "[]")}),
               **({"skipped": True} if "SKIPPED" in h["flags"] else {}), **bf)
    T.emit(c, "signer.round", rnd["n"], t=t_end, started=rnd["started"], secs=done_secs, ready=rnd["ready"], verdicts=counts,
           heads=len(rnd["heads"]), signed=signed, queued=queued, skipped=skipped,
           **({"incomplete": True} if done_secs is None else {}), **bf)
    if done_secs is not None:
        T.kv_set(c, "signer.last_round_secs", done_secs)
        T.kv_set(c, "signer.last_round_done", t_end)


def _saw_start(c, started, n):
    """kv for the watchdog: the newest round start and the start-to-start cycle. Safe to call again for the same round."""
    last = T.kv_get(c, "signer.last_round_start")
    try:
        last = int(last) if last is not None else None
    except ValueError:
        last = None
    if last == started:
        return
    if last is not None and started > last:
        T.kv_set(c, "signer.cycle_secs", started - last)
    if last is None or started > last:
        T.kv_set(c, "signer.last_round_start", started)
        T.kv_set(c, "signer.last_round", n)


def collect(c, ctx):
    c.executescript(SCHEMA)
    got = _read(c)
    if got is None:
        return
    lines, backfill, ino, end = got
    rnd = None            # the round being read
    commit_to = end       # where the next pass starts: the end, or the '==' line of an unfinished round
    for pos, line in lines:
        m = START.match(line)
        if m:
            if rnd is not None:                    # the timer was restarted mid-round: the old round never finished
                _finish(c, rnd, backfill, None)
            try:
                started = _epoch(m.group(1))
            except ValueError:
                rnd = None
                continue
            rnd = {"n": int(m.group(2)), "started": started, "ready": len(m.group(3).split()), "heads": [], "pos": pos}
            _saw_start(c, started, rnd["n"])
            continue
        if rnd is None:
            continue
        m = DONE.match(line)
        if m:
            _finish(c, rnd, backfill, int(m.group(2)))
            rnd = None
            continue
        m = HEAD.match(line)
        if m:
            rest = m.group("rest")
            nm = NOTE.search(rest)
            lead = NOTE_START.split(rest, 1)[0]    # SIGNED and QUEUED are read before any free-text note
            rnd["heads"].append({"pr": int(m.group("pr")), "head": m.group("head"), "base": m.group("base"),
                                 "verdict": m.group("verdict"),
                                 "flags": [k for k, rx in FLAGS if rx.search(lead if k in ("SIGNED", "QUEUED") else rest)],
                                 "note": nm.group(1)[:240] if nm else (rest.strip()[:240] if "WITHDRAWN" in rest else ""),
                                 "classes": [], "reasons": []})
            continue
        if line.startswith("   ") and rnd["heads"]:
            h = rnd["heads"][-1]
            h["reasons"].append(line.strip()[:220])
            m = REASON.match(line)
            if m:
                h["classes"].append(m.group(1))
    if rnd is not None:
        commit_to = rnd["pos"]
    tailer.tail_commit(c, KEY, commit_to, ino)
