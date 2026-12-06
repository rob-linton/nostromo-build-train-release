import sys,re,shlex,json,os
sys.path.insert(0,'/tmp/lane_six')
from wsp_parse import logical,first
ROWW={'rowsr','rows','gate','gated','chat','rq','rawrow','dump'}
def words(s):
    try: return shlex.split(s,posix=True)
    except Exception: return s.split()
res=[]
for line in open('/tmp/lane_six/wsp_map.txt'):
    unit,_,script=line.split()[:3]
    unit=unit.replace('.service','')
    out=script[:-3]+'.out'
    outtxt=open(out,errors='replace').read() if os.path.exists(out) else ''
    # for 320b special
    ls=logical(script)
    rows=[]
    used={}
    inheader=True
    for l in ls:
        f=first(l); w0=re.split(r'\s',f,maxsplit=1)[0]
        if w0.endswith('()') or w0 in('set','.'): continue
        if w0 in ROWW:
            ws=words(f)
            rows.append((w0,ws,l))
        elif w0 in('okhead',) or 'queue-X' in l and w0 in('bash','if'):
            rows.append(('OTHER',[w0],l))
        elif w0=='bash' and 'gated-split' in l:
            rows.append(('OTHER',[w0],l))
        elif w0 in('if','rawrow','for','case') and ('pick' in l or 'queue-X' in l):
            rows.append(('OTHER',[w0],l))
    # decide waiting
    for k,(kind,ws,l) in enumerate(rows):
        tag=None
        if kind in('rowsr','rows','gate','chat','rq') and len(ws)>3: tag=ws[3]; 
        elif kind=='gated' and len(ws)>5: tag='gated'+ws[5]
        elif kind=='rawrow': tag=ws[1]
        elif kind=='dump': tag=ws[1]
        if tag:
            t=tag.split('$')[0] if '$' in tag else tag
            n=used.get(t,0)
            cnt=len(re.findall(re.escape(t)+r'(?:-[0-9a-f]{8}|[ :])',outtxt)) if t else 0
            used[t]=n+1
            waiting = cnt<=n
            if '$' in tag and not t: waiting=None
        else: waiting=None
        rows[k]=(kind,tag,waiting,l)
    res.append(dict(unit=unit,script=script,rows=rows,outlen=len(outtxt)))
json.dump(res,open('/tmp/lane_six/wsp_rows.json','w'))
for r in res:
    w=[x for x in r['rows'] if x[2]]
    u=[x for x in r['rows'] if x[2] is None]
    print(r['unit'],len(r['rows']),'wait',len(w),'unk',len(u))
