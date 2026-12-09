import json, os, time, calendar, sys, re
t0 = calendar.timegm(time.strptime(sys.argv[1], '%Y-%m-%dT%H:%M:%SZ'))
with open(os.path.expanduser('~/train-v3/sched-decisions.jsonl'), 'rb') as fh:
    fh.seek(0, 2); fh.seek(max(0, fh.tell() - 4000000)); fh.readline()
    for l in fh:
        try: r = json.loads(l)
        except ValueError: continue
        if (r.get('t') or 0) < t0 or r.get('rc') != 0 or (r.get('out') or '') in ('HOLD', 'HOLD-FASTPOLL', 'PAUSED', ''): continue
        h = r.get('hint', '')
        ws = bool(re.search(r'check-tests-lane', h))
        print(time.strftime('%H:%M:%SZ', time.gmtime(r['t'])), r.get('host'), 'class', r.get('class'), 'WHOLE-SUITE' if ws else '', '|', h[:70].replace('queue-X-gaterow.sh ', 'gate '), '| loads', r.get('loads'), 'charged', r.get('charged'))
