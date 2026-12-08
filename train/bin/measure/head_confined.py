#!/usr/bin/env python3
"""head_confined.py <from UTC YYYY-MM-DDTHH:MM:SS> [<to>]: how often a host stood open while every caller was told to wait
behind a head that could not use that host. READ-ONLY on the engine's decision log.

Found 8 Dec 2026: a whole-crate row at the head of the ordered queue is kept off a host that already runs its five
whole-crate rows (rr/TL-CAP, per host). When the other host is paced, that head is refused, and the host at its cap,
which pacing would let take a start, stays shut for every other row: only the head may start. The asking-head rule
passes over whole-crate rows only when EVERY host is at the cap.

For every "WAIT: head is ..." answer: the effective head's own last answer within 70 s. If that was a pacing refusal
naming only some hosts and the waiting caller had another host open, the second is counted, by kind of head. Stretches
join seconds up to 6 s apart. "Starts a 20-second gap would allow" is one-step and an upper bound: nothing is carried
forward, and each start would add its own reservation and load."""
import json, os, time, calendar, collections, sys, bisect, re
p=os.path.expanduser('~/train-v3/sched-decisions.jsonl')
t0=calendar.timegm(time.strptime(sys.argv[1],'%Y-%m-%dT%H:%M:%S')); t1=calendar.timegm(time.strptime(sys.argv[2],'%Y-%m-%dT%H:%M:%S')) if len(sys.argv)>2 else int(time.time())
TL=re.compile(r'check-tests-lane|\sl[0-9]tl[0-9]{4,6}[a-z]?\s')
rows=[]
with open(p,'rb') as f:
    f.seek(0,2); f.seek(max(0,f.tell()-(700<<20))); f.readline()
    for l in f:
        try: d=json.loads(l)
        except Exception: continue
        if t0<=d.get('t',0)<=t1: rows.append(d)
by=collections.defaultdict(list)
for r in rows: by[(r.get('hint') or '').strip()].append(r)
bt={h:[x['t'] for x in v] for h,v in by.items()}
HOSTS=('worker_a','worker_b')
def held(text): return {h for h in HOSTS if (h+'(') in (text or '')}
cat=collections.Counter(); secs=collections.defaultdict(set); heads=collections.Counter(); openhost=collections.Counter()
waits=0
for r in rows:
    w=r.get('reason') or ''
    if not w.startswith('WAIT') or not r.get('head'): continue
    waits+=1
    hd=(r['head'].get('eff_head') or r['head'].get('head') or '').split('|')[0].strip()
    istl=bool(TL.search(' '+hd+' '))
    copen={h for h in (r.get('loads') or {})}-held(r.get('pace'))
    v=by.get(hd); before=None
    if v:
        i=bisect.bisect_right(bt[hd],r['t'])
        if i>0 and r['t']-v[i-1]['t']<=70: before=v[i-1]
    if before is None: cat['head not seen asking in the 70 s before']+=1; secs['unseen'].add(r['t']); continue
    bw=before.get('reason') or ''
    if before.get('rc')==0: cat['head had just started (list not yet updated)']+=1; continue
    if bw.startswith('HOLD: PACE'):
        hh=held(bw); free=copen-hh
        if free:
            cat['head refused by pacing on %s only; the caller had %s open; head is %s'%('+'.join(sorted(hh)),'+'.join(sorted(free)),'whole-crate' if istl else 'another kind')]+=1
            secs['capblock' if istl else 'otherblock'].add(r['t']); heads[hd[-50:]]+=1; openhost['+'.join(sorted(free))]+=1
        else: cat['head refused by pacing on every host the caller had open (caller raced it)']+=1
    elif bw.startswith('HOLD: TL-CAP'): cat['head held by the whole-crate cap on every host']+=1; secs['tlcap'].add(r['t'])
    elif bw.startswith('WAIT'): cat['head itself told to wait (it was not the head a moment before)']+=1
    else: cat['head: '+bw[:40]]+=1
T=rows[-1]['t']-rows[0]['t']
print('WINDOW %s to %s UTC (%d min): %d waits behind the head'%(time.strftime('%H:%M',time.gmtime(rows[0]['t'])),time.strftime('%H:%M',time.gmtime(rows[-1]['t'])),T/60,waits))
for k,n in cat.most_common(12): print('  %5d (%.0f%%) %s'%(n,100.0*n/waits,k))
st=[r for r in rows if r.get('rc')==0]
print('distinct seconds with a caller told to wait while a host it could use was open and the head could not use that host: whole-crate head %d s (%.1f%% of the window), other head %d s; starts in the window %d (%.0f an hour)'%(len(secs['capblock']),100.0*len(secs['capblock'])/T,len(secs['otherblock']),len(st),len(st)*3600.0/T))
# stretches of capblock seconds (gap <= 5 s joins)
s=sorted(secs['capblock']); runs=[]
for x in s:
    if runs and x-runs[-1][1]<=6: runs[-1][1]=x
    else: runs.append([x,x])
d=sorted(b-a+1 for a,b in runs)
if d: print('  in %d stretches: median %d s, longest %d s, total %d s; stretches of 20 s or more (room for at least one start at the short gap): %d; starts a 20-second gap would allow across them: %d'%(len(d),d[len(d)//2],d[-1],sum(d),sum(1 for x in d if x>=20),sum(1+x//20 for x in d)))
print('  which host stood open:',dict(openhost)); print('  heads:',heads.most_common(6))
