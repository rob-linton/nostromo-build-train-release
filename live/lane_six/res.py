import sys,re
f,mode=sys.argv[1:3]; s=open(f).read()
def r(m):
    a,b=m.group(1),m.group(2)
    if mode=='ours': return a
    if mode=='theirs': return b
    if mode=='both': return a+b
s,n=re.subn(r'<<<<<<< HEAD\n(.*?)=======\n(.*?)>>>>>>> [^\n]*\n',r,s,flags=re.S); open(f,'w').write(s); print(f,n)
