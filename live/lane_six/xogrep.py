import json,re,sys
# L6: xogrep.py <regex> [HH:MM from] : lines of the XO's/others' cross-session messages that match, once each, with time
p='/home/reviewer/.claude/projects/-home-developer-src-sample_project6/00000000-0000-4000-8000-5b177989bc9d.jsonl'
rx=re.compile(sys.argv[1]); seen=set(); frm=sys.argv[2] if len(sys.argv)>2 else ''
for l in open(p):
    if 'cross-session-message from' not in l: continue
    try: j=json.loads(l)
    except Exception: continue
    if j.get('type') not in ('user','attachment','queue-operation'): continue
    t=json.dumps(j,ensure_ascii=False)
    for m in re.finditer(r'<cross-session-message from=[^>]*?from-name=\\"([^"\\]*)\\".*?</cross-session-message>',t,re.S):
        for s in re.split(r'(?<=[.;]) |\\n',m.group(0)):
            if rx.search(s) and s not in seen:
                seen.add(s); ts=(j.get('timestamp') or '')[11:16]
                if ts>=frm: print(ts,m.group(1)[:12],'-',s[:400])
