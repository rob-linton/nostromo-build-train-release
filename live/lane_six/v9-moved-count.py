#!/usr/bin/env python3
# v9-moved-count.py (L6 12 Dec 14:0xZ, XO via observer ruling): count the rows auto-one v9 PLACED (since install 13:57:24Z) that carry a
# step on rr/moved-to-cut.txt: row, PR, gate(s), row-hours (started->ended, or ->now if running; queued rows 0). Read-only.
import re, sqlite3, time, sys
RR='/var/tmp/example-lane/rr'; SINCE=sys.argv[1] if len(sys.argv)>1 else '2026-12-12T13:57:24Z'
rules=[]; gl=[]
for l in open(RR+'/gated-rows.tsv'):
    if l.startswith('#') or not l.strip(): continue
    f=l.rstrip('\n').split('\t')
    if len(f)>1: gl.append(f[1])
for l in open(RR+'/moved-to-cut.txt'):
    if l.startswith('#') or not l.strip(): continue
    r=l.rstrip('\n').split('\t')[0]
    if r=='@gated-rows-labels': rules += [('^T:'+re.escape(x)+'$', x) for x in gl]
    else: rules.append((r, r))
def moved(tok):
    t=tok if tok.startswith('T:') else tok
    return [lab for r,lab in rules if re.search(r, t) or re.search(r, 'T:'+t)]
c=sqlite3.connect('file:/home/reviewer/train-v3/state.db?mode=ro',uri=True)
now=time.time(); tot=0.0; n=0
pl=re.compile(r'^(\S+) PLACED #(\d+) ([0-9a-f]{8}) (l6one\d+|cover\d+one) \([^)]*\)(?: gates)?: (.*)$')
for l in open(RR+'/auto-one.log'):
    if l[:20] < SINCE: continue
    m=pl.match(l.rstrip('\n'))
    if not m: continue
    ts,pr,h8,stem,rest=m.groups()
    toks=re.sub(r'\(L6_SAC_LIST=[^)]*\)','',rest).split()
    hits=sorted({t for t in toks if moved(t)})
    if not hits: continue
    rh=0.0; st='not-launched'
    for tag,s,e,state in c.execute("select tag,started_at,ended_at,state from rows where tag like ? and sha8=?",(stem+'-%',h8)):
        st=state
        if s: rh+=((e or now)-s)/3600
    n+=1; tot+=rh
    print(f"{ts} {stem}-{h8} #{pr} {st} gates={','.join(hits)} row-h={rh:.2f}")
print(f"TOTAL v9 rows on the moved list since {SINCE}: {n}, row-hours {tot:.2f}")
