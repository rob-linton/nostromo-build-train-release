import sys,re
s=open(sys.argv[1]).read(); m=re.search(r'<<<<<<< [^\n]*\n(.*?)=======\n(.*?)>>>>>>> [^\n]*\n',s,re.S); a=m.group(1).splitlines(1); b=m.group(2).splitlines(1); assert len(a)==2 and len(b)==2 and s.count('<<<<<<<')==1
s=s[:m.start()]+a[0]+b[1]+s[m.end():]; open(sys.argv[1],'w').write(s)
