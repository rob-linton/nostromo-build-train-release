#!/usr/bin/env python3
"""order_holds.py: every open hold that says "only after #X", and whether that order is real (read-only; about a minute).

The XO's ruling of 26 Dec 2026, 11:28 AEDT: "only after #X" stands only when the change contains X's commits or does not work without X. Two changes that
merely touch the same text: the one that is green and named first lands first, the other joins. One line per pair: merged already (the order is met), contains it
whole, commits and files they share, and the files a trial merge of the two heads clashes in. No shared commit and no clash: ask the XO to lift the order.
Whether a change WORKS without the other is not something this can see: read both before you say it is free.
"""
import re,glob,os,json,subprocess as sp
G='/home/reviewer/src/sample_project6'
def g(*a): return sp.run(['git','-C',G,*a],capture_output=True,text=True,timeout=60)
def pr(n):
    try: return json.loads(sp.run(['gh','pr','view',str(n),'-R','ExampleOrg/sample_project','--json','state,headRefOid,files,commits'],capture_output=True,text=True,timeout=40).stdout)
    except Exception: return None
g('fetch','-q','origin','main'); C={}
for f in sorted(glob.glob('/var/tmp/example-lane/rr/HOLD-*.txt')):
    m=re.search(r'HOLD-(\d+)\.txt$',f)
    if not m: continue
    t=re.sub(r'\s+',' ',open(f,errors='replace').read()); a=int(m[1])
    x=re.findall(r'(?:ONLY after|ONLY the order[^#]*|right after|lands? after|behind|then after)((?:[ ,]*(?:and )?#\d{5})+)',t,re.I)
    on=sorted({int(k) for s in x for k in re.findall(r'\d{5}',s)}-{a})
    if not on: continue
    A=C.setdefault(a,pr(a))
    if not A or A['state']!='OPEN': continue
    for b in on:
        B=C.setdefault(b,pr(b))
        if not B: print(a,b,'not read'); continue
        if B['state']!='OPEN': print(f"#{a} after #{b}: {B['state']}, the order is met"); continue
        for h,n in ((A,a),(B,b)): g('fetch','-q','origin',f'pull/{n}/head')
        ha,hb=A['headRefOid'],B['headRefOid']; cont=g('merge-base','--is-ancestor',hb,ha).returncode==0
        ca={c['oid'] for c in A['commits']}; cb={c['oid'] for c in B['commits']}
        both=sorted({y['path'] for y in A['files']}&{y['path'] for y in B['files']})
        r=g('merge-tree','--write-tree','--name-only',ha,hb); clash=[l for l in r.stdout.split('\n\n')[0].split('\n')[1:] if l] if r.returncode==1 else []
        print(f"#{a} {ha[:8]} after #{b} {hb[:8]}: contains it whole {cont}; shared commits {len(ca&cb)} of {len(cb)}; same files {len(both)}; clash {clash[:3]} (rc {r.returncode}) | {t[:150]}")
