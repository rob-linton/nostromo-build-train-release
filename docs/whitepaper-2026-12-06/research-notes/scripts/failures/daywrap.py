#!/usr/bin/env python3
# Assign UTC dates to lines that start HH:MM:SSZ by detecting midnight wraps; anchor last line to file mtime (UTC).
import sys, os, re, datetime, collections
path = sys.argv[1]
mode = sys.argv[2] if len(sys.argv) > 2 else 'summary'
rx = re.compile(r'^(\d\d):(\d\d):(\d\d)Z ')
days = []; d = 0; prev = None; lines = []
with open(path, errors='replace') as f:
    for ln in f:
        m = rx.match(ln)
        if not m:
            lines.append((d, None, ln)); continue
        t = int(m.group(1))*3600+int(m.group(2))*60+int(m.group(3))
        if prev is not None and t < prev - 3600:  # wrap (allow 1h disorder)
            d += 1
        prev = t
        lines.append((d, t, ln))
mt = datetime.datetime.utcfromtimestamp(os.path.getmtime(path)).date()
def date_of(di): return mt - datetime.timedelta(days=(d - di))
if mode == 'dump':
    for di, t, ln in lines:
        sys.stdout.write(f"{date_of(di)}T{ln}" if t is not None else f"{date_of(di)}T??:??:??Z {ln}")
else:
    c = collections.Counter(date_of(di) for di, t, ln in lines)
    for k in sorted(c): print(k, c[k])
