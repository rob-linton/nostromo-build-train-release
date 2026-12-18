import sys,re
t=open(sys.argv[1]).read()
t=re.sub(r"'(\"'\"')+'?","Q",t)
print(t[6700:7800])
