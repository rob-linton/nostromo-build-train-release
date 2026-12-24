import sqlite3,json,sys,time
pats=sys.argv[1:]; seen=set(); end=time.time()+1750
while time.time()<end:
    try:
        c=sqlite3.connect('file:/home/reviewer/train-v3/state.db?mode=ro',uri=True); left=0
        for t in pats:
            rs=c.execute("select tag,state,rc,steps from rows where tag like ? order by launched_at desc limit 1",(t+'%',)).fetchall()
            if not rs: left+=1; continue
            tag,st,rc,steps=rs[0]
            if st in('running','queued'): left+=1; continue
            if tag not in seen:
                seen.add(tag); s=json.loads(steps or '[]'); red=[b for a,b in s if a]; print(f"{tag} {st} rc={rc} steps={len(s)} "+("RED "+' '.join(red) if red else "GREEN" if s else "NO-STEPS"),flush=True)
        c.close()
        if not left: print('ALL-ENDED',flush=True); break
    except Exception as e: print('ERR',e,flush=True); time.sleep(60)
    time.sleep(20)
