import json,re,collections,datetime
D=json.load(open('/tmp/lane_six/fs24_rows2.json'));now=D['now'];lo=now-86400
I1=set("1c 1d d b e z g p x r 1e j a i c k f s q h 1b y".split())
res={}
for h in('worker_a','worker_b'):
    for l in open(f'/tmp/lane_six/fs24_out_{h}.txt'):
        p=l.split(None,2)
        if len(p)<2: continue
        res[p[0]]=l.strip()
rows=[r for r in D['rows']]
hand=[r for r in rows if r['hand']]
def info(r):
    l=res.get(r['tag'],'')
    host='worker_a' if r['tag'].rsplit('-',1)[1] in I1 else 'worker_b'
    m=re.search(r'END rc=(\S+) secs=(\d+)',l)
    if m: return host,int(m.group(2)),f'ENDED rc={m.group(1)}'
    if 'S=1' in l: return host,now-r['t'],'RUNNING'
    if 'S=0' in l: return host,0,'NOT-RUN'
    return host,0,'UNREADABLE'
def lane(t):
    m=re.match(r'l([1-9])',t)
    if m and not t.startswith('l6'): return 'L'+m.group(1)
    if t.startswith('l6'): return 'L6/other (l6)'
    return 'L6/other ('+re.match(r'[a-z]+',t).group(0)+')'
def pr(t):
    m=re.match(r'[a-z]+?(\d+)',re.sub(r'^l\d','',t) if re.match(r'l\d',t) else t)
    stem=t.split('-')[0]
    m=re.search(r'(\d{4,5})',stem)
    return m.group(1) if m else 'branch'
allh=0;tot=collections.Counter();bylane=collections.Counter();bypr=collections.Counter();lanecnt=collections.Counter()
alllane=collections.Counter()
T=[]
for r in hand:
    host,secs,st=info(r)
    allh+=secs; alllane[lane(r['tag'])]+=secs
    if r['kinds']:
        auto=' auto?' if r['auto'] else ''
        T.append((lane(r['tag']),pr(r['tag']),r['tag']+auto,'; '.join(k.split(' ')[0]+k[1:].split(' (')[0] if False else k for k in r['kinds'])[:70],host,secs,st))
T.sort(key=lambda x:(x[0],x[1],x[2]))
for x in T: bylane[x[0]]+=x[5]; bypr[x[1]]+=x[5]; lanecnt[x[0]]+=1
g=sum(x[5] for x in T)
f=lambda s:'%.2f'%(s/3600)
iso=lambda e:datetime.datetime.fromtimestamp(e,datetime.UTC).strftime('%Y-%m-%d %H:%M:%SZ')
o=[]
o.append('# Hand-launched full-suite rows, last 24 h\n')
o.append(f'- Window (UTC): {iso(lo)} to {iso(now)} (now minus 86400 s)')
o.append(f'- Launch records in window: {len(rows)}')
o.append(f'- Classified hand-launched: {len(hand)} (automated excluded: {len(rows)-len(hand)})')
o.append(f'- Hand-launched full-suite rows: {len(T)}')
o.append(f'- Grand total full-suite slot-hours: {f(g)}; all hand-launched rows: {f(allh)} h; full-suite share {100*g/allh:.1f}%\n')
o.append('## Rows\n\n| lane | PR | tag | kind | host | secs | slot-hours | status |\n|---|---|---|---|---|---|---|---|')
for x in T: o.append(f'| {x[0]} | {x[1]} | {x[2]} | {x[3]} | {x[4]} | {x[5]} | {f(x[5])} | {x[6]} |')
o.append('\n## Totals by lane (full-suite)\n\n| lane | rows | slot-hours | all hand-launched slot-hours in lane | share |\n|---|---|---|---|---|')
for k,v in sorted(bylane.items(),key=lambda a:-a[1]): o.append(f'| {k} | {lanecnt[k]} | {f(v)} | {f(alllane[k])} | {100*v/alllane[k]:.1f}% |')
o.append('\n## Totals by PR (top 20, full-suite)\n\n| PR | rows | slot-hours |\n|---|---|---|')
pc=collections.Counter(x[1] for x in T)
for k,v in sorted(bypr.items(),key=lambda a:-a[1])[:20]: o.append(f'| {k} | {pc[k]} | {f(v)} |')
o.append(f'\n## Grand total\n\n- Full-suite: {f(g)} slot-hours ({len(T)} rows)\n- All hand-launched rows: {f(allh)} slot-hours ({len(hand)} rows)\n- Share: {100*g/allh:.1f}%')
st=collections.Counter(info(r)[2].split(' ')[0] for r in hand); fst=collections.Counter(x[6].split(' ')[0] for x in T)
unread=[r['tag'] for r in hand if info(r)[2]=='UNREADABLE']
autoc=sum(1 for x in T if 'auto?' in x[2]); gall=sum(1 for r in hand if r['auto'])
o.append(f'''
## Method and limits

- Launch records read from /var/tmp/example-lane/rr/launch/*.json with t >= {lo}; {len(rows)} in window.
- Excluded as automated: tags starting cover, l9union (incl. l9uniontip/l9unionc), autocover, anc, bat, l6ord, tbt, arm, union; script paths containing arm-par or arm_worker. Nothing else excluded.
- Kept but could be automated: {gall} rows with tags starting "gated" (queue-X-gated-nx.sh); flagged "auto?" where they matched ({autoc} full-suite rows flagged). None matched a full-suite rule except as listed.
- gated-nx rows run whatever gated-rows.py selects for the PR (converted to nextest); their step lists are not in the launch record, so they were NOT classified as full-suite. This may under-count.
- Kind rules applied by parsing the row args (backslashes removed) and, for scripts other than gaterow/l1-rows*/gated-nx/chatfull/fe, the script text. Kind numbers: 1 check-tests-lane.sh, 2 chatfull, 3 cargo test whole crate, 4 sample_project-api --lib unfiltered, 5 flutter test whole package (queue-X-fe.sh modes full/core/sui), 6 test-build-train.sh or sampleci-console cargo test. A cargo test with --bins/--doc/--examples/--benches/--bin was treated as a filtered target, not a whole crate. A row listing several suites counts once, in full, with all its step time (the row's whole run time, not only the full-suite step).
- Classification is a text heuristic, not a run-time check: a row where a variable ($F, $X) hides a filter could be misjudged. Step bodies sent as base64 were not decoded.
- Time: REMOTE-RUN END secs from ~/review_lane/detached/<tag>.log on the slot's host (worker_a slot set as given; else worker_b), read with bh.sh in one call per host. RUNNING = now minus launch t (an estimate; includes queue wait before START if any). NOT-RUN = no START line, 0 h.
- Status counts, all hand rows: {dict(st)}; full-suite rows: {dict(fst)}.
- Logs not readable (file missing): {unread if unread else 'none'}.
- Slot-hours = secs/3600, one slot per row; no load weighting.
''')
open('/tmp/lane_six/fullsuite-24h.md','w').write('\n'.join(o))
print(len(rows),len(hand),len(T),f(g),f(allh));print(dict(st),dict(fst))
for k,v in sorted(bylane.items(),key=lambda a:-a[1]): print(k,lanecnt[k],f(v),f(alllane[k]))
for k,v in sorted(bypr.items(),key=lambda a:-a[1])[:5]: print(k,f(v))
print(autoc,gall)
