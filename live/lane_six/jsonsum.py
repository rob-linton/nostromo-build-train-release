import json,sys,collections
suites={};tests={};res=collections.Counter()
for l in open(sys.argv[1],errors='replace'):
    try: e=json.loads(l)
    except Exception: continue
    t=e.get('type')
    if t=='suite': suites[e['suite']['id']]=e['suite']['path']
    elif t=='testStart': tests[e['test']['id']]=(e['test']['suiteID'],e['test']['name'])
    elif t=='testDone' and not e.get('hidden'):
        s,n=tests.get(e['testID'],(None,'?'))
        res[(suites.get(s,'?').split('/chat/')[-1].split('/sampleci_core/')[-1],e['result'],e.get('skipped',False))]+=1
for p in sorted(set(suites.values())): print('SUITE',p.split('/chat/')[-1].split('/sampleci_core/')[-1])
for k,v in sorted(res.items()): print(v,*k)
