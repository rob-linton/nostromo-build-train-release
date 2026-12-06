#!/usr/bin/env python3
# Build GitHub search date slices (AEDT-day aligned) with <= CAP main merges each, from main-log.tsv
import sys, datetime, collections
S = sys.argv[1]; CAP = 550
AEDT = datetime.timezone(datetime.timedelta(hours=11))
days = collections.Counter()
for l in open(f"{S}/main-log.tsv"):
    p = l.rstrip("\n").split("\t")
    cd = datetime.datetime.fromisoformat(p[2].replace("Z", "+00:00")).astimezone(AEDT)
    days[cd.date()] += 1
d = datetime.date(2026, 10, 6); end = datetime.date(2026, 12, 6)
cur_start = d; acc = 0; out = []
while d <= end:
    n = days.get(d, 0)
    if acc and acc + n > CAP:
        out.append((cur_start, d - datetime.timedelta(days=1), acc)); cur_start = d; acc = 0
    acc += n; d += datetime.timedelta(days=1)
out.append((cur_start, end, acc))
for a, b, n in out:
    # AEDT day a 00:00 = (a-1)T13:00Z ; AEDT day b 23:59:59 = bT12:59:59Z
    s = datetime.datetime.combine(a, datetime.time(0), AEDT).astimezone(datetime.timezone.utc)
    e = datetime.datetime.combine(b, datetime.time(23, 59, 59), AEDT).astimezone(datetime.timezone.utc)
    print(s.strftime("%Y-%m-%dT%H:%M:%SZ"), e.strftime("%Y-%m-%dT%H:%M:%SZ"), n, a, b)
