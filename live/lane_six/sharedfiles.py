#!/usr/bin/env python3
# L6 24 Dec (XO: wanted): one line per merge in my own log: the files the merged change shares with merges its rows never saw
# (main's commits after the head's merge base). Holds nothing, changes nothing. usage: sharedfiles.py [--once PR head8 mainsha]
import re,subprocess,sys,time,os
R='/home/reviewer/src/sample_project6'; LOG='/var/tmp/l6rd/sharedfiles.log'; SRC='/var/tmp/example-lane/rr/automerge.log'
g=lambda *a:subprocess.run(['git','-C',R,*a],capture_output=True,text=True).stdout.strip()
def one(pr,h8,m):
    for ref in (f'refs/pull/{pr}/head',m): subprocess.run(['git','-C',R,'fetch','-q','--no-write-fetch-head','origin',ref+(f':refs/l2sim/sf-{pr}' if ref.startswith('refs') else '')] + ([] if ref.startswith('refs') else []),capture_output=True,timeout=120)
    h=g('rev-parse','--verify','-q',f'refs/l2sim/sf-{pr}'); p=g('rev-parse','--verify','-q',m+'^1')
    if not h.startswith(h8) or not p: return f'#{pr} {h8} {m[:8]} NOT-CHECKED (head {h[:8]} parent {p[:8]})'
    b=g('merge-base',h,p); own=set(g('diff','--name-only',b,h).split('\n')); out=[]
    for c in g('rev-list','--first-parent','--reverse',f'{b}..{p}').split():
        s=own & set(g('diff','--name-only',c+'^1',c).split('\n')) - {''}
        if s: out.append((re.search(r'#(\d+)\)?$',g('log','-1','--format=%s',c)) or [c[:8]])[0].rstrip(')')+': '+' '.join(sorted(s)[:8])+(f' +{len(s)-8}' if len(s)>8 else ''))
    return f'#{pr} {h8} {m[:8]} '+('SHARED '+' | '.join(out) if out else 'SHARED none')
def log(x): open(LOG,'a').write(time.strftime('%FT%TZ ',time.gmtime())+x+'\n')
if sys.argv[1:2]==['--once']: print(one(*sys.argv[2:5])); sys.exit()
f=open(SRC); f.seek(0,2)
while True:
    l=f.readline()
    if not l: time.sleep(5); continue
    x=re.search(r' AUTOMERGED #(\d+) ([0-9a-f]{8}) -> main ([0-9a-f]{40})',l)
    if x:
        try: log(one(*x.groups()))
        except Exception as e: log(f'#{x[1]} ERROR {e}'[:300])
