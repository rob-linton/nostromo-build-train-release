import sys
f=sys.argv[1]; s=open(f).read()
i=s.index('<<<<<<< '); m=s.index('=======\n',i); k=s.index('\n',s.index('>>>>>>> ',i))+1
a=s[i:m].split('\n',1)[1]; b=s[m+8:s.index('>>>>>>> ',i)]
E1=" The people who can decide are told: the [review digest](auto-classification.md) sends one\n"
assert a.endswith(E1) and b.endswith(E1)
q='"Could not read" is said of four kinds'; mid=b[b.index(q):-len(E1)]
new=a[:-len(E1)]+"\n"+mid+E1
s=s[:i]+new+s[k:]; assert '<<<<<<<' not in s; open(f,'w').write(s); print(new)
