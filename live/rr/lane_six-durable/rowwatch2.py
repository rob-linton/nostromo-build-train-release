import sqlite3,json,time,os
# L6 24 Dec: watch every row whose tag starts with a line of /tmp/lane_six/watch.tags (re-read each round); report each end once (seen file).
S='/tmp/lane_six/watch.seen'; seen=set(open(S).read().split()) if os.path.exists(S) else set()
while True:
    try:
        pats=[l.strip() for l in open('/tmp/lane_six/watch.tags') if l.strip()]
        c=sqlite3.connect('file:/home/reviewer/train-v3/state.db?mode=ro',uri=True)
        for t in pats:
            for tag,st,rc,steps in c.execute("select tag,state,rc,steps from rows where tag like ? order by launched_at desc limit 1",(t+'%',)):
                if st in('running','queued') or tag in seen: continue
                seen.add(tag); open(S,'a').write(tag+'\n'); s=json.loads(steps or '[]'); red=[b for a,b in s if a]
                print(f"{tag} {st} steps={len(s)} "+("RED "+' '.join(red) if red else "GREEN" if s else "NO-STEPS"),flush=True)
        c.close()
    except Exception as e: print('ERR',e,flush=True); time.sleep(60)
    time.sleep(20)
