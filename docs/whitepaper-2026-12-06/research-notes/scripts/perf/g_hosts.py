#!/usr/bin/env python3
"""Launch attempts per AEDT day by build host. Input: launch-hosts.txt, made by
   find /var/tmp/example-lane/rr -maxdepth 1 -name '*.launch.out' -exec grep -H -m1 -o -E 'REMOTE-RUN requesting [^ ]+( builder@[0-9.]+)?' {} +
and rr-files.tsv (find -printf name, size, mtime). Host addresses are mapped to role names by first-use order; none is printed."""
import collections, datetime, os
S = os.path.dirname(os.path.abspath(__file__)); TZ = datetime.timezone(datetime.timedelta(hours=11))
mt = {}
for l in open(S + "/rr-files.tsv"):
    p = l.rstrip("\n").split("\t"); mt[p[0]] = float(p[2])
recs = []
for l in open(S + "/launch-hosts.txt"):
    f, _, r = l.rstrip("\n").partition(":"); f = f[2:]
    h = r.split("requesting ")[1].split(); key = h[-1].split("@")[-1] if len(h) > 1 else h[0]
    if f in mt: recs.append((mt[f], key))
first = {}
for t, k in sorted(recs): first.setdefault(k, t)
alias = {}
for i, (k, t) in enumerate(sorted(first.items(), key=lambda x: x[1])): alias[k] = f"host{i+1}"
day = collections.defaultdict(collections.Counter)
for t, k in recs: day[datetime.datetime.fromtimestamp(t, TZ).date()][alias[k]] += 1
ks = sorted(set(alias.values()), key=lambda a: int(a[4:]))
print("day(AEDT)\t" + "\t".join(ks))
for d in sorted(day): print(d.isoformat() + "\t" + "\t".join(str(day[d][k]) for k in ks))
for k, t in sorted(first.items(), key=lambda x: x[1]): print("first launch on", alias[k], datetime.datetime.fromtimestamp(t, TZ).isoformat(timespec="minutes"), "; last", datetime.datetime.fromtimestamp(max(x for x, kk in recs if kk == k), TZ).isoformat(timespec="minutes"), "; n", sum(1 for x, kk in recs if kk == k))
