"""Replay of the proposed carry rule, read only. usage: restack-replay.py <days>
For every later tested head of a change: same patch as an earlier tested head outside *.md/*.tsv (a), and its tree equal to git's own
join of that earlier head with the new base outside those pages (b, e). Then per step green on the earlier head: green, red or not run on the new one."""
import sqlite3,os,json,time,subprocess as sp,collections,sys,re
G='/home/reviewer/src/sample_project6'; X=['--',':!*.md',':!*.tsv']; main='refs/optc/main'
def g(*a,inp=None):
    r=sp.run(['git','-C',G,*a],capture_output=True,text=True,input=inp,errors='replace'); return r.stdout if r.returncode==0 else None
days=float(sys.argv[1]); t=time.time()
c=sqlite3.connect('file:%s?mode=ro'%os.path.expanduser('~/train-v3/state.db'),uri=True)
by=collections.defaultdict(dict)
for pr,sha,s,e,st,tag in c.execute("select pr,sha,started_at,ended_at,steps,tag from rows where started_at>? and pr is not null and ended_at is not null order by started_at",(t-days*86400,)):
    d=by[pr].setdefault(sha,{'t':s,'h':0,'st':[],'e':0}); d['h']+=(e-s)/3600; d['e']=max(d['e'],e)
    d['st']+=[(x[1],x[0],tag,e) for x in json.loads(st or '[]')]
pid={}
def patch(sha):
    if sha not in pid:
        d=g('diff','--no-ext-diff',main+'...'+sha,*X); pid[sha]=None if d is None else (g('patch-id','--stable',inp=d) or '').split(' ')[0]
    return pid[sha]
def own_join(old,new):
    b=g('merge-base',main,new)
    if not b: return None
    r=sp.run(['git','-C',G,'merge-tree','--write-tree',old,b.strip()],capture_output=True,text=True); tree=r.stdout.split('\n')[0]
    if not re.fullmatch('[0-9a-f]{40}',tree): return None
    d=g('diff','--name-only',tree,new,*X)
    return None if d is None else not d.strip()
DOCG=re.compile(r'anchor|citation|index|doc|manual|link|catalog|evidence',re.I)
later=same=joined=0; carried=0; hours=0; hidden=[]; prot=[]; heads=[]; noobj=0
for pr,H in by.items():
    L=sorted(H.items(),key=lambda x:x[1]['t'])
    for i in range(1,len(L)):
        later+=1; new,N=L[i]; a=patch(new)
        if a is None: noobj+=1; continue
        prev=[x for x in L[:i] if a and patch(x[0])==a]
        if not prev: continue
        same+=1
        prev=[x for x in prev if own_join(x[0],new)]
        if not prev: continue
        joined+=1
        green={}
        for o,O in prev:
            for lab,rc,tag,e in O['st']:
                if rc==0 and e<=N['e']: green[lab]=(o[:8],tag)
            for lab,rc,tag,e in O['st']:
                if rc not in(0,143,3): green.pop(lab,None)   # (c): a red on the old head never carries
        green={k:v for k,v in green.items() if not DOCG.search(k)}  # (d)
        nl=collections.defaultdict(list)
        for lab,rc,tag,e in N['st']: nl[lab].append((rc,tag))
        rep=[l for l in green if l in nl]; carried+=len(rep); hours+=N['h']*len(rep)/max(1,len(nl))
        heads.append((pr,new[:8],prev[-1][0][:8],len(rep),len(nl)))
        for l in rep:
            bad=[x for x in nl[l] if x[0] not in(0,143,3)]
            if bad: hidden.append((pr,new[:8],green[l][0],l,bad[0],'later green here' if any(x[0]==0 for x in nl[l]) else 'red only'))
            if re.search(r'deny|refus|protect|hold|denied|forbid|leak|clearance',l,re.I): prot.append((pr,new[:8],l))
print(f'{days:g} days: later tested heads {later} (object missing {noobj}) | same patch {same} | and git\'s own join {joined} | steps repeated that would carry {carried} | row-hours {hours:.1f}')
print('HIDDEN REDS',len(hidden)); [print('  ',*x) for x in hidden]
print('deny or protection steps by name',len(prot)); [print('  ',*x) for x in prot[:15]]
