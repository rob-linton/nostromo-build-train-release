import sys,base64,os
s,d=sys.argv[1:]; os.makedirs(d,exist_ok=True); L=open(s,errors='replace').read().splitlines(); n=0
for i,l in enumerate(L):
    if l.startswith('PNG-BEGIN '):
        b=os.path.basename(l[10:].strip()); open(os.path.join(d,b),'wb').write(base64.b64decode(L[i+1])); n+=1
print(d,n)
