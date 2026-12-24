import os,shutil,time
p='/home/builduser/locks/rustc-sem.sh'; t=open(p).read()
a="o=$((RANDOM % N)); said=\n"; assert t.count(a)==1
b=a+'''# L6 24 Dec 2026 (XO: #88810 and main's cures first): a slot named in rustc-sem.first (one id per line, 8 at most) takes no token, so its
# compiles do not draw lots with 100 waiters; the memory floor below still holds. Absent or empty file = as before. Undo: rm rustc-sem.first
FS=; [ -s /home/builduser/locks/rustc-sem.first ] && { FS=${CARGO_TARGET_DIR:-$PWD}; FS=${FS#*/review_lane-}; FS=${FS%%/*}; head -n 8 /home/builduser/locks/rustc-sem.first | grep -qxF -- "$FS" || FS=; }
'''
t=t.replace(a,b); c='  if [ "${a:-0}" -ge "$MIN" ]; then\n'; assert t.count(c)==1
t=t.replace(c,c+'    [ -n "$FS" ] && exec "$@"\n')
bak=p+'.bak-l6-first-'+time.strftime('%Y%m%dT%H%M%SZ',time.gmtime()); shutil.copy2(p,bak)
open(p+'.new','w').write(t); os.chmod(p+'.new',os.stat(p).st_mode)
print(bak)
