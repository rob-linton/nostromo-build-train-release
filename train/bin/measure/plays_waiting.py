#!/usr/bin/env python3
"""Which held changes wait for a play, how long each has stood ready, and which hold outlived its play. Read only.

    python3 train/bin/measure/plays_waiting.py            the open changes, longest first, then one summary line

The observer, 27 Dec 2026 17:22 AEDT: an install, update, day-1, sign-in or keys change is played when its package is ready;
the measure is "ready no longer than 30 minutes before its play begins". READY is counted from the later of two times: the
hold's text was written, and the last row at the head ended. A row still running: not ready. The package's own time is not
known here, so a figure can be too high, never too low by a row.
OUTLIVED: a page in the hand-over folder, written after the hold, has a TITLE that says played and PASS, and names the change near its top. The page's
words are data: the line asks a person, and nothing here changes a hold, a label or a row.
"""
import calendar, glob, os, re, sqlite3, sys, time

RR = os.environ.get('RR_DIR', '/var/tmp/example-lane/rr')
PAGES = os.environ.get('HANDOFF_DIR', '/var/tmp/xo-handoff')
STATE = os.environ.get('TRAIN_V3_STATE', os.path.expanduser('~/train-v3'))
LIMIT_MIN = 30
HEAD = re.compile(r'HOLD #(\d+) at ([0-9a-f]{8})\w* \((\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ)')
HOUR = re.compile(r'\b([01]\d|2[0-3]):[0-5]\d\b')  # "PLAY 22:30 on 9944": the hour is fixed, a night on the drive cannot begin sooner
PLAY = re.compile(r"\bplay(s|ed)?\b", re.I)


def asks_for_a_play(text):
    """The text names a play that is still to come. `reader:` and the parts already done are not reasons."""
    body = re.split(r'\breader:', text)[0]
    body = re.sub(r'\([^)]*\bplayed\b[^)]*\)', '', body, flags=re.I)
    return bool(PLAY.search(body)) and not re.search(r'\b(cluster|OPERATOR)\b', body)


def planned(text):
    """The play's own hour, if the text gives one after the word play; the hour a name was given comes before it."""
    m = PLAY.search(text)
    m = m and HOUR.search(text[m.end():])
    return m[0] if m else None


def outlived(number, head, since, pages):
    """The first page (name, text, written at) that says this change was played and passed after the hold was written."""
    who = re.compile(r'(?<![0-9a-f])(#?%s|%s[0-9a-f]*)(?![0-9a-f])' % (number, head))
    for name, text, at in sorted(pages, key=lambda p: p[2]):
        top = text.split('\n')[:12]
        title = next((l for l in top if l.startswith('#')), '')
        if at > since and re.search(r'\bplay(ed)?\b', title, re.I) and re.search(r'\bPASS\b', title) \
                and who.search(name + '\n' + '\n'.join(top)) and not re.search(r'\b(FAIL|NOT PLAYED|not yet played)\b', '\n'.join(top)):
            return name
    return None


def ready_minutes(since, rows, now):
    """Minutes ready; None while a row runs. `rows` are (started, ended or None)."""
    if any(a and not b for a, b in rows):
        return None
    return max(0, round((now - max([since] + [b for _, b in rows if b])) / 60))


def read_pages(newer_than):
    out = []
    for f in glob.glob(PAGES + '/*.md'):
        try:
            at = os.path.getmtime(f)
            if at > newer_than:
                out.append((os.path.basename(f), open(f, errors='replace').read(6000), at))
        except OSError:
            pass
    return out


def main():
    now = time.time()
    held = []
    for f in glob.glob(RR + '/HOLD-*.txt'):
        text = ' '.join(open(f, errors='replace').read().split())
        m = HEAD.search(text)
        if m and asks_for_a_play(text[m.end():]):
            held.append((m[1], m[2], calendar.timegm(time.strptime(m[3], '%Y-%m-%dT%H:%M:%SZ')), text[m.end():].lstrip(' ,L6):')))
    db = sqlite3.connect('file:%s/state.db?mode=ro' % STATE, uri=True)
    pages = read_pages(min([h[2] for h in held], default=now))
    lines = []
    for n, h, since, text in held:
        rows = db.execute("select started_at, ended_at from rows where tag like ? and state != 'notrun'", ('%-' + h + '-%',)).fetchall()
        lines.append((ready_minutes(since, rows, now), n, h, outlived(n, h, since, pages), text))
    lines.sort(key=lambda x: -(x[0] if x[0] is not None else -1))
    for mins, n, h, page, text in lines:
        print('#%s %s %s | %s' % (n, h, ('row running' if mins is None else 'ready %d min' % mins) + (', planned %s' % planned(text) if planned(text) else ''), text[:150]))
        if page:
            print('   OUTLIVED? %s says it was played and passed. ASK the XO; nothing was changed.' % page)
    ready = [x for x in lines if x[0] is not None and not planned(x[4])]
    print('PLAYS-WAITING %s: %d changes on hold for a play, %d with an hour of their own; of the others longest ready %s, over %d min %d, holds that may have outlived their play %d' % (
        time.strftime('%H:%M', time.localtime(now)), len(lines), sum(bool(planned(x[4])) for x in lines), '%d min (#%s)' % ready[0][:2] if ready else 'none', LIMIT_MIN,
        sum(x[0] > LIMIT_MIN for x in ready), sum(bool(x[3]) for x in lines)))


if __name__ == '__main__':
    sys.exit(main())
