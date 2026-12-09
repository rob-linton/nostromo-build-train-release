"""tailer: shared helpers for the log-tailing collectors (collect_merge, collect_signer, collect_unions).

Reads only. Nothing here raises on a missing, truncated or half-written file: the caller gets an empty batch.

  tail_lines(c, key, path)      the complete lines appended since the last pass (byte offset kept in kv)
  date_batch(secs_of_day, now)  epoch seconds for a batch of lines that carry a UTC time of day and no date
  date_hms(sec_of_day, now)     the same rule for one line
  line_stamp(line)              a line's stamp: 'HH:MM:SSZ ...' -> seconds of day; 'YYYY-MM-DDTHH:MM:SSZ ...' -> Epoch
"""
import calendar
import os
import re
import time

import trainlib as T

HMS = re.compile(r"^(\d\d):(\d\d):(\d\d)Z ")
STAMP = re.compile(r"^(?:(\d{4}-\d\d-\d\d)T)?(\d\d):(\d\d):(\d\d)Z ")
FUTURE_SLACK = 600      # a line may read up to 10 minutes "ahead" of the clock before it is taken to be yesterday's
BACKFILL_LINES = 2000
MAX_BATCH = 24 << 20    # never take more than this many bytes in one pass; a larger gap restarts at the tail


def sec_of_day(line):
    """'HH:MM:SSZ text' -> seconds since midnight UTC, or None when the line does not start with a time."""
    m = HMS.match(line)
    if not m:
        return None
    h, mi, s = int(m.group(1)), int(m.group(2)), int(m.group(3))
    if h > 23 or mi > 59 or s > 60:
        return None
    return h * 3600 + mi * 60 + s


class Epoch(int):
    """A line's own moment (UTC epoch seconds), read from a stamp that carries its date. date_batch takes it as it is."""


def line_stamp(line):
    """A merge-log line's stamp, either form (the observer, 10 Dec: rr/automerge.sh writes the full UTC stamp from then on;
    the lines before carry the time only, and both stay in the file):
      'HH:MM:SSZ text'             -> seconds since midnight UTC (int), dated later by date_batch / date_hms
      'YYYY-MM-DDTHH:MM:SSZ text'  -> Epoch, the line's own moment
      anything else (or an impossible date or time) -> None"""
    m = STAMP.match(line)
    if not m:
        return None
    h, mi, s = int(m.group(2)), int(m.group(3)), int(m.group(4))
    if h > 23 or mi > 59 or s > 60:
        return None
    if m.group(1) is None:
        return h * 3600 + mi * 60 + s
    try:
        d = time.strptime(m.group(1), "%Y-%m-%d")
    except ValueError:
        return None
    return Epoch(calendar.timegm((d.tm_year, d.tm_mon, d.tm_mday, h, mi, s, 0, 0, 0)))


def date_hms(sod, now):
    """Today's UTC date, or yesterday's when today would put the line more than 10 minutes in the future."""
    t = now - now % 86400 + sod
    if t > now + FUTURE_SLACK:
        t -= 86400
    return t


def date_batch(sods, now):
    """sods: seconds of day in file order (None for an undated line; an Epoch for a line whose stamp carries its date, see
    line_stamp). -> epoch seconds per line.

    An Epoch is the line's own moment, and the time-only lines before it are dated going back from it. With no Epoch after
    it, the newest time-only line is dated against the clock (date_hms). Going back, a line whose time of day is more than 10
    minutes later than the line after it was written the day before. A line without a time takes the time of the dated
    line before it (or after it, at the start of the batch). A silence of over 24 hours cannot be seen: the lines before
    it are dated one day late for each day missed."""
    out = [None] * len(sods)
    nxt = None
    for i in range(len(sods) - 1, -1, -1):
        s = sods[i]
        if s is None:
            continue
        if isinstance(s, Epoch):
            t = int(s)
        elif nxt is None:
            t = date_hms(s, now)
        else:
            t = nxt - nxt % 86400 + s
            if t > nxt + FUTURE_SLACK:
                t -= 86400
        out[i] = nxt = t
    last = None
    for i, t in enumerate(out):          # undated lines: carry the previous dated line forward
        if t is None:
            out[i] = last
        else:
            last = t
    first = next((t for t in out if t is not None), None)
    return [first if t is None else t for t in out]   # leading undated lines; all None when nothing in the batch is dated


def _backfill_start(f, size, nlines):
    """Byte offset where the last nlines complete lines begin."""
    chunk = 1 << 20
    while True:
        start = max(0, size - chunk)
        f.seek(start)
        data = f.read(size - start)
        pos = len(data)
        if data.endswith(b"\n"):
            pos -= 1
        found = 0
        while found < nlines:
            pos = data.rfind(b"\n", 0, pos)
            if pos < 0:
                break
            found += 1
        if pos >= 0:
            return start + pos + 1
        if start == 0 or chunk >= MAX_BATCH:
            return start if start == 0 else start + data.find(b"\n") + 1
        chunk *= 2


def tail_lines(c, key, path, backfill_lines=BACKFILL_LINES, commit=True):
    """-> (lines, backfill, new_offset). lines: complete lines (text, no newline) appended since the last pass.

    First pass (no offset in kv), a file that shrank or was replaced: start at the last backfill_lines lines and report
    backfill=True. The offset is stored under kv tail.<key>.off (and the inode under tail.<key>.ino) when commit is
    true; a caller that wants to stop short (the signer, at an unfinished round) passes commit=False and calls
    tail_commit itself."""
    try:
        st = os.stat(path)
        f = open(path, "rb")
    except OSError:
        return [], False, None
    with f:
        size = st.st_size
        off = T.kv_get(c, f"tail.{key}.off")
        ino = T.kv_get(c, f"tail.{key}.ino")
        backfill = False
        try:
            off = int(off) if off is not None else None
        except ValueError:
            off = None
        if off is None or off > size or (ino is not None and ino != str(st.st_ino)) or size - off > MAX_BATCH:
            backfill = True
            try:
                off = _backfill_start(f, size, backfill_lines)
            except OSError:
                return [], False, None
        try:
            f.seek(off)
            data = f.read(size - off)
        except OSError:
            return [], False, None
    end = data.rfind(b"\n")
    if end < 0:
        data, new_off = b"", off                      # no complete line yet
    else:
        data, new_off = data[:end], off + end + 1
    lines = data.decode("utf-8", "replace").split("\n") if data else []
    if commit:
        tail_commit(c, key, new_off, st.st_ino)
    else:
        T.kv_set(c, f"tail.{key}.ino", st.st_ino)
    return lines, backfill, new_off


def tail_commit(c, key, off, ino=None):
    T.kv_set(c, f"tail.{key}.off", int(off))
    if ino is not None:
        T.kv_set(c, f"tail.{key}.ino", ino)


def clock(ctx):
    """The collector's clock: ctx['now'] in tests, the wall clock otherwise."""
    return int((ctx or {}).get("now") or T.now())


def read_queue_file(path):
    """A merge queue file -> [(pr, head40, target)] in file order, or None when it cannot be read (missing, mid-write).
    Blank and # lines are ignored; a line that is not '<PR> <head> <target>' is skipped."""
    try:
        with open(path, "r", errors="replace") as f:
            text = f.read(1 << 20)
    except OSError:
        return None
    out = []
    for line in text.splitlines():
        w = line.split()
        if len(w) < 2 or line.lstrip().startswith("#") or not w[0].isdigit():
            continue
        if not re.fullmatch(r"[0-9a-f]{7,40}", w[1]):
            continue
        out.append((int(w[0]), w[1], w[2] if len(w) > 2 else ""))
    return out
