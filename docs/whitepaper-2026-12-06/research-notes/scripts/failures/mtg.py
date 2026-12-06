import sys,re,datetime,collections
ev=collections.OrderedDict()
for ln in open(sys.argv[1]):
    p=ln.split()
    if len(p)<4: continue
    t=datetime.datetime.strptime(p[0][:20],'%Y-%m-%dT%H:%M:%SZ')
    if p[2]=='HOLD' and 'FOREIGN-TIP' in ln:
        h=p[3]
        ev.setdefault(h,{'first':t,'last':t,'rel':None,'n':0})
        ev[h]['last']=t; ev[h]['n']+=1
    elif p[2]=='RELEASED':
        h=p[3]
        if h in ev and ev[h]['rel'] is None: ev[h]['rel']=t
tot=0
for h,e in ev.items():
    end=e['rel'] or e['last']
    m=(end-e['first']).total_seconds()/60; tot+=m
    print(f"{h} first {e['first']}Z hold-lines {e['n']} released {e['rel']} held_min {m:.0f}")
print("foreign-tip events",len(ev),"total HOLD-MAIN minutes",round(tot))
