# The lanes' shared build folder on 192.0.2.130 (node_b-1): bring free space back to ~60 GB from ~/prepush/target/debug/deps only. Dry unless "apply".
# Once a day by the optimiser, and by hand under 20 GB free (the XO, 25 Dec 2026). Run it on that host: python3 -I prepush-cut.py [apply]
# Holds ~/.prepush.lock (the lanes' own) AND cargo's target/debug/.cargo-lock while it removes, so no build runs. Oldest use first, stops at the goal.
import fcntl,os,re,stat,sys,time
H=os.path.expanduser('~'); T=H+'/prepush/target/debug'; D=T+'/deps'; GOAL=60*10**9; ap=sys.argv[1:]==['apply']
z=lambda:time.strftime('%FT%TZ',time.gmtime()); say=lambda *a:print(z(),*a,flush=True)
free=lambda:(lambda s:s.f_bavail*s.f_frsize)(os.statvfs(T))
assert os.path.realpath(D)==D and os.path.isdir(D)
if ap:
    L=open(H+'/.prepush.lock','r+'); t0=time.time(); say('waiting for the prepush lock')
    while True:
        try: fcntl.flock(L,fcntl.LOCK_EX|fcntl.LOCK_NB); break
        except OSError:
            if time.time()-t0>4*3600: sys.exit(z()+' gave up after 4 h: the lock was never free')
            time.sleep(1)
    L.seek(0); L.truncate(); L.write('HOLDER lane=optimiser host=node_c purpose=disk clean, about a minute since=%s pid=%d expected_minutes=3\n'%(z(),os.getpid())); L.flush()
    C=open(T+'/.cargo-lock','r+')
    try: fcntl.flock(C,fcntl.LOCK_EX|fcntl.LOCK_NB)
    except OSError: L.seek(0); L.truncate(); L.flush(); sys.exit(z()+' a cargo build holds the folder: nothing done')
try:
    opened=set()
    for p in os.listdir('/proc'):
        if p.isdigit():
            for q in ['exe']+['fd/'+f for f in (os.listdir('/proc/%s/fd'%p) if os.access('/proc/%s/fd'%p,os.R_OK) else [])]:
                try: opened.add(os.readlink('/proc/%s/%s'%(p,q)))
                except OSError: pass
    now=time.time(); P=[]; R=[]
    for e in os.scandir(D):
        s=e.stat(follow_symlinks=False)
        if not stat.S_ISREG(s.st_mode) or s.st_nlink>1 or e.path in opened: continue
        a=(now-max(s.st_mtime,s.st_atime))/3600
        if '.' not in e.name and s.st_mode&0o111 and re.search(r'-[0-9a-f]{16}$',e.name) and a>=12: P.append((a,s.st_blocks*512,e.path))
        elif re.search(r'-[0-9a-f]{16}\.(rlib|rmeta)$',e.name) and a>=48: R.append((a,s.st_blocks*512,e.path))
    P.sort(reverse=True); R.sort(reverse=True); f=free(); n=b=0; young=None; say('free %.1f GB; programs unused 12 h+: %d, %.1f GB; libraries unused 48 h+: %d, %.1f GB'%(f/1e9,len(P),sum(x[1] for x in P)/1e9,len(R),sum(x[1] for x in R)/1e9))
    for a,s,p in P+R:
        if f+b>=GOAL: break
        if ap: os.unlink(p)
        n+=1; b+=s; young=a
    say(('removed' if ap else 'WOULD remove'),n,'files, %.1f GB, last one unused for %.0f h; free now %.1f GB'%(b/1e9,young or 0,free()/1e9))
finally:
    if ap: L.seek(0); L.truncate(); L.flush()
