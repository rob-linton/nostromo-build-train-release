#!/usr/bin/env python3
# print gaps > N minutes between consecutive dated lines; optional regex filter on lines
import sys, re, datetime
path, thr = sys.argv[1], float(sys.argv[2]); filt = re.compile(sys.argv[3]) if len(sys.argv) > 3 else None
prev = None; prevln = None
for ln in open(path, errors='replace'):
    if filt and not filt.search(ln): continue
    try: t = datetime.datetime.strptime(ln[:20], '%Y-%m-%dT%H:%M:%SZ')
    except ValueError: continue
    if prev and (t - prev).total_seconds() > thr*60:
        print(f"GAP {(t-prev).total_seconds()/60:.0f} min  {prev}Z -> {t}Z")
    prev = t
