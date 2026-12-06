import json,re,shlex
VAL={'-p','--package','--features','-F','--test-threads','-j','--jobs','--manifest-path','--target-dir','--profile','-E','--exclude','--color','--message-format','--test-threads'}
def cargo_cmds(text):
    return re.findall(r'cargo\s+(?:nextest\s+run|nextest|test)\b[^|"\'`&;)]*',text)
def judge(cmd):
    toks=cmd.split()
    pre,_,post=cmd.partition(' -- ')
    t=pre.split()
    flags=set(t)
    pf=[x for x in post.split() if not x.startswith('-') and not x.startswith('$') and not x.isdigit()]
    if '--all' in flags or '--workspace' in flags: return 'WHOLE','--all/--workspace'
    if any(x=='--test' or x.startswith('--test=') or x=='--bin' or x.startswith('--bin=') for x in t): return 'NARROW','--test/--bin'
    if '--doc' in flags: pass
    # positional filter
    i=1; 
    while i<len(t) and t[i] in('nextest','run','test'): i+=1
    pos=[];lib='--lib' in flags
    while i<len(t):
        x=t[i]
        if x in VAL: i+=2;continue
        if x.startswith('-') or x.startswith('$'): i+=1;continue
        pos.append(x);i+=1
    if pos: return 'NARROW','filter '+pos[0]
    if lib:
        if pf: return 'NARROW','lib filter'
        return 'WHOLE','--lib no filter'
    if '-p' in flags or '--package' in flags or any(x.startswith('-p') and len(x)>2 for x in t): 
        if pf: return 'NARROW','-- filter'
        return 'WHOLE','-p crate whole'
    if pf: return 'NARROW','-- filter'
    return 'WHOLE','cargo test no scope'
def classify(kind,tag,l):
    reasons=[]
    if kind=='chat': return 'WHOLE','chat helper (queue-X-chatfull)'
    if kind=='gated': return 'NARROW','gated (queue-X-gated.sh)'
    if kind=='gate':
        m=re.search(r'\bgate\s+\S+\s+\S+\s+\S+\s+\S+\s+(.*)$',l,re.S)
        g=m.group(1) if m else l
        if 'check-tests-lane.sh' in g: return 'SIGNER-GATE','gate list has check-tests-lane.sh'
        return 'NARROW','gate '+g.strip()[:60]
    # rowsr/rows/rq/rawrow/other
    if 'queue-X-chatfull' in l: return 'WHOLE','queue-X-chatfull'
    if 'check-tests-lane' in l: return 'WHOLE','check-tests-lane in step'
    if 'nextest-lanes.sh' in l: return 'WHOLE','nextest-lanes.sh'
    if re.search(r'check-tests-lane\S*\s+--all',l): return 'WHOLE','--all'
    for c in cargo_cmds(l):
        v,r=judge(c)
        if v=='WHOLE': return 'WHOLE',r+': '+c.strip()[:90]
    for m in re.finditer(r'flutter\s+test([^|"\'`&;)]*)',l):
        a=[x for x in m.group(1).split() if not x.startswith('-')]
        if not a or a==['test'] or a[0] in('test','test/'): return 'WHOLE','flutter test whole: '+m.group(0)[:80]
    if kind in('rq','OTHER','rawrow') and kind!='rawrow': return 'UNKNOWN',l[:120]
    return 'NARROW','steps narrow'
