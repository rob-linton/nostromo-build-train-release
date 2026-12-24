import sqlite3,json,sys
c=sqlite3.connect('file:/home/reviewer/train-v3/state.db?mode=ro',uri=True)
for s in sys.argv[1:]:
    for t,st,x in c.execute("select tag,state,steps from rows where sha like ? order by launched_at desc limit 6",(s+'%',)):
        L=json.loads(x or '[]'); print(t,st,'n=%d'%len(L),'RED:',[b for a,b in L if a] )
