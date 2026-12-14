import json,sys
suites={};tests={}
want=sys.argv[2]
for l in open(sys.argv[1],errors='replace'):
    try: e=json.loads(l)
    except Exception: continue
    t=e.get('type')
    if t=='suite': suites[e['suite']['id']]=e['suite']['path']
    elif t=='testStart': tests[e['test']['id']]=(e['test']['suiteID'],e['test']['name'])
    elif t=='testDone' and not e.get('hidden'):
        s,n=tests.get(e['testID'],(None,'?'))
        if suites.get(s,'').endswith(want): print(e['result'],n[:110])
