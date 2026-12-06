import json,re,sys
NOLOOK=re.compile(r'(?i:could[ -]not[ -]look)|NO[ -]DATA|NOT[ -]RUN')
base={r['key']:r for r in json.load(open(sys.argv[1]))}
for f in sys.argv[2:]:
    res=json.load(open(f)); bad=[]
    nz=[r for r in res if r['rc'] not in (0,'N/A')]  # N/A = train2 not_applicable, never run
    for r in nz:
        b=base.get(r['key'])
        if r['rc']!='NOT-RUN' and '[test-lane] ERROR: no free lane' in r.get('tail',''): r=dict(r, rc='NOT-RUN')   # L6 3 Dec (L2/L9 #85059): no test lane = never ran
        if r['rc']=='NOT-RUN': v='NOT-RUN'   # L6 2 Dec (XO rule): train2 skipped or rc 97; the signer needs a green gate row at the head
        elif r.get('cargo_blocked'): v='CB'
        elif b and b['rc']==r['rc'] and b.get('tail','').strip()[-300:]==r.get('tail','').strip()[-300:]:
            v='SAME-TAIL'   # L6 3 Dec (XO, L4): SAME-TAIL covers a real identical FAIL tail, never a could-not-look / NO DATA / NOT-RUN one (it never ran: bad, coverable only by a green gate row)
            if NOLOOK.search(r.get('tail','')): r=dict(r, rc='NOT-RUN'); v='NOT-RUN'
        elif b and b['rc']!=0: v='BASE-NZ-DIFF-TAIL'
        else: v='NEW'
        if v!='SAME-TAIL': bad.append((r['key'],r['rc'],v))   # L6 2 Dec (XO MAJOR): CB = cargo blocked, the check never ran: bad; the signer lets a green gate row at the head cover it
    print(f, 'ran=%d nonzero=%d bad=%d'%(len(res),len(nz),len(bad)))
    for b in bad: print('   ',b)
