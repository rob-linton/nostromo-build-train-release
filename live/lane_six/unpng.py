import sys,base64,re,os
os.makedirs(sys.argv[2],exist_ok=True); n=None;c=0
for l in open(sys.argv[1],errors='replace'):
    l=l.rstrip('\n')
    if l.startswith('PNG-BEGIN '): n=re.sub(r'[^A-Za-z0-9._-]','_',l[10:]); continue
    if n:
        b=base64.b64decode(l); assert b[:4]==b'\x89PNG',n; open(sys.argv[2]+'/'+n,'wb').write(b); c+=1; n=None
print(sys.argv[2],c)
