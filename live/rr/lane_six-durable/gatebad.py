import json,sys
for p in sys.argv[1:]:
    d=json.load(open(f'/var/tmp/example-lane/arm_worker/l6-{p}-res-worker_b-par.json')); L=d if isinstance(d,list) else d.get('results',d)
    for x in (L if isinstance(L,list) else L.values()):
        if isinstance(x,dict) and x.get('rc') not in (0,'NOT-RUN'): print(p,x.get('rc'),'cb=%s'%x.get('cargo_blocked'),x['key'][:90],'|',x.get('tail','')[-260:].replace('\n',' '))
