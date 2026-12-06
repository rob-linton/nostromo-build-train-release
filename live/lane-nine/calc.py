import statistics as st
def t(s):
    h,m,*r=s.split(':'); return int(h)*60+int(m)+(float(r[0])/60 if r else 0)
def tt(s,d=0): return t(s)+d*1440
# day offset: Nov30 times given d=-1
P={}
def mk(pr,R,CI,rows,arms,M,CIstart=None,ci_on=True,after_from=None):
    P[pr]=dict(R=R,CI=CI,rows=rows,arms=arms,M=M,CIs=CIstart)
# rows: (launch,start,end) ; kind 'run' known
mk('15032',t('02:43:38'),t('03:42:16'),[(t('03:42:50'),t('03:42:59'),t('03:48:11')),(t('03:42:56'),t('03:43:06'),t('04:04:45')),(t('03:43:02'),t('03:43:11'),t('03:49:28')),(t('03:43:07'),t('03:43:15'),t('03:50:02'))],[(t('04:08:56'),t('04:09:05'),t('04:15:33'))],t('04:16:47'))
mk('15037',t('03:08:26'),t('03:10:38'),[(t('04:12:02'),t('04:12:10'),t('04:16:09'))],[(t('04:12:05'),t('04:12:13'),t('04:18:12'))],t('04:25:35'))
mk('15048',t('04:40:11'),t('05:05:46'),[(t('04:40:13'),t('04:58:54'),t('05:00:16')),(t('05:06:27'),t('05:28:02'),t('05:28:54'))],[(t('04:40:16'),t('05:16:11'),t('05:54:53'))],t('06:17:32'))
mk('14996',-1440+t('22:05:39'),-1440+t('22:08:15'),[(-1440+t('22:13:45'),None,t('00:12:29'))],[(-1440+t('22:14:08'),None,-1440+t('22:20:18'))],t('00:13:27'))
mk('15072',t('06:46:32'),t('06:47:12'),[(t('06:48:34'),t('06:59:54'),t('07:00:24')),(t('06:48:37'),t('07:00:37'),t('07:06:51'))],[(t('06:48:40'),t('07:48:16'),t('08:02:56'))],t('08:06:38'))
mk('14976',t('03:16:01'),t('04:05:42'),[(t('04:07:36'),t('04:52:41'),t('04:58:17'))],[],t('05:03:08'))
mk('14978',t('05:06:43'),t('06:22:08'),[(t('06:24:04'),t('06:45:17'),t('06:46:16')),(t('06:24:09'),t('07:27:39'),t('07:29:42'))],[(t('06:24:14'),t('06:36:31'),t('06:46:27'))],t('07:44:09'))
mk('15067',t('06:21:47'),t('06:23:56'),[(t('06:25:53'),t('06:50:36'),t('06:50:51')),(t('06:25:57'),t('06:26:08'),t('06:31:21'))],[],t('07:10:00'))
mk('15069',t('06:36:09'),t('07:09:49'),[(t('06:38:14'),t('06:51:05'),t('06:51:27')),(t('06:38:17'),t('06:53:19'),t('06:59:47')),(t('06:38:21'),t('06:51:41'),t('06:56:42'))],[(t('06:38:24'),t('08:03:05'),t('08:10:15'))],t('08:11:53'))
mk('15073',t('06:48:56'),t('06:49:34'),[],[],t('06:50:43'))
P['15048']['CIV']=[[t('04:40:11'),t('04:40:13')],[t('05:03:37'),t('05:05:46')]]
P['15069']['CIV']=[[t('06:36:09'),t('06:38:14')],[t('07:05:59'),t('07:09:49')]]
def union(iv):
    iv=sorted(i for i in iv if i[0] is not None and i[1] is not None and i[1]>i[0]); out=[]
    for a,b in iv:
        if out and a<=out[-1][1]: out[-1][1]=max(out[-1][1],b)
        else: out.append([a,b])
    return out
def length(u): return sum(b-a for a,b in u)
def sub(u,v): # u minus v
    res=[]
    for a,b in u:
        cur=[[a,b]]
        for c,d in v:
            nxt=[]
            for x,y in cur:
                if d<=x or c>=y: nxt.append([x,y])
                else:
                    if c>x: nxt.append([x,c])
                    if d<y: nxt.append([d,y])
            cur=nxt
        res+=cur
    return res
tots=[];S={}
for pr,d in P.items():
    R,M=d['R'],d['M']
    lastend=max([r[2] for r in d['rows']]+[a[2] for a in d['arms']]+[d['CI']])
    # grade end = last row/arm end (CI end if none)
    G=lastend
    total=M-R; after=M-G
    run=union([(r[1],r[2]) for r in d['rows'] if r[1]]+[(a[1] or a[0],a[2]) for a in d['arms']])
    rl=length(run)
    win=[[R,G]]
    rest=sub(win,run)
    ci=sub(d.get('CIV',[[R,d['CI']]]),run)
    rest=sub(rest,ci); cil=length(ci)
    rq=sub(union([(r[0],r[1] if r[1] else r[2]) for r in d['rows']]),run); rq=sub(rq,ci)
    # clip to window
    rq=[[max(a,R),min(b,G)] for a,b in rq if min(b,G)>max(a,R)]
    rrest=sub(rest,rq)
    aq=sub(union([(a[0],a[1]) for a in d['arms'] if a[1]]),run); aq=sub(aq,ci); aq=sub(aq,rq)
    aq=[[max(a,R),min(b,G)] for a,b in aq if min(b,G)>max(a,R)]
    hold=sub(rrest,aq)
    S[pr]=dict(total=total,CI=cil,rowq=length(rq),armq=length(aq),hold=length(hold),run=rl,after=after)
    print(pr,{k:round(v,1) for k,v in S[pr].items()}, 'chk',round(sum(S[pr][k] for k in['CI','rowq','armq','hold','run','after']),1))
tot=[S[p]['total'] for p in S]; print('median',st.median(tot),'under60',sum(x<60 for x in tot),'n',len(tot))
for k in['CI','rowq','armq','hold','run','after']: print(k,round(sum(S[p][k] for p in S),1))
