python3 - <<'PY'
import json,glob,os,time,datetime
now=time.time()
for f in sorted(glob.glob('/home/builduser/locks/BUILD-VM-IN-USE-*.lock')):
    s=f.split('IN-USE-')[1][:-5]
    try:
        t=open(f).read(); j=t[t.index('{'):t.index('}')+1]; d=json.loads(j)
    except Exception as e:
        continue
    keys=[k for k in d if 'exp' in k.lower() or 'min' in k.lower()]
    since=d.get('since_utc','')
    try: age=int((now-datetime.datetime.strptime(since[:19],'%Y-%m-%dT%H:%M:%S').replace(tzinfo=datetime.timezone.utc).timestamp())/60)
    except: age=-1
    exp={k:d[k] for k in keys}
    print(s, d.get('lane'), since[11:16], 'age', age, exp, d.get('purpose','')[-8:])
PY
