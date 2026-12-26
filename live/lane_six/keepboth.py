# keepboth.py <file>...: resolve each conflict by keeping OURS then THEIRS (scratch joined tree only)
import sys,re
for f in sys.argv[1:]:
    s=open(f).read(); s2=re.sub(r'^<<<<<<< [^\n]*\n(.*?)^(?:\|\|\|\|\|\|\| [^\n]*\n.*?)?=======\n(.*?)^>>>>>>> [^\n]*\n',lambda m:m[1]+m[2],s,flags=re.S|re.M); open(f,'w').write(s2); print(f, s.count('<<<<<<< '),'->',s2.count('<<<<<<< '))
